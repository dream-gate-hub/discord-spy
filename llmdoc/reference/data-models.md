# Data Models Reference

## 1. Core Summary

项目使用 Pydantic BaseModel 定义 AI 输入输出结构，dataclass 定义数据库记录和配置。核心数据流：`FilterResult` -> SQLite `messages` 表 -> `StoredMessage` -> `DailyReport`。

## 2. Source of Truth

- **AI Filter Output:** `src/discord_spy/ai_filter.py` (`FilterResult`) — matched, summary, translation, tags 四字段。
- **Database Record:** `src/discord_spy/database.py` (`StoredMessage`) — 完整消息记录，含 id, reported, created_at 等元数据。
- **Database Schema:** `src/discord_spy/database.py:11-26` (`_CREATE_TABLE`) — SQLite messages 表 DDL。
- **Daily Report Output:** `src/discord_spy/daily_report.py` (`DailyReport`, `ProductSection`, `ReportItem`) — 结构化日报模型。
- **Configuration:** `src/discord_spy/config.py` (`Config`) — 全局配置 dataclass。

## 3. Key Relationships

- `FilterResult.matched=True` 的消息被存入 `messages` 表（`save_message`）。
- `messages` 表中 `reported=0` 的记录被查出为 `StoredMessage` 列表（`get_unreported_messages`）。
- `StoredMessage` 列表作为输入传给 `generate_report`，输出 `DailyReport`。
- `DailyReport` 被 `build_feishu_report_card` 转为飞书卡片 JSON。
