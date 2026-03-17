# Architecture of Message Pipeline

## 1. Identity

- **What it is:** 从 Discord 消息接收到飞书日报推送的端到端数据流。
- **Purpose:** 定义消息如何被监听、过滤、存储、聚合并最终作为日报发送。

## 2. Core Components

- `src/discord_spy/main.py` (`handle_message`, `main`): 应用入口，编排消息处理回调和并行任务启动。
- `src/discord_spy/discord_client.py` (`DiscordSpyClient`, `TokenManager`, `run_client`): Discord 消息监听，支持多 token 自动切换。
- `src/discord_spy/ai_filter.py` (`FilterResult`, `create_filter_agent`, `filter_message`): AI 消息过滤，基于 pydantic-ai Agent，返回 matched/summary/translation/tags。
- `src/discord_spy/database.py` (`init_db`, `save_message`, `get_unreported_messages`, `mark_as_reported`, `StoredMessage`): SQLite 异步存储层，管理消息生命周期。
- `src/discord_spy/scheduler.py` (`run_scheduler`, `_seconds_until_next_run`): asyncio 定时调度器，每日触发日报生成。
- `src/discord_spy/daily_report.py` (`generate_report`, `build_feishu_report_card`, `run_daily_report`, `DailyReport`, `ProductSection`, `ReportItem`): 日报生成核心，AI 聚合 + 飞书卡片构建。
- `src/discord_spy/feishu_notifier.py` (`send_to_feishu`, `send_webhook_payload`, `is_tipsy_message`): 飞书 Webhook 发送，含 tipsy 路由逻辑。
- `src/discord_spy/config.py` (`Config`): 全局配置 dataclass，从环境变量加载。

## 3. Execution Flow (LLM Retrieval Map)

### 3a. 实时过滤流

- **1. 启动:** `main.py:77-123` — 验证配置、初始化 DB、`asyncio.gather` 并行启动 Discord 客户端和调度器。
- **2. 消息接收:** `discord_client.py:38-77` — `on_message` 过滤自身消息和非监控频道，调用 `handle_message` 回调。
- **3. AI 过滤:** `main.py:24-74` -> `ai_filter.py:57-83` — 创建 pydantic-ai Agent，判断消息是否命中过滤条件。
- **4. 存储:** `main.py:61-74` -> `database.py:42-78` — 命中消息写入 SQLite，标记 `is_tipsy` 属性。

### 3b. 日报生成流

- **5. 定时触发:** `scheduler.py:32-47` — 每日 UTC+8 指定时间唤醒，调用 `run_daily_report`。
- **6. 消息获取:** `daily_report.py:202-236` -> `database.py:98-122` — 分别获取 tipsy 和非 tipsy 的未报告消息。
- **7. AI 聚合:** `daily_report.py:119-145` — pydantic-ai Agent（高智力模型）将消息整理为 `DailyReport` 结构。
- **8. 卡片构建:** `daily_report.py:151-196` — 将结构化日报转为飞书交互卡片 payload。
- **9. 推送:** `daily_report.py:230-231` -> `feishu_notifier.py:93-96` — 发送到对应 webhook 列表。
- **10. 标记已报告:** `daily_report.py:234-235` -> `database.py:125-136` — 更新消息 reported 标记。

## 4. Design Rationale

- **两阶段 AI:** 过滤用轻量模型（gpt-4o-mini）降低成本和延迟，日报用高智力模型（claude-opus-4.6）保证分析质量。
- **产品路由:** tipsy 产品消息独立日报和 webhook，通过 `is_tipsy_message` 基于 server/channel 名称匹配。
- **先存后报:** 消息命中后存 DB 而非直接推送，避免飞书群被碎片化消息淹没。
