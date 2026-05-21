"""
pgd_graph.py —— LangGraph 状态图（核心）
==========================================
这里把上面的节点组装成一张"流程图"。
LangGraph 的价值就在这张图：流程显式、可视化、可加 checkpoint、可暂停等人。

运行前确保 LiteLLM proxy 已启动：
    litellm --config litellm_config.yaml --port 4000
然后：
    python pgd_graph.py
"""

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from state import PGDState
from nodes import (
    ocr_node,
    classify_node,
    retention_node,
    human_review_node,
    build_fuid_node,
    route_after_classify,
    route_after_review,
)


def build_pgd_graph(checkpointer=None):
    """组装 PGD 处理流程图。

    checkpointer: 传入 MemorySaver（开发）或 PostgresSaver（生产）。
    不传则默认内存版。
    """
    if checkpointer is None:
        checkpointer = MemorySaver()

    # 1. 创建图，告诉它状态结构是 PGDState
    graph = StateGraph(PGDState)

    # 2. 注册节点（每个节点一个名字 + 一个处理函数）
    graph.add_node("ocr", ocr_node)
    graph.add_node("classify", classify_node)
    graph.add_node("retention", retention_node)
    graph.add_node("human_review", human_review_node)
    graph.add_node("build_fuid", build_fuid_node)

    # 3. 连接节点（定义流程走向）
    graph.add_edge(START, "ocr")           # 开始 → OCR
    graph.add_edge("ocr", "classify")      # OCR → 分类

    # 4. 条件分支：分类后根据置信度决定走向
    graph.add_conditional_edges(
        "classify",
        route_after_classify,              # 这个函数返回下一节点名
        {
            "retention": "retention",      # 高置信度 → 直接查保管期限
            "human_review": "human_review",# 低置信度 → 转人工
        },
    )

    # 复核后的条件分支：approve/reclassify → 继续；reject → 退回 OCR 重做
    graph.add_conditional_edges(
        "human_review",
        route_after_review,
        {
            "retention": "retention",   # 认可/修正 → 查保管期限
            "ocr": "ocr",               # 打回 → 重新 OCR（有重做上限保护）
        },
    )
    graph.add_edge("retention", "build_fuid")    # 保管期限 → 生成 FUID
    graph.add_edge("build_fuid", END)            # FUID → 结束

    # 5. 编译图，加上 checkpoint（让流程可暂停/恢复）
    return graph.compile(checkpointer=checkpointer)


def get_checkpointer(use_postgres: bool = False):
    """选择 checkpoint 后端。

    interrupt 能挂起任意久的前提就是 checkpoint。
    - 开发/演示：MemorySaver（内存，重启即丢，挂起的复核任务会消失）
    - 生产：PostgresSaver（华为云 RDS for PostgreSQL，重启不丢）
    """
    if use_postgres:
        from langgraph.checkpoint.postgres import PostgresSaver
        import os
        db_uri = os.environ["PGD_DB_URI"]   # postgresql://user:pass@华为云RDS:5432/pgd
        # 注意：实际用法见下方 run_production() 的 with 上下文写法
        return PostgresSaver.from_conn_string(db_uri)
    return MemorySaver()


def main():
    app = build_pgd_graph()

    print("=" * 64)
    print("🏛️  PGD Agent —— LangGraph + LiteLLM (华为云 MaaS)")
    print("=" * 64)

    # 初始状态：只有输入文件路径，其余字段流程中逐步填充
    initial_state = {
        "file_path": "/archivos/acta_012_concejo.pdf",
        "processing_log": [],
    }

    # thread_id 用于 checkpoint，同一份档案用同一个 id 可断点续跑
    config = {"configurable": {"thread_id": "doc-acta-012"}}

    print("\n🚀 开始处理档案...\n")
    final_state = app.invoke(initial_state, config=config)

    # 输出结果
    print("\n" + "=" * 64)
    print("✅ 处理完成")
    print("=" * 64)
    print("\n📋 FUID 记录：")
    for k, v in (final_state.get("fuid_record") or {}).items():
        print(f"   {k:20s}: {v}")

    print("\n📜 处理日志（审计用）：")
    for i, entry in enumerate(final_state.get("processing_log", []), 1):
        print(f"   {i}. {entry}")

    print("\n💡 提示：流程图的骨架不变，未来你可以：")
    print("   - 把 classify 节点换成一个完整的分类 sub-agent")
    print("   - 新增 pqrsd / transferencia 等业务节点挂上去")
    print("   - 把 MemorySaver 换成 PostgresSaver 做持久化")


if __name__ == "__main__":
    main()
