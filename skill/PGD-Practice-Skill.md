# PGD Agent Practice Skill — LangGraph + LiteLLM Production Architecture
# PGD Agent 实践 Skill —— LangGraph + LiteLLM 生产架构

> Based on the 02-langgraph-litellm-prod project, a production-grade AI Agent practice guide for Colombian government document management (PGD).
>
> 基于 02-langgraph-litellm-prod 项目，面向哥伦比亚政府档案管理（PGD）场景的 AI Agent 生产级实践指南。

---

## 1. Project Overview / 项目概述

### 1.1 Business Background / 业务背景

**EN:** PGD (Plan de Gestión Documental) is the document management plan for Colombian government agencies. Core requirements:

**CN:** PGD（Plan de Gestión Documental）是哥伦比亚政府机构的档案管理计划。核心需求：

| EN | CN |
|----|----|
| Auto-classify scanned documents (PDF/images) into TRD (Tabla de Retención Documental) categories | 将纸质/扫描档案（PDF、图片）自动分类到 TRD（Tabla de Retención Documental）对应类目 |
| Look up retention periods by category, generate unique FUID identifiers | 根据类目查保管期限（retención），生成唯一档案标识 FUID |
| **Low-confidence classifications MUST go to human review** (government compliance requirement) | **低置信度分类必须转人工复核**（政府合规硬性要求） |
| Full audit trail, traceable process | 全流程可审计、可追溯 |

### 1.2 Tech Stack / 技术选型

| Component / 组件 | Choice / 选型 | Rationale / 理由 |
|---|---|---|
| Orchestration / 流程编排 | **LangGraph** | Explicit & auditable flow, human-in-the-loop, checkpoint support / 流程显式可审计、支持 human-in-the-loop、可加 checkpoint |
| Model Gateway / 模型网关 | **LiteLLM** | Unified interface to Huawei Cloud MaaS (GLM-5.1 / DeepSeek), data stays in-country / 统一接口对接华为云 MaaS，数据不出境 |
| State Management / 状态管理 | **TypedDict + Annotated** | LangGraph native, type-safe, clear field semantics / LangGraph 原生方式，类型安全、字段语义清晰 |
| Persistence / 持久化 | **MemorySaver → PostgresSaver** | Memory for dev, Huawei Cloud RDS for prod / 开发用内存，生产切华为云 RDS |
| API Service / API 服务 | **FastAPI + LangServe** | Standard REST interface for frontend/integration / 标准 REST 接口，供前端/其他系统调用 |

### 1.3 Core Design Principles / 核心设计原则

| # | EN | CN |
|---|---|---|
| 1 | **Flow as Code** — LangGraph state graph makes every step explicit and auditable | **流程即代码** —— LangGraph 状态图让每一步都显式、可审计 |
| 2 | **Data Sovereignty** — LiteLLM proxy routes to Huawei Cloud MaaS; inference stays in-country | **数据不出境** —— LiteLLM proxy 转发到华为云 MaaS，模型推理在境内完成 |
| 3 | **Human-AI Collaboration** — Low confidence auto-suspends for human review, never forces wrong results | **人机协同** —— 低置信度自动挂起等人工，不硬塞错误结果 |
| 4 | **Progressive Enhancement** — Each node can start as a simple function, upgrade to sub-agent later | **渐进增强** —— 每个节点现在可以是简单函数，未来可升级为 sub-agent |

---

## 2. Architecture Overview / 架构总览

### 2.1 System Architecture / 系统架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│              PGD Agent System Architecture / 系统架构               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │ Frontend │───▶│  FastAPI     │───▶│  LangGraph StateGraph   │  │
│  │ 前端/UI  │    │  (api_server)│    │  (pgd_graph.py)         │  │
│  │ Streamlit│◀───│  :8000       │◀───│  核心状态图              │  │
│  └──────────┘    └──────────────┘    └──────┬───────────────────┘  │
│                                              │                     │
│                    ┌─────────────────────────┼────────────────┐    │
│                    │     Node Layer 节点层                    │    │
│                    │  ┌─────┐ ┌────────┐ ┌──────┐ ┌───────┐ │    │
│                    │  │ OCR │→│Classify│→│Review│→│Retain │ │    │
│                    │  └─────┘ └────────┘ └──────┘ └───────┘ │    │
│                    │                         │  ┌───────────┐ │    │
│                    │                         └─▶│ BuildFUID │ │    │
│                    │                            └───────────┘ │    │
│                    └─────────────────────────────────────────┘    │
│                                              │                     │
│  ┌───────────────────────────────────────────┼─────────────────┐  │
│  │        Tool Layer 工具层 (tools.py)       │                  │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ │ ┌────────────┐  │  │
│  │  │OCR Tool  │ │TRD Query │ │Retention │ │ │FUID Gen    │  │  │
│  │  │华为云OCR │ │TRD表查询 │ │Period查询│ │ │UUID规则    │  │  │
│  │  └──────────┘ └──────────┘ └──────────┘ │ └────────────┘  │  │
│  └───────────────────────────────────────────┴─────────────────┘  │
│                                              │                     │
│  ┌───────────────────────────────────────────┴─────────────────┐  │
│  │     Model Layer 模型层 (LiteLLM Proxy :4000)                │  │
│  │  ┌──────────────────────────────────────────────────────┐   │  │
│  │  │  litellm_config.yaml                                  │   │  │
│  │  │  ┌────────────┐  ┌────────────┐  ┌───────────────┐  │   │  │
│  │  │  │  GLM-5.1   │  │  DeepSeek  │  │  (extensible) │  │   │  │
│  │  │  │  华为云MaaS│  │  华为云MaaS│  │  可扩展更多   │  │   │  │
│  │  │  └────────────┘  └────────────┘  └───────────────┘  │   │  │
│  │  └──────────────────────────────────────────────────────┘   │  │
│  └─────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │     Persistence Layer 持久化层                               │  │
│  │  ┌────────────────┐  ┌─────────────────────────────────┐   │  │
│  │  │  MemorySaver   │  │  PostgresSaver (华为云 RDS)     │   │  │
│  │  │  开发/演示      │  │  生产，checkpoint 持久化        │   │  │
│  │  └────────────────┘  └─────────────────────────────────┘   │  │
│  └─────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 Data Flow / 数据流架构

```
Input Layer 输入层          Processing Layer 处理层              Output Layer 输出层
──────────────              ──────────────────                  ────────────────

┌──────────┐         ┌──────────────────────────────────────────┐
│ PDF/Image │────────▶│         PGDState Flow 状态流转          │────────▶┌────────────┐
│ file_path │         │                                        │         │ FUID Record│
└──────────┘         │  file_path → ocr_text → classification  │         │ fuid_record│
                     │  → confidence → review_decision          │         └────────────┘
                     │  → retention_period → fuid_record       │
                     │                                        │
                     │  processing_log (audit trail 审计日志)  │────────▶┌────────────┐
                     └──────────────────────────────────────────┘         │ Audit Log  │
                                                                         │ 审计日志   │
                                                                         └────────────┘
```

---

## 3. Core Flow / 核心流程图

### 3.1 LangGraph State Graph (Main Flow) / LangGraph 状态图（主流程）

```
                    ┌─────────────────────────────────────────┐
                    │      PGD Agent Main Flow 主流程         │
                    └─────────────────────────────────────────┘

    ┌──────┐
    │START │
    └──┬───┘
       │
       ▼
    ┌──────────────────────────────────────────────────────┐
    │              OCR Node / OCR 节点                     │
    │  Input 输入: file_path                               │
    │  Process 处理: Call Huawei Cloud OCR API / 调用华为云 │
    │  Output 输出: ocr_text                               │
    │  Log 日志: "OCR complete, N chars / OCR完成，N字符"  │
    └──────────────────────┬───────────────────────────────┘
                           │
                           ▼
    ┌──────────────────────────────────────────────────────┐
    │          Classify Node / 分类节点                    │
    │  Input 输入: ocr_text                               │
    │  Process 处理: LLM classifies + confidence / LLM分类 │
    │  Output 输出: classification, confidence             │
    │  Log 日志: "Classified as X, conf Y / 分类为X，Y"   │
    └──────────────────────┬───────────────────────────────┘
                           │
                    ┌──────┴──────┐
                    │ Conditional  │
                    │ 条件分支     │
                    │ conf ≥ 0.7? │
                    └──────┬──────┘
                     ╱           ╲
                   Yes           No
                   是             否
                  ╱               ╲
                 ▼                 ▼
    ┌──────────────────┐  ┌──────────────────────────────────┐
    │ Retention Node   │  │    Human Review Node            │
    │ 保管期限节点     │  │    人工复核节点                  │
    │ (high conf 直通) │  │    Input: ocr_text, class, conf │
    │                  │  │    Process: interrupt() 挂起     │
    │                  │  │    Wait for human / 等待人工     │
    │                  │  │    Output: review_decision,      │
    │                  │  │      corrected_classification    │
    │                  │  └──────────────┬───────────────────┘
    │                  │                 │
    │                  │          ┌──────┴──────┐
    │                  │          │ Review Result│
    │                  │          │ 复核结果     │
    │                  │          └──────┬──────┘
    │                  │       ╱     │     ╲
    │                  │  approve  reclassify  reject
    │                  │  认可     修正分类    打回
    │                  │     ╲       │       ╱
    │                  │      ▼      ▼      ▼
    │                  │  Retention Retention  OCR
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────────────────────────────────────────┐
    │          Retention Node / 保管期限节点               │
    │  Input 输入: classification                          │
    │  Process 处理: Query TRD table / 查TRD表            │
    │  Output 输出: retention_period                       │
    │  Log 日志: "Retention: X years / 保管期限: X年"     │
    └──────────────────────┬───────────────────────────────┘
                           │
                           ▼
    ┌──────────────────────────────────────────────────────┐
    │        Build FUID Node / FUID生成节点               │
    │  Input 输入: classification, retention_period        │
    │  Process 处理: Generate FUID / 生成唯一标识         │
    │  Output 输出: fuid_record                            │
    │  Log 日志: "FUID generated / FUID生成完成"          │
    └──────────────────────┬───────────────────────────────┘
                           │
                           ▼
                      ┌─────────┐
                      │   END   │
                      └─────────┘
```

### 3.2 Conditional Routing Logic / 条件路由逻辑

```
route_after_classify:
┌─────────────────────────────────────────────────────────┐
│  EN: if confidence >= 0.7 → "retention" (high, auto)    │
│      else              → "human_review" (low, human)     │
│                                                         │
│  CN: if confidence >= 0.7 → "retention" (高置信度直通)   │
│      else              → "human_review" (低置信度转人工) │
└─────────────────────────────────────────────────────────┘

route_after_review:
┌─────────────────────────────────────────────────────────┐
│  EN: approve    → "retention" (human approves, continue) │
│      reclassify → "retention" (corrected, continue)      │
│      reject     → "ocr"       (send back, redo OCR)      │
│                                                         │
│  CN: approve    → "retention" (人工认可，继续)           │
│      reclassify → "retention" (修正分类，继续)           │
│      reject     → "ocr"       (打回，重新OCR)            │
└─────────────────────────────────────────────────────────┘
```

---

## 4. State Model / 状态模型详解

### 4.1 PGDState Fields / PGDState 字段说明

```python
class PGDState(TypedDict):
    # ── Input / 输入 ──
    file_path: str                    # File path / 待处理档案的文件路径

    # ── OCR Stage / OCR 阶段 ──
    ocr_text: str                     # Extracted text / OCR 提取的文本内容

    # ── Classification Stage / 分类阶段 ──
    classification: str               # Category / 文档分类结果（如 "Acta de Concejo"）
    confidence: float                 # Confidence [0.0, 1.0] / 分类置信度

    # ── Human Review Stage / 人工复核阶段 ──
    review_decision: str              # "approve" | "reclassify" | "reject"
    corrected_classification: str     # Human correction / 人工修正后的分类

    # ── Retention Stage / 保管期限阶段 ──
    retention_period: str             # e.g. "15 años", "Conservación total" / 保管期限

    # ── FUID Stage / FUID 生成阶段 ──
    fuid_record: dict                 # Complete FUID record / 完整的 FUID 记录

    # ── Audit / 审计 ──
    processing_log: Annotated[list[str], add]  # Append-only log / 全流程日志（只追加）
```

### 4.2 State Transition Timeline / 状态流转时序

```
Time 时间 ──────────────────────────────────────────────────────▶

file_path ──●
ocr_text ──────────●
classification ─────────────●
confidence ─────────────────●
review_decision ────────────────────● (only low-confidence path / 仅低置信度路径)
corrected_classification ───────────● (only reclassify / 仅 reclassify 路径)
retention_period ─────────────────────────────●
fuid_record ──────────────────────────────────────────●
processing_log ──●───●───●───●───●───● (appended each step / 每步追加)
```

---

## 5. Code Structure / 关键代码结构

### 5.1 File Responsibilities / 文件职责

```
02-langgraph-litellm-prod/
├── litellm_config.yaml      # Model gateway config / 模型网关配置（华为云 MaaS endpoint）
├── state.py                  # PGDState definition / 状态定义
├── tools.py                  # Tool functions / 工具函数（OCR、TRD 查询、FUID 生成）
├── nodes.py                  # LangGraph nodes / 节点（每个节点调用工具 + 更新状态）
├── pgd_graph.py              # State graph assembly / 状态图组装（核心：定义节点 + 边 + 条件路由）
├── api_server.py             # FastAPI service / FastAPI 服务（LangServe 集成）
├── interrupt_demo_standalone.py  # Human-in-the-loop demo / 独立演示
├── app.py                    # Streamlit frontend / Streamlit 前端
└── .env                      # Environment vars / 环境变量（API keys、DB URI）
```

### 5.2 Dependency Graph / 依赖关系

```
pgd_graph.py
    ├── state.py          (PGDState)
    └── nodes.py          (node functions / 节点函数)
        └── tools.py      (tool implementations / 工具实现)
            └── litellm   (model calls / 模型调用)

api_server.py
    └── pgd_graph.py      (compiled graph / 编译后的图)

app.py (Streamlit)
    └── pgd_graph.py      (compiled graph / 编译后的图)
```

### 5.3 LiteLLM Configuration / LiteLLM 配置

```yaml
model_list:
  - model_name: glm-5.1              # External unified name / 对外统一名称
    litellm_params:
      model: openai/glm-5.1          # LiteLLM internal openai-compat / 内部用 openai 兼容协议
      api_base: https://maas.huawei...  # Huawei Cloud MaaS endpoint
      api_key: os.environ/HW_MaaS_KEY   # Read key from env / 从环境变量读密钥

  - model_name: deepseek
    litellm_params:
      model: openai/deepseek
      api_base: https://maas.huawei...
      api_key: os.environ/HW_MaaS_KEY
```

---

## 6. Human-in-the-Loop Mechanism / Human-in-the-Loop 机制

### 6.1 Interrupt-Resume Flow / 中断-恢复流程

```
┌─────────────────────────────────────────────────────────────┐
│           Human-in-the-Loop Flow / 中断-恢复流程             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. Classify node: confidence < 0.7 / 分类节点判定低置信度  │
│     │                                                       │
│     ▼                                                       │
│  2. Human Review node: interrupt() / 人工复核节点挂起       │
│     │  → Flow suspended, state saved to checkpoint          │
│     │  → 流程挂起，状态写入 checkpoint                      │
│     │  → Return to caller, await human input               │
│     │  → 返回给调用方，等待人工输入                         │
│     │                                                       │
│     ▼                                                       │
│  3. Human reviews in UI/terminal / 人工在 UI/终端查看结果    │
│     │  → Input review_decision: approve/reclassify/reject   │
│     │  → 输入复核决定：认可/修正/打回                       │
│     │  → Optional: corrected_classification                 │
│     │  → 可选：修正后的分类                                 │
│     │                                                       │
│     ▼                                                       │
│  4. Call Command(resume=review_input) / 恢复流程             │
│     │  → Restore state from checkpoint / 从 checkpoint 恢复 │
│     │  → Route to next node based on decision               │
│     │  → 根据复核决定路由到下一节点                         │
│     │                                                       │
│     ▼                                                       │
│  5. Flow continues (retention or back to ocr)               │
│     流程继续（保管期限 或 回到 OCR）                        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 6.2 Checkpoint Persistence / Checkpoint 持久化

| Environment / 环境 | Checkpointer | Characteristics / 特点 |
|---|---|---|
| Dev / Demo 开发/演示 | `MemorySaver` | In-memory, lost on restart, suspended tasks not persisted / 内存存储，重启丢失 |
| Production / 生产 | `PostgresSaver` | Huawei Cloud RDS, survives restart, suspended tasks persisted / 华为云 RDS，重启不丢 |

---

## 7. Deployment Architecture / 部署架构

### 7.1 Production Deployment / 生产部署图

```
┌───────────────────────────────────────────────────────────────────┐
│                  Huawei Cloud CCE (K8s) / 华为云 CCE              │
│                                                                   │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │  PGD Agent Pod  │  │  LiteLLM Pod    │  │  PGD DB Pod     │  │
│  │  (FastAPI       │  │  (Model Gateway │  │  (PostgreSQL    │  │
│  │   :8000)        │──│   :4000)        │  │   checkpoint)   │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
│           │                    │                      │           │
│           │                    ▼                      │           │
│           │           ┌─────────────────┐            │           │
│           │           │  Huawei Cloud   │            │           │
│           │           │  MaaS           │            │           │
│           │           │  (GLM-5.1 /     │            │           │
│           │           │   DeepSeek)     │            │           │
│           │           └─────────────────┘            │           │
│           │                                          │           │
│           └──────────────────────────────────────────┘           │
│                      (RDS for PostgreSQL)                         │
│                                                                   │
│  ┌─────────────────┐  ┌─────────────────┐                       │
│  │  OCR Service    │  │  Frontend Pod   │                       │
│  │  (Huawei OCR)  │  │  (Streamlit/    │                       │
│  │  华为云OCR服务  │  │   React)        │                       │
│  └─────────────────┘  └─────────────────┘                       │
│                                                                   │
└───────────────────────────────────────────────────────────────────┘
```

### 7.2 Startup Sequence / 启动顺序

```bash
# 1. Start LiteLLM model gateway / 启动模型网关
litellm --config litellm_config.yaml --port 4000

# 2. Start API server / 启动 API 服务
uvicorn api_server:app --host 0.0.0.0 --port 8000

# 3. (Optional) Start Streamlit frontend / (可选) 启动前端
streamlit run app.py
```

---

## 8. Extension Roadmap / 扩展路线图

### 8.1 Node Upgrade Path / 节点升级路径

```
Current (v0) 当前               Near-term (v1) 近期              Long-term (v2) 远期
────────────                    ──────────────                   ────────────────

ocr_node (function)    →    ocr_agent (sub-agent)    →    ocr_agent + multi-model vote
classify_node (1 LLM)  →    classify_agent (multi-turn) →  classify_agent + RAG(TRD)
retention_node (lookup)→    retention_agent (reasoning)→   retention_agent + legal KB
build_fuid_node (rule) →    build_fuid_agent          →    build_fuid_agent + blockchain
```

### 8.2 New Business Nodes / 新业务节点

```
Current flow 当前流程:  OCR → Classify → [Review] → Retention → BuildFUID

New nodes 可新增:
  ├── PQRS Node       (Citizen complaints/requests/suggestions/claims / 市民投诉处理)
  ├── Transferencia   (Document transfer / 档案移交流程)
  ├── Disposición     (Document disposal: destroy/transfer/digitize / 档案处置)
  └── Firma Node      (Electronic signature verification / 电子签名验证)
```

---

## 9. Key Configuration / 关键配置项

### 9.1 Environment Variables / 环境变量

| Variable / 变量 | Purpose / 用途 | Example / 示例 |
|---|---|---|
| `HW_MaaS_KEY` | Huawei Cloud MaaS API key / MaaS API 密钥 | `sk-xxxx` |
| `PGD_DB_URI` | PostgreSQL connection string (prod) / 连接串 | `postgresql://user:pass@rds:5432/pgd` |
| `LITELLM_LOG` | LiteLLM log level / 日志级别 | `DEBUG` |

### 9.2 Key Parameters / 关键参数

| Parameter / 参数 | Value / 当前值 | Description / 说明 |
|---|---|---|
| Confidence threshold / 置信度阈值 | 0.7 | Below → human review / 低于此值转人工 |
| Redo limit / 重做上限 | 3 | Max OCR retries on reject / 最多重做次数 |
| thread_id | `doc-{filename}` | Checkpoint partition key / checkpoint 分区键 |

---

## 10. Practice Checklist / 实践检查清单

| # | Item / 检查项 |
|---|---|
| 1 | ☐ LiteLLM proxy started and connected to Huawei Cloud MaaS / LiteLLM 已连通华为云 |
| 2 | ☐ `HW_MaaS_KEY` environment variable set / 环境变量已设置 |
| 3 | ☐ OCR tool replaced from mock to real Huawei Cloud OCR API / OCR 已替换为真实 API |
| 4 | ☐ TRD table populated with client's actual data / TRD 表已填入客户实际数据 |
| 5 | ☐ Confidence threshold confirmed with client / 置信度阈值已与客户确认 |
| 6 | ☐ Checkpointer switched to PostgresSaver / 已切换为 PostgresSaver |
| 7 | ☐ Human review UI integrated (Streamlit or React) / 人工复核 UI 已对接 |
| 8 | ☐ Audit logs connected to client's logging system / 审计日志已接入客户系统 |
| 9 | ☐ FUID generation rules aligned with client's document standards / FUID 规则已对齐 |
| 10 | ☐ Load testing completed (concurrency, long docs, low-quality scans) / 压测已完成 |
