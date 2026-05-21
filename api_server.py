"""
api_server.py —— 把 interrupt 接入 Web 系统（异步恢复）
========================================================
真实场景里，「暂停等人」不是同一个脚本 invoke 两次，而是：
  - 上传档案 -> 后端处理 -> 遇到低置信度 -> 中断 -> 立刻返回前端「待复核」
  - 档案员稍后在界面操作 -> 前端调恢复接口 -> 后端 Command(resume=...) 继续

这个文件用 FastAPI 演示这套两段式接口。重点是看「中断如何变成一个
异步的待办任务」，而不是 FastAPI 本身。

跑法（需先 pip install fastapi uvicorn）：
    uvicorn api_server:app --port 8000
然后：
    # 1) 上传档案，启动处理
    curl -X POST localhost:8000/documentos -H "Content-Type: application/json" \
         -d '{"file_path": "/archivos/doc001.pdf"}'
    # 若返回 status=pending_review，记下 thread_id

    # 2) 查待复核任务
    curl localhost:8000/revisiones

    # 3) 档案员提交复核结论（恢复流程）
    curl -X POST localhost:8000/revisiones/<thread_id> -H "Content-Type: application/json" \
         -d '{"action": "reclassify", "serie": "Convenios", "codigo": "200", "reviewer": "ana"}'
"""

import uuid
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pgd_graph import build_pgd_graph

app = FastAPI(title="PGD Agent API")

# ----------------------------------------------------------------------
# checkpoint 与图：生产改成 PostgresSaver（见 pgd_graph.get_checkpointer）
# 注意：MemorySaver 进程重启即丢，仅用于演示。
# ----------------------------------------------------------------------
checkpointer = MemorySaver()
pgd_app = build_pgd_graph(checkpointer=checkpointer)

# 业务库：thread_id -> 待复核信息。生产用 PostgreSQL 一张 revisiones 表。
# 这样档案员的「待办列表」独立于 LangGraph，便于做权限、分配、统计。
pending_reviews: dict[str, dict] = {}


# ----------------------------------------------------------------------
# 请求/响应模型
# ----------------------------------------------------------------------
class DocumentoIn(BaseModel):
    file_path: str


class RevisionIn(BaseModel):
    action: str                       # approve / reclassify / reject
    serie: Optional[str] = None
    subserie: Optional[str] = None
    codigo: Optional[str] = None
    reviewer: str
    comment: Optional[str] = None


# ----------------------------------------------------------------------
# 端点 1：上传档案，启动处理
# ----------------------------------------------------------------------
@app.post("/documentos")
def procesar_documento(doc: DocumentoIn):
    """启动一份档案的处理。如果中途需要人工复核，
    立刻返回 pending_review + thread_id，不阻塞等待。"""
    thread_id = f"doc-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    result = pgd_app.invoke(
        {"file_path": doc.file_path, "processing_log": []},
        config,
    )

    # 流程被 interrupt 挂起 -> result 里有 __interrupt__
    if "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        pending_reviews[thread_id] = payload      # 存进待办库
        return {
            "thread_id": thread_id,
            "status": "pending_review",
            "revision": payload,                   # 前端用这个渲染复核界面
        }

    # 没中断，直接处理完
    return {
        "thread_id": thread_id,
        "status": "completed",
        "fuid_record": result.get("fuid_record"),
    }


# ----------------------------------------------------------------------
# 端点 2：列出所有待复核任务（档案员的待办列表）
# ----------------------------------------------------------------------
@app.get("/revisiones")
def listar_revisiones():
    return [
        {"thread_id": tid, "revision": info}
        for tid, info in pending_reviews.items()
    ]


# ----------------------------------------------------------------------
# 端点 3：档案员提交复核结论，恢复流程
# ----------------------------------------------------------------------
@app.post("/revisiones/{thread_id}")
def resolver_revision(thread_id: str, decision: RevisionIn):
    """档案员做完决定后，用 Command(resume=...) 让流程从断点继续。"""
    if thread_id not in pending_reviews:
        raise HTTPException(404, "无此待复核任务（可能已处理或不存在）")

    config = {"configurable": {"thread_id": thread_id}}

    # 把结构化决定送回那个 interrupt()
    result = pgd_app.invoke(Command(resume=decision.model_dump()), config)

    # reject 退回重做时，可能再次触发 interrupt（再次低置信度）
    if "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        pending_reviews[thread_id] = payload
        return {"thread_id": thread_id, "status": "pending_review_again",
                "revision": payload}

    # 处理完，从待办库移除
    pending_reviews.pop(thread_id, None)
    return {
        "thread_id": thread_id,
        "status": "completed",
        "fuid_record": result.get("fuid_record"),
        "processing_log": result.get("processing_log"),
    }
