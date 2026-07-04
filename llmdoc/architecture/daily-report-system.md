# Architecture of Daily Report System

## 1. Identity

- **What it is:** 基于 pydantic-ai 的每日社区日报生成系统。
- **Purpose:** 将零散的 Discord 社区消息聚合为按产品分组、按重要程度排序的结构化日报，通过飞书交互卡片推送。

## 2. Core Components

- `src/discord_spy/daily_report.py` (`DailyReport`, `ProductSection`, `ReportItem`): Pydantic 结构化输出模型，定义日报的产品分组和条目格式。
- `src/discord_spy/daily_report.py` (`_create_report_agent`): 创建 pydantic-ai Agent，配置 system prompt 包含分析目标和输出规范。
- `src/discord_spy/daily_report.py` (`generate_report`): 构建消息列表 prompt，调用 Agent 生成结构化日报。
- `src/discord_spy/daily_report.py` (`build_feishu_report_card`): 将 DailyReport 转为飞书交互卡片 JSON。
- `src/discord_spy/daily_report.py` (`run_daily_report`): 主编排函数，按 tipsy/非 tipsy 分别生成日报，支持 `report_date` 时间窗。
- `src/discord_spy/scheduler.py` (`run_scheduler`): asyncio sleep 循环，每日 UTC+8 指定时间触发当天日期窗口。
- `src/discord_spy/main.py` (`run-report`): 手动补跑某个 UTC+8 日报日期，不启动 Discord 监听。

## 3. Execution Flow (LLM Retrieval Map)

- **1. 触发:** `scheduler.py` — sleep 到目标时间后以 UTC+8 当天日期调用 `run_daily_report(report_date=...)`；手动补跑使用 `discord-spy run-report --date YYYY-MM-DD`。
- **2. 分组处理:** `daily_report.py:204-207` — 遍历 `[("Tipsy 社区日报", True, tipsy_webhooks), ("Discord 社区日报", False, webhooks)]`。
- **3. 查询未报告消息:** `daily_report.py` -> `database.py` — `WHERE reported=0 AND is_tipsy=?`，指定日期时再追加 `created_at` UTC 窗口过滤。
- **4. 构建 Prompt:** `daily_report.py:124-142` — 将每条消息的 server/channel/tags/summary/translation/url 格式化为编号列表。
- **5. AI 生成:** `daily_report.py` — pydantic-ai Agent 输出 `DailyReport`（含 sections 和 statistics），默认 `REPORT_STREAM=true` 使用 OpenAI-compatible streaming，避免大日报非流式 idle 断连；超过 `REPORT_BATCH_SIZE` 时可分批生成并合并。
- **6. 飞书卡片:** `daily_report.py:151-196` — sections 渲染为 markdown 元素，重要度用红黄绿 emoji 标识。
- **7. 本地归档:** 每次生成后写入 `reports/<date>/` 下的 JSON 和 Markdown，保存消息、结构化日报、飞书 payload 和发送结果。
- **8. 发送+标记:** 并行发送所有 webhook，记录 HTTP 状态、耗时、超时/错误。只有发送成功后才标记消息为已报告；payload 过大时发送本地文件短通知，失败则保持未报告以便重试。

## 4. Design Rationale

- **结构化输出:** 使用 pydantic-ai 的 `output_type=DailyReport` 确保 AI 返回严格的 JSON 结构。
- **独立日报:** tipsy 和其他产品分别生成日报，发送到各自 webhook，互不干扰。
- **容错:** 单个日报生成失败不影响其他日报，异常被捕获并记录。
- **不丢失:** 生成后的日报先落盘；飞书发送失败不会标记 reported，后续可重试。
