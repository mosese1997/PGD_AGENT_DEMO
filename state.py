"""
state.py —— 定义全流程共享状态
================================
LangGraph 的核心思想：所有节点共享一个"状态对象"，每个节点读取它、
修改它、传给下一个节点。这就是为什么长流程不会丢上下文。

这个 PGDState 就像一份"档案处理工单"，从头流到尾，每个环节往上面填信息。
"""

from typing import TypedDict, Optional


class PGDState(TypedDict):
    """一份档案在整个 PGD 流程中的完整状态。

    用 TypedDict 而非普通 dict：让每个字段有明确类型，IDE 能提示，
    也让团队协作时一眼看懂流程里有哪些数据。
    """

    # ---- 输入 ----
    file_path: str                          # 扫描件路径

    # ---- OCR 节点产出 ----
    raw_text: Optional[str]                 # OCR 原始文本
    ocr_confidence: Optional[float]         # OCR 置信度（0-1）
    ocr_result: Optional[dict]              # OCR 完整结果（含 kv_result, layout_result）

    # ---- 分类节点产出 ----
    serie: Optional[str]                    # TRD 大类，如 "Contratos"
    subserie: Optional[str]                 # 子类
    codigo: Optional[str]                   # TRD 代码
    classify_confidence: Optional[float]    # 分类置信度（决定是否转人工）

    # ---- 保管期限节点产出 ----
    tiempo_gestion: Optional[str]           # 业务部门保管期
    tiempo_central: Optional[str]           # 中央档案室保管期
    disposicion_final: Optional[str]        # 最终处置：CT/E/S/MT

    # ---- 人工复核 ----
    needs_human_review: Optional[bool]      # 是否需要人工介入
    human_decision: Optional[dict]          # 结构化人工结论:
                                            #   {"action": "approve"/"reject"/"reclassify",
                                            #    "serie": "...", "subserie": "...",
                                            #    "codigo": "...", "reviewer": "...",
                                            #    "comment": "..."}
    review_count: Optional[int]             # 已复核次数(防死循环,reject 重做有上限)

    # ---- 最终产出 ----
    fuid_record: Optional[dict]             # 生成的 FUID 记录

    # ---- 流程元信息（审计用，政府客户需要）----
    processing_log: list                    # 处理日志，每步追加一条
