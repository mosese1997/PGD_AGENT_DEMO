"""
nodes.py —— 状态图的各个节点
=============================
每个节点是一个函数：接收当前 state，做一件事，返回要更新的字段。
LangGraph 自动把返回值合并进 state，传给下一个节点。

未来扩展：任何一个节点都可以"升级"成一个完整的 sub-agent
（自带多个工具和自己的循环），而图的结构不用改。
比如 classify_node 现在调一个工具，将来可以换成一个
有 TRD 向量检索 + 规则引擎 + LLM 仲裁的分类 sub-agent。
"""

from state import PGDState
from tools import ocr_extract, classify_trd, lookup_retention, build_fuid
from langgraph.types import interrupt


# 低于这个置信度就转人工复核（政府场景宁可慢，不可错）
CONFIDENCE_THRESHOLD = 0.75


def ocr_node(state: PGDState) -> dict:
    """节点 1：OCR 提取文本。"""
    print("📄 [节点] OCR 提取中...")
    result = ocr_extract(state["file_path"])
    log = state.get("processing_log", []) + ["OCR 完成"]
    return {
        "raw_text": result["raw_text"],
        "ocr_confidence": result["confidence"],
        "ocr_result": result,
        "processing_log": log,
    }


def classify_node(state: PGDState) -> dict:
    """节点 2：TRD 分类（三步漏斗），流式输出。"""
    print("🏷️  [节点] TRD 分类中（三步漏斗）...")

    # 流式回调
    def _on_chunk(delta):
        try:
            import streamlit as st
            if "llm_stream_buffer" in st.session_state:
                st.session_state.llm_stream_buffer += delta
        except Exception:
            pass

    try:
        import streamlit as st
        st.session_state.llm_stream_buffer = ""
    except Exception:
        pass

    result = classify_trd(
        state["raw_text"],
        ocr_result=state.get("ocr_result"),
        on_chunk=_on_chunk,
    )
    confidence = result.get("confidence", 0.0)
    tier = result.pop("_tier", "unknown")
    log = state.get("processing_log", []) + [
        f"分类: {result.get('serie')} (置信度 {confidence}, vía {tier})"
    ]
    return {
        "serie": result.get("serie"),
        "subserie": result.get("subserie"),
        "codigo": result.get("codigo"),
        "classify_confidence": confidence,
        "needs_human_review": confidence < CONFIDENCE_THRESHOLD,
        "processing_log": log,
    }


def retention_node(state: PGDState) -> dict:
    """节点 3：查保管期限。"""
    print("⏳ [节点] 查询保管期限...")
    result = lookup_retention(state["codigo"])
    log = state.get("processing_log", []) + ["保管期限确定"]
    return {
        "tiempo_gestion": result.get("gestion"),
        "tiempo_central": result.get("central"),
        "disposicion_final": result.get("disposicion"),
        "processing_log": log,
    }


def human_review_node(state: PGDState) -> dict:
    """节点 3b：人工复核（置信度低时走这里）。

    用 LangGraph interrupt 实现真正的「暂停 -> 等人 -> 恢复」：
      1. interrupt() 把待复核内容抛给外部，流程在此挂起、存 checkpoint、释放线程
      2. 档案员在系统里做决定后，外部用 Command(resume=结构化决定) 恢复
      3. interrupt() 返回那个决定，从这里继续

    ⚠️ 重要约束：interrupt() 之前的代码在 resume 时会被重新执行。
       所以不要在 interrupt 之前放有副作用的操作（发通知、扣费等），
       那些要么放 interrupt 之后，要么做幂等。这里之前只有纯展示，安全。
    """
    print("⏸️  [人工复核节点] 置信度低，触发 interrupt，流程挂起等待档案员...")

    # 抛给外部的待复核 payload —— 你的前端拿这个渲染复核界面
    decision = interrupt(
        {
            "tipo": "revision_clasificacion",
            "motivo": "置信度低于阈值",
            "documento": {
                "file_path": state["file_path"],
                "texto_preview": (state.get("raw_text") or "")[:200],
            },
            "clasificacion_modelo": {
                "serie": state.get("serie"),
                "subserie": state.get("subserie"),
                "codigo": state.get("codigo"),
                "confidence": state.get("classify_confidence"),
            },
            "acciones_posibles": ["approve", "reclassify", "reject"],
        }
    )

    # ↓↓↓ 以下只在 resume 之后执行 ↓↓↓
    # decision 是档案员的结构化结论，形如：
    #   approve    -> 认可模型分类，原样通过
    #   reclassify -> 修正分类，用人工给的 serie/subserie/codigo 覆盖
    #   reject     -> 打回，标记需要重新 OCR（由路由送回 ocr 节点）
    action = (decision or {}).get("action", "approve")
    reviewer = (decision or {}).get("reviewer", "desconocido")
    print(f"▶️  [人工复核节点] 已恢复，档案员={reviewer}，决定={action}")

    log_entry = f"人工复核: {action} (by {reviewer})"
    review_count = state.get("review_count", 0) + 1
    update = {
        "human_decision": decision,
        "review_count": review_count,
        "needs_human_review": False,
        "processing_log": state.get("processing_log", []) + [log_entry],
    }

    if action in ("approve", "reclassify"):
        # 用人工确认/修正后的分类覆盖模型结果
        update["serie"] = decision.get("serie") or state.get("serie")
        update["subserie"] = decision.get("subserie") or state.get("subserie")
        update["codigo"] = decision.get("codigo") or state.get("codigo")

    return update


# --------------------------------------------------------------------------
# 复核后的路由：approve/reclassify -> 继续；reject -> 退回重做
# --------------------------------------------------------------------------
MAX_REVIEW_ROUNDS = 2   # reject 重做上限，防止无限循环


def route_after_review(state: PGDState) -> str:
    decision = state.get("human_decision") or {}
    action = decision.get("action", "approve")
    # reject 且还没超过重做上限 -> 退回 OCR 重新处理
    if action == "reject" and state.get("review_count", 0) < MAX_REVIEW_ROUNDS:
        return "ocr"
    # 其余情况(approve / reclassify / 超过重做上限) -> 继续查保管期限
    return "retention"


def build_fuid_node(state: PGDState) -> dict:
    """节点 4：生成 FUID 记录。"""
    print("📋 [节点] 生成 FUID 记录...")
    fuid = build_fuid(state)
    log = state.get("processing_log", []) + ["FUID 生成完成"]
    return {"fuid_record": fuid, "processing_log": log}


# --------------------------------------------------------------------------
# 条件分支函数：决定分类后走"继续"还是"转人工"
# --------------------------------------------------------------------------
def route_after_classify(state: PGDState) -> str:
    """根据置信度决定下一步去哪个节点。

    这就是 agent 流程里的"决策点"——返回的字符串是下一个节点的名字。
    """
    if state.get("needs_human_review"):
        return "human_review"
    return "retention"
