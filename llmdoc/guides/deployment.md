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
