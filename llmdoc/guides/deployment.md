# How to Deploy Discord Spy

1. **准备环境变量:** 复制 `.env.example` 为 `.env`，填写所有必填项。参考 `/llmdoc/reference/configuration.md`。

2. **本地运行:** 使用 uv 直接运行：
   ```
   uv run discord-spy
   ```

3. **Docker 构建和运行:** 构建镜像并挂载数据卷持久化 SQLite：
   ```
   docker build -t discord-spy .
   docker run -d --env-file .env -v discord-spy-data:/data discord-spy
   ```

4. **验证:** 检查日志输出，应看到 `Database initialized`、`Watching N channel(s)` 和 `Scheduler started` 信息。日报将在配置的 `REPORT_HOUR` 时间（默认 UTC+8 09:00）自动发送。

5. **数据持久化:** SQLite 数据库默认存储在 `/data/discord_spy.db`（Docker）或 `./data/discord_spy.db`（本地）。Docker 部署务必使用 volume 挂载 `/data` 目录。

6. **手动补跑某天日报:** 在容器 shell 内运行：
   ```
   uv run discord-spy run-report --date 2026-07-04 --timeout 1200
   ```
   该命令只运行日报流程，不启动 Discord 监听。`--date` 是 UTC+8 的日报日期；例如 `2026-07-04` 覆盖 `2026-07-03 09:00` 到 `2026-07-04 09:00` UTC+8 的未报告消息。

7. **大日报和发送失败保护:** 日报生成默认使用 `REPORT_STREAM=true`，避免非流式模型请求因长时间 idle 被上游断连。生成后的完整报告会保存到 `REPORT_OUTPUT_DIR` 或数据库同目录的 `reports/`。当飞书卡片超过 `FEISHU_PAYLOAD_MAX_BYTES`，或飞书拒绝大 payload 时，程序会保留完整本地报告并发送短通知；飞书发送失败时不会标记消息为已报告。
