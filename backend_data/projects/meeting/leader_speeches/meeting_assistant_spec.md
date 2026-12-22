# 会议助手 · 语录与会议纪要导入规范

> 本文件是「会议助手（`meeting_assistant`）→ 讲话记录（`leader_speeches`）」的单一事实源规范，适用于 Antigravity、Codex、Claude、Cursor 以及任意网页端 AI 工具（DeepSeek / ChatGPT / 豆包等）。  
> 凡涉及新增、整理、校对或导入会议语录与会议纪要，请严格按本规范执行。

---

## 一、权限与运行边界

- 整个 `meeting_assistant` 模块与 `meeting` schema **严格仅限 `Global_admin` 访问**。
- 前端入口：`/projects/meeting_assistant/pages/leader_speeches`（`会议助手 / 讲话记录`）。
- 后端接口前缀：`/api/v1/projects/meeting_assistant/speeches/*`。
- 权限配置文件：`backend_data/shared/auth/permissions/meeting_assistant.json`（仅保留 `Global_admin`）。

---

## 二、数据库目标与防错约束（极重要）

- **独立 Schema**：`meeting`（不要建到 `public` 下）。
- **必须写入的目标库**：Docker 业务库 **`phoenix_db`**
  - 容器内连接：`postgresql://postgres:postgres@db:5432/phoenix`
  - 宿主机连接：`postgresql://postgres:postgres@127.0.0.1:5432/phoenix`
  - **严禁误连本机 `5434` 端口实例**。写入前如不确定，可在 `phoenix_backend` 容器内通过 `backend.projects.meeting_assistant.services.speech_service.get_db_connection()` 校验 `DATABASE_URL`。
- **建表与种子脚本**：
  - 建表：`backend/sql/meeting_schema.sql`（幂等）
  - 回滚：`backend/sql/meeting_schema_rollback.sql`
  - 首批种子：`backend/sql/meeting_seed_20261222.sql`（3 场会议、56 条语录、16 条金句）
- **两张表结构**：

### 1. 会议主表 `meeting.speech_sessions`
| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | `BIGSERIAL` | 自动 | 主键 |
| `meeting_date` | `DATE` | 是 | `YYYY-MM-DD` |
| `meeting_title` | `TEXT` | 是 | 会议名称（与 `meeting_date` 构成唯一键） |
| `meeting_type` | `TEXT` | 否 | 自由文本，如 `周生产调度会`、`子公司调研`、`专题会` |
| `target_unit` | `TEXT` | 否 | 主对象/被调研单位，如 `全集团`、`工程公司` |
| `raw_markdown` | `TEXT` | 否 | 会议纪要/整理稿全文（方案二：纯文本/Markdown 入库，不存 `.docx` 原件） |
| `notes` | `TEXT` | 否 | 备注 |

唯一约束：`UNIQUE (meeting_date, meeting_title)`。

### 2. 语录条目表 `meeting.speech_entries`
| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | `BIGSERIAL` | 自动 | 主键 |
| `session_id` | `BIGINT` | 是 | 外键 → `meeting.speech_sessions.id`（`ON DELETE CASCADE`） |
| `seq` | `INT` | 是 | 会内顺序（从 1 开始） |
| `speaker` | `TEXT` | 是 | 发言人（默认 `王总`，**不限于王总，按实际填写**） |
| `section_title` | `TEXT` | 否 | 原话所属议题小标题（保留自然语境） |
| `quote` | `TEXT` | 是 | **忠实原话**（尽量保留原文，不臆造、不过度改写） |
| `is_golden` | `BOOLEAN` | 是 | 是否金句（默认 `FALSE`，控制是否出现在「★ 金句速览」） |
| `golden_line` | `TEXT` | 否 | 从原话中单独摘出的短金句（`is_golden = TRUE` 时建议填写） |
| `topics` | `TEXT[]` | 否 | 主题短标签数组（GIN 索引） |
| `units` | `TEXT[]` | 否 | 单位简称标签数组（GIN 索引） |
| `note` | `TEXT` | 否 | 补充背景或个人备注（选填） |

唯一约束：`UNIQUE (session_id, seq)`。

---

## 三、打标与金句摘录原则

1. **主题短标签 `topics`（2~4 字，优先从预设 7 类中选 1~2 个）**：
   - `供热运行`（查水攻坚、供热安全、检修节点、地热蓄热等）
   - `作风管理`（领导示范、工作态度、执行力、破窗理论、敬畏岗位等）
   - `考核制度`（考核元年、小指标竞赛、部门考核、制度修编、OA流程等）
   - `稽查廉洁`（供热稽查、通风报信、廉洁底线等）
   - `降本算账`（煤价压力、贷款利率、打折付款、费用压降、增收创效等）
   - `战略市场`（市场开拓、子公司定位、售电风险、并购项目、智算/AI赋能等）
   - `企业文化`（安全视频学习、大事记、员工关怀等）
   - *仅当确有高频新主题且无法归入上述 7 类时，才新增 2~4 字短标签。*

2. **单位简称标签 `units`（用简称，动态可扩展）**：
   - 已用简称：`全集团`、`职能部门`、`北海`、`香海`、`北方`、`工程公司`、`售电`、`太平湾`、`吉电`
   - 后续按实际提及新增简称（如 `金州`、`庄河`、`金普`、`供热` 等），不要写成全称混用。

3. **禁止滥造标签（重要）**：
   - **不要**把日期、数字、具体时间节点（如 `9月20日`、`125万`、`1000吨`）做成标签。这些直接通过页面全文搜索即可命中。
   - **不要**硬造冗余字段（如 `keywords`、`category`、`importance` 评分等）。

4. **金句原则（`is_golden` + `golden_line`）**：
   - 挑选最有分量、反复强调、调研或会议中最容易被引用的表述设为 `is_golden: true`。
   - `golden_line` 摘出其中**简短、抓人、独立可读**的核心句子；原话本身很短时可直接沿用原话。
   - 一般性背景或常规部署保持 `is_golden: false`、`golden_line: ""`。

5. **幂等性要求**：
   - 所有批量 SQL 必须使用 `ON CONFLICT (meeting_date, meeting_title)` 与 `ON CONFLICT (session_id, seq)`，确保重复执行不产生脏数据。
   - 建议将每批新增的 SQL 独立存档到 `backend/sql/`，方便后续迁移到服务器。

---

## 四、标准 JSON 导入格式（对接页面「JSON 导入」）

支持导入**单个会议对象**或**会议对象数组**。若已勾选页面“同场会议已存在时清空旧条目再重写”，将整场重建条目；默认按 `(meeting_date, meeting_title, seq)` 幂等更新。

```json
{
  "meeting_date": "2026-12-22",
  "meeting_title": "能源工程公司调研",
  "meeting_type": "子公司调研",
  "target_unit": "工程公司",
  "notes": "",
  "entries": [
    {
      "seq": 1,
      "speaker": "王总",
      "section_title": "谈“破窗理论”、工作执行与制度底线",
      "quote": "这不就是破窗理论吗？讲破窗理论的时候，谁都会讲。说第一个窗户碎了以后，第二个人有可能扔石头砸碎它。但是第一个碎的时候，为什么没人去管它呢？",
      "is_golden": true,
      "golden_line": "第一个窗户碎的时候，为什么没人去管它呢？",
      "topics": ["作风管理"],
      "units": ["工程公司"],
      "note": ""
    }
  ]
}
```

---

## 五、会议纪要 `.docx` 转换规则（方案二：`raw_markdown`）

将 `.docx` 解析为纯文本/Markdown 存入 `meeting.speech_sessions.raw_markdown`，**保留完整正文、不随意删减**。页面阅读器以纯 Vue 模板解析展示（不使用 `v-html`），请统一按以下结构换行（段落之间空一行 `\n\n`）：

1. **通用标记**
   - 文档标题：`# 标题`
   - 会议时间 / 录音时长 / 整理说明：`> 说明内容`
   - 一级章节：`## 一、章节名`
   - 二级小节：`### （一）小节名`
2. **标准会议记录体例**（如周生产调度会）：
   - 保留原发言人格式：`说话人1（单位）〔mm:ss〕：正文`
3. **带时间轴调研逐字稿体例**（如 `MM:SS\t正文`）：
   - 纯现场动作/听辨说明行（整段为 `［...］`）：`〔MM:SS〕［说明内容］`
   - 已标明发言人（如 `现场人员\t正文`）：`现场人员〔MM:SS〕：正文`
   - 未标明发言人的段落（默认带队领导讲话）：`王总（带队领导）〔MM:SS〕：正文`（若非王总带队，按实际领导姓名填写）

---

## 六、通用 AI 提取 Prompt（可直接复制到网页端 AI）

```text
请从以下会议记录/录音转写中摘出重要讲话条目，只输出合法 JSON（单个会议对象，不要额外解释）。

严格遵守以下原则：
1. quote 尽量保留忠实原话，不要臆造或大幅改写。
2. speaker 如实填写实际发言人（不限于王总）。
3. 主题短标签 topics（2~4字）优先从以下 7 类中选 1~2 个：
   ["供热运行","作风管理","考核制度","稽查廉洁","降本算账","战略市场","企业文化"]
4. 单位简称 units 用简称（如 ["全集团","职能部门","北海","香海","北方","工程公司","售电","金州","庄河"]），按实际提及填写。
5. 不要把日期、数字、具体时间节点（如“9月20日”“125万元”）做成标签，也不要输出多余字段。
6. 最核心、最易被引用的话标记 is_golden: true，并在 golden_line 摘出简短独立的核心金句；其余设 false、golden_line 留空 ""。
7. 输出结构：
{
  "meeting_date": "YYYY-MM-DD",
  "meeting_title": "会议名称",
  "meeting_type": "周生产调度会 / 子公司调研 / 专题会",
  "target_unit": "全集团或具体单位简称",
  "notes": "",
  "entries": [
    {
      "seq": 1,
      "speaker": "王总",
      "section_title": "所属议题小标题",
      "quote": "完整原话",
      "is_golden": true,
      "golden_line": "短金句（非金句留空）",
      "topics": ["作风管理"],
      "units": ["全集团"],
      "note": ""
    }
  ]
}
```

---

## 七、迁移至服务器的备忘命令

```bash
# 导出整个 meeting schema（含表结构、索引与数据）
docker exec phoenix_db pg_dump -U postgres -d phoenix -n meeting --clean --if-exists > meeting_schema_dump.sql

# 服务器上导入（示例）
docker exec -i phoenix_db psql -U postgres -d phoenix < meeting_schema_dump.sql
```

同时确保服务器同步了 `backend_data/shared/auth/permissions/meeting_assistant.json` 与 `backend_data/shared/项目列表.json` 并重启后端服务。
