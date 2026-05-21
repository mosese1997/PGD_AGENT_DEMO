# PGD Agent Flow & Architecture Diagrams / 流程图与架构图 (Mermaid)

> Renderable in GitHub, Notion, VS Code Mermaid plugin.
>
> 可在 GitHub、Notion、VS Code Mermaid 插件中直接渲染。

---

## 1. LangGraph Main Flow / LangGraph 主流程图

```mermaid
flowchart TD
    START([START]) --> OCR

    subgraph OCR_Node["OCR Node / OCR 节点"]
        OCR["OCR Node<br/>Extract text / 提取文本"] --> |ocr_text| CLASSIFY
    end

    subgraph Classify_Node["Classify Node / 分类节点"]
        CLASSIFY["Classify Node<br/>LLM classify + confidence<br/>LLM 分类 + 置信度"] --> |classification, confidence| ROUTE1{"confidence ≥ 0.7?"}
    end

    ROUTE1 -->|"Yes 是"| RETENTION
    ROUTE1 -->|"No 否"| HUMAN_REVIEW

    subgraph Review_Node["Human Review / 人工复核"]
        HUMAN_REVIEW["Human Review Node<br/>interrupt() suspend / 挂起"] --> |"await human<br/>等待人工"| REVIEW_INPUT[/"Human Input 人工输入<br/>approve/reclassify/reject"/]
        REVIEW_INPUT --> ROUTE2{"review_decision<br/>复核决定?"}
    end

    ROUTE2 -->|approve 认可| RETENTION
    ROUTE2 -->|reclassify 修正| RETENTION
    ROUTE2 -->|reject 打回| OCR

    subgraph Retain_FUID["Retention + FUID / 保管期限 + FUID"]
        RETENTION["Retention Node<br/>Query TRD table / 查TRD表"] --> |retention_period| BUILD_FUID
        BUILD_FUID["Build FUID Node<br/>Generate identifier / 生成标识"] --> END([END])
    end

    style OCR fill:#4A90D9,color:#fff
    style CLASSIFY fill:#7B68EE,color:#fff
    style HUMAN_REVIEW fill:#FF6B6B,color:#fff
    style RETENTION fill:#2ECC71,color:#fff
    style BUILD_FUID fill:#F39C12,color:#fff
    style ROUTE1 fill:#E8E8E8,color:#333
    style ROUTE2 fill:#E8E8E8,color:#333
```

---

## 2. System Architecture / 系统架构图

```mermaid
graph TB
    subgraph Frontend_Layer["Frontend Layer / 前端层"]
        UI["Streamlit / React UI<br/>前端界面"]
    end

    subgraph API_Layer["API Layer / API层"]
        FASTAPI["FastAPI<br/>api_server.py :8000"]
    end

    subgraph Agent_Layer["Agent Layer / Agent层"]
        LANGGRAPH["LangGraph StateGraph<br/>pgd_graph.py<br/>核心状态图"]
        OCR_N["OCR Node<br/>OCR 节点"]
        CLS_N["Classify Node<br/>分类节点"]
        HR_N["Human Review<br/>人工复核"]
        RET_N["Retention Node<br/>保管期限节点"]
        FUID_N["Build FUID<br/>FUID 生成"]
    end

    subgraph Tool_Layer["Tool Layer / 工具层"]
        OCR_TOOL["OCR Tool<br/>华为云 OCR API"]
        TRD_TOOL["TRD Query<br/>TRD 表查询"]
        FUID_TOOL["FUID Generator<br/>UUID 规则生成"]
    end

    subgraph Model_Layer["Model Layer / 模型层"]
        LITELLM["LiteLLM Proxy :4000<br/>模型网关"]
        GLM["GLM-5.1<br/>华为云 MaaS"]
        DS["DeepSeek<br/>华为云 MaaS"]
    end

    subgraph Persistence_Layer["Persistence Layer / 持久化层"]
        MEM["MemorySaver<br/>开发/演示"]
        PG["PostgresSaver<br/>华为云 RDS 生产"]
    end

    UI -->|"HTTP"| FASTAPI
    FASTAPI --> LANGGRAPH
    LANGGRAPH --> OCR_N & CLS_N & HR_N & RET_N & FUID_N
    OCR_N --> OCR_TOOL
    CLS_N --> LITELLM
    RET_N --> TRD_TOOL
    FUID_N --> FUID_TOOL
    LITELLM --> GLM & DS
    LANGGRAPH --> MEM & PG

    style UI fill:#61DAFB,color:#333
    style FASTAPI fill:#009688,color:#fff
    style LANGGRAPH fill:#4A90D9,color:#fff
    style LITELLM fill:#FF9800,color:#fff
    style GLM fill:#E91E63,color:#fff
    style DS fill:#9C27B0,color:#fff
    style PG fill:#336791,color:#fff
```

---

## 3. Human-in-the-Loop Sequence / Human-in-the-Loop 时序图

```mermaid
sequenceDiagram
    participant User as User/Frontend<br/>用户/前端
    participant API as FastAPI
    participant Graph as LangGraph
    participant CP as Checkpoint
    participant MaaS as Huawei Cloud MaaS<br/>华为云 MaaS

    User->>API: Submit document / 提交档案 (file_path)
    API->>Graph: invoke(initial_state)

    Graph->>Graph: OCR Node (extract text / 提取文本)
    Graph->>Maas: Classify Node (LLM classify / LLM 分类)
    MaaS-->>Graph: classification + confidence

    alt confidence < 0.7 (low / 低置信度)
        Graph->>CP: Save checkpoint (suspend / 挂起)
        Graph-->>API: interrupt (await human / 等待人工)
        API-->>User: Return classification, request review / 返回分类，请求复核

        User->>User: Human reviews / 人工审核
        User->>API: Submit review / 提交复核 (approve/reclassify/reject)
        API->>Graph: Command(resume=review_input)
        Graph->>CP: Restore checkpoint / 恢复检查点

        alt reject (打回)
            Graph->>Graph: Back to OCR Node / 回到 OCR 重做
        else approve or reclassify (认可/修正)
            Graph->>Graph: Continue to Retention / 继续保管期限
        end
    else confidence ≥ 0.7 (high / 高置信度)
        Graph->>Graph: Direct to Retention / 直接进入保管期限
    end

    Graph->>Graph: Retention Node (query period / 查保管期限)
    Graph->>Graph: Build FUID Node (generate ID / 生成标识)
    Graph-->>API: final_state (with fuid_record / 含 FUID 记录)
    API-->>User: Return result / 返回处理结果
```

---

## 4. State Transition Diagram / 状态流转图

```mermaid
stateDiagram-v2
    [*] --> OCR: file_path

    OCR --> Classify: ocr_text
    Classify --> Retention: confidence ≥ 0.7<br/>高置信度直通
    Classify --> HumanReview: confidence < 0.7<br/>低置信度转人工

    HumanReview --> Retention: approve / reclassify<br/>认可 / 修正
    HumanReview --> OCR: reject (redo / 重做)

    Retention --> BuildFUID: retention_period
    BuildFUID --> [*]: fuid_record

    note right of OCR: Huawei Cloud OCR API<br/>华为云 OCR 服务
    note right of Classify: LLM classify + confidence<br/>LLM 分类 + 置信度
    note right of HumanReview: interrupt() suspend<br/>挂起等待人工
    note right of Retention: Query TRD table<br/>查 TRD 保管期限表
    note right of BuildFUID: Generate FUID by rules<br/>按规则生成 FUID
```

---

## 5. Deployment Architecture / 部署架构图

```mermaid
graph TB
    subgraph CCE["Huawei Cloud CCE (K8s) / 华为云 CCE 集群"]
        subgraph Frontend["Frontend / 前端"]
            FE_POD["Frontend Pod<br/>Streamlit / React<br/>前端 Pod"]
        end

        subgraph Backend["Backend / 后端"]
            API_POD["PGD Agent Pod<br/>FastAPI :8000<br/>Agent 服务"]
            LITELLM_POD["LiteLLM Pod<br/>Model Gateway :4000<br/>模型网关"]
        end

        subgraph Data["Data / 数据"]
            DB_POD["PGD DB<br/>PostgreSQL<br/>checkpoint 持久化"]
        end

        subgraph AI["AI Services / AI 服务"]
            OCR_SVC["Huawei Cloud OCR<br/>华为云 OCR 服务"]
            MaaS["Huawei Cloud MaaS<br/>GLM-5.1 / DeepSeek<br/>华为云模型服务"]
        end
    end

    FE_POD --> API_POD
    API_POD --> LITELLM_POD
    API_POD --> DB_POD
    LITELLM_POD --> MaaS
    API_POD --> OCR_SVC

    style CCE fill:#f0f0f0,color:#333
    style API_POD fill:#4A90D9,color:#fff
    style LITELLM_POD fill:#FF9800,color:#fff
    style MaaS fill:#E91E63,color:#fff
    style OCR_SVC fill:#2ECC71,color:#fff
    style DB_POD fill:#336791,color:#fff
```

---

## 6. Extension Roadmap / 扩展路线图

```mermaid
graph LR
    subgraph v0["v0 Current / 当前"]
        A1["OCR Function<br/>OCR 函数"] --> A2["Classify 1 LLM<br/>单 LLM 分类"] --> A3["Retention Lookup<br/>查表"] --> A4["FUID Rules<br/>规则生成"]
    end

    subgraph v1["v1 Near-term / 近期"]
        B1["OCR Agent<br/>OCR 子Agent"] --> B2["Classify Multi-turn<br/>多轮分类"] --> B3["Retention Reasoning<br/>推理"] --> B4["FUID Agent<br/>FUID Agent"]
    end

    subgraph v2["v2 Long-term / 远期"]
        C1["OCR + Multi-model Vote<br/>多模型投票"] --> C2["Classify + RAG<br/>RAG 增强"] --> C3["Retention + Legal KB<br/>法律知识库"] --> C4["FUID + Blockchain<br/>区块链存证"]
    end

    A1 -.->|"Upgrade 升级"| B1
    A2 -.->|"Upgrade 升级"| B2
    A3 -.->|"Upgrade 升级"| B3
    A4 -.->|"Upgrade 升级"| B4

    B1 -.->|"Upgrade 升级"| C1
    B2 -.->|"Upgrade 升级"| C2
    B3 -.->|"Upgrade 升级"| C3
    B4 -.->|"Upgrade 升级"| C4

    style v0 fill:#E8F5E9,color:#333
    style v1 fill:#FFF3E0,color:#333
    style v2 fill:#FCE4EC,color:#333
```

---

## 7. Data Flow Detail / 数据流详图

```mermaid
flowchart LR
    subgraph Input["Input / 输入"]
        FP["file_path<br/>文件路径"]
    end

    subgraph Processing["Processing / 处理"]
        OT["ocr_text<br/>OCR 文本"]
        CL["classification<br/>分类结果"]
        CF["confidence<br/>置信度"]
        RD["review_decision<br/>复核决定"]
        RP["retention_period<br/>保管期限"]
        FR["fuid_record<br/>FUID 记录"]
    end

    subgraph Audit["Audit / 审计"]
        PL["processing_log<br/>处理日志"]
    end

    FP --> OT --> CL --> CF
    CF --> RD
    CF --> RP
    RD --> RP
    RP --> FR

    OT --> PL
    CL --> PL
    CF --> PL
    RD --> PL
    RP --> PL
    FR --> PL

    style Input fill:#E3F2FD,color:#333
    style Processing fill:#FFF3E0,color:#333
    style Audit fill:#E8F5E9,color:#333
```
