# Discord Spy - LLM Documentation Index

## Overview
- [Project Overview](overview/project-overview.md) — 项目定义、核心流程和技术栈

## Architecture
- [Message Pipeline](architecture/message-pipeline.md) — 端到端消息流：Discord 监听 -> AI 过滤 -> 存储 -> 日报推送
- [Daily Report System](architecture/daily-report-system.md) — 日报生成系统：定时调度、AI 聚合、飞书卡片构建

## Guides
- [Deployment](guides/deployment.md) — 本地和 Docker 部署步骤

## Reference
- [Configuration](reference/configuration.md) — 环境变量配置项完整参考
- [Data Models](reference/data-models.md) — 核心数据模型和流转关系

## Memory
- [Daily Report Backfill Reflection](memory/reflections/2026-07-04-daily-report-backfill.md) — 手动补跑、流式日报生成和飞书发送保护的经验记录
