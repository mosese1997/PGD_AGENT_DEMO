"""
interrupt 人工复核 —— 最小可运行示例
=====================================
为了让你能直接跑、看清机制，这里不调真实模型，
用假数据模拟「分类置信度低 -> 暂停 -> 等人 -> 恢复」的完整闭环。

跑法：python interrupt_demo.py
"""

from typing import TypedDict, Optional
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command


# ----------------------------------------------------------------------
# 状态：简化版，只留和复核相关的字段
# ----------------------------------------------------------------------
class State(TypedDict):
    file_path: str
    serie: Optional[str]
    confidence: Optional[float]
    final_serie: Optional[str]      # 最终确定的分类（可能被人工改写）
    log: list


CONFIDENCE_THRESHOLD = 0.75


# ----------------------------------------------------------------------
# 节点 1：分类（模拟一个低置信度结果，触发复核）
# ----------------------------------------------------------------------
def classify_node(state: State) -> dict:
    print("🏷️  [分类节点] 处理中...")
    # 模拟：GLM 给出一个不太确定的结果
    serie, confidence = "Contratos", 0.62      # 0.62 < 0.75 -> 会触发复核
    print(f"     分类结果: {serie}, 置信度: {confidence}")
    return {
        "serie": serie,
        "confidence": confidence,
        "log": state.get("log", []) + [f"分类={serie} 置信度={confidence}"],
    }


# ----------------------------------------------------------------------
# 节点 2：人工复核 —— interrupt 就在这里
# ----------------------------------------------------------------------
def human_review_node(state: State) -> dict:
    print("⏸️  [人工复核节点] 触发 interrupt，流程将挂起...")

    # interrupt() 做两件事：
    #   1. 把括号里的内容（payload）抛给外部，告诉系统"我需要人确认这个"
    #   2. 第一次执行到这里时，图会在此暂停并存 checkpoint
    # 当外部用 Command(resume=...) 恢复时，interrupt() 会"返回"resume 的值，
    # 从这一行继续往下执行。
    decision = interrupt(
        {
            "原因": "分类置信度低于阈值",
            "待复核": {
                "file": state["file_path"],
                "模型给的分类": state["serie"],
                "置信度": state["confidence"],
            },
            "操作": "请档案员确认或修正分类（serie）",
        }
    )

    # ↓↓↓ 下面这部分，只有在恢复（resume）之后才会执行 ↓↓↓
    print(f"▶️  [人工复核节点] 已恢复，收到人工结论: {decision}")
    return {
        "final_serie": decision,    # 用人工的结论覆盖
        "log": state.get("log", []) + [f"人工确认分类={decision}"],
    }


# ----------------------------------------------------------------------
# 节点 3：后续处理（确认分类后才走到这）
# ----------------------------------------------------------------------
def finalize_node(state: State) -> dict:
    final = state.get("final_serie") or state.get("serie")
    print(f"✅ [收尾节点] 最终分类: {final}，继续生成 FUID...")
    return {
        "final_serie": final,
        "log": state.get("log", []) + ["FUID 生成完成"],
    }


# ----------------------------------------------------------------------
# 条件分支：高置信度跳过复核，低置信度进复核
# ----------------------------------------------------------------------
def route(state: State) -> str:
    if state["confidence"] < CONFIDENCE_THRESHOLD:
        return "human_review"
    return "finalize"


def build_graph():
    g = StateGraph(State)
    g.add_node("classify", classify_node)
    g.add_node("human_review", human_review_node)
    g.add_node("finalize", finalize_node)

    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", route,
                            {"human_review": "human_review", "finalize": "finalize"})
    g.add_edge("human_review", "finalize")
    g.add_edge("finalize", END)

    # checkpoint 是 interrupt 能工作的前提！
    # 这里用内存版做 demo；生产换成 PostgresSaver（见文末）
    return g.compile(checkpointer=MemorySaver())


# ======================================================================
# 演示完整闭环
# ======================================================================
def main():
    app = build_graph()

    # thread_id 标识"这一份档案的处理会话"，恢复时必须用同一个
    config = {"configurable": {"thread_id": "doc-001"}}

    print("=" * 60)
    print("第 1 次 invoke：启动流程，跑到 interrupt 处暂停")
    print("=" * 60)
    result = app.invoke({"file_path": "/archivos/doc001.pdf", "log": []}, config)

    # 流程被中断时，结果里会有 __interrupt__ 字段，包含抛出的 payload
    if "__interrupt__" in result:
        interrupt_info = result["__interrupt__"][0].value
        print("\n📨 流程已挂起。系统收到待复核请求：")
        for k, v in interrupt_info.items() if isinstance(interrupt_info, dict) else []:
            print(f"     {k}: {v}")
        print("\n   （此刻流程状态已存入 checkpoint，线程已释放，")
        print("    服务器可以去干别的事，甚至重启，都不影响）")

    # ---- 模拟：一段时间后，档案员在系统里做了决定 ----
    print("\n" + "." * 60)
    print("...（几小时后，档案员登录，把分类从 Contratos 改成 Convenios）...")
    print("." * 60 + "\n")

    print("=" * 60)
    print("第 2 次 invoke：用 Command(resume=...) 从断点恢复")
    print("=" * 60)
    # Command(resume=值) 把"值"送回给那个 interrupt()，让它返回并继续
    final = app.invoke(Command(resume="Convenios"), config)

    print("\n" + "=" * 60)
    print("✅ 流程跑完")
    print("=" * 60)
    print(f"最终分类: {final['final_serie']}")
    print("\n📜 完整日志（审计用）：")
    for i, entry in enumerate(final["log"], 1):
        print(f"   {i}. {entry}")


if __name__ == "__main__":
    main()
