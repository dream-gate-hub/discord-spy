# Discord Spy

## 1. Identity

- **What it is:** Discord 频道消息监控机器人，使用 AI 过滤并生成结构化日报推送到飞书。
- **Purpose:** 从 Discord 社区消息中自动识别有价值的信号（bug、流失风险、功能请求等），按产品分组整理为每日日报，减少碎片化推送对飞书群的干扰。

## 2. High-Level Description

Discord Spy 通过 `discord.py-self` 监听指定 Discord 频道的消息，使用 pydantic-ai Agent（OpenAI 兼容接口）进行实时 AI 过滤。命中过滤条件的消息存入 SQLite 数据库，而非立即推送。每日 UTC+8 09:00，定时调度器触发日报生成流程：从数据库取出未报告消息，由高智力模型（默认 claude-opus-4.6 via OpenRouter）整理成按产品分组的结构化日报，通过飞书 Webhook 发送交互卡片。

核心流程：Discord 消息 -> AI 实时过滤 -> SQLite 存储 -> 定时日报生成 -> 飞书推送。

## 3. Tech Stack

- **Language:** Python 3.13+
- **Package Manager:** uv
- **Discord:** discord.py-self (self-bot)
- **AI:** pydantic-ai (OpenAI-compatible provider)
- **Database:** SQLite via aiosqlite
- **HTTP:** httpx (async)
- **Config:** python-dotenv + dataclass
- **Entry Point:** `discord-spy` CLI (`src/discord_spy/main.py:main`)
