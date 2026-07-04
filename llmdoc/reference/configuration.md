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
| `REPORT_STREAM` | No | `true` | 日报生成是否使用 OpenAI-compatible streaming；用于避免大日报非流式等待时被上游 idle 断连 |
| `REPORT_STREAM_DEBOUNCE` | No | `2.0` | 流式结构化输出 partial validation/log debounce 秒数 |
| `REPORT_BATCH_SIZE` | No | `80` | 大日报自动分批大小；设为 `0` 表示整天一次模型请求 |
| `REPORT_OUTPUT_DIR` | No | `DB_PATH` 同目录下 `reports/` | 生成日报、过大 payload、发送失败 payload 的本地归档目录 |
| `FEISHU_PAYLOAD_MAX_BYTES` | No | `40000` | 飞书卡片 JSON 大小预检阈值；超过时保存完整报告并发送本地文件短通知，设为 `0` 禁用预检 |
| `REPORT_PROMPT` | No | 内置默认 prompt | 日报分析目标 prompt |
