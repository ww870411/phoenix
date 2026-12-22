# 会议助手子项目协作指引

处理 `meeting_assistant`（讲话记录语录库、会议纪要整理、JSON/SQL 导入或接口调整）时，请先阅读仓库统一规范：

- [backend_data/projects/meeting/leader_speeches/meeting_assistant_spec.md](../../../backend_data/projects/meeting/leader_speeches/meeting_assistant_spec.md)

关键约束摘要：
- 严格仅限 `Global_admin` 访问（前后端双重校验 + `backend_data/shared/auth/permissions/meeting_assistant.json`）。
- 独立数据库 schema 为 `meeting`（表 `meeting.speech_sessions` / `meeting.speech_entries`），必须连接 Docker `phoenix_db`（`db:5432` / `127.0.0.1:5432`），严禁误连本机 `5434`。
- 标签口径、金句标准、`raw_markdown` 纪要转换规则及幂等写入要求均以 `backend_data/projects/meeting/leader_speeches/meeting_assistant_spec.md` 为准。
