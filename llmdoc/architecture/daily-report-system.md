# Architecture of Daily Report System

## 1. Identity

- **What it is:** 基于 pydantic-ai 的每日社区日报生成系统。
- **Purpose:** 将零散的 Discord 社区消息聚合为按产品分组、按重要程度排序的结构化日报，通过飞书交互卡片推送。

## 2. Core Components

- `src/discord_spy/daily_report.py` (`DailyReport`, `ProductSection`, `ReportItem`): Pydantic 结构化输出模型，定义日报的产品分组和条目格式。
- `src/discord_spy/daily_report.py` (`_create_report_agent`): 创建 pydantic-ai Agent，配置 system prompt 包含分析目标和输出规范。
- `src/discord_spy/daily_report.py` (`generate_report`): 构建消息列表 prompt，调用 Agent 生成结构化日报。
- `src/discord_spy/daily_report.py` (`build_feishu_report_card`): 将 DailyReport 转为飞书交互卡片 JSON。
- `src/discord_spy/daily_report.py` (`run_daily_report`): 主编排函数，按 tipsy/非 tipsy 分别生成日报。
- `src/discord_spy/scheduler.py` (`run_scheduler`): asyncio sleep 循环，每日 UTC+8 指定时间触发。

## 3. Execution Flow (LLM Retrieval Map)

- **1. 触发:** `scheduler.py:38-46` — sleep 到目标时间后调用 `run_daily_report`。
- **2. 分组处理:** `daily_report.py:204-207` — 遍历 `[("Tipsy 社区日报", True, tipsy_webhooks), ("Discord 社区日报", False, webhooks)]`。
- **3. 查询未报告消息:** `daily_report.py:214` -> `database.py:98-122` — `WHERE reported=0 AND is_tipsy=?`。
- **4. 构建 Prompt:** `daily_report.py:124-142` — 将每条消息的 server/channel/tags/summary/translation/url 格式化为编号列表。
- **5. AI 生成:** `daily_report.py:144-145` — pydantic-ai Agent 输出 `DailyReport`（含 sections 和 statistics）。
- **6. 飞书卡片:** `daily_report.py:151-196` — sections 渲染为 markdown 元素，重要度用红黄绿 emoji 标识。
- **7. 发送+标记:** `daily_report.py:230-236` — 并行发送所有 webhook，成功后标记消息为已报告。

## 4. Design Rationale

- **结构化输出:** 使用 pydantic-ai 的 `output_type=DailyReport` 确保 AI 返回严格的 JSON 结构。
- **独立日报:** tipsy 和其他产品分别生成日报，发送到各自 webhook，互不干扰。
- **容错:** 单个日报生成失败不影响其他日报，异常被捕获并记录。
