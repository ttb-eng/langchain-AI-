# AI 私人厨师 (Personal Chef)

> 上传食材照片或输入食材清单，AI 智能识别并推荐食谱。

基于 LangChain + LangGraph 的 AI 代理应用，集成通义千问多模态大模型与 Tavily 搜索引擎，提供从食材识别到食谱推荐的完整流程。

---

## 项目结构

```
langchain/
├── app/                          # LangSmith 端 — 独立运行脚本
│   └── agents/
│       └── personal_chief.py     # LangChain Agent 定义 + 调用示例
│
├── app_fastapi/                  # FastAPI 端 — Web 服务
│   ├── api/v1/
│   │   ├── chat.py               # 聊天 API（流式响应 + 图片识别）
│   │   └── oss.py                # OSS 预签名上传（可选）
│   ├── common/
│   │   └── logger.py             # 日志配置
│   ├── models/
│   │   └── schemas.py            # Pydantic 数据模型
│   ├── static/
│   │   └── index.html            # 前端页面（单页应用）
│   └── main.py                   # FastAPI 入口
│
├── langgraph.json                 # LangGraph Cloud 配置
├── .env                           # 环境变量（API 密钥等）
└── .gitignore
```

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│                        前端 (index.html)                     │
│  图片上传 → base64 → JSON  →  流式渲染 markdown  ←  SSE     │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP POST /api/v1/chat/stream
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI 后端 (app_fastapi)                  │
│                                                             │
│   ┌──────────┐    ┌──────────────┐    ┌──────────────────┐  │
│   │ 图片识别  │───▶│  Prompt 组装  │───▶│  LangChain Agent  │  │
│   │ qwen-vl  │    │              │    │  qwen-plus       │  │
│   │ -plus    │    │              │    │  + TavilySearch  │  │
│   └──────────┘    └──────────────┘    └────────┬─────────┘  │
│                                                 │            │
│                                          ┌──────▼───────┐   │
│                                          │ MemorySaver  │   │
│                                          │ (对话历史)    │   │
│                                          └──────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## 工作流程

1. **食材输入** — 用户上传食材照片或文字描述
2. **图片识别** — 调用通义千问 VL 多模态模型识别食材种类、数量、新鲜度
3. **智能检索** — Agent 调用 Tavily 搜索引擎查找匹配菜谱
4. **评估排序** — 从营养价值和制作难度两个维度打分排序
5. **方案输出** — 返回结构化食谱报告（含做法、评分、推荐理由）

## 环境要求

- Python 3.10+
- 阿里云 DashScope API 密钥（通义千问模型）
- Tavily Search API 密钥（食谱搜索）

## 快速开始

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd langchain
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env` 填入你的密钥：

```ini
BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
API_KEY=your_dashscope_api_key

TAVILY_API_KEY=your_tavily_api_key

# LangSmith（可选，用于追踪调试）
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=your_langsmith_api_key
LANGCHAIN_PROJECT=lc-course

# OSS 阿里云对象存储（可选，用于图片上传）
OSS_ACCESS_KEY_ID=
OSS_ACCESS_KEY_SECRET=
OSS_BUCKET=
```

### 3. 运行方式

#### 方式 A：FastAPI Web 服务（推荐）

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python -m app_fastapi.main

# 浏览器打开
# http://127.0.0.1:8002
```

服务启动后访问 `http://127.0.0.1:8002` 即可使用前端界面。支持文字输入和图片上传两种交互方式。

#### 方式 B：LangSmith 端运行

```bash
# 直接运行独立 Agent 脚本
python -m app.agents.personal_chief
```

结合 LangSmith 可在 [smith.langchain.com](https://smith.langchain.com) 查看 Agent 调用链追踪。

#### 方式 C：LangGraph Cloud 部署

```bash
langgraph dev
```

参考 [langgraph.json](./langgraph.json) 配置文件。

## API 文档

### `POST /api/v1/chat/stream`

流式对话接口（SSE-like 纯文本流）。

**请求体：**

```json
{
  "prompt": "我有鸡蛋和西红柿，能做什么菜？",
  "thread_id": "user-session-1",
  "image": null
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `prompt` | string | 是 | 用户输入的文字 |
| `thread_id` | string | 否 | 对话会话 ID（默认 `"default"`） |
| `image` | string | 否 | 图片的 base64 数据 URL（如 `data:image/png;base64,...`） |

**响应：** `text/plain` 流式文本，逐块输出 AI 回复。

### `GET /api/v1/chat/messages?thread_id=xxx`

获取指定会话的历史消息。

**响应：**

```json
[
  {"role": "user", "content": "我有鸡蛋和西红柿"},
  {"role": "assistant", "content": "鸡蛋和西红柿是绝配！推荐您做..."}
]
```

### `DELETE /api/v1/chat/messages?thread_id=xxx`

清空指定会话的历史记录。

**响应：** `{"status": "ok"}`

### `GET /api/v1/oss/presign?filename=xxx`

获取 OSS 预签名上传 URL（需配置阿里云 OSS）。

## 技术栈

| 组件 | 技术 |
|------|------|
| AI 框架 | LangChain + LangGraph |
| 大语言模型 | 通义千问 qwen-plus（文本）、qwen-vl-plus（多模态） |
| 搜索引擎 | Tavily Search |
| Web 框架 | FastAPI + Uvicorn |
| 前端 | 纯 HTML/CSS/JS（无外部依赖） |
| 对话记忆 | LangGraph MemorySaver（内存级） |
| 可观测性 | LangSmith（可选） |
| 对象存储 | 阿里云 OSS（可选） |

## 注意事项

- **API 密钥**：DashScope 和 Tavily 密钥必须配置，否则服务无法正常使用
- **图片要求**：上传的图片最小尺寸需大于 10×10 像素
- **对话历史**：`MemorySaver` 存储在内存中，服务重启后历史将丢失
- **端口占用**：默认使用 8002 端口，可通过修改 `main.py` 调整

## License

MIT
