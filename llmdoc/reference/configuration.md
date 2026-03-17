# Configuration Reference

## 1. Core Summary

所有配置通过环境变量加载（支持 `.env` 文件），由 `Config` dataclass 统一管理。配置分为 Discord 连接、AI 过滤、飞书推送、数据库和日报生成五组。

## 2. Source of Truth

- **Primary Code:** `src/discord_spy/config.py` — `Config` dataclass 定义所有配置项、默认值和验证逻辑。
- **Env Example:** `.env.example` — 环境变量说明模板。
- **Related Architecture:** `/llmdoc/architecture/message-pipeline.md` — 配置项在各组件中的使用方式。

## 3. Configuration Groups

### Discord
| Variable | Required | Default | Description |
|---|---|---|---|
| `DISCORD_TOKENS` | Yes | - | 逗号分隔的 Discord self-bot token 列表 |
| `DISCORD_CHANNELS` | Yes | - | 逗号分隔的频道 ID 列表 |

### AI Filter
| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | Yes | - | OpenAI 兼容 API key |
| `OPENAI_BASE_URL` | No | None | 自定义 API base URL |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | 过滤用模型 |
| `FILTER_PROMPT` | Yes | - | 消息过滤条件 prompt |

### Feishu
| Variable | Required | Default | Description |
|---|---|---|---|
| `FEISHU_WEBHOOKS` | Yes | - | 逗号分隔的飞书 webhook URL（通用） |
| `FEISHU_TIPSY_WEBHOOKS` | No | - | 逗号分隔的 tipsy 专用飞书 webhook URL |

### Database
| Variable | Required | Default | Description |
|---|---|---|---|
| `DB_PATH` | No | `./data/discord_spy.db` | SQLite 数据库文件路径 |

### Daily Report
| Variable | Required | Default | Description |
|---|---|---|---|
| `REPORT_MODEL` | No | `anthropic/claude-opus-4.6` | 日报生成模型 |
| `REPORT_API_KEY` | No | 复用 `OPENAI_API_KEY` | 日报模型 API key |
| `REPORT_BASE_URL` | No | 复用 `OPENAI_BASE_URL` | 日报模型 base URL |
| `REPORT_HOUR` | No | `9` | 日报发送时间（UTC+8 小时） |
| `REPORT_PROMPT` | No | 内置默认 prompt | 日报分析目标 prompt |
