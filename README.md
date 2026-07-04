# Discord Spy

Discord 消息监听工具，使用用户 Token 监听指定频道消息，通过 AI 判断是否符合条件，符合则推送到飞书。

## 功能特性

- 支持多个 Discord Token（自动轮换备用）
- 支持监听多个频道
- 使用 AI（OpenAI 兼容 API）智能过滤消息
- 支持多个飞书 Webhook 推送
- 支持按服务器/频道名称路由飞书 Webhook（如包含 `tipsy`）
- Docker 部署支持

## 快速开始

### 1. 安装依赖

```bash
# 使用 uv
uv sync
```

### 2. 配置环境变量

复制示例配置文件：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入实际配置。

### 3. 运行

```bash
# 本地运行
uv run python -m discord_spy.main

# 或使用入口点
uv run discord-spy
```

## 配置说明

### Discord 配置

| 环境变量 | 必填 | 说明 |
|----------|------|------|
| `DISCORD_TOKENS` | 是 | Discord 用户 Token，多个用逗号分隔。当前 Token 失效时自动切换到下一个 |
| `DISCORD_CHANNELS` | 是 | 要监听的频道 ID，多个用逗号分隔 |

**获取 Discord Token：**

1. 打开 Discord 网页版
2. 按 F12 打开开发者工具
3. 切换到 Console 标签
4. 输入以下代码并回车：
   ```javascript
   (webpackChunkdiscord_app.push([[''],{},e=>{m=[];for(let c in e.c)m.push(e.c[c])}]),m).find(m=>m?.exports?.default?.getToken!==void 0).exports.default.getToken()
   ```
5. 复制输出的 Token（去掉引号）

**获取频道 ID：**

1. 在 Discord 设置中开启「开发者模式」
2. 右键点击频道，选择「复制频道 ID」

### OpenAI 配置

| 环境变量 | 必填 | 默认值 | 说明 |
|----------|------|--------|------|
| `OPENAI_API_KEY` | 是 | - | OpenAI API Key |
| `OPENAI_BASE_URL` | 否 | - | 自定义 API 地址（支持 OpenAI 兼容的 API） |
| `OPENAI_MODEL` | 否 | `gpt-4o-mini` | 使用的模型名称 |
| `FILTER_PROMPT` | 是 | - | 消息过滤条件描述 |

**示例配置：**

```bash
# 使用 OpenAI 官方 API
OPENAI_API_KEY=sk-xxx
OPENAI_MODEL=gpt-4o-mini

# 使用 Azure OpenAI
OPENAI_API_KEY=your-azure-key
OPENAI_BASE_URL=https://your-resource.openai.azure.com/openai/deployments/your-deployment
OPENAI_MODEL=gpt-4o-mini

# 使用其他兼容 API（如 OpenRouter、Together AI 等）
OPENAI_API_KEY=your-api-key
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_MODEL=openai/gpt-4o-mini
```

**FILTER_PROMPT 示例：**

```bash
# 监控加密货币相关消息
FILTER_PROMPT=与加密货币、NFT、空投、Airdrop 相关的消息

# 监控招聘信息
FILTER_PROMPT=包含招聘、求职、工作机会的消息

# 监控技术讨论
FILTER_PROMPT=关于 Python、机器学习、AI 技术的讨论
```

### 飞书配置

| 环境变量 | 必填 | 说明 |
|----------|------|------|
| `FEISHU_WEBHOOKS` | 是 | 飞书机器人 Webhook 地址，多个用逗号分隔 |
| `FEISHU_TIPSY_WEBHOOKS` | 否 | 当服务器名或频道名包含 `tipsy`（不区分大小写）时，优先推送到这些 Webhook（多个用逗号分隔） |

路由规则：

- 命中 `tipsy`：发送到 `FEISHU_TIPSY_WEBHOOKS`（若已配置）
- 未命中或未配置：发送到 `FEISHU_WEBHOOKS`

**获取飞书 Webhook：**

1. 在飞书群中添加「自定义机器人」
2. 复制生成的 Webhook 地址

## Docker 部署

### 构建镜像

```bash
docker build -t discord-spy .
```

### 运行容器

```bash
# 使用 .env 文件
docker run --env-file .env discord-spy

# 或直接传入环境变量
docker run \
  -e DISCORD_TOKENS=token1,token2 \
  -e DISCORD_CHANNELS=123456789 \
  -e OPENAI_API_KEY=sk-xxx \
  -e FILTER_PROMPT="监控关键词" \
  -e FEISHU_WEBHOOKS=https://open.feishu.cn/... \
  -e FEISHU_TIPSY_WEBHOOKS=https://open.feishu.cn/... \
  discord-spy
```

### 手动补跑日报

在容器 shell 内只跑某一天的日报，不会启动 Discord 登录或监听：

```bash
uv run discord-spy run-report --date 2026-07-04 --timeout 1200
```

`--date` 使用 UTC+8 的日报日期。例如 `2026-07-04` 会处理 `2026-07-03 09:00` 到 `2026-07-04 09:00` UTC+8 这个窗口内的未报告消息。默认使用流式模型响应，避免大日报在非流式等待完整响应时被上游断开。需要回退非流式时可设置：

```bash
REPORT_STREAM=false uv run discord-spy run-report --date 2026-07-04
```

如果日报卡片过大，程序会先把完整报告保存到本地 `reports/<date>/`（Docker 中默认在数据库目录旁边），再向飞书发送一张包含本地文件路径的短通知。只有飞书发送成功后，消息才会标记为已报告。

## Railway 部署

1. Fork 或上传代码到 GitHub
2. 在 Railway 创建新项目，选择从 GitHub 部署
3. 在 Railway 的 Variables 中配置所有环境变量
4. Railway 会自动检测 Dockerfile 并构建部署

## 推送消息格式

当消息符合过滤条件时，会推送到飞书，格式如下：

```
🔔 服务器名 / 频道名

【概述】AI 生成的消息摘要

📎 查看原消息 (链接)
```

## 注意事项

- 使用用户 Token 进行自动化操作违反 Discord 服务条款，可能导致账号被封禁，请自行承担风险
- 建议使用备用账号的 Token
- 配置多个 Token 作为备用，当前 Token 失效时会自动切换

## License

MIT
