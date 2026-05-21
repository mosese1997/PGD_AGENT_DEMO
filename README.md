# 实验二：LangGraph + LiteLLM 生产架构雏形

这是你 PGD 项目的**生产架构起点**。设计目标：
- 接华为云 MaaS（GLM-5.1 / DeepSeek-V3.2），数据不出境
- 流程显式画成状态图，可视化、可审计（政府客户刚需）
- 留好扩展点，未来从单流程长成多 sub-agent
- 内置 human-in-the-loop（低置信度转人工复核）

## 架构总览

```
                    ┌──────────────────┐
   输入：扫描件路径    │   LiteLLM Proxy   │  ← 模型网关
        │            │  华为云 MaaS 接入  │
        ▼            └────────┬─────────┘
   ┌─────────────────────────┼──────────────────────┐
   │              LangGraph StateGraph                │
   │                                                  │
   │  [ocr] → [classify] → 置信度判断 ─┬─ 高 → [retention] → [build_fuid] → END
   │                                  └─ 低 → [human_review] ──┘
   │                                                  │
   └──────────────────────────────────────────────────┘
              ↑ 全程状态(PGDState)在节点间流转
```

每个**节点(node)** 是一个处理步骤；未来要拆 sub-agent 时，
一个节点可以替换成一个完整的子 agent（自带工具和循环），
图结构不用动——这就是为什么用 LangGraph：**扩展时改局部，不动全局**。

## 为什么这样设计能长成多 sub-agent

现在每个节点是个函数。等业务复杂了：
- `classify` 节点 → 换成「分类 sub-agent」(自己有 TRD 向量检索、规则引擎等多个工具)
- `ocr` 节点 → 换成「文档处理 sub-agent」(华为云 OCR + PaddleOCR fallback + 图像预处理)
- 新增 `[pqrsd]`、`[transferencia]` 等业务节点，挂到图上

图的骨架(状态流转、checkpoint、人工复核)完全复用。

## 安装

```bash
pip install langgraph langchain-openai litellm
```

## 配置华为云 MaaS（关键）

### 1. 启动 LiteLLM Proxy

编辑 `litellm_config.yaml` 填入你的华为云 MaaS endpoint 和 key，然后：

```bash
litellm --config litellm_config.yaml --port 4000
```

### 2. 验证 proxy 通了

```bash
curl http://localhost:4000/v1/models -H "Authorization: Bearer sk-pgd-local-key"
```

### 3. 运行主程序

```bash
python pgd_graph.py
```

## 文件说明

| 文件 | 作用 |
|---|---|
| `litellm_config.yaml` | LiteLLM 配置，把华为云 MaaS 封装成 OpenAI 格式 |
| `state.py` | 定义全流程共享状态 PGDState |
| `tools.py` | 工具实现（OCR、TRD 分类、保管期限、FUID） |
| `pgd_graph.py` | LangGraph 状态图 + 节点逻辑（核心） |
| `nodes.py` | 各节点的具体处理函数 |

## 下一步扩展建议

1. 把 `tools.py` 里的假 OCR 换成真的华为云 OCR API 调用
2. TRD 分类接入你客户机构的真实 TRD 表（向量化存 GaussDB）
3. 加 Langfuse 做 observability（政府审计要）
4. checkpoint 存到 PostgreSQL（现在用内存，重启会丢）
5. 把高频节点拆成独立 sub-agent
