# Ollama 多用户对话服务（对照学习版）

按 `third_stage-main` 那份作业的**接口形态**重做的一版，模型只走 **Ollama**，方便和它逐行对照：同样的 `user_id + session_id` 双键、同样的 `/api/v1/chat`、同样的历史查询与清理路径、同样的 SQLite 持久化与 `used_examples` 回显。

和它并存于 `zuoye\20261127\` 下：

```
20261127\
├── fastapi_chat\        # 之前那版：LCEL 链 + 内存记忆 + 流式 + 可换云端模型
└── chat_demo_ollama\    # 本版：Ollama only + SQLite 持久化 + 按对方接口
```

## 与对方项目的相同点

| 项目 | 说明 |
| --- | --- |
| 接口路径 | `POST /api/v1/chat`、`GET/DELETE /api/v1/users/{user_id}/sessions/{session_id}/history`、`GET /health` |
| 请求/响应字段 | `user_id / session_id / message`，返回 `reply / used_examples / history_messages_used`，历史带 `created_at` |
| 记忆存储 | SQLite 单表 `chat_messages`，`(user_id, session_id, id)` 复合索引，WAL 模式，一问一答同事务写入 |
| 历史注入 | 每次取最近 N 条（默认 20），反转成时间正序后塞进 `MessagesPlaceholder` |
| 提示词 | 系统规则 + 语义相似示例 + 格式示例 + 历史 + 当前问题，用的是 `FewShotPromptTemplate` / `FewShotChatMessagePromptTemplate` / `MessagesPlaceholder` 全套 |
| 并发安全 | 每个 `(user_id, session_id)` 一把 `asyncio.Lock`；SQLite 与 embedding 这类同步调用统一 `asyncio.to_thread` 丢线程池 |
| 层间契约 | 仓储用 `Protocol` 定义接口，路由用 `Depends` 注入服务，`main.py` 里做组合根 |
| 错误映射 | 模型/选例失败收敛成领域异常，HTTP 层返回 **503** |

## 与对方项目的不同点（我做了取舍的地方）

| 项目 | 对方 | 本版 | 为什么 |
| --- | --- | --- | --- |
| 语义选例 | 直接构造，Ollama embedding 不可用则启动失败 | 失败自动降级为"固定取前 k 条"，并打印警告 | 少一个启动就挂的坑，答辩现场更稳 |
| 模型模式 | 只 Ollama | 增加 `LLM_MODE=echo` 离线回声模式 | 没有 Ollama / 没网时也能把接口、库、隔离逻辑跑通，正式演示切回 `ollama` 即可 |
| 依赖安装 | `uv sync`（但仓库里缺 pyproject.toml） | `requirements.txt` + venv | 拿来就能装，不依赖包管理器约定 |
| 额外能力 | 无 | Dockerfile、冒烟测试脚本、控制台客户端（对方也有 console，本版命令一致） | 部署与验证更方便 |
| 数据文件 | `data/*.sqlite3` 连同 `-wal/-shm` 一起提交 | `.gitignore` 排除 | 避免把运行数据、真实对话内容带进仓库 |

## 目录结构

```
chat_demo_ollama/
├── app/
│   ├── config.py      # 环境变量配置（Ollama 地址、模型、DB 路径、历史条数…）
│   ├── schemas.py     # 请求/响应模型，字段名与对方一致
│   ├── memory.py      # SQLite 仓储（Protocol + 实现）
│   ├── prompts.py     # 系统规则、示例库、选例器、提示词构建
│   ├── llm.py         # ChatOllama 工厂 + 离线 echo 模型
│   ├── service.py     # 对话编排：锁、读历史、生成、写回
│   ├── routes.py      # 三个业务接口 + 依赖注入
│   └── main.py        # 应用工厂、lifespan、/health
├── scripts/smoke_test.py   # 冒烟测试（隔离、持久化、清空）
├── console_chat.py         # 终端聊天客户端
├── requirements.txt
├── .env.example
├── Dockerfile
└── README.md
```

## 环境准备

```powershell
# 1. 安装依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 拉模型（对话 + 向量，语义选例要用后者）
ollama pull qwen3:8b
ollama pull qwen3-embedding:0.6b

# 3. 确认 Ollama 在线
Invoke-RestMethod http://localhost:11434/api/tags

# 4. 配置
copy .env.example .env
```

## 启动

```powershell
# 服务
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 另开一个终端，终端里聊天（可选）
.\.venv\Scripts\python.exe console_chat.py --user alice --session project-a
```

接口文档：`http://127.0.0.1:8000/docs`

## 接口示例

```powershell
# 第一轮
$body = @{ user_id = "alice"; session_id = "project-a"; message = "请记住：我正在学 FastAPI。" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))

# 第二轮（同 user_id + session_id，模型就能记得）
$body = @{ user_id = "alice"; session_id = "project-a"; message = "我刚才说我在学什么？" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))

# 查历史 / 清历史
Invoke-RestMethod http://127.0.0.1:8000/api/v1/users/alice/sessions/project-a/history
Invoke-RestMethod -Method Delete http://127.0.0.1:8000/api/v1/users/alice/sessions/project-a/history
```

> PowerShell 发中文必须用 `UTF8.GetBytes`，否则中文会变成乱码 POST 出去，这是最常见的一个坑。

## 配置

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `LLM_MODE` | `ollama` | `ollama` 真实调用；`echo` 离线回声（本机联调） |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama 地址 |
| `CHAT_MODEL` | `qwen3:8b` | 对话模型（对方的 README 用 `qwen3.5:9b`，按你机器上有的改） |
| `EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | 语义选例用的向量模型 |
| `TEMPERATURE` / `TOP_P` | 0.2 / 0.9 | 生成参数 |
| `NUM_CTX` | 32768 | 上下文窗口，要装得下 system + 示例 + 历史 |
| `MAX_OUTPUT_TOKENS` | 1024 | 单次回答上限 |
| `MEMORY_DB_PATH` | `data/chat_memory.sqlite3` | SQLite 文件位置 |
| `HISTORY_LIMIT` | 20 | 每轮注入的历史条数上限 |
| `SEMANTIC_EXAMPLES` | true | 关掉则固定取前 N 条示例（没有向量模型时建议关） |
| `SEMANTIC_EXAMPLE_COUNT` | 2 | 每次选几条示例 |
| `APP_HOST` / `APP_PORT` | 127.0.0.1 / 8000 | 监听地址 |

## 没有 Ollama 也能验证接口：离线 echo 模式

```powershell
$env:LLM_MODE = "echo"
$env:SEMANTIC_EXAMPLES = "false"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8020
.\.venv\Scripts\python.exe scripts\smoke_test.py
```

echo 模型会把你说的话原样回显，并报出"本轮注入了几条消息"，可以直观看到记忆有没有生效。

## 本版实测记录（echo 模式，2026-11-29）

```
[1] /health -> {'status': 'ok', 'chat_model': 'qwen3:8b', ...}
[2] alice 第一轮：历史 0 条，选例 2 条
[3] alice 第二轮：历史 2 条（上一轮的一问一答被注入）
[4] bob 同会话名 s1：历史 0 条（同会话名不同用户，隔离生效）
[5] alice 历史共 4 条：['user', 'assistant', 'user', 'assistant']
[6] 清空 alice/s1 -> deleted_messages: 4
[7] 清空后再查 -> 0 条
```

另外验证了：
- **重启不丢**：停掉进程再起，`bob/s1` 里的 2 条历史仍在（SQLite 落盘生效）。
- **503 映射**：`LLM_MODE=ollama` 但机器上没有 Ollama 时，`POST /api/v1/chat` 返回
  `503 {"detail": "模型服务暂时不可用，请确认 Ollama 已启动且模型名称正确。"}`。

## 已知边界

1. 没有做流式（对方也没有）。要加的话：给 `ChatService` 加一个 `astream` 方法，路由换成 `StreamingResponse`。
2. `history_limit` 限制的是"注入提示词"的条数，不是"保留"的条数；数据库里是全量历史。想删旧数据要另外做归档。
3. 没做鉴权，`user_id` 由客户端自报，公网部署需要换成登录态或 Token 里的用户身份。
4. 单进程 SQLite 够用；多 worker / 多机部署时应换成 Redis 或独立数据库服务。
