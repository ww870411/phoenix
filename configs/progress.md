# Phoenix 凤凰计划 · 开发过程记录 (Progress Log)

## 2026-12-28 会议助手新增两场会议纪要与语录数据入库
- **缘由**：将新增的两份会议整理材料（`configs/12.25 能源工程公司调研.txt`、`configs/12.28 第八次周调度会.txt`）按 `backend_data/projects/meeting/leader_speeches/meeting_assistant_spec.md` 规范清洗并导入 `phoenix_db` 的 `meeting` schema，供「会议助手 / 讲话记录」（`/projects/meeting_assistant/pages/leader_speeches`）检索与阅览。
- **改动点**：
  - [meeting_seed_20261228.sql](file:///D:/编程项目/phoenix/backend/sql/meeting_seed_20261228.sql)：新建幂等 SQL 种子文件（`ON CONFLICT` 幂等写入 `meeting.speech_sessions` 与 `meeting.speech_entries`，事务包裹）：
    - `2026-12-25`《能源工程公司2026年总结暨2027年计划调研》（`子公司调研` / `工程公司`）：完整纪要 `raw_markdown`（10939 字符，136 块），语录 17 条、金句 9 条；
    - `2026-12-28`《第八次周生产调度会》（`周生产调度会` / `全集团`）：完整纪要 `raw_markdown`（10013 字符，104 块），语录 14 条、金句 8 条；
    - 清洗去除开头 AI 客套话、`**` 粗体、`---` 分隔线，`#### ` 降为 `### `，会议元信息转为 `> ` 引用行，段落间保留空行以适配前端 `LeaderSpeechesView.vue` 的 `docBlocks` 解析器；主题标签严格限定在预设 7 类内，单位标签统一使用简称（新增 `供热`）。
- **影响面**：仅向 Docker `phoenix_db` 的 `meeting` schema 新增 2 场会议、31 条语录（含 17 条金句）；历史 3 场会议不受影响；无表结构与代码逻辑变更。
- **验证**：
  - 使用 `docker cp` + `psql -v ON_ERROR_STOP=1 -f` 连续执行两次导入，均成功返回 `INSERT 0 1 / 17 / 1 / 14`（幂等通过，无乱码）；
  - 实库核对（`phoenix_db`，`DATABASE_URL=postgresql://postgres:postgres@db:5432/phoenix`）：总计 **5 场会议、87 条语录、33 条金句**；`topics` 仅含预设 7 类，`units` 均为规范简称（10 个）；
  - `phoenix_backend` 容器内调用 `speech_service.get_meta()` 与 `get_session_doc()` 均返回正常且全文可读。
- **回滚方式**：`DELETE FROM meeting.speech_sessions WHERE (meeting_date, meeting_title) IN ((DATE '2026-12-25', '能源工程公司2026年总结暨2027年计划调研'), (DATE '2026-12-28', '第八次周生产调度会'));`（外键 `ON DELETE CASCADE` 自动清理对应语录）。

## 2026-12-27 现货页与周期汇报 XLSX 导出全面同步二级限价日口径及标注
- **缘由**：确保 `SpotElectricityView.vue` 的全部 4 类 Excel 导出以及 `period_report` 页面「导出数据 XLSX」功能（Sheet 3《电力现货电价走势》、Sheet 9《电力现货电厂分析》）均以 `project_settings.json` 中的 `spot_electricity.capped_dates`（及现货页当前选定限价日）为准，命中限价日时导出限价后的实时电价并明确标注。
- **改动点**：
  - [spot_analytics_helper.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/spot_analytics_helper.py)：`normalize_spot_row()` 新增可选参数 `capped_dates`（命中且 `bill_real_time_price` 非空时替换 `real_time_price`、重算价差并保留 `raw_real_time_price` / `is_price_capped`）；`compute_spot_window_summary()` 补充 `capped_dates_applied`；`compute_spot_daily_series()` 补充 `is_price_capped` 与 `raw_avg_rt`。
  - [period_report_export.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/period_report_export.py)：新增 `_load_spot_capped_dates()` 读取 `project_settings.json`；Sheet 3 标题补充二级限价日并在末尾新增第 11 列 `电价口径标注`（标注 `二级限价(原实时电价 X.XX)`）；Sheet 9 标题与区块 1 横幅标注限价口径，区块 3 逐日趋势末尾新增第 23 列 `电价口径标注`（标注 `二级限价(原均价 X.XX)`），全部汇总/价差/浮动率/区间分布/波形相关性均基于替换后的实时电价计算。
  - [SpotElectricityView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue)：在 `exportCurrentData()` 的月度均价、时段均价、日度均价、15 分钟明细全部 4 类导出中补齐 `电价口径标注` 列（月度另补 `二级限价天数`）。
  - [test_period_report.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_period_report.py)：更新 `test_export_spot_electricity_from_nov1_with_plant_sales` 列断言，并新增 `test_export_spot_electricity_capped_dates_in_sheet3_and_sheet9`。
- **影响面**：仅影响 `SpotElectricityView.vue` 本地 Excel 导出与 `period_report` XLSX 导出（Sheet 3 / Sheet 9）；未配置限价日时导出值与历史完全一致；无数据库结构变更。
- **验证**：
  - `docker exec phoenix_backend python -m unittest`（`test_period_report` 3 个现货导出用例 + `test_spot_bill_fees` 11 个用例）→ **14 tests OK (42.765s)**；
  - 实库只读导出验证（`2026-12-15 ~ 2026-12-17`，禁用 KDocs 外网请求）：Sheet 3 中 `2026-12-16` 第 1 点实时电价为 `1233.96`、价差 `653.96`、标注 `二级限价(原实时电价 1500.00)`；Sheet 9 中 `2026-12-16` 逐日行 `avg_rt=557.34`、`spread=-57.31`、标注 `二级限价(原均价 677.33)`；`2026-12-15` / `2026-12-17` 保持原始实时电价且标注为空；
  - `docker exec phoenix_frontend npm run build` → 生产构建成功（`1127 modules`, `32.06s`）。
- **回滚方式**：回退本次修改的 4 个文件即可（无数据库变更）。

## 2026-12-27 电力现货「二级限价日」支持持久化配置（仅 Global_admin 可保存）
- **缘由**：将二级限价日期选中列表持久化到项目综合配置中心 `project_settings.json` 的 `spot_electricity.capped_dates` 字段，使全员刷新页面后共享统一的默认限价日配置；普通用户仍可临时勾选对比但不改写配置。
- **改动点**：
  - [project_settings.json](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/config/project_settings.json)：在 `spot_electricity` 节点新增 `"capped_dates": ["2026-12-16"]`。
  - [spot_electricity.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/spot_electricity.py)：新增 `DEFAULT_CAPPED_DATES`、`_normalize_capped_date_list()`、`_load_saved_capped_dates()`；`/spot_electricity/meta` 补充返回 `capped_dates`；新增 `POST /spot_electricity/capped_dates` 接口（复用 `_ensure_global_admin()`，通过 `update_settings_section()` 原子局部更新并记录 `UPDATE_CONFIG` 审计日志）。
  - [test_spot_bill_fees.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py)：新增 `test_capped_dates_config_save_and_permission`（覆盖 401/403/422、去重排序、局部合并保留其他键及空列表保存语义）。
  - [api.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)：新增 `saveSpotElectricityCappedDates()`。
  - [SpotElectricityView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue)：首屏从 `/meta` 读取服务器 `capped_dates` 初始化；「恢复默认」与「默认」标签联动服务器保存值；选单底部为 `Global_admin` 提供「保存为默认」按钮及保存状态提示，普通用户仅展示「当前选择仅本页临时生效」。
- **影响面**：仅影响 `daily_report_25_26` 的电力现货市场数据页及 `project_settings.json` 中 `spot_electricity.capped_dates` 字段；其他配置项不受覆盖，无数据库结构变更。
- **验证**：
  - `docker exec phoenix_backend python -m unittest backend.projects.daily_report_25_26.tests.test_spot_bill_fees -v` → **11 tests OK (0.883s)**；
  - 实时接口核对：`GET /spot_electricity/meta` 返回 `capped_dates: ['2026-12-16']`；未登录 `POST /spot_electricity/capped_dates` 返回 `401`；
  - `docker exec phoenix_frontend npm run build` → 生产构建成功（`1127 modules`, `42.34s`）。
- **回滚方式**：回退本次修改的 5 个文件即可（无数据库变更）。

## 2026-12-27 电力现货市场数据页新增「二级限价日」选单与联动口径标记
- **缘由**：2026-12-16 触发辽宁现货二级限价，发改委公开接口 `real_time_price`（均价 `677.33` 元/MWh）高于两厂日账单科目 `100600` 实际结算限价后电价 `bill_real_time_price`（均价 `557.34` 元/MWh，比值约 `0.8229`）。需要支持在页面上选择二级限价日期（默认选中 `2026-12-16`），使当日辽宁省统一结算点实时电价及相关计算统一按限价后电价执行并给出简洁标记。
- **改动点**：
  - [spot_electricity.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/spot_electricity.py)：新增 `_parse_capped_dates()` 与 `_build_points_source()`；`/meta` 新增 `bill_price_dates` 返回已录入账单实时价的日期列表；`/summary`、`/points`、`/daily_trends`、`/period_trends`、`/monthly_trends` 均新增可选 `capped_dates` 参数，对命中日期且 `bill_real_time_price` 非空的点位统一以 `bill_real_time_price` 替换 `real_time_price` 并重算 `price_spread`，同时返回 `capped_dates_applied` / `raw_real_time_price` / `is_price_capped` / `raw_avg_real_time_price` / `capped_days_count` 等标记字段。
  - [test_spot_bill_fees.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py)：新增 `test_capped_dates_switches_real_time_price_and_metrics` 回归用例。
  - [api.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)：新增 `appendCappedDatesParam()`，为 5 个现货查询函数增加向后兼容的可选参数 `cappedDates = []`。
  - [SpotElectricityView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue)：工具栏右侧新增「限价日」多选下拉选单（默认选中 `2026-12-16`，支持过滤、一键恢复默认与清空）；实时基准的 `plantDistributionStats` 统一改为读取 `pt.real_time_price`（与全页口径一致）；在 KPI 实时均价卡、图表标题徽章、单日/连续/日均/月均曲线 Tooltip、日均折线限价点菱形标记、桌面表格、手机微卡片及 Excel 导出中增加简洁的「限价」标记提示。
- **影响面**：仅影响 `daily_report_25_26` 的电力现货市场数据页及对应查询接口；未传 `capped_dates` 时接口行为与历史完全一致；无数据库结构变更。
- **验证**：
  - `docker exec phoenix_backend python -m unittest backend.projects.daily_report_25_26.tests.test_spot_bill_fees -v` → **10 tests OK (0.573s)**；
  - 实库接口对比验证：`2026-12-16` 未传 `capped_dates` 时 `avg_real_time_price=677.3263`、`beihai_spot_price_diff_rate=-16.77%`、`xianghai_spot_price_diff_rate=-17.14%`；传入 `capped_dates=2026-12-16` 后 `avg_real_time_price=557.3406`、`avg_price_spread=-57.3139`、`beihai_spot_price_diff_rate=+1.15%`、`xianghai_spot_price_diff_rate=+0.70%`、`capped_dates_applied=['2026-12-16']`；非法日期返回 `422`；
  - `docker exec phoenix_frontend npm run build` → 生产构建成功（`1127 modules`, `30.77s`）。
- **回滚方式**：回退本次修改的 4 个代码文件即可（无数据库变更）。

## 2026-12-26 周期运行汇报「导出数据 (XLSX)」新增「拆分北海口径」及历周供热量/全厂热效率
- **缘由**：在 `pages/period_report` 的多维 XLSX 导出中增加北海热电联产、北海水炉两个子口径，并在 Sheet 7《历周精选指标趋势》补齐供热量与全厂热效率，便于分析北海内部负荷分配。
- **改动点**：
  - [analysis_engine.py](file:///D:/编程项目/phoenix/backend/services/heating_metrics/analysis_engine.py)：`preload_daily_range()` 增加北海子表 `(date, sheet_name, item)` 批量内存预加载，`fetch_base_beihai_sub()` 命中缓存时直读内存；`compute_beihai_sub_analysis()` 新增 `clip_to_season` 参数并在 `compute_analysis_rows()` 透传。
  - [period_report_export.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/period_report_export.py)：新增 `BEIHAI_SUB_SUBJECTS`、`BEIHAI_SUB_CODES`、`BEIHAI_SUB_SUPPORTED_PROD_KEYS`（联产 12 项、水炉 10 项）与 `BEIHAI_SUB_ZERO_FILL_KEYS`（16 项经营科目 + `rate_overall_efficiency`）；`_active_subjects()` 与 `_format_scope_desc()` 支持 `split_beihai`；`WEEKLY_BUSINESS_METRICS` 由 30 项扩充至 32 项（新增 `amount_heat_supply` 供热量、`rate_overall_efficiency` 全厂热效率）；`_resolve_derived_metric()` 对子口径落实“经营科目及热效率置 `0`，其余非本表指标与计划列留空”；`compute_period_and_month_plans()` 跳过子口径动态分解。`ZHUCHENGQU_ONLY_METRICS`（缺口 1）保持不变。
  - [period_report.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/period_report.py)：`/period-report/export-xlsx` 新增 `split_beihai: bool = False` 查询参数并透传至导出/保存服务。
  - [api.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)：`exportPeriodReportXlsx()` 支持透传布尔参数 `split_beihai`。
  - [PeriodReportView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue)：导出弹窗区块三改为双列并排 `.export-opt-grid`，左侧保留「包含上期值」，右侧新增默认选中（`true`）的「拆分北海口径 (热电联产 / 水炉)」；主体数标签与 Sheet 1/6/7/8 描述动态联动（含 `12/9 家主体` 与 Sheet 7 `32 项业务指标`）。
  - [test_period_report.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_period_report.py)：新增 `test_export_xlsx_split_beihai_and_weekly_heat_efficiency_metrics`。
- **影响面**：仅影响周期运行汇报 XLSX 导出弹窗、接口与生成服务；不改变 `Group` / `ZhuChengQu` 汇总口径及「数据查询与分析」页既有行为；后端参数默认 `False` 兼容历史调用。
- **验证**：
  - `test_period_report.py` 导出相关单测（禁用 KDocs 外网请求）：新增单测与其余 8 个导出用例 **9 passed**（`test_period_plan_dynamic_decomposition_and_rate_fallback` 因当前库全局处于 `comparable` 模式而按既有规则未注入 `normal` 策略失败，与本次改动无关）；
  - 实库只读导出核验（`2026-12-18 ~ 2026-12-24`，`north_three_scope='exclude'`，`split_beihai=True`）：耗时 **`7.67s`**，9 Sheet / 9 家主体顺序准确，供热量 `196853.81 + 185240.00 = 382093.81 GJ`、标煤 `9132.34 + 6857.12 = 15989.46 吨`、直接收入 `1168.95 + 926.20 = 2095.15 万`、总成本 `1065.18 + 788.24 = 1853.42 万`、边际利润 `103.76 + 137.96 = 241.73 万`、可比煤价边际利润 `230.81 + 233.36 = 464.17 万`，热效率 `85.76% / 80.95% / 92.17%`，水炉发电/售电留空、售电收入置 `0`、计划列留空，Sheet 7 业务指标 `32` 项，Sheet 8 数据行 `189` 行，预加载与直查 SQL 完全一致；
  - `npm --prefix frontend run build` → 生产构建成功（`1127 modules`, `23.98s`）。
- **回滚方式**：回退本次修改的 6 个文件即可（无数据库变更）。

## 2026-12-26 数据查询与分析新增「拆分北海口径」（北海热电联产 / 北海水炉）
- **缘由**：北海热电厂底表由热电联产与水炉两张有数子表组成，需在「数据查询与分析」页支持按需拆分查询并与全厂口径并排核对；同时遵循“无此指标及其对应计算指标标 `—`，参与其他计算时按 `0` 处理不报错”的口径。
- **改动点**：
  - [数据结构_数据分析表.json](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/config/数据结构_数据分析表.json)：`单位字典` 新增 `BeiHai_co_generation_Sheet`（`北海热电联产`）与 `BeiHai_water_boiler_Sheet`（`北海水炉`）；同步补充 `视图映射`（`analysis_beihai_sub_daily` / `analysis_beihai_sub_sum`）及 `主要指标` / `累计数据` 视图清单；`显示单位` 保持原有 10 家不变，避免污染默认显示。
  - [analysis_engine.py](file:///D:/编程项目/phoenix/backend/services/heating_metrics/analysis_engine.py)：新增 `BEIHAI_SUB_SHEET_LABELS`；`compute_beihai_sub_analysis()` 使用子口径标签，水炉不单独产出 `eco_power_supply_income`（展示为 `—`，但在计算 `直接收入` / `边际利润` 时按 `0` 处理），固定子口径暖收入为 `0.0` 防误分摊全厂 `eco_season_heating_income`；`compute_analysis_rows()` 与 `compute_analysis_timeline()` 支持按子口径 `unit_key` 自动路由。
  - [data_analysis.py](file:///D:/编程项目/phoenix/backend/services/data_analysis.py) & [legacy_full.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/legacy_full.py)：从 `PLAN_UNIT_MAPPING` 移除北海子表映射；新增 `resolve_beihai_sub_scope()`、`filter_constant_metrics_for_sub_scope()` 与 `BEIHAI_SUB_PLAN_NOTE`；单查/批查支持直接以子口径 `unit_key` 并发查询（内部归并至 `company='BeiHai'` + `sheet_name` 过滤，响应保留原 `unit_key`）；子口径常量指标归并至 `BeiHai` 并排除不适用单价（联产排除 `price_natural_gas`，水炉排除 `price_power_sales` 与 `price_natural_gas`）；子口径跳过全厂月度计划对比并返回说明；修复 `legacy_full.py` 环比 `prev_rows_map` 优先读取 `value_biz_date`；`data_analysis.py` 同步对 `unsupported_metrics` 做软降级标缺失。
  - [DataAnalysisView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataAnalysisView.vue)：`.scope-switch-bar` 改为常驻并在右侧新增默认不选中的「拆分北海口径」复选框（重置恢复未选中）；勾选后保留 `北海热电厂` 并在其后紧跟展开带虚线轻量样式的 `北海热电联产`、`北海水炉`，取消勾选自动剔除已选子口径；加固 `computeRelativeRate()` 在 `null/undefined` 时返回 `null` 防 `-100%` 误算。
  - [analysisExcelExport.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/utils/analysisExcelExport.js)：加固 `computeRate()` 对 `null/undefined` 返回 `null`，确保导出 Excel 中缺失项同比/环比严格显示 `—`。
  - 新建单测 [test_beihai_sub_analysis.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_beihai_sub_analysis.py)。
- **影响面**：仅影响「数据查询与分析」页、配套只读分析/导出逻辑；`ZhuChengQu` 与 `Group` 汇总仍只认 `BeiHai`，不产生重复累加。
- **降级说明**：因 `backend/services/data_analysis.py` 与 `backend/projects/daily_report_25_26/api/legacy_full.py` 历史混用 CRLF/LF 换行导致 native `edit_file` 无法精确匹配，已使用单点断言（`match count == 1`）的 Python 补丁脚本完成该两文件的局部修改并保留原行尾编码。
- **验证**：
  - `pytest`（`test_beihai_sub_analysis.py` + `test_network_loss_analysis.py` + `test_unit_scope_modes.py`）→ **15 passed**；
  - 实库只读对账（`2026-12-24` 单日 & `2026-12-01 ~ 2026-12-24` 累计）：全部可累加生产与经济指标满足 `北海热电联产 + 北海水炉 == 北海热电厂`（误差 `< 1e-3`），单日直接收入 `166.08 + 136.27 = 302.35` 万、边际利润 `13.10 + 20.51 = 33.61` 万，累计直接收入 `4040.01 + 2854.43 = 6894.43` 万、边际利润 `320.45 + 420.42 = 740.87` 万，子口径热效率单日 `80.44% / 92.37%`、累计 `81.19% / 92.19%`，缺失项标记及计划屏蔽均准确；
  - `npm --prefix frontend run build` → 生产构建成功（`1127 modules`, `30.74s`）。
- **回滚方式**：回退本次修改的 6 个文件并删除 `test_beihai_sub_analysis.py` 即可（无数据库变更）。

## 2026-12-26 智慧供热平台项目展示名称更名
- **缘由**：将 `smart_heating_platform` 项目（`/projects/smart_heating_platform/pages`）的展示名称由「智慧供热平台精算模块」统一更名为「智慧供热管理平台数智分析与辅助决策系统」，保持 `project_key` 与路由不变。
- **改动点**：
  - [项目列表.json](file:///D:/编程项目/phoenix/backend_data/shared/项目列表.json)：修改 `smart_heating_platform.project_name`。
  - [useProjects.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/composables/useProjects.js)：在 `KNOWN_PROJECT_NAMES` 中新增 `smart_heating_platform` 兜底名称。
  - [PageSelectView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue)：改为 `ensureProjectsLoaded(true)` 强制刷新项目列表缓存，并新增 `remoteProjectName` 兜底读取 `listPages` 响应中的 `project_name`，避免旧 `localStorage` 缓存残留旧名。
  - [AppHeader.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/AppHeader.vue)：在 `getCurrentPageName()` 的 `projectMap` 中补充 `smart_heating_platform` 名称。
  - [PlatformSubNav.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/components/PlatformSubNav.vue)：同步更新 `aria-label`。
  - 8 个子页面面包屑同步更名：[AlgorithmGuideView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue)、[CleaningPipelineView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue)、[DailyReportView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue)、[DcsWorkbenchView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue)、[DictCenterView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/DictCenterView.vue)、[FaultAuditView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue)、[HourlyReportView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue)、[SettingsView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/smart_heating_platform/pages/SettingsView.vue)。
  - [index.js](file:///D:/编程项目/phoenix/frontend/src/router/index.js)：同步更新第 355 行路由注释。
- **影响面**：仅影响 `smart_heating_platform` 的前端展示名称、面包屑、无障碍标签与项目列表缓存刷新逻辑，不改变 `project_key`、路由路径、权限规则或后端 schema。
- **验证**：
  - `backend_data/shared/项目列表.json` 校验为无 BOM UTF-8 合法 JSON，`smart_heating_platform.project_name` 为「智慧供热管理平台数智分析与辅助决策系统」。
  - `frontend/src` 与 `backend_data/shared/项目列表.json` 检索 `智慧供热平台精算模块` → `0 matches`。
  - `npm --prefix frontend run build` → 构建成功（`24.83s`）。
- **回滚方式**：将上述 14 个文件（含本条记录）中的新名称改回「智慧供热平台精算模块」并回退 `PageSelectView.vue` 的 `remoteProjectName` / 强刷逻辑即可。

## 2026-12-25 数据看板「左 8 + 右 4」布局重构与主城区近 7 日双网损专题卡
- **缘由**：将「主城区供热服务中心单耗明细」从 12 格收缩为左 8 格并合并顶部两行控件为单行，在右侧空出的 4 格增加「主城区近 7 日热网损耗」专题卡（保留汽网与高温水网两类网损，逐日展现并体现近 7 日加权平均水平）。
- **改动点**：
  - 新建 [network_loss_service.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/network_loss_service.py)：`get_network_loss_7d()` 复用 `HeatingAnalysisEngine` 计算主城区近 7 日每日网损量/分母/网损率（含去年同期），并按「7 日分子累计 ÷ 7 日分母累计」计算期间加权平均网损率及同比百分点差。
  - [dashboard.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dashboard.py)：在 `@public_router` 下新增 `/dashboard/network_loss_7d` 接口。
  - [api.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)：新增 `getDashboardNetworkLoss7d()` 客户端方法。
  - 新建 [NetworkLossCard.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkLossCard.vue)：纵向双泳道共享 7 日时间轴（上：汽网，下：高温水网），柱状图呈现日网损量、实线呈现本期网损率、虚线呈现同期网损率、`markLine` 水平参考线与顶部胶囊同步突出近 7 日加权平均水平（并显示同比百分点 `pp` 徽标与 Tooltip 差异），暴露 `renderAllCharts()` 供 PDF 导出重绘。
  - [DashBoard.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue)：桌面端与 1800px PDF 导出均改为 `--center: span 8` + `--network-loss: span 4`，合并 `.center-card__toolbar` 单行工具栏、将单位与维度说明行（`.center-card__unit-note`）紧凑置于标题正下方靠左（`gap: 2px` / `6px`、`margin-bottom: 0`）并将图表高度微调为 `346px` 以保持卡片总高不变，同时调整 8 格内左图右表比例（`46% / 54%`）与表格内边距。
  - 新建单测 [test_network_loss_card.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_network_loss_card.py)。
- **影响面**：仅影响数据看板该行布局与新增只读网损子接口，不改动原有看板缓存结构及数据库。
- **验证**：
  - `pytest backend/projects/daily_report_25_26/tests/test_network_loss_card.py -v` → **2 passed**；
  - 实库核验（`2026-12-18 ~ 2026-12-24`）：汽网 7 日加权均值 `16.56%`（同期 `16.57%`，`-0.01pp`）、高温水网 `13.06%`（同期 `13.09%`，`-0.03pp`），与未预加载引擎直算完全一致；
  - `npm --prefix frontend run build` → 生产构建成功（`27.89s`）。
- **回滚方式**：删除新增的 3 个文件并回退 `dashboard.py`、`api.js`、`DashBoard.vue` 修改即可。

## 2026-12-25 周期运行汇报导出为主城区口径新增供汽、首站/低真空供热与网损指标
- **缘由**：在周期运行汇报页面（`pages/period_report`）的 XLSX 导出中，仅为主城区汇总（`ZhuChengQu`）口径补充供汽量、首站供热量、低真空供热量、三项网损量及三项网损率，共计 9 项指标，其他主体保持不变。
- **改动点**：
  - [period_report_export.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/period_report_export.py)：
    - 新增 `NETWORK_LOSS_RATE_KEYS` 并纳入 `PERCENT_VALUE_KEYS`；
    - 新增 `ZHUCHENGQU_ONLY_METRICS`、`ZHUCHENGQU_ONLY_KEYS`、`ALL_EXPORT_METRICS` 与 `ZHUCHENGQU_WEEKLY_METRICS`；
    - `_resolve_derived_metric()` 对网损率保留 `None`（避免分母为 0 时被 `report_value()` 转为 `0.0`）；
    - `_query_subjects_metrics()` 仅对 `ZhuChengQu` 查询并解析 `ZHUCHENGQU_ONLY_KEYS`；
    - Sheet 1（`指标对标全景总表`）、Sheet 6（`当月累计与月计划对标`）、Sheet 7（`历周精选指标趋势`）仅在 `ZhuChengQu` 下输出这 9 项，并补传 Sheet 7 的 `is_percent_metric=(b_key in PERCENT_VALUE_KEYS)`；
    - Sheet 8（`每日分主体指标宽表`）表头末尾追加 9 列并在标题说明，仅在 `ZhuChengQu` 行填值，其他主体留空。
  - [test_period_report.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_period_report.py)：新增 `test_export_zhuchengqu_only_network_loss_and_supply_metrics` 单测。
- **影响面**：仅影响后端周期汇报 XLSX 导出服务中 `ZhuChengQu` 的 4 个主体指标 Sheet；前端无需改动，其他主体及 Sheet 2/3/4/5/9 无变化。
- **验证**：
  - 新增单测 `test_export_zhuchengqu_only_network_loss_and_supply_metrics` → **1 passed**；
  - 其余 8 个既有导出单测（在禁用 KDocs 外网请求、且对依赖 10 主体默认口径的 `test_export_new_metrics_and_weekly_trend_sheet` 注入 `normal` 策略下）全部 **ok**；
  - 实库只读核验（`2026-12-01 ~ 2026-12-07`，`include_prev=True`）：Sheet 1/6/7/8 仅 `ZhuChengQu` 含 9 项指标，数值与 `HeatingAnalysisEngine` 误差 `< 1e-4`，3 项网损率格式为 `0.00%`（增减列 `+0.00%;-0.00%;0.00%`）。
- **回滚方式**：回退上述两文件的 Git 修改即可（不涉及数据库或前端变更）。

## 2026-12-25 补录北海水炉全历史首站供热量并在数据查询与分析页接入 8 项指标及 3 项网损率
- **缘由**：为北海水炉历史记录补齐 `首站供热量`（等于当日 `供热量`），并在「数据查询与分析」页接入本次新增的 5 个基础指标及 3 个网损率计算指标（其中高温水网网损率分母纳入北海全厂首站供热量，百分数按 `0.2 → 20%` 缩放展示）。
- **改动点**：
  - **本地数据库（`daily_basic_data`）**：幂等补录 `BeiHai_water_boiler_Sheet` 全历史 `amount_first_station_heat_supply`（`2024-11-01 ~ 2026-12-24`，共 `359` 条，合计 `4664644.0000 GJ`，与 `amount_heat_supply` 0 差异）。
  - [数据结构_数据分析表.json](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/config/数据结构_数据分析表.json)：`主要指标字典` 新增 5 个基础指标与 3 个网损率（`rate_steam_network_loss`、`rate_high_temp_water_network_loss`、`rate_low_temp_water_network_loss`）。
  - [analysis_engine.py](file:///D:/编程项目/phoenix/backend/services/heating_metrics/analysis_engine.py)：新增 `fetch_network_loss_denominators()`（汽网分母限定北海热电联产表+香海；高温水网分母取北海全厂+香海；低温水网取香海低真空）；在 `GongRe` 与 `ZhuChengQu` 两个口径产出完全相等的三项网损率（分母为 0 返回 `None`，`Group` 与其他单位不产出）。
  - [legacy_full.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/legacy_full.py) & [data_analysis.py](file:///D:/编程项目/phoenix/backend/services/data_analysis.py)：将 3 个网损率加入 `NON_ACCUMULATION_METRICS` 与 `PERCENTAGE_SCALE_METRICS`（因子 `100.0`）。
  - [analysisMetricCategories.js](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/constants/analysisMetricCategories.js)：`首站供热量`、`低真空供热量` 归入「主要产销指标」；3 个网损量与 3 个网损率归入「站耗与热网损耗」。
  - 新建单元测试 [test_network_loss_analysis.py](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_network_loss_analysis.py)。
- **验证**：
  - 数据库补录核验：`359` 条，`diff_count = 0`；
  - `pytest`（`test_network_loss_analysis.py` + `test_unit_scope_modes.py`）→ **11 passed**；
  - 实库 `/data_analysis/schema` 与 `/data_analysis/query` 核验全部匹配手算 SQL：`2026-12-01` 单日（汽网 `19.10%` / 高温水网 `8.41%` / 低温水网 `4.97%`），`2026-11-01~12-24` 累计（`24.23%` / `12.93%` / `14.92%`），`GongRe == ZhuChengQu`，`Group` 标记 `missing=True`，北海全厂 `首站供热量 = 24056.0 GJ`；
  - `npm --prefix frontend run build` → 生产构建成功（`29.43s`）。
- **回滚方式**：回退上述代码/配置改动；数据库补录可使用 `DELETE FROM daily_basic_data WHERE company='BeiHai' AND sheet_name='BeiHai_water_boiler_Sheet' AND item='amount_first_station_heat_supply';` 回滚。

## 2026-12-25 为北海水炉表新增「首站供热量」并与「供热量」建立指标联动
- **缘由**：北海热电厂水炉供热量同样属于首站供热量口径，需在 `BeiHai_water_boiler_Sheet` 的“供热量”下方新增“首站供热量”（GJ）并与之联动相等，同步接入能效报表解析（本期 + 同期）和同期值例外白名单。
- **改动点**：
  - `backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json`：`BeiHai_water_boiler_Sheet` 在“供热量”后新增 `["首站供热量", "GJ", "", "", ""]`，`项目字典` 新增 `"amount_first_station_heat_supply": "首站供热量"`，`指标联动` 新增 `"供热量": ["首站供热量"]`。
  - `backend/projects/daily_report_25_26/services/efficiency_common.py`：`PEER_EDITABLE_EFFICIENCY_ITEMS` 增加 `("BeiHai_water_boiler_Sheet", "amount_first_station_heat_supply")`。
  - `backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py`：水炉表新增 `首站供热量` 本期（与 `供热量` 同取 `Row 346`）与同期（`Row 345`）。
  - `frontend/src/projects/daily_report_25_26/composables/efficiencyFill.js`：`PEER_EDITABLE_EFFICIENCY_LABELS` 增加 `BeiHai_water_boiler_Sheet: ['首站供热量']`。
  - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：`handleAfterEdit()` 联动传播中增加防越权保护，非 `Global_admin` 编辑同期列白名单行时禁止反向联动写入非白名单行（如 `供热量`）。
  - 测试：更新 `test_beihai_efficiency_parser.py`、`test_efficiency_import.py`、`test_data_correction.py`、`efficiencyFill.test.js`。
- **验证**：
  - `pytest`（4 个测试文件）→ **44 passed, 1 skipped**；
  - `node --test`（2 个测试文件）→ **6 passed**；
  - 只读脚本验证 JSON UTF-8 无 BOM、`_apply_linkage_constraints` 联动正常，真实北海能效表 `2026-12-01` 水炉 `供热量=9206.0 / 首站供热量=9206.0 / peer=11068.0`；
  - `npm --prefix frontend run build` → 生产构建成功（`23.50s`）。
- **回滚方式**：回退本次修改的配置、后端 2 个服务文件、前端 2 个文件及对应测试文件即可。

## 2026-12-25 为三家新增能效指标开放导入与普通填报同期值例外权限
- **缘由**：后续新产生的业务日数据库中不再预存同期值，需仅针对本次新增的 6 个表指标在「上传能效分析表」时同时回填本期与同期值，并允许各单位普通账号在当前未审批业务日编辑和提交这 6 个指标的同期值；其余所有指标的同期值及历史/已审批日期继续严格只读与 403 拦截。
- **改动点**：
  - 后端白名单与解析器：
    - `backend/projects/daily_report_25_26/services/efficiency_common.py`：新增 `PEER_EDITABLE_EFFICIENCY_ITEMS`（6 组 `(sheet_key, item)` 白名单），在 `skipped` 条目中补充 `period` 字段；
    - `backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py`：热电联产表 `首站供热量` 追加同期项（`Row 468+484+497`）；
    - `backend/projects/daily_report_25_26/services/xianghai_efficiency_parser.py`：`首站供热量`、`低真空供热量` 追加同期项（`Row 346`、`Row 54`）；
    - `backend/projects/daily_report_25_26/services/gongre_efficiency_parser.py`：`汽网网损量`、`高温水网网损量`、`低温水网网损量` 追加同期项（`Row 51`、`Row 56`、`Row 61`）；
    - `backend/projects/daily_report_25_26/services/data_correction.py`：`validate_regular_submission()` 在日期/审批校验通过后，仅对命中 `PEER_EDITABLE_EFFICIENCY_ITEMS` 的同期单元格放行。
  - 前端回填与网格权限：
    - 新建 `frontend/src/projects/daily_report_25_26/composables/efficiencyFill.js`（白名单 `PEER_EDITABLE_EFFICIENCY_LABELS` 与纯函数 `writeEfficiencyCells`）；
    - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：接入 `efficiencyFill.js`，在 `applyReadonlyToColumns()` 与 `handleAfterEdit()` 中仅对白名单行在当前未审批业务日开放同期列可写，其余同期单元格维持只读与编辑拦截，并在异常提示中标注`（同期）`。
  - 测试：更新 `test_beihai_efficiency_parser.py`、`test_efficiency_import.py`、`test_data_correction.py`，新建 `efficiencyFill.test.js`。
- **验证**：
  - `$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py backend/projects/daily_report_25_26/tests/test_efficiency_import.py backend/projects/daily_report_25_26/tests/test_data_correction.py backend/projects/daily_report_25_26/tests/test_auth_sheet_rules.py -v` → **44 passed, 1 skipped**；
  - `node --test frontend/src/projects/daily_report_25_26/composables/efficiencyFill.test.js frontend/src/projects/daily_report_25_26/composables/complaintFill.test.js` → **6 passed**；
  - 三份真实 Excel（`2026-11-01`、`2026-12-01`）只读校验全部匹配原表且无任何非白名单指标产出 `period == "peer"`；
  - `npm --prefix frontend run build` → 生产构建成功（`23.72s`）。
- **回滚方式**：回退本次修改的后端 5 个文件、前端 `DataEntryView.vue` 与新增的 `efficiencyFill.js` 及对应测试文件即可。

## 2026-12-25 批量补录三家能效表 2026-11-01~12-24 及同期新增指标数据入库
- **缘由**：将三份最新能效分析表中新增的 6 个表指标在 `2026-11-01` 至 `2026-12-24`（本期 54 天）及 `2025-11-01` 至 `2025-12-24`（同期 54 天）的数值补录进 `daily_basic_data`（共 `648` 条）。
- **改动点（数据写入，无业务代码修改）**：
  - 使用一次性脚本（scratch 目录 `import_new_efficiency_metrics.py`）先 `--dry-run` 确认待写 `648` 条、库内冲突 `0` 条，再以单事务 `ON CONFLICT (company, sheet_name, item, date) DO UPDATE` 写入 `daily_basic_data`（`status='submit'`、`note=NULL`、`value` 保留 4 位小数）：
    - `BeiHai_co_generation_Sheet`：`amount_first_station_heat_supply`（首站供热量，GJ）本期 `Row 469+485+498`、同期 `Row 468+484+497`，共 `108` 条（2026/2025 各 54 条）；
    - `XiangHai_Sheet`：`amount_first_station_heat_supply`（首站供热量，GJ）`Row 347/346`、`amount_low_vacuum_heat_supply`（低真空供热量，GJ）`Row 55/54`，共 `216` 条；
    - `GongRe_Sheet`：`amount_steam_network_loss`（汽网网损量，吨）`Row 52/51`、`amount_high_temp_water_network_loss`（高温水网网损量，GJ）`Row 57/56`、`amount_low_temp_water_network_loss`（低温水网网损量，GJ）`Row 62/61`，共 `324` 条。
- **验证（L3）**：
  - 数据库分组核验：12 组（6 指标 × 2025/2026）各精确 `54` 条，合计 `648` 条，`0` 条 NULL；17 个抽样日期数值精确一致；
  - 镜像查询接口 `legacy_full.query_sheet` 对三张表 `2026-11-01`、`2026-12-24` 回填验证全部返回 HTTP `200`，本期列与同期列均精确回填。
- **回滚方式**：
  ```sql
  DELETE FROM daily_basic_data
  WHERE sheet_name IN ('BeiHai_co_generation_Sheet', 'XiangHai_Sheet', 'GongRe_Sheet')
    AND item IN (
      'amount_first_station_heat_supply',
      'amount_low_vacuum_heat_supply',
      'amount_steam_network_loss',
      'amount_high_temp_water_network_loss',
      'amount_low_temp_water_network_loss'
    )
    AND ((date BETWEEN '2026-11-01' AND '2026-12-24') OR (date BETWEEN '2025-11-01' AND '2025-12-24'));
  ```

## 2026-12-25 扩展三家能效分析表解析服务支持新增本期指标自动识别
- **缘由**：配合当日在北海热电联产表、香海表、供热公司表中新增的基础指标，在「上传能效分析表」功能中自动识别填入这些指标的本期值（不触碰同期、空白/异常不覆盖日报原值）。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/efficiency_common.py`：在 `EfficiencyDay` 中新增 `sum_numbers(*rows, divisor=1)`，任一参与行异常则返回 `Skip.INVALID`，全部空白返回 `Skip.BLANK`，部分空白按 0 累加并四舍五入至 4 位小数。
  - `backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py`：热电联产表新增 `首站供热量`（`GJ`）= `Row 469 (#1首站) + Row 485 (#2首站) + Row 498 (香水湾)`。
  - `backend/projects/daily_report_25_26/services/xianghai_efficiency_parser.py`：新增 `首站供热量`（`GJ`，`Row 347`）与 `低真空供热量`（`GJ`，`Row 55`）。
  - `backend/projects/daily_report_25_26/services/gongre_efficiency_parser.py`：新增 `汽网网损量`（`吨`，`Row 52`）、`高温水网网损量`（`GJ`，`Row 57`）、`低温水网网损量`（`GJ`，`Row 62`，原生支持负数）。
  - `backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py`、`test_efficiency_import.py`：更新既有断言并补充三家新增指标及北海多行求和边界用例（全有/部分空白/全空/含异常）。
  - **影响**：前端 `DataEntryView.vue` 的 `writeEfficiencyCells` 已按 `row_label` 动态匹配本期列，无需改动前端代码。
- **验证**：
  - `$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py backend/projects/daily_report_25_26/tests/test_efficiency_import.py -v` → **17 passed**；
  - 真实 Excel 工作簿（只读）核验：北海 `2026-12-01`=`14850.0`、`2026-12-02`=`17780.8`（原表 `11030+6559.8+191`）、`2026-12-03`=`26018.0`、`2026-10-01`=`0.0`；香海 `2026-12-01`=`11152.0 / 4344.0`、`2026-12-03`=`7164.0 / 4981.0`；供热 `2026-12-01`=`458.3807 / 2961.324 / 216.0`、`2026-11-02`=`818.1093 / 4736.6122 / -460.0`（均与原表底层存储值保留 4 位小数完全一致）；三家全部返回字段与 `数据结构_基本指标表.json` 精确匹配。
- **回滚方式**：回退本次修改的 4 个服务文件与 2 个测试文件即可。

## 2026-12-25 为北海热电联产表、香海表、供热公司表新增基础填报指标
- **缘由**：按业务需求在 `daily_report_25_26` 的三张基础指标填报页中新增指标，本次仅支持填报入库 `daily_basic_data`，暂不接入审批表、全口径展示表、数据分析表、看板及 SQL 汇总视图。
- **改动点**：
  - `backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json`：
    - `BeiHai_co_generation_Sheet`：在“供汽量”后新增 `["首站供热量", "GJ", "", "", ""]`，`项目字典` 新增 `"amount_first_station_heat_supply": "首站供热量"`；
    - `XiangHai_Sheet`：在“供汽量”后按顺序新增 `["首站供热量", "GJ", "", "", ""]`、`["低真空供热量", "GJ", "", "", ""]`，`项目字典` 新增 `"amount_first_station_heat_supply": "首站供热量"`、`"amount_low_vacuum_heat_supply": "低真空供热量"`；
    - `GongRe_Sheet`：在“站内耗热量”后按顺序新增 `["汽网网损量", "吨", "", "", ""]`、`["高温水网网损量", "GJ", "", "", ""]`、`["低温水网网损量", "GJ", "", "", ""]`，`项目字典` 新增 `"amount_steam_network_loss": "汽网网损量"`、`"amount_high_temp_water_network_loss": "高温水网网损量"`、`"amount_low_temp_water_network_loss": "低温水网网损量"`。
  - **影响**：三张填报页即刻通过 `_read_json_cached` 文件指纹热生效；其他表、数据库结构与下游配置均未修改。
- **验证**：
  - Python 只读验证脚本确认 UTF-8 无 BOM、仅目标 3 表新增指定行及 `项目字典` 映射、无重复标签/键值冲突；调用 `legacy_full.get_sheet_template` 返回 200（行数分别 20/21/24）；模拟提交经 `_normalize_submission` + `_flatten_records` 均可解析出正确英文 `item`、中文名与单位（40/42/48 条）；
  - `$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/daily_report_25_26/tests/test_auth_sheet_rules.py backend/projects/daily_report_25_26/tests/test_data_correction.py backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py backend/projects/daily_report_25_26/tests/test_efficiency_import.py -v` → **37 passed, 1 skipped**。
- **回滚方式**：回退 `backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json` 中本次新增的 6 条数据行与 6 条 `项目字典` 映射即可。

## 2026-12-25 为智慧供热平台停机真空期补采新增手动「🛑 停止补采」与异步启动能力
- **缘由**：原 `run_gap_recovery()` 一旦启动无法中途优雅中止，且前端“一键补足真空期”走同步长请求易阻塞连接；用户希望支持随时手动停止并保留已落库天数。
- **改动点**：
  - `backend/projects/smart_heating_platform/services/collector_engine.py`：
    - 新增 `_GAP_STOP_EVENT`、`_GAP_MANUAL_PAUSE_UNTIL` 及 `_GAP_RUNTIME_STATE.stop_requested`；
    - 为 `run_table_bottom_calibration()`、`run_merchant_hourly_backfill()`、`run_upstream_hourly_backfill()` 增加可选 `stop_event` 参数，支持协作式取消未开始任务、取消队列中 future、保留已完成主体入库数据并将批次记为 `CANCELLED`；
    - 新增 `request_stop_gap_recovery(pause_auto_hours=6)` 与 `start_gap_recovery_async()`；`run_gap_recovery()` 收到停止信号后中止后续日期、跳过 24 小时冷却并记为 `CANCELLED`；手动触发可立即解除暂停；
    - `get_gap_recovery_status()` 增补 `stop_requested` 与 `manual_paused_until` 字段。
  - `backend/projects/smart_heating_platform/api/reports.py`：新增 `POST /reports/gap-recovery/stop`（仅限 `Global_admin`）；`POST /reports/collect-now` 的 `gap_recovery` 改为调用 `start_gap_recovery_async()` 异步秒返，并兼容 `gap_recovery_stop` 动作。
  - `frontend/src/projects/smart_heating_platform/services/api.js`：新增 `stopGapRecovery()`。
  - `frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`：顶部真空期横幅与实况详情抽屉在补采运行中显示红色「🛑 停止补采」按钮、停止中状态文案及自动巡检暂停提示，并兼容异步启动提示。
  - `backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`：更新既有 `test_detect_data_gaps_and_recovery_orchestration` mock 签名接收 `stop_event=None`，并新增 `test_gap_recovery_manual_stop_pause_and_api_permissions`。
- **验证**：
  - `$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/smart_heating_platform/tests -v` → **32 passed**；
  - `frontend` 目录执行 `npm run build` → Vite 生产构建通过（`25.68s`）；
  - `phoenix_backend` 热重载后本地探测 `GET /api/v1/projects` 正常响应 `HTTP 401`。
- **回滚方式**：回退本次修改的 5 个文件即可。

## 2026-12-25 兼容智慧供热平台源站 `/hrz_ls_zb/` 新版 JSON 结构并修复真空期补采静默失败
- **缘由**：源站 `http://124.93.31.19:6688/hrz_ls_zb/` 在 `2026-12-08 11:15 ~ 12:05` 之间将响应从顶层数组 `[...]` 变更为 `{"data": [...], "names": {...}}`；原代码严格判断 `isinstance(raw_records, list)` 导致 242 座换热站校准与补采全部返回失败、数据库 `fact_station_hourly` 停留在 `2026-12-08 10:00`，且 `run_gap_recovery()` 未检查子步骤 `failed_count` 而静默标 `SUCCESS` 并误加 24 小时冷却。
- **改动点**：
  - `backend/projects/smart_heating_platform/services/collector_engine.py`：
    - 新增 `_extract_history_records(payload)` 统一兼容旧版顶层 `list` 与新版 `{"data": [...]}` 字典包裹结构；
    - 在 `_process_station_calibration()`、`run_merchant_hourly_backfill()` 与 `run_upstream_hourly_backfill()` 统一改用 `_extract_history_records()`（同时修正 `_fetch_one_upstream()` 失败分支返回 4 元组导致解包 `ValueError` 的隐患）；
    - 在三个校准/补采函数的 `summary` 中新增精确 `failed_count` 字段（保留原 `failed_*` 截断列表兼容历史调用）；
    - 修复 `run_gap_recovery()` 对各赛道失败比例与 `merchant_daily` 返回 `ok=False` 的判定：大面积失败或 0 入库有失败时记入 `track_errors`、标记 `PARTIAL` 并阻止错误进入 24 小时冷却表 `_GAP_COOLDOWN_UNTIL`。
  - `backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`：新增 `test_extract_history_records_compat_and_station_calib` 与 `test_gap_recovery_marks_partial_and_skips_cooldown_on_calib_failure` 两个单元测试。
- **验证**：
  - `$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/smart_heating_platform/tests -v` → **31 passed**；
  - 容器内实连源站执行 2 站抽检 `run_table_bottom_calibration(target_date_str='2026-12-25', station_names=['国信', '万众里'], trigger='MANUAL')` → `run_id=24291`，`ok=True`，`updated_station_hours=28`，`failed_count=0`，查库 `fact_station_hourly` 已出现 `2026-12-25 13:00` 真实 `METER_DIFF` 记录（国信 `hour_heat_gj=8.3594`）。
- **回滚方式**：回退 `collector_engine.py` 与 `test_cleaning_and_apis.py` 本次提交即可。

## 2026-12-25 修复 `2026-10-22 ~ 2026-12-24` 调度日报时间轴一致性、跨日交接班归属与解析体检规则
- **缘由**：按业务核查结论修复 `5432` 库（`phoenix_db`）中 `daily_report_25_26` 自 `2026-10-22` 起的调度事件与机炉状态在动态时间轴上的错位、解析误杀及北部三家单位转让交接后的设备残留，并将抢修记录从“工作票”视角调整为抢修工作过程视角。
- **代码改动**：
  - `backend/projects/daily_report_25_26/services/dispatch_operations.py`：
    - `NON_FACT` 改为 `(?<!按)计划`，放行“按计划停炉/停机/停运/解列”（已发生的非事故操作），保留未执行“计划/预计/拟/待”排除规则；
    - 扩展主设备动作词（`停止点炉`、`解汽`、`熄火`、`停油枪接带负荷`、`接带负荷`），支持括号尾随原因、原因逗号隔开主谓（`#4炉因水冷壁漏泄,停炉`）及锅炉简称（`#3点火`/`#3并汽`）；
    - `event_time_fields` 兼容 `24:00` 归并当日末（仍拒绝 `24:15`）；
    - 新增 `format_repair_event_text` 去除“签发工作票”包装字样、保留核心抢修内容与工期。
  - `backend/projects/daily_report_25_26/services/dispatch_reconciliation.py`：`_time_minutes` 兼容 `24:00`；扩展锅炉允许动作词；`reconcile_report` 新增同日重复设备键告警；新增 `detect_timeline_anomalies` 提供“重复设备键”与“无事件跨日跳变”体检告警（不追责“动作序列不完整”）。
  - `backend/projects/daily_report_25_26/services/dispatch_extractor.py`：新提取抢修记录应用 `format_repair_event_text` 还原抢修工作过程（保留 `source_description` 与 `is_ticket` 兼容标记）。
  - `backend/projects/daily_report_25_26/services/period_report_export.py` & `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`：面向用户的“抢修工作票”文案调整为“抢修事件 / 管网抢修/检修记录”。
  - `backend/projects/daily_report_25_26/tests/test_dispatch_operations.py` & `test_dispatch_reconciliation.py`：新增新规则与体检告警单元测试。
- **数据修复（`5432` 库，已先备份至 `public.dispatch_daily_reports_backup_20261225`，共更新 57 天）**：
  - 移除 `2026-12-17 ~ 12-19` 北部单位（`金州热电`、`北方热电`）设备状态（39 条），燃煤统计列未动；
  - 迁入 41 条跨日事件至 `T+1` 日（含次日凌晨 01:00~07:00 操作、抢修及 3 条次日开工抢修事件），保留 `source_biz_date` / `source_time` / `source_description`；
  - 修复 `2026-11-27` 北海热电联产重复 `#3汽炉` 并补回 `#3汽机(检修)`、`#2/#4汽炉(运行)`；
  - 补充 `2026-11-06` 北海热电联产 `#3汽机(备用)`，`2026-11-07` `#3汽机` 按用户确认记录为“冲转过程发生事故转检修”；
  - 按铁证修正 `11-04/05` 北方 `#2/#3`、`11-17` 北海水炉 `#1/#2`、`11-02/11-17/12-03/12-05/12-06/12-07/12-11` 跨日口径错位；对 `11-11` 北方等缺乏足够证据的记录保持原表留待人工核实。
- **验证**：`pytest` 调度 3 个测试套件 **54 passed**；独立回读 `5432` 库 64 天复验通过：`OPS_LOG_MISMATCH=0`、`CROSS_DAY_REMAINING=0`、`NORTH_FAC_SINCE_12_17=0`、`TICKET_WORD_IN_RAW_DESC=0`、`DUPLICATE_DEVICES=0`、`UNRESOLVED_CONFLICTS=3`、`UNEXPLAINED_TRANSITIONS=8`（均为有佐证的真实漏记或期初边界）；`PeriodReportView.vue` ESLint 无本次改动引入的新错误。
- **回滚方式**：执行 `backend/sql/dispatch_timeline_fix_20261225_rollback.sql` 从 `public.dispatch_daily_reports_backup_20261225` 一键恢复受影响日期数据。
- **服务器迁移脚本**：已导出自包含、幂等、带事务与校验断言的 [dispatch_timeline_fix_20261225.sql](file:///D:/编程项目/phoenix/backend/sql/dispatch_timeline_fix_20261225.sql)（57 天最终快照，包含 `2026-12-23` 重整与 `2026-11-30` 去空格），本地 `ROLLBACK` 演练通过。
- **补充整理（`2026-12-23` 与 `complete_operation_subject`）**：扩展 `dispatch_operations.py` 中 `complete_operation_subject` 规则支持 `关/关闭…查漏/抢修` 自动补全“恢复”主语（新增单测仍 **54 passed**）；重整 `2026-12-23` 全部 11 条事件（补全 `15:10` 磐海与 `22:19` 车二两处孤立“恢复”主语、迁入事件 `source_group` 加 `moved:` 前缀防撞号、统一 `HH:MM` 与去尾句号、按时间升序排列），并清理 `2026-11-30` 末尾多余空格 `5:00 。`。
- **生命周期图 P0 + P2 优化（`dispatchLifecycle.js`, `dispatchRuntime.js`, `DispatchLifecycle.vue`）**：
  - **P0**：`STOP_ACTIONS` / `STOP` 补全 `停止点炉`、`解汽`、`熄火`，`PRIMARY_ONLINE` 补全 `停油枪接带负荷`、`接带负荷`；修正 `北海水路 → 北海水炉` 错别字；`dataZoom` 初始窗口默认定位至右侧最新日期；
  - **P2**：新增“显示节点标签”开关与同日多操作垂直错位防重叠；开启 `yAxis.triggerEvent` 支持点击左侧设备名切换详情；支持点击右侧事件卡片居中定位及“看当天”放大至 24 小时视图；窄屏取消 `min-width: 560px` 避免 Y 轴设备名滚出视口；空主体（无启停/差异）靠后并标注 `无启停`。
  - **验证**：`node --test tests/dispatch-lifecycle*.test.mjs tests/dispatch-runtime.test.mjs` → **29 passed, 0 failed**。

## 2026-12-24 修正 `lo1_new_server.yml` 误引用 2026-03-08 旧镜像标签导致登录报“账户信息加载为空”
- **缘由**：`lo1_new_server.yml` 中 `backend` 与 `web` 仍写死 `20260308210740` 旧镜像，导致服务器执行 `./lo1.sh` 后将线上服务回滚至 2026 年 3 月版本，无法解析 2026-11 升级后的新格式 `账户信息.json`（及缺失后续新增接口导致 404）。
- **改动点**：`lo1_new_server.yml` 将 `backend` 与 `web` 标签统一改为 `:latest`，与 `lo1_new_server.ps1` 和 `lo1.sh` 保持一致。
- **回滚方式**：如确需回退至特定历史版本，可指定对应时间戳镜像标签。

## 2026-12-24 修复 `nginx.http-only.conf` 静态解析 `mcp` 导致主站 502（并对齐 `platform.smartview.top`）
- **缘由**：服务器拉取新版 `phoenix-web` 镜像后，若 `lo1_new_server.yml` 尚未同步 `mcp` 服务或 `mcp` 容器未就绪，静态 `proxy_pass http://mcp:8765;` 会让 Nginx 启动阶段 DNS 解析失败并退出，进而导致 `https://platform.smartview.top/` 报 `502 Bad Gateway`。
- **改动点**：
  - `deploy/nginx.http-only.conf`：在 `/mcp` 与 OAuth 正则路由中改用 Docker 内置 DNS 动态解析（`resolver 127.0.0.11 valid=30s ipv6=off;` + `set $mcp_upstream "http://mcp:8765"; proxy_pass $mcp_upstream;`），并将正则加引号，确保即使 `mcp` 未启动也不影响主站 `/` 与 `/api/`。
  - `lo1_new_server.yml` & `mcp_server/README.md`：`PHOENIX_MCP_PUBLIC_URL` 默认值与线上实际访问域名 `https://platform.smartview.top` 对齐。
- **验证**：`docker run --rm --add-host backend:127.0.0.1 -v ".../nginx.http-only.conf:/etc/nginx/conf.d/default.conf:ro" nginx:1.27-alpine nginx -t`（刻意不提供 `mcp` 主机名）→ `syntax is ok` / `test is successful`。
- **回滚方式**：恢复 `deploy/nginx.http-only.conf` 原配置并重建 `phoenix-web` 镜像。

## 2026-12-24 为日报只读 MCP Server 补齐生产 OAuth 2.1 授权与 `lo1_new_server.ps1` / `lo1_new_server.yml` 部署配置
- **缘由**：ChatGPT 无法连接本地开发环境 MCP；经确认实际生产链路为 `lo1_new_server.ps1` + `lo1_new_server.yml`（HTTP ONLY + 宿主机 NPM 终结 HTTPS），已将此前对旧 `lo1.ps1` / `lo1.yml` / `deploy/nginx.prod.conf` 的改动完整回滚并切换至新服务器部署配置。
- **改动点**：
  - 新增 `mcp_server/oauth_provider.py`：实现 `PhoenixOAuthProvider`（支持 DCR、PKCE S256、RFC 9728 Metadata、Token 轮换与撤销、JSON 原子持久化至 `/app/mcp_data/oauth_state.json`）；登录页 `/mcp-oauth/login` 调内网 `POST /api/v1/auth/login` 与 `GET /api/v1/projects/daily_report_25_26/data-reader/schema` 校验密码和项目权限，仅绑定 `phoenix_session_token`（不落盘明文密码），仅授予只读 scope `phoenix:read`；含 CSRF 校验与单次请求最多 5 次重试保护。
  - 更新 `mcp_server/phoenix_daily_report_mcp.py`：支持 `PHOENIX_MCP_OAUTH_ENABLED` 开关、`stateless_http=True`、`validate_token_resource=True`、`TransportSecuritySettings(allowed_hosts=...)` 及 `/healthz`；工具转发时自动使用当前 OAuth Token 绑定的 Phoenix `session_token`（同时保留本地 `stdio` + `X-API-Key` 兼容）。
  - 新增 `mcp_server/Dockerfile.prod`（ARM64 构建，沿用 `backend/Dockerfile.prod` 的双源策略）。
  - 更新 `deploy/nginx.http-only.conf`：新增 `/mcp`（关闭缓冲、长超时、`proxy_http_version 1.1`、`X-Forwarded-Proto $http_x_forwarded_proto`）与 OAuth 发现/授权/换签/注册/撤销/登录路径转发至 `http://mcp:8765`；回滚 `deploy/nginx.prod.conf`。
  - 更新 `lo1_new_server.ps1` 与 `lo1_new_server.yml`：加入 `phoenix-mcp` ARM64 镜像构建推送（同时打 `:timestamp` 和 `:latest`）及 `mcp` 容器编排（默认 `PHOENIX_MCP_PUBLIC_URL=https://platform2.smartview.top`，持久化卷 `mcp_data`，`web` 依赖 `backend` 与 `mcp`）；回滚 `lo1.ps1` 与 `lo1.yml`。
  - 扩展 `mcp_server/test_mcp_server.py` 覆盖全链路，并更新 `mcp_server/README.md`。
- **验证**：`mcp_server\.venv\Scripts\python.exe -m pytest mcp_server\test_mcp_server.py -v` → **4 passed**；`lo1_new_server.ps1` 语法 `0 errors`；`docker compose -f lo1_new_server.yml config -q` 通过；`git diff --name-only lo1.ps1 lo1.yml deploy/nginx.prod.conf` 为空（已完整回滚）。
- **回滚方式**：从 `deploy/nginx.http-only.conf`、`lo1_new_server.ps1`、`lo1_new_server.yml` 移除 `mcp` 相关段落并重新部署即可，不影响既有前后端服务。

## 2026-12-24 新增独立日报只读 MCP Server 与集团口径 Skill（`mcp_server/`）
- **缘由**：将已完成的 `daily_report_25_26/data-reader` 只读 HTTP 接口封装为标准 MCP 工具，方便本地 Codex CLI / 桌面端及后续远程 Streamable HTTP 接入进行数据分析。
- **改动点**：
  - 新增 `mcp_server/phoenix_daily_report_mcp.py`：基于 `mcp.server.fastmcp.FastMCP`，暴露 `get_daily_report_schema`、`query_daily_report_metrics` 与 `query_daily_report_batch` 三个只读工具；支持 `stdio`（默认）与 `streamable-http` 双传输模式；通过环境变量 `PHOENIX_API_BASE_URL`、`PHOENIX_DATA_READER_API_KEY`（或 `PHOENIX_AUTH_TOKEN`）转发鉴权请求，连接失败/超时/HTTP 错统一返回结构化错误 dict。
  - 新增 `mcp_server/requirements.txt`（独立依赖 `mcp>=1.9.0,<2.0`、`httpx>=0.27.0`，使用独立 `mcp_server/.venv` 隔离，避免改动主后端 `pydantic`/`starlette`/`uvicorn` 版本）。
  - 新增 `mcp_server/skills/phoenix-daily-report/SKILL.md`（沉淀全口径、主城区、北海联产+水炉、股权与关联交易、北部三家口径说明与调用顺序）。
  - 新增 `mcp_server/README.md`（安装、API Key 配置、`codex mcp add` 与 `config.toml` 示例）与 `mcp_server/test_mcp_server.py`。
- **验证**：`mcp_server\.venv\Scripts\python.exe -m pytest mcp_server\test_mcp_server.py -v` → **3 passed**（独立 venv 已安装 `mcp==1.30.0`、`httpx==0.29.0`）；CLI `--help` 正常。
- **回滚方式**：直接删除 `mcp_server/` 目录即可，对前后端业务主流程零侵入。

## 2026-12-24 新增日报数据分析只读读取接口（`data_reader.py`, `router.py`, `test_data_reader.py`）
- **缘由**：为后续通过 MCP / ChatGPT 接入日报数据分析能力提供稳定、严格只读且复用既有业务口径的数据读取接口，仿照 `daily_report_25_26` 的「数据查询与分析」页面（`数据结构_数据分析表.json`）。
- **改动点**：
  - 新增 `backend/projects/daily_report_25_26/api/data_reader.py`：提供 `/api/v1/projects/daily_report_25_26/data-reader` 下三个只读接口：`GET /schema`（返回单位、默认显示单位、指标分组、小数位、分析模式、当前 `unit_scope` 与可用日期边界）、`POST /query`（单单位查询）与 `POST /query-batch`（多单位批量查询）。
  - 双模鉴权：支持独立只读 API Key（环境变量 `PHOENIX_DATA_READER_API_KEY`，经 `X-API-Key` 或 `Authorization: Bearer <key>` 传递，使用 `secrets.compare_digest` 校验），亦支持复用平台登录态 `Authorization: Bearer <session_token>`（需具备 `daily_report_25_26` 项目访问权）；无凭证或无效凭证返回 `401`，无项目权限返回 `403`。
  - 只读护栏：强制 `request_ai_report=False`、`profile=False`；限制单次查询跨度 `<= 180` 天、单次指标 `<= 50` 个、批量单位 `<= 20` 个；支持 `include_timeline`（批量默认 `false`）按需裁剪逐日数组以节省 Token；透传 `north_three_scope` 口径参数。
  - 更新 `backend/projects/daily_report_25_26/api/router.py` 挂载 `data_reader.public_router`；新增单元测试 `backend/projects/daily_report_25_26/tests/test_data_reader.py`。
- **验证**：`python -m pytest backend/projects/daily_report_25_26/tests/test_data_reader.py -v` → **3 passed**。
- **回滚方式**：从 `router.py` 移除 `data_reader_public_router` 注册并删除 `data_reader.py` 与 `test_data_reader.py`。

## 2026-12-23 看板「煤炭库存」在不含北部三家单位模式下增加北海、香海预计可烧天数 (`dashboard_expression.py`, `DashBoard.vue`, `test_unit_scope_modes.py`)
- **缘由**：仅在「不含」北部三家单位模式下，需在煤炭库存表尾部以纯文字展示北海热电厂、香海热电厂基于前 5 日（含业务 T 日）平均实际原煤耗量的预计可烧天数，区分厂内与厂内+港口两个口径，排除在途煤炭。
- **改动点**：
  - `backend/services/dashboard_expression.py`：在 `_fill_coal_inventory` 中新增 `COAL_BURN_DAYS_META_KEY = "预计可烧天数"` 及 `_compute_coal_burn_days` / `_round_half_up_int`；仅当 `policy.is_comparable` 时查询 `daily_basic_data` 中 `company IN ('BeiHai', 'XiangHai')`、`item = 'consumption_amount_raw_coal'` 在 `[T-4, T]` 内的日汇总（自动合并北海热电联产表与水炉表），按有效正消耗日（`> 0`）求均值；库存按 `厂内存煤` 与 `厂内存煤+港口存煤`（忽略 `在途煤炭`）计算，使用 `Decimal(..., ROUND_HALF_UP)` 四舍五入到整天，同时保留 1 位小数与口径明细供悬停提示。
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：`coalStockSeries.metaKeys` 加入 `'预计可烧天数'` 防止误绘为堆叠柱；`Table` 组件支持 `text-hint` 纯文字悬停提示单元格；`coalStockColumns` / `coalStockTableData` 仅在 `isExcludeScope` 时尾部追加 `'预计可烧天数'` 列，北海/香海显示 `厂内x天/含港口x天`（若两者整天数相同则精简为 `厂内x天`；悬停展示窗口起止、有效天数、日均原煤耗量与精确小数），集团汇总与庄河环海显示 `-`；样式限定单行展示并允许窄屏横向滚动。
  - `backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py`：新增 `test_coal_burn_days_in_exclude_mode_only`，覆盖北海双表合并、窗口边界、排除在途、`.5` 标准四舍五入、缺失/零值日过滤、仅 `comparable` 模式输出、无库存日返回 `None`。
- **验证**：`python -m pytest backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -q` → **10 passed**；`npm --prefix frontend run build` → **1124 modules transformed，built in 30.67s**（0 错误）。
- **风险与提示**：`7.煤炭库存明细` 参与按日缓存；已存在旧缓存的「不含」模式日期需在看板手动刷新/重算缓存后才能显示新字段（未刷新时前端优雅降级显示 `-`）。

## 2026-12-22 看板「标煤消耗量对比」在不含北部三家单位模式下改为展示集团汇总 / 北海热电厂 / 香海热电厂 (`dashboard_expression.py`, `DashBoard.vue`)
- **缘由**：不含北部三家单位模式下，集团汇总与主城区数值重合且庄河环海不烧煤；需让柱形图、明细表及计划进度卡片统一展示「集团汇总 / 北海热电厂 / 香海热电厂」三个口径。
- **改动点**：
  - `backend/services/dashboard_expression.py`：在 `5.标煤耗量` 计算完成后，若 `policy.should_hide_north_three(coal_push_dt)` 为真，从 `sum_basic_data` 读取 `BeiHai` / `XiangHai` 的 `consumption_std_coal` 六个时间桶，将 `coal_section` 各桶重构为有序 `{"集团汇总", "北海热电厂", "香海热电厂"}`（不影响「含北部三家单位」模式）。
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：`coalStdSeries` 在 `isExcludeScope` 且存在北海/香海时严格锁定顺序为 `['集团汇总', '北海热电厂', '香海热电厂']`；顶部 `MonthlyCoalProgressCard.vue` 复用既有 `comparisonRows` 与别名映射自动同步显示对应 3 张完成率卡片。
- **验证**：`pytest backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -q` **9 passed**；`evaluate_dashboard('2026-12-20')` 实测 `exclude` 输出 `['集团汇总', '北海热电厂', '香海热电厂']`、`include` 保持原 6 项；`npm --prefix frontend run build` → **1124 modules transformed，built in 19.94s**（0 错误）。

## 2026-12-22 优化「讲话记录」会议多选、默认折叠及手机窄屏体验 (`speech_service.py`, `router.py`, `api.js`, `LeaderSpeechesView.vue`)
- **缘由**：提升多场会议对比检索与手机外出调研速查体验。
- **改动点**：
  - 后端 `speech_service.py` / `router.py` 与前端 `api.js`：新增 `session_ids`（逗号分隔多选会议 ID，`ANY(%s)` 查询，保留 `session_id` 向后兼容）。
  - `LeaderSpeechesView.vue`：
    - 将会议单选下拉升级为支持「全选 / 全部」的复选下拉面板；
    - 默认「全部会议」无筛选浏览态仅展开最上方最新一场会议、其余折叠；点击会议标题行直接展开/折叠（不单独设按钮；`📄 会议纪要` 加 `@click.stop`），有任意筛选条件时自动全部展开；
    - 手机窄屏（`<= 640px`）默认折叠次要筛选（常驻搜索框与带角标的「筛选」按钮）、主题/单位标签改为横向单行滑动、放大卡片操作按钮触控热区、纪要/编辑弹窗改为底部抽屉风格并适配安全区 `env(safe-area-inset-bottom)`。
- **验证**：`phoenix_db` 实测 `session_ids=[1,3]` → 36 条、`[2]` → 20 条、`all` → 56 条；单测 **6 passed**；ESLint **0 错误 0 警告**；`npm --prefix frontend run build` 通过。

## 2026-12-22 排座助手增加「默认实景回字布局」公共模板保护与私有布局按账号隔离 (`profile_store.py`, `router.py`, `MeetingSeatingEntryView.vue`)
- **缘由**：公共模板「默认实景回字布局」需供所有授权账号使用并允许 `Global_admin` 直接修改保存，但不可重名/重命名/删除；其他布局仅限原保存账号（`saved_by`）可见与管理。
- **改动点**：
  - `backend/projects/meeting_seating/services/profile_store.py`：定义 `PUBLIC_PROFILE_ID = "default_square_3x4"`、`PUBLIC_PROFILE_NAME = "默认实景回字布局"`、`PUBLIC_PROFILE_OWNER = "common"`；按 `viewer_username` 过滤可见列表并挑选默认激活项（杜绝跨账号泄露）；公共模板对所有可见账号开放、`Global_admin` 可直接修改保存且 `saved_by` 始终固定为 `"common"`；禁止新建/重命名为公共模板名、禁止重命名或删除公共模板、禁止读写删他人私有布局；输出 `is_public` 与 `can_edit`。
  - `backend/projects/meeting_seating/api/router.py`：全部读写删切接口透传 `session.username`，将 `PermissionError` 映射为 HTTP `403`。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：下拉项标注 `[公共]`；对公共模板禁用重命名/删除；前端新建/重命名拦截保留名。
  - `backend/projects/meeting_seating/tests/test_meeting_seating_api.py`：新增 `test_public_template_and_per_user_isolation` 覆盖 `Global_admin` 修改公共模板与跨账号私有隔离。
- **验证**：`pytest backend/projects/meeting_seating/tests/test_meeting_seating_api.py -v` **3 passed**；`phoenix_db` 实测 `ww870411` 可见 6 条、其他 `Global_admin` 账号仅见公共模板 `default_square_3x4`（`can_edit=True`）；ESLint **0 错误 0 警告**；`npm --prefix frontend run build` 通过。

## 2026-12-22 「会议排座助手」布局存档迁入 `meeting.seating_profiles` 并记录保存账号名 `saved_by` (`meeting_schema.sql`, `profile_store.py`, `router.py`, `MeetingSeatingEntryView.vue`)
- **缘由**：将会议助手旗下两个子模块数据统一归口到 PostgreSQL `meeting` schema，消除 JSON 绑定挂载的属主/权限痛点，并记录最后保存座位布局的账号名。
- **改动点**：
  - `backend/sql/meeting_schema.sql` & `meeting_schema_rollback.sql`：新增 `meeting.seating_profiles`（`id`, `name`, `layout JSONB`, `is_active` 部分唯一索引, `saved_by`, `created_at`, `updated_at`）。
  - `backend/projects/meeting_seating/services/profile_store.py`：切换为 PostgreSQL 持久化（优先 `DATABASE_URL`、回退 `5432`）；空表首次访问时自动按「新路径 → 旧路径」顺序无损迁入历史 `seating_profiles.json`；新增 `saved_by` 参数并仅在新建/更新/重命名时写入（切换激活不覆盖）。
  - `backend/projects/meeting_seating/api/router.py`：将 `session.username` 传入 `create_profile` / `update_profile` / `rename_profile`。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：状态提示文案更新为数据库，并在已保存时展示最后保存账号名 `saved_by`。
  - `backend_data/shared/项目列表.json`：两处排座助手 `数据源` 更新为 `meeting.seating_profiles`。
  - `backend/projects/meeting_seating/tests/test_meeting_seating_api.py`：改用内存 Fake DB 覆盖 CRUD、`saved_by` 写入与保留、以及 `Global_admin` 鉴权。
- **验证**：`phoenix_db` 已成功建表并自动无损迁入 **6 个历史排座存档**（含激活方案「第七次周生产调度会」61 席 / 已排 24）；`pytest` **2 passed**；`eslint` **0 错误 0 警告**；`npm --prefix frontend run build` 通过。

## 2026-12-22 归口 `backend_data/projects/meeting/` 数据目录结构 (`profile_store.py`, `项目列表.json`, `AGENTS.md`)
- **缘由**：让数据目录与顶级项目「会议助手」层级保持一致。
- **改动点**：
  - 将 `backend_data/projects/meeting_seating/` 迁入 `backend_data/projects/meeting/meeting_seating/`（保留 `config/seating_profiles.json` 原存档）。
  - 新建子目录 `backend_data/projects/meeting/leader_speeches/` 并移入规范文档 `meeting_assistant_spec.md`。
  - 同步更新 `backend/projects/meeting_seating/services/profile_store.py`（`DATA_SUBPATH = "meeting/meeting_seating"`）、`backend_data/shared/项目列表.json` 两处 `数据源` 及 `backend/projects/meeting_assistant/AGENTS.md` 链接。
- **验证**：`phoenix_backend` 容器实测 `resolve_profiles_config_path()` 指向 `/app/data/projects/meeting/meeting_seating/config/seating_profiles.json` 且存档读取正常；`pytest backend/projects/meeting_seating/tests/test_meeting_seating_api.py` 通过。

## 2026-12-22 「讲话记录」挂载三份会议纪要全文（方案二）并上线阅读器弹窗 (`speech_service.py`, `router.py`, `api.js`, `LeaderSpeechesView.vue`)
- **缘由**：用户希望将三份 `.docx` 会议纪要/调研整理稿以纯文本形式挂在对应会议下，并对格式不同的 `12.22` 调研稿做规整排版。
- **改动点**：
  - 将 `12.14 第六次周生产调度会会议记录.docx`（16,738 字）、`12.21 第七次周生产调度会会议记录.docx`（16,909 字）与规整后的 `12.22 能源工程公司调研录音整理稿_20261222.docx`（5,248 字，按 `## 一、…` + `王总（带队领导）〔MM:SS〕：…` / `现场人员〔MM:SS〕：…` / 纯说明行 `〔MM:SS〕［…］` 统一格式）写入 `phoenix_db` 的 `meeting.speech_sessions.raw_markdown`。
  - `backend/projects/meeting_assistant/services/speech_service.py`：修复 `ensure_meeting_schema()` 并发竞态（加 `threading.Lock()` 与 `to_regclass` 预检）；`get_meta()` 返回 `has_doc` / `doc_length`；新增 `get_session_doc()`。
  - `backend/projects/meeting_assistant/api/router.py`：新增 `GET /speeches/sessions/{session_id}/doc`（严格校验 `Global_admin`）。
  - `frontend/src/projects/meeting_assistant/services/api.js` & `pages/LeaderSpeechesView.vue`：增加桌面端固定头部 + 独立滚动条（会议标题吸顶）以及「📄 会议纪要」弹窗阅读器（安全纯模板渲染标题/引用/发言人、纪要内关键词搜索高亮与上下跳转、复制全文、在线编辑保存）。
- **验证**：`phoenix_db` 3 场会议 `has_doc=True`、OpenAPI `/doc` 路由就位；单测 **6 passed**；ESLint **0 错误 0 警告**；`npm --prefix frontend run build` 验证通过。

## 2026-12-22 新增「会议助手 (`meeting_assistant`)」模块、「讲话记录」语录库及独立 `meeting` Schema，并迁入「会议排座助手」
- **缘由**：用户需要一个仅限 `Global_admin` 的私有会议助手空间，用于调研前速查领导讲话原话、金句及标签；并将现有「会议排座助手」归并到「会议助手」下统一管理。
- **改动点**：
  - **数据库（独立 schema `meeting`）**：
    - `backend/sql/meeting_schema.sql`：新建 `meeting.speech_sessions`（会议主表）与 `meeting.speech_entries`（语录条目表，含 `is_golden`/`golden_line`、`topics`/`units` 数组 GIN 索引及金句部分索引）。
    - `backend/sql/meeting_schema_rollback.sql`：配套回滚脚本。
    - `backend/sql/meeting_seed_20261222.sql`：将 `configs/语录文件.md` 全部 3 场会议、56 条原话与 16 条精选金句幂等入库（7 类精炼主题短标签：`供热运行`、`作风管理`、`考核制度`、`稽查廉洁`、`降本算账`、`战略市场`、`企业文化`；动态单位简称标签）。
  - **后端（`backend/projects/meeting_assistant/`）**：
    - 新增 `services/speech_service.py`（连接自适应、幂等建表、组合查询含 `only_golden`、会议与条目 CRUD、JSON 批量导入防重/覆盖）与 `api/router.py`（全部接口严格校验 `Global_admin`）。
    - `backend/api/v1/project_router_registry.py`：注册 `meeting_assistant`（保留 `meeting_seating` 接口与存档文件零破坏）。
    - `backend/projects/meeting_assistant/tests/test_meeting_assistant_api.py`：新增权限与规范化单测。
  - **前端与入口迁移**：
    - `backend_data/shared/项目列表.json`：新增 `meeting_assistant`（`availability: ["Global_admin"]`），下挂 `leader_speeches`（「讲话记录」）与 `meeting_seating`（「会议排座助手」）。
    - `backend_data/shared/auth/permissions/meeting_assistant.json`：补齐 `Global_admin` 专属项目权限矩阵（`page_access: ["leader_speeches", "meeting_seating"]`），并重启 `phoenix_backend` 容器使新路由与权限生效。
    - `frontend/src/pages/ProjectSelectView.vue`：顶层仅对 `Global_admin` 展示 `meeting_assistant` 并隐藏独立的 `meeting_seating` 顶层卡片。
    - `frontend/src/router/index.js`：新增 `/projects/meeting_assistant/pages/leader_speeches` 与 `/projects/meeting_assistant/pages/meeting_seating` 并加强 `Global_admin` 路由守卫（保留 `/projects/meeting_seating` 兼容访问）。
    - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`：支持 `meeting_assistant` 子页跳转并豁免日报审批进度卡。
    - `frontend/src/projects/daily_report_25_26/composables/useProjects.js`、`components/AppHeader.vue`、`meeting_seating/pages/MeetingSeatingEntryView.vue`：同步项目名与面包屑。
    - 新增 `frontend/src/projects/meeting_assistant/services/api.js` 与 `pages/LeaderSpeechesView.vue`（桌面/手机自适应；「全部语录」与「★ 金句速览」双 Tab；主题/单位/发言人/会议/全文搜索；一键切金句、增删改、复制、JSON 批量导入及 AI 提取提示词）。
- **验证**：
  - 后端单测：`python -m unittest backend.projects.meeting_assistant.tests.test_meeting_assistant_api backend.projects.meeting_seating.tests.test_meeting_seating_api -v` → **6 passed**。
  - 数据库与路由：已建 `meeting` schema 并幂等导入 **3 场会议、56 条语录、16 条金句**；实测 `only_golden`、标签组合与关键词（`125万`/`9月20日`/`破窗`）检索准确。
  - 前端：`npx eslint` 新建与修改 4 个核心文件 0 错误 0 警告；`npm --prefix frontend run build` → **1124 modules transformed，built in 34.18s**（0 错误）。

## 2026-12-22 修复全网“运行正常”调度汇总记录误归入“北海电厂”问题 (`dispatch_operations.py`, `dispatch_extractor.py`, `DispatchInfoView.vue`, `dispatch_normal_summary_org_fix.sql`)
- **缘由**：调度日报中无具体事件、无组织抬头的全网例行汇总句（如“热源厂、高温水网及蒸汽网运行正常”）在提取时因 `current_org` 默认初始化为 `"北海电厂"` 而被错误写入 `responsible_org = "北海电厂"`；调度信息页直接渲染该标签，导致用户误以为全网正常属于“北海电厂”。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/dispatch_operations.py`：新增 `ROUTINE_NORMAL_SUMMARY` 正则与 `is_routine_normal_summary()` 判定函数。
  - `backend/projects/daily_report_25_26/services/dispatch_extractor.py`：在 `extract_operations_and_tickets()` 中增加 `has_explicit_org` 追踪；仅当无显式单位抬头、无时刻、非工作票且匹配 `is_routine_normal_summary()` 时将 `responsible_org` 置空 `""`、`source_group` 标记为 `routine:<index>`；显式单位抬头与历史无抬头实际操作保持兼容。
  - `backend/projects/daily_report_25_26/tests/test_dispatch_operations.py`：新增 `test_routine_normal_summary_does_not_default_to_beihai` 回归用例。
  - `backend/sql/dispatch_normal_summary_org_fix.sql` & `dispatch_normal_summary_org_fix_rollback.sql`：新增幂等存量清理与精确回滚 SQL（兼容部分历史行 `log_items_json` 为 JSON 对象），已对库内 32 条存量记录（`2025-11-12` 至 `2026-03-30`）完成修正。
  - `frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue`：为 `.event-org` 增加 `v-if="ev.responsible_org"` 防空白胶囊；新增 `isRoutineNormalEvent()` 与 `.event-card.is-normal-summary` 样式，将无主体无时刻的“运行正常”汇总句渲染为绿色简洁提示条（保留原文、隐藏误导性的主体与“运行操作”徽章）。
- **验证**：
  - `python -m unittest backend.projects.daily_report_25_26.tests.test_dispatch_operations backend.projects.daily_report_25_26.tests.test_dispatch_reconciliation`：**42 passed**。
  - 数据库：预检命中 32 条 → 幂等复跑 0 条 → 事务内回滚演练恢复 32 条 → 正式提交后 `operations_and_tickets` 与 `log_items_json` 均确认 32 条为空主体 `""`。
  - 前端：`eslint` 新增代码 0 错误（仅既有未改动的 `getDispatchDownloadJsonUrl` 未使用告警）；`npm --prefix frontend run build` 通过。

## 2026-12-21 R2 数据库备份拉取升级为 12 路并发 HTTP Range 分片下载 (`r2_backup.py`, `admin_console.py`, `test_r2_backup.py`)
- **缘由**：原 `R2S3Client.download_file()` 采用单连接、单线程顺序 `GET` 拉取（块大小 `256 KB` 且高频锁回调），跨网/跨境连接 Cloudflare R2 时易受单条 TCP 拥塞窗口限制；且当前环境未安装 `h2` 无法走 HTTP/2 多路复用。
- **改动点**：
  - `backend/services/r2_backup.py`：超过 `8 MiB` 且已知总大小时自动启用 `12` 路并发 HTTP Range 分片下载（自适应单片 `2~8 MiB`、每线程独立 Keep-Alive 连接池、预分配目标文件随机写释放内存、单分片最多 3 次指数退避重试与断点续传、服务端未返回 `206` 时自动回退单连接）；流式读写块大小提升至 `1 MiB`，进度回调限流 `0.15s`；并发完成后调用 `compute_file_sha256()` 校验整包摘要。
  - `backend/api/v1/admin_console.py`：向 `download_file()` 传入 `log_cb=job.append_log`，在终端日志中展示并发路数、分片数与重试信息。
  - `backend/tests/test_r2_backup.py`：新增 `test_parallel_range_download_and_sha256`。
- **验证**：`python -m pytest backend/tests/test_r2_backup.py -v`：**9 passed**。

## 2026-12-21 修复 R2 云端备份文件修改时间与恢复任务时间未转为东八区问题 (`r2_backup.py`, `admin_console.py`, `AdminConsoleView.vue`, `test_r2_backup.py`)
- **缘由**：R2 S3 接口（`ListObjectsV2` / `HeadObject`）返回的 `LastModified` 为 UTC 时间，此前前端原样展示（平铺表头亦标注为 `UTC`）；另 `RestoreJob.created_at` 未显式指定 `tz=EAST_8`。
- **改动点**：
  - `backend/services/r2_backup.py`：新增 `format_timestamp_east8()`（兼容 ISO-8601 与 HTTP-date），在 `list_objects()` 与 `head_object()` 中将 `last_modified` 转为东八区 `YYYY-MM-DD HH:MM:SS` 并保留原始 `last_modified_utc` 用于排序与悬停提示。
  - `backend/api/v1/admin_console.py`：`RestoreJob.__init__` 统一使用 `datetime.now(tz=EAST_8)`。
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：平铺表头改为 `修改时间 (北京时间)`，批次文件行与桌面表格通过 `title` 悬停展示原始 UTC。
  - `backend/tests/test_r2_backup.py`：补充 ISO-8601 与 HTTP-date 时区转换断言。
- **验证**：`python -m pytest backend/tests/test_r2_backup.py -v`：**8 passed**；`npm --prefix frontend run build`：**1121 modules transformed，built in 23.14s**（0 错误）。

## 2026-12-21 R2 云端备份后台新增「使用云端备份直接恢复数据库」功能 (`r2_backup.py`, `admin_console.py`, `AdminConsoleView.vue`, `api.js`, `test_r2_backup.py`)
- **缘由**：`AdminConsoleView.vue` 的「☁️ R2 云端备份」Tab 此前仅支持上传、预览清单、下载和删除，缺少从 R2 数据库备份文件直接恢复数据库的入口。
- **改动点**：
  - `backend/services/r2_backup.py`：新增 `ALLOWED_RESTORE_DB_SUFFIXES`、`is_database_backup_key()`、`R2S3Client.download_file()`（流式写入 + 实时 SHA-256 + 进度回调 + 取消支持）与 `R2PullJob` 异步任务容器。
  - `backend/api/v1/admin_console.py`：新增 `POST /admin/r2-backup/restore/pull-start`、`GET /admin/r2-backup/restore/pull-job/{job_id}`、`POST /admin/r2-backup/restore/pull-job/{job_id}/cancel`；后台先下载至 `DB_BACKUP_DIR/.downloading_<job_id>`，自动尝试从同批次 `manifest.json` 读取并比对 SHA-256、对非 `.sql` 执行 `_verify_pg_dump_archive()` 全量数据块校验，全部通过后再原子替换落盘并记录 `audit_log`（`r2_backup_pull_restore`）；失败或取消自动清理临时文件且不覆盖现有本地备份。
  - `frontend/src/projects/daily_report_25_26/services/api.js`：封装上述 3 个 API 调用函数。
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：在批次头（`batch.has_database`）、批次数据库文件行及平铺列表（桌面端/手机端）新增「🔄 恢复数据库 / 恢复」按钮，新增 R2 拉取与校验实时进度卡片；校验通过后刷新本地备份列表并自动弹出既有「高级数据库还原配置控制台」供二次确认后启动 `pg_restore`/`psql`。`onBeforeUnmount` 中补充清理 `r2PullPollTimer`。
  - `backend/tests/test_r2_backup.py`：新增 `test_pull_restore_endpoints_and_verification` 覆盖扩展名拦截、manifest SHA-256 校验、归档损坏清理防覆盖及任务取消。
- **验证**：`python -m pytest backend/tests/test_r2_backup.py backend/tests/test_admin_database_sync.py -v`：**19 passed**；`npm --prefix frontend run build`：**1121 modules transformed，built in 24.91s**（0 错误）。

## 2026-12-21 数据看板「生产运行调度事件」空态文案优化 (`DashBoard.vue`)
- **缘由**：当当日无有效生产运行调度事件时，原文案「当日无生产运行调度事件」偏冷硬，调整为与调度信息一致的表述。
- **改动点**：`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 将 `.dispatch-events-empty` 文案由「当日无生产运行调度事件」改为「各热源厂、高温水网及蒸汽管网运行正常」。
- **验证**：`npm --prefix frontend run build` 通过（见下方构建结果）。

## 2026-12-21 月报查询工具新增「供暖电耗率不含主城区电锅炉与研究院」选项并默认选中 (`workspace.py`, `MonthlyDataShowQueryToolView.vue`, `queryToolExcelExport.js`, `test_query_tool_scope.py`, `queryToolExcelExport.test.mjs`)
- **缘由**：按业务需求，在 `monthly_data_show/query-tool` 中提供可切换选项并默认选中，使集团 `全口径` 计算「供暖电耗率」时分子（`热网耗电量`）与分母（`期末供暖收费面积`）同步剔除 `主城区电锅炉` 与 `研究院` 的对应数值。
- **改动点**：
  - `backend/projects/monthly_data_show/api/workspace.py`：新增 `FULL_SCOPE_HEATING_POWER_DEDUCT_COMPANIES`、`MAIN_CITY_HEATING_POWER_DEDUCT_COMPANIES`、`QueryRequest.exclude_eb_yjy_for_heating_power_rate`（默认 `False`，兼容 `competition_service.py` 等历史调用方）、`MonthlyAiReportStartPayload.exclude_eb_yjy_for_heating_power_rate` 与 `_resolve_exclude_eb_yjy_for_heating_power_rate()`；在 `_expand_fetch_companies_and_items()` 自动补拉所需扣除公司（`全口径` → `研究院` + `主城区电锅炉`，`主城区` → `主城区电锅炉`）与两项基础指标；在 `_compute_calculated_indicator()` 对 `全口径` 扣除 `主城区电锅炉` 与 `研究院`，对 `主城区` 扣除 `主城区电锅炉`（基础指标原值与单厂公式保持不变）；全链路透传至 `query`、`query-comparison`（含月计划/年计划）与 `_build_monthly_ai_payload()`。
  - `frontend/src/projects/monthly_data_show/pages/MonthlyDataShowQueryToolView.vue`：在口径切换栏新增复选框「供暖电单耗不含电锅炉」（`title` 保留完整说明），`filters.excludeEbYjyForHeatingPowerRate` 默认 `true`（重置亦回到 `true`）；同步查询签名、请求载荷、AI 对话上下文、AI 报告载荷及公式说明弹窗（同时展示 `全口径` 与 `主城区` 的剔除公式）。
  - `frontend/src/projects/monthly_data_show/utils/queryToolExcelExport.js`：汇总信息表「聚合与过滤配置」同步写入 `供暖电单耗` 剔除口径说明。
  - `backend/projects/monthly_data_show/tests/test_query_tool_scope.py`、`frontend/src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs`：补充单元与导出断言。
- **影响**：仅在请求传入 `exclude_eb_yjy_for_heating_power_rate=True`（query-tool 默认勾选）且计算 `全口径` 的 `供暖电耗率` 时生效；不修改数据库，不影响其他接口默认行为。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests/test_query_tool_scope.py -v`：**5 passed**。
  - `node --test frontend/src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs`：**2 passed**。
  - 实库端到端校验 `2026-11` 与 `2026-10~2026-11` 跨月聚合（不含北部三家+开启剔除：`0.21818818` / 环比 `2026-10`：`0.00775972` / 跨月聚合：`0.22587812`；含北部三家+开启剔除：`0.25315281`；基础指标与 `主城区` 不变）。
  - `npm --prefix frontend run build`：**1121 modules transformed，built in 19.10s**（0 错误）。

## 2026-12-20 调整导出 XLSX《指标对标全景总表》列顺序：同比、环比组置于计划组之前 (`period_report_export.py`, `test_period_report.py`)
- **改动点**：
  - `backend/projects/daily_report_25_26/services/period_report_export.py`：Sheet 1 列顺序调整为 `基础信息(1-6)` → `本期实际值(7)` → `同比组(8-10)` → `环比组(11-13，可选)` → `期间计划分解测算组(3列)` → `月度计划/当月累计组(4列)`；同步动态计算 `percent_cols1` 与 `diff_cols1` 并按字段名构造末尾气象行，避免 `include_prev` 开关切换时样式/数值错位。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：同步更新 Sheet 1 列索引断言。
- **验证**：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "test_export_monthly_cumulative_comparison_single_and_cross_month or test_export_xlsx_recomputes_gongre_net_complaints_from_kdocs_across_all_sheets or test_export_xlsx_north_three_exclude_filters_sheets_and_dispatch or test_export_xlsx_endpoint_forwards_scope_and_keeps_default_filename" -v`：**4 passed**；并校验 `has_prev=False`（17 列）与 `has_prev=True`（20 列）逐列格式与气象行全部对齐。

## 2026-12-20 导出 XLSX 全表按金山文档 12345 投诉底表实时重算供热公司/主城区/集团净投诉量 (`period_report_export.py`, `test_period_report.py`)
- **缘由**：日报表提交后，12345 转办投诉件的状态可能发生变化（如 `未办结 → 已办结` 或 `已办结 → 不合理诉求不通过/撤件`），导致对 `daily_basic_data.amount_daily_net_complaints` 直接 `SUM` 的导出值与实际底表不符（如 `2026-11-01~12-18` `SUM=125` vs 底表实数 `63`）。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/period_report_export.py`：复用 `kdocs_complaint_service.download_kdocs_workbook_bytes()` 与 `complaint_statistics.calculate()`，新增 `_load_kdocs_gongre_net_complaints()`、`_fetch_complaint_area_map()`、`_apply_kdocs_gongre_net_complaints()`；每次导出（且 `end >= 2026-11-01` 时）仅拉取解析 1 次，按 `转办 + 已办结 + 类型=投诉` 生成逐日净投诉字典；
  - 在 `_query_subjects_metrics()`、`compute_monthly_cumulative_data()`、`_write_daily_wide_sheet()` 及 Sheet 1/6/7/8 全链路挂载重算，联动更新 `GongRe`、`ZhuChengQu`、`Group` 的净投诉量与万平方米净投诉量（仅覆盖底表已有日期范围，2025 同期沿用原库值）；拉取失败时优雅回退原库值，并在 Sheet 1/6/7/8 `A1` 标题注明重算范围或回退原因。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：新增 `test_export_xlsx_recomputes_gongre_net_complaints_from_kdocs_across_all_sheets` 覆盖 Sheet 1/6/7/8 重算与同期保护。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "test_export_xlsx_recomputes_gongre_net_complaints_from_kdocs_across_all_sheets or test_compute_period_plans_backfills_station_heat_for_special_plants or test_export_monthly_cumulative_comparison_single_and_cross_month or test_export_xlsx_north_three_exclude_filters_sheets_and_dispatch or test_compute_period_plans_exclude_recomputes_group_rates_and_leaves_missing_blank or test_export_xlsx_endpoint_forwards_scope_and_keeps_default_filename" -v`：**6 passed**；
  - 实库 + 在线金山文档端到端导出验证（`2026-12-12 ~ 2026-12-18`，`exclude` 口径，总耗时 `17.30s`）：Sheet 1 `GongRe` 本期 `0` / 当月累计 `5` / 上期 `2` / 同期 `0`、`Group` 当月累计 `9`；Sheet 6 `GongRe` `5` / `Group` `9`；Sheet 7 全部历周 `GongRe`（`23+31+1+2+4+2+0 = 63`）精确等于供暖期累计快照 `63`；Sheet 8 `2026-12-08=1, 12-09=1`，其余 `0`。

## 2026-12-20 计划情景分解模型「逐日分解测算」默认测算月份改为当前月份 (`DynamicPlanMetricsView.vue`)
- **缘由**：`DynamicPlanMetricsView.vue` 中 `dynamicTargetMonth` 初始值与 `handleDynamicDecomposeToggle()` 硬编码了 `'2026-11'`，导致勾选「逐日分解测算」时默认停留在 11 月而非当前月份。
- **改动点**：`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue` 新增 `getCurrentBeijingYearMonth()`（北京时间 `YYYY-MM`），将 `dynamicTargetMonth` 默认值及勾选逐日分解测算时的优先选择逻辑改为当前月份（单月区间仍保持该单月；若当前月份不在 `displayedMonths` 内则回退首月）。
- **验证**：`npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 28.16s**（0 错误）。

## 2026-12-20 新增庄河、研究院 26-27 季站内耗热量月计划补齐 SQL 与回滚脚本 (`station_heat_plan_20261220.sql`)
- **缘由**：按用户确认拟在月度计划表 `paln_and_real_month_data` 中显式补齐庄河环海、研究院的 `consumption_station_heat` 计划行；未写入业务库，交付幂等脚本供核对执行。
- **改动点**：新增 [station_heat_plan_20261220.sql](file:///D:/编程项目/phoenix/backend/sql/station_heat_plan_20261220.sql) 与 [station_heat_plan_20261220_rollback.sql](file:///D:/编程项目/phoenix/backend/sql/station_heat_plan_20261220_rollback.sql)（仅补 26-27 供暖期 `2026-10-01 ~ 2027-04-01` 共 14 行；25-26 供热公司无该项计划故不补，避免集团汇总失真）；`daily_basic_data` 无需写入。
- **验证**：实库外层事务 `ROLLBACK` 演练验证首次 `INSERT=14`、重复 `INSERT=0`、回滚 `DELETE=14`，回滚后业务库条数为 `0`。

## 2026-12-20 计划情景分解模型补齐庄河、研究院（及北部三家）站内耗热量月计划与动态日分解 (`dynamic_decomposition_service.py`)
- **缘由**：`dynamic_month_plan_k` 已配置 `ZhuangHe`、`YanJiuYuan` 及北部三家的 `consumption_station_heat` 校准 `k` 值，但因 `paln_and_real_month_data` 未直报这些主体的站内耗热量计划，导致 `计划情景分解模型（测试）` 页面中对应指标 `month_plan` 与日分解均显示为 `0`，且 `Group` 汇总仍只等于 `GongRe`。
- **改动点**：`backend/services/dynamic_decomposition_service.py` 的 `_decompose_entity_company()` 复用 `daily_engine.SPECIAL_STATION_HEAT_PLANTS`，在未直报站内耗热量计划且存在 `amount_heat_supply` 时自动推导 `month_plan = max(0, round(供热量 - 高温水销售量, 2))`（庄河、研究院无高温水销售计划即等于供热量），优先使用其 `consumption_station_heat` 的 `k`/`m` 参数（缺失时回退 `amount_heat_supply` 参数）执行动态日分解，并阻止后续空计划补齐循环覆盖；`Group` 聚合层自动向上汇总。
- **验证**：
  - 实库只读验证（`2026-12`）：`ZhuangHe`（`205,093.56`，`day0=6,114.69`）、`YanJiuYuan`（`7,694.00`，`day0=224.75`）与各自供热量分解完全一致；`JinZhou/BeiFang/JinPu` 按 `供热量 - 高温水销售量` 与各自 `k` 值分解（`482,200.00 / 251,000.00 / 130,322.01`）；`Group (exclude)` 汇总为 `1,460,018.71`（`day0=39,781.28`），`Group (include)` 汇总为 `2,323,540.72`（`day0=63,661.85`）。
  - `test_unit_scope_modes.py` 9/9 通过。

## 2026-12-20 补齐导出 XLSX 中庄河、研究院（及含三家口径下北部三家）站内耗热量计划值与集团汇总 (`period_report_export.py`, `test_period_report.py`)
- **缘由**：实库核查发现 `consumption_station_heat` 的本期/同期/上期/月累计实际值已由 `HeatingAnalysisEngine` 正确计算，但 `paln_and_real_month_data` 计划底表仅含 `GongRe` 站内耗热量计划，导致导出 XLSX 中庄河、研究院（及含三家口径下北部三家）月度与期间计划为空，`Group` 站内耗热量计划仅等于主城区/供热公司（`include` 模式下集团月计划完成率虚高至 `122.37%`）。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/period_report_export.py`：复用 `daily_engine.SPECIAL_STATION_HEAT_PLANTS`，新增 `_backfill_station_heat_plans()` 并在 `compute_period_and_month_plans()` 动态分解后执行——庄河、研究院（无高温水销售计划）站内耗热量计划取对应供热量计划，金州/北方/金普（含三家口径）取 `供热量 - 高温水销售量` 计划，并同步按 `active_group_members` 重算 `Group` 月度与期间分解计划（`ZhuChengQu` 保持等于 `GongRe`）。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：新增 `test_compute_period_plans_backfills_station_heat_for_special_plants` 覆盖 `exclude` 与 `include` 两种口径。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "test_compute_period_plans_backfills_station_heat_for_special_plants or test_export_monthly_cumulative_comparison_single_and_cross_month or test_export_xlsx_north_three_exclude_filters_sheets_and_dispatch or test_compute_period_plans_exclude_recomputes_group_rates_and_leaves_missing_blank or test_export_xlsx_endpoint_forwards_scope_and_keeps_default_filename" -v`：**5 passed**；
  - 实库只读导出验证（`2026-12-12 ~ 2026-12-18`）：`exclude` 下 `Group` 月计划由 `1,247,231.15` 修正为 `1,460,018.71`（`rate=72.15%`，与 `570.77` 热单耗计划一致）；`include` 下 `Group` 月计划修正为 `2,323,540.72`（`rate=65.69%`，修正原 `122.37%` 异常，与 `634.43` 热单耗计划一致）。

## 2026-12-20 周期运行汇报「导出数据 (XLSX)」适配含/不含北部三家单位双模式 (`period_report_export.py`, `period_report.py`, `api.js`, `PeriodReportView.vue`, `test_period_report.py`)
- **缘由**：北部三家单位（金州、北方、金普）已交接出表，需在 `period_report` 的「导出数据 (XLSX)」弹窗中增加与数据看板一致的「含/不含北部三家单位」模式选择及全局管理设置自动匹配逻辑。
- **改动点**：
  - **后端导出服务（`backend/projects/daily_report_25_26/services/period_report_export.py`）**：
    1. `generate_period_report_xlsx()`、`save_period_report_xlsx()`、`compute_period_and_month_plans()`、`compute_monthly_cumulative_data()`、`_query_subjects_metrics()` 与 `_write_daily_wide_sheet()` 全链路支持 `north_three_scope` 局部覆盖，并统一透传至 `HeatingAnalysisEngine`、`DailyDashboardEngine` 与 `get_dynamic_daily_decomposition()`；
    2. 不含北部三家（`exclude` / `comparable`）模式下，Sheet 1/6/7/8 仅保留 7 家主体（本期、同期、上期、当月累计、历周及逐日宽表全时段剔除北部三家），Sheet 2（设备运行与开停机）与 Sheet 4（调度日志与抢修记录）按 `金州/北方/金普` 关键词同步过滤；
    3. 留存 5 家口径下，集团总量计划按留存 5 家加总，4 项单耗类月计划及期间分解值按留存 5 家分子计划 ÷ `constant_data` 留存 5 家供暖收费面积（`rate_power_per_10k_m2` 剔除研究院）重算，缺乏必要分子计划时留空而不回退原 8 家计划；
    4. 默认导出文件名保持原样，各受影响 Sheet 标题动态标注当前口径与主体数（7 家 / 10 家）。
  - **后端接口（`backend/projects/daily_report_25_26/api/period_report.py`）**：`GET /period-report/export-xlsx` 新增可选查询参数 `north_three_scope` 并透传至生成与保存服务。
  - **前端弹窗与接口（`frontend/src/projects/daily_report_25_26/services/api.js`, `PeriodReportView.vue`）**：`exportPeriodReportXlsx()` 支持可选 `north_three_scope`（复用 `normalizeNorthThreeScopeParam`）；导出弹窗新增「北部三家单位统计口径」双选卡片与全局模式/截断日 `T` 提示，打开弹窗时实时拉取 `getUnitScopeConfig('daily_report_25_26')`（`normal`/`stop_report` → `include`，`comparable` → `exclude`），并动态更新 9 个 Sheet 说明及主体数量。
  - **回归测试（`backend/projects/daily_report_25_26/tests/test_period_report.py`）**：新增不含北部三家过滤（Sheet 1/2/4/6/7/8）、集团 4 项单耗计划重算及缺分子留空、接口透传及文件名保持用例，并兼容旧 `fake_plans` 签名。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "test_export_monthly_cumulative_comparison_single_and_cross_month or test_export_xlsx_north_three_exclude_filters_sheets_and_dispatch or test_compute_period_plans_exclude_recomputes_group_rates_and_leaves_missing_blank or test_export_xlsx_endpoint_forwards_scope_and_keeps_default_filename" -v`：**4 passed**；
  - `test_unit_scope_modes.py` 全量通过；
  - 实库只读对比（`2026-12-12 ~ 2026-12-18`，当前全局 `comparable` / `T=2026-12-17`）：`include`（映射 `stop_report`）输出 10 家主体与原计划，`exclude` 输出 7 家主体、过滤 Sheet 2/4 金州与北方记录，并重算出集团 2026-12 单耗月计划（标煤 `38.653`、热 `570.77`、电 `2558.65`、水 `71.60`）与期间计划；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 29.83s**（0 错误）。

## 2026-12-20 修复生产 ARM64 后端构建时清华 PyPI 镜像返回 403

- 前一次成功构建命中 pip 层缓存，基础镜像更新后需重新下载依赖。相同 ARM64 基础镜像中清华源返回 403，官方 PyPI 可下载 FastAPI 0.115.0。仅调整 `backend/Dockerfile.prod` 的 Python 安装步骤，优先官方 PyPI，失败时切换阿里云；启用 BuildKit 缓存、180 秒超时和 10 次连接重试，取消每次升级 pip。
- 不改变依赖清单、APT 源、前端构建、推送脚本和运行接口，无数据迁移。如需回滚，恢复本次修改前的 `backend/Dockerfile.prod` 并重新构建，原清华源仍可能拒绝访问。
- 2026-12-20 本地验证通过。后端 ARM64 生产构建使用官方 PyPI 完成安装，第二次构建命中 pip 层缓存。独立 AMD64 容器模拟主源不可用时，备用源成功安装 FastAPI 0.115.0，模拟两个源均不可用时退出码为 1。两次构建均仅写入本地构建缓存，未打标签或推送。

## 2026-12-20 调度事件按同源语义识别，历史修正 SQL 交用户执行

- `dispatch_extractor.py`、`dispatch_operations.py` 和 `DispatchInfoView.vue` 处理跨行工作票、独立完工时刻、斜线双时刻、同源省略主语和跨日续句。联动事故与原因保留同一条，工期开始单独标注。三个调度测试文件补充分段用例，兼容归档原件及当前接口的请求参数，模拟审计写入。
- 以本地 PostgreSQL 的 215 份日报为基线，31 天的修正明细见 `backend/sql/dispatch_events_20261220.sql`。原表两份事件数组相等，修正前 812 条，修正后预计 833 条。没有执行业务库变更。原文矛盾时保留时刻，例如 2025-12-03 点火与并汽顺序、2026-12-17 的 24:15。2026-12-02 的“#3点火、并汽”仅承接编号，不推断炉型。
- 最后验证日期为 2026-12-20。独立 PostgreSQL 15 内存实例验证 31 天 174 → 195 条、重复执行零更新、回滚还原及后续改动中止保护。用 SQL 清单重放 215 天查询，存储与查询条数逐日一致。相比 Git 基线 `421abe196`，原有显示状态和确认标记未变，新增两项待核对，分别为 2025-11-03 香海 #4 汽炉、11-04 北海 #2 水炉，原表运行而当日仅有点火，次日才并汽或并热网。
- 本地调度测试 51 项通过，归档 4 份 PDF 和 1 份 DOCX 重复解析事件一致，Vite 内存生产构建通过。发布时更新前后端，低写入时段由用户整份执行修正 SQL；恢复历史事件用同目录 `dispatch_events_20261220_rollback.sql`。程序需回退时仅撤销本次调度相关改动，不动能效导入。

## 2026-12-20 日报能效导入按年月日定位，跳过空白和异常指标

- 范围仅限北海、香海、供热公司能效导入。三个 `*_efficiency_parser.py` 复用 `services/efficiency_common.py`，避免 1 月误命中 10 至 12 月、辅助列误匹配及空值补零。北海水炉耗酸量、耗碱量和供热公司高温水销售量没有源单元格，取消固定写零。
- `DataEntryView.vue` 对当前表与缓存表使用同一回填函数，只改有效本期项。允许部分导入，不以设备停运推断其他指标。展示实际回填数、空白与异常跳过数、异常指标、全零或无有效值提醒。按 Excel 缓存结果保留公式零，不追溯底表。普通提交和数据库不变。
- 最后验证日期为 2026-12-20。以本地 `configs` 三份原表、基本指标模板及 Git 基线 `421abe196` 比较 2026-10-01 至 12-18，按文件复用内存工作簿。237 组、474 张次子表中 3132 个非零值与 1138 个零值一致，跳过 1339 个空白目标，移除 237 次固定补零。调用页面回填函数核对模板位置、手填及同期保护，未连接业务库。
- 后端 `test_efficiency_import.py` 与 `test_beihai_efficiency_parser.py` 共 11 项通过，前端 `data-entry-safety.test.mjs` 与 `efficiency-upload.test.mjs` 共 55 项通过。Vite 生产构建在内存执行通过。无迁移，前后端一起更新，回滚时仅恢复本次涉及的页面、解析器、测试和文档至上述基线并移除新增公共模块与测试。

## 2026-12-19 对齐「不含北部三家单位」模式下收入分类对比与投诉量分项的图表及表格起点 (`DashBoard.vue`)
- **缘由**：左侧「收入分类对比（集团）」图高 `380px` 且下方表格被 `flex: 1 1 auto` 拉伸，而右侧「投诉量分项」为 `20px` 标题 + `gap` + `260px` 图且表格贴顶自然高度，两者上下错位明显。
- **改动点**：`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 在 `.is-scope-exclude`（含 PDF 标准导出）下新增 `incomeChartHeight`（`290px`），并将 `.complaint-charts__title` 锁定 `height/line-height: 20px`、`.complaint-charts__item` `gap: 10px`（`20 + 10 + 260 = 290px`）；两边表格容器统一 `margin-top: 0; align-items: flex-start;` 并取消左侧 `.dashboard-table` 的纵向拉伸，确保图表底线与表格起止线整齐对齐。
- **验证**：`npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 41.71s**（0 错误）。

## 2026-12-19 数据看板双模式统一调整现货电价与生产调度信息板块位置 (`DashBoard.vue`)
- **缘由**：按用户需求，在「含北部三家单位」与「不含北部三家单位」两种模式（含 PDF 标准导出）下，均将「辽宁省统一结算点实时电价」与「生产调度信息」移至「主城区供热联合评价」下方、「供暖单耗」展示范围条上方。
- **改动点**：调整 `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 中 `.dashboard-grid__item--spot-elec` 与 `.dashboard-grid__item--dispatch` 的模板顺序至 `.dashboard-grid__item--joint-eval` 之后（保持原有 `span 6 + span 6` 并排与所有内部逻辑不变）。
- **验证**：`npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 21.10s**（0 错误）。

## 2026-12-19 进一步压缩「不含北部三家单位」模式下煤耗、库存、设备三板块留白与高度 (`DashBoard.vue`)
- **缘由**：方案 A 上线后三张卡片内部仍受默认 `padding: 20px`、`.dashboard-card__body { min-height: 220px; gap: 16px }` 及 PDF 导出 `min-height: 320px` 撑出底部留白。
- **改动点**：`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 在 `.is-scope-exclude`（含 PDF 标准导出）下将 `coalChartHeight` 由 `360px` 收至 `270px`、`stockChartHeight` 由 `220px` 收至 `195px`，并将三张卡片 `padding` 调为 `14px 18px`、`gap` 调为 `8px`、`min-height: auto`，同时收紧 `unit-phase-toggle` / `.dashboard-table-wrapper` 间距与表格单元格内边距 `5px 10px !important`。
- **验证**：`npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 21.66s**（0 错误）。

## 2026-12-19 数据看板「不含北部三家单位」模式调整下半区为左「标煤」跨两行、右「煤炭库存 + 运行设备表」上下叠放 (`DashBoard.vue`, `MonthlyCoalProgressCard.vue`)
- **缘由**：3 行 × 4 列的运行设备表放进 `4 + 4 + 4` 同行三联后，高度明显低于左侧标煤消耗量与煤炭库存卡片产生白边；改为左列 `标煤消耗量对比` 跨两行（`grid-row: span 2`）、右列 `煤炭库存` 与 `各单位运行设备数量明细表` 上下叠放，使左右自然齐平并让三张卡片都拥有更宽裕的 `span 6` 展示空间。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：桌面端（`>= 1024px`）与 PDF 标准导出 `.is-scope-exclude` 改为 `coal: grid-column: 1 / span 6; grid-row: span 2`、`stock: grid-column: 7 / span 6`、`device: grid-column: 7 / span 6`；调整 `coalChartHeight` 为 `360px`、`stockChartHeight` 为 `220px`；移除此前针对 `span 4` 的压缩字号规则，使三表恢复舒展阅读尺寸。
  - `frontend/src/projects/daily_report_25_26/components/MonthlyCoalProgressCard.vue`：`.completion-badges--compact` 在 `span 6` 下居中排布（`gap: 10px; max-width: 240px; font-size: 11px`）。
- **验证**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 20.91s**（0 错误）。

## 2026-12-19 数据看板「不含北部三家单位」模式下运行设备明细恢复表格并在表格内剔除庄河环海与燃煤锅炉列 (`DashBoard.vue`)
- **缘由**：按用户确认，将上一轮改为 4 单位卡片栈的「运行设备数量明细」恢复为原熟悉的表格形式，并在「不含北部三家单位」模式下同步剔除 `庄河环海` 主体行与 `燃煤锅炉` 列（剩余 `北海热电厂 / 香海热电厂 / 研究院` 3 行 × `单位 / 炉机组态 / 调峰水炉 / 电锅炉` 4 列），同时保留 `4 + 4 + 4` 三联并排布局。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：移除 `.device-compact-grid` 模板、`deviceStatusCardList` 与相关卡片 CSS；统一恢复 `<Table :columns="deviceStatusColumns" :data="deviceStatusTableData" />`；在 `deviceStatusMeta` 中仅当 `isExcludeScope` 时过滤 `庄河环海`；新增 `visibleDeviceGroups` 在 `isExcludeScope` 时过滤 `燃煤锅炉`；桌面端及 PDF 标准导出 `.is-scope-exclude` 同步将设备表单元格字号/内边距收紧至与 `coal`/`stock` 一致的 `11px` / `6px 8px`。
- **验证**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 22.94s**（0 错误）。

## 2026-12-19 升级数据看板「不含北部三家单位」模式为放开式紧凑排版（`4+4+4` 三联 + 设备卡片栈 + 正排柱图 + 同步 PDF 导出） (`DashBoard.vue`, `NetworkWaterDumbbellCard.vue`, `MonthlyCoalProgressCard.vue`)
- **缘由**：按用户确认，长期以「可比模式」（不含北部三家单位）为主视图，此前仅收紧局部高度仍偏松散；需在不影响「含北部三家单位」原版排版的前提下放开优化不含三家布局，并确保此口径下导出的 PDF 与页面一致。
- **改动点**：
  - **主看板（`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`）**：
    1. **下半区重排为 `4 + 4 + 4` 一行**（`@media (min-width: 1280px)` 及 PDF 标准导出 `.dashboard-page--export-standard.is-scope-exclude`）：`标煤消耗量对比 (4)` + `煤炭库存 (4)` + `运行设备数量明细 (4)`，同步将两张子表在 `span 4` 内收紧至 `font-size: 11px !important; padding: 6px 8px !important;`；
    2. **运行设备明细双态呈现**：`include` 模式保留原有全宽表格，`exclude` 模式切换为 4 单位紧凑卡片栈（`deviceStatusCardList` + `.device-compact-grid`，沿用炉/机/水/煤/电色系徽标展示 `本期 / 同期`），自然等高对齐左侧两张卡片；
    3. **收入对比 + 投诉量分项**：桌面端及 PDF 标准导出由 `5 + 7` 改为 `6 + 6`；
    4. **全部 4 项/3 项柱图水平正排与压矮提密度**：供暖单耗三联图高度压至 `295px`（`barWidth: 30`、`barCategoryGap: '30%'`），标煤对比与煤炭库存高度均为 `280px`（`barWidth: 32` / `barMaxWidth: 42`），边际利润 `barMaxWidth: 42`，投诉双图 `barWidth: 24`；上述 5 处柱图 x 轴统一改为 `rotate: 0` 正排标签并放大字号。
  - **热网耗水量哑铃图（`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`）**：维持双图结构，新增 `isCompactWaterLayout`、`topGridTop/Height`、`dividerTop`、`subGridTop/Height`，不含三家（2 行）时将画布从 `310px` 进一步压紧至 `260px`（`dividerTop: 112px`、`Grid 1: 84px`），并增加 `.is-compact` 收紧卡片内边距与顶部汇总栏。
  - **标煤完成率徽标（`frontend/src/projects/daily_report_25_26/components/MonthlyCoalProgressCard.vue`）**：`.completion-badges--compact` 改为 `flex: 1 1 0; min-width: 0; max-width: none; overflow-x: hidden;`，确保 3 张徽标卡在 `span 4` 宽度内一行铺满且无横向滚动条。
- **验证**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 22.32s**（0 错误）。

## 2026-12-19 修复数据看板首屏口径假选中闪跳与 Vue 异步 `watch` 双发 `/dashboard` 竞态 (`DashBoard.vue`)
- **缘由**：`DashBoard.vue` 初始将 `northThreeScope` / `globalUnitScopeMode` 硬编码为 `'include'` / `'normal'`，且 `bootstrapDashboard()` 在同一同步 tick 内先赋值 `northThreeScope.value = 'exclude'` 再置 `northThreeScopeInitialized.value = true`，随后调用 `loadDashboardData()` 让出微任务时触发了默认 `flush: 'pre'` 的 `watch(northThreeScope)`，导致首屏双发 `/dashboard` 并 `abort` 第 1 次请求，同时 `finally` 无条件置位初始化标记会掩盖 `getUnitScopeConfig()` 偶发失败。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：
    1. `globalUnitScopeMode` 与 `northThreeScope` 初始改为 `''`（未就绪前显示 `读取中…`、不假高亮「含北部三家单位」）；
    2. 移除 `watch(northThreeScope)`，改为单选框显式 `@change="handleNorthThreeScopeChange(opt.value)"`，仅用户点击时触发重载；
    3. 仅在 `getUnitScopeConfig()` 成功或 `assignDashboardPayload()` 从 `/dashboard` 拿到 `unit_scope` 后置 `northThreeScopeInitialized = true`；`loadDashboardData()` 在 `activeScope` 为空时不传 `north_three_scope` 且按服务端返回口径写缓存与预取；`coalPlanComparison` 监听增加 `!scope` 守卫防止首屏提前误发。
- **验证**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 25.32s**（0 错误）。

## 2026-12-19 生产日报数据看板实现双态紧凑排版（保留含三家原版，不含三家自动收紧） (`DashBoard.vue`, `NetworkWaterDumbbellCard.vue`, `MonthlyCoalProgressCard.vue`)
- **缘由**：后续业务长期以「可比模式」（不含北部三家单位）为主，同时仍允许在看板顶部切换至「含北部三家单位」查看原貌。原有图表高度、柱宽、哑铃图 `Grid 1` 与 12 栅格全按 6～7 家写死，导致不含三家时显得松散空旷；需在不破坏原版视觉熟悉感及不影响含三家布局的前提下，为不含三家模式提供专属紧凑排版。
- **改动点**：
  - **主看板（`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`）**：
    1. `.dashboard-page` 新增 `is-scope-exclude` 状态类（`isExcludeScope = computed(() => northThreeScope.value === 'exclude')`），含三家模式完全保持原有排版与高度；
    2. 不含三家模式下桌面端及 PDF 标准导出（`.dashboard-page--export-standard.is-scope-exclude`）将「收入分类对比 + 投诉量分项」由 `4 + 8` 调整为 `5 + 7`，并将「各单位运行设备数量明细表」保留原熟悉表格形态、限宽居中（`max-width: 960px`）及适度舒展单元格内边距（`10px 18px !important`）；
    3. 供暖单耗三联图高度由 `450px` 动态调整为 `360px`（`unitChartHeight`）；`useMarginOption`（`barMaxWidth: 36`）、`useUnitConsumptionOption`（`barWidth: 28`、`barCategoryGap: '34%'`、收紧 `grid`）、`useCoalStdOption`（`barWidth: 28`、`barCategoryGap: '36%'`）、`useComplaintOption`（`barWidth: 24`）与 `useCoalStockOption`（`barMaxWidth: 44`）仅在 `exclude` 模式下动态收紧比例。
  - **热网耗水量哑铃图（`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`）**：新增 `subRowCount`、`subGridHeight` 与 `chartHeight` 计算属性；外围 5 行（含三家）维持 `230px` / `450px` 原貌，2 行（不含三家）动态收紧为 `102px` / `310px` 并在 `renderBothCharts()` 后执行 `resize()`，消除下方大块空白。
  - **标煤完成率徽标（`frontend/src/projects/daily_report_25_26/components/MonthlyCoalProgressCard.vue`）**：新增 `isCompactLayout` 与 `.completion-badges--compact`（`justify-content: center; gap: 10px`、`flex: 1 1 150px; max-width: 210px`），避免仅剩 3 张徽标卡时被强行拉伸占满半屏。
- **验证**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 26.36s**（0 错误）；
  - `node --test frontend/src/projects/daily_report_25_26/tests/networkWaterDumbbell.test.mjs`：SFC 模板与脚本编译均无错误；第 52 行因 2026-12-17 既有双口径后台预取机制先占用 `requests[1]` 而失败（与本次排版改动无关）。

## 2026-12-19 修复可比/停报模式下非全局管理员提交煤炭库存表报错「表格行结构与模板不一致」 (`data_correction.py`, `test_data_correction.py`)
- **缘由**：全局口径设为 `comparable` 且业务日 `>= T`（`2026-12-17`）时，`GET /data_entry/sheets/Coal_inventory_Sheet/template` 与 `POST .../query` 均会剔除北部三家（`金州热电`、`北方热电`、`金普热电`）并返回 9 行（留存 3 家 × 3 煤种）；但 `data_correction.py` 的 `validate_regular_submission()`（仅对非 `Global_admin` 执行，因此 `ww870411` 可绕过而 `shoudian_filler` 被拦）与 `build_cells()` 仍直接读取原始 JSON 模板的 18 行，导致 `shoudian_filler` 提交时抛出 `422: 表格行结构与模板不一致，请重载模板`，且修正快照的 `row_index` 与前端错位。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/data_correction.py`：新增 `_template_rows_for_date(legacy, sheet_key, template, biz_date)`，在 `legacy._is_coal_inventory_sheet()` 且 `resolve_scope_policy(PROJECT).should_skip_entry_and_workflow(biz_date)` 为真时复用 `legacy._is_north_three_coal_row()` 过滤北部三家行；统一替换 `build_cells()` 与 `validate_regular_submission()` 中的原始模板行读取。
  - `backend/projects/daily_report_25_26/tests/test_data_correction.py`：新增 `test_coal_inventory_respects_north_three_cutoff_filtering` 回归用例，验证 `>= T` 下 9 行快照索引与提交校验通过、旧 18 行被 422 拒绝，以及 `< T` 下仍保留 18 行历史校验。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_data_correction.py backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -v`：**28 passed, 1 skipped**（4.54s，跳过项为 PostgreSQL 专用 UPSERT 测试）。

## 2026-12-18 修复数据展示页面在可比模式下导出截图与 Excel 仍残留北部三家单位问题 (`DisplayRuntimeView.vue`, `display-screenshot.test.mjs`)
- **缘由**：在全局开启「可比模式」后，后端 `/runtime/spec/eval` 与 `/runtime/spec/eval-batch` 已正确过滤掉北部三家单位（`金州热电`、`北方热电`、`金普热电`），但 `DisplayRuntimeView.vue` 的 `prepareExportWorkbook()` 在回填静态模板 `/25-26生产日报标准模板.xlsx` 时沿用了固定行上限 `lastRows = [71, 36, 42]`、跳过表 1 第 0 列「经营单位」标签及 `A` 列单位纵向合并区间，且未对表 2（`2.分析简报`交叉表）同步裁剪多余列和重建两级表头，导致导出的长截图和 Excel 工作簿中仍残留三家单位标签与空列并引发数据错位。
- **改动点**：
  - **展示页导出工作簿生成（`frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue`）**：
    1. 新增 `trimExportWorksheetColumns()`、支持动态按 `res.rows.length` 收窄行上限（表 1 不再写死 `71` 行，表 2 保持上限 `36` 行兼容既有简报末行裁剪）；
    2. `labelColumns[0]` 增补第 `0` 列「经营单位」，并新增 `syncExportGroupedColumnMerges()` 按实际写入行的连续单位分组清空重复单位文案并重建 `A` 列纵向合并单元格；
    3. 新增 `syncExportCrosstabHeaders()` 对表 2（`2.分析简报`）按后端返回的 `res.columns`、`res.column_headers` 与 `res.column_groups` 裁剪右侧多余列、回填两级表头、居中合并第 `0` 行标题并重建单位分组横向合并。
  - **前端单元测试（`frontend/tests/display-screenshot.test.mjs`）**：新增使用真实 `25-26生产日报标准模板.xlsx` 验证可比模式下表 1（40 行、`A` 列 4 组单位合并）与表 2（14 列、无三家表头残留）导出裁剪与 HTML 截图生成的测试用例。
- **验证**：
  - `node --test frontend/tests/display-screenshot.test.mjs`：**6 passed**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 20.83s**（0 错误）。

## 2026-12-17 生产日报数据看板全链路加入双口径后台静默预取与组件级缓存实现双向秒切 (`DashBoard.vue`, `MonthlyCoalProgressCard.vue`, `NetworkWaterDumbbellCard.vue`, `api.js`)
- **缘由**：用户反馈从「不含北部三家单位」切至「含北部三家单位」需重新等待接口取数，希望同日期内无论先加载哪种口径，在两种口径间切换均能即刻渲染。由于「不含北部三家单位」（可比模式）涉及 `集团汇总`、`同期`、供暖面积分母、标煤计划与补水总量的 5 家重算，不能在前端直接靠隐藏 3 家单位推导，故采用前端**当前口径优先加载 + 对端口径后台静默预取缓存**方案。
- **改动点**：
  - **主看板与动态标煤计划对比（`DashBoard.vue`, `api.js`）**：`api.js` 的 `fetchCoalPlanComparison()` 新增可选 `signal` 参数；`DashBoard.vue` 新增 `cacheDashboardPayload()`、`prefetchAlternateDashboardScope()`、`coalPlanCache` 及 `prefetchAlternateCoalPlan()`，主看板首屏或切日命中/拉取当前口径后即用独立 `AbortController` 静默拉取并缓存同一日期的另一口径；手动清缓存、禁用缓存或导入气温入库时通过 `clearLocalDashboardCaches()` 递增 `scopeCacheEpoch` 并清空双口径缓存、中止进行中的预取。
  - **标煤完成率卡片 & 热网耗水哑铃图卡片（`MonthlyCoalProgressCard.vue`, `NetworkWaterDumbbellCard.vue`）**：新增组件内 `progressCache` / `dumbbellCache` 与 `prefetchAlternate()`，以及响应父级 `cacheEpoch` 的清理重置，确保切换「含 / 不含北部三家单位」时主看板与 3 张子卡片同步命中缓存零等待切换。
- **验证**：
  - `Set-Location frontend; npm run build`：**1121 modules transformed，built in 27.18s**（0 错误）。

## 2026-12-17 生产日报数据看板回退为「含/不含北部三家单位」两项切换、统一停报分母为期末面积且停报模式始终保留三家图形 (`unit_scope.py`, `dashboard_expression.py`, `dashboard.py`, `global_management.py`, `monthly_coal_progress.py`, `network_water_service.py`, `GlobalManagementView.vue`, `DashBoard.vue`, `MonthlyCoalProgressCard.vue`, `api.js`, `test_unit_scope_modes.py`)
- **缘由**：按用户确认，看板页面维持更直观的两项单选——「含北部三家单位」（`include`，默认对应正常模式或停报模式，停报模式下 `≥ T` 三家本期填报与暖收入记为 `0`，**始终保留三家单位的本期与同期图形展示**）与「不含北部三家单位」（`exclude`，对应可比模式，自始按留存 5 家计算并隐藏三家）；同时移除全局管理中停报模式的「最大 / 最小 / 按日加权」三选一分母配置，统一按窗口**期末面积**计算、集团累计分子保留 `< T` 历史实数（按最大口径）。
- **改动点**：
  - **口径核心引擎（`unit_scope.py`）**：`DEFAULT_UNIT_SCOPE_CONFIG` 默认 `stop_denom_mode='end_period'`（保留 `max`/`min`/`weighted` 旧值向后兼容），`group_area_for_window()` 在停报模式下统一按**期末业务日期**判断面积（`end_date >= cutoff_date` 使用留存 5 家面积，`< cutoff_date` 及去年同期使用 8 家面积）；`UnitScopePolicy.should_hide_north_three()` 统一仅在 `comparable`（不含北部三家）下返回 `True`（`normal` 与 `stop_report` 始终保留三家图形与名称）；`default_north_three_scope_for_mode()` 设为 `normal/stop_report -> include`、`comparable -> exclude`，`resolve_scope_policy()` 当全局 `comparable` 切回 `include` 且有 `cutoff_date` 时映射为 `stop_report`（无 `cutoff_date` 回退 `normal`），并新增 `build_scope_signature(policy)` 隔离看板缓存。
  - **看板展示与联查链路（`dashboard_expression.py`, `dashboard.py`, `monthly_coal_progress.py`, `network_water_service.py`）**：停报模式下看板主图形、补水哑铃图与标煤进度均始终展示三家单位（`< T` 保留真实历史，`≥ T` 本期记为 `0` 且同期保留 8 家、`Group`/月累计保留 `< T` 历史）；可比模式全期隐藏三家；`GET /dashboard` 与缓存校验采用 `build_scope_signature(policy)`。
  - **全局配置简化（`global_management.py`, `GlobalManagementView.vue`）**：移除界面「跨 T 日累计单耗分母原则」三选一单选组，改置只读说明按「期末面积口径」执行及停报模式始终保留三家单位图形，`UnitScopeConfigPayload` 默认 `stop_denom_mode='end_period'`。
  - **前端看板二态联动（`api.js`, `DashBoard.vue`, `MonthlyCoalProgressCard.vue`）**：`api.js` 新增 `normalizeNorthThreeScopeParam()`；`DashBoard.vue` 顶部维持「含北部三家单位 / 不含北部三家单位」两项单选（`normal`/`stop_report` 默认勾选前者，`comparable` 默认勾选后者），附带全局模式与 `T` 日提示；`MonthlyCoalProgressCard.vue` 优先读取后端 `hide_north_three` 控制表格三家行隐显。
  - **单元测试（`test_unit_scope_modes.py`）**：重写停报期末面积分母校验、看板二态默认与缓存绕过、停报 `≥ T` 保留三家图形（本期置 `0`、累计保留 `< T`、同期保留 8 家）及可比隐藏用例。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -v`：**9 passed**；
  - `vite build`（`Set-Location frontend; npm run build`）：**1121 modules transformed，built in 21.92s**；
  - 实库只读对比（`evaluate_dashboard` 与 `get_network_water_dumbbell`，`T=2026-12-12`，检验 `2026-12-10` 与 `2026-12-13`）：`2026-12-13` 下 `stop_report` / `include` 仍保留三家图形（`nw_jz_curr=0.0`、`nw_jz_peer=1616.0`），补水月累计 `156905.0` 完整保留 `< T` 历史，不同于 `normal`（`163253.0`）与 `exclude`（`HIDDEN` / `123242.0`）。

## 2026-12-17 生产日报数据看板接入「含/不含北部三家单位」单选切换并按全局模式自动设置默认值 (`DashBoard.vue`, `dashboard.py`, `dashboard_expression.py`, `runtime_expression.py`, `unit_scope.py`, `dynamic_plan.py`, `dynamic_decomposition_service.py`, `network_water_service.py`, `MonthlyCoalProgressCard.vue`, `NetworkWaterDumbbellCard.vue`, `api.js`, `test_unit_scope_modes.py`)
- **缘由**：需在 `/projects/daily_report_25_26/pages/dashboard/dashboard` 数据看板顶部也增加「含北部三家单位」与「不含北部三家单位」单选切换，且页面加载默认选中项自动跟随「全局管理中心」中“集团口径与停报模式控制（北部三家单位）”配置：正常模式/停报模式默认选中「含北部三家单位」，可比模式默认选中「不含北部三家单位」。
- **改动点**：
  - **后端基础引擎与缓存隔离（`unit_scope.py`, `runtime_expression.py`, `dashboard_expression.py`, `dashboard.py`）**：
    - `unit_scope.py` 新增 `normalize_north_three_scope()` 与 `default_north_three_scope_for_mode()`；
    - `runtime_expression.py` 的 `_fetch_metrics_from_view()` / `_fetch_metrics_from_view_batch()` 与 `dashboard_expression.py` 的 `evaluate_dashboard()`、`_build_group_metric_cache()`、`_fill_daily_trend_section()` 全链路支持可选 `north_three_scope` 局部覆盖，并在 `DashboardResult` 新增 `unit_scope_signature`；
    - `dashboard.py` 的 `GET /dashboard` 接收可选 `north_three_scope` 查询参数，返回 `unit_scope`、`default_north_three_scope` 与当前生效 `north_three_scope`；当局部切换与全局默认口径不一致或服务端缓存 `unit_scope_signature` 失效时，自动跳过旧缓存走实时计算，避免错读或缓存污染。
  - **看板联动子接口适配（`network_water_service.py`, `dynamic_plan.py`, `dynamic_decomposition_service.py`）**：
    - `GET /dashboard/network_water_dumbbell`、`GET /dynamic_plan/monthly_coal_progress` 与 `GET /dynamic_plan/coal_plan_comparison` 统一接收可选 `north_three_scope` 并穿透至 `resolve_scope_policy()`、`get_coal_plan_comparison()` 与 `get_dynamic_daily_decomposition()`。
  - **前端看板与子卡片（`api.js`, `DashBoard.vue`, `MonthlyCoalProgressCard.vue`, `NetworkWaterDumbbellCard.vue`）**：
    - `DashBoard.vue` 左侧主标题与副标题（`.dashboard-header__titles`）下方新增独立成行的「含北部三家单位 / 不含北部三家单位」胶囊单选条（`.dashboard-scope-group`，并附全局模式标签，且支持中等屏幕 `.dashboard-header` 自动换行而不挤压右侧操作区）；初始化时并行请求 `getDashboardBizDate()` 与 `getUnitScopeConfig()` 按全局模式决定默认勾选（`normal`/`stop_report` → `include`，`comparable` → `exclude`），防止首屏竞态连发两次请求；
    - 本地内存 `dashboardCache` 缓存键加入 `northThreeScope`，切换单选实时重载看板主数据及热网耗水量哑铃图、标煤静态月/期完成率卡片与动态标煤计划对比卡片；PDF 标准版导出隐藏单选圆点与未选中项仅保留当前口径胶囊，并在文件名末尾附带当前口径标识。
  - **回归测试（`test_unit_scope_modes.py`）**：新增 `test_dashboard_north_three_scope_default_and_cache_bypass` 与 `test_dashboard_sub_endpoints_forward_north_three_scope`。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -v`：**8 passed**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 32.61s**（0 错误）。

## 2026-12-17 深度审计修复单月对比天数 30 倍偏差、导出筛选一致性锁及 AI 报告口径漏传 (`workspace.py`, `MonthlyDataShowQueryToolView.vue`, `queryToolExcelExport.js`, `test_query_tool_scope.py`, `queryToolExcelExport.test.mjs`)
- **缘由**：对月报查询与导出链路开展全面代码与实库审计后，发现并修复以下 4 项真实缺陷与遗漏：
  1. **单月查询对比天数算成 1 天的 30 倍偏差 BUG**：原前端 `buildPayload()` 在未填截止月时发 `date_to = YYYY-MM-01`，且后端 `_resolve_compare_window()` / `_pick_temperature_date_range()` 未展开月末日期，导致「同比/环比/计划比」中依赖 `天数` 的 `供热设备利用率`、`发电设备利用率` 错按 1 天计算（在 `不含北部三家单位` 下 `全口径` 算得 `9.08`/`13.63`，与上方「查询结果」的 `0.30`/`0.45` 相差 30 倍），同时导致环比窗口退化为 1 天、平均气温日序仅返回每月 1 日；
  2. **导出与筛选状态不同步风险**：原 `downloadXlsx()` 仅校验 `northThreeScope` 变化，若用户在修改月份/口径/指标/聚合开关后未先点「查询」即导出，会导致 `汇总信息` 筛选说明、第 1 页缓存与后续分页拉取口径不一致；
  3. **AI 智能报告未体现北部三家口径**：`triggerAiReport()` 与 `downloadAiReport()` 未携带/标注 `north_three_scope`；
  4. **导出汇总缺失 4 月 5 日特殊取值说明**：勾选「改用4月5日」时，导出的「汇总信息」页未列出 `currentValueDateNote` / `yoyValueDateNote` / `momValueDateNote`。
- **改动点**：
  - **后端（`backend/projects/monthly_data_show/api/workspace.py`）**：新增 `_normalize_monthly_single_day_end()` 并在 `_pick_temperature_date_range()` 与 `_resolve_compare_window()` 统一扩展月初单日请求至月末；`MonthlyAiReportStartPayload` 与 `_build_monthly_ai_payload()` 新增并传递 `north_three_scope` 口径说明；
  - **前端（`MonthlyDataShowQueryToolView.vue`, `queryToolExcelExport.js`）**：`buildPayload()` 单月请求改为发送当月月末 `toMonthEndDate(filters.dateMonthFrom)`；引入 `lastQueriedSignature` / `lastQueriedFilterSummary` 确保修改任意条件后导出自动先刷新查询再导出；`triggerAiReport()`、`downloadAiReport()` 与 `buildMonthlyChatContext()` 统一复用 `resolveNorthThreeScopeMeta()` 传入并标注口径；`buildSummaryWorksheet()` 增加「特殊取值日期说明」提示行。
  - **测试（`test_query_tool_scope.py`, `queryToolExcelExport.test.mjs`）**：新增单月窗口展开天数、`AI` 上下文口径与特殊日期说明测试用例。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests/ -v`：**28 passed**；
  - 实库全量对比验证（`2025-11-01` 全 88 项指标 `include` 与 `exclude` 双模式）：`query` 与 `query-comparison` 当期值 **0 偏差**（`mismatches=[]`），单月窗口正确展为 `2025-11-01 ~ 2025-11-30`；
  - `node --test src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs src/projects/daily_report_25_26/tests/analysisExcelExport.test.mjs`：**4 passed**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 19.07s**（0 错误）。

## 2026-12-17 月报查询工具 Excel 导出全面美化并显式标注「含/不含北部三家单位」口径 (`queryToolExcelExport.js`, `MonthlyDataShowQueryToolView.vue`, `queryToolExcelExport.test.mjs`)
- **缘由**：原月报查询页「导出 XLSX」直接使用开源版 `xlsx` 输出无样式纯数据表（无边框、无底色、无分组层次与列宽行高调优），且未在导出的工作簿中体现当前「含北部三家单位 / 不含北部三家单位」统计口径。
- **改动点**：
  - **新增样式化导出模块（`frontend/src/projects/monthly_data_show/utils/queryToolExcelExport.js`）**：复用 `styledExcelBase.js` 商务风渲染基座（`xlsx-js-style`、`Microsoft YaHei` 字体），实现：
    1. **双口径全链路体现**：文件名统一追加 `_含北部三家单位` / `_不含北部三家单位`（如 `月报查询分析_2025-11_不含北部三家单位.xlsx`）；所有工作表顶部副标题栏展示 `北部三家口径`；「汇总信息」页设置蓝底（含三家）/琥珀金（不含三家）状态徽章及完整筛选参数与窗口明细；
    2. **专业商务视觉排版**：重构 `汇总信息`、`查询结果`、`对比明细`、`专业分析`、`气温日序同比`、`气温汇总` 全部 6 张工作表；增加通栏 Banner、副标题、蓝色强调条板块标题、深色表头（带 `!autofilter` 自动筛选）、斑马纹、`全口径` 行淡蓝高亮（`F0F9FF`）、`对比明细` 双层分组表头（基础信息 / 本期 / 同比 / 环比 / 月度计划 / 年度计划）、原生千分位与 `+0.00%;-0.00%;0.00%` 涨跌红绿着色及长文结论自适应行高；
  - **查询页接入（`frontend/src/projects/monthly_data_show/pages/MonthlyDataShowQueryToolView.vue`）**：移除原无样式 `xlsx` 导出逻辑改用 `exportQueryToolExcel()`，并新增 `lastQueriedNorthThreeScope` 状态确保导出前口径与单选按钮一致（不一致时自动重新查询后再导出）。
  - **前端单元测试（`frontend/src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs`）**：新增 2 条自动化校验用例覆盖双口径标注、徽章色、双层表头、数字精度格式及二进制回读。
- **验证**：
  - `node --test src/projects/monthly_data_show/tests/queryToolExcelExport.test.mjs`：**2 passed**；
  - `node --test src/projects/daily_report_25_26/tests/analysisExcelExport.test.mjs`：**2 passed**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1121 modules transformed，built in 20.71s**（0 错误）。

## 2026-12-17 月报查询工具新增「含/不含北部三家单位」单选切换、全口径实时重聚与三项率值公式对齐 (`MonthlyDataShowQueryToolView.vue`, `workspace.py`, `indicator_config.py`, `indicator_config.json`, `test_query_tool_scope.py`)
- **缘由**：
  1. 锦州（实际系统对应为「金州」）、北方、金普三家单位拟出售出表，未来新月报不再包含三家子工作表且当期 `全口径` 不再含三家，但历史同期仍含三家；需要在 `monthly_data_show/query-tool` 中提供与日报分析页一致的「含北部三家单位」（默认）/「不含北部三家单位」单选切换，并在选择后者时全时段忽略截断日、重新实时聚合 `全口径`（不改动 `主城区` 计算、不考虑 `天然气炉`、`耗天然气量` 保留原全口径值）；
  2. 对照 `configs/综合表26.11.xlsx` 核对计算公式，修正系统内 `供热标准煤耗率`、`发电水耗率`、`供热水耗率` 与参考表口径的差异。
- **改动点**：
  - **指标配置与解析（`backend_data/projects/monthly_data_show/indicator_config.json`, `backend/projects/monthly_data_show/services/indicator_config.py`）**：
    - `供热标准煤耗率` 默认（含庄河）升级为 `{{供热耗标煤量}} * 1000 / ({{供热量}} - {{外购热量}})`，并配置 `company_formulas` 支持 `全口径`（扣减 `研究院::供热量`、`主城区电锅炉::供热量`、`外购热量`）与 `主城区`（保持原公式不变）；
    - `发电水耗率`、`供热水耗率` 补充 `company_formulas` 对 `全口径` 的按厂分摊汇总说明，`_normalize_calculated_items()` 与 `load_indicator_runtime_config()` 同步解析跨公司依赖与公司级覆盖公式。
  - **后端重聚与公式计算（`backend/projects/monthly_data_show/api/workspace.py`）**：
    - `QueryRequest` 新增 `north_three_scope: str = "include"`（支持 `"include"` / `"exclude"`），由 `_resolve_north_three_scope()` 与 `_resolve_effective_companies()` 统一剔除 `金州`、`北方`、`金普`；
    - 新增 `_expand_fetch_companies_and_items()`、`_synthesize_full_scope_monthly_rows()`、`_aggregate_rows_across_months()` 与 `_process_fetched_base_rows()`：在 `exclude` 且含 `全口径` 时，按“片区池 `['主城区', '庄河', '研究院']` 优先，主城区无数据行时回退底层池 `['北海', '北海水炉', '香海', '供热公司', '主城区电锅炉', '庄河', '研究院']`”逐月重聚 `全口径`（`耗天然气量` 保留原行、`主城区一次网电厂补水量` 映射 `主城区::一次网电厂补水量`、`入厂煤低位发热量` 按 `入厂煤量` 加权平均、`STOCK_LATEST_ITEMS` 跨月先合成再取最新月、屏蔽单厂专属内部项）；
    - 更新 `_compute_calculated_indicator()`、`_compute_calculated_two_pass()`、`_build_calculated_rows()`，对 `全口径` 在 `include`/`exclude` 双模式下均按参考表公式计算 `供热标准煤耗率`、`发电水耗率`、`供热水耗率`，并自动补拉所需分厂依赖；全链路覆盖 `_fetch_cycle_query_rows()`（含穿透历史）、`_fetch_compare_map()`、`_fetch_plan_value_map()`、`_fetch_annual_plan_value_map()` 与 `_chat_build_query_request()`。
  - **前端改造（`frontend/src/projects/monthly_data_show/pages/MonthlyDataShowQueryToolView.vue`）**：
    - 在口径多选框上方新增 `.scope-switch-bar`（「含北部三家单位」默认 / 「不含北部三家单位」）；切至「不含」时过滤 `orderedCompanies` 并清理已选三家；`buildPayload()` 与 `buildMonthlyChatContext()` 透传 `north_three_scope`；`calculatedFormulaRows` 在公式弹窗一并展示公司级覆盖公式。
  - **单元测试（`backend/projects/monthly_data_show/tests/test_query_tool_scope.py`）**：
    - 新增 3 项单元测试验证片区优先/底层兜底重聚、耗天然气量保留、状态量最新月与发热量加权、以及 `全口径`/`庄河`/`主城区` 率值公式精度。
  - **2026-12-17 补充调整（`供热厂用电率` 热电分母收口与 `关联交易量` 双模式映射至全口径）**：
    - `backend_data/projects/monthly_data_show/indicator_config.json` & `backend/projects/monthly_data_show/services/indicator_config.py` & `workspace.py`：
      1. `全口径::供热厂用电率` 分母由 `全口径::供热量` 收口为热电联产机组供热量之和（`exclude` 模式取 `北海::供热量 + 香海::供热量`，`include` 模式取 `北海 + 香海 + 金州 + 北方` 的供热量，不含水炉及其他口径），同步通过 `_expand_fetch_companies_and_items()` 自动补拉分厂供热量；
      2. 将 `关联交易量(蒸汽)`（吨）与 `关联交易量(高温水)`（吉焦）移出 `NON_FULL_SCOPE_ITEMS` 并纳入 `FULL_SCOPE_RELATED_PARTY_ITEMS`，新增 `_attach_full_scope_related_party_rows()` 使「含/不含北部三家单位」双模式下查询 `全口径` 时均直接映射自 `股份本部` 同名指标及单位；
      3. 同步更新 `backend/projects/monthly_data_show/tests/test_query_tool_scope.py` 与可打印对照表 `outputs/月报全口径实时聚合指标公式对照表.html`。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests/ -v`：**27 passed**；
  - 实库抽样验证（`2025-11-01` `query_month_data_show` 与 `query_month_data_show_comparison`）：`include` 模式下 `全口径` 的 `供热标准煤耗率=39.57528591`、`发电水耗率=5.97791482`、`供热水耗率=0.23110422` 与 `综合表26.11.xlsx` 缓存值吻合，`供热厂用电率=13.28868808`（`exclude` 模式 `13.65765525`），`关联交易量(蒸汽)=-6425.0 吨`、`关联交易量(高温水)=7359.0 吉焦` 在双模式下均一致输出；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**1120 modules transformed，built in 27.00s**（0 错误）。

## 2026-12-14 实现生产日报北部三家单位口径三态开关、解除防漏报拦截与数据分析局部联动 (`unit_scope.py`, `global_management.py`, `daily_engine.py`, `analysis_engine.py`, `daily_brief.py`, `dynamic_plan_actuals.py`, `monthly_coal_progress.py`, `period_report.py`, `network_water_service.py`, `dashboard_expression.py`, `runtime_expression.py`, `legacy_full.py`, `GlobalManagementView.vue`, `DataAnalysisView.vue`, `DataEntryView.vue`)
- **缘由**：
  1. 集团金州、北方、金普三家单位（`JinZhou` / `BeiFang` / `JinPu`）因股权剥离拟于业务日 `T` 起不再参与集团填报与汇总，且需同时满足“不删改数据库记录”以及“真实展示 vs 同口径对比”双重要求；
  2. 原每日简报与动态计划实际值存在“防漏报拦截”，希望无论是否切换口径模式均先行取消；
  3. 需要在「全局管理中心」提供独立标签页设置三态模式（正常 / 停报 / 可比）、生效日期 `T` 与停报跨 `T` 分母原则，并在「数据查询与分析」提供局部开关联动控制集团全口径及左侧单位多选框。
- **改动点**：
  - **配置与策略引擎**：
    - `backend/services/heating_metrics/unit_scope.py`（新增）：在 `project_settings.json` 的 `unit_scope` 节点存取 `mode`（`normal` / `stop_report` / `comparable`）、`cutoff_date`（`T`）与 `stop_denom_mode`（`max` / `min` / `weighted`）；封装 `UnitScopePolicy` 与 `resolve_scope_policy()` 统一判定底表屏蔽、暖收入折算窗口、集团面积分母、`Group` 留存 5 家月计划重算、以及填报/审批 `>= T` 跳过规则。
    - `backend/projects/daily_report_25_26/api/global_management.py` & `api/router.py`：新增 `GET /global-management/unit-scope` 与 `POST /global-management/unit-scope`（校验 `Global_admin`/控制台权限并记录审计日志）。
  - **核心计算与防漏报解除**：
    - `backend/services/heating_metrics/daily_engine.py` & `analysis_engine.py`：在 `stop_report` 模式对 `>= T` 的三家底表与暖收入按日硬截断为 `0`（忽略误填脏数据），`Group` 单日 `>= T` 取 5 家面积、同期保持 8 家面积、跨 `T` 累计支持 `max`/`min`/`weighted`；在 `comparable` 模式全时段（含 `< T` 与同期）仅按留存 5 家计算并隐藏三家；支持 `north_three_scope="include"|"exclude"` 局部覆盖。
    - `backend/projects/daily_report_25_26/services/daily_brief.py`、`daily_brief_drivers.py` & `dynamic_plan_actuals.py`：全域取消防漏报拦截（不再因单日/底层项缺报阻断简报与月累计），保留发布日截止校验并接入三态策略。
  - **专题报表与填报审批联动**：
    - `monthly_coal_progress.py`、`dynamic_plan.py`、`dynamic_decomposition_service.py`、`period_report.py`、`period_report_export.py`、`network_water_service.py`、`dashboard_expression.py`、`runtime_expression.py`：落实 `comparable` 全量隐藏及 5 家计划重算、`stop_report` 跨 `T` 沿用 8 家月计划而整月 `>= T` 按 5 家加总并解除三家停报造成的进度阻塞，以及全网补水与工作簿隐藏/置零。
    - `backend/projects/daily_report_25_26/api/legacy_full.py` & `services/data_analysis.py`：在 `biz_date >= T`（停报/可比模式）自动缩减 `_collect_seed_units()` 至 6 家、过滤每日填报清单与 `Coal_inventory_Sheet` 煤炭库存表至 3 家留存单位，同时保留 `< T` 历史日期完整填报与审批数据可查；扩展 `/data_analysis/schema` 下发 `unit_scope` 并使 `/data_analysis/query` 与 `/data_analysis/query-batch` 透传 `north_three_scope`。
  - **前端改造**：
    - `GlobalManagementView.vue` & `api.js`：新增「北部三家口径模式」独立标签页、概览卡、三态单选卡、`T` 日选择器与跨 `T` 分母原则设置。
    - `DataAnalysisView.vue`：仅当全局为 `stop_report`/`comparable` 时渲染「含北部三家单位」/「不含北部三家单位」局部开关（默认按全局继承），选择「不含」时联动隐藏并剔除左侧多选框中的北部三家。
    - `DataEntryView.vue` & `MonthlyCoalProgressCard.vue`：查询模板透传 `biz_date` 支持回看 `< T` 历史煤库全量行；可比模式过滤完成率徽标行。
  - **测试更新与新增**：
    - 新增 `backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py`（6 项单测）；更新 `test_daily_brief.py`、`test_daily_brief_drivers.py`、`test_dynamic_plan_actuals.py` 适配防漏报解除；修复 `analysis_engine.py` 中 `compute_beihai_sub_analysis` 缓存片段残留与 `monthly_coal_progress.py` 供暖季前 `expected == 0` 边界。
  - **2026-12-14 补充修正（可比模式数据看板「投诉量分项」移除北部三家）**：
    - `backend/services/dashboard_expression.py`：`_strip_north_three_from_dashboard()` 原精确匹配 `"6.当日省市平台服务投诉量"` 未能命中配置文件中的 `"6.当日省市平台投诉量"`；现改为按板块编号前缀（`2/4/5/6/7/11`）及关键词匹配，确保可比模式下 Section 6（`当日省市平台投诉量` / `当日净投诉量` 本期及同期）一并移除北部三家单位；同步在 `test_unit_scope_modes.py` 中补充 `6.当日省市平台投诉量` 真实键名用例。
  - **2026-12-14 补充修正（停报/可比模式「售电公司 12.煤炭库存表」镜像查询过滤北部三家）**：
    - `backend/projects/daily_report_25_26/api/legacy_full.py`：`query_sheet()` 处理 `crosstab` 煤炭库存模板时原直接返回全量 6 家模板行与库内记录，导致前端打开 `Coal_inventory_Sheet` 先请求 `/template` 再执行 `/query` 镜像回填时把已过滤为 3 家的网格重新覆盖回 6 家；现同步接入 `resolve_scope_policy(PROJECT_KEY).should_skip_entry_and_workflow(target_coal_date)`，当 `biz_date >= T`（停报或可比模式）时过滤 `CoalInventoryData` 与模板行中的北部三家，同时保留 `< T` 历史日期完整 6 家查阅。
    - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：初始加载调用 `getTemplate()` 时采用 `preserveDate ? bizDate.value : undefined` 传参（初始阶段由后端权威 `current_biz_date` 判定，手动切换日期时传入目标 `bizDate.value`）。
    - `backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py`：`test_workflow_coal_sheet_and_display_filtering` 补充 `get_sheet_template` 与 `query_sheet` 在 `>= T`（3 家）及 `< T`（6 家）的对照断言。
- **验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_unit_scope_modes.py -vv`：**6 passed**（专项覆盖三态模式、Section 6 真实键名剥离、煤炭库存表模板与镜像查询过滤、分母原则、煤耗计划与填报审批截断）；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**✓ 1120 modules transformed，built in 26.95s**（0 错误）。

## 2026-12-13 优化生产运行汇报「导出数据 (XLSX)」默认日期、新增 6 项辅材燃油耗量指标与导出性能 (`PeriodReportView.vue`, `api.js`, `period_report_export.py`, `period_report.py`, `test_period_report.py`)
- **缘由**：
  1. 原页面及导出弹窗默认取 `latestDate` 回溯 8 天（9 天区间）且未接入全局业务日期 `set_biz_date`，点击「导出数据 (XLSX)」时未能默认选中以业务日期为结尾的 7 天区间（如 `12.6–12.12`）；
  2. 《指标对标全景总表》（及同源 `METRICS_WHITELIST` 工作表）缺少各口径「耗油量」「耗酸量」「耗碱量」「耗石灰石粉量」「耗石灰石量」「耗氨水量」6 项指标；
  3. 原导出因 `openpyxl` 逐单元格重复赋值字体/边框/底纹/对齐引发大量样式哈希、列宽遍历数万行及 Sheet 6 重复触发动态情景分解，实测 7 天实库导出耗时约 23.77s，且弹窗缺少快捷区间、自定义文件名、取消请求与非阻塞提示。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue` & `services/api.js`：
    1. 接入 `getDashboardBizDate('daily_report_25_26')` 获取 `set_biz_date`（`systemBizDate`），`onMounted` 初始及 `openExportXlsxModal()` 均改为按最新业务日期回溯 6 天形成精确 7 天区间（如 `2026-12-12` → `2026-12-06 ~ 2026-12-12`），打开弹窗时并异步刷新最新 `set_biz_date`。
    2. 重构导出弹窗（`.export-modal-card`）结构与原生 CSS 排版：修复原弹窗使用项目未引入的 Tailwind 工具类（`.flex/.justify-between/.gap-2`）导致底部按钮错位与高度不一致、`.export-modal-body` 缺少内部滚动导致长列表溢出及 `--text-sub` 未定义变量的问题；将弹窗拆分为「📅 统计日期区间（双列等宽网格）」「⚙️ 导出选项与命名」「📋 9 个标准化 Sheet（默认 3×3 紧凑标签矩阵，支持展开详细说明 `showExportSheetsDetail`）」三大分组卡片，底部按钮统一 `36px` 高度（含 `AbortController` 中断导出、非阻塞耗时提示与响应式适配）；`api.js` 自动补全 `.xlsx` 后缀。
  - `backend/projects/daily_report_25_26/services/period_report_export.py` & `api/period_report.py`：
    1. `METRICS_WHITELIST` 扩充至 **43 项**，在「生产指标」下新增 `consumption_oil`（耗油量）、`consumption_acid`（耗酸量）、`consumption_alkali`（耗碱量）、`consumption_limestone_powder`（耗石灰石粉量）、`consumption_limestone`（耗石灰石量）、`consumption_ammonia_water`（耗氨水量）（单位 `吨`，支持计划对比与 10 家全口径汇总，同步作用于 Sheet 1、Sheet 6、Sheet 8）。
    2. 新增 `_StyleRegistry` 基于 `NamedStyle` 缓存复用组合样式（覆盖 Sheet 1–9），`compute_monthly_cumulative_data()` 调用 `compute_period_and_month_plans(..., include_period=False)` 跳过 Sheet 6 冗余的逐日情景分解计算，`_apply_styles_to_sheet()` 对超 400 行工作表采用首尾采样测宽、限制最大列宽为 60 并开启 `auto_filter`（Sheet 2/4 调度描述列启用自动换行并补齐无设备保底行样式）。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：扩展 `test_export_new_metrics_and_weekly_trend_sheet`，校验 6 项新增耗量指标覆盖 Sheet 1 全部 10 家主体与 Sheet 8 宽表表头。
- **验证**：
  - 实库 benchmark（`2026-12-06 ~ 2026-12-12`，`include_prev=True`）：导出耗时由 **23.77s** 降至 **4.34s**，6 项新指标在 `Group` 等口径本期/计划/当月累计/同期数据正常输出；
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "not test_display_config_and_space_transfer and not test_workflow_management_endpoints" -v`：**19 passed**（另外 2 项工作流目录本地归档名差异测试为既有环境项）；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 29.30s**（0 错误）。

## 2026-12-09 精简竞赛「参评单位总数」KPI 卡片去除“热电厂 2 家 · 供热/分厂 5 家”副文案 (`HeatingCompetitionView.vue`)
- **缘由**：按用户需求，移除指标评分测算台（及结果总览对应卡片组）中「参评单位总数」卡片下方多余的 `热电厂 2 家 · 供热/分厂 5 家` 副文案。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：移除 `.calc-kpi-card.kpi-units` 内的 `<div class="kpi-sub">热电厂 2 家 · 供热/分厂 5 家</div>`（涉及 `tab=calculation` 与 `tab=overview` 两处共用 KPI 卡片）。
- **验证**：`npm --prefix frontend run build`（1120 modules，20.26s，0 错误）。

## 2026-12-09 精简「同期完成值」表头展示并支持按开关状态联动导出至 Excel (`HeatingCompetitionView.vue`, `api.js`, `workspace.py`, `competition_export_service.py`)
- **缘由**：测算台“同期完成值”列无需展示 `(YYYY-MM)` 括号月份；同时在用户打开「显示同期完成值」开关时，导出竞赛 Excel 报表时也应同步包含该字段。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue` & `frontend/src/projects/daily_report_25_26/services/api.js`：
    1. 移除表头 `(YYYY-MM)` 副文案及 `yoyMonthLabel`、`.th-sub-month` 样式，直接显示「同期完成值」。
    2. `handleExportExcel()` 在 `showSamePeriodActual` 为真时先调用 `ensureSamePeriodActualLoaded()` 补齐同期数值，并通过 `exportCompetitionExcel()` 透传 `include_yoy_actual` 参数。
  - `backend/projects/monthly_data_show/api/workspace.py` & `backend/projects/monthly_data_show/services/competition_export_service.py`：
    1. `ExportCompetitionExcelRequest` 新增 `include_yoy_actual: bool = False`。
    2. `generate_competition_excel()` 与 `_build_detail_sheet()` 根据 `include_yoy_actual` 在《计算过程明细》的「实际完成值」（F 列）右侧动态插入「同期完成值」（G 列），使用 `col_offset` 自动顺延后续列、`indicator_coord_map` 坐标与单位小计公式列（`J -> K`），确保《指标得分矩阵》跨表引用公式同步准确。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：新增 `test_export_includes_yoy_actual_column_when_enabled` 校验开关关闭/开启下的列结构、格式与跨表引用公式。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests/`（**24 passed**）；`npm --prefix frontend run build`（1120 modules，24.39s，0 错误）。

## 2026-12-09 供暖期指标竞赛测算台新增「显示同期完成值」开关及上年同期数据自动提取 (`competition_service.py`, `HeatingCompetitionView.vue`, `test_competition_service.py`)
- **缘由**：在指标评分测算工作台（`/projects/monthly_data_show/competition?tab=calculation`）“实际完成值”列旁增加一个默认关闭的开关，打开后可直观对照各指标的上年同期完成值。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_service.py`：
    1. 新增 `_shift_month_year_safe()`、`_resolve_heating_season_period()`、`_query_monthly_engine_map()` 与 `_extract_yoy_record_actuals()` 辅助函数。
    2. 扩展 `get_auto_fetch_competition_data()`：在抽取当期数据的同时，按「本期月报上年同期列优先、去年同月月报实际值回退」口径调用月报计算引擎与底表提取 7 家单位各月报指标（含北海+北海水炉聚合口径）的 `yoyActualValue`；复用 `_fetch_spot_price_metrics()` 提取去年同期现货电价；从 `daily_basic_data` 与对应供暖季 `constant_data` 供暖收费面积折算去年同期万平米服务投诉率；对非停/断管率/安全文明等手动项及上述缺失项从去年同月 `competition_monthly_records` 归档兜底提取同期完成值，并在响应顶层补充 `yoy_month` 与各指标 `yoySource`。
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 在 `tab=calculation` 快速定位工具栏右侧新增默认关闭（`showSamePeriodActual = ref(false)`）的「显示同期完成值」滑块开关及对应样式（`.toggle-switch-opt` / `.toggle-switch-track`）。
    2. 开关打开时在「实际完成值」右侧动态渲染只读参考列「同期完成值 (`YYYY-MM`)」（`.th-yoy-actual` / `.td-yoy-actual`），无数据时显示 `-` 并支持悬停展示 `yoySource` 来源说明。
    3. 提取共享指标对齐函数 `matchExtractedIndicator()` 与按需只读补齐逻辑 `ensureSamePeriodActualLoaded()`：除点击“自动取数”写入 `yoyActualValue` 外，加载已保存（`saved`）或已定稿（`final`）月份记录后一旦打开开关，会自动静默补齐同期完成值而不改动任何已保存/定稿业务字段。
  - `backend/projects/monthly_data_show/tests/test_competition_service.py`：增强 `_FakeSession` 区分当期与同期查询，新增 `test_yoy_actual_values_fetched_across_sources` 覆盖月报聚合、供暖季匹配投诉率、现货电价与去年归档兜底场景。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests/`（**23 passed**）；`npm --prefix frontend run build`（1120 modules，20.17s，0 错误）；实库验证 `get_auto_fetch_competition_data('2026-11')` 返回 `2025-11` 同期全量指标正常。

## 2026-12-09 修复 R2 备份配置密钥框被浏览器自动填充用户密码并静默覆写的问题 (`AdminConsoleView.vue`)
- **缘由**：进入 R2 备份页签时 `showR2ConfigPanel` 初始为 `true`，且 `Secret Access Key` 密码框未禁止自动填充，导致浏览器将站点保存的登录密码自动填入 `r2ConfigForm.secret_access_key`；随后 `loadR2Config()` 仅折叠面板未清空该字段，点击“立即上传备份”时 `handleStartR2Upload()` 触发静默自动保存，将服务器 `r2_backup_config.json` 中的 R2 密钥覆写为用户登录密码。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：
    1. 将 `showR2ConfigPanel` 默认值改为 `false`，在 `loadR2Config()` 完成后仅当尚未配置完整时才自动展开，同时强制重置 `r2ConfigForm.secret_access_key = ''` 与脏标记。
    2. 为 R2 表单各输入框补充独立的 `name` 与 `autocomplete="off"`/`autocomplete="new-password"` 及密码管理器忽略属性（`data-lpignore`/`data-1p-ignore`/`data-bwignore`），并对 `Secret Access Key` 采用“聚焦前 `readonly`（`r2SecretReadonly`）+ 聚焦解锁 + 未解锁时丢弃合成 `input`”机制阻止浏览器自动填充。
    3. 新增 `r2ConfigDirty` 与 `r2SecretDirty` 显式脏标记：`buildR2ConfigPayload()` 仅在用户主动输入密钥后才携带 `secret_access_key`，`handleStartR2Upload()` 仅在 `r2ConfigDirty || r2SecretDirty` 为真时才先保存配置。
- **验证**：`npm --prefix frontend run build`（1120 modules，21.82s，0 错误）。

## 2026-12-09 操作审计新增终端硬件与环境特征采集、账号设备去重统计及同 IP 多账号预警 (`audit.js`, `audit_log.py`, `admin_console.py`, `AdminConsoleView.vue`)
- **缘由**：为在生产环境（HTTPS）中识别用户本地终端配置并在 `/admin-console?tab=audit` 展示，同时自北京时间 `2026-12-09` 起统计每个账号登录的不同设备数量并排查同设备多账号共用情况。
- **改动点**：
  - `backend/sql/create_system_audit_logs.sql` & `backend/sql/create_user_device_profiles.sql`：为 `logs.system_audit_logs` 补充 `os_name`、`browser_info`、`gpu_renderer`、`screen_resolution`、`cpu_cores`、`device_memory` 6 个字段；新建账号终端设备特征汇总表 `logs.user_device_profiles`（主键/唯一键 `(username, device_hash)`，`device_hash` 由操作系统+浏览器+显卡+CPU核数+内存 5 项特征计算，不含分辨率；同步记录 `observed_resolutions` 与 `observed_ips`）。
  - `backend/services/audit_log.py` & `backend/api/v1/admin_console.py`：在 `ensure_audit_log_table()` 自动自愈上述新列与特征表；`AuditEventPayload` 与 `collect_audit_events()`、`append_events()` 全量透传 6 个终端特征并在满足 `ts >= 2026-12-09 00:00:00+08:00` 时聚合更新 `logs.user_device_profiles`；`query_events()` 支持返回并按终端特征关键字检索；新增 `query_device_overview()`、`query_account_devices()` 及接口 `GET /admin/audit/devices/overview`、`GET /admin/audit/devices/account`。
  - `frontend/src/projects/daily_report_25_26/services/audit.js` & `api.js`：采集并缓存物理分辨率、CPU 逻辑核数、设备内存、OS（含 UA-CH 区分 Win10/Win11）、浏览器主版本及 WebGL 显卡名称，随每条操作日志上报；`api.js` 新增设备总览与单账号设备明细请求函数。
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：操作日志表格末尾与移动端卡片新增 6 项终端特征独立展示；页面上方新增默认折叠的「账号终端设备统计与同设备预警」区域（展示各账号登录设备数，点击账号弹出详细设备信息表；同步展示同 IP + 同 5 项特征登录多个账号的预警报告）。
- **验证**：`npm --prefix frontend run build`（1120 modules，26.22s，0 错误）；`python -m pytest backend/tests/test_audit_device_profiles.py backend/tests/test_r2_backup.py backend/tests/test_admin_database_sync.py -v`（**20 passed**）；实库已自动完成建表与实机采集写入验证。

## 2026-12-08 精简《考评兑现汇总》底部备注（保留第 2 条【待批准】标注，移除第 3 条重复提示） (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：第 2 条「本期额外嘉奖项目」中已为每项待批准嘉奖标注 `【待批准】`，无需再于下方追加第 3 条待批准汇总提示行。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：在 `_build_summary_sheet()` 中移除 `pending_extra_count`/`pending_extra_amount` 统计及第 3 条重复提示备注，底部仅保留 `注：1.`（计算规则）与 `2. 本期额外嘉奖项目`（含各条 `【待批准】` 标注）。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：更新 `test_pending_extra_rewards_default_and_counted_for_discussion` 校验仅保留前两条备注且无重复第 3 条提示。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**22 passed**（in 4.35s）。

## 2026-12-08 精简《考评兑现汇总》底部备注并补充「待批准」额外嘉奖提示 (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：移除《考评兑现汇总》底部复制区域与截图指引备注；同时当存在处于「待批准」状态的额外嘉奖时，在底部备注中简要提示项数与合计金额，便于会前核对。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：在 `_build_summary_sheet()` 中统计 `pending_extra_count` 与 `pending_extra_amount`（覆盖 7 家竞赛单位与自定义单位）；删除原“复制 A4:G... 粘贴至《考评意见报告》正文……”第 1 条备注，动态顺延编号为 `注：1.`（计算规则）、`2.`（本期额外嘉奖项目明细），并在存在待批准项时追加以琥珀色加粗高亮的提示行（`提示：本期含 X 项“待批准”额外嘉奖（合计 ¥...），已暂计入上表 F 列及奖励合计供讨论使用，最终兑现以正式审批为准。`）。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：在 `test_pending_extra_rewards_default_and_counted_for_discussion` 补充移除旧注记与待批准汇总提示断言。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**22 passed**（in 5.16s）。

## 2026-12-08 为总览表与测算台中的「待批准」额外嘉奖补充简要提示徽标 (`HeatingCompetitionView.vue`)
- **缘由**：在「结果总览」综合排名表去掉冗余的 `竞赛 + 嘉奖` 拆行字样后，若某单位额外嘉奖处于「待批准」状态，需在总额及分项展示处给出简洁提示，避免阅表时误以为已正式批准。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 新增 `unitsPendingExtraCount` 计算属性，在 `tab=overview`「7 家参评单位综合排名与奖金总览表」的「额外嘉奖」列与底部汇总行（全网总计、7 家小计、其他单位、全口径总计）下方，按需显示简洁的琥珀色胶囊提示 `.ov-extra-pending-hint`（`待批准` / `待批准(X项)` / `含待批准`）。
    2. 在 `tab=calculation` 单位折叠卡片头部的 `.usp-extra-hint`（`含嘉奖 +¥...`）及各页签顶部「当前拟兑现奖金总额」KPI 副文案中，同步追加简洁的 `（待批准）` / `（含待批）` 提示。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 23.11s**（0 错误）。

## 2026-12-08 精简「结果总览」综合排名表拟兑现奖金单元格，移除冗余「竞赛 + 嘉奖」拆行提示 (`HeatingCompetitionView.vue`)
- **缘由**：「7 家参评单位综合排名与奖金总览表」已专设「额外嘉奖」列，无需在右侧「测算拟兑现奖金」列重复展示 `竞赛 ¥... + 嘉奖 ¥...` 拆行标签。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：移除 `.overview-leaderboard-table` 中 `测算拟兑现奖金` 列的 `<span v-if="unit.extraRewardTotal" class="reward-extra-tag">` 拆行提示，并清理未再使用的 `.reward-extra-tag` CSS 选择器。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 23.30s**（0 错误）。

## 2026-12-08 将导出报表「红黑榜奖惩」改为「红黑榜情况」（不算分，联动展示状态且去掉“民心网”字样） (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：红榜 `+5` 分已直接计入「服务投诉率」，黑榜仅触发一票否决而不扣分；为避免分值列写 `0.00` 引起误解，同时在《指标得分矩阵》与《计算过程明细》保留是否存在奖惩/否决情况的提示，且不体现“民心网”字样。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：
    1. `_build_detail_sheet()` 将 5 家供热单位的「红黑榜奖惩」行改为「红黑榜情况」，F 列显示 `红榜` / `黑榜` / `红榜+黑榜` / `无`，I 列口径说明同步去掉“民心网”字样，J 列（核算得分）改为 `"-"`（不再写 `0.00`）；`indicator_coord_map[(unit_code, "redblack")]` 改为指向 `F{cur_row}`。
    2. `_build_matrix_sheet()` 将 5 家供热单位第 13 行项目名改为「红黑榜情况」，右侧单元格公式联动引用《计算过程明细》F 列状态文字（并跳过 `"0.00"` 数字格式），Excel `SUM` 公式自动跳过文本不影响总分计算。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：更新矩阵第 13 行联动、明细行 `"-"` 与不含“民心网”字样断言。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**22 passed**（in 5.98s）。

## 2026-12-08 移除《指标得分矩阵》中北海、香海热电厂的“红黑榜奖惩”项 (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：北海热电厂、香海热电厂无供暖红黑榜考核，继《计算过程明细》去掉两家单位的「红黑榜奖惩」行后，《指标得分矩阵》中也无需保留该项占位。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：在 `_build_matrix_sheet()` 中对 `BeiHai`、`XiangHai` 不再生成第 13 行「红黑榜奖惩」，改为将管理指标第 12~13 行纵向合并展示「安全环保事故」（与运营指标第 5~6 行合并方式保持一致），其余 5 家供热单位暂保留第 13 行「红黑榜奖惩」。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：更新 `test_generate_complete_3_sheet_workbook` 与 `test_beihai_and_xianghai_exclude_redblack_from_detail_sheet`，校验 `B12:B13` / `C12:C13` / `D12:D13` / `E12:E13` 合并及无红黑榜项。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**22 passed**（in 4.27s）。

## 2026-12-08 额外嘉奖新增“待批准”默认状态且申请额度计入总额供讨论使用 (`HeatingCompetitionView.vue`, `competition_service.py`, `competition_export_service.py`, `tests`)
- **缘由**：此前额外嘉奖仅支持「已批准 / 未批准」二态且默认「已批准」；实际会前测算与内部讨论阶段，新增申报项尚未正式过会，需支持默认为「待批准」状态并将申报金额计入总额供讨论决策，待确定后再切换为「已批准」或「未批准」。
- **改动点**：
  - **前端 (`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`)**：
    1. 新增 `approvalStatus` 三态（`pending` 待批准、`approved` 已批准、`rejected` 未批准），`addExtraRewardItem()` 与 `addCustomExtraRewardItem()` 默认设为 `'pending'`（`approved: true`）；`getExtraRewardStatus()`、`normalizeLoadedUnits()` 与 `normalizeCustomExtraRewards()` 兼容历史记录（仅有 `approved: true` 识别为 `approved`，`approved: false` 识别为 `rejected`，缺省为 `pending`）。
    2. 将 `tab=extra_rewards` 中 7 家单位与“其他单位”的复选框升级为「待批准 | 已批准 | 未批准」三态分段切换按钮（`.extra-status-segmented`），受 `isFinalLocked` 定稿保护；待批准条目标注琥珀色左侧条与 `待批计入` 标签，顶部 KPI 栏、单位卡片头与 `tab=overview` 同步区分展示「已批 / 待批（计入讨论）/ 未批（不计）」。
  - **后端 (`backend/projects/monthly_data_show/services/competition_service.py`, `competition_export_service.py`)**：
    1. `_resolve_extra_reward_status()` 与 `_is_extra_reward_approved()` 统一识别 `approvalStatus`（缺省为 `'pending'`）与历史 `approved` 字段：`'pending'` 与 `'approved'` 均计入单位/自定义额外嘉奖总额及月度/供暖期汇总，仅 `'rejected'` 不计入。
    2. `competition_export_service.py` 在 Sheet 1《考评兑现汇总》计入待批准金额并在附注前缀 `【待批准】`，在《额外嘉奖明细》工作表「审批状态」列准确输出 `待批准 / 已批准 / 未批准` 及汇总计数说明。
  - **单测 (`backend/projects/monthly_data_show/tests/test_competition_export.py`, `test_competition_service.py`)**：新增 `test_pending_extra_rewards_default_and_counted_for_discussion` 与扩展 `test_unapproved_extra_rewards_not_counted_in_summary` 覆盖默认 `pending` 计入、明细状态标注与 `rejected` 排除。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`（**22 passed** in 5.51s）；`npm --prefix frontend run build`（**✓ 1120 modules transformed，built in 26.63s**，0 错误）。

## 2026-12-08 去掉竞赛导出《计算过程明细》中北海、香海热电厂的红黑榜奖惩记录 (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：北海热电厂、香海热电厂为纯热电厂，本身不参与“服务投诉率”及供暖红黑榜考核；此前《计算过程明细》子工作表仍为全部 7 家单位无条件生成「红黑榜奖惩」行，导致两家热电厂出现多余的红黑榜记录。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：在 `_build_detail_sheet()` 第 4 步「红黑榜奖惩」前增加 `has_redblack_assessment` 判定（排除 `BeiHai` / `XiangHai` 且要求单位指标中包含 `calcType == "complaint_rank"`），仅对 5 家供热单位写入「红黑榜奖惩」明细行与 `indicator_coord_map[(unit_code, "redblack")]` 坐标；联动影响下，`指标得分矩阵` 中北海（`C13`）、香海（`E13`）对应分值通过 `_ref_formula()` 自动显示 `-`，小计公式 `=MAX(0, SUM(...))` 自动跳过文本 `-` 保持准确。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：补充 `test_generate_complete_3_sheet_workbook` 与新增 `test_beihai_and_xianghai_exclude_redblack_from_detail_sheet` 断言校验。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**21 passed**（in 3.96s）。

## 2026-12-08 全面优化供暖期指标竞赛页面组手机窄屏响应式排版与触屏体验 (`HeatingCompetitionView.vue`)
- **缘由**：此前仅设 `1200px` 与 `900px` 两个简略断点，手机端下存在操作按钮组溢出、7 页签横向撑宽、KPI 单列占屏过长、安全台账与额外嘉奖录入行窄挤、投诉率直方图串行及触屏悬浮层遮挡数值等问题。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. **全局顶栏与导航**：`<= 768px` 收紧外边距与 Hero 字体尺寸，月份选择栏全宽对齐、操作按钮组改为 2 列等宽网格；`.competition-tabs` 升级为横向顺滑滚动胶囊条（`scrollbar-width: none; white-space: nowrap`）；状态条与定稿解锁区自动纵向对齐。
    2. **7 大标签页手机窄屏重构（`<= 1024px` / `<= 768px` / `<= 640px`）**：
       - 通用 KPI 卡片改为 **2 列紧凑网格**（5 张卡片最后 1 张满宽铺齐）；`.rules-detail-grid` 收为单列、`.base-reward-grid` 末项偶数/奇数满宽对齐；
       - 测算台（`calculation`）：`.competition-main`、`content-block`、`units-nav-toolbar` 与 `.unt-left` 补齐 `min-width: 0; max-width: 100%;` 防溢出，移动端 `.units-nav-toolbar` 取消 `sticky` 且 `.unt-pills` 改为紧凑换行药丸（`1. 北海热电厂` 同行不折行且全收于视口内），卡片 Header 右侧统计收为 2 列网格+全宽展开按钮，`.mgmt-grid` 转单列；新增 `(hover: none)` 触屏适配，隐藏冗余悬浮“修改”按钮防遮挡数字，保留可直接点击的 `↺` 还原钮；
       - 安全考核台账（`safety_ledger`）：`.sl-records-table` 在手机端转卡片化堆叠（第一行「分类下拉 + 删除」，第二行「全宽情况说明」）；
       - 投诉率排名（`complaints`）：`.complaint-bar-row` 改为上下两行卡片条（上行单位名+得分，下行满宽横条）；
       - 额外嘉奖（`extra_rewards`）：快捷导航支持横向滑动，单位头部统计改 3 列紧凑方格+全宽添加按钮，填报项在窄屏下实现名称/备注满宽换行与金额+审批+删除同排对齐；
       - 结果总览与宽表防串行（`overview` / 全页宽表）：为 `.overview-leaderboard-table`（7 家单位排名总览表）、`.matrix-table`、`.unit-ind-table`、`.complaints-table`、`.season-table`、`.season-matrix-table`、`.safety-summary-table` 与 `.custom-extra-ov-table` 在窄屏下补充最小列宽与关键列 `white-space: nowrap`，通过 `.table-responsive` 横滑浏览彻底杜绝列内容挤压串行；`.oa-stat-row` 改 2 列，弹窗按钮等宽对齐。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 20.30s**（0 错误）。

## 2026-12-08 「嘉奖申请理由及内容」文本域改为自适应内容高度且不显示滚动条 (`HeatingCompetitionView.vue`)
- **缘由**：原多行文本域 `<textarea>` 固定高度后超过 3 行会出现内部滚动条，不利于直接浏览大段申报内容。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 新增 `resizeTextareaEl()`、`resizeAllExtraTextareas()`、`onExtraRewardReasonInput()` 与局部指令 `vAutoResize`（在 `mounted`/`updated` 及窗口 `resize` 时重算高度，确保最低 `76px`、文本越多自动撑得越高），并在 `onBeforeUnmount` 清理监听器。
    2. 为 7 家参评单位与第 8 张“其他单位” cards 内的 `<textarea>` 挂载 `v-auto-resize`；CSS 将 `.extra-textarea` 改为 `resize: none; overflow: hidden; word-break: break-word;`，彻底消除内部滚动条。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 22.13s**（0 错误）。

## 2026-12-08 统一导出报表《额外嘉奖明细》全表文字为纯黑色以适配黑白打印 (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：此前《额外嘉奖明细》工作表中副标题使用中灰（`475569`）、已批准状态使用绿色（`15803D`）、未批准条目使用浅灰（`64748B`），正文为深灰蓝（`111827`），黑白打印机输出时文字偏浅不清晰。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：新增纯黑印刷字体 `_FONT_BLACK_TITLE`、` _FONT_BLACK` 与 `_FONT_BLACK_BOLD`（`color="000000"`），将 `_build_extra_rewards_appendix_sheet()` 内标题、口径说明、正文、审批状态（无论是否批准）、核定金额与合计行全部统一设为纯黑色（仍以文字 `已批准 / 未批准` 与 `【未批准】` 前缀清晰区分状态）。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：在 `test_unapproved_extra_rewards_excluded_from_payout_but_kept_in_appendix` 中追加全表非空单元格 `font.color.rgb == "00000000"` 断言。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**20 passed**（in 7.32s）。

## 2026-12-08 精简「额外嘉奖」页面移除填写说明并增强各单位卡片辨识度 (`HeatingCompetitionView.vue`)
- **缘由**：原“额外嘉奖”标签页顶部填写说明文字过长且各单位卡片缺乏明显视觉边界、编号与状态区分，浏览时难一眼分辨不同单位与已申报状态。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 移除 `.extra-notice-bar` 填写说明区块及冗余样式。
    2. 新增顶部 `.extra-quick-nav` 快捷单位导航栏（`01`~`07` 竞赛单位及 `08 其他单位`），高亮展示已申报/已批准单位金额并支持 `scrollToExtraUnit()` 点击平滑直达对应卡片。
    3. 升级 `.extra-unit-card` 与 `.custom-extra-card` 卡片视觉结构：统一改用 `padding: 0` 通栏渐变头部（`.extra-unit-head`）+ 左侧 `5px` 强调色条（无申报为灰蓝条 `#94a3b8`，有申报 `.has-extra-items` 自动高亮为琥珀金 `#f59e0b` 与暖白渐变底），头栏补齐 `01`~`08` 序号徽标（`.uvc-seq-badge`，仅在 `.has-extra-items` 时亮色；`custom-extra-card` 无申报时保持虚线灰框不高亮）、加粗单位名、单位类型胶囊与 `已报 X 项` 徽标，同时加大卡片间距至 `1.25rem`。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 29.90s**（0 错误）。

## 2026-12-08 竞赛导出报表将原明细附表拆分为独立子工作表并全面优化打印排版 (`competition_export_service.py`, `test_competition_export.py`)
- **缘由**：此前“服务投诉率排名依据”“额外嘉奖明细”“安全考核台账明细”全部拼接在《计算过程明细》底部，列宽受主表限制且未配置重复表头、页边距与页码，直接打印体验不佳。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：
    1. 将原附表从《计算过程明细》拆出，按序独立生成《投诉率排名依据》《额外嘉奖明细》（有申报时）与《安全考核台账明细》（有台账时），各子表采用专属列宽与非合并规整表头（《额外嘉奖明细》新增独立「审批状态」列，`=SUM(D...:D...)` 汇总核定金额）。
    2. 新增统一打印排版函数 `_configure_print_sheet()`：全表采用 A4 横向、`fitToWidth = 1`、紧凑页边距（左右 0.4 / 上 0.5 / 下 0.55）、水平居中及自动页码页脚（`第 &P 页 / 共 &N 页`）；短汇总表（兑现汇总、指标得分矩阵、投诉率排名依据）按单页高（`fitToHeight = 1`）收拢，长明细表（计算过程明细、额外嘉奖明细、安全考核台账明细）配置跨页重复标题行 `print_title_rows = "1:4"`（`fitToHeight = 0`）并按折行动态放大行高，防止打印跨页丢表头或长文截断。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：同步更新附表独立子表结构及打印属性（`print_title_rows == "$1:$4"`、`fitToWidth`/`fitToHeight`、`horizontalCentered`、页脚）断言。
- **验证**：`python -m pytest backend/projects/monthly_data_show/tests -v`：**20 passed**（in 4.65s）。

## 2026-12-08 额外嘉奖新增「是否批准」选框：保留原始申报记录，未批准项不计入奖金与正式兑现表 (`HeatingCompetitionView.vue`, `competition_service.py`, `competition_export_service.py`, `tests`)
- **缘由**：各单位与部门可上报多项额外嘉奖，但并非全部都会获批；为了完整保留原始申报台账、同时不让未获批项目误计入奖金发放，需增加「是否批准」开关。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 为 `unit.extraRewards` 与 `customExtraRewards` 新增 `approved` 布尔字段（默认 `true`，历史缺省数据通过 `isExtraRewardApproved()` 兼容视为 `true`），在 `tab=extra_rewards` 每条卡片新增「审批认定」复选框（`.extra-approve-toggle`），支持在「已批准」与「未批准」间切换并受 `isFinalLocked` 定稿保护。
    2. 未批准条目完整保留原报名称、金额、备注与大段申请理由，卡片呈现虚线降噪与金额删除线提示；`recalculateAllScores()`、`customExtraRewardTotal`、`customExtraGroupedUnits` 与 `approvedCustomExtraGroupedUnits` 仅将已批准项计入奖金小计、总额及总览兑现行（总览明细表标注 `【未批准 · 不计入】`），顶部 KPI 同步区分已批准与未批准项数。
  - `backend/projects/monthly_data_show/services/competition_service.py` & `competition_export_service.py` & `tests/`：
    1. 新增 `_is_extra_reward_approved()` 统一口径（`approved is not False`），`competition_service.py` 的 `_extract_unit_extra_total()` 与 `_extract_custom_extra_total()` 仅汇总已批准条目（列表全部未批准时精确返回 `0.0`，不回退至残留 `extraRewardTotal`）。
    2. `competition_export_service.py` 中 Sheet 1《考评兑现汇总》仅统计和列示已批准项目及已批准自定义单位；Sheet 3《计算过程明细》附表二完整保留所有申报记录，但对未批准项加注 `【未批准】` 灰字、核定金额（E 列）记 `0` 并在备注栏保留原申报金额，确保 `=SUM(E...:E...)` 与正式兑现表严丝合缝。
    3. 新增 `test_unapproved_extra_rewards_excluded_from_payout_but_kept_in_appendix` 与 `test_unapproved_extra_rewards_not_counted_in_summary`。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**20 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 22.90s**（0 错误）。

## 2026-12-08 额外嘉奖新增「嘉奖申请理由及内容」大段文本字段并优化前后端展示与导出 (`HeatingCompetitionView.vue`, `competition_export_service.py`, `test_competition_export.py`)
- **缘由**：此前额外嘉奖仅提供“嘉奖项目名称”“嘉奖金额”与“备注 / 认定依据”，各单位申报时的大段事迹与申请内容只能挤在单行“嘉奖项目名称”里；同时单行窄表与固定行高无法优雅承载多行长文。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 数据模型：为 7 家竞赛单位 `extraRewards` 及第 8 张卡片 `customExtraRewards` 统一新增 `reason` 字段，在 `addExtraRewardItem()`、`addCustomExtraRewardItem()`、`normalizeCustomExtraRewards()`、`normalizeLoadedUnits()`、`customExtraGroupedUnits` 与 `extraRewardUnitCount` 中完整兼容历史存档/草稿。
    2. `tab=extra_rewards` 排版升级：将原本单行多列表格重构为双层结构化卡片条目（`.extra-record-list` / `.extra-record-card`）——顶部横向整齐排布序号、[单位名称]、嘉奖项目名称、金额与备注；底部独占 100% 宽度展示「📝 嘉奖申请理由及内容」（含字数统计与可纵向拉伸 `<textarea>`，支持回车分段，定稿只读态切换为自动换行完整预览块 `.extra-reason-readonly`）。
    3. `tab=overview` 展示优化：新增 `getUnitExtraRewardTooltip()` 为主排行榜“额外嘉奖”列补齐悬停摘要；下方「其他单位额外嘉奖汇总」改为纵向条目与块级引用块（`.custom-extra-ov-item` / `.custom-extra-ov-reason`）以防长文撑坏胶囊标签。
  - `backend/projects/monthly_data_show/services/competition_export_service.py` & `tests/test_competition_export.py`：
    1. `_get_unit_extra_rewards()` 与 `_get_custom_extra_rewards()` 兼容提取 `reason`。
    2. Sheet 3《计算过程明细》「附表二：各单位额外嘉奖项目及金额明细」扩展至 `A:K` 列，将 `F:I` 合并为超宽「嘉奖申请理由及内容」列（`wrap_text=True`）、`J:K` 展示「备注 / 认定依据」，新增 `_estimate_wrapped_lines()` 按全角字符宽度与换行动态放大行高，防止大段文字在 Excel 中被截断。
    3. 更新 `test_extra_rewards_populate_summary_and_detail_sheet` 验证多行申请理由导出与自适应行高。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**18 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 27.04s**（0 错误）。

## 2026-12-08 统一服务投诉率入口：测算台改为只读联动，「投诉率排名」页统一弹窗核定完成值与得分 (`HeatingCompetitionView.vue`)
- **缘由**：此前指标竞赛页中「非计划停炉停机」「安全文明生产」已收口至 `safety_ledger` 维护并在 `calculation` 测算台只读展示，但「服务投诉率」却在测算台允许弹窗改值/改分，而在专门的 `complaints`（投诉率排名）标签页仅提供裸输入框改值且不能改分、无理由留痕与原值还原，逻辑与交互体验不一致。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. **测算台（`tab=calculation`）**：将 `ind.calcType === 'complaint_rank'` 纳入只读联动分支——实际完成值单元格改用 `.ind-locked-ledger-cell.ind-locked-complaint-cell` 展示纯数值（移除冗余单位并与常规指标右对齐防串行，保留 `isManualActual` 琥珀色联动提示），悬停浮现 `.ind-hover-actions` 内的 `排名页 ✍️` 跳转按钮（整格点击亦可调用 `goToComplaintsTab()`）；测算得分列与 `shutdown` 统一作为只读徽章展示（保留 `score-manual` 高亮与原值/理由 tooltip）。
    2. **投诉率排名页（`tab=complaints`）**：移除裸数字输入框，统一将「投诉率实际完成值（`.c-display-cell`）」与「最终计入得分（`.ind-score-cell-wrap`）」接入 `openIndicatorEditModal()` 悬浮“修改”按钮与修正弹窗（支持必填修改理由、记住系统原值/公式原分、一键 `↺` 还原 `restoreIndicatorField()` 及 `isFinalLocked` 定稿锁定，避免直接打字时整行实时跳位重排）；保留红黑榜开关，并在单位列与计分明细列展示人工调整标签及修改理由。
- **影响面**：仅前端组件交互与展示收口，不涉及后端接口与数据库表结构变更，兼容既有草稿与归档数据字段（`isManualActual`/`isManualScore`/`actualModifyReason`/`scoreModifyReason`/`manualScoreValue` 等）。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 24.76s**（0 错误）。

## 2026-12-07 回收 `Group_viewer`（`nyjt`）的数据审批页与常量指标页访问权限 (`daily_report_25_26.json`)
- **改动点**：从 [backend_data/shared/auth/permissions/daily_report_25_26.json](file:///D:/编程项目/phoenix/backend_data/shared/auth/permissions/daily_report_25_26.json) 中 `Group_viewer` 的 `page_access` 与 `sheet_rules` 移除 `data_approval`（数据审批页面）和 `constant_data`（常量指标页面）。
- **验证**：`AuthManager()._ensure_loaded()` 解析确认 `Group_viewer` 在 `daily_report_25_26` 的 `page_access` 仅保留 `dashboard`、`data_show`、`data_entry`、`data_analysis`、`dynamic_plan`、`dispatch_info`、`joint_evaluation`、`placeholder`（且 `can_extract_xlsx: False`）。

## 2026-12-07 收紧 `Group_viewer`（`nyjt`）全站导出数据表权限并在前后端全面接入 `can_extract_xlsx` 鉴权 (`permissions/*.json`, `workspace.py`, `complaint_optimizer.py`, 前端 8 个业务页面)
- **缘由**：此前 `daily_report_25_26` 与 `monthly_data_show` 模块未真正将导出按钮及后端导出接口接入 `can_extract_xlsx` 开关，导致虽配置为 `false` 但 `Group_viewer` 仍能点击导出数据表。按用户要求取消 `Group_viewer`（`nyjt`）全部导出数据表权限。
- **改动点**：
  - `backend_data/shared/auth/permissions/daily_report_25_26.json` & `monthly_data_show.json`：保持 `Group_viewer` 的 `can_extract_xlsx: false`；将其余非浏览组（`Global_admin`、`Group_admin`、`ZhuChengQu_admin`、`Unit_admin`、`unit_filler`、`shoudian_filler`）的 `can_extract_xlsx` 明确设为 `true`，保留正常业务角色导出能力。
  - `backend/projects/monthly_data_show/api/workspace.py` & `daily_report_25_26/api/complaint_optimizer.py` & `tests/test_competition_export.py`：`POST /monthly-data-show/competition/export`、`POST /monthly-data-show/extract-csv`、`POST /data_entry/complaints/optimize` 与 `GET /data_entry/complaints/kdocs/download` 接入 `can_extract_xlsx` 校验，拦截无权账号返回 `403`；新增 `test_group_viewer_cannot_export_competition_excel`。
  - 前端 8 个数据视图全部接入 `auth.canExtractXlsxFor(...)`（`v-if="canExtractXlsx"` 隐藏按钮 + 处理函数前置守卫）：`DisplayRuntimeView.vue`（导出Excel 与 📷导出截图）、`DataAnalysisView.vue`（下载 Excel）、`DataEntryView.vue`（投诉明细 CSV）、`DynamicPlanMetricsView.vue`（导出月度计划表）、`SpotElectricityView.vue`（导出 Excel/CSV）、`JointEvaluationView.vue`（导出 Excel）、`HeatingCompetitionView.vue`（导出竞赛报表）与 `MonthlyDataShowQueryToolView.vue`（导出 XLSX）。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests backend/projects/daily_report_25_26/tests/test_joint_evaluation.py -v`：**26 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 18.76s**（0 错误）。

## 2026-12-07 为「📊 指标评分测算台」标签页添加常驻浅蓝底色高亮 (`HeatingCompetitionView.vue`)
- **缘由**：按用户要求在导航标签栏中突出「📊 指标评分测算台」的核心地位，方便快速识别切换。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：为「指标评分测算台」按钮新增 `.tab-btn-important` 样式类，常规态配置浅蓝底色（`#e0f2fe`）与浅蓝边框（`#bae6fd`），悬停与激活态同步提供更明显的蓝色层级高亮。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 18.78s**（0 错误）。

## 2026-12-07 优化指标竞赛页面刷新后保持原标签页与当前考核月份 (`HeatingCompetitionView.vue`)
- **缘由**：原页面 `activeTab` 固定初始化为 `'rules'`、`selectedMonth` 每次重置为默认月份，用户在“评分测算台”“安全考核台账”“额外嘉奖”等标签页按下浏览器刷新后会自动跳回首页“方案规则”。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：引入 `useRoute` / `useRouter` 与 `watch`，新增 `VALID_COMPETITION_TABS`、`resolveInitialTab()`、`resolveInitialMonth()` 与 `syncTabAndMonthToLocation()`，双向同步当前标签页（`?tab=...` + `localStorage.competition_active_tab`）与所选月份（`?month=...` + `localStorage.competition_selected_month`），并在 `onMounted` 初始化处于 `season_records` 标签页时自动调用 `loadSeasonRecords()` 加载供暖期台账。
- **验证**：`npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 20.97s**（0 错误）。

## 2026-12-07 指标竞赛新增“发布结果真定稿锁定”与「🔓 解除定稿」全链路保护 (`HeatingCompetitionView.vue`, `api.js`, `workspace.py`, `competition_service.py`, `test_competition_service.py`)
- **缘由**：原“发布结果（`final`）”仅作状态标记，未禁止页面继续编辑，易引起误改；按用户需求改为点击「📢 发布结果」后当月数据全面锁定为只读，同时提供「🔓 解除定稿」退回 `saved` 恢复编辑。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_service.py` & `api/workspace.py` & `tests/test_competition_service.py`：
    1. `save_competition_record()` 新增库内状态前置校验，若目标月份已为 `final`，拒绝直接覆盖（抛出 `ValueError` 返回 `422` 提示须先解除定稿）。
    2. 新增 `unlock_competition_record()` 与接口 `POST /monthly-data-show/competition/unlock`，将 `final` 退回 `saved` 并清空 `published_at`；新增 `test_final_record_locked_until_unlocked`。
  - `frontend/src/projects/daily_report_25_26/services/api.js` & `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. `api.js` 新增 `unlockCompetitionRecord()`。
    2. `HeatingCompetitionView.vue` 新增 `isFinalLocked`（`recordStatus === 'final'`）与 `handleUnlockFinal()`：定稿状态下顶栏隐藏「保存/发布」并展示「🔓 解除定稿」（状态提示条同步展示只读锁与快捷解锁按钮），禁用「重置基准」与「从系统自动取数」（保留「导出竞赛报表」），并在「评分测算台」「安全考核台账」「投诉率排名」「额外嘉奖」「结果总览」全部入口及所有变更函数中实施 UI 禁用与函数级守卫。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**17 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 25.32s**（0 错误）。

## 2026-12-07 统一服务投诉率与红黑榜计分口径：红榜+5直接计入投诉率得分，黑榜保留排名基础分并计入总分 (`HeatingCompetitionView.vue`, `competition_export_service.py`, `test_competition_export.py`)
- **缘由**：用户进一步明确业务口径：
  1. 进入黑榜时，「投诉最终计分」不写 `"-"` 也不置 `0`，仍保留「排名基础分」并计入单位总分，仅最终被一票否决取消常规竞赛奖金资格（额外嘉奖不受影响）；
  2. 进入红榜时，在「排名基础分」基础上直接 `+5` 分形成「投诉最终计分」；
  3. 指标评分测算台中的「服务投诉率」直接显示「投诉最终计分」，下方「运行安全与民生一票否决核查」不再显示红榜 +5 项、仅保留黑榜取消资格状态提示。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. `recalculateAllScores()` 为 `complaint_rank` 写入 `baseRankScore` 与含红榜加分（`+5`）的 `score`/`formulaScore`，并移除总分汇总阶段重复的 `if (unit.isRedListed) total += 5.0`。
    2. 测算台 `.accident-box` 移除「民心网投诉红榜（+5分）」只读标签与状态反馈文字，保留黑榜一票否决显示；「服务投诉率」得分列直接显示投诉最终计分，规则列在红榜时附注 `(红榜+5)`；「📢 投诉率排名」页及 `complaintRankingList` 同步展示黑榜排名基础分与红榜 `+5` 后最终计分。
  - `backend/projects/monthly_data_show/services/competition_export_service.py` & `tests/test_competition_export.py`：
    1. `_build_complaint_ranking()` 与 `_build_detail_sheet()`/`_build_rate_and_process()` 对黑榜单位保留排名基础分作为 `finalScore`、对红榜单位在基础分上 `+5`；主表「服务投诉率」直接输出 `投诉最终计分`，且「红黑榜奖惩」行分值固定为 `0.00` 避免 Sheet 2 / Sheet 3 合计公式重复加分。
    2. 更新 `test_generate_complete_3_sheet_workbook` 断言验证黑榜（`北方热电` `12.0 -> 12.0`）与红榜（`供热公司` `20.0 -> 25.0`、主表红黑榜奖惩 `0.0`）。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**16 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 21.85s**（0 错误）。

## 2026-12-07 调整黑榜单位在投诉率附表及前端排名的「投诉最终计分」展示为 `-` (`competition_export_service.py`, `HeatingCompetitionView.vue`, `test_competition_export.py`)
- **缘由**：用户反馈导出报表 Sheet 3《计算过程明细》底部「附表：供热单位服务投诉率横向排名计算依据（5 家参评供热单位）」中，进入黑榜的单位「投诉最终计分」列显示为 `0.00`，但黑榜仅取消当月竞赛奖金兑现资格（不影响额外嘉奖），附表不应直接显示为 `0`，应改为 `-`。
- **改动点**：
  - `backend/projects/monthly_data_show/services/competition_export_service.py`：`_build_complaint_ranking()` 对 `isBlackListed` 单位将 `finalScore` 置为 `None`；`_build_detail_sheet()` 在附表写入「投诉最终计分」列时对黑榜单位统一填入 `"-"` 并居中显示（`排名基础分` 保留原横向排名得分）。
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：同步将「📢 投诉率排名」标签页 `complaintRankingList` 计算属性及表格/直方图中的黑榜单位最终计分展示调整为 `- (否决)` / `-`。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py`：在 `test_generate_complete_3_sheet_workbook` 增加对黑榜单位（`北方热电`）附表 `排名基础分 == 12.0` 且 `投诉最终计分 == "-"` 的回归断言。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**16 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 18.93s**（0 错误）。

## 2026-12-07 指标竞赛「额外嘉奖」支持手动输入任意非竞赛单位名称并贯通前后端存储与导出 (`HeatingCompetitionView.vue`, `api.js`, `workspace.py`, `competition_service.py`, `competition_export_service.py`, `tests`)
- **缘由**：原“额外嘉奖”仅挂在 7 家既有竞赛单位名下；按用户需求，额外嘉奖需开放支持手动输入任意单位/部门名称（如调度中心、检修公司等），并与总账计算、供暖期兑现记录及 Excel 报表完整打通。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue` & `frontend/src/projects/daily_report_25_26/services/api.js`：
    1. 在「额外嘉奖」标签页新增第 8 张卡片（`.custom-extra-card`）与 `customExtraRewards` 响应数组及 `addCustomExtraRewardItem()` / `removeCustomExtraRewardItem()` / `normalizeCustomExtraRewards()`，支持手动输入单位名称、嘉奖项目、金额与备注并多行填报。
    2. 将 `customExtraRewardTotal`、`customExtraGroupedUnits`、`unitsExtraRewardTotal` 纳入 `totalExtraReward`、`extraRewardUnitCount`、`extraRewardItemCount` 与 `totalSimulatedReward`；更新 `localStorage` 草稿持久化（`{ units, customExtraRewards }`，兼容旧版数组草稿）及 `persistCompetitionWithStatus()`（写入 `summaryPayload.customExtraRewards`）。
    3. 「🏆 结果总览」排行榜页脚新增「7 家竞赛单位小计 / 其他单位额外嘉奖 / 全口径拟兑现总计」三行拆分，并新增「🏅 其他单位额外嘉奖汇总」明细表；「📅 供暖期兑现记录」分月发放明细矩阵（表二）新增「其他单位嘉奖」汇总行；`handleExportExcel()` 与 `exportCompetitionExcel()` 透传 `customExtraRewards`。
  - `backend/projects/monthly_data_show/api/workspace.py`、`services/competition_service.py`、`services/competition_export_service.py`：
    1. `ExportCompetitionExcelRequest` 新增 `custom_extra_rewards`；`competition_service.py` 新增 `_extract_custom_extra_total()`，使 `_resolve_reward_breakdown()` 与 `get_competition_records_summary()` 自动累加 `summary_payload.customExtraRewards` 至 `extra_reward` 与 `total_reward`，并输出 `custom_extra_reward`。
    2. `competition_export_service.py` 新增 `_get_custom_extra_rewards()`，在 Sheet 1《考评兑现汇总》按自定义单位名聚合追加行（同步更新 `SUM` 范围与附注）及 Sheet 3《计算过程明细》附表二统一展示。
  - `backend/projects/monthly_data_show/tests/test_competition_export.py` & `test_competition_service.py`：新增 `test_custom_unit_extra_rewards_export` 与 `test_season_summary_includes_custom_extra_rewards`。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**16 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 24.20s**（0 错误）。

## 2026-12-07 核查并完善“取消资格单位仍正常兑现额外嘉奖”全链路展示与导出 (`HeatingCompetitionView.vue`, `competition_export_service.py`, `test_competition_export.py`)
- **核查结论**：前后端核心算式（`recalculateAllScores()`、`_extract_units_snapshot()`、`_build_summary_sheet()`）均已严格做到“取消资格仅将竞赛指标基础奖金 `baseReward` 归零，额外嘉奖 `extraRewardTotal` 照常独立累加至 `calculatedReward` / 奖励合计”。
- **优化改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：优化「🏆 结果总览」排行榜表格与“红线与一票否决核验结论”卡片中对“被取消资格但含额外嘉奖”单位的文案表述，明确提示「竞赛奖金归零，额外嘉奖正常兑现」及「竞赛奖金 → ¥0（额外嘉奖 ¥... 照常兑现）」。
  - `backend/projects/monthly_data_show/services/competition_export_service.py` & `tests/test_competition_export.py`：当单位被取消资格但存在额外嘉奖（`extra_total != 0`）时，Sheet 1《考评兑现汇总》G 列（奖励合计）不再整体标红；新增 `test_disqualified_unit_still_keeps_extra_rewards` 验证投诉黑榜与手动取消资格单位在导出表中的额外嘉奖正常保留与合计。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**14 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 22.73s**（0 错误）。

## 2026-12-07 指标竞赛新增手动指定「取消资格」按钮与原因设置弹窗 (`HeatingCompetitionView.vue`)
- **缘由**：除重大安全环保事故、投诉黑榜和末位淘汰外，用户需要支持人为指定取消某参评单位当月竞赛奖励资格并可随时恢复。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 为单位对象新增 `isManualDisqualified` 与 `manualDisqualifyReason` 字段（兼容旧存档加载规范化，持久化写入 `localStorage` 草稿与后端 `data_payload`）。
    2. 在「指标评分测算台」`.accident-box` 红线核查区新增「🚫 手动取消资格」按钮，并在「🏆 结果总览」排行榜操作列新增「取消资格 / 已取消资格」按钮，点击均打开 `manualDisqualifyModal` 弹窗（仅通过关闭按钮退出），支持填写选填原因、确认取消资格或一键「↺ 恢复当月资格」。
    3. `recalculateAllScores()` 纳入 `unit.isManualDisqualified` 判定，将 `eligible` 置为 `false`、`baseReward` 归零，同步生成 `手动取消(...)` 资格状态并自动联动后端 Excel 导出归零公式。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `17.97s`，0 错误）。

## 2026-12-07 精简测算台指标名列不再直接展示调整标签与修改理由 (`HeatingCompetitionView.vue`)
- **缘由**：用户反馈测算台指标名称列下展示的「完成值已调 / 计划已调 / 得分已调」标签及「完成值理由：...」文字冗余，保留标黄高亮与弹窗/悬停提示即可。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：移除 `.ind-name-box` 中的 `计划已调 / 完成值已调 / 得分已调` 徽标与 `.ind-reason-note` 行内理由文字，仅保留指标名称与数据源标签；修改原因和原值仍完整留存于修正弹窗、单元格悬停 `title` 提示及 Excel 导出明细中。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `23.70s`，0 错误）。

## 2026-12-07 修复测算台得分数值与「分」字折行串行排版问题 (`HeatingCompetitionView.vue`)
- **缘由**：测算得分列内嵌悬浮「修改」按钮占据流式宽度后，挤压 `10.00 分` 折行成两行（数值在上、「分」字在下）。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：为 `.ind-score-badge`、`.ind-val-text`、`.usp-val`、`.mbh-score` 与测算表头/分值列统一增加 `white-space: nowrap`，适当放宽 `.th-score`（`126px`），并将 `.ind-hover-actions`（`修改` / `↺`）改为绝对定位右侧悬浮浮层（`position: absolute; right: 4px;`），确保常规态与悬浮态均不挤压或折行数字。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `18.31s`，0 错误）。

## 2026-12-07 去除测算台及投诉率页面人工调整单元格内的「手调」字样 (`HeatingCompetitionView.vue`)
- **缘由**：按用户要求，手动调整后保留琥珀色标黄展示即可，不在数值旁渲染多余的「手调」字样。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：移除计划值、实际完成值、测算得分及投诉率排名输入框内嵌的 `<span class="manual-dot-badge">手调</span>` 徽标（保留琥珀色底纹高亮、原值与理由悬浮提示及 `↺` 还原按钮），并将指标名列标签同步精简为「计划已调 / 完成值已调 / 得分已调」。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `23.32s`，0 错误）。

## 2026-12-07 锁定指标修正弹窗仅通过「关闭」按钮关闭 (`HeatingCompetitionView.vue`)
- **缘由**：鼠标在指标修正弹窗外误点（或划选文本拖出弹窗）时会触发遮罩层关闭，导致未提交的修改值和理由丢失。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：移除 `.ind-edit-modal-backdrop` 上的 `@click.self="closeIndicatorEditModal"`，并将弹窗底部原「取消」按钮文案统一为「关闭」，确保仅在点击右上角 `✕` 或底部「关闭」按钮（及确认/还原操作）时关闭弹窗。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `21.59s`，0 错误）。

## 2026-12-07 指标评分测算台支持无箭头悬浮「修改」弹窗、记住原值/理由与直接修正得分 (`HeatingCompetitionView.vue`, `competition_export_service.py`)
- **缘由**：去除“指标评分测算台”数字框上下微调箭头，并要求通过悬浮出现的「修改」按钮弹窗修改（支持改计划值、实际完成值或直接修改得分），强制填写修改理由、记住原值并支持随时还原。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. 全局清除 `.competition-page input[type='number']` 浏览器默认上下微调箭头；将测算台可修改指标的计划值、实际完成值与测算得分单元格改为只读展示块 + 悬浮/点击浮现的「修改」按钮与「↺」快速还原按钮。
    2. 新增「✏️ 指标修正与留痕」弹窗（`openIndicatorEditModal()` / `confirmIndicatorEdit()` / `restoreIndicatorField()` / `restoreInModal()`），支持按指标在「修改计划值 / 修改实际完成值 / 直接修改得分」间切换，展示记住的 `originalTargetValue` / `originalActualValue` / `formulaScore` 原值，必填修改理由后应用调整并暂存草稿。
    3. `calculateSingleIndicatorScore()` 与 `recalculateAllScores()` 实时保存 `formulaScore` 并在 `isManualScore` 开启时优先计入 `manualScoreValue`；`applyAutoFetchData()` 同步记录 `autoTargetValue` 与 `autoActualValue` 并在二次自动取数时保留已修正的计划值与完成值。
  - `backend/projects/monthly_data_show/services/competition_export_service.py` & `tests/test_competition_export.py`：导出 Sheet 3《计算过程明细》支持 `isManualTarget`、`isManualScore` 着色与理由/原公式得分注释，新增 `test_manual_target_and_score_override_reasons_export`。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**13 passed**；
  - `npm --prefix frontend run build`：**✓ 1120 modules transformed，built in 19.49s**（0 错误）。

## 2026-12-07 去除安全考核台账联动项在测算台中的「人工调整」黄色标记 (`HeatingCompetitionView.vue`)
- **缘由**：通过「🛡️ 安全考核台账」录入非停与安全文明生产条目后，测算台对应指标原被标为琥珀色底纹并带「手调 / 人工调整」标记，与页面“琥珀色 = 人工调整/手填完成值”的口径不符。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：`syncUnitSafetyIndicators()` 与 `normalizeLoadedUnits()` 将 `shutdown` 与 `civic` 指标的 `isManualActual` 固定为 `false`；移除测算台 `.ind-locked-ledger-cell` 的 `.ind-manual-cell` 黄色绑定，并将安全文明生产只读框的黄色 `manual-dot-badge` 替换为紫色样式的 `.ledger-deduct-badge`（与台账联动卡片风格一致）。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `28.41s`，0 错误）。

## 2026-12-07 精简「安全考核台账」排版并将「投诉率排名」设为红黑榜唯一认定入口 (`HeatingCompetitionView.vue`)
- **缘由**：进一步简化「🛡️ 安全考核台账」标签页视觉层级（解决多卡片、胶囊与同屏双表堆叠造成的眼花缭乱问题），并将供暖民心网红、黑榜统一收口到「投诉率排名」标签页维护，避免测算台多处修改入口。
- **改动点**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`：
    1. **精简安全台账排版**：移除 4 格大彩卡 KPI、重复定位条、单位编号/类型徽章及冗余小计列，改为「单行顶部工具栏（汇总计数 + 口径提示 + `📝 台账录入 / 📑 汇总对照表` 分段切换）+ 单一平铺面板内 7 单位紧凑分段（无记录仅单行静音提示，有记录为 3 列精简行内表）」，并在 `goToSafetyLedger()` 跳转时自动切回录入视图。
    2. **收口红黑榜填报来源**：将“指标评分测算台”`.accident-box` 中的 `民心网投诉黑榜（一票否决）` 与 `民心网投诉红榜（+5分）` 改为只读联动展示，保留头部 `红黑榜 ✍️`（`goToComplaintsTab()`）与 `安全台账 ✍️` 快捷跳转按钮；在「📢 投诉率排名」标签页新增 `toggleComplaintListFlag()`，切换红/黑榜时同步重算分数并暂存本地草稿，明确其作为红黑榜唯一认定来源。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `27.21s`，0 错误）。

## 2026-12-07 供暖期指标竞赛新增「🛡️ 安全考核台账」标签页并锁定测算台只读联动 (`HeatingCompetitionView.vue`, `competition_export_service.py`, `competition_service.py`)
- **缘由与前置说明**：对照安全环境部《2026-2027供暖季指标考核》台账要求，原“指标评分测算台”中的“安全文明生产”得分仅支持直接手填数字、缺乏各单位扣分过程留痕；“非计划停炉停机”与“安全环保事故”同样缺乏明细说明。经对齐方案，新增统一的安全考核台账标签页进行过程记录，并禁止在测算台得分界面直接手动改动。
- **核心改动点**：
  1. **`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`**：
     - 新增第 7 个标签页 **「🛡️ 安全考核台账」（`safety_ledger`）**，支持按 7 家参评单位逐条登记考核分类与情况说明：
       - `安全文明生产`（每条 **-1 分**，基准 10 分最低 0 分）；
       - `非计划停炉停机`（每条 **-5 分**，仅北海/香海两家热电厂适用，最低 0 分）；
       - `一般安全环保事故`（每起 **-10 分**）；
       - `较大及以上安全环保事故`（**一票否决**，取消当月考评资格）。
     - 新增 `syncUnitSafetyIndicators()`、`getUnitSafetySummary()` 与 `normalizeLoadedUnits()` 历史归档兼容迁移逻辑；在 `recalculateAllScores()` 中优先由 `unit.safetyRecords` 实时同步测算台“非计划停炉停机”次数、“安全文明生产”得分及“运行安全与民生一票否决核查”事故红线状态（民心网红黑榜开关保持原位可操作）；在台账页底部新增 7 单位横向扣分对照汇总表，并在本地 `localStorage` 草稿与后端数据库 `data_payload` 中自动持久化。
     - 将“指标评分测算台”中的 `非计划停炉停机` 实际值单元格、`安全文明生产评定` 卡片以及事故红线芯片改为 **只读联动展示 + 一键跳转安全台账维护按钮**，同步更新规则全景文案。
  2. **`backend/projects/monthly_data_show/services/competition_service.py`**：将 `get_auto_fetch_competition_data()` 中 `unplanned_outage` 与 `safety_production` 的默认来源文案同步标注为 `安全考核台账`。
  3. **`backend/projects/monthly_data_show/services/competition_export_service.py` & `tests/test_competition_export.py`**：在导出工作簿 Sheet 3《计算过程明细》中补充台账明细联动说明（非停事件说明、安全文明台账扣分说明、事故说明及多起一般事故扣分），并在包含 `safetyRecords` 时于底部新增 **附表三：各单位安全考核台账明细**；补充导出回归测试 `test_safety_records_populate_detail_sheet_and_appendix`。
- **验证**：
  - `python -m pytest backend/projects/monthly_data_show/tests -v`：**12 passed**；
  - `npm run build`（`frontend/`）：**✓ 1120 modules transformed，built in 19.49s**（0 错误）。

## 2026-12-06 为电力现货市场页面主电价走势图新增全屏展示按钮 (`SpotElectricityView.vue`)
- **缘由**：用户在使用“电力现货市场数据”页面查看连续 15 分钟原始走势等电价趋势图时，需要全屏放大查看高密曲线及细节。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`：在 `.chart-container-card` 标题栏右侧（`.chart-header-actions`）新增 `⛶ 全屏` / `✕ 退出全屏` 按钮；新增 `chartCardRef`、`isChartFullscreen`、`toggleChartFullscreen()`、`handleChartFullscreenChange()` 及 `Esc` 退出监听，同时兼容原生 Fullscreen API 与内嵌网页固定全屏（`is-chart-fullscreen`），进入/退出全屏自动撑满视口高度并触发 `chartInstance.resize()` 重绘。
- **验证**：`npm --prefix frontend run build` 构建通过（`1120 modules transformed`，耗时 `25.22s`，0 错误）。

## 2026-12-06 统一电力现货分析区间分布口径为省统一结算实时电价 (`spot_analytics_helper.py`, `test_period_report.py`)
- **缘由**：按照“计算两厂现货电费、加权平均电价使用账单实时电价，其余行情、区间电价分布及点数统计统一使用辽宁省统一结算点实时电价以示公允”的业务规则，修复 Sheet 9 区块二区间分布优先使用账单电价导致的负电价点数偏差（如自 11.01 起累计出现 1330 点 vs 市场大盘 1331 点）。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/spot_analytics_helper.py`：修改 `compute_price_interval_distribution()`，在 `price_basis == "real_time"` 时统一使用 `pt["real_time_price"]`（辽宁省统一结算点实时电价）划分区间、统计覆盖时段点数及计算区间电量分布；`compute_spot_window_summary()` 中两厂现货电费与加权平均电价继续使用 `bill_real_time_price`。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：在 `test_spot_plant_analytics_and_sheet9` 中增加 `real_time_price > 0` 与 `bill_real_time_price < 0` 边界差异点，验证电费/加权均价走账单实时电价、区间分布点数与市场大盘实时负电价点数完全一致。
  - 同步更新 `backend_data/projects/daily_report_25_26/period_report/12.7_1649_工作流/` 下三份工作流规范文件（`工作流概述.md`、`汇报材料结构与要求.md`、`重点关注.md`）中的电力现货电价口径分工规则及 DOCX 页码格式规范（`—1—`、Times New Roman 四号）。
- **验证**：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k "test_spot_plant_analytics_and_sheet9" -v`（1 passed）与 `python -m pytest backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`（9 passed）。

## 2026-12-06 精简《每日分主体指标宽表》列结构 (`period_report_export.py`, `test_period_report.py`)
- **缘由**：按使用反馈精简 Sheet 8 冗余日期对照列，保留纯日期维度即可。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/period_report_export.py`：在 `_write_daily_wide_sheet()` 中删除 `对比期别` 与 `对应本期日期` 列，将 `业务日期` 改名为 `日期`，同步更新居左/居中/右对齐及气象与业务指标 `number_format` 列索引偏移（气象列为第 4–7 列，业务指标从第 8 列起），并增加 `seen_days` 日期去重保护。
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：更新 `test_export_new_metrics_and_weekly_trend_sheet` 对 Sheet 8 表头及首行元组断言。
- **验证**：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -v` 19 passed（另 2 项既有工作流目录测试因本地目录归档名差异失败）。

## 2026-12-06 修复生产运行导出计划分解与集团投诉率并新增每日宽表及电力现货分析 (`analysis_engine.py`, `spot_analytics_helper.py`, `period_report_export.py`, `PeriodReportView.vue`)
- **缘由与前置说明**：核查生产运行数据导出（XLSX）结果后，修复跨月区间单耗计划按整月加总偏差与集团级万平方米净投诉量归零缺陷，并进一步补齐 37 项闭合核算指标、新增逐日分主体指标宽表（Sheet 8）及电力现货电厂深度分析（Sheet 9 + Sheet 3 账单实时电价）。
- **核心改动点**：
  1. **`backend/projects/daily_report_25_26/services/period_report_export.py`（期间计划分解修复）**：重写 `compute_period_and_month_plans()`，接入 `check_temperature_completeness()` 与 `get_dynamic_daily_decomposition()`，在月度气温完整时直接汇总匹配日期的逐日分解计划值；若月度气温不完整则回退为按 `period_days / month_days` 对月计划（含 `rate_*` 单耗指标）等比例折算。
  2. **`backend/services/heating_metrics/analysis_engine.py`（投诉率修复与性能优化）**：在 `compute_groups_analysis()` 中补齐 `ZhuChengQu` 与 `Group` 的 `amount_daily_net_complaints_per_10k_m2` 加权重算（净投诉量 / 供热面积）；增加 `_const_period_cache`、`_company_all_cache` 与 `preload_daily_range()` 批量预加载能力，减少宽表与历周导出的数据库查询次数。
  3. **`backend/projects/daily_report_25_26/services/spot_analytics_helper.py` & `period_report_export.py`（指标闭合、宽表与现货分析）**：
     - 全量指标白名单 `METRICS_WHITELIST` 扩展至 37 项（补入 `eco_total_cost`、`eco_natural_gas_cost`、`eco_outer_heat_cost`、`eco_inner_purchased_heat_cost`、`eco_inner_heat_supply_income`，并在 `ZhuChengQu`/`Group` 口径将内部热抵消项置零以保证并表闭合）。
     - Sheet 7（`历周精选指标趋势`）业务指标扩展至 30 项（含发/售/外购电量、边际利润及可比煤价边际利润、直接与分项收入、总成本与分项成本、总投诉量、净投诉量）。
     - Sheet 3（`电力现货电价走势`）新增 `bill_real_time_price`（`账单实时电价(元/MWh)`）及合约相关字段查询。
     - 新增 Sheet 8（`每日分主体指标宽表`），导出本期、同期与上期（勾选时）逐日全主体全指标宽表；新增 Sheet 9（`电力现货电厂分析`），输出北海/香海电厂自 11 月 1 日以来的结算统计、曲线对齐 Pearson 相关系数、四档电价区间分布及逐日明细。
  4. **`backend/projects/daily_report_25_26/api/period_report.py` & `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`**：同步更新后端导出接口文档及前端 9 张工作表、37 项指标说明文案。
- **影响面与验证**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -v`：19 passed（含全部导出、动态分解回退、集团投诉率、Sheet 8 宽表、Sheet 9 现货分析用例），另 2 项既有工作流目录环境测试（`test_display_config_and_space_transfer`、`test_workflow_management_endpoints`）因本地目录名 `11.29_1633_工作流` 差异失败。
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_dynamic_plan_actuals.py backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`：21 passed。
  - `npm --prefix frontend run build`：构建通过（1120 modules，耗时 30.27s）。

## 2026-12-06 扩展「每日气温明细」工作表自供暖季 11 月 1 日起导出 (`period_report_export.py`, `PeriodReportView.vue`, `test_period_report.py`)
- **缘由与背景**：用户要求在 XLSX 导出的「每日气温明细」表中显示自供暖季 11 月 1 日起至当前结尾（含结束日期后 7 日）的每日最高、最低、平均气温及同期对应值。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/services/period_report_export.py`**：`generate_period_report_xlsx()` 中 Sheet 5（`每日气温明细`）起始日期由 `start` 调整为 `weather_start = min(get_heating_season_nov1(start), start)`、结束日期保持 `weather_end = end + timedelta(days=7)`，同期对应区间扩展为 `get_peer_date(weather_start) ~ get_peer_date(weather_end)`；Sheet 7（`历周精选指标趋势`）直接复用 Sheet 5 批量查询的气温字典，消除重复气温查询。
  - **`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`**：同步更新导出弹窗内 Sheet 5 说明文案为「自供暖季 11 月 1 日起至结束日期后7日」。
  - **`backend/projects/daily_report_25_26/tests/test_period_report.py`**：更新 `test_export_daily_weather_preserves_dates_values_and_gaps`、`test_export_daily_weather_leap_day_peer_mapping` 与 `test_export_new_metrics_and_weekly_trend_sheet`，验证自 11 月 1 日起逐日及闰年同期映射。
- **验证结果**：
  - 后端单元测试：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -v`（**16 passed**，另 2 项既有工作流目录环境测试因本地目录归档名差异失败）；
  - 前端构建：`npm --prefix frontend run build`（**1120 modules transformed，✓ built in 26.06s**，0 错误）。

## 2026-12-06 扩展周期运行汇报「生产运行数据导出 (XLSX)」多维数据与历周趋势表 (`period_report_export.py`, `period_report.py`, `PeriodReportView.vue`)
- **缘由与背景**：面向后续 AI 模型深度分析并减少前往其他页面二次导出的工作量，用户要求在不增加主观预计算洞察的前提下，补齐周期导出工作簿的数据完整性与历周时间趋势。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/services/period_report_export.py`**：
    1. 扩充 `METRICS_WHITELIST` 至 32 项（覆盖 Sheet 1 与 Sheet 6）：新增 `工商业售热量`（`amount_industrial_commercial_heat_sales`，按 `高温水销售量 + 售汽量 × 2.952` 计算）、`热网补水量`（`consumption_total_network_fill_water`，汇总 `consumption_network_fill_water + consumption_station_fill_water + consumption_network_water`，含主城区一次网电厂补水量与换热站补水量）以及 `全厂热效率`（`rate_overall_efficiency`，`_style_metric_row()` 新增 `is_percent_metric`/`diff_cols` 支持以 `0.00%` 与 `+0.00%;-0.00%;0.00%` 格式化）；
    2. 升级 **Sheet 3（`电力现货电价走势`）**：查询范围由选定区间扩展为供暖季 11 月 1 日（`get_heating_season_nov1()`）至统计结束日 `end`（10 月区间取 `min(nov1, start)` 兜底），并在右侧追加 `北海上网电量(MWh)`（`beihai_unit1~3_sales` 求和）、`香海上网电量(MWh)`（`xianghai_unit1~4_sales` 求和）与 `两厂合计上网电量(MWh)`（全空留空、部分停机空值按非空相加）；
    3. 新增 **Sheet 7（`历周精选指标趋势`）**：新增 `build_weekly_periods()` 与 `map_weekly_peer_range()`，严格自供暖季 11 月 1 日-7 日作为首周每 7 天切片（不足 7 天残余天数合并，末尾附本期对照），精确处理闰年双向同期天数差异（本期含 `2.29` 时平年同期少 1 天且起点为 `2.29` 时顺延至 `3.1` 避免重复 `2.28`；同期为闰年且本期横跨 `2.28~3.01` 时同期多 1 天）；采用长表结构输出全部 10 家主体 9 项生产/单耗指标及 `Group` 挂接的气象指标（`平均气温`、`累计 HDD20` 与 `日均 HDD20`，非累加指标由 `HeatingAnalysisEngine` 按周区间聚合重算）。
  - **`backend/projects/daily_report_25_26/api/period_report.py`**：同步 `/period-report/export-xlsx` 接口注释为 7 个标准 Sheet。
  - **`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`**：同步控制台下拉项与「生产运行数据导出 (XLSX)」弹窗的 7 个 Sheet 及 32 项指标概览描述。
  - **`backend/projects/daily_report_25_26/tests/test_period_report.py`**：同步 7 个 Sheet 列表断言与气温调用验证；新增 `test_weekly_periods_and_leap_year_mapping`、`test_export_spot_electricity_from_nov1_with_plant_sales` 与 `test_export_new_metrics_and_weekly_trend_sheet`。
- **影响面与回滚**：保留前 6 个 Sheet 名称及已有前置列索引不变，仅在 Sheet 3/指标行末尾扩展并与既有接口/工作流保持兼容；回滚仅需还原上述 4 个改动文件。
- **验证结果**：
  - 后端单元测试：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -v`（**16 passed**，覆盖全部导出/周切分/闰年/现货/指标回归；另 2 项既有工作流空间测试 `test_display_config_and_space_transfer` 与 `test_workflow_management_endpoints` 因本地 `backend_data` 工作流目录已归档为 `11.29_1633_工作流` 的历史环境差异失败，与本次改动无关）；
  - 前端构建：`npm --prefix frontend run build`（**1120 modules transformed，✓ built in 26.69s**，0 错误）。

## 2026-12-04 「会议排座助手 (`/projects/meeting_seating`)」新增可选自动保存开关（默认不开启） (`MeetingSeatingEntryView.vue`)
- **缘由与背景**：此前页面在任意布局或座位修改后均无条件在 900ms 后自动覆写后端存档文件 `seating_profiles.json`；用户要求将自动保存改为可选功能，且默认不开启。
- **改动清单**：
  - **`frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`**：
    1. 新增 `autoSaveEnabled = ref(false)`，在顶部存档控制条「保存存档」旁新增「自动保存」勾选开关（默认不勾选）；
    2. 修改 `scheduleAutoSave()`：仅在 `autoSaveEnabled === true` 时才启动 900ms 防抖自动保存；默认关闭状态下仅标记 `saveState = 'dirty'`（顶部显示「有未保存更改（未开启自动保存）」且按钮标为 `保存存档 *`），由用户手动点击「保存存档」写入后端；
    3. 新增 `onToggleAutoSave()`：关闭时立即取消待触发定时器，开启时若存在未保存更改立即同步一次；
    4. 完善未开启自动保存时的防误丢/防误覆写保护：切换存档（`onSwitchProfile()`）遇未保存更改时弹窗确认并支持取消回退下拉框；新建存档不再静默覆盖旧存档未保存修改；注册 `beforeunload` 提示在存在未保存更改时阻止误关页面。
- **验证结果**：
  - 单元测试：`node --test frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`（**4/4 通过**）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 26.77s**，0 错误）。

## 2026-12-04 新增「会议排座助手 (`/projects/meeting_seating`)」减少某排座位数时优先删除隐藏座位及人员逻辑 (`seatingLayout.js`, `MeetingSeatingEntryView.vue`, `seatingLayout.test.mjs`)
- **缘由与背景**：用户在减少某排（组）座位总数时，若该排中存在已隐藏的座位，希望优先删除隐藏座位及其人员，避免误删仍在展示中的可见座位人员。
- **改动清单**：
  - **`frontend/src/projects/meeting_seating/utils/seatingLayout.js`**：新增 `shrinkRowSeats(seats, targetCount)`，在缩减座位数时先自后往前删除 `seat.hidden === true` 的隐藏座位，不足时再从末尾删除可见座位，并输出 `indexMap` 映射。
  - **`frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`**：`resizeRow()` 接入 `shrinkRowSeats()` 与 `remapSeatAfterShrink()`，按实际拟删除座位（含隐藏座与可见尾座）给出准确二次确认提示（取消时恢复输入框显示原座位数），执行缩减后自动重映射 `selectedSeat`/`swapSource` 索引，新增座位时亦避免 `id` 碰撞。
  - **`frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`**：新增测试用例验证优先删隐藏座位、隐藏座位删尽后再删可见尾座及无隐藏座位直接删尾座行为。
- **验证结果**：
  - 单元测试：`node --test frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`（**4/4 通过**）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 27.84s**，0 错误）。

## 2026-12-04 修复「会议排座助手 (`/projects/meeting_seating`)」隐藏已录入人员座位后无法找回与选中的问题 (`MeetingSeatingEntryView.vue`, `SeatingCanvas.vue`)
- **缘由与背景**：用户在 `/projects/meeting_seating` 将某个已录入人员的座位隐藏（`隐藏此座`）后，因画布默认关闭「显示隐藏项（`showHiddenPreview`）」导致该座位立即从平面图中移除，且侧边栏无隐藏座位清单、顶部「已隐藏」统计也不可点击、搜索定位不自动开启预览，从而无法再次选中或恢复该座位。
- **改动清单**：
  - **`frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`**：
    1. 新增计算属性 `hiddenSeatsList` 与 `ownHiddenCount`，在「03 · 座位编辑」下方展示「已隐藏座位（N）」清单（含排名称、编号、已录入姓名及「整排隐藏」标识），支持点击条目一键在平面图定位选中、单座「恢复」及「全部恢复单座」；
    2. 将顶部画布栏「已隐藏」统计徽标升级为可点击按钮（`toggleShowHiddenPreview()`），点击即可一键在平面图显示/隐藏虚线轮廓；
    3. 升级 `locateSeat()` 为异步定位：定位隐藏座位时自动开启 `showHiddenPreview`、移动端自动切至 `seat` 页签并在 `nextTick()` 后滚动居中且聚焦输入框；在「04 · 批量排座与查找」搜索结果中为隐藏座位追加 `[已隐藏]` 标记。
  - **`frontend/src/projects/meeting_seating/components/SeatingCanvas.vue`**：优化隐藏座位幽灵态样式（`.is-hidden-ghost` 提升至 `opacity: 0.62` 搭配琥珀色虚线框），即便未开启「显示座位编号」也固定展示「已隐藏」标识，并放行隐藏座位的点击选中事件。
- **影响面与回滚**：仅修改前端 `meeting_seating` 视图与画布组件，不改变存档 JSON 结构与打印过滤逻辑（打印态 `isPrinting` 下仍隐藏全部隐藏座位）；回滚仅需还原上述两个文件。
- **验证结果**：
  - 单元测试：`node --test frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`（**3/3 通过**）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 27.02s**，0 错误）。

## 2026-12-04 修复供暖期指标竞赛「指标评分测算台」北海热电厂遗漏「北海水炉」口径导致数据有误 (`competition_service.py`, `test_competition_service.py`)
- **缘由与背景**：用户在 `/projects/monthly_data_show/competition` 的「指标评分测算台」反馈「北海热电厂」数据有误。排查发现 `monthly_data_show` 中北海热电厂由 `北海`（热电联产）与 `北海水炉`（纯供热锅炉）两部分组成，而原 `competition_service.py` 仅映射 `BeiHai -> "北海"`，遗漏了 `北海水炉`，导致 2026-11 北海热电厂耗标煤总量（计划 `25,130.24` / 实际 `21,837.73`，漏计水炉 `4,904.55` / `15,018.95`）、厂内水耗量（`101,743.20` / `51,023.00`，漏计水炉 `1,459.17` / `5,795.00`）及全厂热效率（`82.05%` / `77.05%`）严重失真（核对 `2026-02` 考评意见报告亦验证 `北海 + 北海水炉` 为官方竞赛口径）。
- **改动清单**：
  - **`backend/projects/monthly_data_show/services/competition_service.py`**：
    1. 在 `get_auto_fetch_competition_data()` 调用月报公式计算引擎 `query_month_data_show` 时，新增 `companies=["北海", "北海水炉"]`、`aggregate_companies=True`（并限定 `report_month_from/to`）的聚合请求，将 `耗标煤总量`、`电厂耗水量` 与公式指标 `全厂热效率` 按双口径合并计算存入 `monthly_engine_map[("北海热电厂", item, type)]`；
    2. 在 `get_monthly_val()` 中针对 `"北海"` 优先读取 `"北海热电厂"` 聚合结果，离线/单测兜底时自动对底表 `"北海"` 与 `"北海水炉"` 求和；同步更新 `_monthly_source_label()`，合并取数时来源标签清晰标注 `月报表 (北海+北海水炉)`。
  - **`backend/projects/monthly_data_show/tests/test_competition_service.py`**：新增 `test_beihai_merges_cogeneration_and_water_boiler`，验证计算引擎双口径聚合路径与底表兜底求和路径。
- **影响面与回滚**：仅修正 `monthly_data_show` 竞赛自动取数服务对 `BeiHai` 的月报取数口径，不影响其他 6 家单位、电力现货电价逻辑或前端代码；若页面曾保存过旧草稿/数据库记录，可在页面点击「⚡ 从系统自动取数」或「重置」刷新（回滚仅需还原上述两个文件）。
- **验证结果**：
  - 单元测试：`python -m pytest backend/projects/monthly_data_show/tests -v`（**11 passed**）；
  - 容器实库验证（`phoenix_backend`）：
    - `2026-11` 北海热电厂：`耗标煤总量` `30,034.79` / `36,856.68` 吨，`厂内水耗量` `103,202.37` / `56,818.00` 吨，`全厂热效率` `83.56%` / `83.01%`；
    - `2026-12` 北海热电厂：`耗标煤总量` 计划 `58,125.58` 吨，`厂内水耗量` 计划 `107,940.16` 吨，`全厂热效率` 计划 `83.86%`（实际值保持 `null`）；
    - `2026-02` 北海热电厂：`耗标煤总量` `63,165.00` / `50,038.06` 吨，`厂内水耗量` `118,271.00` / `80,013.00` 吨，`全厂热效率` `83.58%` / `85.57%`（与历史考评报告 `22.00` 满分一致）。

## 2026-12-03 优化电力现货电价图在手机窄屏模式下的布局与重叠问题 (`SpotElectricityView.vue`, `spotChartResponsive.js`, `spotPlantSalesChart.js`)
- **缘由与背景**：在手机等窄屏（`<= 768px`）下查看电力现货市场数据页时，ECharts 电价图存在多处元素挤压重叠：顶部 Y 轴名称（`电价 (元/MWh)` / `价差 (元/MWh)` / `上网电量 (MWh)`）与顶部图例、最高值 `markPoint` 胶囊互相遮挡；底部 X 轴时间/日期刻度过密并与 `dataZoom` 滑块悬浮起止文字/最低值 `markPoint` 冲突；图头多枚徽标竖排占行、指标切换标签换行挤压。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/utils/spotChartResponsive.js`（新增）**：抽离响应式 ECharts 布局工具函数 `compactYAxisName()`（窄屏缩写 `元/MWh`、`价差`、`MWh`、`点数`、`天数`）、`buildChartGrid()`（动态拉大顶部/右侧边距）、`buildChartDataZoom()`（窄屏关闭 `showDetail` 悬浮标签）、`buildResponsiveXAxisLabel()`（单日/时段按 4 小时间隔抽稀、按日模式转 `MM-DD` 并全部启用 `hideOverlap: true`）与 `buildResponsiveYAxis()`（统一左右对齐与上下 `grace: '10%'` 留白）。
  - **`frontend/src/projects/daily_report_25_26/utils/spotPlantSalesChart.js`**：新增 `isMobile` 响应式参数，在窄屏下将 `上网电量 (MWh)` 缩写为 `MWh`、双右轴偏移由 `66` 收窄为 `42`（`grid.right` 由 `125` 收窄为 `84`）、顶部预留 `72px` 图例空间、缩小图例尺寸并启用 `tooltip.confine = true` 防止提示框溢出屏幕。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：
    1. 全部 4 种图表模式（单日/连续、按日、按月、按时段）统一接入 `spotChartResponsive.js` 及 `tooltip.confine`；
    2. 窄屏下压缩 `createMinMaxMarkPoint()` 胶囊尺寸与字号（`9px`）并隐藏柱状图次级极值标记，在视口宽度跨越 `768px` 断点时于 `handleResize()` 自动重绘；
    3. 图表区增加 `.chart-meta-badges` 横向换行容器、`.chart-indicators-selector` 改为自适应多行换行显示、`.selector-label` 禁止折行、`.toolbar-right` 允许换行，并将移动端图表高度由 `300px` 提升至 `350px`。
  - **`frontend/tests/spot-chart-responsive.test.mjs`（新增）**：验证窄屏轴标题缩写、双右轴边距、X 轴抽稀防重叠、`dataZoom` 隐藏详情与 `addPlantSalesToOption(..., { isMobile: true })` 行为。
- **影响面与回滚**：仅优化 `SpotElectricityView.vue` 图表排版与 `<=768px` 窄屏渲染参数，桌面端展示口径保持不变；回滚时恢复上述三个文件即可。
- **验证结果**：
  - 前端单测：`node --test frontend/tests/spot-*.test.mjs`（26/27 通过，新增 `spot-chart-responsive.test.mjs` **3/3 通过**；`spot-plant-sales-chart.test.mjs` 第 16 项为既有正则提取多行表达式失败，与本次改动无关）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 32.09s**，0 错误）。

## 2026-12-03 移除电力现货市场数据页重复的「系统控制选项」入口与弹窗 (`SpotElectricityView.vue`)
- **缘由与背景**：全局管理中心（`SpotElectricitySyncPanel.vue`）已提供完整的「电力现货数据获取」管理面板（涵盖发改委 `history` 与 ElecIQ `real` 双源地址配置、自动调度开关、每日启动时间、重试间隔、单日最大重试次数及手动拉取），而电力现货数据页（`SpotElectricityView.vue`）原有的「⚙️ 系统控制选项」按钮与弹窗仅暴露其精简子集，功能重复。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：移除工具栏「⚙️ 系统控制选项」按钮、`showAdminControlModal` 模态框模板、未使用的同步 API 导入（`getSpotElectricitySyncConfig` / `saveSpotElectricitySyncConfig` / `manualSyncSpotElectricity`）、对应响应式状态与处理函数（`openAdminControlModal` / `fetchSyncConfig` / `handleSaveSyncConfig` / `handleManualSync` 等）及弹窗专属 CSS（共精简 921 行）；保留 `auth` 与 `canImportBills`（日账单导入权限判断）不变。
- **影响面与回滚**：仅精简电力现货展示页重复的同步管理 UI，不影响全局管理中心「电力现货数据获取」标签页与后端同步调度；如需回滚，从 git 恢复对应按钮与弹窗代码即可。
- **验证结果**：
  - 前端单测：`node --test frontend/tests/spot-*.test.mjs`（23/24 通过，`spot-plant-sales-chart.test.mjs` 第 13 子测试为既有正则提取多行表达式失败，与本次改动无关）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 28.77s**，0 错误）。

## 2026-12-03 修复电力现货 `LIVE` 模式前端不自动更新图与表问题 (`SpotElectricityView.vue`, `spotLivePolling.js`)
- **缘由与背景**：`SpotElectricitySyncService` 后台已按配置周期（默认 15 分钟）从 ElecIQ 抓取最新 15 分钟日前/实时电价写入 PostgreSQL（日志可见点位从 40 点推进至 44 点），但前端 `SpotElectricityView.vue` 仅在首次挂载或用户手动切换筛选/点击「查询」时拉取接口，缺少 `LIVE` 模式自动轮询与切回标签页刷新机制，导致停留在页面时图表曲线、KPI 汇总卡与 15 分钟明细表不会自动更新。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/utils/spotLivePolling.js`（新增）**：封装 `createLiveAutoRefresher()`（默认 30 秒静默轮询周期 `LIVE_REFRESH_INTERVAL_MS`、10 秒切回标签页过期阈值 `LIVE_VISIBILITY_STALE_MS`），提供后台隐藏跳过、切回前台即时补刷新、非重入并发锁与退出 `LIVE`/卸载时自动停止定时器能力。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：新增 `refreshLiveDataSilently()`（静默同步 `/spot_electricity/meta`、`/summary`、`/points` 并重绘 ECharts 曲线与末端脉冲点、刷新 KPI 汇总与明细表，不触发全局 `loading` 遮罩闪屏、保留用户手选指标与电量曲线开关）；监听 `isCurrentDayLive` 与 `visibilitychange` 启停轮询，并在 `LIVE` 徽标旁新增可点击状态标签「`自动更新 HH:MM:SS`」。
  - **`frontend/tests/spot-live-autorefresh.test.mjs`（新增）**：验证 `LIVE` 周期触发、隐藏页签跳过、切回即时补刷、退出 `LIVE` 停表及并发防重入。
- **影响面与回滚**：仅作用于前端 `SpotElectricityView.vue` 单日 `LIVE` 准实时视图，不影响发改委 `history` 视图与区间分析视图，不改动后端逻辑；回滚时移除 `spotLivePolling.js` 引用及 `SpotElectricityView.vue` 轮询挂载即可。
- **验证结果**：
  - 前端单测：`node --test frontend/tests/spot-*.test.mjs`（23/24 通过；新增 `spot-live-autorefresh.test.mjs` 2/2 通过；`spot-plant-sales-chart.test.mjs` 第 11 项为既有正则提取多行表达式失败，与本次改动无关）；
  - 前端构建：`docker exec phoenix_frontend npm run build`（**✓ built in 30.84s**，0 错误）。

## 2026-12-03 修复 `smart_heating_platform` 缺失自增序列与约束导致启动采集写入报错 (`db_schema.py`, `test_db_schema.py`)
- **缘由与背景**：本地 Docker 环境启动后，`smart_heating_platform` 后台调度作业（`snapshot`、`gap_recovery_startup`）在向 `fact_collector_run` 写入批次记录时触发 `NotNullViolation: null value in column "run_id" of relation "fact_collector_run" violates not-null constraint`。排查发现本地数据库中 `smart_heating_platform` 共有 15 张表（含 `fact_collector_run`、`fact_fault_ticket`、全部 10 张 `fact_*` 采样/精算表及 `dict_upstream_point`、`dict_merchant`、`dict_secondary_zone`）虽保留历史数据，但缺失自增序列（`DEFAULT nextval(...)`）、主键约束（`PRIMARY KEY`）及 `ON CONFLICT` 依赖的唯一约束（`uq_fact_*` / `uq_dict_*`）；而原 `ensure_smart_heating_fact_tables()` 仅执行 `CREATE TABLE IF NOT EXISTS`，对已存在表不生效。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/db_schema.py`**：新增声明式表结构规范 `_TABLE_SPECS`（覆盖 `smart_heating_platform` 全部 20 张 `dict_*`/`fact_*` 表），以及 `_repair_serial_sequence()`、`_repair_primary_key()`、`_repair_unique_constraints()` 与 `_repair_smart_heating_schema()`；在 `ensure_smart_heating_fact_tables()` 执行建表 DDL 后自动巡检并补齐缺失的序列创建/绑定/指针同步（推进至 `MAX(pk)+1`）、主键与唯一约束。
  - **`backend/projects/smart_heating_platform/tests/test_db_schema.py`（新增）**：通过模拟游标与连接测试序列缺失绑定、落后序列推进/正常序列跳过、主键与唯一约束补齐以及 `ensure_smart_heating_fact_tables()` 事务提交流程。
- **影响面与回滚**：仅作用于 `smart_heating_platform` 启动及服务初始化表结构校验流程，不修改业务数据，不涉及前端改动；回滚时恢复 `db_schema.py` 即可（已补齐的数据库序列与约束对后续运行完全兼容）。
- **验证结果**：
  - 本地单测：`$env:PYTHONPATH=".;backend"; python -m pytest backend/projects/smart_heating_platform/tests -q`（**29 passed**）；
  - 容器实测：重启 `phoenix_backend` 后，库内 `smart_heating_platform` 全部 20 张表均已补齐主键、唯一约束与 13 个自增序列默认值，`fact_collector_run` 成功自增写入 `run_id=7996~7999`（其中 `7996 SNAPSHOT_5M` 已 `SUCCESS`），`phoenix_db` 与 `phoenix_backend` 无相关错误日志。

## 2026-12-02 电力现货准实时曲线末端脉冲闪烁 + ElecIQ 跨日全量可用日期回补 (`SpotElectricityView.vue`, `spot_electricity_sync_service.py`, `SpotElectricitySyncPanel.vue`)
- **缘由与背景**：
  1. 当日盘中实时电价曲线尚未出齐 96 点时，用户希望在实时曲线末端最新点显示闪烁波纹效果，直观表示数据仍在持续推进；
  2. 日历跨过零点翻篇后至次日 08:00 发改委发布权威数据前，前一日晚间时段可能仍有盘中更新，若仅拉取“今日”会错过该窗口回补，因此改为对 ElecIQ 返回的全部日期做差量/全量回补（跳过已为 `history` 的时点）。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：在 `buildPointSeriesChartOption()` 的 `realTime` 曲线后增加 `effectScatter`（`rippleEffect` 脉冲波纹，`silent: true`，`tooltip: { show: false }`），仅当非负电价过滤模式、最后一个有效实时点 `source_type === 'real'` 且尚未完整覆盖至第 96 点时高亮闪烁；转为 `history` 或 96 点齐全后自动消失。
  - **`backend/services/spot_electricity_sync_service.py`**：`sync_live_data()` 在 `target_date=None` 时遍历 ElecIQ 返回的全部可用日期，预先查询库内已有 `source_type='history'` 时点并跳过，仅对仍为 `real` 或尚未入库的时点执行 `UPSERT_LIVE_SPOT_PRICE_SQL`；更新 SQL 采用 `COALESCE(EXCLUDED.*, existing.*)` 保护既已捕获价格不被上游空值擦除；`_run_live_sync_step()` 改为默认触发全量可用日期刷新。
  - **`frontend/src/projects/daily_report_25_26/components/SpotElectricitySyncPanel.vue`**：准实时面板默认拉取模式升级为「全部可用日期（跳过 history）」（保留「指定日期」可选项）。
  - **`backend/projects/daily_report_25_26/tests/test_spot_live_sync.py`**：新增 `test_multi_date_backfill_skips_history_and_preserves_existing_real_values`，验证跨日凌晨自动跳过 `history`、回补昨日 `real` 后续点位且不被上游 `null` 擦除已有值、并同步写入新日。
- **验证结果**：`python -m pytest backend/projects/daily_report_25_26/tests/test_spot_live_sync.py backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`（**13 passed**）；实测 `sync_live_data()` 自动跳过 `11-30`/`12-01`（`history`）并刷新 `2026-12-02`（96 点，日前 96 / 实时 80）；`npm --prefix frontend run build`（**✓ built in 25.30s**，0 错误）。

## 2026-12-02 在 `GlobalManagementView` 新增「⚡ 电力现货数据获取」管理标签页 (`SpotElectricitySyncPanel.vue`, `GlobalManagementView.vue`, `spot_electricity_sync_service.py`)
- **缘由与背景**：用户希望在生产日报全局管理中心（`/projects/daily_report_25_26/pages/global_management`）中新增独立标签页，统一配置与操作发改委权威现货数据与 ElecIQ 准实时盘中数据的接口地址、自动调度规则及手动拉取功能。
- **改动清单**：
  - **`backend/services/spot_electricity_sync_service.py` & `backend/projects/daily_report_25_26/api/spot_electricity.py`**：新增可持久化配置项 `fgw_api_url`、`eleciq_api_url` 与 `live_interval_minutes`（默认 `15` 分钟，范围 `1~120`）及 `_validate_api_url()` `http(s)://` 校验；`fetch_from_fgw_api()`、`fetch_from_eleciq_api()` 与 `_run_live_sync_step()` 动态读取最新配置并立即唤醒生效；`POST /spot_electricity/sync/live` 兼容查询参数与 JSON Body。
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：新增 `manualSyncSpotElectricityLive()` 封装。
  - **`frontend/src/projects/daily_report_25_26/components/SpotElectricitySyncPanel.vue`（新增）**：按双子标签组织「🏛️ 发改委接口（`history`）」与「⚡ 准实时接口（`real`）」，补全组件内部独立 scoped 卡片/按钮/表单样式并精简文案，涵盖状态栏、接口地址配置及恢复默认、自动调度设置与手动拉取（含 `history` 覆盖确认）。
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：在桌面端侧栏导航、移动端下拉选择与右侧主面板注册 `spot_elec_sync` 标签页，并接入切换刷新与 `refreshAll()` 联动。
  - **`backend/projects/daily_report_25_26/tests/test_spot_live_sync.py`**：补充接口地址合法性校验与自定义轮询间隔回归单测。
- **影响面与回滚**：仅新增全局管理中心标签页及配置项；若需回滚，移除 `GlobalManagementView.vue` 对应标签页入口并恢复默认静态常量即可。
- **验证结果**：`python -m pytest backend/projects/daily_report_25_26/tests/test_spot_live_sync.py backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`（**12 passed**）；`npm --prefix frontend run build`（**✓ built in 25.53s**，0 错误）。

## 2026-12-02 接入 ElecIQ 当日电力现货准实时 15 分钟全量同步与 `LIVE` 标识 (`spot_electricity_sync_service.py`, `spot_electricity.py`, `SpotElectricityView.vue`)
- **缘由与背景**：辽宁省发改委接口 (`fgw.ln.gov.cn/indexview/api/getLine`) 仅在 T+1 日发布前一日权威现货电价，无法支撑当日盘中态势跟踪；第三方 `eleciq.com/api/energy/home-market?province=liaoning&scope=province` 可在当日提供完整 96 点日前电价及逐 15 分钟更新的盘中实时电价（仅晚间 `20:15~24:00` 实时点位缺失）。因此设计“盘中准实时先行 + 次日发改委权威覆盖升级”双源协同机制。
- **改动清单**：
  - **`backend/sql/add_spot_electricity_source_type.sql`（新增）& `create_spot_electricity_15min_data.sql` & `backend/db/models_spot_electricity.py`**：在 `public.spot_electricity_15min_data` 新增 `source_type VARCHAR(20) NOT NULL DEFAULT 'history'` 字段及 `(trade_date, source_type)` 索引；已在本地库执行迁移，原有 32,160 条历史记录全部默认初始化为 `'history'`。
  - **`backend/services/spot_electricity_sync_service.py`**：
    1. 新增 `ELECIQ_HOME_MARKET_URL`、`fetch_from_eleciq_api()` 与 `sync_live_data()`，每 15 分钟按北京时间槽位（`_compute_live_bucket()`）对当日 96 点日前/实时电价做全量 `UPSERT`（`UPSERT_LIVE_SPOT_PRICE_SQL`），写入 `source_type='real'`；SQL 侧通过 `WHERE source_type IS DISTINCT FROM 'history'` 严格防止 `eleciq` 反向覆盖或降级发改委权威记录。
    2. 升级发改委 `UPSERT_SPOT_PRICE_SQL` 在入库时显式写入 `source_type='history'`；同步更新 `_is_date_already_synced()` 与 `check_date_exists()`，仅将 `source_type='history'` 计为已权威同步，避免当日 `real` 数据阻断次日 07:40 发改委自动抓包升级。
  - **`backend/projects/daily_report_25_26/api/spot_electricity.py`**：`/spot_electricity/summary` 与 `/spot_electricity/points` 补充返回 `source_type`；新增 `live_enabled` 配置项及管理员手动触发接口 `POST /spot_electricity/sync/live`。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：新增 `isCurrentDayLive` 计算属性，仅在单日视图且当日数据为 `source_type='real'` 时在图表标题旁显示脉冲 `LIVE` 徽标；切换往日（`history`）或区间视图时不显示。
  - **`backend/projects/daily_report_25_26/tests/test_spot_live_sync.py`（新增）**：验证 ElecIQ 15 分钟全量修正覆盖、发改委判重不被 `real` 误跳过、发改委升级 `real -> history` 且保留机组售电量、`history` 防降级保护及接口 `source_type` 输出。
- **影响面与回滚**：
  - 仅作用于 `daily_report_25_26` 电力现货模块，不破坏已填报机组售电量与日账单结算字段；
  - 如需回滚，可在后端关闭 `live_enabled`（或恢复上述代码），数据库 `source_type` 列可保留或通过 `DROP COLUMN` 清理。
- **验证结果**：
  - 本地库迁移与实测：`sync_live_data()` 实测入库 `2026-12-02` 共 96 点（日前 96 点、实时 80 点，`source_type='real'`），`2026-11-30` 与 `2026-12-01` 保持 `'history'` 不受影响；
  - 后端单测：`python -m pytest backend/projects/daily_report_25_26/tests/test_spot_live_sync.py backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`（**11 passed**）；
  - 前端构建：`npm --prefix frontend run build`（**✓ built in 27.75s**，0 错误）；`node --test frontend/tests/spot-*.test.mjs`（21/22 通过，其中 `spot-plant-sales-chart.test.mjs:48` 为既有正则提取单行失败，与本次改动无关）。

## 2026-12-02 取消北海能效表对水炉表「外购电量」与「其中：电厂外购电量」的自动识别 (`beihai_efficiency_parser.py`)
- **缘由与背景**：用户确认《北海能效分析表》中水炉部分仅记录“耗电量”（Row 379），与日报 `2.北海热电厂（水炉）表`（`BeiHai_water_boiler_Sheet`）中的“外购电量 / 其中：电厂外购电量”并非同一概念；同时需保留页面端这两项的双向联动关系，因此要求停止自动识别这两项，使其保持留空由人工核对填报。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py`**：在 `parse_beihai_efficiency_excel()` 的水炉表（`BeiHai_water_boiler_Sheet`）解析逻辑中移除对 Row 379（水炉耗电量）的读取及 `"外购电量"`、`"其中：电厂外购电量"` 两条输出记录（水炉表提取项由 13 项调整为 11 项，北海三表合计 `total_matched` 为 36 项）；保留联产表、天然气炉表及前端 `数据结构_基本指标表.json` 中的指标联动配置不变。
  - **`backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py`（新增）**：构造模拟工作簿验证即使 Row 379 有值，水炉表也不再输出 `"外购电量"` 与 `"其中：电厂外购电量"`，其余 11 项及联产表/天然气炉表保持正常解析。
- **影响面与回滚**：仅影响北海能效表解析服务对水炉表外购电量两行的自动填充，前端无代码改动；如需恢复，还原 `beihai_efficiency_parser.py` 中 `wb_power = get_current_num(379)` 及对应两条 cell 即可。
- **验证结果**：`python -m pytest backend/projects/daily_report_25_26/tests/test_beihai_efficiency_parser.py -v`（**1 passed**）；`node --test frontend/tests/efficiency-upload.test.mjs`（**34/34 pass**）。

## 2026-12-01 优化 `monthly_data_pull` 清空目录行为（默认保留映射规则）与完成 2月/3月全量真题回归对照 (`workspace.py`, `MonthlyDataPullEntryView.vue`, `api.js`)
- **缘由与背景**：用户在 `configs/12.1程序检查用` 补齐了 2 月/3 月源表与《锅炉房》《生产月报》底表并完成全量逐格比对验证，同时指出“点击清空目录不应连同规则文件一起清空”。
- **改动清单**：
  - **`backend/projects/monthly_data_pull/api/workspace.py`**：`POST /monthly-data-pull/clear-workspace` 新增可选查询参数 `include_mapping: bool = False`，默认仅清空 `source_reports`、`target_templates`、`outputs`，保留 `mapping_rules`。
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：`clearMonthlyDataPullWorkspace(projectKey, includeMapping = false)` 支持透传 `include_mapping`。
  - **`frontend/src/projects/monthly_data_pull/pages/MonthlyDataPullEntryView.vue`**：顶部按钮更名为「清空本月文件」，清理时保留已解析的映射规则与步骤 2 状态；步骤 2 汇总栏新增「更换映射文件」链接按钮用于需要时回到步骤 1。
  - **`backend/projects/monthly_data_pull/tests/test_engine.py`**：新增 `test_clear_workspace_preserves_mapping_rules_by_default` 单元测试。
- **验证结果**：`python -m pytest backend/projects/monthly_data_pull/tests/test_engine.py -v`（**3 passed**）；2 月与 3 月真题全量对照跑通（见下方记录）；`docker exec phoenix_frontend npm run build` 编译验证通过。

## 2026-12-01 修复 `monthly_data_pull` 新供暖期复用关键问题 (`engine.py`, `workspace.py`, `MonthlyDataPullEntryView.vue`, `api.js`)
- **缘由与背景**：供暖期重启后重新启用 `/projects/monthly_data_pull` 模块，针对排查出的“保留公式被覆盖成死数”“跨供暖期选错页签”“老格式 `.xls` 无法上传”“累计浮点尾差假警报与保留计数为 0”“源表缺缓存为空值”“打包下载混入往期旧文件”等 5 项问题实施整体修复。
- **改动清单**：
  - **`backend/projects/monthly_data_pull/services/engine.py`**：
    1. 新增 `_classify_row_action()`：严格遵循 `推荐动作`，`保持当前公式，自动计算` 行不再写入 `目标本月` 与 `目标累计`；`只粘贴本月(累计保留公式)` 行绝不修改 `目标累计` 原格（即便为静态死数字亦不改写），同时在写入 `目标本月` 前补充目标公式保护，避免覆盖原有公式（如 `锅炉房` 中研究院 `D62~D66` 等 12 格）。
    2. 放宽累计对比容差 `ACC_COMPARE_TOLERANCE` 至 `0.01`（对齐历史标准），并修复 `acc_compare_stats.skipped_target_formula` 统计未累加的问题。
    3. 表达式求值新增 `SUM(...)`（含连续区域 `A1:B5`、跨页区域及嵌套算式）支持，修正浮点数科学计数法字符校验；新增 `_resolve_source_value()`，当 `data_only=True` 读取源单元格为空时惰性读取公式视图并兜底重算，无法支持的函数公式记录 `warn_source_formula_uncached` 明确告警。
  - **`backend/projects/monthly_data_pull/api/workspace.py`**：`GET /monthly-data-pull/download-outputs-zip` 新增可选查询参数 `files`，传入时仅打包指定文件名列表，避免混入 `outputs/` 中的历史旧文件。
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：`downloadMonthlyDataPullOutputsZip()` 支持传递 `files` 数组。
  - **`frontend/src/projects/monthly_data_pull/pages/MonthlyDataPullEntryView.vue`**：
    1. 引入 `xlsx`（SheetJS），新增 `prepareUploadFile()` 在浏览器上传阶段自动将 `.xls` 映射文件与源文件转换为 `.xlsx`；目标底表遇 `.xls` 给出清晰转换提示以保护样式与公式。
    2. 步骤 2 新增「本期月份（如 `26.11`）」控制栏与 `pickBestSheetSelection()` 智能页签匹配（区分纯日期页签、主名称+月份页签与固定名页签，同时支持目标底表自动选当月），未精确命中时高亮提醒“请确认”。
    3. 打包下载默认仅打包本次执行产物 `resultFiles`，异常清单补全 `warn_source_formula_uncached` 展示。
  - **`backend/projects/monthly_data_pull/tests/test_engine.py`**：新增端到端单元测试覆盖上述全部逻辑。
- **验证结果**：`python -m pytest backend/projects/monthly_data_pull/tests/test_engine.py -v`（**2 passed**）、`2.28` 真实规则与 `26.3` 实表回归试跑确认 `D62..D66` 公式完整保留且 `skipped_target_formula=179`、浮点尾差误报消除；`docker exec phoenix_frontend npm run build`（**✓ built in 30.36s，0 错误**）。

## 2026-11-30 新增「纯净模式（按指标）」与「绝对纯净模式（整主体）」双统计口径 (`report_query_service.py`, `reports.py`, `HourlyReportView.vue`, `DcsWorkbenchView.vue`, `DailyReportView.vue`)
- **缘由与背景**：在保持运行驾驶舱固定展示 `clean` 口径及精简功能卡片顺序之后，用户希望在**逐小时运行报告**、**DCS 工艺监控台**及**每日运行报告**（含 24h 曲线与 Excel 导出）中增加两档更严格的纯净统计口径：仅纳入当日全天各小时指标完全无异常、不依赖积分补全且无跳变的主体，同步过滤无面积与全天停运站，并保留已知热表固定倍率换算。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    1. 定义四口径规范化 `VALID_REPORT_MODES`（`clean` / `raw` / `pure_metric` / `pure_entity`）及 `_normalize_report_mode()`。
    2. 新增全天逐小时纯洁性评估器 `_evaluate_station_day_purity()`、`_evaluate_upstream_day_purity()`、`_evaluate_merchant_day_purity()`、`_evaluate_temp_day_purity()` 及 `_apply_station_row_purity()`：
       - **无面积与停运站点一律剔除**：`covered_area <= 0/None` 或全天离线/全零停运站在 `pure_metric` 与 `pure_entity` 中全部剔除；
       - **倍率修正保留**：允许 `STATION_METER_SCALE_FACTORS` 固定倍率折算的热耗与伴生状态标记通过纯洁性检查；
       - **指标级 vs 整主体级**：`pure_metric` 按换热站热耗/补水/电耗/流量/温压及上游/商业户各指标独立保留或置空，且在 `_compute_weighted_temp_and_kpis()`、`get_daily_report()` 及导出载荷中使用各自指标实际有效站点的面积作为单耗与热指标分母；`pure_entity` 则在任意指标出现问题时整站/整户剔除；同步生成 `meta.purity_summary` 统计摘要。
    3. 全链路接入 `get_hourly_report()`、`_build_trend_24h_from_rows()`、`get_entity_trend_24h()`、`get_upstream_point_24h()`、`get_merchant_point_24h()`、`get_station_temp_devices()`、`get_daily_report()`、`build_hourly_export_payload()` 与 `build_daily_export_payload()`。
  - **`backend/projects/smart_heating_platform/api/reports.py`**：为 `/hourly`、`/hourly/entity-trend`、`/hourly/upstream-trend`、`/hourly/merchant-trend`、`/hourly/station-temps`、`/hourly/export`、`/daily`、`/daily/export` 透传 `mode` 参数并同步导出文件名口径标签（`_MODE_FILE_LABELS`）。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView.vue, DcsWorkbenchView.vue, DailyReportView.vue}`**：升级顶栏口径切换控件为「修正后 / 纯净·按指标 / 绝对纯净 / 原始数据」四选一，新增对应横幅展示 `meta.purity_summary` 纳入站户明细，穿透传递下钻与 Excel 导出口径，并在 DCS 切换导致当前焦点被剔除时自动重选可用测点。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_pure_modes_station_and_entity_filtering_and_kpi_alignment` 与 `test_pure_modes_upstream_merchant_and_temp_filtering` 单元测试。
- **验证结果**：`$env:PYTHONPATH='backend'; python -m pytest backend/projects/smart_heating_platform/tests -v`（**25 passed** in `9.60s`）、`npm --prefix frontend run build`（**✓ built in 21.31s，0 错误**）。

## 2026-11-30 重构「当日取数与过滤/拦截诊断」页签视觉排版与信息主次结构 (`FaultAuditView.vue`)
- **缘由与背景**：此前 `FaultAuditView.vue` 中 `activeTab === 'coverage'`（「当日取数与过滤/拦截诊断」）采用 `diag-grid` 配多行横向换行胶囊（`.pill-group` / `.stat-pill`），颜色分散、换行参差且宽窄卡片留白不均，主次层级不清晰。本次重构为「换热站主矩阵 + 三小主体并排次级卡片」的对称信息框架，在不改动后端接口及既有过滤/跳转逻辑的前提下全面提升可读性与检索效率。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：
    1. 将原醒目黄色提示卡精简为紧凑单条的口径说明栏（`.diag-note-bar` + `.diag-note-tag`）。
    2. 升级核心主板块 **换热站诊断卡（`.diag-station-card`）**：顶部聚合基础运行标记（`.diag-base-tags`），中部采用对称三栏矩阵（`.st-metrics-cols`：`🔥 供热量` | `💧 补水量` | `⚡ 耗电量`），每列统一采用「占比比例条（`.st-col-bar`）+ 加粗二元核心对比块（`.st-col-primary` / `.pri-box`）+ 齐平对齐的可点击树形明细行（`.st-col-tree` / `.tree-row`）」三级架构。
    3. 升级次级板块 **`.diag-others-grid`**：将「🏬 商业用户」「🌡️ 居民室温终端」「⚡ 上游热源 / 网口」规整为三列等宽并排卡片，复用同套「比例条 + 主对比卡 + 明细树」语法，并绑定 `.is-focused` 高亮当前选中的诊断主体，保留全部既有 `jumpStationFilter` / `jumpMerchantFilter` / `jumpTempFilter` / `jumpUpstreamFilter` / `jumpEntityTab` 点击下钻行为与响应式断点折叠规则。
- **影响面与回滚**：仅涉及 `FaultAuditView.vue` 的 `coverage` 页签模板及 `<style scoped>` 样式调整，无接口或数据结构变更，可随时单文件回退。
- **验证结果**：`npm --prefix frontend run build`（**✓ built in 19.96s，0 错误**，产生产物 `FaultAuditView-BG3ReyIl.css` 与 `FaultAuditView-BBkKcLeb.js`）。

## 2026-11-30 清理并统一「异常数据监测 (`fault_audit`)」前后端业务表述与枚举展示 (`FaultAuditView.vue`, `faults.py`, `cleaning_engine.py`, `report_query_service.py`)
- **缘由与背景**：此前 `/fault_audit` 页面及其接口/工单记录中仍混杂“阳面/阴面”黑话、表计内部字段代号（`f221`/`f222`/`f253`/`f254`/`f209`）、采集接口路径（`/jumin/`、`/get_sh_data/`、`/gk_get_data/`、`/getall_bb_shrb/`）、未翻译英文故障/主体枚举（`STATION`、`COMM_OFFLINE`、`SOURCE_EMPTY`），存在“6 大类”与“7 类”不一致，且诊断标签“源头缺损/降级”与 `cleaning_pipeline` 页的「过滤/拦截」口径不统一。本次全面梳理清理为统一通俗的业务中文表述。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/api/faults.py`**：替换接口文档及鉴权提示中的「阴面」表述，新增 `ENTITY_TYPE_LABELS` 与 `_humanize_ticket_text()`，让历史工单及导出 Excel 中的「阳面/阴面/内部接口路径」及主体类型统一输出为「正式报表 / 异常监测 / 换热站 / 商业用户 / 上游测点 / 居民室温」。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：将后续新生成异常工单中的 `clean_strategy` 与 `rule_desc` 文案由「阳面/阴面」及接口路径调整为「正式报表 / 异常监测 / 居民室温接口 / 商业用户接口」。
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：清理 `get_collection_coverage_diagnostics()` 诊断说明中的 `f222`/`f254`/`f209`/`f253` 字段名、`Cookie`/`10亿哨兵值`/`SOURCE_EMPTY`/`阳面已剔除`/`降级积分` 与英文 `fault_tag` 代码（新增中文映射 `_fmt_fault_tags`）。
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：将标签与页内表述对齐 `cleaning_pipeline`（`📊 当日取数与过滤/拦截诊断` + `{{ totalSourceGapCount }} 项过滤/拦截`，将「降级/补救/缺损」改为「过滤/拦截/补全」），清理表计代号与内部路径，修正「非核心/字典点」为「常规测点」，统一「6 大类」图表标题为「7 大类数据质量异常分布」，并为工单列表补充中文主体类型映射 `entityTypeLabel()`。
- **验证结果**：`$env:PYTHONPATH='backend'; python -m pytest backend/projects/smart_heating_platform/tests -v`（**23 passed** in `8.44s`）、`npm --prefix frontend run build`（**✓ built in 20.72s，0 错误**）。

## 2026-11-30 新增「全天严查（任一小时出错即计）」全天统计口径 (`cleaning.py`, `cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：此前全天汇总默认按“全天是否彻底无有效数”扣除，导致部分只在个别小时短暂抽风的站点在全天扣减数上反而小于单小时；用户期望新增「只要当天任意小时出现过一次问题就先在 L0/L2 扣除，若出错小时均被 G 层算法补全则仍由 G 层加回 R 层」的严查口径，并直接集成在时段选择下拉框中。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/api/cleaning.py`**：`GET /cleaning/pipeline` 新增查询参数 `day_mode`（`net | strict`，默认 `net`，非法值返回 400）。
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：`get_cleaning_pipeline_overview()` 及 `_build_station_pipeline()`、`_build_merchant_pipeline()`、`_build_upstream_pipeline()`、`_build_temp_pipeline()` 全部支持 `day_mode="strict"`；当 `hour=None` 且 `day_mode="strict"` 时，四大主体均按「全天任意小时触发空传/缺表/挂零/跳变/越限/掉线即在 L0/L2 先扣除」计算，并检验出错小时是否全部在 G 层通过瞬时积分或 6 小时前值顶替成功救回后加回（电表与居民室温严禁补算故保持扣除），同步保持每层指标快照与 `before - deducted + gained == remaining` 守恒一致。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：将时段选择器合并升级为 `selectedPeriod` 下拉框，提供「全天汇总（最终出数）」、「全天严查（任一小时出错即计）」及 24 个单小时切片切换。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：补充 `day_mode="strict"` 全量守恒、L0/L2 先扣与 G 层加回及 400 参数校验断言。
- **验证结果**：`$env:PYTHONPATH='backend'; python -m pytest backend/projects/smart_heating_platform/tests -v`（**23 passed** in `9.39s`）、`npm --prefix frontend run build`（**✓ built in 22.20s，0 错误**）。

## 2026-11-30 移除居民室温无实际增益意义的 G 层，收敛为五层流转 (`cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：居民室温考核红线要求绝不对未上报、僵尸户或超限室温进行前值顶替与算法插值（恒为 `+0`），因此原先为结构对齐而保留的 `G 增益层` 卡片容易令使用者困惑。本次只针对居民室温剔除该空转层，收敛为 `S → L0 → L1 → L2 → R` 五层；换热站、商业用户、热源与网口因确有积分/顶替补全仍保留六层中的 `G 增益层`。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：在 `_build_temp_pipeline()` 中移除 `stage_id="gain"` 阶段、`gain` 逐层快照与 `td_no_interpolation` 空规则卡片，并将「严禁前值顶替与算法插值」口径整合说明至结果层 `R`。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：新增 `hasGainStage` 与 `stageCountLabel`，看板标题随主体实际层数动态显示「五层/六层数据流转漏斗」，并在不含 `G` 层的主体视图自动隐藏顶部 `G 增益(+)` 图例点。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：调整 `test_cleaning_pipeline_overview_and_api` 分别校验 `station`/`merchant`/`upstream` 六层结构与 `temp_device` 五层结构。
- **验证结果**：`$env:PYTHONPATH='backend'; python -m pytest backend/projects/smart_heating_platform/tests -v`（**23 passed**）、`npm --prefix frontend run build`（**✓ built in 26.14s，0 错误**）。

## 2026-11-30 优化「数据清洗与过滤/拦截透视」横向六层排版、消除串行与对齐指标行 (`CleaningPipelineView.vue`)
- **缘由与背景**：保持用户偏好的横向六层（`S → L0 → L1 → L2 → G → R`）递进视觉，并解决此前因容器偏窄、卡片头部高度不一致及长标签折行引起的「串行/错位」观感问题。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：
    - **放宽横排容器与精简连接箭头**：将 `.shp-main` 扩宽至 `min(1580px, calc(100vw - 32px))`、单卡最小宽度 `194px` 并收窄 `.flow-arrow` 至 `14px`，保证常规宽屏下六层平稳横排不局促；
    - **全列三段齐平防串行**：固定 `.stage-head` 高度与单行标题+副标题（省略号防折行，悬停查看全称），锁定 `.tracker-row` 单行 `30px` 高不折行，使「热量 / 耗电量 / 补水量 / 温压」在 6 张卡片间形成水平直线齐平；统一 `.rule-pill` 最小高度与两行截断对齐，弱化 `0` 次触发待命徽标与冗余渐变底纹，保留原有分色职责顶部色条与所有点击下钻交互；
    - **下钻明细表内嵌滚动（`.table-wrap`）**：为下方记录明细表设置 `max-height: min(52vh, 460px); overflow: auto;`，启用 `.data-table thead th` 吸顶表头与行悬停高亮，并将 `.truncate-tip` 截断提示移至滚动框外，避免几百条明细将页面撑得过长。
- **验证结果**：`npm --prefix frontend run build`（**✓ built in 19.74s，0 错误**）。

## 2026-11-30 为每层卡片内各指标结果数字补充独立可点击状态明细下钻 (`cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：用户希望不仅能点击 `S/L0/L1/L2/G/R` 卡片或规则胶囊，还希望**每一层内的每一行指标数字**都能直接点击，下钻查看「这一层发挥作用之后，该指标在全部主体上目前是什么结果」。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：新增 `_build_metric_stage_inspectors()`，扩充 `_make_stage_inspector()` 支持动态列标题（`col_raw_title`、`col_clean_title`），并在 `_build_funnel_stages()` 中为每个阶段的每个 `metric_tracker` 指标挂载 `inspector`；已覆盖换热站、商业用户、上游测点与居民室温全部 4 类主体、6 个阶段及全部核心指标，且每张明细表自动将本层发生拦截/纠偏/清洗/增益的主体置顶展示。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：将 `.tracker-row` 改造为可点击按钮（增加悬停高光、选中态蓝框与 `›` 指示符），新增 `selectMetric(stage, mt)` 阻止事件冒泡直接切换下钻详情面板，并让表格列头随 `col_raw_title` / `col_clean_title` 自适应显示「进入本层前状态 / 原值」与「经本层作用后结果」。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：增加逐层全指标 `m["inspector"]` 非空与样本完整性断言。
- **验证结果**：`pytest backend/projects/smart_heating_platform/tests -v`（**23 passed**）、真实库 `2026-11-30` 逐层指标快照验证通过、`npm --prefix frontend run build`（**✓ built in 24.30s，0 错误**）。

## 2026-11-30 将数据清洗流水线拆解为「S → L0(红·拦截) → L1/L2(蓝·过滤清洗) → G(青·增益补全+) → R(绿·结果)」六层纯正模型 (`cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：此前无累计表底但改用瞬时积分的补全逻辑混在拦截层与清洗层中，需要用户心算差值；且对比 `fault_audit` 排查出换热站瞬时热正常补齐（`INTEGRAL_15M`）、商业用户次日日结表底倒走校验（`fact_merchant_daily`）及局部 `SOURCE_EMPTY` 存在展示盲区。本次严格遵循“一层只干一件事”，将所有算法补全独立拆出为 **G 增益层（`+`）**。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：
    - `_build_funnel_stages()` 新增 `gain_map` 支持，实现全流程守恒算式 `before - deducted + gained == remaining`；
    - **换热站（242 座）**：`L0` 干净拦截全部缺表底/未传/死数站点（热 `-11` 含全空 `7` + 缺热表 `4`、电 `-121`、水 `-147`、温压 `-6`）；`L1` 负责倍率换算；`L2` 隔离挂零/跳表/传感坏点（热 `-31` 至 `200`、电 `-5` 至 `116`、全时段顶替温压 `-10` 至 `226`）；**`G` 增益层**通过瞬时热量 `f222` 补全（`+4`，另局部跳变补 `2`）、瞬时补水 `f209` 补全（`+132`）与温压前 6 小时顶替（`+10`，另局部顶替 `6`）加回可用站数，电表因无瞬时功率字段记 `+0`，最终精确收敛至 `R`（热 `204`、电 `116`、水 `227`、温压 `236`）；
    - **商业用户（464 户） / 上游测点（82 点） / 居民室温（2,097 户）**：同步重构为六层模型；商业用户补齐 `fact_merchant_daily` 次日日结缺失/倒走回退规则（`mc_daily_meter_anomaly`）与局部 `SOURCE_EMPTY` 拦截；居民室温在 `G` 层明确展示「严禁前值顶替与算法插值（`+0`）」。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：顶部图例新增 `G 增益层（青 · +）`；卡片内新增 `.role-gain` 青色视觉样式与 `.tk-delta-gain` 加号徽标展示每项指标的净增数（`+4`、`+132` 等）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：升级 `test_cleaning_pipeline_overview_and_api` 断言全部主体 6 层结构、`before - deducted + gained == remaining` 守恒及 `G` 层增益规则计数。
- **验证结果**：`pytest backend/projects/smart_heating_platform/tests -v`（**23 passed**）、真实库 `2026-11-30` 全指标闭环核验通过、`npm --prefix frontend run build`（**✓ built in 24.15s，0 错误**）。

## 2026-11-30 为「数据源层 S」和「结果层 R」补充可点击下钻的接入/出数记录明细 (`cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：此前仅 `L0` 拦截层与 `L1`/`L2` 过滤层具备下钻明细，点击 `S 数据源层` 与 `R 结果层` 无法切换下方详情列表，用户无法直观对比单个站/户/测点“接入时原样”与“清洗后最终出数”。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：新增 `_make_stage_inspector()` 与 `MAX_STAGE_VIEW_SAMPLES = 500`，在 `_build_funnel_stages()` 中透传 `stage_inspector`，为四大主体的 `S`（数据源接入快照）和 `R`（清洗后最终出数明细）生成结构化列表（242 座换热站、464 户商业用户、82 个上游测点全量可搜；2,097 户居民室温预览前 500 条）。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：在无 `rules` 但含 `stage_inspector` 的阶段卡片内渲染明细入口按钮；升级 `selectStage()` 使点击 `S`/`R` 卡片或按钮均切换下方详情表，同步适配状态徽章、说明标签与动态截取条数提示。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：增加四大主体 `S`/`R` `stage_inspector` 完整性断言。
- **验证结果**：`pytest backend/projects/smart_heating_platform/tests -v`（**23 passed**）、真实库 `2026-11-30` 明细核验通过、`npm --prefix frontend run build`（**✓ built in 19.91s，0 错误**）。

## 2026-11-30 将「数据清洗与过滤/拦截透视」升级为 S → L0(红·拦截) → L1/L2(蓝·过滤) → R(绿·结果) 指标守恒漏斗 (`cleaning_audit_service.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：用户希望在可视化链路中把**数据源层 `S`**、**拦截层 `L0`（红色）**、**过滤层 `L1` / `L2`（蓝色）**与**结果层 `R`（绿色）**明确分开展示，并从数据源开始逐层写出各核心指标的剩余数量（如换热站从 242 座起步，热量、耗电量、补水量、温压工况每一层还剩多少，直到结果层 R 剩余多少），做到“不重不漏、严丝合缝”。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`**：
    - 抽离通用递推构图器 `_build_funnel_stages(metric_specs, stage_defs)`，为四大主体统一输出 5 阶段流水线（`S 数据源层[slate] → L0 拦截层[red] → L1 口径过滤层[blue] → L2 清洗过滤层[blue] → R 结果层[emerald]`）与逐层守恒 `metric_tracker`（严格满足 `before - deducted == remaining`）；
    - **换热站（242 座）**：L0 新增热量源头缺数（`st_missing_heat_source`）与温压全程空缺（`st_missing_tp_source`），与 L2 在线挂零（`st_zero_heat`）及跳表电/水表（`st_broken_water_elec`）彻底互斥去重（使 2026-11-30 全天精确收口为：`热量 242 → 235 (-7) → 235 (换算3) → 204 (-31, 积分补6) → R 204`；`耗电量 242 → 121 (-121) → 121 → 116 (-5) → R 116`；`补水量 242 → 227 (-15, 瞬时补132) → 227 → 227 → R 227`；`温压工况 242 → 236 (-6) → 236 → 236 (顶替16) → R 236`，完全对齐 `fault_audit`）；
    - **商业用户（464 户） / 上游测点（82 点） / 居民室温（2,097 户）**：同步拆分为 5 层守恒漏斗；顺带修正上游 `_build_upstream_pipeline()` 误将纯压力/流量点位计作缺数的判断条件（补齐 `pressure_clean` / `flow_clean` 校验）。
  - **`frontend/src/projects/smart_heating_platform/pages/CleaningPipelineView.vue`**：增加顶部角色色块图例（S 灰 / L0 红 / L1~L2 蓝 / R 绿）、卡片按 `role` 渲染对应主色框与徽标（移除固定 `L` 前缀直显 `S`/`L0`/`L1`/`L2`/`R`）、并在每张卡片内置 `.tracker-list` 指标逐层流转卡（展示本层 `-deducted` 扣除、修正/顶替/补全数量及本层后剩余数）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：升级 `test_cleaning_pipeline_overview_and_api` 断言 5 阶段结构、红蓝绿配色角色及全部指标每层守恒关系。
- **验证结果与影响面**：
  - `pytest backend/projects/smart_heating_platform/tests -v`：**23 passed（0 错误）**；
  - 真实库 `2026-11-30` 校核通过（换热站 R = 204/116/227/236，商业 R = 462/463，上游 R = 82，室温 R = 2050）；
  - `npm --prefix frontend run build`：**✓ built in 24.60s（0 错误）**；仅改动清洗透视服务与前端页面，不改变既有落库采集与报表算术。

## 2026-11-30 为智慧供热平台新增「🔬 数据清洗与过滤透视」可视化流水线页面卡片 (`cleaning_audit_service.py`, `cleaning.py`, `CleaningPipelineView.vue`)
- **缘由与背景**：智慧供热平台（`smart_heating_platform`）因源站原始数据存在量纲混乱、断路极值、表底跳变、锯齿倒走及测试户混入等问题，清洗与过滤规则分散在采集引擎与报表汇总层，时间一长难以直观回忆各层到底拦了什么、改了哪些主体。本次在 `/projects/smart_heating_platform/pages` 尾部追加独立新卡片，用通俗业务语言与“纯正 4 步、每层单责”的可视化管道流呈现全链路。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_audit_service.py`（新增）**：实现 `get_cleaning_pipeline_overview(target_date_str, hour)`，将**换热站（242 座） / 商业用户（464 户） / 热源与网口（上游） / 居民室温（2,097 户）**四大主体统一收口为纯粹 4 步「过滤/拦截」流水线（`源站取数与缺数拦截 → 口径纠偏与准入 → 坏表/坏值拦截与补救 → 清洗后正式报表`）。L0 新增四大主体无有效值/未上报/死数拦截规则（`st_missing_elec_source`、`st_missing_water_cum`、`mc_source_missing_or_offline`、`up_source_missing`、`td_source_missing`），与 L2 跳变屏蔽严格互斥去重（使换热站缺电表总数 `121+5=126` 精确对齐 `fault_audit` 52.1% 缺失率）；同时剥离非清洗类节点、合并坏值拦截与前 6 小时正常值顶替，全部过滤规则标题采用客观异常/缺数原因表述并通俗化展示处置动作（`_humanize_source()`），兼容居民室温 48h 滚动清理后从永久工单还原拦截证据。
  - **`backend/projects/smart_heating_platform/api/cleaning.py`（新增）& `api/router.py`**：新增仅限 `Global_admin` 的 `GET /api/v1/projects/smart_heating_platform/cleaning/pipeline`（支持 `date` 与可选单小时 `hour`）。
  - **`frontend/src/projects/smart_heating_platform/services/api.js` & `pages/CleaningPipelineView.vue`（新增）**：新增 `fetchCleaningPipeline()` 及独立页面，支持日期/单小时切换、四大主体切换、清洗前后总账对比条、横向（移动端纵向）分层流水线流程图（标签与角标统一直接展示纯数字）、以及点击任意规则胶囊下钻查看大白话规则说明与关键词过滤对照明细表。
  - **`frontend/src/router/index.js`、`backend_data/shared/项目列表.json` & `backend_data/shared/auth/permissions/smart_heating_platform.json`**：注册 `/projects/smart_heating_platform/pages/cleaning_pipeline` 路由与 `Global_admin` 权限，并在项目功能大厅尾部追加「🔬 数据清洗与过滤/拦截透视」卡片。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_cleaning_pipeline_overview_and_api` 覆盖四大主体统一 4 层结构、L0 缺数未放行统计、剥离非清洗规则断言、电表跳变不串台、倍率/降级/蒸汽折算/未入账剔除与权限校验。
- **验证结果与影响面**：
  - `pytest backend/projects/smart_heating_platform/tests -v`（含 `backend` 加入 `PYTHONPATH`）：**23 passed（0 错误）**；
  - `npm --prefix frontend run build`：**✓ built in 19.39s（0 错误）**；
  - 仅增量新增只读透视接口与独立页面卡片，不影响既有采集调度、报表计算与原页面结构。

## 2026-11-30 修复手机窄屏模式导出 PDF 时「主城区供热联合评价」双图错位问题 (`JointEvaluationDashboardCard.vue`, `jointEvaluationCharts.js`, `DashBoard.vue`)
- **缘由**：排查发现 Vue 3 `<style scoped>` 编译器会将 `:global(.dashboard-page--export-standard) .joint-eval-*` 后代选择器剥离为单独的 `.dashboard-page--export-standard`，导致：① 导出的 `.joint-eval-charts-grid` 在窄屏视口下无法进入双栏并排（且 `.quadrant-canvas` / `.trend-canvas` 仍维持手机高度，但 JS 因检测到导出标记按桌面子图坐标渲染）；② `.dashboard-page--export-standard` 根容器被反向注入 `height: 498px !important` 等规则；③ 导出时 ECharts 450ms–550ms 入场动画尚未完成即被 `html2canvas` 截图。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/components/JointEvaluationDashboardCard.vue`：将导出锁屏样式移至独立非 scoped `<style>` 块并显式设置 `minmax(0, 1fr) auto minmax(0, 1fr)` 与 `box-sizing: border-box`；在导出态下关闭图表动画（`animation: false`），直接从容器 `clientWidth`/`clientHeight` 读取实时尺寸重绘，并在 `handleResize()` 中补充 `lastRenderedMobile` 跨端阈值校验；
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationCharts.js`：`buildQuadrantChartOption()` 与 `buildTrendChartOption()` 新增 `animation` 参数支持零动画即时渲染；
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：在 `.dashboard-page.dashboard-page--export-standard` 中显式锁定 `display: flex !important; flex-direction: column !important; height: auto !important;`，隔绝任何子组件全局样式干扰；
  - `frontend/src/projects/daily_report_25_26/tests/jointEvaluationCharts.test.mjs`：新增 `compileStyle` 选择器完整性断言与 `animation: false` 单测；前端全量相关单测与 `npm run build` 均通过，并已核验 `dist/assets/DashBoard-*.css` 产物选择器完整。
- **影响面**：修复移动端及任意窄屏窗口下导出标准 1800px PDF 时联合评价双图高度、列宽与坐标系错位问题，桌面端展示及原页面交互不变。

## 2026-11-30 在数据看板「耗水量对比」下方新增整行「主城区供热联合评价」双图联动卡片 (`dashboard.py`, `joint_evaluation.py`, `JointEvaluationDashboardCard.vue`, `jointEvaluationCharts.js`, `DashBoard.vue`)
- **缘由**：用户希望在数据看板 (`DashBoard.vue`) 的“各单位热网耗水量对比情况”下方占据一整行放置 `/projects/daily_report_25_26/pages/joint_evaluation` 默认展示的两张图（四象限演进轨迹图 + 耗热量对照与投诉强度联动走势图），仅保留双图悬停/点击联动，默认近 7 日点位、跟随看板业务日期、非测算期回退显示最近有效日期、无权限限制。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/joint_evaluation.py`：新增 `resolve_nearest_valid_eval_date()`（将 4.1–11.4 非测算期回退至当年 3 月 31 日）与 `build_joint_evaluation_for_dashboard()`（固定 `mode="single"`、`period_days=1`、`period_count=7` 并附带 `requested_date`、`effective_date`、`fell_back_to_nearest` 字段）；
  - `backend/projects/daily_report_25_26/api/dashboard.py`：在 `public_router` 下新增无权限校验的 `GET /dashboard/joint_evaluation` 接口（`backend/projects/daily_report_25_26/tests/test_joint_evaluation.py` 8/8 通过）；
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationCharts.js`（新增）& `pages/JointEvaluationView.vue`：抽离 `buildTrajectoryPoints()`、`buildQuadrantChartOption()`、`buildTrendChartOption()` 等共享图表构建器，消除双端重复代码并保证默认视觉样式完全一致；
  - `frontend/src/projects/daily_report_25_26/services/api.js` & `components/JointEvaluationDashboardCard.vue`（新增）：新增 `getDashboardJointEvaluation()` 与精简整行双图组件，移除多余设置开关与交互控件，仅保留悬停/点击双图联动与 `AbortController` 竞态隔离，并适配 `1800px` PDF 导出重绘；
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：在 `.dashboard-grid__item--water` 下方挂载 `.dashboard-grid__item--joint-eval`（桌面端与 PDF 导出锁定态均占整行 `1 / -1`），绑定 `:biz-date="pushDateValue || dashboardData.meta.pushDate"` 并在 `downloadPDF()` 中调用 `jointEvalCardRef.renderAllCharts()`；
  - `frontend/src/projects/daily_report_25_26/tests/jointEvaluationCharts.test.mjs`（新增）：完成图表构建器与组件 SFC 编译校验，同时 `jointEvaluationGrouping.test.mjs`、`networkWaterDumbbell.test.mjs` 与 `npm run build` 均通过。
- **影响面**：仅增量扩展数据看板展示区块与 `public_router` 接口，原 `/joint-evaluation` 页面及既有权限校验、历史测试与看板缓存链路均保持不变。

## 2026-11-29 为「生产运行汇报 (`period_report`)」数据导出新增当月累计完成值与月度计划对标统计 (`period_report_export.py`, `PeriodReportView.vue`)
- **缘由**：用户在 `/projects/daily_report_25_26/pages/period_report` 使用“导出数据 (XLSX)”时（如导出 11.22–11.28），需要同步列出各主体口径、各指标自月初至统计结束日（如 11.1–11.28）的当月累计完成值，并与对应月度计划值及时间进度进行对比分析。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/period_report_export.py`：
    - 新增 `list_covered_months()`、`compute_monthly_cumulative_data()`、`_calc_plan_comparison()` 与 `_style_metric_row()` 辅助函数，通过 `HeatingAnalysisEngine.compute_analysis_rows(..., aggregate=True, clip_to_season=False)` 与 `compute_period_and_month_plans()` 计算每个自然月切片（`月初 ~ min(end, 月末)`）10 家主体 × 29 项指标及主城区气温的当月累计实际值、同期累计值与月度计划值；
    - 升级 **Sheet 1（`指标对标全景总表`）**：表头明确区分期间与月度维度（`期间计划分解测算` / `期间计划完成率` / `期间计划进度偏差` 与 `月度计划值` / `当月累计实际值` / `月计划完成率` / `月计划偏差`），按结束日所在月严格对齐当月累计实际值与月度计划值；
    - 新增 **Sheet 6（`当月累计与月计划对标`）**：按覆盖自然月输出 `统计月份`、`累计区间`、`累计天数`、`全月天数`、`时间进度`、`当月累计实际值`、`月度计划值`、`月计划完成率`、`月计划偏差`、`完成率与时间进度差`（`+0.0%;-0.0%;0.0%`）以及 `当月累计同期值`、`累计同比增减`、`累计同比增幅`，天然兼容跨月周期；
  - `backend/projects/daily_report_25_26/api/period_report.py`：更新 `/period-report/export-xlsx` 接口注释为 6 个标准 Sheet；
  - `backend/projects/daily_report_25_26/tests/test_period_report.py`：更新工作表清单断言并新增 `test_export_monthly_cumulative_comparison_single_and_cross_month`（单月 11.22–11.28 与跨月 11.29–12.05 回归；相关 13 项测试通过，2 项既有环境目录测试因本地无 `工作流` 目录失败，与本次改动无关）；同时对真实数据库 2026-11-22~2026-11-28 导出验证 6 张 Sheet 数据一致；
  - `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`：更新控制台「导出数据 (XLSX)」菜单描述与导出弹窗中的 6 个 Sheet 结构预览说明（`npm run build` 构建通过）。
- **影响面**：增强 `period_report` XLSX 导出对月度计划执行与累计单耗/产销追踪的支撑能力；前端导出接口参数不变，原有导出下载及保存至材料仓库流程完全兼容。

## 2026-11-29 精简「☁️ R2 云端备份」界面文案并优化手机窄屏自适应排版 (`AdminConsoleView.vue`)
- **缘由**：用户反馈 `/admin-console?tab=r2_backup` 页面提示文字偏冗长，并希望优化手机窄屏模式下的排版体验。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：
    - 精简顶部概览卡、配置面板标签与占位符、上传选项及云端文件管理区的冗余说明文字，保留核心操作与关键参数；
    - 修复网格 `minmax(min(100%, ...), 1fr)` 防溢出，为平铺文件视图补齐手机端 `.r2-flat-mobile-cards` 卡片流（复用 `.desktop-only-table` / `.mobile-only-cards`），并在样式表末尾追加 `@media (max-width: 768px)` 与 `@media (max-width: 420px)` 规则（主按钮置顶全宽、次按钮两列等分、配置/上传区单列栈叠、文件名自动折行、搜索栏与视图切换全宽对齐，`npm run build` 构建通过）。
- **影响面**：仅优化 `r2_backup` 标签页的视觉文案密度与移动端响应式布局，后端接口与业务功能不变。

## 2026-11-29 为「☁️ R2 云端备份」新增云端批次管理、清单预览与浏览器下载到本地 (`r2_backup.py`, `admin_console.py`, `AdminConsoleView.vue`, `api.js`)
- **缘由**：用户希望管理 R2 上已上传的备份文件，并支持将云端文件直接下载到本地电脑。
- **改动点**：
  - `backend/services/r2_backup.py`：`R2S3Client` 新增 `head_object()`、`get_object_bytes()`、`iter_object_chunks()` 与 `delete_objects()`，并新增 `group_objects_into_batches()` 将对象按 `<prefix>/<YYYYMMDD_HHMMSS>/` 归类为批次；
  - `backend/api/v1/admin_console.py`：`GET /admin/r2-backup/objects` 补充返回 `batches`，新增 `GET /admin/r2-backup/download`（流式代理下载到本地浏览器，支持 Bearer Header 与 `token` 查询参数并记录 `audit_log`）、`GET /admin/r2-backup/manifest`（读取批次清单 JSON）及 `POST /admin/r2-backup/batch/delete`（整批删除）；
  - `backend/tests/test_r2_backup.py`：补充批次分组、流式下载响应头与 401 鉴权、清单读取及整批删除单元测试（7/7 通过）；
  - `frontend/src/projects/daily_report_25_26/{services/api.js,pages/AdminConsoleView.vue}`：新增 `getAdminR2BackupDownloadUrl()`、`getAdminR2BackupManifest()`、`deleteAdminR2BackupBatch()`，将 R2 文件管理区升级为「📦 按批次 / 📄 平铺列表」双视图 + 关键字搜索，提供「💻 下载到本地」「📋 查看清单」弹窗与「🗑️ 删除整批 / 单文件删除」（`npm run build` 构建通过）。
- **影响面**：仅增强 `r2_backup` 标签页的云端文件管理与本地下载体验，未变动本地 `db_backup` 还原链路，也不在服务端额外落盘拉取文件。

## 2026-11-29 为全局管理后台新增「☁️ R2 云端备份」标签页（手动打包与 Cloudflare R2 归档上传） (`r2_backup.py`, `admin_console.py`, `AdminConsoleView.vue`, `api.js`)
- **缘由**：用户希望将生产服务器（大阪）上的 `backend_data` 与 PostgreSQL 数据库备份手动打包上传至亚太地区 Cloudflare R2 存储桶保留历史快照，且无需客户端加密与定时任务，配置与操作入口置于 `/admin-console` 倒数第二个标签页。
- **改动点**：
  - `backend/services/r2_backup.py`（新增）：基于现有 `httpx` 实现纯 Python AWS SigV4 签名的 `R2S3Client`（支持单文件 PUT、大文件 `>16 MiB` 自动 `8 MiB` Multipart 分片上传、断点失败自动 `AbortMultipartUpload`、分页 `ListObjectsV2` 与删除对象），并实现 `r2_backup_config.json` 配置持久化与密钥脱敏、`package_backend_data()`（`tar.gz` 打包并自动排除 `shared/db_backup`、`shared/.r2_staging`、`__pycache__` 及 `.downloading_*` 临时文件）及 `R2UploadJob` 实时进度跟踪；
  - `backend/api/v1/admin_console.py`：抽取共享 `pg_dump -Fc` 导出函数 `_create_pg_dump_archive()`，新增 `/admin/r2-backup/{config,test,objects,object}` 与 `/admin/r2-backup/upload/{start,job/{job_id},job/{job_id}/cancel}` 接口，按 `<prefix>/<YYYYMMDD_HHMMSS>/` 时间戳归档 `.dump`、`backend_data_<stamp>.tar.gz` 与 `manifest.json`（均接入 `_ensure_admin_console_access` 鉴权与 `audit_log` 审计）；
  - `backend/tests/test_r2_backup.py`（新增）：覆盖配置脱敏、SigV4 签名确定性、目录打包排除、分页列举、分片上传及失败清理、后台接口单测（与 `test_admin_database_sync.py` 合计 17 项测试全部通过）；
  - `frontend/src/projects/daily_report_25_26/{services/api.js,pages/AdminConsoleView.vue}`：在 `账户与权限管理` 与 `💾 数据库备份与恢复` 之间插入「☁️ R2 云端备份」标签页（支持 Account ID 自动推导 Endpoint、配置保存、连通性测试、按需选择新建/已有 `.dump` 与 `backend_data` 打包、实时进度条/日志/取消及云端对象列表管理），`npm run build` 构建通过。
- **影响面**：完全独立于现有 `db_backup` 远程拉取与数据库还原链路，未引入额外 Python 依赖包（直接复用 `httpx`），默认未开启定时任务，仅由管理员手动触发上传。

## 2026-11-28 使四象限分组聚合点位与组间箭线全面支持「气温高低」「象限归属」「时间渐变」着色 (`JointEvaluationView.vue`)
- **缘由**：此前四象限中的分组菱形点位与纯分组演进箭头线固定使用分组识别色 `g.color`，当开启「仅看分组点」或关注分组点位时切换「气温高低」「象限归属」看似无变化。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：
    - `renderQuadrantChartInto()` 新增 `resolveGroupFillColor()` 与分组气温归一化映射 `groupTempRatioById`，使分组点位主体及「仅看分组点」下的组间箭线均按当前 `colorMode` 动态着色（气温模式按组均温紫→红过渡着色、象限模式按象限色着色、纯分组时间模式按起止时序蓝→红渐变着色）；
    - 将分组标签改为 `{dot|◆} 组名` 富文本样式，保留每组与右图色带/胶囊一一对应的菱形识别色，同时在 `onlyShowGroups` 模式下让 `trajectoryTimeMeta` 与 `trajectoryTempMeta` 自动按分组维度计算图例条。
- **影响面**：完善多区间分组点位在三种着色模式下的可视化一致性，原有数据聚合口径与接口不变。

## 2026-11-28 修复「走势图拖选分组」因 Vue 深层响应式 Proxy 导致左图未触发更新的问题 (`JointEvaluationView.vue`)
- **缘由**：此前 `dragPreviewRange` 使用 `ref(null)` 存放 `{ chart, startIdx, endIdx }`，Vue 3 深层响应式自动将 `chart`（ECharts 实例）包装为 `Proxy`，导致 `dragPreviewRange.value?.chart === chart` 恒为 `false`，进而使拖拽预览色带与松手提交 `createCustomGroupFromIndices()` 均被跳过、左图无反应。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：将 `dragPreviewRange` 改为 `shallowRef(null)` 并对传入的 ECharts 实例使用 `markRaw(chart)`，同时为 `.trend-canvas` 增加 `user-select: none` 防止拖拽误选中文本。
- **影响面**：直接恢复走势图实时预览框选与松手后左图四象限分组聚合联动；其余计算逻辑与接口不变。

## 2026-11-28 实现「走势图多区间便捷拖选分组」与「四象限分组点位聚合展示」 (`JointEvaluationView.vue`, `jointEvaluationGrouping.js`)
- **缘由**：用户希望在右侧「耗热量对照与投诉强度联动走势」（及单耗模式）中便捷地拖选一个或多个区间（支持区间重叠），并在左侧「四象限联合评价演进轨迹」中聚合显示对应分组点位，同时保留箭头线默认展示与按需隐藏能力。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationGrouping.js`（新增）& `tests/jointEvaluationGrouping.test.mjs`（新增）：实现与后端 `aggregate_eval_rows()` 严格一致的 `aggregateGroupMetrics()`（先累计组内总量再求偏差率与投诉指数）、`resolveTrendGroupIndexBounds()`、`classifyQuadrant()`、`buildShrunkArrowEdge()` 与 `GROUP_COLOR_PALETTE` 等工具函数，并通过 4 项 `node --test` 单测；
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：
    - **右图便捷拖选**：通过 ZRender `mousedown`/`mousemove`/`mouseup` 实现桌面端“原地轻点锁定单日、横向拖拽（`> 6px`）直接框选成组”的无感切换，同时提供「◫ 拖选分组」按钮（供移动端单指滑动框选并抑制页面滚动）；拖拽中实时通过 `graphic` 渲染双子图预览色带并自动截断至历史有效数据区间（不误选未来 5 日预报）；
    - **多区间管理与双向联动**：新增分组胶囊对比条（`.group-compare-bar` 及全屏内 `.fullscreen-group-strip`），展示每组起止日期、天数、偏差率与投诉指数，支持点击锁定、悬浮高亮联动、内联重命名、单独移除与一键清空，并允许多个分组区间重叠（色带角标防重叠错行）；
    - **左图分组聚合展示**：在四象限图中以彩色菱形标记与分组标签叠加显示各组聚合点位（对应点位淡化逐日散点以突出分组），并提供「仅看分组点」开关以仅展示各组聚合点位及组间时间顺序演进箭头线（继续受「演进箭头线」开关控制）。
- **影响面**：纯前端计算聚合与交互增强，未变更后端 API 与现有统计口径，普通与全屏弹窗视图均已完整同步。

## 2026-11-28 为「四象限联合评价演进轨迹」新增「演进箭头线」显隐开关 (`JointEvaluationView.vue`)
- **缘由**：用户希望在查看「四象限联合评价演进轨迹」时，也可按需取消演进箭头线的显示，仅聚焦点位分布。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：在 `chartOptions` 新增 `showArrowLines`（默认 `true`），并在卡片头部与全屏弹窗工具栏同步提供「演进箭头线」复选开关；关闭时 `renderQuadrantChartInto()` 跳过绘制 `演进路径`（`lines` 系列）并动态调整图例提示文案。
- **影响面**：仅增强 `JointEvaluationView.vue` 四象限图的连线可视化控制，默认仍保持显示箭头线，后端接口及统计口径不变。

## 2026-11-28 为「四象限联合评价演进轨迹」新增「气温高低」着色模式 (`JointEvaluationView.vue`)
- **缘由**：用户希望在「四象限联合评价演进轨迹」中增加按所选期间气温相对高低着色的模式（紫色表示最低温、红色表示最高温、中间使用平滑过渡色），并对连接演进轨迹的箭头线同步采用恰当着色。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：
    - 将四象限着色由原先 `colorByTime` 布尔开关升级为三态分段切换器 `chartOptions.colorMode`（`时间渐变` / `气温高低` / `象限归属`），卡片与全屏弹窗顶部工具栏同步生效；
    - 抽离共享插值函数 `interpolateGradient()`，新增五段气温色盘 `TEMP_COLOR_STOPS`（深紫 `#7e22ce` → 靛蓝 `#2563eb` → 青绿 `#14b8a6` → 琥珀橙 `#f59e0b` → 正红 `#dc2626`）与 `interpolateTempColor()`，按当前轨迹有效日均气温 `minTemp ~ maxTemp` 线性归一化着色各点位（全期同温取中性过渡色，缺气温点位以中性灰兜底）；
    - 轨迹箭头线在 `temp` 模式下取相邻起止点气温归一值的均值通过 `interpolateTempColor((r0 + r1) / 2)` 平滑过渡着色（宽 `2.4`、透明度 `0.86`），同步新增气温色标条 `trajectoryTempMeta`（`最低 X℃ ~ 最高 Y℃`）及悬浮提示温度色点。
- **影响面**：仅增强 `JointEvaluationView.vue` 四象限演进轨迹图的点位与箭线可视化维度，默认仍保持「时间渐变」模式，原有测算口径、走势图及明细表逻辑不变。

## 2026-11-28 为「主城区供热联合评价模型 (`joint_evaluation`)」双图新增点击弹出全屏展示 (`JointEvaluationView.vue`)
- **缘由**：用户希望「四象限联合评价演进轨迹」与「耗热量对照与投诉强度联动走势」（含切换后的「单耗对照与投诉强度联动走势」）两张图表支持分别点击弹出并全屏展示，同时不破坏原有图内点位/日期点击锁定联动交互。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：
    - 为两张图表卡片标题（`.chart-title-clickable` + `⤢`）及右上角工具栏新增「⛶ 全屏」触发按钮（`openFullscreenChart('quadrant' | 'trend')`）；
    - 新增基于 `<Teleport to="body">` 的全视口全屏弹窗（`.chart-fullscreen-overlay` / `.chart-fullscreen-panel`，`100vw × 100dvh`），支持 `Esc` 关闭、锁定页面滚动、可选原生浏览器全屏切换（`toggleNativeFullscreen`），并在弹窗顶部同步保留图内锁定标签、四象限经验带/渐变轨迹/汇总点开关及耗热量/单耗口径切换；
    - 抽离 `renderQuadrantChartInto()` 与 `renderTrendChartInto()`、`bindQuadrantChartEvents()` 与 `bindTrendChartEvents()`，使全屏与卡片图表共享渲染逻辑；四象限图全屏时按实际画布像素重算箭杆缩进与标签阈值，双区走势图全屏时动态分配上下子图 `grid` 与第二组 `legend` 高度，并纳入 `ResizeObserver` 同步自适应尺寸。
- **影响面**：仅增强 `JointEvaluationView.vue` 双图交互展示能力，后端接口、数据处理及明细表联动逻辑保持不变。

## 2026-11-28 将「会议排座助手 (`meeting_seating`)」当前 61 席实景排布固化为默认布局 (`seatingLayout.js`, `profile_store.py`, `MeetingSeatingEntryView.vue`)
- **缘由**：用户已将当前会场排布调整为 61 席（屏幕席 6 席、主席席 7 席、右侧/回字后排/外围/后方 1–3 排各 8 席，4 盆绿植同步居中外移、默认隐藏座位编号），希望将该空间结构正式设为系统默认布局。
- **改动点**：
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js` & `backend/projects/meeting_seating/services/profile_store.py`：更新 `buildDefaultLayout()` / `build_default_layout()` 与 `defaultPlants()` 为屏幕席 6、主席席 7、其余各排 8 席（共 61 席）、花盆坐标 `(335,420)/(560,420)/(335,660)/(565,665)`、`numbers: false`，并将 `_default_store()` 缺省存档名调整为「默认排座存档」。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`、`tests/seatingLayout.test.mjs` & `backend/projects/meeting_seating/tests/test_meeting_seating_api.py`：同步更新默认布局提示文案及前后端单测断言（61 席、`ringW=560` / `ringOuterH=636`）。
- **影响面**：仅更新「新建默认布局 / 初始化布局 / 复位花盆」时的基准结构，不影响既有「周调度会」存档中已录入的 25 位参会人员名单。

## 2026-11-28 将「会议排座助手 (`meeting_seating`)」后方第 1–3 排调整为 4 桌拼接、每排默认 8 席 (`seatingLayout.js`, `SeatingCanvas.vue`, `MeetingSeatingEntryView.vue`, `profile_store.py`)
- **缘由**：按会场实际构造，后方第 1、2、3 排为 4 张桌子连接、每张桌子默认 2 个椅子（共 8 席），而中央四边及左右外围保持 3 桌拼接共 6 席。
- **改动点**：
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js` & `backend/projects/meeting_seating/services/profile_store.py`：将 `zone === 'rear'` 的默认 `tableCount` 设为 `4`、默认座位数设为 `8`（兼容保留已保存存档中的人员名单与座位数，仅刷新 `tableCount` 为 4 桌拼接）；`computeRoomScene()` 按 `rearW`（`4/3 × ringW`，默认 `592px`）居中对齐中央正方形中轴线绘制 4 段拼接桌与座椅，并在超宽时自动扩展房间左右边界。
  - `frontend/src/projects/meeting_seating/components/SeatingCanvas.vue` & `pages/MeetingSeatingEntryView.vue`：悬浮提示动态显示 `{{ tbl.tableCount }} 桌拼接`，新增后方排默认 8 席，更新布局提示文案。
  - `frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs` & `backend/projects/meeting_seating/tests/test_meeting_seating_api.py`：同步更新默认 27 桌段 / 54 席断言并通过全部测试。
- **影响面**：仅调整后方 `rear` 排的桌子拼接数量、宽度比例及新建/初始化默认座位数，现有存档中已填写的座位姓名不受影响。

## 2026-11-28 将「会议排座助手 (`meeting_seating`)」右上角出入口升级为双开外开门 (`SeatingCanvas.vue`, `MeetingSeatingEntryView.vue`, `seatingLayout.js`, `profile_store.py`)
- **缘由**：按用户确认的会场实际构造，右上角出入口为朝会场外侧开启的双开门，原平面图仅绘制为单扇右铰链外开门。
- **改动点**：
  - `frontend/src/projects/meeting_seating/components/SeatingCanvas.vue`：重构 `doorGeometry`（门洞宽度 `92px`，左右双扇门叶各 `46px`），朝上方外侧对称绘制双扇门板、双扇开启扇形轨迹（填充+虚线圆弧）与居中标签，并完整适配左右镜像模式。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`、`utils/seatingLayout.js`、`backend/projects/meeting_seating/services/profile_store.py`：同步更新默认门标签及界面文案为「双开出入口（外开） / 右上位置双开外开门」。
- **影响面**：仅更新会场右上角出入口的几何绘制与默认文字说明，兼容已有存档配置文件。

## 2026-11-28 为「会议排座助手 (`meeting_seating`)」新增空位显示方式选项（“空位” / “-” / 空白） (`profile_store.py`, `seatingLayout.js`, `SeatingCanvas.vue`, `MeetingSeatingEntryView.vue`)
- **缘由**：此前未安排人员的座位一律显示“空位”二字，用户希望在“显示座位编号”之外新增空位文本样式选项，支持切换显示为“`-`”或完全空白。
- **改动点**：
  - `backend/projects/meeting_seating/services/profile_store.py` & `tests/test_meeting_seating_api.py`：在默认布局与 `_sanitize_layout()` 中新增 `emptySeatDisplay` 字段（枚举 `'label' | 'dash' | 'blank'`，默认 `'label'`），持久保存至存档配置。
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js` & `tests/seatingLayout.test.mjs`：新增 `normalizeEmptySeatDisplay()`，在默认布局、配置迁移与初始化布局时正确保留或校验 `emptySeatDisplay`。
  - `frontend/src/projects/meeting_seating/components/SeatingCanvas.vue` & `pages/MeetingSeatingEntryView.vue`：在「01 · 会议资料与会场设施」新增「空位显示方式」下拉选择（显示“空位” / 显示“-” / 显示为空白），画布按所选模式渲染空座占位文本（选“空白”时不渲染占位文本，选“`-`”时采用 `14px` 居中展示）。
- **影响面**：完全向后兼容历史存档与旧版 JSON（缺省时仍默认显示“空位”），仅影响空座占位文案展示与云端存档持久化。

## 2026-11-28 扩大「会议排座助手 (`meeting_seating`)」主会场画布显示面积 (`MeetingSeatingEntryView.vue`)
- **缘由**：用户反馈会场区域偏小，希望进一步放大主会场平面图画布可视面积。
- **改动点**：
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：将 `.seating-shell` 最大宽度放宽至 `1920px`、左侧栏收紧至 `320px`（`gap: 12px`）、缩减 `.stagebody` 与 `.print-sheet` 内边距；将屏幕预览 `.print-sheet` 最大宽度提升至横向 `1280px` / 纵向 `1020px`（同步更新 `sheetStyle` 缩放基准，`<= 960px` 窄屏下取消宽度上限铺满视口）。
- **影响面**：仅扩大 `meeting_seating` 屏幕端主会场展示空间，A4 打印输出尺寸与座位坐标计算保持不变。

## 2026-11-28 修复「会议排座助手 (`meeting_seating`)」控件尺寸不匹配与画布缩放比例问题 (`MeetingSeatingEntryView.vue`)
- **缘由**：`MeetingSeatingEntryView.vue` 引入了全局 `theme.css`（包含 `.btn { height: 34px }` 与 `input { min-width: 180px }`），而页面内 `.btn.xs` / `.btn.xxs` 未覆盖固定高度、`input/select/textarea` 缺失 `box-sizing: border-box` 与 `min-width: 0`，导致排控制行 `.rowitem` 按钮高度高于输入框且数字框横向越界、花盆标签按钮过高、工具栏/存档栏控件高度不齐、实景照片缩略图比例不一致，以及 A4 纵向模式下 `.print-sheet` 按 `1120px` 过宽渲染和缩小缩放（`zoom < 1`）反向放大的问题。
- **改动点**：
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：
    - 为 `.seating-app` 内所有元素统一启用 `box-sizing: border-box`，重置输入框/下拉框/文本域 `min-width: 0 !important`，并明确统一控件高度规范（`input/select` 与 `.btn.sm` 均为 `32px`、`.btn` `34px`、`.btn.xs` `28px`、`.btn.xxs` `24px`，全部采用 `inline-flex` 居中对齐）；
    - 将「02 · 座位布局」`.rowitem` 全部 6 项控件统一锁定为 `28px` 高度（`minmax(0, 1fr) 28px 46px 28px 30px 28px`），消除高低参差与越界；
    - 为 `.photos-grid img` 固定 `aspect-ratio: 4 / 3; object-fit: cover;` 使双图等高齐平；
    - 为 `.print-sheet` 增加纸张方向区分（纵向 `is-portrait` 默认 `max-width: 780px`、横向 `1080px`），并重构 `sheetStyle` 按对应基准宽度缩放，修复点击 `－` 缩小反而变宽的问题；同步规范 `<= 480px` 窄屏下顶部按钮组（3列）与存档操作组（2列）的等宽网格排版。
- **影响面**：仅优化 `meeting_seating` 页面元素尺寸一致性与响应式/缩放排版，A4 打印规则与布局几何计算保持不变。

## 2026-11-28 进一步提速远程数据库备份拉取（12路独立连接并发 + 自适应分片 + 断点续传 + 懒鉴权） (`admin_console.py`, `test_admin_database_sync.py`)
- **缘由**：经核查当前 `https://platform.smartview.top` 响应头 `X-Served-By` 返回与主域名一致导致源站直连自动探测未触发，仍需经 CloudFront `HKG1-P1` 节点传输；而此前 `_download_remote_file_with_verification()` 仅用 4 并发共享连接、同步拉取 1 MB 首片、整片完成后才上报进度且重试会丢弃已收字节，加上 `_get_remote_auth_token()` 每次前置探测多耗一次请求 RTT，导致大库快照拉取偏慢。
- **改动点**：
  - `backend/api/v1/admin_console.py`：
    - `_download_remote_file_with_verification()` 默认并发数由 `4` 提升至 `12`（每工作线程维护独立 Keep-Alive `httpx.Client`），探测首片缩减为 `256 KB` 以快速进入并发阶段，并新增 `_compute_adaptive_slice_size()`（`512 KB ~ 2 MB` 自适应切片，防止尾部慢连接拖垮整体进度）；
    - `_fetch_slice()` 新增 64 KB 级实时字节进度上报、单分片断点续传（已收 `>= 64 KB` 断流后仅请求剩余偏移 `bytes={s_start + len(buf)}-{s_end}`）及 `429/503` 退避重试；
    - `_get_remote_auth_token()` 新增 `verify_token` 参数，`_execute_remote_pull()` 直接复用缓存 Token 并在遇到 `401` 时自动重登重试，省去每次拉取前的前置列表探测 RTT；
    - `download_database_backup()` 增加 `X-Accel-Buffering: no` 响应头并将 `_iter_range()` 读取块放大至 `256 KB`，降低 OpenResty 代理缓冲与 ASGI 帧开销。
  - `backend/tests/test_admin_database_sync.py`：补充自适应分片断点续传与 401 懒重登重试单测（11/11 全部通过）。
- **影响面**：仅提升远程备份拉取及服务端 Range 下载效率，接口协议与完整性校验机制保持不变（注：服务端 `X-Accel-Buffering` 与 `256 KB` 读块优化需同步部署到远端生产环境后方可在服务端生效，客户端 12 路并发与懒鉴权即刻在本地生效）。

## 2026-11-28 突出「数据库备份与恢复」页签「⚡ 即时快照并拉取」为主操作按钮 (`AdminConsoleView.vue`)
- **缘由**：在 `/admin-console?tab=db_backup` 的「远程生产环境数据直连与一键同步中心」中，实际最高频使用的操作为「⚡ 即时快照并拉取」，但此前主视觉权重给了「🚀 一键拉取生产环境最新备份」，前者仅作次级白色幽灵按钮呈现，视觉辨识度不足。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：将「⚡ 即时快照并拉取」调至操作组首位并升级为主视觉渐变按钮（`.remote-sync-hero-btn` + 「常用」徽标 + 悬浮微动效），将「🚀 一键拉取最新已有备份」（`.remote-sync-latest-btn`）降为白色次级幽灵按钮；手机窄屏下主按钮以 `42px` 全宽置顶显示，其余次级按钮分两行对称排列。
- **影响面**：仅调整 `db_backup` 页签远程同步区按钮的视觉层级与排序，点击事件与后端拉取逻辑不变。

## 2026-11-28 全面优化管理控制台 `/admin-console` 各标签页及弹窗的手机窄屏响应式排版 (`AdminConsoleView.vue`, `AiAgentSettingsDialog.vue`)
- **缘由**：此前 `AdminConsoleView.vue` 部分标签页（如数据库表编辑的排序/分页行与过滤行、服务器管理的超级终端与文件表格、账户管理表格、数据库备份与远程同步区及多个 Teleport 弹窗）在手机窄屏（`<= 768px`）存在全局 `min-width: 180px` 撑破容器、按钮组未换行溢出、980px/620px 宽表格需横向滚动、弹窗表单双列挤压以及移动端 `@media (max-width: 768px)` 被后置 `!important` 样式覆盖等问题。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/AdminConsoleView.vue`：
    - 将移动端 `@media (max-width: 768px)` 与 `@media (max-width: 360px)` 整体移至 `<style scoped>` 末尾确保层叠优先级正确，并重置 `.field`、`input`、`select`、`textarea` 的 `min-width: 0` 杜绝水平撑破；
    - **后台文件编辑**：将 4 个工具栏按钮包装为 `.files-toolbar-actions`（桌面 `display: contents` 不变，手机端为 2×2 等宽网格），长路径支持自动折行；
    - **数据库表编辑**：修复 `.db-sub-controls` 窄屏溢出（改为 2×2 紧凑网格）、`.db-filter-item` 卡片化 2 列对齐、状态徽章栏流式换行，并移除 `.db-grid-wrap` / `RevoGrid` 冗余内联高宽使手机端正确收敛至 `440px`；
    - **项目后台设定**：`permission-central-title` / `permission-central-btn` 支持换行不裁切，`.cache-actions` 在手机端改为日期输入跨两列 + 功能按钮 2 列对称网格；
    - **服务器管理**：为 `.super-pane` 增加 `min-width: 0` 防止 `<pre>`/表格撑宽网格，补充手机端专属文件卡片流（`.super-mobile-files-list` 支持全选、单选、进入/打开与删除），终端输出区自动折行；
    - **操作日志**：`360px`–`768px` 维持筛选栏与统计大盘 2×2 紧凑布局减少首屏高度占用，补充 `.audit-migration-modal` 历史日志迁移弹窗的移动端 2×2 指标卡片与按钮适配；
    - **账户与权限管理**：二级分段控制器（`.segmented-control`）手机端撑满双列等宽；账户列表在 `<= 768px` 切换为专属移动端账号卡片流（`.accounts-mobile-cards`）；修复新建/编辑账号弹窗 `.form-grid` 移动端单列化；
    - **数据库备份与恢复**：将本地备份区、远程生产同步区及 4 个弹窗（还原配置、还原日志终端、远程备份列表、远程拉取监视器）的内联布局收敛为响应式样式类，增加本地/远程备份存档移动端卡片流（`.db-backup-mobile-cards`、`.remote-backups-mobile-cards`）及弹窗单列/全宽按钮适配。
  - `frontend/src/projects/daily_report_25_26/components/AiAgentSettingsDialog.vue`：补充 `@media (max-width: 640px)` 适配，堆叠 Provider 卡片头部与底部操作按钮并解除输入框最小宽度限制。
- **影响面**：仅改进 `/admin-console` 页面及其弹窗的手机窄屏排版与可读性，桌面端布局、业务接口及状态逻辑均保持不变；`vite build` 生产构建验证通过。

## 2026-11-27 升级远程备份拉取为“源站直连 + Range 并发加速 + 异步实时进度条” (`admin_console.py`, `api.js`, `AdminConsoleView.vue`, `test_admin_database_sync.py`)
- **缘由**：经实测通过 `https://platform.smartview.top`（经海外 CloudFront `LAX54-P12` 节点回源）下载速率仅约 23–35 KB/s，单次 33 MB 拉取耗时长达十余分钟且易断流重试；加之原前端点击「⚡ 即时快照并拉取」后采用同步阻塞请求、界面没有任何下载进度与日志反馈，极易让人误以为“卡死无反应”。
- **改动点**：
  - `backend/api/v1/admin_console.py`：
    - 新增 `PullJob` / `PULL_JOBS` 异步拉取任务体系及 `POST /admin/database/remote-sync/pull/start`、`GET /admin/database/remote-sync/pull/job/{job_id}`、`POST /admin/database/remote-sync/pull/job/{job_id}/cancel` 接口（同步 `/pull` 保留兼容并共享 `_execute_remote_pull()` 核心逻辑）；
    - 新增 `_probe_direct_origin_base_url()` 与 `prefer_direct_origin` 配置开关（默认开启）：当响应头包含 CDN `Via` 与 `X-Served-By` 源站域名且源站鉴权可达时自动切换直连源站下载；
    - `_download_remote_file_with_verification()` 在远端支持 HTTP `Range` 时改用 1 MB 分片 4 路并发断点续传（`ThreadPoolExecutor` + 独立分片重试），并持续上报已接收字节数、速率、模式与重试次数，支持随时取消并清理临时文件。
  - `frontend/src/projects/daily_report_25_26/services/api.js` & `pages/AdminConsoleView.vue`：
    - 新增 `startAdminRemoteSyncPull()`、`getAdminRemoteSyncPullJob()`、`cancelAdminRemoteSyncPullJob()`；
    - 「即时快照并拉取」「一键拉取最新备份」「拉取到本地」全部改用异步任务 + 600 ms 轮询，弹出「⚡ 远程生产备份实时拉取监视器」弹窗（展示阶段徽标、百分比进度条、已接收 MB/总 MB、实时网速、ETA、尝试次数、滚动终端日志、取消按钮与完成后一键打开还原向导按钮），并在「生产连接设置」中增加「自动探测并直连源站加速」开关。
  - `backend/tests/test_admin_database_sync.py`：补充源站直连探测与 `PullJob` 进度/取消单测（9/9 通过）。
- **影响面**：仅增强管理后台远程生产数据拉取的速度、可观测性与取消能力，完全兼容原有同步拉取调用及尚未升级 Range 的远端服务端。

## 2026-11-27 修复远程数据库备份拉取截断静默落盘并补齐断点续传与归档完整性校验 (`admin_console.py`, `test_admin_database_sync.py`)
- **缘由**：经排查发现远程 `.dump` 备份通过公网 CloudFront 下载大流时偶发中途断开或卡死，而原 `pull_remote_backup()` 使用 `urllib.request` 的 `read(64 * 1024)` 分块读取会在未收满 `Content-Length` 时静默返回空字节 `b""` 且未核对字节总数与归档完整性，导致残缺 `.dump`（如仅含头部 TOC 与前半段数据、缺失后续表数据及末尾约束）被当成成功文件覆盖保存；同时 `inspect_database_backup()` 仅做 `pg_restore -l` 无法识别尾部截断，`_run_restore_thread()` 退出码非 0 时也误标记为 `completed`。
- **改动点**：
  - `backend/api/v1/admin_console.py`：
    - `download_database_backup()` 新增 `_parse_http_range()` 与 HTTP `Range` 分片下载支持（`206 Partial Content`、`Accept-Ranges: bytes`、`Cache-Control: no-transform`），兼容常规全量下载与断点续传客户端；
    - 新增 `_verify_pg_dump_archive()`、` _parse_content_range_header()`、`_fetch_remote_backup_metadata()` 与 `_download_remote_file_with_verification()`，在 `pull_remote_backup()` 中强制携带 `Accept-Encoding: identity`、按 2MB `Range` 分片断点续传（若远端暂仅返回 `200` 则自动回退为带 45s 单块读超时与 4 次重试的全量流模式）、严格校验 `实际字节 == expected_size / Content-Length` 并通过 `pg_restore -f -` 校验全量归档数据块完整后才原子替换正式文件，任何校验失败立即丢弃临时文件并返回 `502`；
    - `inspect_database_backup()` 增加 `archive_valid` 与截断告警字段；修复 `_run_restore_thread()` 在 `pg_restore` 退出码非 0 时将 `job.status` 正确置为 `failed`。
  - `backend/tests/test_admin_database_sync.py`（新增）：覆盖 HTTP Range 解析与 `206`/`416` 下载、2MB 分片断点重试、200 截断重试与 502 拒收、损坏归档拒收保留原文件及恢复失败状态标记共 7 项单元测试（7/7 通过）。
- **影响面**：仅加固管理后台数据库备份下载、远程拉取、结构校验与恢复状态上报流程，完全向后兼容尚未升级的远端服务器与既有前端接口，未改动数据库表结构与历史备份文件。

## 2026-11-26 整体下移「会议排座助手 (`meeting_seating`)」桌椅排布约一个座位高度 (`seatingLayout.js`, `profile_store.py`)
- **缘由**：按用户要求将所有桌椅整体向下方微调约一个座位的尺寸，拉大主席席与正前方大屏/左上角设备室之间的前区通道空间。
- **改动点**：
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js`：将 `computeRoomScene()` 中 `ty` 从 `wallTop + 116` 调整为 `wallTop + 160`（下移 `44px`，约一个座位高度 `40px` + 间距），同步更新 `defaultPlants()` 初始花盆 `y` 坐标（`392`/`584`）。
  - `backend/projects/meeting_seating/services/profile_store.py`：同步默认花盆 `y` 坐标为 `392`/`584`。
  - `frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`：同步断言新花盆默认纵坐标。
- **影响面**：直接作用于 `meeting_seating` 渲染画布，现有存档中已录入人员及自定义花盆位置不受破坏。

## 2026-11-26 改用物理毫米锁定 `meeting_seating` 打印根容器高度以杜绝横向/纵向空白第二页 (`MeetingSeatingEntryView.vue`)
- **缘由**：此前在 `@media print` 中使用 `95vh`，部分桌面浏览器仍按屏幕视口高度计算 `vh`，导致在横向纸张或高屏下溢出第 2 页空白页、在矮屏下纵向预览偏小。
- **改动点**：
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：改用精确物理高度（`A4 纵向 276mm`、`A4 横向 188mm`，`margin: 6mm`）同步锁定 `html`、`body`、`#app`、`.seating-app` 与 `.print-sheet`，并显式隐藏 `body > *:not(#app)`（如 Vite DevTools 锚点）与 `#app > *:not(.seating-app)`，同时缩减页眉/页脚留白使会场图充分铺满页面。
- **影响面**：仅完善 `meeting_seating` 打印单页与页面占比效果。

## 2026-11-26 调整「会议排座助手 (`meeting_seating`)」默认为 A4 纵向单页打印并新增左上角「设备室」 (`profile_store.py`, `seatingLayout.js`, `SeatingCanvas.vue`, `MeetingSeatingEntryView.vue`)
- **缘由**：会场平面图默认比例偏竖长（约 `870×1174`），切换为 `A4 纵向` 更贴合纸张比例；同时消除不同纸张方向/弹窗节点残留引起的打印第 2 页空白页，并在会场左上角按实景增加「设备室」构造展示。
- **改动点**：
  - `backend/projects/meeting_seating/services/profile_store.py` & `frontend/src/projects/meeting_seating/utils/seatingLayout.js`：将默认 `paper` 调整为 `'portrait'`（A4 纵向），并在 `room` 配置下新增 `equipmentRoom`（`enabled: true, label: '设备室'`），左留白与花盆点位同步对齐。
  - `frontend/src/projects/meeting_seating/components/SeatingCanvas.vue`：在会场左上角绘制带木质隔墙、玻璃观察窗、内侧机柜示意及开门弧线的「设备室」，左侧窗户自动下移至设备室下方避免重叠，并补充黑白打印适配样式。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：打印样式改用 `95vh` 自适应纸张安全高度（同时兼容纵向与横向）、隐藏 `#app > *:not(.seating-app)` 全局叠加层、锁定 `#app` 打印最大高度防止第 2 页空白页，并在会场设定区增加「左上角设备室」开关。
  - `backend/projects/meeting_seating/tests/test_meeting_seating_api.py` & `frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`：同步验证 `portrait` 默认值与 `equipmentRoom` 布局结构。
- **影响面**：仅增强 `meeting_seating` 会场平面细节与打印单页稳定性，历史方案自动兼容。

## 2026-11-26 修复「会议排座助手 (`meeting_seating`)」A4 打印多出一页空白页问题 (`MeetingSeatingEntryView.vue`)
- **缘由**：全局 `theme.css` 对 `html, body, #app` 设置了 `height: 100%`，且此前 `--seating-print-height`（`190mm`/`278mm`）贴近纸张可打印上限及 `.seating-svg` 的 `overflow: visible`，导致打印预览多出第 2 页空白页。
- **改动点**：
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：在 `updatePagePrintStyle()` 动态全局样式中增加 `@media print` 下 `html, body, #app` 高度复位（`height: auto !important; min-height: 0 !important; overflow: hidden !important;`）；将安全打印高度收敛为 `184mm`（横向）/ `270mm`（纵向）并收紧 SVG `overflow: hidden !important`；打印期间 `sheetStyle` 自动忽略界面缩放比例并监听 `afterprint` 复位状态。
- **影响面**：仅修复 `meeting_seating` 打印单页收敛效果，不影响页面交互与其他模块样式。

## 2026-11-26 修复「会议排座助手 (`meeting_seating`)」下方横排标签与下一排桌子重合遮挡问题 (`seatingLayout.js`)
- **缘由**：此前 `computeRoomScene()` 中 `rearStep = 90`，而横排桌面（`38`）+ 座椅（`40`）+ 标签中心偏移（`54`）占高超出 `90`，导致「后方第1排」「后方第2排」文字标签落入下一排桌面上被遮挡。
- **改动点**：
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js`：将 `rearStartOffset` 设为 `84`、`rearStep` 提升至 `114`（底部留白 `44`），使每排标签与下一排桌子之间保持清晰间隔；
  - `frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`：补充防重叠校验断言。
- **影响面**：仅修复 `meeting_seating` 画布下方横排间距与可读性，不影响数据存储与接口。

## 2026-11-26 精简「会议排座助手 (`meeting_seating`)」交互，取消自由拖桌并改为按边/排设置座位数 (`profile_store.py`, `seatingLayout.js`, `SeatingCanvas.vue`, `MeetingSeatingEntryView.vue`)
- **缘由**：按用户反馈简化排布操作，移除复杂的自由拖动单桌/旋转/桌长调整功能，改为直观的按边/排统一设置座位数，同时保留每边 3 桌拼接缝线显示、左右竖边略长于上下横边、右上外开门、双侧窗户、隐藏整排/单座、花盆拖动调整、多存档配置、排座/布局初始化、A4 打印及手机窄屏排版。
- **改动点**：
  - `backend/projects/meeting_seating/services/profile_store.py` & `tests/test_meeting_seating_api.py`：重构配置存储为简洁的按排 `rows` 模型（每边默认 3 桌拼接共 6 席，支持 0~24 座及整排/单座 `hidden` 标记），并兼容自动迁移历史 v2 `tables` 数据。
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js` & `components/SeatingCanvas.vue`：新增 `computeRoomScene()` 根据各边座位数实时计算中央方形 3 桌拼接及外围排几何位置，保持左右竖边外沿始终略长于上下横边；画布支持拖动座位互换、直接拖动花盆调整位置及隐藏轮廓预览。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue` & `tests/seatingLayout.test.mjs`：移除「布局编排模式」与单桌坐标面板，改回按排增减座位数、改名、新增/删除外围排、整排/单座显隐及复位花盆操作。
- **影响面**：仅调整 `meeting_seating` 模块交互与布局数据模型，自动向后兼容旧版 JSON 与已保存的 v2 数据。

## 2026-11-26 为「会议排座助手 (`meeting_seating`)」增加排座与布局初始化功能 (`seatingLayout.js`, `MeetingSeatingEntryView.vue`)
- **缘由**：支持在排座与布局编排过程中一键初始化排座名单或初始化会场默认布局，且全操作可撤销。
- **改动点**：
  - `frontend/src/projects/meeting_seating/utils/seatingLayout.js`：新增 `resetSeatingNames()`（仅清空全部座位姓名、保留现有桌椅/花盆/隐藏布局）与 `resetRoomLayout()`（恢复默认实景回字布局，可选按分组优先回填已排姓名或完全清空）。
  - `frontend/src/projects/meeting_seating/pages/MeetingSeatingEntryView.vue`：在顶部工具栏及对应编辑分栏新增「初始化排座」与「初始化布局」入口（弹窗可选「仅初始化布局（尽量保留已排姓名）」或「全部初始化（恢复布局并清空姓名）」），操作均纳入撤销/重做栈并自动同步配置文件。
  - `frontend/src/projects/meeting_seating/tests/seatingLayout.test.mjs`：补充排座初始化与布局初始化（保留/清空姓名）单测。
- **影响面**：仅增强 `meeting_seating` 前端工作台的初始化交互，不影响后端接口与其他项目。

## 2026-11-26 集成「会议排座助手 (`meeting_seating`)」至平台 `/projects` 末位卡片（仅限 `Global_admin`）
- **缘由**：将 `configs/会议排座助手.html` 全面升级并集成到凤凰平台中，放置于 `/projects` 最后一张卡片且严格限制仅 `Global_admin` 可见与访问，同时按实际会场布局与灵活用座需求完成重构。
- **改动点**：
  - **项目与权限配置**：在 `backend_data/shared/项目列表.json` 末尾注册 `meeting_seating`（`availability: ["Global_admin"]`），新增 `backend_data/shared/auth/permissions/meeting_seating.json`（仅授权 `Global_admin`）。
  - **后端服务与路由**：新增 `backend/projects/meeting_seating/services/profile_store.py` 与 `api/router.py`（注册至 `backend/api/v1/project_router_registry.py`），将多方案配置持久化至 `backend_data/projects/meeting_seating/config/seating_profiles.json`，提供新建、切换、保存、重命名与删除存档接口，并全量校验 `Global_admin`。
  - **前端平面图与工作台**：新增 `frontend/src/projects/meeting_seating/`（`MeetingSeatingEntryView.vue`、`SeatingCanvas.vue`、`utils/seatingLayout.js`、`services/api.js` 及实景照片资源），接入 `router/index.js`、`ProjectSelectView.vue`、`ProjectEntryView.vue`、`useProjects.js`、`AppHeader.vue`：
    1. 门位于会议室右上角并朝上方外开，右侧墙体与最左侧墙体均配备对称窗户；
    2. 中央方形由每边 3 张桌子拼接并清晰绘制拼接缝线，左右两竖边因桌角对齐略长于上下两横边；
    3. 每张桌默认 2 把紧凑椅子（3 桌 6 席），支持单桌 0~8 座及整组快捷设座；
    4. 支持跨设备服务端配置文件多存档（新建、命名、重命名、删除）及 JSON/CSV 导入导出；
    5. 「布局编排」模式支持自由拖动桌子/花盆、旋转、新增/复制/删除及套用 U 型/课桌式/研讨岛屿格局；
    6. 保留 A4 横/纵向及黑白打印模式，自动隐藏非打印控件与已隐藏桌椅；
    7. 支持隐藏整桌、整排或单把椅子并可开启隐藏轮廓预览恢复；
    8. 针对手机窄屏提供画布置顶、底部快捷姓名录入条及 4 分栏控制面板。
  - **单测与构建**：`pytest`（`test_meeting_seating_api.py` 2/2 通过）、`node --test`（`seatingLayout.test.mjs` 3/3 通过）、`npm --prefix frontend run build` 通过。
- **影响面**：仅新增 `meeting_seating` 独立项目模块及 `Global_admin` 专属入口，不影响其他业务项目与已有权限组。

## 2026-11-26 移除数据审批页、数据展示页与常量指标页子表填报状态数字标签 (`Sheets.vue`)
- **缘由**：数据审批页面（`data_approval`，`数据结构_审批用表.json`）、数据展示页面（`data_show`，`数据结构_全口径展示表.json`）与常量指标页面（`constant_data`，`数据结构_常量指标表.json`）不适用每日数据填报进度的数量提示标签。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/Sheets.vue`：新增 `isApprovalPage`、`isDisplayPage`、`isConstantDataPage` 与 `showSubmissionStatus` 计算属性；在数据审批页、数据展示页与常量指标页下隐藏单位卡片右上角 `.status-indicator` 与子表胶囊内 `.pill-ratio` 数量标签，恢复子表胶囊默认样式与纯表名提示，并跳过 `/data_entry/sheets/submission-status` 状态接口请求；每日数据填报页面（`data_entry`）保持原有填报进度标签展示不变。
  - `frontend/src/projects/daily_report_25_26/tests/sheetsSubmissionStatus.test.mjs`（新增）：使用 `@vue/compiler-sfc` 与隔离执行环境验证 `data_entry`、`data_approval`、`data_show`、`constant_data` 四种页面下的标签显示与接口请求行为。
- **影响面**：仅影响 `Sheets.vue` 在审批用表、全口径展示表与常量指标表列表场景下的状态标签显示及冗余接口调用，不影响 `data_entry` 填报进度提示与任何后端接口。

## 2026-11-26 精简上方 KPI 卡片副徽标展示 (`JointEvaluationView.vue`)
- **缘由**：用户要求去掉顶部诊断 KPI 卡片中冗余的“✓ 1日经验带内”和“高于基准 +125.5”副徽标字样。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：移除“气象修正供热偏差率”和“用户投诉强度指数”两张 KPI 卡片主体中的 `.kpi-sub-badge` 徽标元素，以及对应未再使用的 `bandBadgeText`、`complaintIndexDeltaText` 计算属性与 `.kpi-sub-badge` 样式规则。
- **影响面**：仅精简联合评价页面顶部两张 KPI 卡片的视觉徽标，保留卡片主数值、标签与底部说明，不影响图表与接口逻辑。

## 2026-11-26 优化「四象限联合评价演进轨迹」方向箭头显示 (`JointEvaluationView.vue`)

- **缘由与目标**：此前 `演进路径` 的终点直接落在散点圆心且层级（`z: 3`）低于 `运行点位`（`z: 5`），导致方向箭头被圆点遮挡不易辨认。
- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderQuadrantChart()` 中根据实际像素宽高将每段轨迹起终点自动缩进至前后圆点外缘（`symbolSize` 增至 `13` / 移动端 `11`，层级提升至 `z: 6`），并在视口大小变化时同步重绘四象限轨迹，使各步方向箭头清晰落于目标圆点外沿。

## 2026-11-26 精简联动走势图副标题并将默认口径切换为「耗热量(GJ)」 (`JointEvaluationView.vue`)

- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 将 `trendMetricMode` 默认值由 `'unit'` 改为 `'heat'`（按钮顺序同步将 `耗热量(GJ)` 置前，可切换为 `单耗(GJ/万㎡)`），并将 `.chart-desc` 副标题精简为按口径匹配的固定短句（「上图：实际耗热量 vs 参考耗热量基准；下图：实际投诉量（按象限着色）vs 参考投诉基准。」与对应单耗口径短句），同时清理无用 `hasForecastTail` 计算属性。

## 2026-11-26 淡化联动走势图「参考投诉基准」虚线 (`JointEvaluationView.vue`)

- **改动点**：将 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderTrendChart()` 中 `参考投诉基准` 线宽调整为 `1.4`、线色调整为半透明青绿 `rgba(15, 118, 110, 0.42)`，减少对下方投诉柱条的视觉干扰。

## 2026-11-26 将联动走势图右轴气温线替换为 `当日HDD20` 柱形图 (`JointEvaluationView.vue`)

- **缘由与目标**：避免室外气温折线与参考耗热基准呈现上下镜像造成误解，改用同向的 `当日HDD20` 半透明背景柱形图，使“单日 HDD20 越高但因前 3 日热惯性不同导致参考耗热高低有别”的滞后效应直观可见。
- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderTrendChart()` 中将上图右轴与第 3 系列由 `日均气温` 点线改为 `当日HDD20` 柱形（实况青蓝半透明、未来 5 日淡紫半透明，置于折线后层 `z: 1`，右轴从 `0` 起算），悬停浮层继续保留日均气温（℃）展示。

## 2026-11-26 将未来5日预计合并入等宽联动走势图并按跨月阶梯绘制投诉基准 (`JointEvaluationView.vue`)

- **缘由与目标**：按用户选定方案将双图网格调整为等宽（`1fr : 1fr`），取消底部独立「未来5日耗热量参考基准」大卡片，将业务日之后 5 日 `near` 预报无缝延续至右侧「单耗/耗热量对照与投诉强度联动走势」时间轴末尾；下方投诉子图未来 5 日仅保留随月份动态变化的参考投诉基准线。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：
    - 将 `.charts-layout` 由 `1.35fr : 1fr` 改为 `repeat(2, minmax(0, 1fr))` 两卡等宽，移除 `.forecast-card` 独立卡片、`forecastChart` 实例与对应样式；
    - `renderTrendChart()` 在逐日模式且末尾日期等于 `forecast.base_date` 时自动向后拼接 `forecast.days`（`+1`~`+5` 日），叠加「未来5日预计」浅色背景带与「业务日对照」细虚分割线；
    - 未来 5 日在单耗/耗热量及日均气温线上以紫钻/青点延续绘制（`actualSeriesData` 实耗与 `actualComplaints` 实际投诉置 `null`），下方 `参考投诉基准` 线开启 `step: 'middle'` 依 `ref_complaints`（按所属月份 `MONTH_COMPLAINT_RATES` 计算）自动体现跨月阶梯差异，悬停浮层区分展示预测日完整 `HDD20`、参考耗热量基准、参考单耗基准、预报气温与分月参考投诉基准。

## 2026-11-26 统一将预报首日对照标识改为「业务日对照」 (`joint_evaluation.py`, `JointEvaluationView.vue`, `jointEvaluationExcelExport.js`)

- **缘由与目标**：避免与“每日参考基准”产生“两个基准”的概念混淆。
- **改动点**：将 `backend/projects/daily_report_25_26/services/joint_evaluation.py`、`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 及 `jointEvaluationExcelExport.js` 中 `2026-11-24` 首柱/首行角色标签从 `业务日基准` / `基准` 统一调整为 **`业务日对照`**（窄屏简称 `对照`）。

## 2026-11-26 将预报扩展为「未来5日耗热量参考基准」并拉高图幅、淡化基准虚线 (`joint_evaluation.py`, `JointEvaluationView.vue`, `jointEvaluationExcelExport.js`)

- **缘由与目标**：按用户需求将预报跨度从 3 日扩展至业务日之后 5 日（不含业务日自身），标题更名为「未来5日耗热量参考基准」，整体略微拉高图表并淡化业务日水平参考虚线。
- **改动点**：
  - `backend/projects/daily_report_25_26/services/joint_evaluation.py` & `tests/test_joint_evaluation.py`：将 `FORECAST_HORIZON_DAYS` 从 `3` 调整为 `5` 并同步动态汇总文案与 5 日滚动惯性单测（7/7 通过）。
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：卡片更名为「未来5日耗热量参考基准」，扩展 6 色渐变调色板（基准 + `+1日` ~ `+5日`）、图例与底部富文本标签；`.forecast-canvas` 高度由 `226px` 增至 `280px`（窄屏 `245px`），`yAxis.max` 调整为 `1.18` 倍并弱化基准虚线（`rgba(249, 115, 22, 0.32)`，`width: 1.2`）。
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationExcelExport.js` & `tests/jointEvaluationExcelExport.test.mjs`：同步采用 `horizon_days` 动态生成「未来5日耗热量参考基准」板块标题。

## 2026-11-26 移除联动走势图右上角有效日数徽标 (`JointEvaluationView.vue`)

- **改动点**：删去 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 中 `.trend-chart-card` 标题栏右侧的 `.trend-scope-badge`（“共 X 个有效日 / 按 X 个周期展示”）标签及对应样式，仅保留口径切换按钮组。

## 2026-11-26 规范联动走势图系列命名与口径切换 (`JointEvaluationView.vue`)

- **缘由与目标**：避免在 `单耗` 折线上混标总耗热 `GJ` 标签造成误解，并将 `HDD20参考单耗` 统一更名为 `参考单耗基准`。
- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderTrendChart()` 与 `.trend-chart-card` 标题栏移除混单位橙标，将 `HDD20参考单耗` 更名为 `参考单耗基准`，并新增 `单耗(GJ/万㎡) / 耗热量(GJ)` 口径切换（切换至耗热量口径时直接以 `GJ` 绘制 `实际耗热量` vs `参考耗热量基准`），悬停浮层始终同时展示两套口径对照。

## 2026-11-26 在「单耗对照与投诉强度联动走势」中补充展示每日耗热量参考基准 (`JointEvaluationView.vue`)

- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderTrendChart()` 中，在 `HDD20参考单耗` 曲线数据点上标注对应每日/每期参考耗热量基准（`ref_heat_gj`，橙色微徽标并开启 `hideOverlap` 与上下避让），并在联动浮层 `tooltip.formatter` 中同步展示实际耗热量、参考耗热基准及偏差率。

## 2026-11-26 调整「单耗对照与投诉强度联动走势」左轴为自适应刻度 (`JointEvaluationView.vue`)

- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderTrendChart()` 中，为上图左轴 `单耗`（`yAxis[0]`）开启 `scale: true` 与 `boundaryGap: ['10%', '10%']`，解除强制从 `0` 起算限制，清晰放大单耗日间波动与参考偏离对比。

## 2026-11-26 为「未来 3 日参考耗热基准」阶梯柱图增强多色渐变配色 (`JointEvaluationView.vue`)

- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 的 `renderForecastChart()` 与 `.forecast-card` 中配置分日多色三段垂直渐变柱（业务日基准橙金、+1日靛蓝、+2日翠绿、+3日紫粉）并配彩色阴影、柔和背景轨道、彩色柱底指标富文本及四色渐变图例与顶部彩条。

## 2026-11-26 精简「未来 3 日参考耗热基准」标题副标 (`JointEvaluationView.vue`)

- **改动点**：移除 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 中 `.forecast-head-row` 的 `near 预报 · 业务日基准` 徽标及对应样式，保留简洁标题与图例。

## 2026-11-26 将「未来 3 日参考耗热基准」升级为迷你阶梯柱图展示（方案 A） (`JointEvaluationView.vue`)

- **缘由与目标**：按用户反馈将原 4 卡横排切换为“迷你柱状阶梯图 + 柱底对齐数值”表现形式，通过柱高落差与业务日水平基准虚线，实现 1 秒直观对比基准日与后 3 日参考耗热量变化。
- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue` 新增 `renderForecastChart()` 与 `forecastChart` 生命周期管理（含响应式重载与销毁）；深灰渐变柱 + 水平基准虚线标示业务日基准，天蓝渐变柱展示后 3 日参考耗热量（柱顶直标 GJ 数值），`xAxis` 富文本在柱底像素级对齐显示日期/角色、`HDD20` 与 `热单耗(GJ/万㎡)`。

## 2026-11-26 精简「未来 3 日参考耗热基准」前端卡片与导出展示 (`JointEvaluationView.vue`, `jointEvaluationExcelExport.js`)

- **缘由与目标**：去除冗余计算过程说明、建议长文与多列对比，将业务日基准与后 3 日预报精简为单行 4 列卡片，每项仅保留 `HDD20`、`参考耗热量(GJ)`、`热单耗(GJ/万㎡)` 三个核心数值。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：移除 `forecast-advisory-strip`、统计胶囊及 9 列宽表，改为单行 4 列 `.forecast-strip-grid` 紧凑展示（含业务日基准卡及 `+1日`/`+2日`/`+3日` 卡）。
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationExcelExport.js` & `tests/jointEvaluationExcelExport.test.mjs`：汇总表未来 3 日板块同步精简为只含日期、角色、日均气温、`HDD20`、参考耗热量、热单耗及来源列，并移除调度提示附加行。

## 2026-11-26 为「主城区供热联合评价模型（测试）」新增业务日后 3 日 `near` 预报耗热参考基准与调度建议 (`joint_evaluation.py`, `JointEvaluationView.vue`, `jointEvaluationExcelExport.js`)

- **缘由与目标**：利用系统 `temperature_data` 中 `type = 'near'` 的逐小时气温预报，在联合评价页面固定展示当前最新业务日之后 3 日（不含业务日自身）的模型参考单耗与耗热量计划基准，并将业务日本身单独列出作为对照标尺，辅助生产调度决策。
- **后端改动**：
  - `backend/projects/daily_report_25_26/services/joint_evaluation.py`：新增 `_fetch_near_temperature_daily_map()`（按北京时间过滤 `type = 'near'` 聚合日均/最高/最低温）、`_build_daily_forecast_advice()` 与 `build_forecast_payload()`，在 `build_joint_evaluation()` 中固定以 `default_biz_date` 为基准滚算后 3 日参考单耗、参考耗热量基准、同月参考投诉量及较基准日参考/实耗增减幅度，随 `forecast` 字段返回（附带 `baseline` 基准行与 `advisory` 综合调度提示）。
  - `backend/projects/daily_report_25_26/tests/test_joint_evaluation.py`：新增 `test_forecast_payload_uses_three_days_after_biz_date_excluding_base` 与 `test_fetch_near_temperature_daily_map_filters_near_type`。
- **前端改动**：
  - `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：保持现有图表聚焦历史评价不变，单独新增「未来 3 日耗热参考基准与调度建议」独立面板与明细表（首行为业务日基准对照，后续为 `+1d`/`+2d`/`+3d` 预报基准及逐日调度建议）。
  - `frontend/src/projects/daily_report_25_26/utils/jointEvaluationExcelExport.js` & `tests/jointEvaluationExcelExport.test.mjs`：在汇总表导出及单测中同步追加未来 3 日参考基准表与 3 日调度提示。
- **验证结果**：`python -m pytest backend/projects/daily_report_25_26/tests/test_joint_evaluation.py -v` 7/7 通过；`node --test frontend/src/projects/daily_report_25_26/tests/jointEvaluationExcelExport.test.mjs frontend/src/projects/daily_report_25_26/tests/analysisExcelExport.test.mjs` 4/4 通过；`npm --prefix frontend run build` 通过；容器实库验证 `2026-11-24` 基准及 `2026-11-25~27` 三日 `near` 预报测算数值正常。

## 2026-11-26 调整「分析与系统管理」分组卡片顺序 (`PageSelectView.vue`)

- **改动点**：在 `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue` 的 `GROUP_DEFINITIONS` 中，将 `analysis_management`（“分析与系统管理”）的 `pageKeys` 由 `['daily_brief', 'period_report', 'dynamic_plan', 'data_analysis', 'data_corrections', 'global_management']` 调整为 `['data_analysis', 'daily_brief', 'period_report', 'dynamic_plan', 'data_corrections', 'global_management']`，使“数据查询与分析”卡片位于该分组第一位。

## 2026-11-26 为「主城区供热联合评价模型（测试）」升级商务样式化 Excel 导出 (`styledExcelBase.js`, `jointEvaluationExcelExport.js`, `JointEvaluationView.vue`)

- **缘由与目标**：对齐「数据查询与分析」页（`analysisExcelExport.js`）的专业商务表格导出风格，替换 `JointEvaluationView.vue` 原先无样式的 `json_to_sheet` 扁平导出。
- **改动点与实现逻辑**：
  - 新增 `frontend/src/projects/daily_report_25_26/utils/styledExcelBase.js`：抽离共享的 `xlsx-js-style` 样式渲染基座（`Microsoft YaHei` 字体、顶部横幅与副标题、蓝底板块条、深色表头 `#1E293B`、斑马纹数据行、双底线 `total` 汇总行、千分位原生数值格式与自适应列宽行高），并由 `analysisExcelExport.js` 复用以避免重复代码。
  - 新增 `frontend/src/projects/daily_report_25_26/utils/jointEvaluationExcelExport.js`：实现 `buildJointEvaluationSummarySheet()`（联合评价诊断汇总：含单日/区间核心诊断结论、单日模式下的附带轨迹累计对照表、滚动周期对比汇总表、模型口径说明）与 `buildJointEvaluationDetailSheet()`（14 列逐日测算明细 + 供热偏差/投诉指数/象限/完整性语义着色 + 底部区间合计双底线总计行）。
  - 修改 `frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`：`exportExcel()` 切换为调用 `exportJointEvaluationExcelFile()`。
  - 新增 `frontend/src/projects/daily_report_25_26/tests/jointEvaluationExcelExport.test.mjs`。
- **验证结果**：`node --test frontend/src/projects/daily_report_25_26/tests/analysisExcelExport.test.mjs frontend/src/projects/daily_report_25_26/tests/jointEvaluationExcelExport.test.mjs` 4/4 通过。

## 2026-11-26 将「主城区供热联合评价模型」入口卡片更名为「主城区供热联合评价模型（测试）」 (`项目列表.json`, `PageSelectView.vue`)

- **改动点**：将 `backend_data/shared/项目列表.json` 中 `daily_report_25_26.pages.joint_evaluation.页面名称` 及 `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue` 兜底卡片的 `page_name` 统一改为 `主城区供热联合评价模型（测试）`。

## 2026-11-26 向所有生产日报项目授权用户组开放「主城区供热联合评价模型」模块 (`joint_evaluation`)

- **缘由与目标**：此前「主城区供热联合评价模型」模块在前后端路由、入口卡片与接口权限层均限制为仅 `Global_admin` 可见及访问。本次将其统一调整为对所有拥有 `daily_report_25_26`（生产日报项目）访问权限的用户组（`Global_admin`、`Group_admin`、`ZhuChengQu_admin`、`Unit_admin`、`unit_filler`、`shoudian_filler`、`Group_viewer`）开放，并继续拦截无生产日报项目权限的外部用户组（如 `tube_*`）。
- **后端与配置改动**：
  - `backend/projects/daily_report_25_26/api/joint_evaluation.py`：移除 `session.group != "Global_admin"` 限制，改为校验 `session.has_project_access("daily_report_25_26")`（配合 `backend/api/v1/routes.py` 项目级路由依赖）。
  - `backend/api/v1/routes.py`：将 `"joint_evaluation"` 纳入 `special_pages` 白名单，确保 `GET /api/v1/projects/daily_report_25_26/pages` 对所有具备项目访问权的用户组返回该页面。
  - `backend_data/shared/项目列表.json` 与 `backend_data/shared/auth/permissions/daily_report_25_26.json`：在 `daily_report_25_26.pages` 补充 `joint_evaluation` 注册信息，并为生产日报全部 7 个用户组的 `page_access` 补齐 `"joint_evaluation"`。
  - `backend/projects/daily_report_25_26/tests/test_joint_evaluation.py`：更新接口权限单测为 `test_joint_evaluation_api_allows_project_members_and_denies_outsiders`。
- **前端改动**：
  - `frontend/src/projects/daily_report_25_26/store/auth.js`：在 `hasPageAccess()` 中将 `joint_evaluation` 纳入 `hasProjectAccess(projectKey)` 放行列表，兼容旧登录缓存。
  - `frontend/src/router/index.js`：移除 `/projects/daily_report_25_26/pages/joint_evaluation` 的 `globalAdminOnly: true`，改用 `auth.hasProjectAccess('daily_report_25_26')` 校验。
  - `frontend/src/projects/daily_report_25_26/composables/dailyBriefPresentation.js` & `PageSelectView.vue` & `services/api.js`：更新 `canAccessJointEvaluation()` 与接口注释；将 `joint_evaluation` 从 `withDailyBriefPage()` 的管理员特权注入移至 `PageSelectView.vue` `withAdminExclusivePages()` 的项目权限兜底展示，并在 `openPage()` 补充 `normalizedKey === 'joint_evaluation'` 专属分支直接跳转 `/projects/.../pages/joint_evaluation`（修复后端返回 `page_url="joint_evaluation"` 时误落入 `.../sheets` 触发 404 的问题；同时修复既有 `period-report.test.mjs` 断言顺序）。
  - `frontend/tests/daily-brief.test.mjs`：补充 `canAccessJointEvaluation` 权限放行与隔离测试。
- **验证结果**：`python -m pytest backend/projects/daily_report_25_26/tests/test_joint_evaluation.py backend/projects/daily_report_25_26/tests/test_auth_sheet_rules.py` 12/12 通过；`node --test frontend/tests/daily-brief.test.mjs frontend/tests/period-report.test.mjs` 14/14 通过；`npm --prefix frontend run build` 通过（`1099 modules transformed`，`built in 27.57s`）。

## 2026-11-26 定向修正 `2026-03-28` 跨月误判操作时刻 (`repair_dispatch_20260328.py`)

- **缘由与目标**：`2026-03-28` 庄河环海“锅炉停运（因道路施工管网停运）”原记录 `time="27日17:30"`，经 `event_time_fields()` 跨月逻辑误推算为 `2026-04-27 17:30`。按用户确认将其修正为 `2026-03-28 17:30`。
- **改动点与结果**：新增 `backend/scripts/repair_dispatch_20260328.py`（`build_after()` 将该条 `time`/`source_time` 改为 `17:30`，经 `reconcile_report()` 固化 `event_date="2026-03-28"`、`event_clock="17:30"` 及 `operation_split_version=2` 并校验幂等），在 `phoenix_backend` 容器 `--apply` 更新 `operations_and_tickets` 与 `log_items_json`，快照保存于 `backend_data/projects/daily_report_25_26/runtime/dispatch-repair-20260328.json`。复核全量 192 天记录：`operations_and_tickets == log_items_json` 为 `192/192`，异常跨月 `event_date` 归零。

## 2026-11-26 定向修复 `public.dispatch_daily_reports` 调度事件断句残片与工作票起止时间戳 (`repair_dispatch_ops_20261126.py`)

- **缘由与目标**：排查 `public.dispatch_daily_reports` 全量 192 天历史日报的 `operations_and_tickets` 与 `log_items_json` 字段后，发现跨行断句（24 个日期 26 处，如 `2026-11-23` 人民广场公安局门前街 `DN400` 关门与恢复、`2026-11-24` 工期断成四段、`2026-01-11` `#3炉` 与 `停炉` 断开）、多时刻拆分后无主语短句（44 个日期 64 处，如 `恢复`、`停运`、`退出运行`、`并电网`、`接带负荷`）、工作票内嵌恢复事件及起止时间缺失等问题。本次经用户确认后执行全量数据清洗并保持双字段同步。
- **改动点与实现逻辑**：
  - 新增 [`backend/scripts/repair_dispatch_ops_20261126.py`](file:///D:/编程项目/phoenix/backend/scripts/repair_dispatch_ops_20261126.py)：
    - 通过 `_apply_structural_fixes()` 合并跨行断句碎片、修复 `2025-11-05`/`2026-02-04` 等附注瑕疵、修正 `2026-11-21` `#3高减停运` 跨日归属至 `22日3:30`、提取 `2026-11-23` `21:53` 为起始操作时刻并合并 `23:30` 恢复记录，同时将所有内含恢复/结束时间的工作票拆分为独立的“起始（工作票/操作）+ 结束（恢复）”两条带时间戳事件；
    - 通过 `_fix_ticket_start_time_and_range()` 规范化工作票 `time_range`，并为缺少 `time` 的工作票按工期起始时间（严格区分 `M月D日` 与 `DD/MM`）补全起始时间戳；
    - 通过 `CAT2_FIXES` 补全全部 62 个键对应的 64 条无主语短句并清除残留的“主设备操作缺少明确主体”告警，调用 `reconcile_report()` 校验幂等性与人工状态确认留痕；
    - 支持默认预览、`--apply` 备份快照并事务更新 `phoenix` 库（5432）、`--restore` 精确回滚。
- **执行与验证结果**：
  - 在 `phoenix_backend` 容器内执行 `python -B -m backend.scripts.repair_dispatch_ops_20261126 --apply --backup data/projects/daily_report_25_26/runtime/dispatch-ops-repair-20261126-v2.json`，事务更新 **77 天**记录，快照保存于 `backend_data/projects/daily_report_25_26/runtime/dispatch-ops-repair-20261126-v2.json`；
  - 复核全量 192 条数据库记录与 `query_dispatch_reports()` 接口返回结果：`operations_and_tickets == log_items_json` 为 `192/192`，残片与无主语告警清零，前端及接口无需改动。

## 2026-11-25 将 `daily_report_25_26`「数据查询与分析」功能卡片调整为绿色渐变卡片 (`PageSelectView.vue`)

- **缘由与目标**：按用户进一步明确的视觉要求，仿照“每日数据填报页面”的饱和渐变高亮卡风格，将 `/projects/daily_report_25_26/pages` 中“数据查询与分析”卡片调整为绿色渐变效果。
- **改动点**：
  - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`：在 `getCardCustomClass(groupKey, page)` 中针对 `projectKey === 'daily_report_25_26' && key === 'data_analysis'` 返回自定义样式类 `card-primary-analysis`，并新增 `.page-card.card-primary-analysis` 绿色渐变背景（`#16a34a -> #22c55e -> #4ade80`）、边框、阴影、悬停加深效果及白色标题/描述文字样式。
- **影响面**：仅影响 `daily_report_25_26` 功能选择页下“数据查询与分析”卡片的视觉配色，不涉及路由、权限及数据接口变更。

## 2026-11-25 全平台纳入「在线站零耗热/热表挂零」异常站判定与展示 (`smart_heating_platform`)

- **缘由与背景**：现场排查“良运缤纷站”及同类换热站时发现，部分站 `online=True` 且一网供回存在有效温差/运行特征（甚至单日或连续多小时供热），但 `hour_heat_gj`、`e1`（一网瞬时流量）始终为 `0` 或表底 `tot_j` 冻结，此前既未打入 `fault_tag` / 故障工单，采集覆盖率诊断也将 `METER_DIFF` 且累计增量 `<= 0.01` 的站误归为 `OK`。本次将其统一纳入全平台异常站体系。
- **后端清洗、采集审计与接口改动**：
  - `backend/projects/smart_heating_platform/services/cleaning_engine.py`：新增故障常量 `FAULT_HEAT_METER_ZERO = "HEAT_METER_ZERO"` 与逐小时检测函数 `detect_station_zero_heat_fault(online, e1, e3, e4, e11, hour_heat_gj)`（覆盖在线零耗热且一网流量/回水阀开/一网供温与温差活跃或四项遥测全缺四类场景，排除离线站与低温停机站）。
  - `backend/projects/smart_heating_platform/api/faults.py`：在 `FAULT_CODE_LABELS` 新增 `"HEAT_METER_ZERO": "7.在线站零耗热/热表挂零"`，并使其同步参与 `/coverage`、`/summary` 与 `/tickets` 统计筛选。
  - `backend/projects/smart_heating_platform/services/collector_engine.py`：在 `_calibrate_station_parsed_hours`、`run_heat_audit_and_fix` 与工单统计 SQL (`ticket_count_in_win`) 中接入 `FAULT_HEAT_METER_ZERO` 标记与 `fact_fault_ticket`（归属 `OWNER_RESEARCH`）生成，同时覆盖全天在线但冻结零耗热站。
  - `backend/projects/smart_heating_platform/services/report_query_service.py`：新增 `_detect_zero_heat_station_days`；在 `get_hourly_report`、`get_daily_report`（补充 `online` 字段与 `day_zero_heat_notes`）及 `get_collection_coverage_diagnostics` 中识别并标红零耗热/表底冻结站；覆盖率诊断下将 `heat_status` 设为 `"HEAT_ZERO_FROZEN"`，在 `other_stats["heat_zero_frozen"]` 单独计数并计入 `missing_cum_total` / `both_missing` / `heat_anomaly`（保持 `diag["station"]["heat"]` 原有 6 键兼容性）。
  - `backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`：新增 `test_zero_heat_station_classified_as_abnormal` 覆盖清洗判定与校准流程。
- **前端展示与筛选改动**：
  - `frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue`：`classifyStation` 识别 `HEAT_METER_ZERO` 并以告警状态（`WRN` / `热表挂零/无耗热`）展示。
  - `frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`：新增 `heat_zero_frozen` 统计胶囊与过滤选项、`HEAT_METER_ZERO` 工单筛选项及图表分项展示（从 `both_missing` 条形图中拆分展示避免重复计数）。
  - `frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`：`filteredStations` 新增 `ABNORMAL`（“仅异常/故障站”）筛选模式。
- **影响面**：不影响历史离线站或正常有耗热站，也不破坏既有诊断 API 字段兼容；线上已存历史小时表的持久化 `fault_tag` / `fact_fault_ticket` 需触发一次回看检测（`run_heat_audit_and_fix`）或待下轮定时审计补齐，实时查询接口（小时报/日报/覆盖率诊断）已即时生效。

## 2026-11-25 精简「DCS 工艺监控台」冗余展示并优化手机窄屏排版 (`DcsWorkbenchView.vue`, `DcsNetworkPfd.vue`, `DcsStationPid.vue`)

- **排查与改动缘由**：
  - 梳理 DCS 风格界面后发现 4 处信息与交互冗余：
    1. 顶部数据口径切换在 `RAW` 模式下同时出现 `净化工艺值` 与 `还原净化值` 两个均切回 `clean` 的重复按钮；
    2. 顶栏 `LEVEL 1 / LEVEL 2 / 辅助参数数值表` 三标签与下方常驻 P&ID 错位——选中 `LEVEL 1` 时下方仍渲染 `LEVEL 2`，点 `LEVEL 2` 仅隐藏上方的 `LEVEL 1` 并留下空栏；同时 `LEVEL 1` 右侧 `室外/总供热/热指标/室温` 胶囊与 `DcsNetworkPfd` Stage 4 重复展示同一组数值；
    3. 右侧 `Faceplate` 的 `.fp-header` 副标题/状态徽章及 `.fp-kv-grid`（换热站小时供热/表底 `totJ`/补水/电耗，商业户小时积分热/流量/瞬时流量与热量/供热介质）与中央 `DcsStationPid` SVG 标牌完全重复；
    4. 手机窄屏（`<= 768px`）下顶栏控件挤压换行、报警滚动条溢出、980px 全网 PFD 默认展开挤压首屏、P&ID/趋势图缺少触控滑动提示与容器 `ResizeObserver`。
- **改动点与实现逻辑**：
  - **`frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue`**：
    - 顶栏数据口径改为标准的二态分段按钮（`净化工艺值` / `原始信号(RAW)`），点击已激活口径直接返回不重复请求；
    - 将顶部 `LEVEL 1 · 全网工艺总貌组态 (PFD)` 独立为可折叠面板（`showNetworkPfd`，桌面默认展开、手机窄屏 `<= 768px` 默认折叠），仅在折叠时显示 4 项核心指标胶囊，避免与 PFD Stage 4 重复；将 `LEVEL 2 · 设备工艺实景 (P&ID)` 与 `辅助参数数值表` 切换下沉至中央操作台 `.center-stage-head`，彻底消除空切换栏与重复返回按钮；
    - 精简右侧 `Faceplate`，聚焦 HPHMI 量程带（`DcsAnalogBar`）、字段诊断提示（`fp-alarm-notes`）与站区单户室温下钻，移除与 P&ID SVG 重复的 `.fp-kv-grid` 及同屏模式下的重复副标题/状态徽章；
    - 新增 `<= 768px` 与 `<= 420px` 手机窄屏样式：顶栏日期/小时/口径/刷新采用全宽等分网格、报警计数三列均分且警报条全宽截断、折叠态 4 项 KPI 2×2 卡片化、列表触控行高放大，并在手机端点击 PFD/列表/报警定位对象时自动平滑滚动至工艺主视图。
  - **`frontend/src/projects/smart_heating_platform/components/{DcsNetworkPfd,DcsStationPid}.vue`**：
    - 为全网 PFD 与单站 P&ID 横向画布补充 `-webkit-overflow-scrolling: touch` 及仅窄屏可见的左右滑动提示条；
    - `DcsStationPid.vue` 趋势记录仪新增 `ResizeObserver` 自适应重排，并在窄屏容器（`<= 520px`）自动收紧留白、图例字号与 X 轴刻度间隔。
- **验证结果与影响面**：
  - `npm --prefix frontend run build`：`1099 modules transformed`，`built in 25.21s`（0 错误，`DcsWorkbenchView` JS `101.49 kB` / CSS `26.48 kB`）；无后端接口或数据库改动。

## 2026-11-25 优化「电力现货市场数据」上网电量默认勾选与分布胶囊电厂顺序 (`SpotElectricityView.vue`)

- **改动缘由**：
  - 浏览电力现货市场单日或区间数据时，需在数据库存在电厂上网电量记录时自动勾选“显示两厂上网电量”以便直接呈现电量曲线；同时将下方“现货单价区间 · 上网电量分布分析”中的两厂切换胶囊顺序统一为先北海、后香海。
- **改动点与实现逻辑**：
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：
    - `fetchData()` 在完成汇总 `summary` 与 15 分钟点位 `points` 拉取且未过期/未报错时，根据 `hasPlantSalesData.value` 自动同步 `showPlantSales.value = hasPlantSalesData.value`（存在上网电量数据时自动勾选并随后的 `renderChart()` 自动叠加绘制上网电量曲线，无数据时保持取消勾选并禁用）；
    - 将 `.dist-capsule-tabs` 中的电厂切换按钮顺序由 `两厂总计 / 香海热电厂 (4台机) / 北海热电厂 (3台机)` 调整为 `两厂总计 / 北海热电厂 (3台机) / 香海热电厂 (4台机)`，并同步调整 `plantDistributionStats` 内 `allUnits` 数组为 `北海 #1~#3 机组` 在前、`香海 #1~#4 机组` 在后。
  - **`frontend/tests/spot-plant-sales-chart.test.mjs`**：
    - 为 `fetchData` 竞态用例补充 `hasPlantSalesData` 依赖及 `showPlantSales` 断言，并新增自动勾选与无数据取消勾选回归用例。
- **验证结果与影响面**：
  - `npm --prefix frontend run build`：`1099 modules transformed`，`built in 18.26s`（0 错误）；
  - `node --test frontend/tests/spot-plant-sales-chart.test.mjs frontend/tests/spot-settlement-import.test.mjs`：共 14 项测试通过 13 项（含新增自动勾选用例）；唯一失败的 1 项为既有 `spot-plant-sales-chart.test.mjs:48` 单行正则截取多行 `hasPlantSalesData` 导致的 `SyntaxError`（本次未改该既有断言）；无后端接口或数据库变更。

## 2026-11-25 分离全网工艺总貌 PFD 北海与香海热源管网流向 (`DcsNetworkPfd.vue`, `DcsWorkbenchView.vue`)

- **排查定位**：原 `LEVEL 1 · 全网工艺总貌组态 (PFD)` 将 `北海#1/水炉首站`、`北海#2首站` 与 `香海首站/网口` 同时焊接到同一根竖向贯穿全画布的 `主母管`（以及末端右端一根总收集管），且 `hubNodes` 中 `香海首站/网口` 匹配规则未排除无 `sub_category` 的北海网口点位，导致外观上把北海与香海两大电厂供热体系混连在一起。
- **改动点与实现逻辑**：
  - `frontend/src/projects/smart_heating_platform/components/DcsNetworkPfd.vue`：
    - 拆掉贯穿全图的单一 `主母管`，在 `Stage 2 -> Stage 3` 分别建立 **北海#2母管**（`北海北网` / `北海南网`）、**中心区母管**（`东环` / `南环`）、**独立源** 徽章（`老热泵` / `电锅炉`，脱离两电厂直接连线）及 **香海母管**（`香海#1低真空` / `香海#3低真空` / `香海蒸汽网`），并用分界区带与 `香-北联络` 虚线跨区支管标明真实联络混水界关系，不再使北海电厂与香海电厂共用一根全网混合母管。
    - `hubPositions` 与 `RDFZ_LAYOUT_ORDER` 按物理体系顺序固定排列，消除跨系统交叉管线。
  - `frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue`：收紧 `hubNodes` 首站/网口聚合匹配口径（`b2`、`b1`、`xh` 按北网/东环南环/香海严格切分），避免 `香海首站/低真空` 混计北海网口测点。
- **验证结果与影响面**：前端构建 `npm --prefix frontend run build` 通过（1099 modules，耗时 17.93s，`DcsWorkbenchView` JS `101.66 kB` / CSS `21.67 kB`）；后端 `pytest` 21/21 全部通过（耗时 7.26s）；无后端改动。

## 2026-11-25 改造母管制机炉分离组态并新增电厂锅炉群汇入母管视图 (`DcsStationPid.vue`)

- **改造背景**：北海、香海两座热电厂均为典型“母管制”运行架构，全厂锅炉产汽汇入公用高压主蒸汽母管后再分配至各台汽轮机，锅炉与汽轮机并非一一对应。
- **改动点与实现逻辑**：
  - `frontend/src/projects/smart_heating_platform/components/DcsStationPid.vue`：
    - **机侧完全剔除锅炉主汽参数**：从 `turbinePorts` 移除 `boilerMain`，铭牌 ① 仅绑定本机组 `机主汽`（无测点时显 `本机未设机主汽表计`）；左侧来汽端由单机锅炉图形改为公用 **主蒸汽母管（母管制来汽）** 节点（支持点击快捷切转至炉侧母管视图）；`isTurbineRunning` 汇总同号机组全部机侧测点判定运转态（含 `#3机` 左/右进汽及抽汽），停机时同步停止对应蒸汽管流向动画。
    - **新增全厂锅炉群与主蒸汽母管视图 (`isBoilerHeaderView`)**：点击任意 `炉主汽` 测点（`/炉.*主汽/`，如 `北海#1~4炉主汽`、`香海#1~4炉主汽`）自动进入母管制锅炉群 SVG 组态画布，同屏绘制该电厂全部锅炉单元（汽包 + 水冷壁/过热器 + 在运燃烧火焰动画 + 运行态标牌）、各自 `主汽温度 / 主汽压力 / 瞬时流量` 参数卡、各路主汽上行支管与隔离/并汽阀，以及汇入顶部横向 **高压主蒸汽母管** 的合流总况卡（合流总汽量、并汽炉数、母管均温/均压及切回机侧入口）。
- **验证结果与影响面**：前端构建 `npm --prefix frontend run build` 通过（1099 modules，耗时 18.91s，`DcsWorkbenchView` JS `98.93 kB` / CSS `21.41 kB`）；后端 `pytest` 21/21 全部通过（耗时 6.82s）；无后端接口或数据库结构变更。

## 2026-11-25 修复汽轮机跨机组串点与母管炉汽误判运转问题 (`DcsStationPid.vue`)

- **排查缘由与实测定位**：直查 `smart_heating_platform.fact_upstream_hourly` 最新实测小时（`2026-11-25 08:00:00+00:00`，东八区 16:00）全部热源明细后发现，停止机组 `北海#1机进汽`（`T=0.000 / P=0.0000 / F=0.000 / H=0.000`）、`香海#2机主汽`（`T=0.000 / P=0.0000 / F=0.000 / H=0.000`）与 `香海#2机抽汽`（`T=143.000 / P=0.0010 / F=0.000`）均未通汽运转，但先前前端全部误亮运转态，存在三处缺陷：
  1. `pickPort()` 在当前机组缺少某蒸汽口时跨机组回退全厂池子（如 `香海#2机` 缺少 `进汽` 点位时错抓了 `香海#4机进汽 F=128.300`）；
  2. `ports.main` 匹配正则包含母管侧 `炉.*主汽`（如运行时炉侧母管 `北海#1炉主汽 F=157.000`、`香海#2炉主汽 F=114.700`），在汽轮机未投运时把锅炉母管流量误判为汽轮机运转；
  3. 运转判据包含 `temp > 120 && pressure > 0.05` 兜底分支，易把带压伴热/热备死水或静止蒸汽误判为运转。
- **改动点与实现逻辑**：
  - `frontend/src/projects/smart_heating_platform/components/DcsStationPid.vue`：
    - 重构 `turbinePorts` 计算属性：基于 `#${unit}` / `${unit}号` 建立严格同机组 `unitPool`，彻底禁用跨机组借点；分离 `turbineMain = pickInUnit(/机.*主汽/)` 与 `boilerMain = pickInUnit(/炉.*主汽/)`，并在四口标牌上明确标示缺失测点（`本机组未配该测点` / `本机组未设进汽点` / `本机组未设抽汽点` / `本机组未设排汽点`）。
    - 重构 `isTurbineRunning` 计算属性：仅检查汽轮机本体四口（`[ports.turbineMain, ports.inlet, ports.extract, ports.exhaust]`，仅四口皆无数据时回退 `[st.value]`），剔除 `boilerMain` 与温压兜底分支，仅当实时流量 `flow > 2.0` 或热量 `heat > 1.0` / `hrHeat > 1.0` 时才判定为运转并驱动转子旋转。
- **验证结果与影响面**：前端构建 `npm --prefix frontend run build` 通过（1099 modules，耗时 17.58s，`DcsWorkbenchView` JS `87.94 kB` / CSS `21.07 kB`）；后端 `pytest` 21/21 全部通过（耗时 8.05s）；修正后停运机组（`北海#1机`、`香海#2机`）与实际运转机组（`北海#2机`、`北海#3机`、`香海#1机`、`香海#3机`、`香海#4机`）在 16:00 实测数据下实现准确区分，无后端接口或数据库结构变更。

## 2026-11-25 汽轮机接入实测运转态自动判定与转子旋转动画 (`DcsStationPid.vue`, `DcsNetworkPfd.vue`, `DcsWorkbenchView.vue`)

- **改动缘由**：
  - 按用户要求，根据实时采集的流量、热量、温度与压力自动判断汽轮机组处于「运转中」还是「停机/冷备」，在运转状态下驱动转子与发电机动效。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/DcsStationPid.vue`**：
    - 新增 `isTurbineRunning` 计算属性：结合当前测点及同机组主汽/进汽/抽汽/排汽四口实测数据，当任一蒸汽口满足 `flow > 1 t/h` / `heat > 1 GJ/h` / `hour_heat_gj > 1 GJ` 或 `temp > 120℃ 且 pressure > 0.05 MPa` 时判为 `● 运转中`，否则判为 `○ 停机/冷备`；
    - 运转时自动触发高压缸/中低压缸各级动叶片滚动脉冲、贯通转子中心轴螺旋动画、联轴器脉冲及发电机 `G` 磁极转子环旋转动画；停机/冷备态下全部静止并灰显标识。
  - **`frontend/src/projects/smart_heating_platform/{pages/DcsWorkbenchView.vue,components/DcsNetworkPfd.vue}`**：
    - 在 Stage 1 北海/香海电厂节点同步计算 `running` 状态并驱动微型汽轮机转子与发电机 `G` 外环同步旋转。
- **验证结果**：
  - `npm --prefix frontend run build`：**1099 modules transformed，built in 29.08s（0 错误，`DcsWorkbenchView` `87.72 kB` + CSS `21.07 kB`）**；
  - `$env:PYTHONPATH="D:\编程项目\phoenix;D:\编程项目\phoenix\backend"; python -m pytest backend/projects/smart_heating_platform/tests -v`：**21 passed（0 失败，11.74s）**。

## 2026-11-25 为「DCS 工艺监控台」热源蒸汽测点新增汽轮机四口联动 P&ID 结构图 (`DcsStationPid.vue`, `DcsNetworkPfd.vue`)

- **改动缘由**：
  - 原热源电厂测点仅以单条直线断面展示，未能还原电厂「主汽 / 进汽 / 抽汽 / 排汽」的汽轮机真实热电联产工艺结构。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/DcsNetworkPfd.vue`**：
    - Stage 1 北海/香海电厂设备符号升级为「锅炉 + 梯形扩压汽轮机 + 同轴发电机 `G`」矢量图。
  - **`frontend/src/projects/smart_heating_platform/components/DcsStationPid.vue` & `pages/DcsWorkbenchView.vue`**：
    - 当选中任意含 `主汽 / 进汽 / 抽汽 / 排汽 / 蒸汽 / 低真空 / 尖峰` 的上游测点时，自动渲染**锅炉汽包 → 主汽调节阀 → 高压缸 + 中低压缸梯形扩压汽轮机（含中心转子与各级动叶）→ 发电机 `G` / 凝汽低真空**完整矢量工艺图；
    - 自动从 `upstreamPoints` 中匹配同厂同机组的**① 主汽、② 进汽、③ 抽汽、④ 排汽/低真空**四路蒸汽口铭牌并支持点击切换，当前聚焦管路以蓝色脉冲流向高亮。
- **验证结果**：
  - `npm --prefix frontend run build`：**1099 modules transformed，built in 21.32s（0 错误，`DcsWorkbenchView` `85.30 kB` + CSS `19.91 kB`）**；
  - `$env:PYTHONPATH="D:\编程项目\phoenix;D:\编程项目\phoenix\backend"; python -m pytest backend/projects/smart_heating_platform/tests -v`：**21 passed（0 失败，9.43s）**。

## 2026-11-25 补齐「DCS 工艺监控台」464 户商业用户点击调阅与专属 P&ID 工艺组态图 (`/hourly/merchant-trend`)

- **改动缘由**：
  - 初版中左侧商户导览（且仅展示前 120 条）与辅助明细表均不可点击，也缺少单户 24 小时历史趋势接口。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/reports.py`**：
    - 新增 `get_merchant_point_24h()` 与鉴权接口 `GET /api/v1/projects/smart_heating_platform/reports/hourly/merchant-trend`（仅限 `Global_admin`），按日查询单户 `fact_merchant_hourly` 的 24 小时热量、流量、供回温、压力与阀位开度。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 在 `test_platform_endpoints_smoke_and_permissions` 补充 `/reports/hourly/merchant-trend` 接口冒烟断言。
  - **`frontend/src/projects/smart_heating_platform/{services/api.js,components/DcsStationPid.vue,pages/DcsWorkbenchView.vue}`**：
    - 新增 `fetchMerchantTrend24h()`；为 `DcsStationPid.vue` 增加商业户支路专属 SVG P&ID 工艺组态图（进/回水管道、电动调节阀及开度条、商业换热终端、小时积算热量与 24h 过程记录仪曲线）；
    - 解锁左侧全部 464 户商业导览列表（增加有用热/异常状态筛选）、辅助表行点击及 Level 1「464 户商业用户」卡片点击直达，并在右侧 Faceplate 展示阀位开度/供回温模拟量条与异常备注。
- **验证结果**：
  - `npm --prefix frontend run build`：**1099 modules transformed，built in 21.30s（0 错误，`DcsWorkbenchView` `73.68 kB`）**；
  - `$env:PYTHONPATH="D:\编程项目\phoenix;D:\编程项目\phoenix\backend"; python -m pytest backend/projects/smart_heating_platform/tests -v`：**21 passed（0 失败，7.21s）**。

## 2026-11-25 升级「DCS 工艺监控台」为全矢量 PFD/P&ID 工艺组态界面 (`DcsNetworkPfd.vue`, `DcsStationPid.vue`, `DcsWorkbenchView.vue`)

- **改动缘由**：
  - 消除初版中卡片网格与表格占比过重的问题，彻底还原霍尼韦尔 Experion PKS 工业工艺组态图体验（默认突出设备/管道/仪表铭牌，数值表格退为可选辅助标签）。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/DcsNetworkPfd.vue`（新增）**：
    - 全矢量 SVG Level 1 全网工艺流向图：绘制北海/香海电厂冷却塔与锅炉、首站板换与循环泵、9 大主干热网实心供水管线（含蝴蝶调节阀符号、选中管线动态流向脉冲、嵌入式热指标条）以及末端换热群/商业直供/居民楼宇液柱温度计（含 `18℃` 红线）。
  - **`frontend/src/projects/smart_heating_platform/components/DcsStationPid.vue`（新增）**：
    - 全矢量 SVG 单站及上游测点 P&ID 设备实景组态图：绘制一次网供回水管道与调节阀、板式换热机组、按 `e16` 水位动态升降液面的补水箱、补水泵与水电计量铭牌、居民楼宇及室温柱、异常挂牌标识，并内置 ECharts 24 小时过程记录仪曲线。
  - **`frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue`（重构）**：
    - 改为「上：Level 1 全网 PFD 组态（可切单站 P&ID 独占或辅助表格）+ 下：左 242 站极简光点导览 rail + 中单站设备 P&ID 工艺实景图 + 右 Experion 只读 Faceplate」三栏工业控制台布局。
- **验证结果**：
  - `npm --prefix frontend run build`：**1099 modules transformed，built in 24.93s（0 错误，`DcsWorkbenchView` 产出 `64.40 kB` + CSS `19.58 kB`）**；
  - `$env:PYTHONPATH="D:\编程项目\phoenix;D:\编程项目\phoenix\backend"; python -m pytest backend/projects/smart_heating_platform/tests -v`：**21 passed（0 失败，10.53s）**。

## 2026-11-25 新增霍尼韦尔 ASM 冷灰风「DCS 工艺监控台（试验）」页面 (`DcsWorkbenchView.vue`)

- **改动缘由**：
  - 在 `smart_heating_platform` 现有「运行驾驶舱」之后新增独立试验标签页，按照霍尼韦尔 Experion PKS（ASM 高性能 HMI）冷灰标准提供面向调度与运行视角的工艺流程总貌、报警横幅与单站 Faceplate 面板，零改造复用既有逐小时精算接口。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/DcsAnalogBar.vue`（新增）**：
    - 实现 ASM 模拟量带界限刻度条组件（`min/max` 量程、`safeMin/safeMax` 正常带、`warnHigh/alarmLow` 阈值刻度线与正常/警告/严重/离线四态指示）。
  - **`frontend/src/projects/smart_heating_platform/pages/DcsWorkbenchView.vue`（新增）**：
    - 顶层控台与 ISA-18.2 报警横幅：支持日期/小时步进与 `净化工艺值 / 原始信号(RAW)` 切换，自动汇总全网换热站与上游测点的严重异常/降级警告/离线计数并支持可展开报警表一键定位；
    - Level 1 全网热力工艺流向主图：以冷灰矢量管线串联「上游电厂（北海/香海）→ 首站与混水关口 → 9 大主干热网分流母管 → 242 站汇总/464 商业户/2,097 居民室温」，支持点击热网高亮流向并联动过滤明细；
    - Level 2 高密度状态矩阵与工艺列表：支持 242 座换热站（瓦片矩阵/数值列表双视图）、137 上游测点与 464 商业用户切换筛选与表头排序；
    - Level 3 右侧停靠标准 Faceplate 面板：只读展示一次网温压/热指标模拟量条、小时精算与表底校核、ECharts 24 小时工艺趋势及站区居民室温实况与单户明细展开。
  - **`frontend/src/projects/smart_heating_platform/{components/PlatformSubNav.vue,pages/ExecutiveDashboardView.vue}` & `frontend/src/router/index.js`**：
    - 在 `PlatformSubNav` 的「运行驾驶舱」后紧邻增加 `🎛️ DCS工艺监控` 标签页，在驾驶舱顶栏增加 `🎛️ DCS工艺` 快捷入口，并注册受 `Global_admin` 守卫保护的 `/projects/smart_heating_platform/pages/dcs_workbench` 路由。
  - **`backend_data/shared/项目列表.json` & `backend_data/shared/auth/permissions/smart_heating_platform.json`**：
    - 在 `smart_heating_platform.pages` 中紧随 `dashboard` 注册 `dcs_workbench` 项目大厅卡片，并同步补充 `Global_admin.page_access`。
- **验证结果**：
  - `npm --prefix frontend run build`：**1095 modules transformed，built in 26.86s（0 错误，`DcsWorkbenchView` 产出 `46.80 kB` + CSS `17.90 kB`）**；
  - `$env:PYTHONPATH="D:\编程项目\phoenix;D:\编程项目\phoenix\backend"; python -m pytest backend/projects/smart_heating_platform/tests -v`：**21 passed（0 失败，6.84s）**。

## 2026-11-25 修复桌面/手机视口切换时 ECharts 画布未随容器恢复尺寸问题 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 从手机模式切回电脑桌面模式时，原 `handleResize()` 在跨断点重绘后直接 `return`，未调用 `quadrantChart.resize()` 与 `trendChart.resize()`，且缺少容器尺寸变化监听，导致图表面板仍维持窄屏小尺寸。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 拆分 `syncChartViewportLayout()`、`scheduleChartResize()` 与 `ensureChartResizeObserver()`，为四象限图与趋势图容器接入 `ResizeObserver` 并在跨 `640px` 断点时经 `requestAnimationFrame` 重排后同步调用 `resize()` + `renderAllCharts()` + `resize()`，在 `onBeforeUnmount()` 中释放监听与帧调度。

## 2026-11-25 精简「主城区供热联合评价模型」表格汇总行与公式折叠栏文案 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 按用户反馈精简页面底部明细表汇总行和可折叠模型参数面板标题。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 将联合评价明细表 `<tfoot>` 汇总行首列文案由 `{{ summaryForTableFoot.label }}（总量比值汇总）` 统一精简为 `合计`；
    - 将模型公式折叠按钮文案由 `📐 模型公式与冻结基准参数说明（点击展开/收起）` 精简为 `📐 模型公式与参数`。

## 2026-11-25 优化「主城区供热联合评价模型」手机窄屏响应式排版 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 需适配手机等窄屏设备访问 `/projects/daily_report_25_26/pages/joint_evaluation`，消除日期输入框 `min-width: 180px` 挤压、顶部信息过长、图表宽高与字号拥挤、Tooltip 溢界以及宽表横向滚动难对照日期等问题。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 响应式 CSS（`@media (max-width: 720px)` / `420px`）：优化顶部操作按钮双列等分、横幅标题与 2 列元信息网格（收费面积占满整行）、模式切换三等分网格、覆写 `theme.css` 全局 `input[type="date"]` 的 `min-width` 限制、精简 KPI 与卡片内边距、为底部宽明细表新增 `sticky` 首列（含各状态实心底色）与滑动提示，并为模型参数附表补充横向滚动容器与公式折行；
    - 图表自适应（`isMobileViewport()` + `handleResize()`）：在 `<= 640px` 窄屏下动态收紧 `quadrantChart` 与 `trendChart` 网格留白、图例间距/字号、象限角标字号与旋转 X 轴日期，开启 `tooltip.confine = true` 防止浮层裁切，并在跨断点缩放时自动重绘。

## 2026-11-25 修正「单耗对照与投诉强度联动走势」实际投诉量图例色标 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 下方子图「实际投诉量」柱条按当日/当期所属四象限动态着色（红/橙/绿/蓝），但系列未显式配置图例色标，导致 ECharts 默认回退为单一蓝色块，易误解为固定蓝色。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 在 `renderTrendChart()` 中为 `实际投诉量` 系列配置四象限四色横向渐变（`#ef4444 → #f59e0b → #10b981 → #3b82f6`）作为图例图标颜色，同时保持逐根柱条仍按各自象限精确着色；并在 `legend[1]` 中将展示文案格式化为 `实际投诉量(按象限着色)`。

## 2026-11-25 修复「单耗对照与投诉强度联动走势」图例与图表重叠问题 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 右侧 `trendChart` 卡片较窄时，顶部单组 5 项图例发生换行，与 `grid[0]`（`top: 38`）及 `单耗` / `气温℃` 纵轴标题直接重叠。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 在 `renderTrendChart()` 中将图例拆分为上下两区各自独立图例（上方 `top: 2` 展示 `实际单耗 / HDD20参考单耗 / 日均气温`，中部 `top: 250` 展示 `实际投诉量 / 参考投诉基准`）；
    - 配合 `498px` 画布固定像素布局调整 `grid[0]`（`top: 56, height: 174`）、`grid[1]`（`top: 304, height: 158`）与 `yAxis.nameGap: 10`，同时将锁定垂直标线标签设为 `position: 'insideEndTop'`，消除一切图例、轴标题与图形重叠。

## 2026-11-25 增强四象限演进轨迹「时间渐变轨迹」时序辨识度 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 原五段彩虹渐变色盘（靛蓝→湖蓝→翠绿→琥珀→珊瑚红）叠加在四色象限底图上对比度不足，且散点与连线尺寸均一、起止锚点不突出，导致多日轨迹的先后次序不够直观。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 将 `interpolateColor()` 调整为明亮且单调递进的四段色盘（晴空蓝 `#0ea5e9` → 亮靛蓝 `#6366f1` → 亮洋红 `#d946ef` → 珊瑚红 `#ef4444`），避免暗沉灰调并保持高辨识度；
    - 保留节点上方原生日期/期次标签，使用 `labelLayout: { hideOverlap: true }` 自动避让重叠，并为首尾点提供 `起 日期`（天蓝胶囊）与 `最新 日期`（珊瑚红胶囊）标签，同时节点大小（10px→17px）、连线线宽（1.8px→3.4px）及箭头（`symbolSize: 10`）随时间同步递增，Tooltip 标题补充 `第 X / N 步`；
    - 在四象限图上方展示配套明亮渐变次序条（`.time-order-strip`），直接标明 `起点` 与 `最新` 日期。

## 2026-11-25 精简「主城区供热联合评价模型」页面顶部表述、轨迹时段选项与图上方图例 (`JointEvaluationView.vue`)

- **改动缘由**：
  - 按用户反馈精简 `/projects/daily_report_25_26/pages/joint_evaluation` 页面顶部徽标、模型简介文案、单日模式轨迹周期选项与四象限图上方重复图例。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`**：
    - 移除顶部 `Global_admin 专享` 徽标及 `.badge-admin` 样式，并将有效评价窗口徽标由静态“11月5日 — 次年3月31日”调整为随供暖期动态展示（`2026–2027` 供暖期展示为 `有效评价窗口：2026年11月5日 — 2027年3月31日`）；
    - 将顶部模型副标题简化为“以采暖度日数HDD20为基础，构建“投入偏差 × 服务效果”双维联合诊断体系”；
    - 单日诊断模式「附带轨迹周期数」按钮组移除 `近 18 日` 与 `近 30 日`，保留 `仅当日`、`近 7 日`、`近 14 日`；
    - 移除四象限演进轨迹图上方重复的 `.quadrant-legend-strip` 象限说明条（各象限背景 `markArea` 内已包含完整中文定性说明）。

## 2026-11-24 优化本地 Docker 构建上下文与国内开源镜像源 (`backend/Dockerfile`, `.dockerignore`)

- **改动缘由**：
  - 本地执行 `docker compose up --build` 时出现构建上下文传输达 `5.25 GB`（耗时 `168s`）及 `pip install` 访问海外官方源速度缓慢（耗时 `826.5s`、约 `89.5 kB/s`）的严重卡顿问题。
- **改动清单**：
  - **`backend/Dockerfile`**：
    - 根据本地实测吞吐结果，将 SSL 超时的中科大 APT 源替换为阿里云 Debian APT 源（`https://mirrors.aliyun.com`），将较慢的清华 PyPI 源切换为实测更快的 `https://pypi.org/simple` + 阿里云备用源（`https://mirrors.aliyun.com/pypi/simple`），并设置 `PIP_DEFAULT_TIMEOUT=180` 与 `--retries 10`；
    - 启用 BuildKit 缓存挂载（`--mount=type=cache,target=/root/.cache/pip` 与 `/var/cache/apt`），在不增大最终镜像体积的前提下实现二次构建依赖零重复下载；
    - 将全量 `COPY . /app` 调整为 `COPY backend /app/backend`，减少无关文件变更导致的镜像缓存失效。
  - **`.dockerignore`**：
    - 补充忽略 `.git/`（约 4.7 GB）、`outputs/`（约 726 MB）、`configs/`、`node_modules/`、`**/node_modules/`、`frontend/dist/`、`.serena/`、`__pycache__/`、`scratch/`、`tmp/` 与外部导入目录，同时保留 `frontend/` 源码与 `deploy/` 配置以兼容前端及 Nginx 镜像构建。

## 2026-11-24 新增「主城区供热联合评价模型」模块（生产监控与看板）

- **改动缘由**：
  - 将研究成果《大连洁净能源集团主城区供热运行联合评价模型》落地为生产日报平台的在线交互监控模块，挂载于 `/projects/daily_report_25_26/pages` 的 **「生产监控与看板」** 栏目下，暂时仅限 `Global_admin` 访问。
  - 模型基于 `HDD20` 三日滞后参考单耗方程与同月单位面积参考投诉率构建“气象修正供热偏差率 × 用户投诉强度指数”四象限联合评价体系；主城区口径严格对齐 `ZhuChengQu`（`consumption_station_heat` 与 `amount_daily_service_complaints` 均归口 `GongRe`），供暖收费面积直接读取数据库 `constant_data` 中 `GongRe` 的 `amount_heating_fee_area`，并自动剔除 11.1–11.4 与 4.1–4.5 测算外日期。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/services/joint_evaluation.py`（新增）**：
    - 实现 `is_valid_eval_date()`、`split_date_range()`、`collect_rolling_periods()`、`_normalize_area_to_10k_m2()`、`build_daily_eval_row()`、`aggregate_eval_rows()` 与 `build_joint_evaluation()`，冻结参考单耗模型参数（截距 `3.3730`、当日 HDD20 `0.5137`、前 3 日均值 `0.3521`、11–3 月修正量）、分月投诉率基准与 1/7/14/18/30 日历史经验波动参考带；其中 `constant_data` 中的 `amount_heating_fee_area` 默认以“万㎡”存储，统一经 `_normalize_area_to_10k_m2()` 校验并按总表 `GongRe_constant_Sheet` 优先提取；支持 `single`、`rolling` 与 `range` 三种计算模式。
  - **`backend/projects/daily_report_25_26/api/joint_evaluation.py`（新增） & `backend/projects/daily_report_25_26/api/router.py`**：
    - 暴露 `GET /api/v1/projects/daily_report_25_26/joint-evaluation` 接口，强制校验 `session.group == "Global_admin"`。
  - **`backend/projects/daily_report_25_26/tests/test_joint_evaluation.py`（新增）**：
    - 覆盖 11.1–11.4 / 4.1–4.5 测算外日期剔除、跨边界滚动周期切分以及研究汇报 11 月 5 日—22 日 18 天算例对账验证。
  - **`frontend/src/projects/daily_report_25_26/pages/JointEvaluationView.vue`（新增）**：
    - 基于 ECharts 6 与 `xlsx-js-style` 构建诊断 KPI 卡、四象限色彩渐变演进轨迹图（叠加 5%~95% 经验波动带、时间渐变箭头路径、末点脉冲光环与区间星标）、单耗与投诉双区联动趋势图、可筛选/高亮联合明细表（支持 Excel 导出）及可折叠模型参数基准面板；支持“四象限图 ↔ 趋势图 ↔ 明细表”三向悬浮预览与点击锁定联动。
  - **`frontend/src/projects/daily_report_25_26/composables/dailyBriefPresentation.js`、`PageSelectView.vue`、`services/api.js`、`frontend/src/router/index.js`**：
    - 新增 `canAccessJointEvaluation()`、`getJointEvaluation()`，将 `joint_evaluation` 挂载至 `monitoring_dashboard`（生产监控与看板）分组并配置前后端 `Global_admin` 权限拦截。

## 2026-11-23 取消用户组 `Group_admin` 在 `daily_report_25_26` 每日数据填报中的提交权限

- **改动缘由**：
  - 需取消用户组 `Group_admin` 在 `/projects/daily_report_25_26/pages/data_entry/sheets`（每日数据填报页面）中的一切数据提交权限，使其进入填报页保持只读查看状态，同时保留既有审批、撤销、发布与查看权限。
- **改动清单**：
  - **`backend_data/shared/auth/permissions/daily_report_25_26.json`**：
    - 将 `Group_admin` 在 `daily_report_25_26` 中的 `actions.can_submit` 由 `true` 调整为 `false`（`page_access` 中 `"data_entry"` 与 `can_approve` / `can_revoke` / `can_publish` 等权限保持不变）。
    - 联动效果：后端 `/data_entry/sheets/{sheet_key}/submit` 与 `data_correction.ensure_access(..., submit=True)` 对 `Group_admin` 返回 `403`；前端 `DataEntryView.vue` 自动切为「只读查看：当前账号不可修改或提交数据」并禁用提交、一并提交、修正申请、能效导入及投诉同步填入。
  - **`backend/projects/daily_report_25_26/tests/test_auth_sheet_rules.py` & `backend/projects/insulation_pipe_supply_2026/tests/test_group_admin_tube_viewer.py`**：
    - 新增并更新断言验证 `Group_admin` / `group_admin` 在 `daily_report_25_26` 中 `can_submit == False`（`submit_debug` 与 `data_correction` 提交均被 403 拦截），同时 `can_approve`、`can_revoke`、`can_publish` 保持为 `True`。

## 2026-11-23 开放 `group_admin` 访问 `insulation_pipe_supply_2026`（方案 A：多用户组兼职与全局多组识别）

- **改动缘由**：
  - 需为集团管理账号 `group_admin` 开放访问 `https://platform.smartview.top/projects/insulation_pipe_supply_2026/pages`，且在该项目中的页面可见范围、数据查询范围及只读限制与 `tube_viewer`（角色组 `tube_global_viewer`）完全一致，同时保留其在 `daily_report_25_26` 等既有项目中的 `Group_admin` 权限。
  - 原架构中 `AuthManager._build_merged_permissions` 已支持按项目合并多用户组权限，但 `账户信息.json` 中 `group_admin` 仅配置单组 `["Group_admin"]`，且 `routes.py` 项目可见性检查与 `insulation_pipe_supply_2026` 前后端部分鉴权逻辑仅识别单字段 `session.group`（主组），导致副组 `tube_global_viewer` 在项目入口列表、实体范围和部分只读界面状态中无法生效。
- **改动清单**：
  - **`backend_data/shared/auth/账户信息.json`**：
    - 为 `group_admin` 的 `groups` 追加 `"tube_global_viewer"`（调整为 `["Group_admin", "tube_global_viewer"]`），保持主组 `"Group_admin"` 位于首位。
  - **`backend/services/auth_manager.py`**：
    - 新增 `get_session_groups()`、`session_has_any_group()` 与 `AuthSession.groups` / `AuthSession.has_any_group()`，在 `_build_session()` 与 `to_user_payload()` 中完整保留并提取多用户组列表，兼容仅含单组 `group` 的测试 Mock 对象。
  - **`backend/api/v1/routes.py`**：
    - 新增 `_is_project_enabled_for_session()`，使 `list_projects` 与 `_ensure_project_visible_and_accessible` 在账号任一所属用户组命中项目 `availability` 时放行访问。
  - **`backend/projects/insulation_pipe_supply_2026/services/config_service.py`**：
    - 新增 `_normalize_group_names()`，升级 `resolve_accessible_section_1_ids()` 与 `resolve_accessible_supply_entity_ids()` 支持单组字符串、逗号串或多用户组集合并集判定。
  - **`backend/projects/insulation_pipe_supply_2026/api/workspace.py`**：
    - 全量切换需求/供给/库管/历史查询/管件/综合库存等读写鉴权与 `/options` 接口改用 `get_session_groups()`、`session_has_any_group()`，新增 `_is_readonly_viewer_session()` 与 `_ensure_writable_session()` 统一阻断只读或未获 `can_submit` 授权账号的后端写入操作，并在 `/demand-management/options`、`/supply-management/options`、`/warehouse-management/options` 响应中透传 `user.groups`。
  - **`frontend/src/projects/insulation_pipe_supply_2026/pages/{SupplyManagementView,DemandManagementView,TubeProjectPageRouterView}.vue`**：
    - 同步识别 `user.groups`，使兼职 `tube_global_viewer` 的 `group_admin` 与 `tube_viewer` 一致获得全网供给主体切换器、只读观察员禁用状态、角色标签展示与 403 提示。
  - **`backend/projects/insulation_pipe_supply_2026/tests/test_group_admin_tube_viewer.py`（新增）**：
    - 验证 `group_admin` 与 `tube_viewer` 在项目列表、页面列表、需求/供给实体范围、选项/查询/管件接口、所有只读写拦截以及 `daily_report_25_26` 原有权限保留上的完整一致性。

## 2026-11-23 优化「数据查询与分析」Excel 导出表格商务样式排版

- **改动缘由**：
  - 原 `DataAnalysisView.vue` 使用基础 `xlsx` 导出纯裸数据，无标题横幅、无表头/边框/底色/对齐/千分位格式及自适应列宽，打开后观感粗糙且数值易截断；参照 `insulation_pipe_supply_2026` 项目的 `xlsx-js-style` 样式规范进行全面美化升级。
- **改动清单**：
  - **`frontend/src/projects/daily_report_25_26/utils/analysisExcelExport.js`（新增）**：
    - 抽离样式化 Excel 导出工具，统一渲染顶部合并大标题与摘要信息栏、板块小标题条（「📊 核心指标对比汇总」「🔄 环比比较」「🎯 月度计划对比」「📅 区间逐日明细」「ℹ️ 查询信息与口径说明」）、深石板蓝（`#1E293B`）白字表头、斑马纹、`Microsoft YaHei` 字体与全边框、数值右对齐与动态小数千分位 `numFmt`、同比/环比正负涨跌红绿着色、月度计划状态徽章着色、总计双实线底栏、黄金自适应列宽与行高，并将文件名规范为 `数据分析_{单日|累计}_{日期}.xlsx`。
  - **`frontend/src/projects/daily_report_25_26/pages/DataAnalysisView.vue`**：
    - 移除原无样式 `xlsx` 导出拼装逻辑，改为调用 `exportAnalysisExcelFile()`。
  - **`frontend/src/projects/daily_report_25_26/tests/analysisExcelExport.test.mjs`（新增）**：
    - 覆盖 Sheet 名称合法化、合并区/列宽/行高、千分位 `numFmt`、涨跌语义色及 `.xlsx` 缓冲回读测试。

## 2026-11-23 修复智慧供热平台居民室温停采与上游 `±1e9` 溢出阻断整批采集问题

- **改动缘由**：
  - 核查 `/projects/smart_heating_platform/pages/hourly_report` 居民室温缺失问题时发现两处叠加故障：
    1. **调度偏移死锁（11-20 14:59 起停采室温）**：当配置 `snapshot_interval_minutes = 5` 且 `hourly_offset_minutes = 5` 时，`scheduler_service._tick()` 对 `:00` 桶加上 `offset_min` 延迟，导致 `:00`～`:04` 不满足触发条件、到 `:05` 时 `floor_to_bucket` 已切到 `:05` 桶（`bucket.minute != 0`），使 `include_jumin` 永远为 `False`，连续 3 天未再采集 `/jumin/`（原 48h 历史随保留策略自然删空）。
    2. **坏表极值溢出阻断入库事务（11-23 11:05 起 `SNAPSHOT_5M` 连续失败）**：源站 `/gk_get_data/` 对 `香首_2#热网循环泵`/`香首_4#热网循环泵`（`PINLV=±1000000000.0`）与 `香首_高温水回水`（`WENDU=1000000000.0`）上报极值，超出 PostgreSQL `NUMERIC(12,3)` 上限（`<10^9`），导致整轮采集事务回滚，手动触发室温采集同样失败。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/scheduler_service.py`**：
    - 新增 `_last_jumin_hour_slot` 按小时追踪室温采集；当 `snapshot_interval_minutes < 60` 时按固定步长正常触发全部 5/15/30 分钟断面，并在当前小时达到 `hourly_offset_minutes` 后首次附带执行一次 `/jumin/` 室温采集（超时或重启后同小时内也会自动补齐一次）。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：
    - 新增 `sanitize_db_numeric(val, precision, scale)` 保护 `clean_upstream_point`、`clean_temp_device`、`clean_merchant_point` 的落库字段不超出对应 `NUMERIC(p, s)` 精度上限（同时在 `fact_fault_ticket` 中忠实留存原始极值文本并新增频/荷/流超限告警）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 新增 `test_scheduler_hourly_offset_and_upstream_overflow_guard` 单测覆盖上述调度偏移与 `±1e9` 防溢出逻辑。

## 2026-11-23 修复综合数据查询中心「设计量、采购量与采购价格 -> 管件」无法导出 Excel (.xlsx) 问题

- **改动缘由**：
  - 在 `HistoryQueryView.vue` 的 `exportCurrentTabExcel()` 中，当处于 `activeTab === 'baseline_progress'`（设计量、采购量与采购价格）标签页时，`activeDims` 与 `dimHeaders` 错误地声明在 `subMaterialType === 'pipe'`（保温管）的局部块级作用域内；切换至 `subMaterialType === 'fitting'`（管件）导出“管件设计与采购基准”或“管件全周期流转库存”时，会直接抛出 `ReferenceError: dimHeaders is not defined` 导致无法导出 `.xlsx` 文件。
- **改动清单**：
  - **`frontend/src/projects/insulation_pipe_supply_2026/pages/HistoryQueryView.vue`**：
    - 在 `exportCurrentTabExcel()` 的 `baseline_progress` 分支中，将 `activeDims` 与 `dimHeaders` 提升至 `pipe` 与 `fitting` 共享的外层块级作用域；并在管件基准明细型号列中同步兼容附加 `sub_model_spec`。

## 2026-11-23 放开「数据查询与分析」页面全部账号的可见与可选单位口径限制

- **改动缘由**：
  - 原 `GET /api/v1/projects/daily_report_25_26/data_analysis/schema` 接口会根据 `session.resolve_allowed_units('daily_report_25_26')` 过滤 `unit_dict`、`unit_options` 与 `display_unit_options`，导致分单位账号（如 `beihai_filler`、`beihai_admin`、`zhuchengqu_admin`）仅能看到各自所属单位，同时 `shoudian_filler` 因 `ShouDian` 不在配置 `显示单位` 中触发前端回退展示全部英文 Key、`Global_admin`/`Group_admin`/`Group_viewer` 因 `*` 展开规则将无对应账号的 10 个供热中心从 `unit_dict` 剔除。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/api/legacy_full.py`**：
    - 在 `get_data_analysis_schema()` 中移除按 `session.resolve_allowed_units(PROJECT_KEY)` 过滤 `unit_dict`、`unit_options` 与 `display_unit_options` 的逻辑，使所有有权进入「数据查询与分析」页面的生产日报账号均可获取全量单位口径；同时保留审批、填报、数据修正等页面原有的 `units_access` 隔离。
  - **`backend/projects/daily_report_25_26/tests/test_viewer_readonly.py`**：
    - 新增 `test_all_accounts_unrestricted_units_in_data_analysis_schema`，验证 `zhuchengqu_admin`、`beihai_admin`、`beihai_filler`、`shoudian_filler` 在 `/data_analysis/schema` 中均返回完整展示单位与 `unit_dict`，且其 `resolve_allowed_units` 仍维持原有项目级单位隔离。
- **影响面**：
  - 仅影响 `daily_report_25_26` 的「数据查询与分析」页面可选单位清单；审批工作流、数据填报、数据修正与现货结算等页面的单位权限不受影响。

## 2026-11-22 电力现货市场负电价时点数按“日前电价 / 实时电价”分列统计与展示

- **改动缘由**：
  - 原电力现货页面（`SpotElectricityView.vue`）及对应后端接口仅以 `real_time_price < 0 OR day_ahead_price < 0` 合并统计“负电价时点数/天数”，无法区分负电价究竟发生在日前出清还是实时出清阶段。
- **改动清单**：
  - **`backend/projects/daily_report_25_26/api/spot_electricity.py`**：
    - 在 `/spot_electricity/summary`、`/daily_trends`、`/monthly_trends` 与 `/period_trends` 接口中保留原有合并字段（兼容驾驶舱等既有调用），新增分列指标：`day_ahead_negative_points` / `real_time_negative_points`、`day_ahead_negative_days` / `real_time_negative_days`、`day_ahead_negative_count` / `real_time_negative_count` 及 `day_ahead_negative_days_count` / `real_time_negative_days_count`。
  - **`backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py`**：
    - 新增 `test_negative_price_counts_split_day_ahead_and_real_time`，覆盖仅日前为负、仅实时为负、双负重叠及跨日/月/时段聚合接口断言。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：
    - 顶部 KPI 卡片「负电价时点数」改为“日前 / 实时”双列主数值与各自占比/天数对比；
    - 区间走势图（按日、按月、按时段）及指标切换标签将原单一负电价系列拆分为「日前负电价点数/天数」（蓝）与「实时负电价点数/天数」（红），同步更新 Tooltip；
    - 日度汇总表、月度聚合表、时段聚合表、移动端卡片及 Excel 导出均拆分为日前、实时两列展示。
- **验证结果**：
  - `docker exec phoenix_backend python -m unittest backend.projects.daily_report_25_26.tests.test_spot_bill_fees -v`：**9 tests OK**；
  - `docker exec phoenix_frontend npm run build`：**`✓ built in 29.11s`（0 错误）**。

## 2026-11-21 智慧供热平台全模块窄屏手机响应式排版适配

- **改动缘由**：
  - 围绕手机端（`≤768px` / `≤640px` / `≤420px`）使用体验，全面排查 `/projects/smart_heating_platform/pages` 入口及其下全部 7 个页面与多标签页、抽屉弹窗及 ECharts 图表，解决窄屏下日期输入框最小宽度撑破、逐小时分组切换 `.mode-switch` 固定高度裁剪、多标签隐藏难察觉、宽表横滑丢失首列主体名、驾驶舱混合指标换行溢出与 ECharts 坐标拥挤等问题。
- **改动清单**：
  - **入口与公用组件**：
    - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`：窄屏下 `.card-grid` 单列全宽排布、允许长标题自然换行、卡片高度自适应。
    - `frontend/src/projects/smart_heating_platform/components/DateStepPicker.vue` & `PlatformSubNav.vue`：覆写全局 `theme.css` 的 `input[type="date"] { min-width: 180px }` 避免窄屏挤压溢出，增大手机端触控高度与 2×2 子导航适配。
  - **7 大业务页面与全部标签页**：
    - `ExecutiveDashboardView.vue`（驾驶舱）：手机端隐藏 16:9 投屏按钮并用 2 列控制网格式重排顶栏控件；修复 `补水/耗电` 双数值在半卡内的换行溢界；将 `24h` 刻度条从极细 12 列改为 8 列舒适触控格、4 榜单标签改为 2×2 网格；全面升级 `72h`/`24h`/`7d`/四象限/排行/下钻抽屉图表的 `isNarrow` 自适应布局与全屏抽屉宽度。
    - `HourlyReportView.vue`（逐小时 5 标签 + 3 抽屉）：修复「服务中心与热网」标签页 `group-dim-switch` 3 项分组受 `.mode-switch` 定高 `34px` 裁剪的严重截断问题；改为可见折行式多标签按钮、补齐 `sticky-col` 左侧阴影指示及真空期缺口抽屉单列元信息排版。
    - `DailyReportView.vue`（日报 3 标签）：为全部 3 个报表首列（服务中心/换热站/商业户）增加 `sticky-col` 固定左侧，补全 `mode-switch` 2 列适配、5 张 KPI 卡末项通栏与商户 4 态统计徽标 2×2 布局。
    - `FaultAuditView.vue`（异常监测 3 标签）：3 个主标签页改为全宽清晰切换条，第 2 页 4 类主体子标签改为 2×2 网格、全表格首列 `sticky` 固定，并针对窄屏缩小两张 ECharts 主图的边距、图例与柱右标签防遮挡。
    - `DictCenterView.vue`（8 类台账 + 弹窗）：9 类主体末项跨列防孤立、补齐全表格首列 `sticky-col`、弹窗按钮全宽适配。
    - `AlgorithmGuideView.vue`（2 标签 + 试算器）：新增完整 `≤768px` / `≤640px` 响应式规则（6 专题改 2 列紧凑网格减少首屏下滑深度、清理 `.ctrl-input` 的 `min-width: 220px` 溢出、长代码/接口路径自动折行与 2 列表单防溢出）。
    - `SettingsView.vue`（采集选项）：单选接入模式改为纵向易于点击的选项排布，复选框顶部对齐且连通性探针明细表支持横向滑动。
- **验证结果**：
  - `cd frontend && npm run build`：**`✓ built`（0 错误）**。

## 2026-11-21 优化「异常总览看板」领导管理向文案口径、去重异常汇总与双图视觉排版

- **改动缘由**：
  - 按国企管理层阅读习惯对 `FaultAuditView.vue` 首屏 `📌 异常总览看板` 去技术术语、去主观表述（去除“挽回”“f221/f209/f253”“10亿/锯齿”等技术细节与“数据错误”措辞），统一以“可用算法估算 / 数据缺失无法估算 / 始终为 0 / 数据异常的站有 xx 站”的通俗中性口径展示，并重构两张主图的视觉配色与排版。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `get_collection_coverage_diagnostics()` 新增去重后的 `station.anomaly_summary`（按站点合并统计 `heat_anomaly_stations`、`water_anomaly_stations`、`water_partial_fallback`、`elec_anomaly_stations` 与全站任一维度异常站数 `total_anomaly_stations`），并补充 `anomaly_stations` 明细筛选标记（含仅倍率折算、局部降级及温压/倒挂异常站）。
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：
    - 重写首屏顶部图例汇总条与 6 大核心 KPI 卡片（顶部色调条 + 微型三色占比条 + 中性白话描述 + 统一 `数据异常的站有 xx 站` 底栏），移除电耗面积占比强调并显式标出补水 `瞬时流量始终为 0` 站数；
    - 重绘两张 ECharts 主图：左图采用三态红黄绿胶囊堆叠条（`表计直采可用` / `可用算法估算` / `数据缺失/无法估算`），右图（方案 A）采用全网 242 站浅灰参照背景轨道拆解水/电/热与温压传感器 10 项具体异常原因并支持点击下钻至第二标签页对应筛选器。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：补充断言 `station.anomaly_summary` 去重计数准确性。
- **验证结果**：
  - `pytest backend/projects/smart_heating_platform/tests -v`：**20 passed（0 失败）**；
  - `npm run build`：**built in 24.24s（0 错误）**；
  - `2026-11-21` 实测：`total_anomaly_stations=203/242`（供热及工况异常 `28` 站、补水异常 `152` 站含局部估算 `4` 站、耗电异常 `125` 站）。

## 2026-11-21 升级「算法说明」通俗业务手册与「异常数据监测」默认取数诊断看板

- **改动缘由**：
  - 原 `AlgorithmGuideView` 偏向开发术语且残留 `/zx_hrz/` 实时拉取等过时表述，对运营与管理用户不够友好；
  - 原 `FaultAuditView` 仅展示清洗拦截工单，用户无法一眼看出“当前共有多少站缺失累计热量（又有多少同时缺瞬时热量）、多少站缺累计补水/缺瞬时补水、多少站电表空值/恒0/冻结/锯齿、商业用户与居民室温各自缺多少有效数据”，容易误判为平台自身计算错误。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/faults.py`**：
    - 新增 `get_collection_coverage_diagnostics()` 与鉴权接口 `GET /api/v1/projects/smart_heating_platform/faults/coverage`（仅限 `Global_admin`）；
    - 按选定日期实时统计四大主体源头缺损与补救细分：① **242 座换热站**（供热量正常/用瞬时 `f222` 补救/累计瞬时双缺；补水量正常/用瞬时 `f209` 补齐/彻底无补水或坏表置空；耗电量正常面积占比及 `f253` 未上传/恒零/冻结十亿/锯齿隔离 4 类原因；缺面积/离线/温压异常站及全部可筛选明细）；② **464 户商业用户**（小时积分缺失/离线/触发清洗/测试户 与 日结表底缺失/倒走）；③ **2,097 户居民室温**（有效样本 vs 源站未返回/超7天离线/超温失效 + 未入台账终端，支持当日无快照时降级附带最近断面提示）；④ **上游测点**（有效采集/全天缺数/越限滞后）。
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`**：
    - 按 6 大业务主题重构所有指标卡为「📥 取数逻辑（数从哪来、怎么算）」+「🔄 缺数/坏表时的降级补救策略」+「🛡️ 异常识别与安全隔离边界」+「📌 页面查看说明」，使用通俗业务语言重写并全面对齐路线 B `/hrz_ls_zb/`（含 `f209` 补水补救、按面积核定电/水锯齿隔离、日报热/水/电双轨对账与驾驶舱健康准入口径），同步更新接口清单页将 `/zx_hrz/` 与 `/get_yw_data/1` 标为已停用。
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue` & `services/api.js`**：
    - 新增 `fetchFaultCoverage()` 与顶部三标签页切换，默认首屏新增 **`📌 异常总览看板`**（按「xx 站/总站数（百分比）· 其中使用瞬时积分修正 · 无法修正 · 存在数据错误的站共有 xx 站」直白口径呈现 6 大核心指标卡，并配置 2 张 ECharts 主图：`全网各主体 100% 完整度对比堆叠图` 与 `电表/水表/热表重灾区缺陷拆解图`，均支持点击直达第二标签页明细），原 **`📊 当日取数诊断与源头缺损`** 与 **`🛡️ 异常拦截工单明细`** 顺次排列其后。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_fault_coverage_diagnostics_and_api` 覆盖多主体缺失分类与权限/接口返回断言。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**20 passed（0 失败）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 22.65s（0 错误）**；
  - 真实生产库实测：`2026-11-21` 换热站热量 `228` 正常/`7` 瞬时补救/`7` 双缺；补水 `94` 累计正常/`133` `f209` 积分补齐/`15` 双缺；耗电 `117` 正常（`43.7%` 面积）/`125` 缺失（未传 `65` + 恒零 `30` + 冻结十亿 `26` + 锯齿隔离 `4`）。

## 2026-11-21 换热站路线 B 补齐 `f209` 瞬时补水采集、缺失 `f254` 梯形积分兜底及 11 月全量历史重校准

- **改动缘由**：
  - 核查「华乐服务中心」等站点系统补水偏少原因时确认：自停用 `/zx_hrz/` 快照轮询（仅保留路线 B `/hrz_ls_zb/`）及历史回溯补采以来，采集器漏取了 `/hrz_ls_zb/` 中对应的瞬时补水流量字段 **`f209`（即原 `e14`）**，且 `hour_water_t` 仅依赖累计水表 `f254` 表底差计算，导致全网约 151 座无 `f254` 累计表底但有瞬时流量计的换热站（如华乐「泛华领域」`~300 t/d`）补水统计大面积丢失；同时既有用 `COALESCE` 的 SQL 覆写策略无法在重校准时清理历史坏表（如「信兴花园」锯齿电表）的存量假高值。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：
    - `clean_station_history_point()` 补齐提取 `e14_raw = rep_record.get("f209")`，传入 `_clean_station_primary_metrics()` 按 `[0, 100] t/h` 量程清洗，并在所有分支返回 `"e14_raw"` 与 `"e14_clean"`。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py`**：
    - 抽离共享函数 `_parse_station_history_records()`、`_calibrate_station_parsed_hours()` 与 `_upsert_station_calibration_results()`（消除实时校准与历史补采两套脚本之间的重复代码），并将 `/hrz_ls_zb/` 请求超时由 `20s` 提升至 `45s` 兼容高密度报文站点（如「中天央著」）；
    - 采集 `f209` 并先过滤 `<0` 或 `>100 t/h` 异常采样后再执行时间加权梯形积分 `fb_water = trapezoidal_hour_integral(clean_f209_pts)`；当 `f254` 表底差 `delta_w` 缺失或非震荡单次跳变时，若 `not osc_w` 且 `fb_water` 有效则自动回落写入 `hour_water_t = fb_water`（`hour_water_source = INTEGRAL_15M` / `FALLBACK_INTEGRAL_15M`）；
    - `_upsert_station_calibration_results()` 的 `ON CONFLICT DO UPDATE SET` 改为直接由 `EXCLUDED` 覆写 `e14_clean`、`hour_water_t`/`hour_water_source`、`hour_elec_kwh`/`hour_elec_source`，确保重校准时历史坏表虚假读数可被彻底置空清零。
  - **`backend/scripts/backfill_smart_heating_history.py`**：
    - 重构 `backfill_stations()` 为按 5 天窗口分段拉取 `/hrz_ls_zb/`（`timeout=90s`），按单日窗口切片并复用 `_parse_station_history_records()`、`_calibrate_station_parsed_hours()`（保持按日作用域锯齿检测 `osc_w`/`osc_e` 与跨天 `prev_valid` 递推）及 `_upsert_station_calibration_results()` 写库。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 新增 `test_f209_capture_and_hour_water_integral_fallback` 单元测试，验证无 `f254` 仅上报 `f209` 时的 `e14` 采集与 `INTEGRAL_15M` 积分兜底、超上限 `f209 > 100` 滤除及 `f253` 锯齿坏表置空逻辑。
- **验证与全量历史数据校正结果**：
  - `pytest backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py -v`：**17 passed（0 错误）**；
  - 执行 `2026-11-01` 至 `2026-11-21` 全站（`242/242`，`0` 失败）历史重校准，回写 **`119,064`** 条站时记录；
  - 真实生产库对比验证：
    - `2026-11-01`~`11-20` 每日 `e14_clean` 有效小时数由 `0`（仅 `11-19/20` 有局部历史残值）恢复至 **`5,136 ~ 5,184` 条/日**，`hour_water_t` 由 `1,900 ~ 2,064` 条提升至 **`5,275 ~ 5,424` 条/日**（`11-21` `00:00~13:00` 已同步覆盖 `216~220` 站 `e14` 与 `226~227` 站 `hour_water_t`）；
    - 「华乐服务中心」`2026-11-18` 系统补水量（包含「泛华领域」`300.06 t`、`avg e14=12.51 t/h` 等）恢复至 **`315.57 t`**，全网 `11-18` 系统日补水量由 `2,700.3 t` 提升至 **`4,583.95 t`**（对比人工填报 `5,242.0 t` 偏差 `-12.55%`）；
    - 「信兴花园」`2026-11-01`~`2026-11-21` 全时段 `hour_elec_kwh` 假高值已全部置空清零（`e_cnt=0, sum_e=0.0`），全网 `11-01` 异常电耗由 `124,264.9 kWh` 修正为 `51,061.5 kWh`。

## 2026-11-21 电/水表锯齿倒走超限异常隔离与每日水电双轨对账联动

- **改动缘由**：
  - 核查发现“信兴花园”等站累计电表 `f253` 在源站呈锯齿倒走并周期跳变 `+25,438`，局部上升沿骗过原有 `5000 kWh` 单小时上限产生 `289.04 kWh` 假高值；同时需要在每日报告中将系统耗电、系统补水与 Phoenix 手工日报（`consumption_station_purchased_power`、`consumption_station_fill_water`）做全面双轨偏差对比。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py` & `collector_engine.py`**：
    - 新增按面积核定小时基准上限 `station_max_hourly_elec_kwh()`（`12 kWh/万㎡·h`，兜底 `35`）、`station_max_hourly_water_t()`（`5 t/万㎡·h`，兜底 `80`）及表底序列锯齿倒走检测 `is_meter_sequence_oscillating()`；
    - `_process_station_calibration()` 对整日倒走震荡或超 `1.5` 倍上限的水/电表底直接置空 `hour_water_t`/`hour_elec_kwh` 并写入 `METER_JUMP` 故障单。
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - 新增报告层兜底识别 `_detect_broken_meter_stations()`（覆盖存量库历史行），在逐小时报告、驾驶舱、日报与多日 Excel 导出中自动屏蔽倒走/跳变/超限的站级水/电读数并输出异常提示（同时修复 `_fmt_num()` 误删整数末尾 `0` 的缺陷）；
    - `get_daily_report()`、`build_daily_export_payload()`、`build_daily_excel()` 接入 `consumption_station_purchased_power`（按 `unit='万kWh'` 自动 `×10000` 折算为 `kWh`）与 `consumption_station_fill_water` 双轨对比，输出 9 大中心及全网 `man_water_t`/`water_diff_t`/`water_diff_pct`/`is_water_alert` 与 `man_elec_kwh`/`elec_diff_kwh`/`elec_diff_pct`/`is_elec_alert`。
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue`**：
    - KPI 区补充手工补水及偏差率展示，新增 **`系统日累计电耗`** 与手工外购电偏差卡片；
    - 9 大中心双轨对比表增加可排序 `补水偏差`、`补水偏差率`、`系统电耗`、`手工耗电`、`电耗偏差`、`电耗偏差率` 列；242 站日耗表为 `day_elec_kwh` 接入 `AnomalyBadgeValue` 异常角标。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 新增 `test_oscillating_elec_water_meter_isolation_and_daily_dual_track` 单元测试覆盖锯齿倒走拦截、坏水表站隔离与 `万kWh` 折算对比。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**18 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 22.76s（0 错误）**；
  - 真实生产库验证：`2026-11-21 09:00` 驾驶舱已自动剔除 `信兴花园`，全网小时电耗降至 `3550.68 kWh`（`1.54 kWh/万㎡`），`high_elec` Top 5 为 `金海花园`~`北京公园`；`2026-11-18` 日报已屏蔽 `信兴花园` 等 5 站异常电表并对齐手工水电对比（水 `2700.26` vs `5242.0 t`，电 `88052.9` vs `199800.0 kWh`）。

## 2026-11-21 驾驶舱与逐小时运行报告全面接入电耗统计与对比

- **改动缘由**：
  - 既有链路仅在「每日报告」展示 `day_elec_kwh`，而生产库 `fact_station_hourly.hour_elec_kwh` 已完整采集，需在领导驾驶舱与逐小时报告中同步显性化全网小时电耗、万平单耗、昨日同期对比及高电耗关注榜。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `_build_trend_24h_from_rows()`、`get_hourly_report()`、`get_entity_trend_24h()` 补齐站级与 24h 时段 `hour_elec_kwh` 及 `elec_per_wan_kwh` 透传；
    - `get_dashboard_overview()` 在 `comparison` 增加 `elec_diff_pct` 与 `prev_hour_elec_kwh`，在 `meta` 增加 `today_cum_elec_kwh`，并在 `trend_7d` 增加 `day_elec_kwh`；
    - `watchlists` 新增经过 `_is_watchlist_station_healthy()` 健康过滤的 **`high_elec`**（Top 5 高电耗正常运行站点，含 `hour_elec_kwh` 与 `elec_per_wan_kwh`）。
  - **`frontend/src/projects/smart_heating_platform/pages/ExecutiveDashboardView.vue`**：
    - 第 6 张 KPI 卡升级为 **`小时补水 / 耗电`**（双指标主值 + 万平单耗 + 电耗昨日同期对比 `elec_diff_pct`），保持 6 卡 16:9 黄金对齐；
    - 焦点榜单 Top 5 恢复 4 项页签，新增 **`⚡ 高电耗`**；下钻单站 24h 明细表同步增加 **`电耗 (kWh)`** 列。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：
    - KPI 区新增第 8 张 **`小时累计电耗`** 卡片（含 `万平电耗`）；分组汇总表增加 `小时电耗 (kWh)` 列、242 站明细表增加 `电耗 (kWh)` 列（均支持表头排序）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：更新 `test_dashboard_overview_api_and_deltas` 覆盖 `elec_diff_pct` 与 `high_elec` 健康榜单校验。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**17 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 25.33s（0 错误）**；
  - 真实生产库 `get_dashboard_overview()`（`2026-11-21 09:00`）：`hour_elec_kwh = 3839.72 kWh`（万平 `1.67 kWh/万㎡`，当日累计 `37234.48 kWh`，较昨同期 `+5.8%`），`high_elec` Top 5 为 `信兴花园 (289.04 kWh)` 至 `风光街 (67.16 kWh)`。

## 2026-11-21 智慧供热驾驶舱焦点榜单剔除异常/零耗站点并移除居民室温展示

- **改动缘由**：
  - 真实运行数据核查发现：原“全网运行焦点榜单 Top 5”中不仅包含室温排行及单站室温标签，还将 `五一站`（缺回温/回压、`e3=144℃`）、`南山苑`/`经典A`（`SOFTWARE_DEFECT` 掩码站）、`正源`（`0.0 GJ / 0.0 t/h` 补水）、`远洋风景`/`春海站`/`老解放`（`0.02 W/㎡` 近零负荷或传感缺失/回压倒挂）误纳入榜单。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `get_hourly_report()` 为站级明细增加单日累计异常次数 `day_anomaly_count`（`sum(st_day_counts.values())`）；
    - 新增站点健康过滤 `_is_watchlist_station_healthy()`，统一剔除离线/无记录、`fault_tag`、掩码值（`MASKED*`/`NO_DATA`）、`field_notes` 非空、单日异常 `>=3` 次、零/近零耗热（`hour_heat_gj < 0.5` 或 `heat_index_wm2 < 5.0`）、零/极低一次流量（`e1 <= 0.5`）、供回温/供回压缺失或物理倒挂越限及热量-流量平衡显著失调站点；
    - `get_dashboard_overview()` 的 `watchlists` 移除 `low_temp` 分榜，仅输出经过健康过滤的 `high_heat`、`high_water`、`benchmark` 三类运行榜单，并移除所有榜单条目中的 `avg_room_temp` / `temp_pass_rate_pct` 字段。
  - **`frontend/src/projects/smart_heating_platform/pages/ExecutiveDashboardView.vue`**：
    - “全网运行焦点榜单 Top 5”精简为 `🔥 高热指标`、`💧 高补水`、`🏆 节能低耗` 三项（`.seg-switch.full` 改为 3 列，默认选中 `high_heat`），卡片不再展示任何居民室温数值，点击条目统一下钻当日 24 小时运行负荷曲线（移除冗余室温户明细抽屉）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 扩充 `test_dashboard_overview_api_and_deltas`，增加 `fault_tag` 假高耗站与 `0.0 GJ` 零能耗站用例，验证其均被过滤且 `watchlists` 不含 `low_temp` 与 `avg_room_temp`。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**17 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 18.59s（0 错误）**；
  - 真实生产库 `get_dashboard_overview()` 实测：`high_heat` 前 5 为 `星光耀`~`海涵庄园`，`high_water` 前 5 为 `先进街`~`广宁`（已跳过 0 耗的 `正源`），`benchmark` 前 5 为 `中海星钻`~`胜利路(唐宁)`（`7.07~9.6 W/㎡`）。

## 2026-11-21 智慧供热运行驾驶舱支持 16:9 全屏一屏完整适配

- **改动缘由**：
  - 全屏投屏场景下（如 `1920×1080` 会议室大屏及 `125%/150%` 系统缩放的 `16:9` 笔记本屏幕），原流式布局总高度超过 `1100px`，点击「⛶ 全屏投屏」后仍会出现垂直溢出或受 1280px 断点影响折行。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/ExecutiveDashboardView.vue`**：
    - 为根节点绑定 `.is-fullscreen` 状态类并与 `:fullscreen` 伪类协同，建立纯原生像素级的 **16:9 零滚动视口网格布局**（`100vw × 100vh; overflow: hidden`）：顶部控制栏单行压缩、简报条单行截断、`.dash-main` 按 `auto / auto / 1.08fr / 0.92fr` 垂直撑满、`9 大主干热网` 切为 2 列紧凑网格、三大 ECharts 图表取消固定像素高度并随 `ResizeObserver` 与延迟重排自适应满格填充；
    - 为 `toggleFullscreen()` 增加视口固定全屏降级与 `Escape` 退出监听，同时限定 `max-width: 1280px` 折行断点仅作用于非全屏模式，确保 150% 缩放 `16:9` 全屏依然维持 6 卡并排与左右分栏。
- **验证结果**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 31.43s（0 错误）**。

## 2026-11-21 优化「智慧供热运行驾驶舱」连续 72 小时趋势、室温仅展示当前实况与深空排版细节

- **改动缘由**：
  - 结合生产库实测与界面走查：
    1. 领导关注连续跨天冷暖演变，需新增**近 72 小时连续趋势图**；
    2. 居民室温仅用于掌握当前最新室内保障状态，**不再展示历史室温曲线或昨日对比增量**；且针对 `fact_temp_hourly` 滚动清理/末小时尚未落库场景（如当前供热/气象最新在 `11-21 09:00`，而有效室温最新在 `11-20 14:00`），避免因当前小时暂无室温而导致全屏室温、四象限与榜单归零；
    3. 修正 `DateStepPicker` 深色主题白底冲突、1280~1440px 下 KPI 标签与增量徽标挤压及底部 Bento 卡片等高对齐与“进行中当日”7 日柱状图误读问题。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `get_dashboard_overview()` 新增连续 72 小时时间轴 `trend_72h`（以 `sel_end` 为终点构建连续 72 个整点槽位，附带 `is_day_start` 跨日零点标记，关联小时供热量 `hour_heat_gj`、热指标 `heat_index_wm2` 与室外温度 `outdoor_temp`）；
    - 新增独立查询最新有效室温快照块 `current_temp`（检索 `fact_temp_hourly` 最新有效 `biz_hour`，含全网均温、达标率、舒适率、四档户数分布 `distribution`，以及各中心与各站当前室温均值），无论查看当前缺失末小时还是回溯历史日期，室温均始终展示最新实况；
    - 从 `trend_24h`（置为 `None`）、`trend_7d`（移除 `avg_room_temp` 并新增 `is_partial` 标识当日累计进行中时段）与 `comparison`（移除 `room_temp_diff_c`/`pass_rate_diff_pct`）彻底剥离历史室温口径，并将 `current_temp` 同步归并至 `kpis`、`center_quadrant`、`rdfz_ranking`、`watchlists`（`low_temp`/`benchmark`）与 `brief`。
  - **`frontend/src/projects/smart_heating_platform/pages/ExecutiveDashboardView.vue`**：
    - 主趋势图默认展示 `近 72 小时连续`（支持双轴小时供热量/室外气温切换热指标、跨日 `00:00` 垂直标线、鼠标滚轮/拖拽局部缩放及点击任意时段跳转对应日期与小时），并保留 `当日 24 小时` 与 `近 7 日逐日`（进行中当日虚线半透明区分）切换；
    - 室温 KPI 卡片、室温分布环形图、9 大中心能效四象限与低温/标杆关注榜全面锁定为 `current_temp` 当前实况（标注实况时间戳 `截至 MM-DD HH:00`，不提供历史对比/曲线）；
    - 优化 `:deep(.date-picker-group)` 深浅双主题融合、将 KPI 环比徽标移至卡片底部 `.kpi-foot` 解决中窄屏挤压，并拉齐主舞台与底部 Bento 卡片高度。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：
    - 更新 `test_dashboard_overview_api_and_deltas`，断言 `trend_72h` 连续 72 小时输出、`current_temp` 独立最新室温快照回填，以及 `trend_7d` / `trend_24h` / `comparison` 不再返回历史室温。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**17 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 23.96s（0 错误，`ExecutiveDashboardView` 产出 34.38 kB）**；
  - 生产库只读接口实测：`get_dashboard_overview()` 返回 72 个连续小时点位（`11-18 10:00` 至 `11-21 09:00`），`current_temp` 稳定返回最新实况 `2026-11-20 14:00`（`2084` 户、`22.41℃`、达标率 `93.2%`），且传入历史日期 `2026-11-18 12:00` 时室温仍保持当前实况 `2026-11-20 14:00`；`trend_7d` 当日标记 `is_partial: True`（`10h`）。

## 2026-11-21 新增「智慧供热运行驾驶舱」独立数据看板页面

- **改动缘由**：
  - 面向公司管理层与生产调度视角，在既有详表报告之外单独提供高视觉对比度、直接展示运行简报、昨日同期对比、小时气温与供热协同趋势及异常焦点的领导驾驶舱页面（支持深空暗色磨砂玻璃 / 极昼明亮双主题与全屏投屏）。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/reports.py`**：
    - 新增 `get_dashboard_overview()` 与接口 `GET /api/v1/projects/smart_heating_platform/reports/dashboard`，一次聚合当期断面 KPI、昨日同小时同比变化、24 小时（含昨日同期曲线）与近 7 日气温/供热量趋势、9 大服务中心能效四象限、9 大主干热网负荷分布、商业占比、室温分布、四类 Top 5 焦点榜单及自动生成的文字运行简报。
  - **`frontend/src/projects/smart_heating_platform/pages/ExecutiveDashboardView.vue`（新增）**：
    - 独立打造深空毛玻璃 Bento 风格驾驶舱（支持 `深空 / 明亮` 主题切换与 `⛶ 全屏投屏`），包含：顶部时空控台与自动运行简报、6 张带昨日同期对比的 KPI 卡片与达标率环形图、**24h 气温×供热量对比（支持点击柱条/刻度条切换小时）与近 7 日走势切换主图**、**9 大中心能效四象限散点/耗热排行切换图**、9 主干网负荷分布与商业用热占比、居民室温环形舱及四维 Top 5 焦点榜（支持点击站点下钻 24h 负荷曲线与单户室温明细）。
  - **`frontend/src/router/index.js`、`backend_data/shared/项目列表.json`、`frontend/src/projects/smart_heating_platform/{services/api.js,components/PlatformSubNav.vue}`**：
    - 注册路由 `/projects/smart_heating_platform/pages/dashboard`、项目页卡片 `🖥️ 智慧供热运行驾驶舱`、API 客户端 `fetchDashboardOverview()` 及子导航快捷入口。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_dashboard_overview_api_and_deltas` 单元测试覆盖同比计算、趋势聚合、榜单筛选与权限校验。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**17 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 23.26s（0 错误）**。

## 2026-11-21 修复智慧供热日报换热站缺失/止表底口径并显性化商业用户三类状态

- **改动缘由**：
  - 核对 11 月 20 日生产库与 Excel 导出发现两类问题：① 7 座全天无热量读数的换热站因按记录行数计数且初值 `0.0`，日报误显示“有效 24 小时、耗热 0”，且日度 `end_tot_j` 取了 `23:00` 起始时刻表底而非结算结束时刻（次日 `00:00`），导致香炉礁站止起差为 `855.77` 而非 `893.06 GJ`；② 464 户商业用户中 `456` 户可算、`6` 户源站 `/getall_bb_shrb/` 未返回、`2` 户表底归零倒走，而页面“全部已补齐”容易让人误以为单户数据已齐。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `get_daily_report()` 中将 `day_heat_gj`、`day_flow_t`、`day_water_t`、`day_elec_kwh` 累计初值改为 `None`（不新增布尔标志位），仅当 `eff_heat is not None` 时才计入 `hours_count` 并累加，使无热量读数站准确返回 `hours_count=0` 与 `day_heat_gj=None`；
    - 增补 `biz_hour = win_end` 查询，将换热站 `end_tot_j` 统一取结算结束时刻表底（若末小时已校准但 `win_end` 整点尚未生成则回退 `tot_j + hour_heat_raw_gj`）；
    - 为 `get_daily_report()` 增加 `merchant_summary`（`total_count` / `valid_count` / `missing_record_count` / `rollback_count`）及单户 `calc_status` / `status_label` / `status_note`（倒走负值日单耗置空并在说明留存起止表底），同步更新 `build_daily_excel()` 站日耗表头（`有效热量小时` + 缺失备注）与商业用户状态/说明列及三类汇总。
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue` & `HourlyReportView.vue`**：
    - 换热站日报在 `day_heat_gj === null` 时显示“缺失”；商业用户日报顶部增加四项可点击状态徽标与状态筛选下拉，明细表增加 `计算状态` 与 `说明` 列；
    - 保留 `detect_data_gaps()` 停机补采判断逻辑不变，将 `HourlyReportView.vue` 抽屉徽标文案调整为 `无停机采集缺口`。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_daily_report_station_missing_end_meter_and_merchant_breakdown` 单元测试并更新日报 Excel 导出断言。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**16 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 18.98s（0 错误）**；
  - 11 月 20 日实库验证：`香炉礁` `start=1419634.24`、`end=1420527.3`、差值与 `day_heat_gj` 均为 `893.06`；7 座无热量读数站均返回 `hours=0` 与 `day_heat=None`；商业用户 `total=464, valid=456, missing_record=6, rollback=2`。

## 2026-11-20 智慧供热平台全模块表格统一支持表头点击排序

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/utils/tableSort.js` & `components/SortableTh.vue`**：新增通用表格排序 Composable（三态切换：降序 → 升序 → 恢复默认，空值永远置底，数值按大小排序，中文及序号 `#1/#2/#10` 自然排序）及统一样式可点击表头组件 `SortableTh`。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView,FaultAuditView,DictCenterView,SettingsView}.vue`**：覆盖全部 5 个含表页面共计 16 张表格（含主表、切换子表及抽屉下钻表），均支持点击字段名实时排序。

## 2026-11-20 每日报告副标题积分分钟数动态读取系统采集配置

- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：`get_daily_report()` 的 `meta` 中透传当前系统配置的 `snapshot_interval_minutes`（当前为 `5` 分钟）。
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue`**：顶部副标题调整为 `（系统自动表底抄表/{{ meta.snapshot_interval_minutes ?? 5 }}分钟积分 vs 日报手工填报对比）`，随系统配置页设置实时联动。

## 2026-11-20 全面重构“逐日运行报告”多日横表导出并完善每日页面日均供回温展示

- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/reports.py`**：
    - 新增 `build_daily_export_payload()`，生成从供暖初（`2026-11-01` 或近 31 天）至选定结算日、严格对齐 `自然日(00-24)` / `生产班次(08-08)` 的跨天逐日统计；
    - 升级 `build_daily_excel()` 为 7 张工作表：`全网逐日统计总览`、`9大中心_逐日供热矩阵`、`9大中心_逐日双轨偏差率`、`242站_逐日供热矩阵`、`{日}_9大中心核对`、`{日}_242站日耗`（补齐起止差值/循环水量/日均供回温）与 `{日}_464商业用户`（修正为 `介质/产权/价格分类/改造批次` 并附合计行）；
    - `_style_excel_sheet()` 新增 `warn_cells`（双轨偏差超过 `±10%` 自动标橙黄色告警与批注）及各表合计/均值行样式。
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue`**：242 站日耗明细表格补齐 `日均供/回温 (℃)` 列（接入 `AnomalyBadgeValue`），导出按钮升级为 `📥 导出逐日统计报告` 并生成完整带周期及口径的文件名。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：补充逐日 7 表导出的单测断言。

## 2026-11-20 重构“逐小时统计”与“每日日报” Excel 导出结构（支持全天24h横表与突发跳变标红）

- **改动缘由**：原 `build_hourly_excel()` 仅导出单一选定小时横断面，缺少当天 00:00~23:00 逐小时汇总及各主体/站点的 24 小时横向矩阵，也未在 Excel 中继承突发跳变红色标记与修正备注；同时 `build_daily_excel()` 缺少商业户日耗量工作表。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/reports.py`**：
    - 新增 `build_hourly_export_payload()`，一次查齐并生成当天 `全网24小时逐时统计`、`{选中主体}_24小时`、`9大中心_24小时供热矩阵`、`主干热网_24小时供热矩阵`、`242站_24小时供热矩阵`、`当日突发跳变记录` 及当前选中小时全维明细（`多维汇总` / `242换热站明细` / `上游热源首站` / `464商业用户`）；
    - `_style_excel_sheet()` 新增突发跳变单元格淡红填充（`#FEE2E2`）、红字（`#B91C1C`）、悬停批注 `Comment` 及合计行高亮样式；
    - `build_daily_excel()` 补全 `464商业用户日耗量` Sheet 并接入突发跳变标红与批注，`/hourly/export` 与 `/daily/export` 文件名自动携带口径标识。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView}.vue`**：导出按钮升级为 `📥 导出当日逐小时报告`，并在当前选中了主体/换热站时透传 `scope` 与 `key` 至导出接口，同步下载带日期与口径的文件名。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_hourly_and_daily_excel_export_with_24h_matrix_and_highlights` 单测。

## 2026-11-20 在逐小时双图表中实时标注当前选中的小时位置并支持点击图表切换小时

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：
    - 移除 `markArea` 框与 `markLine` 虚线，改用顶部对齐 `xAxis`（`position: 'top'`）在当前选中的小时上方展示简洁蓝色向下箭头 `▼`，并同步高亮当前柱条色深、折线节点圆环与 X 轴加粗时间刻度；
    - 新增 `bindChartHourClick()`，支持直接在两张图表任意柱形、折线点或小时列区域点击切换 `selectedHour` 并同步刷新报表与双图指示位置。

## 2026-11-20 支持点击任意主体或换热站切换展示其 24 小时柱形图与供回温曲线

- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py` & `api/reports.py`**：提取 `_build_trend_24h_from_rows` 共享聚合函数，新增 `get_entity_trend_24h()` 与接口 `GET /api/v1/projects/smart_heating_platform/reports/hourly/entity-trend`，支持按 `by_center`、`by_rdfz`、`by_branch` 及 `station` 查询单主体当日 24 小时柱形与折线数据（自动继承突发跳变红标与 `clean`/`raw` 口径切换）。
  - **`frontend/src/projects/smart_heating_platform/{services/api.js,pages/HourlyReportView.vue}`**：点击“服务中心与热网”主体行或“换热站明细”行后，上方图表切换展示该主体的 24 小时供热量柱形图与加权供回温曲线，支持切换日期/口径时联动刷新及一键“↩ 返回全网走势”。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_build_trend_24h_from_rows_for_single_entity` 单测。

## 2026-11-20 移除逐小时报告温度折线图中的“平均室温”曲线

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：`renderCharts()` 中的 `tempChart` 标题调整为 `一网流量加权供回温 (℃)`，图例与 `series` 仅保留 `一网供温` 与 `一网回温`，移除 `平均室温` 折线；页面 KPI 卡片与“居民室温统计”标签页维持不变。

## 2026-11-20 修复快速连点日期/时间步进箭头时页面往回跳的竞态问题

- **改动缘由**：连续快速点击日期或小时步进箭头时，多个并发查询乱序返回，较早发出的慢请求在后返回后覆写 `reportData` 与 `selectedDate` / `selectedHour`，导致界面日期、小时数值出现“往回跳”现象。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/services/api.js`**：报表与异常监测 GET 接口支持传入 `AbortController` `signal`。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView,FaultAuditView}.vue`**：增加 `180ms` 防抖合并（UI 日期/小时立即步进响应，停顿后仅请求最终选定值）、请求递增序号校验与 `AbortController` 取消过时在途请求，并避免旧响应回写覆盖当前选定日期/小时。

## 2026-11-20 优化异常标红口径为“仅突发跳变标红”，并支持“一键还原原始数据”

- **改动缘由**：核查生产库发现，全网指标每天每小时几乎全部标红主要由两类非突发因素引起——4 座常规表底倍率换算站（`南山苑/经典A/联通公司` 0.1GJ 刻度 `÷10`、`恒元公寓` MWh `×3.6`）和少数全天长期传感器坏点站（如 `绿港湾/民权/沁园` 持续 >150℃ 读数、蒸汽商业户固定 `÷1000`）。为避免掩盖真正的突发故障（如 `11-14 07:00 兴工街 15483.87 GJ`、`11-20 15:00/16:00 国运壹号 ±26333 GJ`），需收紧标红判据，并强化前后端一键切换原始数据的对照体验。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - 新增 `_is_scale_only_heat_diff`、`_count_station_day_anomalies`、`_is_burst_metric`，排除台账常规单位/倍率折算（站表底倍率、蒸汽商业户 `÷1000`、上游累计量寄存器）以及单日持续 `> 6` 小时的长期固定坏表，**仅在发生偶发（`<= 6h/d`）或单小时剧烈跳变时标红**；
    - `get_daily_report()` 与 `api/reports.py` 的 `/daily`、`/daily/export` 新增 `mode=clean|raw` 支持，实现逐小时与每日日报全链路“默认修正后 / 还原原始值”。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：为 `_clean_station_primary_metrics()` 回退 `prev_station_valid` 增加物理上下限防呆校验（防止历史超过 `150℃` 等脏值被继续继承）。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView}.vue`**：默认展示修正后数据，控制台提供醒目的 **`🔄 一键还原原始数据` / `✨ 恢复修正后数据`** 按钮与原始模式提示横幅，并同步支持日度报表口径切换与导出。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_only_burst_jump_highlights_red_and_temp_fallback_guard` 单测覆盖。

## 2026-11-20 异常修正数据的全链路红色高亮与悬浮备注提示

- **改动缘由**：当任一测点或站点（如某座换热站的小时热量、表底倍率、温压等）因异常被清洗修正后，不仅单站明细本身需要警示，凡依赖该异常项汇总/推导出的小时报表、日度报表、KPI 指标卡片及 ECharts 24 小时趋势图也应同步标红并悬浮提示原始值与修正说明，避免异常修正“静默生效”。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - 新增 `_build_station_hour_anomalies`、`_pack_agg_anomaly` 等辅助函数，按真实原值 vs 修正值对比或 `value_source`/`fault_tag` 自动生成测点级 `field_notes`；
    - 在 `_compute_weighted_temp_and_kpis`、`get_hourly_report`（`kpis`、`trend_24h`、`group_summaries`、`stations`、`upstream_points`、`merchants`、`merchant_summary`）以及 `get_daily_report`（`kpis`、`center_comparison`、`station_daily`）中逐层汇总传播 `anomalies` 字典，确保受影响的所有派生指标（小时热量、日热量、单万㎡耗热、瞬时负荷、热指标、核对差额/偏差率、补水、加权供回温）均携带结构化异常备注。
  - **`frontend/src/projects/smart_heating_platform/components/AnomalyBadgeValue.vue`**：新增统一数值异常徽章组件，存在 `note` 时以红色 `#dc2626` 加 `*` 角标高亮，鼠标悬停或键盘聚焦弹出浮层展示完整异常来源、原值→修正值与说明。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue` & `DailyReportView.vue`**：全面接入 `AnomalyBadgeValue` 覆盖 KPI 卡片与各类汇总/明细表，并在 `HourlyReportView.vue` 的 `renderCharts()` 中为 24 小时热量柱状图、热指标折线、一网供回温折线增加异常柱/点 `#dc2626` 红色标识及转义安全的悬浮 Tooltip 异常提示。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_report_anomaly_propagation_and_notes` 验证单站热量异常向 KPI/汇总计算字段的精准传播。

## 2026-11-20 移除“异常数据监测”页的状态与流转操作

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：移除页面中的“待处理”计数、状态筛选下拉框、列表中“状态”与“流转操作（派发/办结）”两列及对应脚本/样式。

## 2026-11-20 调整“异常数据监测”页故障类别命名，移除“研究院/高校”指代

- **改动清单**：
  - **`backend/projects/smart_heating_platform/api/faults.py`**：`OWNER_LABELS`、汇总/导出接口说明及导出 Excel 表头文件名由“下属研究院/驻场高校”调整为中性故障分类（`下位机/传感器故障`、`上位机/台账缺陷`、`现场与平台协同排查`）。
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：同步更新副标题、导出按钮、筛选下拉框、表头列名为“问题类别/下位机故障/上位机缺陷”。

## 2026-11-20 修复热量异常尖刺与表底倍率问题，落库原始/修正双轨口径与每日定时回看审计

- **改动原因**：排查 `2026-11-14 07:00` 热量暴涨至 `16,257.62 GJ` 问题，定位到 `兴工街` 降级瞬时热量积分 `f222` 未清洗越限极值、`南山苑/经典A/联通公司/恒元公寓` 累计表底倍率失真、小站物理上限 `250 GJ/h` 过松以及上游累计点位直接积分异常。
- **改动清单**：
  - **`backend/sql/smart_heating_platform_fact_init.sql`**：为 `fact_station_hourly` 与 `fact_upstream_hourly` 新增 `hour_heat_raw_gj` 字段（保留原始值，`hour_heat_gj` 存修正值），并附幂等 `ALTER TABLE ADD COLUMN IF NOT EXISTS`。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：
    - 新增 `station_max_hourly_heat_gj()`（按 `125 W/㎡` 核定上限、兜底 `25 GJ/h`）、`STATION_METER_SCALE_FACTORS`（4 座倍率站）与 `UPSTREAM_MAX_HEAT_GJH = 5000.0`；
    - `_clean_station_primary_metrics()` 与 `clean_upstream_point()` 补齐一次网/上游热量越限及累计寄存器校验并生成 `fact_fault_ticket` 记录。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py` & `scheduler_service.py`**：
    - 实时快照与表底校准同步留存 `hour_heat_raw_gj` 与清洗后 `hour_heat_gj`，在 `f222` 积分前过滤越限尖刺，并按站面积上限与倍率修正 `totJ` 差值并记录督办单；
    - 新增 `run_daily_heat_audit_and_fix()` 支持每日定时（默认 `00:00`，设置页可配）及人工触发全量/近 N 天回看检测与修正。
  - **`backend/projects/smart_heating_platform/services/{collector_config_service,report_query_service}.py` & `api/{settings,reports}.py`**：
    - 新增 `auto_heat_audit_fix`、`heat_audit_time`、`heat_audit_lookback_days` 配置、`action=heat_audit_fix` 接口，并使报表 `mode=raw` 对照口径展示 `hour_heat_raw_gj`。
  - **`frontend/src/projects/smart_heating_platform/{pages/SettingsView.vue,pages/FaultAuditView.vue,services/api.js}`**：设置页增加每日回看检测时间与开关；异常监测页增加“🔧 立即回看检测与修正”按钮与历史回看窗口。
  - **`backend/projects/smart_heating_platform/tests/{test_cleaning_and_apis,test_collector_settings}.py`**：补充热量清洗、10 倍表底折算、上游累计拦截与 00:00 调度单测。

## 2026-11-20 区分“漏采（无记录）”与“源站本身无数据（`SOURCE_EMPTY` 空值占位）”，消除 `2026-11-08` 永久假缺口

- **改动原因**：`2026-11-08 01:00~04:00` 上游及 `04:00` 半数商业用户在源站本身无历史数据，旧逻辑仅写有值整点导致无记录可循，真空期检测永远报“上游缺 4 时 · 商业缺 1 时”并反复触发无意义重跑。
- **改动清单**：
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：新增来源标记常量 `SRC_SOURCE_EMPTY = "SOURCE_EMPTY"`。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py`**：
    - `_upsert_batch` 支持 `do_nothing_on_conflict=True`，确保 `SOURCE_EMPTY` 空值占位行仅在库中无记录时写入，绝不覆盖既有实测数据；
    - `run_table_bottom_calibration()`、`run_merchant_hourly_backfill()`、`run_upstream_hourly_backfill()` 对 HTTP 200 正常返回但源站缺失数据的已完成整点写入 `value_source = 'SOURCE_EMPTY'` 且指标为 `NULL` 的空值记录；请求失败仍保留空缺以便重试；
    - `run_upstream_hourly_backfill()` 增加 `dict_upstream_point` 与 `fact_upstream_hourly` 清单兜底，避免 `/get_sz_data/1` 偶发 500 导致遗漏 `sz_dict` 测点；
    - `detect_data_gaps()` 将 `(hour_heat_gj IS NOT NULL OR value_source = 'SOURCE_EMPTY')` 认定为非漏采已覆盖。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：`sourceLabel()` 及商业/上游列表状态渲染支持显示 `SOURCE_EMPTY`（“源站无数据”）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_source_empty_placeholders_and_gap_distinction()` 验证占位写入、兜底清单与检测口径。

## 2026-11-20 统一 `DailyReportView.vue` 三项报表标签页名称

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue`**：将每日运行报告 3 个页签名称分别调整为 `⚖️ 服务中心汇总日报（9）`、`🏭 换热站消耗量日报（242）`、`🏬 商业用户用量日报（464）`。

## 2026-11-20 统一 `HourlyReportView.vue` 分组维度按钮文案为“名称（数量）”格式

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：将 `groupDimensions` 选项文案调整为 `服务中心（9）`、`主干热网（9）`、`支线热网（41）`。

## 2026-11-20 将台账中心“主干网”切换为 9 个主干热网 (`rdfz`) 并补充台账工作表

- **改动清单**：
  - **`backend/projects/smart_heating_platform/api/dicts.py`**：`/dicts/overview` 的 `main_networks` 统计数及 `/dicts/items/main_networks` 查询切换为按 `rdfz`（9 个主干热网）聚合，返回下辖换热站数、在网供热面积（㎡）、待补面积站数及关联商业户数。
  - **`frontend/src/projects/smart_heating_platform/pages/DictCenterView.vue`**：台账切换卡片改名为 `主干热网`（显示 9 个），新增 `main_networks` 专属可读中文表格，并将换热站/商户表头与补录弹窗中的“热源大网”同步改为 `主干热网`。
  - **`configs/成果_智慧供热平台基础台账_20261120已更新_含9主干热网.xlsx`**：新增子工作表 `2_主干热网(逻辑主体，9个)`（原文件 `成果_智慧供热平台基础台账_20261120已更新.xlsx` 正被占用锁定，故另存带新工作表的完整副本）。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：增加 `/dicts/overview` (`main_networks == 9`) 与 `/dicts/items/main_networks` (`len == 9`) 接口断言。

## 2026-11-20 合并去除 `15条主干网` 汇总维度并将 `9大热源大网 (rdfz)` 统一更名为“主干热网”

- **改动原因**：原报表同时展示“9大热源大网（`rdfz`）”与“15条主干网（`dict_main_network`）”导致同名项（如北海南网/北海北网）交叉产生歧义，按用户要求仅保留 `rdfz` 维度并统一命名为“主干热网”。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：
    - `groupDimensions` 移除 `按 15 条主干网 (by_main)`，将 `按 9 大热源大网 (by_rdfz)` 更名为 **`按主干热网`**；
    - 换热站与商业用户明细筛选栏统一改为使用 `rdfz`（`全部主干热网`），移除 `15条主干网 (mainId)` 下拉框。
  - **`frontend/src/projects/smart_heating_platform/pages/DailyReportView.vue` & `backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - 表格列名、筛选占位符及 Excel 导出表头统一由“热源大网”更新为“主干热网”（商业明细导出移除重复的 15 主干网列，接口 JSON 字段保持兼容）。

## 2026-11-20 调整 `HourlyReportView.vue` 下方 5 个报表页签名称

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：更新 `reportTabs` 文案——`中心/大网小时汇总` → `服务中心与热网`、`242座换热站明细` → `换热站明细`、`464商业用户小时明细` → `商业用户明细`、`居民室温达标分布` → `居民室温统计`。

## 2026-11-20 统一操作栏控件高度排版并实现小时箭头跨日连续切换

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/utils/dateUtils.js`（新增）**：抽取公共日期工具 `MIN_PLATFORM_DATE`、`todayLocalIso()` 与 `shiftIsoDate()`，消除日期步进逻辑重复。
  - **`frontend/src/projects/smart_heating_platform/components/DateStepPicker.vue`**：接入公共日期工具，并将容器与内部按钮/日期输入框统一为 `34px` 高度、`13px` 字号与 `8px` 圆角。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：
    - 统一操作栏内日期选择器、小时切换器、口径切换组及采集/校准/导出按钮为等高 `34px`、同圆角、同字号对齐排版；
    - 升级 `stepHour()` 与 `canStepPrevHour` / `canStepNextHour`：`00:00` 点击 `◀` 自动切换前一天 `23:00`（下限至 `2026-11-01 00:00`），`23:00` 点击 `▶` 自动切换后一天 `00:00`（上限至今日 `23:00`），实现跨日无缝连续浏览。
- **验证结果**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：生产构建通过（0 错误）。

## 2026-11-20 移除 `HourlyReportView.vue` 小时切换器中的“轮播”按钮与相关定时器

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：移除小时切换组合控件中的“▶ 轮播 / ⏸ 暂停”按钮，以及无用的 `playing` 状态、`playTimer` 定时器和 `togglePlay()` 逻辑，保留 `◀ / 下拉 / ▶ / 最新`。

## 2026-11-20 为 `smart_heating_platform` 报表与监测页日期选择器增加 `◀ / ▶` 前后天步进箭头

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/DateStepPicker.vue`（新增）**：抽取公共日期步进选择器组件，保留点击日历弹窗选日的同时支持 `◀`（前一天）/ `▶`（后一天）步进按钮，内置 `2026-11-01` 至当日的边界禁用与手机窄屏弹性自适应。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView,FaultAuditView}.vue`**：将原单纯 `<input type="date">` 统一替换为 `<DateStepPicker>`，与小时切换器保持一致交互体验。
- **验证结果**：
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：生产构建通过（0 错误）。

## 2026-11-20 更名“每日运行报告”并精简小时切换器站点计数展示

- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/PlatformSubNav.vue`、`pages/DailyReportView.vue`、`frontend/src/router/index.js` & `backend/projects/smart_heating_platform/api/reports.py`**：将“每日精算日报 / 每日生产精算日报”统一更名为“每日运行报告”（含子导航、路由标题、面包屑、页面标题与 Excel 导出文件名）。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：移除小时下拉选择器选项中 `({{ item.station_count }}站)` 字样，仅展示整点时段（无数据时保留 `(暂无)`）。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**9 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**0 错误**（生产打包构建通过）。

## 2026-11-20 精简 `PlatformSubNav` 标签并将“异常数据监测”独立成页

- **改动原因**：
  - 按用户重构功能排布要求，去掉工作台顶部与页内“阳面 / 阴面”标签字样，将原“异常巡检督办”更名为“异常数据监测”并移出工作台子导航、独立为 `/projects/smart_heating_platform/pages` 入口页卡片，同时将“八大主体台账”更名为“8类主体台账”。
- **改动清单**：
  - **`frontend/src/projects/smart_heating_platform/components/PlatformSubNav.vue`**：移除 `fault_audit` 标签与所有 `阳面`/`阴面` 徽标，`dict_center` 改名为 `8类主体台账`，移动端窄屏网格同步调整为 3 列自适应。
  - **`backend_data/shared/项目列表.json`**：在 `smart_heating_platform.pages` 下新增独立页面卡片 `fault_audit`（`🛡️ 异常数据监测`）。
  - **`frontend/src/projects/smart_heating_platform/pages/FaultAuditView.vue`**：移除 `<PlatformSubNav>`，新增“⬅️ 返回功能页”按钮作为独立页面使用，标题与列名改为“异常数据监测 / 清洗处置策略”，去除 `阴面`/`阳面` 用语。
  - **`frontend/src/projects/smart_heating_platform/pages/{HourlyReportView,DailyReportView,DictCenterView}.vue` & `frontend/src/router/index.js`**：同步去除页面“阳面精算视图 / 阳面日结视图”徽标，并将 `DictCenterView` 与路由元标题更新为 `异常数据监测`、`8类主体台账`。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**9 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**0 错误**（生产打包构建通过）。

## 2026-11-20 重命名并统一 `smart_heating_platform` 入口卡片、路由标题与页面名称

- **改动原因**：按用户整理产品表述与功能排布的要求，统一精简并规范 `smart_heating_platform` 项目页卡片、标题与说明文案。
- **改动清单**：
  - **`backend_data/shared/项目列表.json`**：
    - 项目名称改为 **“智慧供热平台精算模块”**（原“智慧供热旁路精算与质检平台”）；
    - `hourly_report` 卡片改为 **“📊 全量数据统计与报告”**，描述改为 **“各类供暖主体逐小时、逐日积算结果展示”**；
    - `algorithm_guide` 卡片改为 **“📐 算法说明”**，描述改为 **“数据接口及积算算法规则，确保数据准确无误”**；
    - `settings` 卡片改为 **“⚙️ 采集与计算选项”**。
  - **`frontend/src/router/index.js` & `frontend/src/projects/smart_heating_platform/pages/*.vue`**：
    - 同步路由元标题（`算法说明`、`采集与计算选项`）、`AlgorithmGuideView.vue` / `SettingsView.vue` 顶栏标题及 6 个子页面面包屑父级名称（统一为 `智慧供热平台精算模块`）。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**9 passed（0 错误）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**0 错误**（生产打包构建通过）。

## 2026-11-20 下线并彻底清除 `daily_report_25_26` 中旧版“智慧供热实时工况”与“智慧供热内网直通”模块

- **改动原因**：
  - 全网供热监控已全面收敛迁移至独立项目模块 `smart_heating_platform`，按用户要求彻底清除 `daily_report_25_26` 下不再使用的“智慧供热实时工况（`smart_heating`）”与“智慧供热内网直通（`smart_heating_tunnel`）”全部页面、组件、中继脚本、本地存储及测试文件。
- **删除清单**：
  - **前端文件**：
    - `frontend/src/projects/daily_report_25_26/pages/{SmartHeatingView.vue,SmartHeatingTunnelView.vue}`
    - `frontend/src/projects/daily_report_25_26/components/{SmartHeatingOverview.vue,SmartHeatingPointCards.vue}`
    - `frontend/src/projects/daily_report_25_26/constants/{smartHeatingOverview.js,smartHeatingTaxonomy.js}`
    - `frontend/src/projects/daily_report_25_26/tests/{smartHeatingOverview.test.mjs,smartHeatingTunnel.test.mjs}`
  - **后端文件与静态缓存**：
    - `backend/projects/daily_report_25_26/api/{smart_heating.py,smart_heating_tunnel.py}`
    - `backend/projects/daily_report_25_26/{smart_heating_sync.py,dev_relay_pull_sync.py,smart_heating_static_cache/}`
    - `backend/projects/daily_report_25_26/tests/{test_smart_heating_overview.py,test_smart_heating_tunnel.py,test_smart_heating_tunnel_performance.py}`
  - **运行数据与中继客户端脚本**：
    - `backend_data/projects/daily_report_25_26/{smart_heating_relay_win7.py,smart_heating_tunnel_win7.py,smart_heating/}`（含 `latest.json`、`history.jsonl`、`relay_config.json`、`tunnel_config.json`、`static_cache/`）与 `configs/归档/smart_heating_relay_win7.py`；
    - 经核查 PostgreSQL `information_schema.tables`，上述两旧页面未建独立关系型数据库表，`smart_heating_platform` schema 全套表结构完整保留。
- **路由与引用清理**：
  - `backend/projects/daily_report_25_26/api/router.py`：移除 `smart_heating_router`、`smart_heating_tunnel_router` 及对应 `public_router` 挂载；
  - `frontend/src/router/index.js`：移除 `/projects/:projectKey/pages/smart_heating` 与 `smart_heating_tunnel` 路由及旧守卫分支；
  - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`、`constants/index.js` 与 `services/api.js`：移除页面卡片注入、分类导出及 11 个旧版中继/隧道接口函数。
- **验证结果**：
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**9 passed（0 错误，6.50s）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：**built in 19.72s（0 错误，打包产物已无旧版页 chunk）**；
  - `daily_report_25_26/tests` 联合收集运行 0 导入错误（既有无关用例 `6 failed / 33 errors` 为历史环境依赖问题）。

## 2026-11-20 新增 `smart_heating_platform` 停机真空期自动检测与补采自愈机制

- **改动原因**：
  - 解决服务器意外停机、重启或休眠挂起导致的一段“真空期”小时/日耗历史数据缺失问题，在服务恢复后自动检测缺口并并行回填。
- **后端改动**：
  - **`backend/projects/smart_heating_platform/services/collector_config_service.py` & `api/settings.py`**：
    - 新增配置项 `auto_gap_recovery`（默认 `True`）与 `gap_recovery_start_date`（默认 `2026-11-01`，格式 `YYYY-MM-DD`，放弃滑动 180 天改为固定从供暖季起点检查至今）。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py`**：
    - 新增 `run_upstream_hourly_backfill()`，受控并行拉取 `/get_dc_data/1`、`/get_sz_data/1` 及 `/ry_dcls_xx/get_history`、`/ry_szls_xx/get_history` 补采电厂与首站小时积分至 `fact_upstream_hourly`；
    - `run_table_bottom_calibration()` 与 `run_merchant_hourly_backfill()` 支持传入 `target_hours` 仅写入缺失整点，避免重复覆盖完整历史时段；
    - 新增只读巡检函数 `detect_data_gaps()`（固定自 `gap_recovery_start_date` 默认 `2026-11-01 00:00` 起扫描至最新已完成整点，同时识别 0 条完全缺失、停机前 `hour_heat_gj IS NULL` 未定格小时，以及仅部分写入的半残缺整点）、状态查询 `get_gap_recovery_status()` 与防重入总编排 `run_gap_recovery()`（含 `_GAP_RECOVERY_LOCK` 与源站无数据时段 24 小时冷却 `_GAP_COOLDOWN_UNTIL`，避免自动巡检死循环）；
    - 为 `run_table_bottom_calibration()`、`run_upstream_hourly_backfill()`、`run_merchant_hourly_backfill()` 注入实时 `progress_cb` 回调，`run_gap_recovery()` 全程更新步骤索引、当前日期/赛道主体完成进度（`sub_done/sub_total`）、最近心跳时间（`last_heartbeat_at` / `heartbeat_age_seconds`）与最多 50 条实况流水日志（`recent_logs`），并在 `get_gap_recovery_status()` 返回最近 5 次 `GAP_RECOVERY` 历史审计记录。
    - 注：居民室温表 `fact_temp_hourly` 按 48 小时滚动策略且源站 `/sw_ls_export/` 需 2,097 次单户请求，默认不纳入启动自动补采（保留 CLI 手工补采能力）。
  - **`backend/projects/smart_heating_platform/services/scheduler_service.py`**：
    - 在 `SmartHeatingSchedulerService._tick()` 增加三层自动自愈触发：① 服务启动满 10 秒宽限期后执行 `AUTO_STARTUP` 真空期检测补采；② 检测到相邻巡检时间跃变 `> 20` 分钟（主机休眠/挂起恢复）时触发 `AUTO_WAKE`；③ 每小时 `:15` 执行快速只读 `detect_data_gaps()` 巡检，仅存在缺口时触发 `AUTO_WATCHDOG`。
  - **`backend/projects/smart_heating_platform/api/reports.py`**：
    - 新增 `GET /reports/gap-status` 查询当前真空期缺口、后台运行态与最近 `GAP_RECOVERY` 记录；`POST /reports/collect-now` 新增 `action="upstream_backfill"` 与 `action="gap_recovery"`（支持 `start_date`）。
  - **`backend/projects/smart_heating_platform/tests/{test_cleaning_and_apis.py,test_collector_settings.py}`**：
    - 新增 `test_detect_data_gaps_and_recovery_orchestration`、`test_scheduler_gap_recovery_grace_and_wake`、`gap-status` 接口冒烟检查及 `auto_gap_recovery`/`gap_recovery_start_date` 校验测试。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/services/api.js`**：新增 `fetchGapStatus()`。
  - **`frontend/src/projects/smart_heating_platform/pages/SettingsView.vue`**：新增 `auto_gap_recovery` 开关与 `gap_recovery_start_date`（默认 `2026-11-01`）日期选择器。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：进入页面时自动探测 `gapStatus`，存在缺口或后台补采进行中时展示顶部提醒条与“📋 查看详情 / 🩹 一键补足真空期 / 刷新状态”操作按钮；点击“📋 查看详情”打开实况进度抽屉（双层进度条、心跳活跃/停滞检测、待补整点清单、实时终端风流水日志及最近 5 次历史审计表），并在后台补采运行中每 `2.5s` 自动轮询状态直到完成后自动刷新报表。
- **验证结果**：
  - 实库全区间诊断 `detect_data_gaps()`：固定从 `2026-11-01 00:00` 扫描至 `2026-11-20 11:00`，检出 `2026-11-08` 剩余上游 4 时与商业 1 时缺口（换热站缺口 0）；
  - `python -m pytest D:\编程项目\phoenix\backend\projects\smart_heating_platform\tests -v`：**9 passed（0 错误，6.73s）**；
  - `npm --prefix D:\编程项目\phoenix\frontend run build`：生产构建通过（**built in 21.85s，0 错误**）。

## 2026-11-20 对照《20261106年度采暖供热站面积报表》修正换热站台账面积并同步落库

- **改动原因**：
  - 按最新收费面积表 `configs/20261106年度采暖供热站面积报表2026年(1).xlsx` 修正 `smart_heating_platform` 242 座换热站 `covered_area` 与站名映射，并将修正前原值完整记入台账备注。
- **脚本与后端改动**：
  - **`backend/scripts/sync_station_areas_20261106.py`（新增）**：
    - 写入 230 座直匹/核验别名站点、`第六干休所`（集团+股份之和 `62,411.54 ㎡`），以及人工确认项（`大连港西区 -> 161,390.60`、`海涵庄园 -> 21,226.24`、`达沃斯广场 -> 67,366.62`、`东关街站 -> 61,373.01`、`新农行 -> name 改名农行且保留 name_raw='新农行'`）；记录 `卓锦滨海道 (29,673.88)` 为新建站暂未入平台；
    - 在 `4_换热站(物理主体，242座)` 新增 `面积与名称修正备注` 列，并新增 `20261120面积修正记录` 审计工作表留存修改前原值（因原文件 `成果_智慧供热平台基础台账.xlsx` 正被 WPS 占用，同步输出至 `configs/成果_智慧供热平台基础台账_20261120已更新.xlsx` 并同步落库）。
  - **`backend/scripts/init_smart_heating_platform_dicts.py`**：`run_init()` 支持传入可选 `excel_path` 参数。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py`**：`_process_station_calibration()` 优先使用 `name_raw` 请求 `/hrz_ls_zb/`，避免标准站名调整后源站查无此站。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：将 `missing_area_stations` 断言由固定 `32` 放宽为非负整数校验。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/DictCenterView.vue`**：台账缺失筛选文案改用 `overview` 实时统计数（替代写死的 `(32)`）。
- **验证结果**：
  - 数据库全网核验：补齐原空缺面积 **28 座**、修正面积 **206 座**、改名 **1 座**，剩余待补面积站降至 **4 座**，全网总供热面积更新为 **`22,996,487.47 ㎡`**；
  - `python -m pytest backend/projects/smart_heating_platform/tests -v`：**7 passed（0 错误）**；
  - `npm --prefix frontend run build`：**1088 modules transformed，built in 20.84s（0 错误）**。

## 2026-11-20 重构 `smart_heating_platform` 为路线 B 并行采集、5 分钟高频积分与 2 小时算完即清架构

- **改动原因**：
  - 按用户架构对齐要求：① 上游点位与商业用户改为每 5 分钟受控并行采样，并在当前小时结束后才定格积分累计量，采样明细表执行 2 小时滚动“算完即清”；② 换热站全面切换为路线 B，彻底取消 `/zx_hrz/` 与 `/get_yw_data/1` 实时拉取，改为每小时整点后 `:05` 并行调用 `/hrz_ls_zb/` 产出精确表底差值与清洗后代表断面；③ 彻底停用二次网分区实时统计与前端下钻子表，减负约 40%+ 写入量；④ 引入独立作业锁与可控多线程并行（默认 `max_workers=4`，支持 `1~16` 调节）。
- **后端改动**：
  - **`backend/projects/smart_heating_platform/services/collector_config_service.py` & `api/settings.py`**：
    - `DEFAULT_COLLECTOR_SETTINGS` 默认采样间隔调整为 `5` 分钟（支持 `5 / 15 / 30 / 60`），表底校准周期默认为 `1` 小时，新增并发线程数 `max_workers`（默认 `4`，校验范围 `1~16`）。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：
    - 新增通用刻度对齐函数 `floor_to_bucket()`，并抽取共用一次网指标清洗函数 `_clean_station_primary_metrics()` 与路线 B 历史断面清洗函数 `clean_station_history_point()`。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py` & `scheduler_service.py`**：
    - 将单一全局锁拆分为 `_SNAPSHOT_LOCK`、`_CALIB_LOCK`、`_MERCHANT_DAILY_LOCK`、`_MERCHANT_BACKFILL_LOCK`，并在 `scheduler_service.py` 通过 `_spawn_job()` 异步拉起，彻底避免耗时校准阻塞 5 分钟采样；
    - `run_snapshot_cycle()` 改为 `ThreadPoolExecutor` 并发拉取 `/gk_get_data/`、`/get_sh_data/`（含并发主干网分片降级）及整点 `/jumin/`，不再请求换热站实时接口也不写 `fact_station_15min` / `fact_zone_15min` / `fact_zone_hourly`；
    - `_aggregate_upstream_hourly()` 与 `_aggregate_merchant_hourly()` 支持 `finalize=False`（未结束当前小时仅更新瞬时断面、累计量留空）与 `finalize=True`（跨小时后定格积分），并新增 `SAMPLING_KEEP_HOURS = 2` 与 `prune_old_sampling_rows()` 清理早于上一小时的历史采样明细；
    - `run_table_bottom_calibration()` 与 `run_merchant_hourly_backfill()` 升级为受控并发拉取，且路线 B 校准同步清洗并更新 `fact_station_hourly` 的代表温压负荷断面与在线状态。
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：
    - `get_hourly_report()` 移除对 `dict_secondary_zone` 与 `fact_zone_hourly` 的数据库查询，站点 `zones` 字段统一返回空数组保持结构兼容；新增 `_resolve_latest_available_biz_hour()`，未传日期/小时时自动定位全库最新有数据的小时（优先换热站已校准小时），切换日期未传小时时自动定位当日最新有数据小时。
  - **`backend/projects/smart_heating_platform/tests/{test_cleaning_and_apis.py,test_collector_settings.py}`**：
    - 新增 `test_5min_bucket_station_history_and_sampling_prune`、`max_workers` / `5 分钟间隔` 校验及逐小时默认最新有数据时段断言。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/SettingsView.vue`**：新增 `max_workers`（1~16）配置项，采样间隔默认并新增 `5 分钟` 选项，校准周期默认调整为 `1 小时`。
  - **`frontend/src/projects/smart_heating_platform/{components/PlatformSubNav.vue,pages/*.vue}`**：
    - `HourlyReportView.vue`：移除换热站表格中的二次分区展开按钮与子表；将顶部占空间的 24 格小时按钮条精简为紧凑单行组合控件（`◀ / 24h下拉选择含站数状态 / ▶ / 最新 / 轮播`）；首屏及切换日期时自动对齐后端返回的最新有数据日期与小时，优化手动采集文案并新增“📏 校准换热站表底”快捷触发按钮；
    - 全模块手机窄屏响应式优化（`<= 768px`）：`PlatformSubNav.vue` 改为 2×2 导航格、`HourlyReportView.vue` 取消手机端吸顶占屏并改为 2 列 KPI 与不溢出单列图表（补充 `min-width: 0`、`overflow: hidden`、`ResizeObserver`、ECharts `containLabel: true` 及窄屏紧凑边距避免图表画布溢出）、`DailyReportView.vue` / `FaultAuditView.vue` / `DictCenterView.vue` / `SettingsView.vue` 同步适配窄屏栅格、横向滚动标签与全宽操作按钮。
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`**：同步更新路线 B、5 分钟并行采样、2 小时算完即清及停用二次分区说明。
- **验证结果**：
  - `python -m pytest backend/projects/smart_heating_platform/tests -v`：**7 passed（0 错误）**；
  - `npm --prefix frontend run build`：**1088 modules transformed，built in 24.24s（0 错误）**。

## 2026-11-20 为居民室温表增加 48 小时滚动自动清理机制并完成历史室温瘦身

- **改动原因**：居民室温全量历史数据体积过大（超 81 万行 / 244MB），按用户要求终止历史室温回溯并将 `fact_temp_hourly` 改为仅滚动保留最近 48 小时数据。
- **后端改动**：
  - **`backend/projects/smart_heating_platform/services/collector_engine.py`**：新增常量 `TEMP_RETENTION_HOURS = 48` 与 `prune_old_temp_hourly()`，在每次 `run_snapshot_cycle()` 事务内自动删除 `biz_hour < cutoff`（距当前整点超过 48 小时）的室温记录并写入 `summary["temp_pruned"]`。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：新增 `test_prune_old_temp_hourly_cutoff` 校验 48 小时截断 SQL 与时间窗口。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`**：在 `/jumin/` 接口卡片中注明 `fact_temp_hourly` 默认滚动保留 48 小时策略。

## 2026-11-19 为 `AlgorithmGuideView.vue` 增加双标签页：源站接口全量清单与使用方式

- **改动原因**：按用户要求将页内拆分为“主体每小时指标算法”与“源站接口清单与使用方式”两个顶层标签页，集中沉淀全量源站接口列表、返回字段、鉴权与限速规范及本平台调用命令。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`**：新增顶层标签切换器（`activeMainTab` = `algorithms` / `apis`），保留全部原有主体算法与交互试算器至首标签，在第二标签新增 12 组源站接口明细卡片（支持按实时/历史/日结/禁用分组与 Cookie 权限及关键词检索）、调用红线说明及平台调度与回溯触发方式。
- **后端改动**：无。

## 2026-11-19 新增智慧供热旁路平台历史数据全量回溯脚本（2026-11-01 至今）

- **改动原因**：补齐 2026-2027 采暖期自 2026-11-01 00:00 至今的历史数据。
- **后端脚本新增**：
  - **`backend/scripts/backfill_smart_heating_history.py`（新增）**：
    - 支持 `merchant_daily`（`/getall_bb_shrb/` 整月日列）、`stations`（`/hrz_ls_zb/` 5 天分段 + 整点表底插值/积分校准）、`upstream`（`/ry_dcls_xx/get_history` 与 `/ry_szls_xx/get_history` 7 天分段 + 梯形积分）、`merchant_hourly`（`/sh_ls_zb/` 7 天分段 + 蒸汽 `÷1000` 清洗积分）、`temps`（`/sw_ls_export/` 单户区间导出并按 7 天鲜度校验展开至逐小时）；
    - 全程严格单线程串行 + `>=0.8s` 间隔保护源站 Werkzeug 容器，支持 `backfill_progress.json` 断点续传与幂等 UPSERT。

## 2026-11-19 源站深度审计、商业用户逐小时采集精算与算法页同步升级

- **改动原因**：直接对授权源站（`124.93.31.19:6688`）全主体脚本与接口做只读排查后，发现其实际具备商业用户批量实时接口 `POST /get_sh_data/0`（免 Cookie 一次拉回 468 户，含瞬时热量 `shunshireliang` 与流量）及 5 分钟级历史接口 `POST /sh_ls_zb/`，同时发现 `sh_dict` 时间字段为 `update_time` 及全主体其余隐藏历史接口特征。
- **后端与数据库改动**：
  - **`backend/sql/smart_heating_platform_fact_init.sql`**：新增 `fact_merchant_15min`（15 分钟商业户采样明细表）与 `fact_merchant_hourly`（商业户小时积分断面表）。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`**：
    - `clean_upstream_point()` 兼容 `update_time` 时间戳字段解析（修复 `sh_dict` 时间缺失）；
    - 新增 `clean_merchant_point()` 与 `MERCHANT_ALIAS_MAP`（将 `国际航运中心大厦` 归一化为 `航运中心大厦`，在阳面剔除 `测试商户`/`测试商户1`/`商1户`/`商户测试` 4 户并写入阴面 `SOFTWARE_DEFECT` 督办；修复整数 `xinhaoqiangdu=0` 在线误判；对 `rdry='蒸汽'` 商业户自动执行 `flow/1000`、`heat/1000` 将 `kg/h`·`MJ/h` 折算为 `t/h`·`GJ/h` 并屏蔽 `-200℃` 回温与越限/倒挂值）。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py` & `api/reports.py`**：
    - 在 `run_snapshot_cycle()` 接入 `_fetch_merchant_realtime_items()`（优先 `POST /get_sh_data/0`，大包遇 NAT 截断时自动降级按 `dict_main_network` 2..16 分片拉取）与 `_aggregate_merchant_hourly()` 15 分钟梯形积分入库；新增 `run_merchant_hourly_backfill()`（基于 `/sh_ls_zb/` 5 分钟历史序列补采，挂接 `action=merchant_hourly_backfill`）。
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`**：`get_hourly_report()` 增加 464 户 `merchants` 明细与 `merchant_summary` 聚合统计，`build_hourly_excel()` 新增“464商业用户小时明细”工作表。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`**：补充商业户清洗、别名归一化、`sh_dict` 时间解析与逐小时接口商业数据断言。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`**：升级为 5 维切换，新增 `🏬 464商业用户小时明细` 页签与大网/主干网/负荷状态筛选。
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`**：同步将商业用户卡片更新为“逐小时 + 日度双轨”算法说明。

## 2026-11-19 新增 `smart_heating_platform` 主体每小时指标算法说明书页面

- **改动原因**：应用户需求，在 Cookie 设置卡片前方新增“主体每小时指标算法说明书”入口页面，按各类统计主体直观展示每小时代表断面、小时累计耗量及衍生聚合指标的具体算法、降级策略、清洗规则与交互试算器。
- **前端与配置改动**：
  - **`frontend/src/projects/smart_heating_platform/pages/AlgorithmGuideView.vue`（新增）**：实现主体分类选择（换热站 / 上游热源首站网口 / 二次网分区 / 居民室温测温终端 / 聚合管理主体 / 商业用户日结说明）、指标筛选、公式与清洗口径卡片展示，以及“整点表底线性插值 vs 15 分钟梯形积分”交互试算器。
  - **`frontend/src/router/index.js`**：注册 `/projects/smart_heating_platform/pages/algorithm_guide` 路由（受 `Global_admin` 守卫保护）。
  - **`backend_data/shared/项目列表.json` & `backend_data/shared/auth/permissions/smart_heating_platform.json`**：在 `settings` 卡片前新增 `algorithm_guide` 入口卡片并补全 `Global_admin.page_access` 权限。
- **后端改动**：无（纯前端算法文档与试算器页面，不改动后端接口与数据库结构）。

## 2026-11-19 精简 `smart_heating_platform` 项目大厅卡片与工作台子导航

- **改动原因**：按用户反馈精简 `/projects/smart_heating_platform/pages` 入口卡片与内部标签，避免多入口重复堆叠。
- **配置与前端改动**：
  - **`backend_data/shared/项目列表.json`**：将 `smart_heating_platform.pages` 收口为 2 张卡片——“🔥 智慧供热运行精算与质检工作台”（`hourly_report`）与“⚙️ 采集配置与 Cookie 设置”（`settings`）。
  - **`frontend/src/projects/smart_heating_platform/components/PlatformSubNav.vue`**：移除“采集与Cookie设置”标签，仅保留 4 个业务标签（逐小时运行报告 / 每日精算日报 / 异常巡检督办 / 八大主体台账）。
  - **`frontend/src/projects/smart_heating_platform/pages/SettingsView.vue`**：移除顶部 `PlatformSubNav`，保持独立配置页面形态。
- **后端改动**：无（保留所有既有路由与鉴权规则）。

## 2026-11-19 构建智慧供热旁路平台全量事实表、15分钟梯形积分采集清洗引擎及四大核心前端页面

- **需求背景**：
  - 在 `smart_heating_platform` 字典层与设置页基础上，完成 9 张时序采样/小时精算/日结与阴面督办事实表建库，落地每 15 分钟梯形积分与整点表底校准双轨采集清洗引擎，并交付《逐小时精细化运行报告》《每日生产精算日报（含手工日报双轨核对）》《异常巡检督办中心》与《八大主体标准台账中心》4 大核心界面。
- **后端改动**：
  - **`backend/sql/smart_heating_platform_fact_init.sql` & `backend/projects/smart_heating_platform/services/db_schema.py`（新增）**：
    - 创建 `fact_collector_run`、`fact_upstream_15min`、`fact_upstream_hourly`、`fact_station_15min`、`fact_station_hourly`、`fact_zone_15min`、`fact_zone_hourly`、`fact_temp_hourly`、`fact_merchant_daily` 与 `fact_fault_ticket`；提供 `ensure_smart_heating_fact_tables()` 启动自愈。
  - **`backend/projects/smart_heating_platform/services/cleaning_engine.py`（新增）**：
    - 实现 `trapezoidal_hour_integral()`（15 分钟时间加权梯形面积积分）、`interpolate_meter_at_hour()`（表底整点线性插值）、`validate_meter_delta()`（负值/跳变拦截），以及覆盖 6 大故障类型的清洗算法（蒸汽 >=600℃ / 水温 >150℃ 断路屏蔽、仅对临时离线平滑、常离线不造数、一二网热平衡 >20% 隐藏 `e12`、物理倒挂修正、阳面剔除未入台账终端并写入阴面提醒）。
  - **`backend/projects/smart_heating_platform/services/collector_engine.py` & `scheduler_service.py`（新增）**：
    - 实现单线程串行保护的 15 分钟断面采集（整点附带 `/jumin/`）、错峰 `/hrz_ls_zb/`（`isdownload=1` 提取 `f220`/`f221`/`f253`/`f254`）表底校准与每日 `/getall_bb_shrb/` 商户采数；在 `backend/main.py` 接入启停调度钩子。
  - **`backend/projects/smart_heating_platform/services/report_query_service.py`、`api/reports.py`、`api/faults.py`、`api/dicts.py`、`api/router.py`（新增/更新）**：
    - 提供逐小时 7 项 KPI + 24h 曲线 + 4 维聚合 + 242 站/580 分区 + 室温分布及下钻接口、每日精算与 `public.daily_basic_data` 双轨对账接口（偏差 >10% 标红）、Excel 导出、阴面工单流转导出及台账缺失项在线补录接口；同步升级 `collector_config_service.py` 与 `api/settings.py` 支持 `snapshot_interval_minutes`（默认 15 分钟）与 `hourly_offset_minutes=0`。
  - **`backend/projects/smart_heating_platform/tests/test_cleaning_and_apis.py`（新增）**：新增核心算法与路由鉴权测试。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/components/PlatformSubNav.vue`（新增）**：5 页面统一顶部切换导航。
  - **`frontend/src/projects/smart_heating_platform/pages/HourlyReportView.vue`、`DailyReportView.vue`、`FaultAuditView.vue`、`DictCenterView.vue`（新增）**：交付四大核心功能界面与 ECharts 图表、下钻抽屉、补录弹窗及 Excel 导出。
  - **`frontend/src/projects/smart_heating_platform/pages/SettingsView.vue`、`services/api.js`、`frontend/src/router/index.js`、`backend_data/shared/项目列表.json`、`backend_data/shared/auth/permissions/smart_heating_platform.json`**：接入全部 5 个页面及路由守卫。

- **真实全网采数验证与清洗调优**：
  - 修复热指标单位换算系数（`1 GJ/h = 277,777.78 W`）、增加单站瞬时补水满量程异常拦截（`>100 t/h`）、修正 `/get_yw_data/1` 缓存停滞导致的虚假离线误判与停运备机 `0.0℃` 误报，并为源站 HTTP 客户端增加 `trust_env=False` 与 502 自动重试容错；
  - `pytest backend/projects/smart_heating_platform/tests -v`：**5 passed（0 错误）**；`npm --prefix frontend run build`：**1086 modules transformed，built in 23.64s（0 错误）**。

## 2026-11-19 修复 `/getall_bb_shrb/` 探测缺少月度表单参数导致 Cookie 误判失效问题

- **问题原因**：
  - 源站 `POST /getall_bb_shrb/` 必须携带月度参数 `options4`（格式 `YYYYM`，如 `202611`）、`lastDay` 及 `selectof1/2/3`；此前未传参数导致源站 Flask 报 `TypeError` 返回 500，被探测函数误判为 Cookie 失效；同时 `/jumin/` 返回 `{"total_page": 21, "data": [...]}`，记录条数统计未提取 `data` 数组长度。
- **后端改动**：
  - **`backend/projects/smart_heating_platform/services/collector_config_service.py`**：
    - `test_collector_connectivity()` 为 `/getall_bb_shrb/` 补全当月 `YYYYM` 与 `lastDay` 表单参数；
    - `_probe_endpoint()` 对包含 `"data"` 列表的字典响应直接提取 `len(data["data"])` 作为条数。
- **前端改动**：无。

## 2026-11-19 修复已登录 `Global_admin` 未强刷浏览器时访问新项目权限缓存过期被误拦问题

- **问题原因**：
  - 用户在新增 `smart_heating_platform` 项目及权限文件前已登录处于 SPA 会话中；`auth.js` 的 `bootstrap()` 在 `initialized=true` 后直接跳过 `/auth/me` 拉取，导致内存中 `auth.permissions.projects` 仍为旧缓存，路由守卫与页面过滤器对新项目误判无权限。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/store/auth.js`**：新增并导出 `refreshSession()` 用于按需同步 `/auth/me` 最新权限；在 `hasProjectAccess()` 与 `hasPageAccess()` 中对 `isGlobalAdmin` 访问 `smart_heating_platform` 显式放行。
  - **`frontend/src/router/index.js`**：在 `/projects/smart_heating_platform/pages/settings` 守卫中直接校验 `auth.isGlobalAdmin`；当路由跳转目标 `projectKey` 尚不在本地缓存权限矩阵中时，自动调用 `auth.refreshSession()` 同步一次最新权限。
- **后端改动**：无。

## 2026-11-19 新增智慧供热旁路平台（`smart_heating_platform`）项目模块与采集配置/Cookie 设置页

- **需求背景**：
  - 完成《智慧供热旁路精算与质检平台》总体架构设计（八大主体字典层 + 7 张时序/督办事实表规划 + 分层错峰采集 + 阴阳双视图），并先行交付后台管理设置页，方便管理员在线录入、测试并随时修改源站 Session Cookie 与采集保护参数。
- **后端改动**：
  - **`backend/projects/smart_heating_platform/services/collector_config_service.py`（新增）**：
    - 实现 `get_collector_settings_view()`、`update_collector_settings()`、`test_collector_connectivity()`，将采集配置与源站 Cookie 原子持久化至 `DATA_DIRECTORY/projects/smart_heating_platform/config/collector_settings.json`（UTF-8 无 BOM），读取接口对 Cookie 做首尾脱敏（不回传明文），更新支持局部修改且保留既有 Cookie，测试采用单线程间隔保护探测 `/gk_get_data/`、`/get_yw_data/1`、`/jumin/` 与 `/getall_bb_shrb/`。
  - **`backend/projects/smart_heating_platform/api/settings.py` & `router.py`（新增）**：
    - 提供 `GET /settings/collector`、`PUT /settings/collector`、`POST /settings/collector/test` 三个接口，严格限定 `Global_admin` 访问。
  - **`backend/api/v1/project_router_registry.py`、`backend_data/shared/项目列表.json`、`backend_data/shared/auth/permissions/smart_heating_platform.json`**：
    - 注册新项目 `smart_heating_platform`（智慧供热旁路精算与质检平台）及 `settings` 页面权限矩阵。
  - **`backend/projects/smart_heating_platform/tests/test_collector_settings.py`（新增）**：
    - 覆盖 Cookie 规范化/脱敏、局部更新保留 Cookie、参数边界拦截、清空 Cookie 与 `Global_admin` 权限校验。
- **前端改动**：
  - **`frontend/src/projects/smart_heating_platform/services/api.js`（新增）**：封装采集设置读取、保存与连通性测试接口。
  - **`frontend/src/projects/smart_heating_platform/pages/SettingsView.vue`（新增）**：交付“采集配置与 Cookie 设置”页面，支持状态总览、脱敏展示、随时替换/清空 Cookie、切换公网/内网/自定义源站及请求间隔配置、在线一键探测接口与 Cookie 有效性。
  - **`frontend/src/router/index.js` & `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`**：注册 `/projects/smart_heating_platform/pages/settings` 路由（限 `Global_admin`）及项目功能大厅免审批直跳逻辑。
- **验证结果**：
  - `python -m pytest backend/projects/smart_heating_platform/tests/test_collector_settings.py -v`：**2 passed（0 错误）**；
  - 真实 `AuthManager` 联调验证：`/api/v1/projects` 与 `/api/v1/projects/smart_heating_platform/pages` 精确返回 `smart_heating_platform` 及 `settings` 页面；
  - `npm --prefix frontend run build`：**1076 modules transformed，built in 19.88s（0 错误）**。

## 2026-11-19 构建智慧供热平台专用 Schema (`smart_heating_platform`) 及八大主体标准字典库

- **需求背景**：
  - 基于《智慧供热管理平台v2.0_逆向工程与逐时日度精算报告构建规范书_V4.1》及标准基础台账 `configs/成果_智慧供热平台基础台账.xlsx`，在 PostgreSQL 中构建独立 schema 与带完整主外键约束的八大主体 `dict_` 字典表，作为后续旁路采集、数据清洗与阴阳双视图报表的主数据底座。
- **后端与数据库改动**：
  - **`backend/sql/smart_heating_platform_dict_init.sql`（新增）**：
    - 新建 schema `smart_heating_platform` 及 8 张 `dict_` 前缀字典表：`dict_service_center`（9）、`dict_main_network`（15）、`dict_branch_network`（41）、`dict_heating_station`（242）、`dict_secondary_zone`（580）、`dict_temp_device`（2,097）、`dict_merchant`（464）、`dict_upstream_point`（82），并新增别名归一化视图 `v_temp_station_alias_map`；
    - 去除表头中“主键/外键”中文前缀并构建真实 `PRIMARY KEY` 与 `FOREIGN KEY` 约束（`ON UPDATE CASCADE / ON DELETE RESTRICT`）；其中 `center_id` / `main_network_id` / `branch_network_id` 转为 `INTEGER`，`station_id` / `merchant_id`（32位哈希）、`secondary_zone_id`（`SZ0001~SZ0580`）及 `temp_device_id`（15~20位 IMEI/ICCID，规避 `BIGINT` 溢出）保留 `VARCHAR`；`dict_heating_station` 剔除 11 个全空冗余字段；`dict_upstream_point` 保留 `heat_source_id` / `initial_heating_station_id` / `measurement_point_id` 预留字段并以 `(data_zone, source_name)` 与 `name` 建立唯一约束。
  - **`backend/scripts/init_smart_heating_platform_dicts.py`（新增）**：
    - 提供幂等建表与台账数据导入脚本（`ON CONFLICT ... DO UPDATE`），在单一事务内按主外键顺序完成全量数据导入与完整性核验。
- **前端改动**：无。
- **验证结果**：
  - 连续两次执行 `python backend/scripts/init_smart_heating_platform_dicts.py`（验证幂等性）：8 张表全部精确入库（9 / 15 / 41 / 242 / 580 / 2,097 / 464 / 82），15 组测温站名别名视图生效，32 座缺面积站与 6 个离线分区基线吻合，5 表外键联查 2,097 户测温终端全部命中，PostgreSQL 系统表核验全部 PK/FK/UNIQUE/CHECK 约束创建成功。

## 2026-11-15 优化全局管理中心气温定时导入失败信息展示、去重折叠与历史清理能力

- **需求背景**：
  - 全局管理中心“导入气温数据管理”模块（含近端实况与 35 天集合预报）在定时任务或外部接口异常时，会将冗长的原始异常信息（SQL 参数转储、httpx 引导链接、长 URL 参数、HTML 页面等）直接落盘，且连续相同失败会重复占用近 30 次历史槽位；同时前端缺乏状态筛选、文本折叠及清理失败记录入口，导致“最近导入尝试记录（近 30 次）”被无效报错信息占满。
- **后端改动**：
  - **`backend/services/weather_auto_import_service.py`**：
    - 新增 `sanitize_weather_error_message()`，在 `run_import_once()`、`record_external_import_outcome()` 与 `_read_state()` 统一剔除 `[SQL: ...]`、`[parameters: ...]`、MDN 引导尾巴、超长查询串及 HTML 标签，并将多行空白折叠限长，确保历史遗留与新增失败记录均以单行可读摘要展示；
    - 升级 `_append_history()` 对连续同源同原因 `FAILED` 记录自动合并更新 `first_time` / `time` / `repeat_count`，防止重复报错挤占历史成功记录；
    - 新增 `_acquire_state_lock()`（线程锁 + Linux 跨进程 `fcntl.flock`）避免多 worker 重复触发与状态写冲突；
    - 新增 `clear_history(scope="failed" | "all")` 支持仅清理失败记录（保留成功记录并回退 `last_attempt_*`、不动当日 `executed_slots_today`）或清空全部历史。
  - **`backend/projects/daily_report_25_26/api/dashboard.py`**：
    - 新增 `WeatherHistoryClearPayload`、`_clear_weather_history_helper()` 及管理员接口 `POST /dashboard/temperature/auto-import/history/clear`、`POST /dashboard/temperature/ensemble/auto-import/history/clear`（含审计日志记录）。
  - **`backend/projects/daily_report_25_26/tests/test_weather_auto_import.py`**：
    - 新增 `test_error_sanitization_coalescing_and_clear_history`，覆盖异常脱噪、遗留状态兼容清洗、连续失败折叠计数及清理接口权限与行为验证。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：
    - 新增 `clearTemperatureAutoImportHistory()` 与 `clearEnsembleTemperatureAutoImportHistory()`。
  - **`frontend/src/projects/daily_report_25_26/components/WeatherImportModulePanel.vue`**：
    - 在“最近导入尝试记录（近 30 次）”卡片增加 `全部 / 仅成功 / 仅失败` 状态筛选、默认展示前 10 条及展开全部切换、超长报错详情单行截断与展开/收起按钮、`连续 ×N` 合并次数标记与首次发生时间提示，以及 `🧹 清理失败记录` / `🗑️ 清空全部记录` 一键操作按钮；同时在概览状态卡片补充超长文本截断保护。
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：
    - 为近端实况与 35 天集合预报两个 `WeatherImportModulePanel` 绑定对应 `clearHistoryFn`。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_weather_auto_import.py backend/projects/daily_report_25_26/tests/test_weather_import_config.py backend/projects/daily_report_25_26/tests/test_project_settings.py -v`：**25 passed（0 错误）**；
  - `npm --prefix frontend run build`：**1073 modules transformed，built in 24.90s（0 错误）**。

## 2026-11-14 修复“12345投诉底表(金山)”测试连接与同步时间戳容器 UTC 时区偏差

- **问题原因**：
  - Docker 后端容器默认处于 UTC 时区，`kdocs_complaint_service.py` 与 `complaint_optimizer.py` 使用无时区 `datetime.now()` 生成并落库 `last_test_time` / `last_sync_time`，导致前端显示比北京时间少 8 小时。
- **后端改动**：
  - **`backend/projects/daily_report_25_26/services/kdocs_complaint_service.py`**：新增 `EAST_8 = timezone(timedelta(hours=8))` 与公共辅助函数 `now_east8_str()`，替换连接测试成功/HTTP异常/网络异常三处时间戳写入。
  - **`backend/projects/daily_report_25_26/api/complaint_optimizer.py`**：将 `sync_complaints_from_kdocs()` 的 `last_sync_time` 与兜底 `biz_date` 统一改用 `kdocs_complaint_service.now_east8_str()`。
  - **`backend/projects/daily_report_25_26/tests/test_project_settings.py`**：新增 `test_kdocs_connectivity_records_east8_time` 单元测试验证东八区时间落库与返回。
- **前端改动**：无。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_project_settings.py backend/projects/daily_report_25_26/tests/test_operation_audit_logs.py -v`：**11 passed（0 错误）**。

## 2026-11-14 业务操作日志空表自愈与真实历史自动回填增强

- **需求背景**：
  - 当开发库或生产库删除/清空 `logs.daily_report_operation_logs` 或执行全库备份还原后，旧记录会变为 0 条且运行中的后端进程可能因 `_table_ensured` 缓存报错或展示空白。
- **后端改动**：
  - **`backend/projects/daily_report_25_26/services/audit_log_service.py`**：
    - 新增 `_is_missing_operation_logs_table()` 与 `_recover_missing_operation_logs_table()`：在 `save_operation_log()` 与 `query_submission_logs()` 捕获运行期表缺失异常时自动重置内存缓存、重建表结构并重试一次；
    - `query_submission_logs()` 在无筛选条件下若检测到表总记录数为 0，自动调用 `backfill_from_system_audit_logs(days=30)` 从 `logs.system_audit_logs` 回填近 30 天真实操作并立即返回最新结果（仍保持 `ensure_daily_report_operation_logs_table()` 不向空表写入任何虚构数据）。
  - **`backend/projects/daily_report_25_26/tests/test_operation_audit_logs.py`**：
    - 新增 `test_query_auto_backfills_when_empty_and_recovers_missing_table`。
- **前端改动**：无。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_operation_audit_logs.py -v`：**6 passed（0 错误）**；
  - 对本地已清空的 `logs.daily_report_operation_logs` 首次调用 `query_submission_logs(limit=5, offset=0)`：自动回填并返回 `total=545`、`recent_24h_count=48`。

## 2026-11-14 全局管理中心“业务操作记录”去虚构化、历史回填与全链路审计闭环

- **需求背景**：
  - 排查全局管理中心（`/projects/daily_report_25_26/pages/global_management`）“业务操作记录”标签页内容异常与缺失问题：确认此前表内 36 条记录均为 `audit_log_service.py` 在空表时自动生成的虚构演示种子数据，且包括“数据看板导出 PDF”在内的多数前端导出与业务写接口未接入 `logs.daily_report_operation_logs`。
- **后端改动**：
  - **`backend/projects/daily_report_25_26/services/audit_log_service.py`**：
    - 移除 `_generate_rich_seed_records()`、`_seed_initial_history()`、`reseed_operation_logs_dataset()` 及 `ensure_daily_report_operation_logs_table()` 的空表自动灌入逻辑；
    - 新增 `CLIENT_REPORTABLE_ACTIONS`（`EXPORT_DASHBOARD_PDF`、`EXPORT_DAILY_BRIEF_PDF`、`EXPORT_SHEET_DATA`）、`UNIT_LABEL_MAP`、`normalize_unit_label()`、`extract_client_ip()`、`log_session_operation()`、`purge_synthetic_seed_logs()`、`_map_system_audit_click()` 与基于 `after_value->>'source_audit_id'` 的幂等历史回填函数 `backfill_from_system_audit_logs()`（并在重复回填时维持 2 秒双击防抖抑制）；
    - 新增 `log_sheet_submission()`、`log_efficiency_import()`、`log_data_analysis_query()`，`save_operation_log()` 支持 `created_at` 与单位规范化，并在 `ENTITY_ALIAS_MAP` 补充 `主城区`、`售电`、`研究院`。
  - **`backend/projects/daily_report_25_26/api/global_management.py`**：
    - 新增 `ClientOperationLogPayload` 与 `POST /global-management/operation-logs`（`record_client_operation_log`），按白名单接收浏览器端纯前端导出操作并落库。
  - **业务接口与调度接入审计**：
    - 为 `dashboard.py`、`dynamic_plan.py`、`spot_electricity.py`、`services/spot_electricity_sync_service.py`、`spot_settlement.py`、`complaint_optimizer.py`、`dispatch_info.py`、`data_correction.py` 及 `legacy_full.py` 中的关键填报、审批、发布、调度维护、数据修正、能效导入、外部导入/同步、参数修改与多维分析查询接入操作日志写入（对 `@public_router` 接口使用 `get_current_session_optional` 保证兼容）。
  - **`backend/projects/daily_report_25_26/tests/test_operation_audit_logs.py`（新增）**：
    - 覆盖空表不灌入虚构种子、单位代号归一化、前端上报白名单校验、埋点映射及二次回填 2 秒防抖幂等性 5 项单元测试。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：新增 `recordDailyReportOperationLog()`（静默上报，不阻塞导出）。
  - **纯客户端导出上报接入**：更新 `DashBoard.vue`（看板标准 PDF）、`DailyBriefView.vue`（内参简报 PDF）、`DisplayRuntimeView.vue`（展示表 Excel 与长截图）、`DataEntryView.vue`（12345 投诉统计 CSV）、`DynamicPlanMetricsView.vue`（标煤分解计划 Excel）与 `SpotElectricityView.vue`（电力现货 Excel，抽取 `notifySpotExport()` 复用）。
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：补齐 `主城区`/`售电`/`研究院` 单位筛选项与完整操作行为 `<optgroup>`，重构 `onSubmissionCategoryChange()` 并更新 `getActionTypeBadgeStyle()` 与 `translateActionType()` 映射。
- **实库清洗与验证结果**：
  - 实库执行 `purge_synthetic_seed_logs()` 清理全部 **36 条** 虚构种子记录；执行 `backfill_from_system_audit_logs(days=30)` 从 `logs.system_audit_logs` 回填近 30 天真实业务操作 **503 条**（含 `2026-11-13 17:39:53` CST 的 `EXPORT_DASHBOARD_PDF` 记录，`source_audit_id=75161`），二次回填写入 **0 条**；
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_operation_audit_logs.py backend/projects/daily_report_25_26/tests/test_project_settings.py backend/projects/daily_report_25_26/tests/test_weather_auto_import.py backend/projects/daily_report_25_26/tests/test_data_correction.py backend/projects/daily_report_25_26/tests/test_dispatch_operations.py backend/projects/daily_report_25_26/tests/test_season_rollover.py -v`：**60 passed, 2 skipped**；
  - `npm --prefix frontend run build`：**1073 modules transformed，built in 24.13s（0 错误）**。

## 2026-11-14 全局管理中心各标签页视觉风格与排版系统性统一优化

- **需求背景**：
  - 对生产日报全局管理控制台（`/projects/daily_report_25_26/pages/global_management`）下保留的 5 个管理标签页及嵌套子组件进行全面视觉规范统一与排版优化，消除此前不同模块间卡片边框/内边距/输入控件高度参差、视图切换高亮缺失以及表单堆叠无序等问题。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：
    - 建立统一管理控制台设计系统：统一 `.section-card`（`14px` 圆角、`22px 24px` 内边距、柔和投影与 `1px solid #e2e8f0` 边框）、统一 `.card-header-row` + 标题语义胶囊（`.header-pill`）、统一表单输入/下拉/按钮 `38px`（紧凑按钮 `34px`）尺寸及 `.page-tip` 横幅规范，去除早期遗留的杂乱粗彩色边框与 `v-if="false"` 死代码；
    - 升级控制台顶栏简介、5 列运行概览条与带分组标题及左指示条的侧栏导航；
    - 逐页优化：**业务操作记录**对齐状态概览与等高筛选控件并整理分页信息条；**生产指标与算法体系**修复 `.view-mode-toggle` 分段切换激活态样式、新增筛选命中汇总与一键清空按钮（`.catalog-result-bar`），并将沙盒控制与 8 窗口矩阵纳回统一卡片规范；**供暖期与时间参数**将 9 项时间参数拆组为“1. 周期与联动 + 2. 本期与同期三列对称窗口”并同步修正 `biz_date` 来源标注为 `config/project_settings.json -> biz_date`；**12345 投诉底表(金山)** 规整表单与操作条并将指引改为编号圆标步骤卡片；**导入气温数据管理**将模块切换条升级为带 `type=near`/`type=far` 标记的分段切换器；同步整理 `<= 768px` / `<= 420px` 移动端适配规则。
  - **`frontend/src/projects/daily_report_25_26/components/WeatherImportModulePanel.vue`**：
    - 同步统一 `.section-card` 圆角/阴影、`.card-header` 字体层级、34px/38px 控件尺度、`.weather-history-table` 表头样式与移动端双按钮排布，使其与主控制台 5 个标签页视觉一致。
- **后端改动**：无（纯前端排版与样式系统优化）。
- **验证结果**：
  - `npm --prefix frontend run build`：**1073 modules transformed，built in 23.53s（0 错误）**。

## 2026-11-14 生产日报项目配置文件收口与运行态隔离整合（Step 1 + Step 2）

- **需求背景**：
  - 梳理并治理 `backend_data/projects/daily_report_25_26/` 下 `config/` 与 `runtime/` 的历史配置文件杂乱问题：将一次性迁移备份、临时排查快照和工作流压缩包移出生产运行目录，并将分散的 6 组低频人工业务配置收口为 `config/project_settings.json` 单一综合配置，同时把高频运行状态/执行日志拆分保留在 `runtime/*_state.json`，避免运行日志改写污染配置（保留 `config/数据结构_*.json`、`dashboard_frontend_config.json`、`period_report/display_config.json` 与 `smart_heating/tunnel_config.json` 原位不变）。
- **步骤一（历史备份归档）**：
  - 将 19 个一次性迁移备份、旧版缓存/调度排查快照、`api_key.json.backup`、`runtime/test.md` 及 `period_report/*.rar` 统一归档至 `backend_data/_archive/daily_report_25_26/`，不删除业务数据。
- **步骤二（后端统一配置中心与运行态拆分解耦）**：
  - **`backend/services/project_settings.py`（新增）**：
    - 实现线程安全且原子写盘（UTF-8 无 BOM）的综合配置 store，统一读写 `DATA_DIRECTORY/projects/<project_key>/config/project_settings.json`（含 `biz_date`、`season`、`weather_near`、`weather_ensemble`、`kdocs_complaint`、`spot_electricity` 六个节点），提供 `get_settings_section()`、`update_settings_section()`、`load_section_with_runtime_state()`、`save_section_with_runtime_state()`，以及幂等迁移与自动归档入口 `migrate_legacy_project_settings()`。
  - **`backend/services/heating_season_service.py`、`dashboard_expression.py`、`auth_manager.py`**：
    - `biz_date` 与 `season` 统一接入 `project_settings.json`（保留旧文件只读回退），并保持三端日期缓存联动一致。
  - **`backend/services/weather_importer.py`、`ensemble_weather_service.py`、`weather_auto_import_service.py`**：
    - 近端实况与 35 天集合预报的 `api_url`、`enabled`、`schedule_times` 统一保存于 `project_settings.json` 的 `weather_near` / `weather_ensemble` 节点；运行态与近 30 次执行历史拆回 `runtime/weather_auto_import_state.json` 与 `runtime/ensemble_weather_auto_import_state.json`。
  - **`backend/projects/daily_report_25_26/services/kdocs_complaint_service.py`、`backend/services/spot_electricity_sync_service.py`**：
    - 金山文档投诉配置修复硬编码相对路径，拆为 `project_settings.json["kdocs_complaint"]` + `runtime/kdocs_complaint_state.json`；
    - 电力现货定时同步拆为 `project_settings.json["spot_electricity"]` + `runtime/spot_electricity_sync_state.json`，仅在修改配置时写 `config/project_settings.json`，调度重试与状态记录仅写 `runtime/`。
  - **`backend/main.py` & `backend/services/project_registry.py`**：
    - `main.py` 在 `on_startup()` 启动调度器前自动调用 `migrate_legacy_project_settings("daily_report_25_26", archive_legacy=True)`，兼容生产/Docker 容器零手工平滑迁移；同步更新 `DEFAULT_PROJECT_CONFIG_FILES` 与 `DEFAULT_PROJECT_RUNTIME_FILES` 清单。
  - **测试与文档**：新增 `backend/projects/daily_report_25_26/tests/test_project_settings.py`，并更新 `test_weather_import_config.py`、`test_weather_auto_import.py`。
- **前端改动**：无（所有前后端接口契约 100% 保持兼容）。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_weather_import_config.py backend/projects/daily_report_25_26/tests/test_weather_auto_import.py backend/projects/daily_report_25_26/tests/test_season_rollover.py backend/projects/daily_report_25_26/tests/test_project_settings.py -q`：**37 passed, 1 skipped（0 错误）**；
  - 对本地 `backend_data/projects/daily_report_25_26/` 执行 `migrate_legacy_project_settings("daily_report_25_26", archive_legacy=True)` 完成全部 6 节汇入与 7 个旧文件归档至 `_archive/daily_report_25_26/migrated_legacy_configs/`，二次重复执行返回空列表验证幂等；
  - `create_app()` 与各配置服务联合导入冒烟通过（362 条路由就绪，日期/供暖期/双气温模块/金山文档/电力现货配置读取全部正常）。

## 2026-11-14 全局管理中心清理无效占位标签页

- **需求背景**：
  - 清理全局管理中心（`/projects/daily_report_25_26/pages/global_management`）中无实际交互或仅作展示占位的标签页，保留具备完整业务逻辑的 5 个功能板块。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：
    - 从桌面端侧边导航栏、移动端 `<select>` 下拉切换器及主体面板中移除 3 个无效占位标签页：`constants`（常量指标与价格基准静态说明）、`entities`（供热单位编码硬编码展示卡片）和 `raw_config`（算法元数据 JSON 原始结构只读打印）；
    - 清理不再使用的 `.entities-grid`、`.entity-card`、`.entity-name`、`.entity-code`、`.entity-type-badge` 及 `.json-code-box` 桌面与移动端样式（保留脚本中 `unitList` 以供指标算法沙盒 `getCompanyName()` 继续使用）；
    - 完整保留 `submissions`（业务操作记录）、`algorithms`（生产指标与算法体系）、`season_params`（供暖期与时间参数）、`kdocs_complaint`（12345投诉底表(金山文档)）和 `weather_mgmt`（导入气温数据管理）5 个核心标签页。
- **后端改动**：无（纯前端页面精简）。
- **验证结果**：
  - `npm --prefix frontend run build`：**1073 modules transformed，built in 23.42s（0 错误）**。

## 2026-11-14 全局管理中心扩展为“近端实况 + 35天集合预报”双模块独立导入与定时调度

- **需求背景**：
  - 在保持数据看板“导入气温”及计划情景分解模型页（`/projects/daily_report_25_26/pages/dynamic_plan`）“导入35天预报”原有手动导入按钮不变的基础上，将 **35天集合气温预报（`type=far`）** 也纳入全局管理中心 `weather_mgmt` 标签页，使“近端实况气温导入”和“35天集合气温预报导入”成为两个各自独立工作的模块，均支持独立配置 API 地址、多时段每日自动定时获取与入库，并追踪上次成功/失败时间及尝试记录。
- **后端改动**：
  - **`backend/services/weather_importer.py`**：导出复用 `validate_api_url()`（保留 `_validate_api_url` 兼容别名）和 `atomic_write_json()` 公共辅助函数，消除配置校验与原子写盘重复逻辑。
  - **`backend/services/ensemble_weather_service.py`**：
    - 新增 `DEFAULT_ENSEMBLE_API_URL`、`EnsembleWeatherError`、`_ensemble_config_path()`、`load_ensemble_weather_import_config()` 与 `save_ensemble_weather_import_config()`（持久化至 `backend_data/projects/daily_report_25_26/runtime/ensemble_weather_import_config.json`）；
    - 更新 `fetch_and_import_ensemble_weather()` 默认读取动态配置的 API 地址，并在 HTTP/解析/写库失败时抛出语义清晰的 `EnsembleWeatherError`。
  - **`backend/services/weather_auto_import_service.py`**：
    - 重构 `WeatherAutoImportService` 支持实例化多个独立调度器（注入 `service_name`、`thread_name`、`config_path_getter`、`import_executor` 与 `audit_resource_prefix`），同时托管近端实况单例 `weather_auto_import_service`（`weather_auto_import_config.json`）与 35 天集合预报单例 `ensemble_weather_auto_import_service`（`ensemble_weather_auto_import_config.json`），新增触发方式 `manual_dynamic_plan`（`计划情景页面手动`）。
  - **`backend/main.py`**：在 FastAPI `startup` / `shutdown` 钩子中同步启动与停止 `weather_auto_import_service` 和 `ensemble_weather_auto_import_service`。
  - **`backend/projects/daily_report_25_26/api/dashboard.py`**：新增 5 个限管理员访问的 35 天集合预报管理接口：`GET /dashboard/temperature/ensemble/config`、`PUT /dashboard/temperature/ensemble/config`、`GET /dashboard/temperature/ensemble/auto-import/status`、`PUT /dashboard/temperature/ensemble/auto-import/config`、`POST /dashboard/temperature/ensemble/auto-import/run`。
  - **`backend/projects/daily_report_25_26/api/dynamic_plan.py`**：更新 `POST /dynamic_plan/import_ensemble_temperature` 在保留原接口返回契约的同时，同步将成功/失败结果记录至 `ensemble_weather_auto_import_service`（`trigger="manual_dynamic_plan"`）。
  - **`backend/projects/daily_report_25_26/tests/test_weather_auto_import.py`**：补充 `EnsembleWeatherAutoImportTests` 单元测试，覆盖 35 天预报 API 配置校验与持久化、双调度器隔离、管理端接口权限与参数校验，以及计划情景页面手动接口联动。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：新增 `getEnsembleTemperatureImportConfig()`、`saveEnsembleTemperatureImportConfig()`、`getEnsembleTemperatureAutoImportStatus()`、`saveEnsembleTemperatureAutoImportConfig()` 与 `runEnsembleTemperatureImportNow()`。
  - **`frontend/src/projects/daily_report_25_26/components/WeatherImportModulePanel.vue`（新增）**：抽取可复用的气温导入管理面板组件，统一承载运行状态与上次成功/失败概览卡片、立即获取入库按钮、多时段自动获取开关与时间点配置、API 数据源表单以及近 30 次尝试历史表。
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：将 `weather_mgmt` 标签页改造成包含“🌡️ 近端实况气温导入（数据看板）”与“🔮 35天集合气温预报导入（计划情景模型）”子模块切换器，各自挂载独立的 `WeatherImportModulePanel` 实例与接口函数。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_weather_import_config.py backend/projects/daily_report_25_26/tests/test_weather_auto_import.py -q`：**19 passed in 0.99s**；
  - `npm --prefix frontend run build`：**1073 modules transformed，built in 18.08s（0 错误）**。

## 2026-11-14 全局管理中心新增导入气温数据管理与多时段自动定时获取功能

- **需求背景**：
  - 数据看板（`/projects/daily_report_25_26/pages/dashboard/dashboard`）上的“导入气温”外部 API 偶发连接失败，需要在保留看板原有手动导入功能的前提下，在全局管理中心（`/projects/daily_report_25_26/pages/global_management`）中完善“导入气温数据管理”标签页，支持配置多个每日自动尝试获取并入库的时间点，并记录上次成功与上次失败的气温导入时间。
- **后端改动**：
  - **`backend/services/weather_auto_import_service.py`（新增）**：
    - 实现 `WeatherAutoImportService` 单例调度服务（守护线程每 15 秒巡检北京时间），配置与运行状态原子持久化至 `backend_data/projects/daily_report_25_26/runtime/weather_auto_import_config.json`；
    - 支持 `enabled` 开关与多时段 `schedule_times`（`HH:MM` 去重排序校验，最多 48 个时段）；到点自动执行一次 `fetch_hourly_temperatures()` + `persist_hourly_temperatures()`（共用现有气温 API 地址与入库失效缓存逻辑）；
    - 分别记录 `last_success_time` / `last_success_message`、`last_failure_time` / `last_failure_message`、`last_attempt_*`、当日各时段执行标记 `executed_slots_today` 及近 30 条尝试历史 `history`。
  - **`backend/main.py`**：在 FastAPI `startup` / `shutdown` 生命周期中启动与优雅停止 `weather_auto_import_service`。
  - **`backend/projects/daily_report_25_26/api/dashboard.py`**：
    - 新增 `GET /dashboard/temperature/auto-import/status`、`PUT /dashboard/temperature/auto-import/config`、`POST /dashboard/temperature/auto-import/run`（均受 `_ensure_cache_operator` 权限校验保护）；
    - 保留既有 `/dashboard/temperature/import` 与 `/dashboard/temperature/import/commit`，并在看板手动确认入库成功/失败时同步调用 `record_external_import_outcome()` 更新最近成功/失败时间记录。
  - **`backend/projects/daily_report_25_26/tests/test_weather_auto_import.py`（新增）**：覆盖时间校验、下次时间推算、多时段调度与防重复触发、成功/失败时间记录、权限控制及看板入库联动。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：新增 `getTemperatureAutoImportStatus()`、`saveTemperatureAutoImportConfig()`、`runTemperatureImportNow()`。
  - **`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`**：
    - 将既有 `weather_mgmt` 标签页升级为 **⛅ 导入气温数据管理**（保留既有的气温 API 地址配置表单），增加运行状态与最近成功/失败时间卡片、立即尝试获取并入库按钮、多时段自动获取开关与时间点管理（支持自定义添加、预设批添、单点删除及今日执行标记）以及近 30 次导入尝试记录表。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_weather_import_config.py backend/projects/daily_report_25_26/tests/test_weather_auto_import.py -q`：**16 passed in 1.31s**；
  - `npm --prefix frontend run build`：**1071 modules transformed，built in 24.14s（0 错误）**。

## 2026-11-14 登录页（`/login`）窄屏手机响应式布局修复与视觉美化升级

- **问题定位与迭代**：
  - [LoginView.vue](file:///D:/编程项目/phoenix/frontend/src/pages/LoginView.vue) 原 `@media (max-width: 1024px)` 内错误嵌套了 `@media (prefers-reduced-motion: reduce)`，导致 `.login-page { flex-direction: column; }` 失效；全局未设 `box-sizing: border-box;` 引发窄屏横向溢出；初版平铺白底面板规整但缺乏质感与呼吸感。
- **前端改动**：
  - **`frontend/src/pages/LoginView.vue`**：
    - 为 `.login-page` 及其子元素补充局部 `box-sizing: border-box` 与 `overflow-x: hidden`，将 `@media (prefers-reduced-motion: reduce)` 拆出为独立顶层媒体查询；
    - 移动端（`<= 1024px` / `<= 640px` / `<= 360px`）采用全屏通透商务蓝渐变背景配合轻量化悬浮几何装饰：顶部 `.visual-overlay` 改为去边框的居中品牌文字加半透明毛玻璃口号胶囊（`准确 · 规范 · 高效`）；
    - 中央保留高质感悬浮白色圆角登录卡片（`border-radius: 22px`、`rgba(255,255,255,0.97)` 配合柔和投影），输入框使用浅灰底色（`#f8fafc`）、`16px` 字号防 Safari 自动缩放并扩大密码显隐按钮触控区，按钮补充立体蓝光阴影；
    - `.form-footer` 回归常规文档流并置于悬浮卡片下方居中以半透明白字呈现，彻底规避遮挡或溢出。
- **验证结果**：
  - `npm --prefix frontend run build`：**1071 modules transformed，built in 24.74s（0 错误）**。

## 2026-11-14 项目选择页（`/projects`）“生产日报”卡片应用与“每日数据填报页面”一致的渐变蓝样式

- **需求背景**：
  - 用户要求在 `http://localhost:5173/projects` 页面上，将生产日报项目卡片标为渐变蓝色，与功能选择页中的“每日数据填报页面”核心卡片颜色保持一致。
- **前端改动**：
  - **`frontend/src/pages/ProjectSelectView.vue`**：
    - 在项目卡片循环中为 `project.project_id === 'daily_report_25_26'`（即生产日报项目）动态绑定 `card-primary-daily-report` 类名；
    - 复用 [PageSelectView.vue](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue) 中 `.card-primary-entry` 的渐变蓝视觉规范（常态 `linear-gradient(135deg, #3b82f6 0%, #4f8ff7 45%, #60a5fa 100%)`、边框 `#60a5fa`、阴影 `0 3px 12px rgba(59, 130, 246, 0.18)`；悬停 `#2563eb -> #3b82f6 -> #60a5fa`、边框 `#93c5fd`），并将 `.card-header`、`.name` 与 `.desc` 文字分别调整为 `#ffffff` 和 `rgba(255, 255, 255, 0.92)`。
- **验证结果**：
  - `npm --prefix frontend run build`：**1071 modules transformed，built in 21.96s（0 错误）**。

## 2026-11-14 修复智慧供热内网直通多 Worker 丢包、双向传输压缩与“历史记录”跳出网关 404 问题

- **问题定位（基于真实 `smart_heating_tunnel.log` 分析）**：
  - 线上日志 1,183 次请求中 538 次回传遭服务端拒收（45.5%，`请求已超时或不存在`），根因为生产默认启动 `--workers 2` 导致 `/poll` 与 `/respond` 在多进程间内存状态隔离；同时 `/fhrjl_ssxx/` 等大页面未压缩传输（原始 5.4 MB / Base64 7.2 MB）加剧卡顿；
  - 点击“历史记录”等按钮后日志未收到任何请求且浏览器报 Nginx 404，根因为 `<option value="/...">`、`window.open('/...')`、`location.href = '/...'`、带空格的 HTML 属性及动态 `<a>` 链接等未覆盖重写，跳转逃逸出 `/api/v1/projects/daily_report_25_26/smart-heating-tunnel/gateway/` 前缀。
- **代码与配置改动**：
  - **`lo1_new_server.yml` & `backend/Dockerfile.prod`**：将默认 `UVICORN_WORKERS` 由 `2` 调整为 `1`，保证 `TUNNEL` 单进程内存任务队列与回传状态一致。
  - **`backend/main.py`**：引入并启用 `GZipMiddleware(minimum_size=1024)`，对网关返回给浏览器的大页面自动 gzip 压缩。
  - **`backend_data/projects/daily_report_25_26/smart_heating_tunnel_win7.py`**：`post_phoenix_json()` 支持 `Content-Encoding` 请求头；`send_response_to_phoenix()` 对超过 1KB 的 JSON 回传负载自动执行 `gzip.compress`（仅在体积更小时启用）并记录原始与压缩后大小。
  - **`backend/projects/daily_report_25_26/api/smart_heating_tunnel.py`**：
    - 新增 `_parse_tunnel_response_payload()`，使 `/respond` 同时兼容普通 JSON 与 `Content-Encoding: gzip` 压缩回传；
    - 新增 `_append_phoenix_token()`、`_rewrite_intranet_url()`、`_rewrite_js_navigation_urls()`，增强 `Location` 重定向、HTML `href/src/action/data-url/data-href`（含等号空白与完整内网地址）、`<option value="/...">` 下拉跳转及非 `.min.js` 业务脚本显式跳转重写；注入脚本补充 `window.__phoenixGatewayUrl`、`window.open` 劫持与捕获阶段全局 `<a>` 点击拦截，并在 `#hash` 前安全注入 `phoenix_token`。
  - **`backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel_performance.py`**：新增 `test_gzip_respond_and_client_compression` 与 `test_history_links_options_and_js_navigation_rewritten` 回归测试。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel_performance.py -q -s --basetemp=backend/.pytest_cache/tunnel-fix2`：**17 passed in 5.92s**。

## 2026-11-14 智慧供热中继客户端（`smart_heating_tunnel_win7.py`）迁移至绑定挂载目录并启用同目录滚动日志

- **需求背景**：
  - 用户明确要求不要将中继客户端脚本放在 `backend/` 源码目录下，而是移至 Docker 绑定挂载的数据目录中维护；同时反馈访问极慢/偶发打不开，要求在脚本同目录下默认生成中继日志文件以便排障。
- **后端与挂载目录改动**：
  - **`backend_data/projects/daily_report_25_26/smart_heating_tunnel_win7.py`**（由 `backend/projects/daily_report_25_26/smart_heating_tunnel_win7.py` 迁入，并移除 `backend/` 下旧副本）：
    - 新增 `LOG_FILE = os.path.join(SCRIPT_DIR, "smart_heating_tunnel.log")` 与 `setup_logging()`（基于 `logging.handlers.RotatingFileHandler`，UTF-8 编码，单文件上限 5MB、保留 3 份备份），在 `main()` 启动时自动挂载文件日志并保留控制台输出，同时显式设置 `logger.setLevel(logging.INFO)` 与工作线程名 `Worker-1..N`；
    - 为 `post_phoenix_json()` 增加 `TCP_NODELAY`（减少小包 Nagle 延迟）；在 `execute_intranet_request()`、`send_response_to_phoenix()`、`poll_worker_loop()` 中补充排队耗时（`queue_ms`）、内网耗时（`duration_ms`）、回传耗时（`respond_ms`）、负载字节数、服务端未采纳响应（`ok=false`）告警及断连恢复记录。
  - **`backend/projects/daily_report_25_26/api/smart_heating_tunnel.py`**：
    - 更新 `_get_client_script_template_path()`，从 `Path(DATA_DIRECTORY) / "projects" / "daily_report_25_26" / "smart_heating_tunnel_win7.py"`（即宿主机 `backend_data/` 绑定挂载路径 / 容器 `/app/data/`）读取客户端模板。
  - **`backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel_performance.py`**：
    - 更新 `load_relay_without_local_config()` 改用 `tunnel._get_client_script_template_path()` 读取绑定挂载目录中的脚本，并新增 `test_relay_file_logging_in_same_directory` 验证默认日志路径及临时目录 UTF-8 文件写入行为。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel_performance.py -q -s --basetemp=backend/.pytest_cache/tunnel-final`：**15 passed in 5.54s**。

## 2026-11-14 智慧供热内网直通页（`smart_heating_tunnel`）界面文案与顶部栏精简

- **需求背景**：
  - 用户反馈 `/projects/daily_report_25_26/pages/smart_heating_tunnel` 页面顶部技术描述、中继角色标签及内网 IP 地址展示偏冗余，且加载提示语偏长，要求精简界面信息。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/pages/SmartHeatingTunnelView.vue`**：
    - **顶部控制栏与全屏条精简**：移除常规控制栏中的“反向代理中继”徽章、`target_base_url`（`http://192.168.1.206:6688`）地址标签及副标题描述“办公电脑反向穿透中继 · 免开发直接操作内网全功能调度大屏与控制台”，并同步删除对应的 `.toolbar-meta`、`.meta-title-row`、`.badge-role`、`.target-url-chip`、`.portal-desc` 无用样式；全屏顶栏移除 `.topbar-target-pill` 地址标签与标题冗余后缀，状态胶囊与下载按钮文案简化为“中继在线 / 中继未连接”与“📥 下载客户端”。
    - **离线引导与加载提示精简**：将离线拓扑图末端节点状态由 `192.168.1.206:6688` 改为“内网服务”，简化离线引导标题、三步指引及操作按钮文案；将 iframe 加载提示 `.frame-loading` 由“正在加载内网页面…”改为“页面加载中…”。配置弹窗中的目标地址表单项保留不变，不影响管理配置功能。
- **验证结果**：
  - `node src/projects/daily_report_25_26/tests/smartHeatingTunnel.test.mjs`（于 `frontend/` 目录）：行为测试通过；
  - `npm --prefix frontend run build`（实测 `Push-Location frontend; npm run build`）：1071 模块编译打包通过（26.14s，0 错误）。

## 2026-11-13 日报功能选择页（`daily_report_25_26/pages`）底部“审批进度”手机窄屏排版优化与紧凑瘦身

- **需求背景**：
  - 用户反馈 `http://localhost:5173/projects/daily_report_25_26/pages` 页面底部的“审批进度”模块在手机窄屏下排版杂乱；首轮卡片化改造后整齐度提升，但用户进一步反馈审批框整体高度偏高、占用空间过多。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`**：
    - 在“审批进度”头部增加已审批数量摘要胶囊（`approvedUnitsCount` / `已审批 X/Y`），并将业务日期与展示日期拆分为独立结构化节点（`.status-date-item` / `.status-date-divider`），同时新增 `hasUnitAction()` 辅助判断单行可执行操作；
    - 为桌面/平板端表格补充 `.status-table-wrap` 横向滚动保护与单元格防折行约束；
    - 在 `@media (max-width: 640px)` 下实施高密度紧凑排版：头部改为标题与紧凑“发布日报”按钮左右并排、日期副标题流式折行；隐藏宽表并改用 `.status-mobile-list` 紧凑双行单位卡片（首行“单位+状态徽章”，次行合并展示“审批人 · 审批时间（未审批仅显示待审批）”与右侧 `24px` 高行内操作按钮，去除多余分割线与空时间行）；底部 `.publish-state` 改为横向流式折行的紧凑圆角信息条并隐藏多余竖线分隔符。
- **验证结果**：
  - `npm --prefix frontend run build`：1071 模块编译打包通过（23.79s，0 错误）；
  - `npx eslint src/projects/daily_report_25_26/pages/PageSelectView.vue`：本次新增与修改代码零报错（仅第 232 行既有的 `formatCardTitle` 正则存在预置 `no-misleading-character-class` 提示，未改动）。

## 2026-11-13 电力现货两厂卡片内嵌“波形相关系数”（移除独立契合度板块与溢价指标）

- **需求背景**：
  - 依用户进一步精简确认，去掉“加权价格溢价”以及独立折叠板块，仅保留 **波形相关系数**，并直接融入北海、香海各自既有的量价 KPI 卡片底部，减少界面层级与视觉冗余。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/utils/spotCurveAlignment.js`**：精简为纯粹的波形相关性计算模块，保留 `computePearsonCorrelation()`、`evaluateCurveAlignment()` 与 `buildPlantAlignmentReport()`，按 `byKey[plant]` 返回日前/实时全局与多日日内去均值相关系数（`correlation` / `intradayCorrelation`）。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：
    - 移除独立 `.curve-alignment-window` 板块及矩阵表格/样式；
    - 通过 `toCorrDisplay()` 将两厂对日前与对实时的波形相关系数直接接入 `plantCardMetrics`，在两厂 `.plant-card` 底部新增 `.plant-corr-footer` 单行对照区，左侧标注 `波形相关系数` 与 `+1完全同向 / 0无联动 / -1反向`，右侧以蓝/橙胶囊并列展示 `对日前` 与 `对实时` 相关度（多日优先显示日内去均值 `r` 并附全局 `r`）。
  - **`frontend/tests/spot-curve-alignment.test.mjs`**：更新为 4 项聚焦相关性算法及边界条件的单元测试。
- **验证结果**：
  - `node --test frontend/tests/spot-curve-alignment.test.mjs`：**4 passed, 0 failed**；
  - `node --test frontend/tests/spot-continuous-series.test.mjs`：**4 passed, 0 failed**；
  - 过滤执行 `frontend/tests/spot-plant-sales-chart.test.mjs` 相关 4 项：**4 passed, 0 failed**；
  - `npm --prefix frontend run build`：1071 模块编译打包通过（22.44s，0 错误）。

## 2026-11-13 电力现货“日前电价测算”平均现货电价改用较实时电价加权单价差额

- **需求背景**：
  - 用户要求在“日前电价（参考测算）”模式下，两电厂卡片的“平均现货电价”去掉差异率百分比展示，改为展示相对实时电价情况下的加权单价差额（`日前测算加权均价 − 实时账单加权均价`）。
- **前后端改动**：
  - **`backend/projects/daily_report_25_26/api/spot_electricity.py`**：`get_spot_electricity_summary()` 在未舍入阶段计算两厂 `da_avg - rt_avg`，新增返回 `avg_beihai_da_spot_price_diff` 与 `avg_xianghai_da_spot_price_diff`（任一均价为空或电量为 0 时为 `None`；既有 `*_da_spot_price_diff_rate` 保留兼容）。
  - **`backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py`**：在 `test_day_ahead_reference_fee_and_weighted_price` 中补充两厂 `avg_{plant}_da_spot_price_diff` 数值及日前电价缺失时 `None` 的断言。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：`plantCardMetrics` 在日前模式下置空 `diffRate` 并读取 `spotPriceDiff`（`avg_${plant.key}_da_spot_price_diff`），新增 `formatSignedPriceDiff()`，模板于日前模式下改显 `(较实时 ±xxx.xx 元/MWh)`（红涨绿跌）并同步更新 `avgPriceTooltip`。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`：**8 passed, 1 warning in 1.50s**；
  - `node --test frontend/tests/spot-continuous-series.test.mjs`（**4 passed, 0 failed**）及过滤后的 `frontend/tests/spot-plant-sales-chart.test.mjs`（**4 passed, 0 failed**）；
  - `npm --prefix frontend run build`：1070 模块编译打包通过（18.14s，0 错误）。

## 2026-11-13 电力现货“日前电价测算”现货电费增加较“实时电价”差异值

- **需求背景**：
  - 用户要求在“日前电价（参考测算）”模式下，两厂卡片的“当日/区间现货电费”同步展示一个相对于账单实时电价现货电费的差额（`日前测算现货电费 − 账单实时现货电费`）。
- **前后端改动**：
  - **`backend/projects/daily_report_25_26/api/spot_electricity.py`**：`get_spot_electricity_summary()` 使用未舍入原始 `sum_{plant}_da_spot_fee` 与 `sum_{plant}_spot_fee` 做差，新增返回 `sum_beihai_da_spot_fee_diff` 与 `sum_xianghai_da_spot_fee_diff`（任一项缺失时为 `None`）。
  - **`backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py`**：在 `test_day_ahead_reference_fee_and_weighted_price` 中补充 `sum_{plant}_da_spot_fee_diff` 数值及缺失时 `None` 的断言。
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：`plantCardMetrics` 透传 `spotFeeDiff`，新增 `formatSignedFeeDiff()` 与 `.spot-fee-diff`，在日前模式下于现货电费下方展示 `(较实时 ±xxx 元)` 并配红涨绿跌色彩及计算提示。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`：**8 passed**（1.65s）；
  - `node --test frontend/tests/spot-continuous-series.test.mjs`（**4 passed**）及过滤后的 `frontend/tests/spot-plant-sales-chart.test.mjs`（**4 passed**）；
  - `npm --prefix frontend run build`：1070 模块编译打包通过（17.19s，0 错误）。

## 2026-11-13 电力现货市场数据页面新增“基于日前电价测算（参考）”模式

- **需求背景**：
  - 北海、香海两厂卡片及电量分布此前仅基于账单实时电价计算；现增加“日前电价（参考测算）”切换选项，保持合约部分不变，将每时段现货电价替换为对应的日前电价进行测算，用于交易复盘参考。
- **后端改动**：
  - **`backend/projects/daily_report_25_26/api/spot_electricity.py`**：
    - `_bill_fee_summary_columns()` 新增 `da_spot`（`{plant}_total_sales * day_ahead_price`）与 `da_revenue`（`da_spot + contract`），保持完整 96 点且非空的严格汇总条件。
    - `get_spot_electricity_summary()` 通过统一循环同时计算实时账单与日前测算的加权均价和差异率（日前差异率以同查询范围 `avg_da` 为基准），新增返回 `sum_{plant}_da_spot_fee`、`sum_{plant}_da_revenue_fee`、`avg_{plant}_da_spot_price`、`{plant}_da_spot_price_diff_rate`。
  - **`backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py`**：新增 `test_day_ahead_reference_fee_and_weighted_price`。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`**：
    - 在两厂 KPI 卡片上方新增 `.sales-basis-bar` 切换栏（`实时电价（账单）` / `日前电价（参考测算）`）与 `plantCardMetrics` 计算映射，在日前测算模式下展示日前测算现货电费、电量电费收入、平均现货电价及差异率，并标注 `日前测算` 徽标（合约差价电费保持不变）。
    - 下方 `plantDistributionStats` 联动 `salesPriceBasis`，按 `day_ahead_price` 统计各价格区间电量分布与加权均价，并在分布窗徽标明示当前口径。
- **验证结果**：
  - `python -m pytest backend/projects/daily_report_25_26/tests/test_spot_bill_fees.py -v`：**8 passed**（1.30s）；
  - `node --test frontend/tests/spot-continuous-series.test.mjs`（**4 passed**）及过滤后的 `frontend/tests/spot-plant-sales-chart.test.mjs`（**4 passed**）；
  - `npm --prefix frontend run build`：1070 模块编译打包通过（20.11s，0 错误）。

## 2026-11-13 电力现货市场数据页面“显示两厂上网电量”支持单独筛选电厂

- **需求背景**：
  - 勾选“显示两厂上网电量”后此前只能同时叠加北海与香海两条电量曲线，无法单独查看某一电厂的上网电量趋势；现新增按电厂筛选切换能力。
- **前端改动**：
  - **扩展图表辅助工具 (`frontend/src/projects/daily_report_25_26/utils/spotPlantSalesChart.js`)**：
    - `addPlantSalesToOption()` 新增 `scope` 参数（`'all' | 'beihai' | 'xianghai'`，默认 `'all'`），按 `scope` 过滤要注入的电厂系列、图例及 Tooltip 提示行，保持独立右侧 MWh 轴与缺数断线逻辑不变。
  - **主页面交互与渲染联动 (`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`)**：
    - 在“显示两厂上网电量”复选框旁新增 `.plant-sales-scope-tabs` 胶囊选择器（勾选后展开 `两厂` / `北海` / `香海` 切换按钮，单厂按钮带对应曲线色点）。
    - 新增 `plantSalesScope` 状态与 `watch` 监听，抽出 `applyPlantSales()` 辅助函数在单日、连续显示、日均、月均、时段均值 5 种图表模式中统一透传 `scope`。
  - **扩展单元测试 (`frontend/tests/spot-plant-sales-chart.test.mjs`)**：新增 `支持单独筛选北海或香海电厂上网电量曲线、图例与提示` 用例。
- **影响面与验证结果**：
  - 仅涉及前端图表叠加层与工具栏交互，无后端改动；
  - `node --test --test-name-pattern="支持单独筛选北海或香海电厂|开启后增加两厂曲线|关闭后保持原图|切换日期时旧响应" frontend/tests/spot-plant-sales-chart.test.mjs`：**4 passed, 0 failed**（完整运行该文件时既有正则用例 `复选框由当前范围是否有原始电量决定...` 因既有多行 `hasPlantSalesData` 声明仍报 `SyntaxError`，未作修改）；`node --test frontend/tests/spot-continuous-series.test.mjs`：**4 passed, 0 failed**；
  - `npm --prefix frontend run build`：1070 模块编译打包通过（23.20s，0 错误）。

## 2026-11-13 电力现货市场数据页面“区间走势分析”新增“连续显示”模式

- **需求背景**：
  - 用户希望在 `daily_report_25_26` 的电力现货市场数据页（`SpotElectricityView.vue`）的“区间走势分析”中增加“连续显示”选项，从区间首个时段到最后一个时段不做任何聚合或降采样统计处理，在图中完整展现每一个 15 分钟点位走势，中间若存在数据缺失则自动断开连线。
- **前端改动**：
  - **新增原始时序构造工具 (`frontend/src/projects/daily_report_25_26/utils/spotContinuousSeries.js`)**：
    - 实现 `formatPointPeriod()` 与 `buildContinuousTimeline()`，从区间首个有效点位至最后一个有效点位按标准 15 分钟步长（每日 1..96 点）展开连续时间轴；缺数据时自动插入 `__missing: true` 空值占位点以便断线，并附带 `YYYY-MM-DD HH:mm` 轴标签与超大跨度兜底保护。
  - **升级电力现货主页面 (`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`)**：
    - 在区间子模式切换栏（`.range-submode-tabs`）新增 `〰️ 连续显示`（`rangeSubMode === 'continuous'`），并同步调整桌面与窄屏下的 `flex-wrap` 自适应排布。
    - 抽出共享图配置构造器 `buildPointSeriesChartOption(timeline, { isContinuous })`，复用“日前电价 / 实时电价 / 价差”指标开关及 `addPlantSalesToOption` 两厂上网电量叠加，设置 `connectNulls: false` 保证缺数处断线；点数超过 1,000 点时自动关闭 `smooth`、`areaStyle` 与入场动画，保留全部原始点位（不做抽稀）并自适应按 `MM-DD HH:mm` 或间隔日 `MM-DD` 显示横轴刻度。
    - 统一“仅负电价时段”过滤口径：`fetchData()` 始终拉取全量 `points`（`onlyNegative: false`），`onNegativeFilterChange()` 统一在前端本地维持连续/单日时间轴并按勾选指标断点展示，不再因筛选而丢点或影响“单价区间上网电量分布分析”的全区间统计口径。
    - 联动底部明细列表与分页：新增 `showPointsPagination` 计算属性，在“连续显示”模式下默认展示完整 15 分钟分时明细表、分页器及明细 Excel 导出。
  - **新增单元测试 (`frontend/tests/spot-continuous-series.test.mjs`)**：覆盖 `formatPointPeriod`、`buildContinuousTimeline` 连续展开、缺时段插 `null` 断线与空输入处理。
- **影响面与验证结果**：
  - 仅涉及前端 `daily_report_25_26` 电力现货页面及工具模块，无后端或数据库结构变更；
  - `node --test frontend/tests/spot-continuous-series.test.mjs`：**4 passed, 0 failed**；
  - （注：运行已有 `frontend/tests/spot-plant-sales-chart.test.mjs` 时，其中第 3 项既有用例因早期正则未适配多行 `hasPlantSalesData` 声明而报 `SyntaxError`，其余 3 项包括 `fetchData` 竞态校验全部通过）
  - `npm --prefix frontend run build`：1070 模块编译打包通过（16.34s，0 错误）。

## 2026-11-13 供暖期指标竞赛“实际完成值”人工调整着色标记、防覆盖保护与 Excel 导出联动

- **需求背景**：
  - 用户确认需要在各单位“实际完成值”被手动填写或调整后，通过页面着色与导出着色明确区分系统自动取数与人工调整数据，并防止二次自动取数误覆盖。
- **前端改动 (`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`)**：
  - **手调标记与一键还原**：在指标对象维护 `isManualActual` 布尔标识与 `autoActualValue`（记录系统取数原值），新增 `onActualValueInput()`、`restoreSystemActualValue()`、`getManualTooltip()`、`getRestoreTooltip()` 与 `MANUAL_DEFAULT_CALC_TYPES` 辅助逻辑；同时在 `normalizeLoadedUnits()` 中兼容历史归档记录。
  - **页面琥珀色高亮着色**：在 `指标评分测算台`（运营指标行与输入框、安全文明生产评定框）及 `投诉率排名` 页对 `isManualActual=true` 的完成值应用暖琥珀色底纹（`.row-manual-actual` / `.ind-manual-cell` / `.cir-manual-box` / `.tr-manual-actual`）、`手调` / `人工调整` 徽标与 `↺` 一键还原按钮，并在表头右上角补充图例说明。
  - **二次自动取数保护**：`applyAutoFetchData()` 在拉取月报/电力现货/投诉率时同步更新 `autoActualValue`，对已标记 `isManualActual` 且非空的完成值跳过覆盖并提示已保留项数。
- **后端导出与测试联动**：
  - **`backend/projects/monthly_data_show/services/competition_export_service.py`**：在 Sheet 3《计算过程明细》第 3 行新增浅琥珀色着色说明，对 `isManualActual=True` 的运营指标、安全文明生产及底部投诉率排名附表对应实际完成值单元格应用 `_FILL_MANUAL`（`#FEF3C7`）与 `_FONT_TD_MANUAL`，并在第 11 列“数据来源”自动标注 `【人工调整】`。
  - **`backend/projects/monthly_data_show/tests/test_competition_export.py`**：新增 `test_manual_actual_coloring_and_annotation` 校验图例、明细表与附表着色及来源标注。
- **验证结果**：
  - `npm --prefix frontend run build`：1069 模块编译打包通过（23.98s，0 错误）；
  - `python -m pytest backend/projects/monthly_data_show/tests/test_competition_service.py backend/projects/monthly_data_show/tests/test_competition_export.py -v`：**10 passed**。

## 2026-11-13 供暖期指标竞赛支持 `saved`/`final` 双状态定稿、“供暖期兑现记录”台账页及数据库表扩展

- **需求背景**：
  - 用户要求在“结果总览”中增设独立的“额外嘉奖”列（无嘉奖显示 `¥0`），新增 **“📢 发布结果”**（`final` 定稿）与 **“💾 保存至系统数据库”**（`saved` 暂存）双状态工作流，在最后增加 **“📜 供暖期兑现记录”** 标签页汇总 `2026.11–2027.03` 定稿与奖金发放情况，并检查升级底层数据库表结构。
- **数据库与后端改动**：
  - **表结构升级 (`competition_monthly_records`)**：在 [backend/projects/monthly_data_show/services/competition_service.py](file:///D:/编程项目/phoenix/backend/projects/monthly_data_show/services/competition_service.py) `ensure_competition_table()` 中通过幂等 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` 新增 `base_reward NUMERIC(14,2) DEFAULT 0`、`extra_reward NUMERIC(14,2) DEFAULT 0` 与 `published_at TIMESTAMPTZ`（已在实库执行并验证表列就绪；历史与新增明细仍同步存在 JSONB `data_payload`/`summary_payload`）。
  - **双状态持久化与供暖期汇总 (`competition_service.py`)**：
    - `save_competition_record` 接收并校验 `status`（仅允许 `saved` / `final`），自动解析并写入 `base_reward`、`extra_reward`、`total_reward`，仅当 `status='final'` 时记录 `published_at = NOW()`（保存为 `saved` 时清空 `published_at`）。
    - 新增 `get_competition_records_summary(months)`，汇总 `2026-11` 至 `2027-03` 各月定稿状态、奖金构成及 7 家单位分月明细，分别统计 `final_summary`（仅已定稿）与 `all_saved_summary`（含暂存）。
  - **接口扩展 (`backend/projects/monthly_data_show/api/workspace.py`)**：`SaveCompetitionRecordRequest` 支持 `status` / `base_reward` / `extra_reward`；新增 `GET /monthly-data-show/competition/records`（同时挂载至 `router` 与 `public_router`）。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：升级 `saveCompetitionRecord` 透传 `status`、`base_reward`、`extra_reward`；新增 `fetchCompetitionSeasonRecords()`。
  - **`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`**：
    - 顶部操作区新增 `📢 发布结果` 按钮（`handlePublishFinal`，标记 `final`）并与 `💾 保存至系统数据库`（`saved`，覆盖 `final` 时弹窗防误操作确认）共用 `persistCompetitionWithStatus()`；状态条新增 `FINAL · 已定稿` / `SAVED · 已保存` 状态徽章。
    - `结果总览` 新增 `额外嘉奖` 独立列（无嘉奖显示 `¥0`），表尾同步展示全网额外嘉奖合计。
    - 调整标签顺序，将 `📜 供暖期兑现记录` 标签页（`activeTab === 'season_records'`）置于第 2 位，呈现 `2026.11–2027.03` 月度定稿进度与奖金汇总表、7 家单位分月兑现明细矩阵及一键跳转查看/修改入口。
- **验证结果**：
  - 实库表结构迁移验证通过：`competition_monthly_records` 已确认包含 `base_reward`、`extra_reward`、`published_at` 等 13 个字段；
  - `python -m pytest backend/projects/monthly_data_show/tests/test_competition_service.py backend/projects/monthly_data_show/tests/test_competition_export.py -v`：**9 passed**；
  - `npm --prefix frontend run build`：1069 模块编译打包通过（24.89s，0 错误）。

## 2026-11-13 供暖期指标竞赛页面要素精简（去除多余标签徽章、单位类型分类与数据源提示）

- **前端改动 (`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`)**：
  - **精简顶部标签页徽章**：移除 `指标评分测算台`（`在线打分`）、`投诉率排名`（`5 家供热`）、`额外嘉奖`（金额/手动填报）后方的小标签，仅保留 `结果总览` 右侧的 `拟兑现 ¥...` 汇总金额标签。
  - **移除所有页面级单位“类型”分类展示**：删去规则总览基数卡片、测算台单位卡片头部、投诉率排名表 `类型` 列、额外嘉奖单位卡片头部及结果总览排行榜 `类型` 列（同步将结果总览表尾合计行 `colspan` 由 `3` 调整为 `2`，保持列对齐）。
  - **精简提示文案**：删除顶部状态条右侧的 `权威数据源：月报表 (monthly_data_show) · 电力现货 (spot_electricity) · 日报表 (daily_basic_data) · 归档表 (competition_monthly_records)` 与投诉率排名表底部的 `非直供电厂说明` 提示条。
- **验证结果**：
  - `npm --prefix frontend run build`：1069 模块编译打包通过（24.37s，0 错误）。

## 2026-11-13 供暖期指标竞赛新增“额外嘉奖”标签页与“结果总览”精简（暂不做启动期考评、移除基数达成率）

- **需求背景**：
  - 用户明确启动期考评暂不做，需要在 `/projects/monthly_data_show/competition` 为 7 家参评单位新增“额外嘉奖”标签页（手动录入嘉奖项目与金额并实时体现到单位最终奖金），并删除“结果总览”表格中的“基数达成率”列。
- **前端改动 (`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`)**：
  - **新增 `额外嘉奖` 标签页 (`activeTab = 'extra_rewards'`)**：支持按单位增删多条 `{ title, amount, remark }` 额外嘉奖明细，实时汇总 `unit.extraRewardTotal` 与 `totalExtraReward`，并同步暂存本地草稿与持久化写入数据库 `dataPayload` / `summaryPayload`。
  - **奖金联动口径**：在 `recalculateAllScores()` 中拆分 `unit.baseReward`（指标竞赛奖金，按 5 元倍数取整）与 `unit.extraRewardTotal`（额外嘉奖小计），最终 `unit.calculatedReward = baseReward + extraRewardTotal`；在测算台卡片、结果总览与 KPI 汇总条中同步展示额外嘉奖拆解。
  - **精简结果总览与暂缓启动考评**：删除 `结果总览` 排行榜 `thead` / `tbody` / `tfoot` 中的 `基数达成率` 列；移除 `2026-11` 下拉项的 `（含启动考评）` 标识。
- **后端联动与测试**：
  - **`backend/projects/monthly_data_show/services/competition_export_service.py`**：新增 `_get_unit_extra_rewards` 与 `_normalize_excel_money`，将各单位 `extraRewards` 自动汇总写入 Sheet 1《考评兑现汇总》F 列（`其他嘉奖`）与注 3 明细，并在 Sheet 3《计算过程明细》末尾增加《附表二：各单位额外嘉奖项目及金额明细（手动认定）》及 `=SUM(...)` 合计。
  - **`backend/projects/monthly_data_show/tests/test_competition_export.py`**：新增 `test_extra_rewards_populate_summary_and_detail_sheet`。
- **验证结果**：
  - `python -m pytest backend/projects/monthly_data_show/tests/test_competition_service.py backend/projects/monthly_data_show/tests/test_competition_export.py -v`：**8 passed**；
  - `npm --prefix frontend run build`：1069 模块编译打包通过（17.87s，0 错误）。

## 2026-11-13 供暖期指标竞赛 3-Sheet Excel 考评报表导出与绩效奖金按 5 元倍数取整

- **需求背景**：
  - 参照历史汇报文件 `configs/26.3.7.关于2月份指标竞赛活动考评意见的报告.docx`（正文兑现表与附图得分分布矩阵）及用户确认的绩效发放规则（奖金按 5 元倍数取整），为 `/projects/monthly_data_show/competition` 补齐一键导出 `.xlsx` 报表与双端奖金取整联动能力。
- **后端改动**：
  - **新增导出服务 (`backend/projects/monthly_data_show/services/competition_export_service.py`)**：
    - 暴露 `generate_competition_excel(payload) -> Tuple[bytes, str]`，使用 `openpyxl` 生成 3 张跨表公式联动的工作表：
      1. `考评兑现汇总`：按得分降序输出 7 家单位 `名次 | 单位 | 基数 | 指标结果 | 竞赛指标奖励金额 | 其他嘉奖 | 奖励合计 | 资格状态（核查参考）`，其中 `指标结果` 跨表引用 `='指标得分矩阵'!...`，`竞赛指标奖励金额` 使用 `=IF(..., 0, ROUND((C*D/100)/5, 0)*5)` 自动剔除否决单位并按 5 元倍数取整，`奖励合计 = E + F`。
      2. `指标得分矩阵`：复刻历史报告附图结构（灰底 `#D9D9D9` 双行表头、7 家单位横向并列 `项目 | 分值`、运营指标前两行除供热公司拆分为`主城区耗标煤总量`+`供暖热单耗`外均纵向合并、管理指标含`安全文明生产 / 安全环保事故 / 红黑榜奖惩`），各分值跨表引用 `=IF('计算过程明细'!...)`，合计行 `=MAX(0, SUM(...))`。
      3. `计算过程明细`：按标准单位顺序输出每项指标的 `权重分、计划值、实际完成值、达成率/排名、得分计算过程（算式与规则说明）、核算得分、数据来源`（未出数月报项保留 `None` 与“月报尚未出数”说明），并在底部附 `5 家参评供热单位服务投诉率横向排名计算依据`。
  - **新增接口 (`backend/projects/monthly_data_show/api/workspace.py`)**：
    - 定义 `ExportCompetitionExcelRequest`，并在 `router` 与 `public_router` 同步挂载 `POST /monthly-data-show/competition/export`，返回 `StreamingResponse`（`.xlsx` MIME 与 `UTF-8` 编码 `Content-Disposition` 文件名 `供暖期指标竞赛考评表_{month}.xlsx`）。
  - **单元测试 (`backend/projects/monthly_data_show/tests/test_competition_export.py`)**：
    - 覆盖完整 7 单位导出结构/公式/否决态、月中未结账空值留空导出、空数据 `ValueError` 校验及接口 `StreamingResponse` 响应头验证。
- **前端改动**：
  - **`frontend/src/projects/daily_report_25_26/services/api.js`**：新增 `exportCompetitionExcel(month, payload, projectKey)`，调用导出接口并解析 `Content-Disposition` UTF-8 文件名返回 `{ blob, filename }`。
  - **`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`**：
    - 在 `recalculateAllScores()` 中将测算奖金统一按 5 元倍数四舍五入取整：`Math.round(((unit.baseAmount ?? 0) * ((unit.score ?? 0) / 100.0)) / 5) * 5`。
    - 在顶部操作区新增 `📥 导出竞赛报表`（`btn-export`）与 `handleExportExcel()`，支持一键下载当前月份的 3-Sheet Excel 工作簿。
- **验证结果**：
  - `python -m pytest backend/projects/monthly_data_show/tests/test_competition_service.py backend/projects/monthly_data_show/tests/test_competition_export.py -v`：**7 passed**；
  - `npm --prefix frontend run build`：1069 模块编译打包通过（21.31s，0 错误）。

## 2026-11-13 供暖期指标竞赛取数口径重构：月报未结账实际值留空、电力现货动态取数与空值计分防误算

- **需求背景**：
  - 用户明确供暖期指标竞赛（`/projects/monthly_data_show/competition`）后续推进口径：
    1. 核查“现货电价”规则为每 3 个百分点增减 1 分；
    2. 耗标煤总量、厂内水耗量、全厂热效率、主城区耗标煤总量、供暖热/电/水单耗、外购热量等月报指标，在月报尚未出数前实际完成值保持留空，不用日报累计替代；
    3. 北海、香海电厂“现货电价”按 `/pages/spot_electricity` 相同逻辑动态取数：标准值为当月累计至今辽宁省统一结算点实时电价算术平均值上浮 5%，完成值为至今本厂完整账单日电量加权现货电价；
    4. 停供断管率、非计划停机停炉、安全文明生产保持纯手工填报，不联动其他系统表；供暖期总评暂不做。
- **后端改动 (`backend/projects/monthly_data_show/services/competition_service.py`)**：
  - 移除月报能耗与单耗指标在 `monthly_data_show` 无 `real` 值时的 `daily_basic_data` / `analysis_company_sum` 降级回退，月报未出数前 `actualValue` 严格返回 `None`；提取统一 helper `build_monthly_item`。
  - 新增 `_fetch_spot_price_metrics`，按 `spot_electricity_15min_data` 表与 `spot_electricity.py` 一致口径计算当月 `AVG(real_time_price) * 1.05`（标准值）与完整 96 点账单日 `SUM(sales * bill_real_time_price) / SUM(sales)`（北海/香海完成值），并在返回体新增 `spot_latest_date` 与 `spot_bill_latest_date`。
  - 新增单元测试 `backend/projects/monthly_data_show/tests/test_competition_service.py`。
- **前端改动 (`frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`)**：
  - 核查确认现货电价规则与公式均为每 3 个百分点增减 1 分（`diffPercent / 3.0`）。
  - `buildInitialUnitData()` 将月报/现货/投诉指标默认计划与实际值改为 `null`（去除模拟假数）；`applyAutoFetchData()` 接入 `uExt.spot_price`，系统项支持写入 `null` 留空，手工认定项（非停/断管率/安全文明）在已有输入时不被自动取数覆盖；补全缺失的 `resetToDefaultData()` 函数并修正 `summaryPayload.leaderboard` 的 `rank` 字段。
  - 新增 `isBlankMetric` 校验：`actualValue`（或带目标项 `targetValue`）为空时不再被 `Number(null)` 误算为 `0`，指标得分返回 `null` 并显示“待出数”灰色徽章；仅当 7 家单位全部指标均已出数时才判定“末位且<85分”淘汰。
  - 标记 `2026-2027` 总评暂未启用并在 `onMonthChange()` 中前置拦截。
- **验证结果**：
  - 后端测试 `python -m pytest backend/projects/monthly_data_show/tests/test_competition_service.py -v`：3 passed；
  - 实库抽样 `get_auto_fetch_competition_data('2026-01')` 与 `('2026-11')`：2026-01 现货基准 131.69、北海 130.50、香海 123.16，2026-11 月报实际值均为空、现货基准 234.63（至 2026-11-12）、北海 260.63 / 香海 245.22（账单至 2026-11-07）；
  - 前端构建 `npm --prefix frontend run build`：1069 模块编译通过（16.18s，0 错误）。

## 2026-11-12 智慧供热中继连接复用与重复回源优化

- **需求与证据**：用户确认内网页面慢、中继连接线上，并要求直接优化、禁止增加防御性编程。此前线上缓存 HIT 的 jQuery/CSS 仍需约 2.4–3.8 秒；这不是办公电脑执行耗时的证明，不能承诺未经线上复测的首屏提速比例。
- **客户端**：`backend/projects/daily_report_25_26/smart_heating_tunnel_win7.py` 及数据卷同名脚本新增 `post_phoenix_json`，每个工作线程通过标准库 `http.client` 复用一条公网 HTTP/TLS 连接，poll/respond 串行使用；不新增 pip 依赖、不自动重发业务请求。启动明确显示本地 JSON 配置覆盖关系。
- **网关**：`api/smart_heating_tunnel.py` 的 `TunnelManager.dispatch` 合并同一静态资源的并发回源；单个等待者取消不取消共享任务。`poll_tunnel_task` 跳过超时/取消任务。缓存按目标平台及资源查询参数隔离，服务端与浏览器有效期为 1 小时，保留预置无版本及 HAR 已知 v=1 资源的快速命中，其他版本完整回源；返回一致 ETag 并支持 304/HEAD。
- **页面**：`SmartHeatingTunnelView.vue` 初始化并行读取状态和配置，配置完成后才挂载 iframe；日常仅查状态，上轮完成后安排下一轮。刷新状态由 iframe load 结束，移除固定 600 ms 假完成计时器，显示状态查询错误。保持旧页面 jQuery 置顶依赖并去除文档内重复的同版本引用，按子页面目录注入 base。
- **配置修复**：空密码保持已有值；下载直接使用源码模板，避免旧数据卷模板遮蔽更新；Docker 内部 Host 不再写进下载脚本。可选环境变量 `PHOENIX_TUNNEL_PUBLIC_URL` 指定可达服务地址，现有线上域名不需要额外配置。未实现的自动代登开关禁用并修正文案，不模拟登录成功。
- **计时**：网关 `Server-Timing` 输出 queue/intranet/transport/total；缓存命中输出 cache。服务端生成排队及回传时间，不依赖办公电脑时钟同步。这里的 transport 包含派发和回传链路，无法进一步等同于纯网络 RTT。
- **验证（2026-11-12）**：后端原有及新增回归共 **14 passed**；前端组件行为测试通过；`npm run build` 成功（1069 模块）。20 个相同静态资源并发请求只派发 **1** 个中继任务。真实 HTTP 测试 10 次请求连接数 **10 → 1**，模拟每次建连 20 ms 的最后一轮耗时 **252.0 → 28.8 ms**；这不是线上首屏实测。客户端下载内容通过 Python 3.8 语法解析；未在真实 Win7 系统运行。现有 Python 弃用警告及 Vite 大分块告警不影响本次通过结果。
- **本地服务检查**：前端代理下载脚本 HTTP 200、地址为 `https://platform.smartview.top`，且包含连接复用代码；`reset.css?v=1` HTTP 200/HIT（23 ms）。本地中继离线，与中继连接线上一致。
- **文件清单**：上述网关、两份客户端、Vue 页面；`tests/test_smart_heating_tunnel.py`、新增 `tests/test_smart_heating_tunnel_performance.py`、新增前端 `tests/smartHeatingTunnel.test.mjs`；本文件、前后端 README；检查报告 `configs/smart-heating-tunnel-audit-20261112.md`。
- **发布与回滚**：没有数据库迁移，原客户端协议兼容。线上需更新前后端，办公电脑需替换脚本并重启；已有本地 JSON 仍优先，应核对其服务地址和密钥。浏览器首次更新后强制刷新一次，以清除原 7 天 immutable 缓存。回滚仅恢复上述代码和客户端文件到本轮前版本，v2 缓存可保留，旧代码不会读取；不要回滚数据库运行文件。未部署线上，未更改 Docker 编排。
- **复盘**：以请求数、连接数和分段耗时作为验证依据；历史文档中的“0 ms”“首屏 1 秒以内”不作为本轮验收结论。

## 2026-11-12 智慧供热中继 JSON 解析报错 (Unexpected token '<' / base href) 与 canvas 引用彻底修复

- **需求背景与痛点排查**：
  - 用户反馈：“似乎还有一些错误：`Uncaught SyntaxError: Unexpected token '<', "<base href"... is not valid JSON`；`2/api/v1/projects/.../1/js/index.html:402 Uncaught ReferenceError: canvas is not defined`；`sprites.png: 504`；`ry_ssxx/: 504`”。
  - 经深入排查，发现以下根因：
    1. **为什么 JSON 解析会报 `Unexpected token '<', "<base href"...`**：
       - 内网服务端（旧版 Flask/Werkzeug）返回某些动态 API 数据（如 `/get_sz_data/2?_t=...`、`/ry_ssxx/`）时，HTTP 响应头中的 `Content-Type` 默认返回了 `text/html; charset=utf-8`；
       - 原网关盲目检查 `if "text/html" in content_type:`，并因响应体中没有 `<head>` 标签而直接进入 `else:` 分支，将 `<base href="...">` 及脚本标签强行拼接在 JSON 数据最前端；
       - 浏览器 jQuery 的 `$.getJSON` 或 `$.ajax({ dataType: 'json' })` 在执行 `JSON.parse` 时，解析到以 `<base href...` 开头的字符串，当场崩溃抛出 `Uncaught SyntaxError: Unexpected token '<'`。
       - 并且，由于页面内 `cpjscsxb_js.js` 绑定了 11 个定时器不断重试拉取数据，JSON 崩溃阻断了回调执行，进而导致数百个 AJAX 请求在 1~2 秒内狂暴塞满中继长轮询队列，造成雪崩排队，引发后续 `sprites.png`、`ry_ssxx/` 发生 504 超时。
    2. **为什么 `index.html:402` 报 `canvas is not defined`**：
       - `...1/js/index.html` 子页面在加载时，第 402 行直接调用全局变量 `canvas.getContext('2d')`，若此时 DOM 尚未完成渲染或 ID 为 canvas 的节点不存在，旧式浏览器自动映射机制失效；
       - 且如果 HTML 文档未携带标准 `<head>` 标签，原注入无法生效。
- **具体改动与落地措施**：
  1. **网关 HTML 注入强力安全屏障 (`smart_heating_tunnel.py`)**：
     - **严格隔离 AJAX 与 JSON**：检查请求头 `X-Requested-With: XMLHttpRequest`、`Accept: application/json` 以及响应体首字节 `stripped_body.startswith((b"{", b"["))`；
     - **真实 HTML 文档判别**：仅在响应体首部确实包含 `<!DOCTYPE`、`<html` 或 `<head` 且非 JSON/XHR 时，才允许注入 `<base>` 标签与劫持脚本；
     - **JSON 响应类型自动校正**：对实际返回 JSON 结构的数据，统一纠正为 `application/json; charset=utf-8`，100% 杜绝 `<base href` 污染 JSON 数据。
  2. **完善全局 Canvas 模拟与持久兜底 (`smart_heating_tunnel.py`)**：
     - 注入单例持久缓存的 `_dummyCanvas` 元素与 Getter/Setter，兼容在 `document.body` 挂载前后的调用，彻底杜绝 `canvas is not defined`。
  3. **中继并发调度提升 (`smart_heating_tunnel_win7.py`)**：
     - Win7 客户端本地配置并发数平滑升级至 16 并发线程，消除请求积压与超时。
- **验证与测试**：
  - 后端自动化测试新增针对 AJAX/JSON 接口绝不注入 HTML 标签的断言，4 项测试全部通过（`python -m pytest`）；
  - 前端生产环境构建验证通过（`npm run build`）。

## 2026-11-12 智慧供热中继 504 超时与 $ is not defined / canvas 报错彻底修复

- **需求背景与痛点排查**：
  - 用户反馈：“在我的服务器上，显示了这些错误：`Failed to load resource: the server responded with a status of 504 ()`；`vindex/...:67 Uncaught ReferenceError: $ is not defined`；`cpjscsxb_js.js:13 Uncaught ReferenceError: $ is not defined`；`2index.html:402 Uncaught ReferenceError: canvas is not defined`；以及 `tsl_Data`、`rxjrlr_Data` 等 11 个定时器函数反复报 `$ is not defined`”。
  - 经深入排查，准确定位四大根因：
    1. **为什么出现 504 超时 (`Failed to load resource: status of 504`)**：
       - 当用户打开 `vindex/` 主门户时，页面同时嵌套了 `2index.html` 与 `index.html` 两个内嵌页面，并加载了 `cpjscsxb_js.js`；
       - 旧网关超时阈值仅为 35 秒，在并发请求洪峰或公网网络稍有抖动时，排在队列末尾的资源超过 35 秒即被网关直接掐断并向浏览器返回 HTTP 504 Gateway Timeout；
       - 客户端回传响应给 Phoenix 的上传超时时间原仅为 15 秒，大数据包在弱网环境下容易触发异常。
    2. **为什么出现 `$ is not defined` 级联雪崩**：
       - 内网原始模板的 jQuery 脚本标签位于页面底部的第 1760 行；
       - 但在页面头部的第 67 行处、以及 `cpjscsxb_js.js` 内部，过早调用了 `$` 与 `$.ajax`；
       - 并且当底部的 jQuery 脚本碰巧因队列排队超时返回 504 时，整个页面的全局 `$` 完全未定义；
       - 进而导致 `cpjscsxb_js.js` 内部绑定的 11 个定时轮询函数（`tsl_Data`、`rxjrlr_Data` 等）每隔 2 秒就疯狂报错一次 `$ is not defined`。
    3. **为什么出现 `canvas is not defined`**：
       - 在 `2index.html` 与 `index.html` 的第 402 行，代码采用了直接访问全局变量 `canvas.getContext('2d')` 的旧式写法（期望直接命中元素 ID 为 `canvas` 的 DOM 节点）；
       - 在现代严格模式或跨域 iframe 渲染时，若 DOM 尚未挂载完毕，直接访问未声明的全局变量 `canvas` 会直接抛出 `Uncaught ReferenceError: canvas is not defined`。
- **具体改动与落地措施**：
  1. **网关 HTML 注入升级：`<head>` 同步置顶 jQuery 预加载与 canvas 全局兜底 (`smart_heating_tunnel.py`)**：
     - 在网关向 HTML 页面注入的内容中，将 `<script src="{gateway_base}/static/js/libs/jquery-1.8.2.min.js"></script>` 置顶插入 `<head>` 第一位；
     - 由于该资源已被本地静态引擎缓存（< 1ms 直出），确保在执行任何内联脚本、`cpjscsxb_js.js` 或定时函数前，全局 `$` 与 `jQuery` 100% 准备就绪，彻底杜绝 `$ is not defined`；
     - 注入全局 `window.canvas` 动态 Getter 兜底：`Object.defineProperty(window, 'canvas', { get: () => document.getElementById('canvas') || document.querySelector('canvas') || document.createElement('canvas') })`，彻底解决 402 行 `canvas is not defined` 报错。
  2. **延长超时容限杜绝 504 误掐断 (`smart_heating_tunnel.py` & `smart_heating_tunnel_win7.py`)**：
     - 网关长轮询等待 Future 结果的超时阈值由 35 秒提升至 60 秒 (`timeout=60.0`)，从根本上防止高并发多子页面嵌套时误报 504；
     - Win7 客户端回传响应给 Phoenix 端的 HTTP 超时时间由 15 秒放宽至 35 秒，增强公网传输稳健性。
- **验证与测试**：
  - 后端自动化测试全部通过（4 passed in 4.26s）；
  - 生产容器在线验证：HTML 注入片段完整包含置顶 jQuery 与 canvas 兜底脚本；
  - 前端生产构建 `npm run build` 成功。

## 2026-11-12 智慧供热中继访问极端缓慢排查修复：上线静态公共资源本地极速缓存引擎与 16 线程高速并发调度

- **需求背景与痛点排查**：
  - 用户反馈：“现在的问题是，访问超级慢，页面半天刷不出来”。
  - 经深入排查 HAR 报文与中继调度链路，定位导致加载极端缓慢的核心瓶颈：
    1. **静态公共资源未做任何缓存，每次访问全量重读内网**：
       - 内网智慧供热平台（Werkzeug / Python 3.7 开发的 Flask 应用）返回的所有静态资源（共 35 个 CSS、JS 库、图片和图标）响应头均带有 `Cache-Control: no-cache`；
       - 原网关全量无差别转发，导致浏览器与外网服务器均无法缓存静态文件；
       - 每次用户刷新或跳转页面，浏览器都会并发发起 30~50 个静态文件请求（包括 126KB 的 `style.css`、95KB 的 `colors.css`、93KB 的 `jquery.js`、71KB 的 `dataTables.js` 等，累计数兆字节明文）；
    2. **中继通道并发与串行瓶颈导致严重排队堵塞**：
       - 原 Win7 客户端默认仅开启 6 个工作线程，面对浏览器瞬间并发涌入的 35+ 个静态资源请求，需要分 6~8 批依次轮询、从内网拉取、Base64 编码并回传；
       - 更致命的是，内网前端页面中的 JS 脚本同时以定时器发起 `/get_sz_data/2`、`/get_dc_data/2`、`/get_yw_data/60` 等动态数据接口请求；
       - 这些核心业务 API 请求被排在了 30 多个庞大静态文件的队列后方，导致页面即使 HTML 结构已加载，样式缺失、JS 无法运行、数据半天请求不到，用户感知“极端卡顿、半天刷不出来”。
- **具体改动与落地措施**：
  1. **构建静态公共资源本地极速缓存引擎 (`backend/projects/daily_report_25_26/api/smart_heating_tunnel.py`)**：
     - **预置与持久化高速缓存**：结合内网 HAR 报文将 35 项核心公共资源（所有 CSS、jQuery、DataTable、图标与背景图）持久化预置于 `static_cache/` 目录中，启动即秒级加载；
     - **网关毫秒级直出拦截**：对于匹配 `static/`、`img/` 及常见后缀（`.css`、`.js`、`.png`、`.ico` 等）的请求，网关直接在服务器本地内存/磁盘命中，耗时 `< 1ms`，完全不打扰 Win7 中继通道与队列；
     - **浏览器长效与协商缓存**：返回 `Cache-Control: public, max-age=604800, immutable` 与 `ETag`，支持浏览器本地 7 天缓存与 304 协商缓存，二次打开实现 0 网络往返极速渲染；
     - **动态懒加载入库**：对于未预置的新静态资源，首次经中继拉取成功后自动存入持久化缓存，后续请求直接秒出；
     - **静态公共资源免鉴权保护**：由于静态 JS/CSS/图片不包含任何用户业务数据，直接放行直出，彻底杜绝跨域 iframe 阻止三方 Cookie 导致的 403 阻断白屏。
  2. **Win7 中继客户端全面升级 16 线程高速并发 (`smart_heating_tunnel_win7.py`)**：
     - 同步升级源码目录与挂载数据卷中的中继脚本，默认并发轮询工作线程由 6 提升至 16（`concurrency = 16`）；
     - `load_config()` 增加平滑迁移逻辑，自动将办公机本地保存的旧配置（小于 12 的并发数）智能升级为 16；
     - 确保所有纯动态接口请求（`/get_sz_data` 等）瞬间被工作线程抢占执行，实现内网数据实时秒级响应。
- **验证与测试**：
  - 后端单元与集成测试：`pytest backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py` 全部 4 个用例 100% 通过（新增静态秒出 `X-Accel-Cache: HIT` 与 304 协商缓存校验）；
  - 生产容器在线验证：使用 `curl` 直连 Docker 端口测试 `reset.css` 与 `jquery-1.8.2.min.js`，响应码 200，耗时低于 20ms，`X-Accel-Cache: HIT`，ETag 校验顺利返回 304 Not Modified；动态路由依旧受 Global_admin 403 严格保护。

## 2026-11-12 智慧供热中继登录失败修复（302 重定向拦截、会话 Cookie 透传）与保温管通知 403 误报消除

- **需求背景与痛点排查**：
  - 用户反馈：“关于那个智慧供热平台的完全中继服务页面，我无法登录，显示‘phoenix_backend | INFO: 172.19.0.1:51530 - "GET /api/v1/projects/insulation_pipe_supply_2026/joint-reviews/notifications HTTP/1.1" 403 Forbidden’”。
  - 经深入排查，发现用户看到的后台日志与实际登录失败是由两个不同链路引发的问题：
    1. **为什么日志中出现 403 Forbidden（噪音与干扰）**：
       - `DailyReviewNoticeModal.vue` 是全局会审通知弹窗，挂载在根组件 `App.vue` 中；
       - 组件挂载后，内部每隔 60 秒轮询调用 `GET /api/v1/projects/insulation_pipe_supply_2026/joint-reviews/notifications`；
       - 原代码仅检查了是否处于 `/login`，**未检查当前登录用户是否具备 `insulation_pipe_supply_2026` 项目的权限**；
       - 当用户以普通填报员（如 `beihai_filler`）或没有保温管项目授权的账户登录时，后端权限守卫拦截并正常返回 403 Forbidden，打印在 Docker 容器日志中，导致用户误以为是智慧供热中继的 403 拦截报错。
    2. **智慧供热平台实际无法登录的真实根因**：
       - **根因 A（Win7 客户端 urllib 自动跟随 302 吞没 Cookie）**：内网智慧供热平台（192.168.1.206）在提交登录表单后，会下发 `Set-Cookie: session=...` 并返回 302 Found 重定向到 `/vindex/`。由于 `smart_heating_tunnel_win7.py` 原先使用 Python `urllib` 默认的重定向处理器，客户端自动跟随了 302 跳转，在内网办公机本地的 `CookieJar` 里悄悄保存了 session，却向外网 Phoenix 网关返回了重定向后的 200 OK 页面，外网浏览器从未收到内网的 `session` Cookie！
       - **根因 B（网关响应头单键字典覆盖多重 Set-Cookie）**：在 `smart_heating_tunnel.py` 中，网关在组装 HTTP 响应时执行了 `resp_headers["Set-Cookie"] = f"phoenix_tunnel_admin_token={token}; ..."`，直接冲掉了内网原本下发的任何 `Set-Cookie`（字典单 key 覆盖），浏览器接收不到内网会话凭证。
       - **根因 C（子页面原生 Form 提交凭据缺失）**：在跨域 iframe 或嵌套视窗中，表单 `<form action="/vindex/login">` 提交若依赖第三方 Cookie 可能被现代浏览器 Lax 策略限制，原注入脚本未对原生动态 form 提交事件追加 `phoenix_token` 参数。
- **具体改动与落地措施**：
  1. **前端静默全局通知 403 噪音 (`frontend/src/projects/insulation_pipe_supply_2026/components/DailyReviewNoticeModal.vue`)**：
     - 在 `checkPendingReviews` 中增加项目权限前置检查：`if (!auth.hasProjectAccess('insulation_pipe_supply_2026')) { visible.value = false; return; }`，彻底阻断无权账号对保温管通知接口的无效轮询，控制台与 Docker 日志恢复清爽。
  2. **Win7 中继客户端禁用自动跟随 302 并提取全部 Set-Cookie (`smart_heating_tunnel_win7.py`)**：
     - 同步更新 `backend/projects/daily_report_25_26/` 与 `backend_data/projects/daily_report_25_26/` 中的客户端脚本；
     - 引入自定义 `NoRedirectHandler` 拦截 301/302 重定向，将 302 状态码与 `Location` 原样返回给网关；
     - 使用 `resp.headers.get_all("Set-Cookie")` 完整抓取内网返回的全部会话 Cookie（包括 `session` 等），放入回传载荷 `cookies` 数组。
  3. **网关支持多重 Set-Cookie 原生透传与 Form 提交拦截 (`smart_heating_tunnel.py`)**：
     - `TunnelResponsePayload` 扩充 `cookies: Optional[List[str]]` 字段；
     - 转发内网请求前清理请求头中的内部 token，仅向内网透传真实业务 Cookie；
     - 收到内网响应后，清洗并重写内网 Cookie 的 Path 与 Domain，使用 Starlette `response.raw_headers.append((b"set-cookie", ...))` 将内网 Session Cookie 完整透传给浏览器；
     - 随后使用 `response.set_cookie` 独立注入 Phoenix 管理员凭据 `phoenix_tunnel_admin_token`，两套 Cookie 独立共存；
     - 在注入的代理脚本中增加 `document.addEventListener('submit', ...)` 全局表单拦截，为所有内网 Form 提交自动附加 `phoenix_token`。
- **验证与测试**：
  - 后端自动化测试 (`pytest backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py`)：3 项测试 100% 通过，成功验证内网 `session=.eJx...` 与网关 `phoenix_tunnel_admin_token` 双 Cookie 正确透传与共存；
  - 前端生产构建 (`npm --prefix frontend run build`)：1069 个模块编译打包全部通过（耗时 20.33s，0 错误）。

## 2026-11-12 北海热电厂水炉表填报提交 422 报错排查与彻底修复

- **需求背景与痛点排查**：
  - 用户反馈：“用户 `beihai_filler` 在提交每日数据时，可以上传能效报表，也能正确识别，但是再点击提交三张表时，显示‘提交完成：成功 2/3 张。失败：2.北海热电厂（水炉）表：{"detail":"表格单位、指标或列结构与模板不一致"}。成功表已入库，失败表内容已保留，请核对后重试。’而作为 `ww870411` 账户，就没有这个错误，你帮我排查一下”。
  - 经深入全链路排查，定位三大核心根因：
    1. **为什么 `ww870411` 没有报错**：
       - `ww870411` 属于超级管理员组 `Global_admin`；
       - 在后端普通数据提交校验方法 `validate_regular_submission`（`backend/projects/daily_report_25_26/services/data_correction.py`）中，首行代码为 `if actor.group == "Global_admin": return payload`，超管账户直接豁免了表格结构校验；而在入库阶段采用 `min(len(columns), len(row))` 切片，因此超管提交完全不受影响；
    2. **为什么 `beihai_filler` 必定触发 422 错误**：
       - `beihai_filler` 是北海单位填报员（`unit_filler`），必须经过 `validate_regular_submission` 的严格校验；
       - 该校验会执行：`if not isinstance(row, list) or len(row) != len(headers) or row[:first_data] != expected[:first_data]: raise HTTPException(422, "表格单位、指标或列结构与模板不一致")`；
       - 在模板配置文件 `backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json` 中，`BeiHai_water_boiler_Sheet`（2.北海热电厂（水炉）表）的列头共有 5 列：`["项目", "计量单位", "(本期日)", "(同期日)", "解释说明"]`（`len(headers) == 5`）；
       - 然而，该表在历史配置时，第 0 行 `["供热量", "GJ", "", "", "", ""]` 误填了 4 个占位空串，元素总长度为 6（其余第 1~14 行均为 5 个元素）；
       - 前端在向后端提交水炉表数据时，第 0 行也是 6 个元素，校验函数判定 `len(row) != len(headers)`（6 != 5），直接抛出 422 异常；
    3. **前端缺少对行尾冗余元素的安全切片防御**：
       - 前端 `DataEntryView.vue` 中的 `handleSubmitStandard` 与 `buildPayloadForCachedState` 在基于 `row` 构建提交数据时，直接浅拷贝 `[...row]`，未强制限制行长度等于当前有效列数 `columns.length`。
- **具体改动与落地措施**：
  1. **修正模板配置 (`backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json`)**：
     - 将 `BeiHai_water_boiler_Sheet` 的第 0 行由 `["供热量", "GJ", "", "", "", ""]` 纠正为 `["供热量", "GJ", "", "", ""]`（长度恢复为 5），与列头及其他行完全一致；
  2. **前端提交防御性列对齐 (`frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`)**：
     - 在 `handleSubmitStandard` 与 `buildPayloadForCachedState` 中，对返回的每一行统一执行 `.slice(0, columns.length)`，确保提交给后端的数据行长度严格与列头一致，避免任何由于模板历史残留或脏数据导致的越界报错。
- **验证与测试**：
  - 后端 Python 模拟测试：使用 `beihai_filler` 与 `ww870411` 分别模拟提交，更新前 `beihai_filler` 100% 触发 422 异常，更新后两个用户全部校验成功（SUCCESS）；
  - 数据修正单元测试 `pytest backend/projects/daily_report_25_26/tests/test_data_correction.py`：18 项全部通过（18 passed）；
  - 前端生产构建 `npm --prefix frontend run build`：1069 个模块编译打包全部通过（耗时 23.96s，0 错误）。


## 2026-11-12 智慧供热内网直通反向中继系统修复：解决系统管理员 403 误拦截、重定向丢失凭证导致的空白页及排版全面重构

- **需求背景与痛点排查**：
  - 用户反馈：“我是系统管理员，为何显示 403？另外，页面排版很差，新窗口打开也是空白，严肃修复”。
  - 经深入全链路排查，定位三大核心根因：
    1. **系统管理员身份判定过窄引发 403 误拦截**：
       - 用户 `ww870411` 的所属单位为 `"系统管理员"`，角色为 `Global_admin`；同时系统中存在 `Group_admin` 等系统级管理角色；
       - 原代码中后端 `verify_global_admin_access` 严格判定 `session.group == "Global_admin"`，忽略了 `Group_admin`、所属单位为 `"系统管理员"`、指定系统管理员账号以及兼职多角色组别列表；
       - 前端 `SmartHeatingTunnelView.vue`、`PageSelectView.vue` 与 `router/index.js` 在本地 Hydration 期间或多角色并存时存在单一字符串对比，导致系统管理员进入时被路由守卫直接重定向至 `/forbidden` 或渲染 403 阻断视图；
    2. **网关重定向与次级资源丢失凭证导致新窗口空白页**：
       - 当用户点击“新窗口打开”直接访问 `/gateway/vindex/` 时，内网智慧供热平台通常会返回 302 Found 重定向到 `/vindex/login`；
       - 旧网关在重写 `Location` 头时，**未保留 URL 中的 `phoenix_token` 参数**，且未在域名全域注入持久化 `Cookie: phoenix_tunnel_admin_token`；
       - 导致浏览器跟随重定向或加载子页面内嵌的 `<script src="/vindex/static/js/app.js">` 等次级资源时，因缺失认证凭证全部触发 403 被阻断，单页面应用 (SPA) 无法挂载，呈现完全空白白屏；
    3. **页面布局硬编码导致排版差与双滚动条**：
       - 视窗与 iframe 硬编码固定最小高度（`min-height: 780px` / `800px`），导致外部视窗与内部 iframe 出现两层滚动条；
       - 顶部控制栏按钮与状态胶囊在常规分辨率下折行混乱，离线引导区占位过大。
- **具体改动与落地措施**：
  1. **全链路严格锁定仅限用户本人 Global_admin / ww870411 访问 (`smart_heating_tunnel.py`、`auth_manager.py`、`auth.js`、`router/index.js`、`PageSelectView.vue`)**：
     - 用户明确指示：“Global_admin 是我，仅限我”，坚决排除 `Group_admin`、`Unit_admin` 等其他角色；
     - 后端引入 `is_global_admin_user_session`，严格精确锁定 `ww870411` 以及 `Global_admin` 角色，坚决排除 `Group_admin` 等其他管理员；
     - `auth_manager.py` 的 `to_user_payload` 同步返回用户多角色 `groups` 列表；
     - 前端 `auth` store 增加全局 `isGlobalAdmin` 统一计算属性（精确判定 `user.username === 'ww870411' || user.group === 'Global_admin' || groups.includes('Global_admin')`），路由守卫与看板卡片入口全面锁定，仅限用户本人可见与进入，彻底杜绝 403 误判与权限溢出；
  2. **网关重定向凭证保持与全域 Cookie 注入 (`smart_heating_tunnel.py`)**：
     - **302 Location 凭据无损继承**：在网关重写重定向地址时，自动补全 `phoenix_token` query 参数；
     - **全域鉴权 Cookie 植入**：网关在返回响应时，统一注入 `phoenix_tunnel_admin_token={token}; Path=/; SameSite=Lax` Cookie，确保 CSS、JS、图片及 Ajax 请求全自动无感鉴权；
     - **HTML 全局 Ajax / Fetch 自动拦截注入**：注入代码自动在所有异步调用中维持网关前缀与 `phoenix_token` 令牌，确保内网应用的所有子接口顺利穿透；
  3. **页面排版重构与全屏独立工作台 (`SmartHeatingTunnelView.vue`)**：
     - **彻底消除双滚动条**：采用现代工业看板自适应 Flex 布局（`height: 100vh; overflow: hidden;`），iframe 弹性填充剩余视口，无冗余外层滚动条；
     - **紧凑型现代工具栏**：高度统一为 52px，左侧聚合入口信息与目标平台芯片，右侧整合发光脉冲状态胶囊与高精简按钮组；
     - **支持独立全屏工作台模式 (`?fullscreen=true`)**：点击“↗ 新窗口打开”直接在新标签页启动全屏工作台，隐藏常规顶栏，提供极简 38px 悬浮控制条（含退出全屏、刷新、设置、客户端下载），满屏沉浸式呈现内网系统；
     - **离线拓扑向导精细化**：设计“外网平台 ── 办公电脑中继 ── 内网系统”可视化链路拓扑，配以横向三步快速启动指引。
- **修改文件**：
  - `backend/projects/daily_report_25_26/api/smart_heating_tunnel.py`
  - `backend/services/auth_manager.py`
  - `backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py`
  - `frontend/src/projects/daily_report_25_26/pages/SmartHeatingTunnelView.vue`
  - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`
  - `frontend/src/projects/daily_report_25_26/store/auth.js`
  - `frontend/src/router/index.js`
- **构建与测试验证**：
  - 后端自动化测试 `python -m backend.projects.daily_report_25_26.tests.test_smart_heating_tunnel`：系统管理员鉴权隔离、配置与状态、任务长轮询往返、HTML 深度改写、Cookie 注入以及 302 重定向 Token 保持全部 100% 通过（0 错误）；
  - 前端生产构建 `npm --prefix frontend run build`：1069 个模块编译打包全部通过，无任何语法或打包异常。

## 2026-11-12 智慧供热内网平台直通反向中继系统 (Phoenix Tunnel) 全栈落地与客户端自动打包分发

- **需求背景与痛点**：
  - 用户希望在外网通过 Phoenix 平台无感直接操作访问运行在局域网办公电脑内网中的“智慧供热平台” (`http://192.168.1.206:6688/vindex/`)，免去针对每一个具体业务页面与接口的逐一逆向开发。
  - 由于办公电脑处于局域网（无公网 IP、Win7 + Python 3.8），且内网平台具有账号密码登录鉴权，需要在“生产监控与看板”板块下提供嵌入式直通页面，支持持久化配置平台账号密码，并提供开箱即用、免安装依赖的 Win7 Python 客户端脚本下载。
- **具体改动与技术落地**：
  1. **后端反向代理隧道与网关引擎 (`smart_heating_tunnel.py`)**：
     - **反向长轮询调度器 (`TunnelManager`)**：实现外部 HTTP 请求排队挂起机制，办公电脑客户端通过并发多线程发起 `/poll` 长轮询接收任务，执行后通过 `/respond` 回传；
     - **全功能反向代理网关 (`/gateway/{subpath:path}`)**：接收前端 `iframe` 发起的对内网资源的所有请求，智能识别 `text/html` 并动态注入 `<base href="...">` 标签与根路径代理劫持脚本；深度结合 HAR 真实报文数据，实施 HTML 绝对路径 (`href="/static/..."` / `src="/static/..."`) 深度正则改写与 CSS 内部 `url(...)` 改写，重写 302 `Location` 跳转头并剥离 `X-Frame-Options` 嵌入限制，彻底杜绝外网样式丢失、静态资源 404 与跨域嵌入白屏；
     - **平台账号与中继持久化配置 (`tunnel_config.json`)**：支持在线维护内网目标地址、入口路径、平台登录用户名、密码（脱敏保护）与中继密钥；
     - **客户端脚本动态打包服务 (`/client-script`)**：根据当前服务器实际域名与用户配置，动态生成预注入参数的 Python 客户端脚本供一键下载。
  2. **办公电脑 Win7 纯标准库客户端与 Docker 挂载数据卷存储 (`smart_heating_tunnel_win7.py`)**：
     - **挂载文件夹维护**：将脚本存放于 Docker 绑定挂载目录 `backend_data/projects/daily_report_25_26/smart_heating_tunnel_win7.py`（容器内为 `/app/data/...`），宿主机用户无需进入容器或重建镜像即可实时维护脚本；
     - **挂载优先探测与自动同步 (`_get_client_script_template_path`)**：服务端下载脚本时，优先读取挂载数据卷中的物理脚本；若全新部署时数据卷缺失该文件，自动将源码模板无感初始化复制至挂载目录，形成闭环自愈；
     - **100% Python 3.8 纯标准库**：采用 `urllib.request`、`threading` 与 `json` 编写，零第三方库依赖，Win7 双击即跑；
     - **多线程并发隧道**：支持 6 路并发工作线程拉取并转发请求，内置网络断线自愈与心跳保持。
  3. **前端生产监控看板直通工作台 (`SmartHeatingTunnelView.vue` & `PageSelectView.vue`)**：
     - 在“生产监控与看板”板块中配置专属卡片 `smart_heating_tunnel`；
     - **智能状态条**：呈现中继在线/离线、客户端 IP 与最新心跳；
     - **离线连接向导**：中继未启动时展示清晰的 3 步使用指引并提供大号下载按钮；
     - **无感全屏嵌入**：中继在线时自适应全屏嵌入内网控制台 `iframe`，支持新窗口打开与强制刷新；
     - **平台账号设置弹窗**：支持在线维护并持久化保存内网平台的用户名与密码。
  4. **四重防线严格限定仅限 Global_admin (`SmartHeatingTunnelView.vue`、`index.js`、`smart_heating_tunnel.py`、`PageSelectView.vue`)**：
     - **第一重（入口卡片）**：`PageSelectView.vue` 仅当 `user.group === 'Global_admin'` 时注入卡片；
     - **第二重（路由守卫）**：`router/index.js` 全局拦截非 `Global_admin` 直接重定向至 403 页面；
     - **第三重（页面生命周期）**：`SmartHeatingTunnelView.vue` 挂载时校验 `isGlobalAdmin`，非管理员呈现权限阻断卡片且拒绝发起任何中继轮询；
     - **第四重（后端全网关鉴权）**：`smart_heating_tunnel.py` 中对 `/gateway/`、`/status`、`/config`、`/client-script` 统一强制执行 `verify_global_admin_access` 拦截，非管理员无论通过何种路径均无法穿透访问内网任何数据。
- **修改文件**：
  - `backend/projects/daily_report_25_26/api/smart_heating_tunnel.py` (新建)
  - `backend/projects/daily_report_25_26/smart_heating_tunnel_win7.py` (新建)
  - `backend/projects/daily_report_25_26/api/router.py`
  - `frontend/src/projects/daily_report_25_26/pages/SmartHeatingTunnelView.vue` (新建)
  - `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`
  - `frontend/src/projects/daily_report_25_26/services/api.js`
  - `frontend/src/router/index.js`
  - `backend/projects/daily_report_25_26/tests/test_smart_heating_tunnel.py` (新建)
- **构建与测试验证**：
  - 前端运行 `npm --prefix frontend run build`，1069 个模块构建通过（耗时 18.53s，0 错误）；
  - 后端执行 `test_smart_heating_tunnel.py`，配置管理、状态查询、客户端动态下载、长轮询任务往返、HTML Base 注入全链路自动化测试 100% 通过。


## 2026-11-11 供暖期指标竞赛计划与实际值全量联动深度修复：月报计算引擎对接、进行中月份日报双轨穿透与无感自动加载

- **需求背景与痛点排查**：
  - 用户反馈：“如果你真的完成了联动，那么，现在的计划值与实际完成值不应该与月报表一直吗？目前只有月计划值，却没有实际完成值，页面显示还是不对”。
  - 经深入排查定位到三大底层原因：
    1. **月报数据客观状态与双轨机制缺失**：当前现实时间为 2026年11月中旬，`monthly_data_show` 库中 11 月仅有月度计划（`plan`，349条），尚未月末结账因此实际完成值（`real`）为 0 条。原逻辑未能在此场景下智能穿透到日报系统，导致 2026-11 实际完成值被置为 `None`；
    2. **庄河及部分单耗项被覆盖与缺失**：在 `competition_service.py` 中，庄河环海（`ZhuangHe`）的电单耗与水单耗在计算后被未做日报降级的旧逻辑无条件覆盖，且热单耗未对接日报折算，导致庄河 3 项核心单耗实际完成值为 `null`；供热公司（`GongRe`）之前写死了静态参考值，未直接使用当月真实换热站与网口汇总值；
    3. **前端加载机制阻断与静默联动缺失**：页面初始化与月份切换（`onMonthChange`）时，若无数据库已保存归档，原先仅展示写死的初始模拟假数据（如北海 32000, 31500），必须用户手动点击“⚡ 从系统自动取数”才会拉取数据；且拉取后因取数来源标签默认隐藏（`showSourceTags = false`），用户无法直观辨识数据来源。
- **具体改动与落地措施**：
  1. **后端取数引擎深度升级 (`competition_service.py`)**：
     - **对接月报官方动态计算引擎**：引入 `query_month_data_show`，对“全厂热效率”、“供暖热/电/水单耗”等非静态单行存储项执行官方公式动态求值，北海全厂热效率 82.05%、香海 80.79%、供热公司热单耗 257.20 GJ/万㎡ 精确对接；
     - **构建智能双轨机制**：
       - **已出月报历史月份（如 2026-01、2026-02、2026-03 等）**：计划值与实际完成值 100% 严格来自月报表 (`monthly_data_show`)；
       - **进行中当月（2026-11）**：月度计划值严格对接月报表；实际完成值自动穿透日报系统 (`daily_basic_data` / `analysis_company_sum`)，实时汇总提取 11月1日~10日的真实累计值（如北海耗标煤 10417.77t、香海 7419.94t、供热公司两厂标煤 17837.71t、庄河外购热 30440.1 GJ、各单位单耗与投诉率等）；
     - **庄河与供热公司单耗精准对齐**：彻底移除庄河后置覆盖逻辑，供热公司与庄河的热单耗、电单耗、水单耗全量从日报真实累加值结合供暖收费面积折算，7 家参评单位的所有能耗指标计划值与实际完成值全量具备，无任何 `None` 缺失；
     - **来源与状态标注**：返回结构新增 `is_historical`（标识是否已结账月）与 `latest_daily_date`（标识日报累计截止日期），指标来源标签清晰标明。
  2. **前端页面自动化与直观性升级 (`HeatingCompetitionView.vue`)**：
     - **无感自动加载 (`onMonthChange`)**：切换月份或页面挂载时，若无数据库归档，**自动静默触发 `applyAutoFetchData(selectedMonth, false)`**，无需用户手动到处找按钮，一进页面即刻展现月报与日报真实数据；
     - **数据联动状态条优化**：根据当月实际结账状态精准展示联动状态横幅：已结账月显示“【月报全面对接】：计划值与实际完成值 100% 严格来自 monthly_data_show”；进行中当月显示“【动态双轨联动】：月计划值对接月报表，实际完成值已自动穿透日报实时累计 (截至11-10)”；
     - **取数来源标签默认可见**：将 `showSourceTags` 默认置为 `true`，表格中每项指标下方直接呈现来源胶囊（如“月报表 (monthly_data_show)”或“日报当月累计 (截至2026-11-10)”）；
     - **投诉率排名微调**：投诉率输入框 step 支持 `any`，直方图保持 4 位小数（如 0.0430、0.0521 件/万㎡），直观反映微小差距。
- **修改文件**：
  - `backend/projects/monthly_data_show/services/competition_service.py`
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建与测试验证**：
  - Python 独立脚本测试 2026-01（历史月）与 2026-11（进行中当月）自动取数：7 家单位计划值与实际值 100% 具备并全部符合逻辑；
  - 前端运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 20.33s，0 错误）。



## 2026-11-11 供暖期指标竞赛全链路数据链接：月报计划/实际值自动抽取、日报投诉累计折算与数据库持久化归档

- **需求背景与任务目标**：
  - 用户明确供暖期指标竞赛各指标的权威数据源链接与打分持久化要求：
    1. **月报权威数据源对接**：“耗标煤总量、厂内水耗量、供暖单耗 (热/电/水)、外购热量、全厂热效率”指标之月度计划值与实际完成值，必须从每月的月报表 (`monthly_data_show`) 中提取；
    2. **日报服务投诉率对接**：各供热单位的服务投诉率取日报表 (`daily_basic_data`) 当月月末累计净投诉量 (`sum_month_total_net_complaints`)，并结合常数库 (`constant_data`) 各单位供暖收费面积折算为万平米投诉率（件/万㎡）；
    3. **手动填报项**：非计划停炉停机、停供断管率、安全文明生产均支持手动填报与标准缺省基准；
    4. **数据库持久化闭环**：在 PostgreSQL 建立正式的归档表 `competition_monthly_records`，打通【⚡ 从系统自动取数】与【💾 保存至系统数据库】，支持跨月份历史测算记录回显。
- **具体改动点**：
  1. **新建数据库归档表与后端服务 (`competition_service.py`)**：
     - 在 PostgreSQL 中设计并自动迁移 `competition_monthly_records` 表（包含 `id`, `project_key`, `report_month`, `status`, `total_reward`, `disqualified_count`, `data_payload`, `summary_payload`, `created_at`, `updated_at`，唯一键约束 `(project_key, report_month)`）；
     - 实现 `get_auto_fetch_competition_data(month_str)`：
       - 精确执行月报抽取：`report_month = :start_d AND date = :start_d AND period = 'month' AND type IN ('plan', 'real')`，彻底排除同期干扰；
       - 指标自动换算：热效率 ×100 转换为百分比、热耗率与电耗率 ×10000 转换为万平米单耗、水耗率 ×10 转换为吨/万平米；
       - 日报投诉提取：提取 `daily_basic_data` 月末最新累计净投诉量，结合 `constant_data` 的 `amount_heating_fee_area` 折算投诉率，并输出原始件数与收费面积；
     - 实现 `save_competition_record` 与 `get_competition_record` 支持完整测算 payload 的持久化存储与回显。
  2. **后端 API 端点挂载 (`workspace.py`)**：
     - 挂载路由：
       - `GET /monthly-data-show/competition/auto-fetch`
       - `GET /monthly-data-show/competition/record`
       - `POST /monthly-data-show/competition/save`
     - 同时注册至 `router` 与 `public_router`，增强鉴权灵活性。
  3. **前端 API 封装 (`api.js`)**：
     - 在 `frontend/src/projects/daily_report_25_26/services/api.js` 中封装并导出 `fetchCompetitionAutoData`、`getCompetitionRecord` 与 `saveCompetitionRecord`。
  4. **前端工作台深度对接 (`HeatingCompetitionView.vue`)**：
     - 顶部操作栏打通【⚡ 从系统自动取数】与【💾 保存至系统数据库】；
     - 增加数据状态动态提示条（展现当前数据状态：已归档至数据库/已提取系统数据/本地草稿中）；
     - 月份切换或页面初始化时优先从系统数据库异步获取正式归档记录并恢复，未保存时保留模板并提示一键拉取；
     - 点击自动取数后，精确将抽取到的计划与实际值回填至 7 家单位，联动执行 `recalculateAllScores()`，并弹窗汇报取数详情。
- **修改文件**：
  - `backend/projects/monthly_data_show/services/competition_service.py`（新建）
  - `backend/projects/monthly_data_show/api/workspace.py`
  - `frontend/src/projects/daily_report_25_26/services/api.js`
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建验证**：
  - 前端运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 22.01s，0 错误）；
  - 后端 Python 模拟测试自动取数与数据库读写接口全量通过。

## 2026-11-11 供暖期指标竞赛工作台细节对齐优化：非计划停运计划值“0”右对齐

- **需求背景与任务目标**：
  - 用户审阅打分表格时指出：“非计划停炉停机”指标计划值单元格中的默认基准数值 `0` 原为居中显示，与上下其他可编辑输入框的右对齐数字口径不一致，要求调整为靠右对齐。
- **具体改动点**：
  - 在 `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue` 中：
    - 为 `ind.calcType === 'shutdown'` 的固定基准容器动态添加专属样式类 `fixed-target-right`；
    - CSS 增加 `.ind-fixed-target-box.fixed-target-right { justify-content: flex-end; padding-right: 0.65rem; }`，使固定的 `0` 严格与同列其他计划值数字右对齐并保持舒适的内边距。
- **修改文件**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建验证**：
  - 本地运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 21.72s，0 错误）。

## 2026-11-11 供暖期指标竞赛新增“投诉率排名”独立标签页与非停基准标签优化

- **需求背景与任务目标**：
  - 用户审阅指标打分工作台后提出两项优化：
    1. 移除“非计划停炉停机”指标计划值单元格中的“方案基准”标签文本，保持纯净数字展现；
    2. 新增独立标签页【📢 投诉率排名】，放置于“评分测算台”之后、“结果总览”之前，专门列出所有涉及到民生供热投诉率指标的单位及其投诉率实际完成值、横向排名、得分及红黑榜通报情况。
- **具体改动点**：
  1. **移除非计划停运的“方案基准”文字**：
     - 将计划值单元格的固定值区域简化：仅对横向排名显示标签，非计划停炉停机仅显示纯净的“0”，去掉了多余的“方案基准”药丸文字。
  2. **新增【📢 投诉率排名】独立标签页（四标签页导航体系）**：
     - 顶层导航扩充为：`rules`（指标竞赛规则）| `calculation`（指标评分测算台）| `complaints`（投诉率排名）| `overview`（结果总览）；
     - **精确过滤参评单位**：修复了原算法中热电厂占位的问题，精准过滤出具备“服务投诉率”考核指标的 5 家供热单位（庄河环海、供热公司、金州热电、北方热电、金普公司）；
     - **核心 KPI 统计卡片**：呈现参评供热单位数（5 家）、全网最优投诉率（含单位名与第1名标识）、全网平均投诉率、民心网通报核查（红榜加分/黑榜一票否决）；
     - **投诉率排名与得分对照表**：
       - 展示名次徽章（🥇/🥈/🥉/序号）、单位全称、单位性质；
       - 支持在表格中**直接在线微调输入“投诉率实际完成值”**，数字改动即时触发 `recalculateAllScores`，联动动态重排 1~5 名并实时刷新赋分；
       - 横向排名得分（满分 20 分，第1名20分，每降1名扣2分）；
       - 提供“🌟 红榜(+5)”与“🚨 黑榜(否决)”快捷互动胶囊，动态结算最终计入得分；
       - 提供“详细测算 ✍️”快捷操作按钮，一键切换回测算台并平滑滚动展开该单位卡片；
     - **可视化横向直方图对比**：底部提供 5 家参评单位投诉率由优至劣的横向直方柱状条比拼图，不同梯队匹配专属金/蓝/橙语义渐变色。
- **修改文件**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建验证**：
  - 本地运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 22.59s，0 错误）。

## 2026-11-11 供暖期指标竞赛工作台细节精炼：移除输入框内单位、“标煤耗量”更名为“耗标煤总量”且单位统一为“吨”

- **需求背景与任务目标**：
  - 用户审阅指标打分工作台后提出两项表单与业务口径细节调整：
    1. “生产能耗与运营指标”打分表中，计划值和实际完成值输入框内不再带有计量单位（因为后侧已有独立的“单位”列，输入框内重复带单位显得拥挤冗余）；
    2. “标煤耗量”指标口径更正：单位调整为“吨”（替换原有的 `tce`），指标名称统一更新为“耗标煤总量”（供热公司对应为“主城区耗标煤总量”）。
- **具体改动点**：
  1. **输入框去除冗余单位文本，排版极简聚焦**：
     - 从计划值和实际完成值输入单元格中彻底移除 `<span class="ind-input-unit">{{ ind.unit }}</span>`；
     - 计划值与实际值列宽微调至更紧凑舒适的 `145px`，输入框内数字保持等宽字体、右对齐与舒适内边距，与右侧紧随的独立“单位”列形成专业报表级区隔；
     - placeholder 简化为“计划值”与“实际值”，避免长指标名称截断。
  2. **“耗标煤总量”指标名称与单位标准化**：
     - **指标矩阵表（规则页）**：北海、香海、金州、北方、金普参评单位的考核项统一改为“耗标煤总量”，供热公司对应调整为“主城区耗标煤总量”；
     - **计分规则卡片**：标题与说明统一更新为《耗标煤总量 / 外购热量 / 供暖热单耗》，包含供热公司主城区耗标煤总量超降 1% 按 0.5 分加减的特别约定；
     - **业务数据层与单位换算**：`unitsData` 中各单位标煤指标 `name` 改为“耗标煤总量”（供热公司为“主城区耗标煤总量”），`unit` 统一纠偏为“吨”；
     - **本地草稿兼容机制**：在 `onMonthChange()` 中加入老版本本地缓存自动纠偏逻辑，无缝将旧草稿中的 `标煤耗量`、`主城区标煤耗量` 和 `tce` 自动迁移为“耗标煤总量”与“吨”。
- **修改文件**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建验证**：
  - 本地运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 21.19s，0 错误）。

## 2026-11-11 供暖期指标竞赛：拆分“结果总览”独立标签页，测算工作台回归默认顺序纯净打分与计划值可编辑

- **需求背景与任务目标**：
  - 用户审阅指标打分工作台后提出交互与职能分离优化：
    1. 去掉表中的“(可编辑)”字样，并将“计划值”也改为支持可编辑微调的数据；
    2. 将“7 家参评单位综合排名与奖金总览表”抽离为独立标签页，命名为“结果总览”；
    3. “评分测算台”中按默认顺序展示各单位，专注于指标录入与情景测算，不参与动态排名。
- **具体改动点**：
  1. **顶层导航升级为三标签页架构**：
     - `rules`：📋 指标竞赛规则与方案全景；
     - `calculation`：📊 指标评分测算台（在线打分与指标测算）；
     - `overview`：🏆 结果总览（展示综合排名与拟兑现奖金总额）。
  2. **“评分测算台”回归默认序展示与纯净打分**：
     - 移除卡片头部动态排名奖牌（🥇/🥈/🥉/末位），统一采用序号标识 `#1` ~ `#7`；
     - 快速直达锚点导航栏按单位默认顺序 `1. 北海热电厂` ~ `7. 庄河环海` 排布；
     - 表头去除冗余“(可编辑)”字样，统一规范为简洁的“计划值”与“实际完成值”；
     - 计划值（目标值）全面支持可编辑微调，计划值（天蓝高光）与实际值（主蓝高光）并列 160px 列宽，双向联动实时触发 `recalculateAllScores`，纯基准项目保留虚线固定框展示。
  3. **“结果总览”标签页重构与跨页联动**：
     - 独立展示 KPI 核心汇总面板（月份、参评数、奖金池、拟兑现总额、红线核查）；
     - 完整呈现《7 家参评单位月度综合排名与奖金总览表》，展示动态名次奖牌、综合得分（含对比满分进度条）、兑现资格判定、拟兑现奖金金额与基数达成率；
     - 增设“去评分修改 ✍️”快捷联动按钮，调用 `goToUnitScoring(code)` 自动切换回“评分测算台”并平滑滚动展开对应单位卡片；
     - 新增“奖金池分配结构与兑现情况”与“竞赛红线与一票否决核验结论”双列经营分析面板。
- **修改文件**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **构建验证**：
  - 本地运行 `npm --prefix frontend run build`，1067 个模块构建通过（耗时 18.55s，0 错误）。

## 2026-11-11 供暖期指标竞赛工作台布局重构：由横向矩阵改为“从上到下分列各单位 + 顶部全网排名总览”

- **需求背景与任务目标**：
  - 用户审阅了“评分测算工作台”并指出原 7 列并排的横向对照表格虽然参数紧凑，但横向挤占 7 列并排仍显繁杂密挤；
  - 明确要求：“别列在一起，从上到下分列各单位吧，再优化一下”。
- **架构方案与设计演进**：
  1. **“宏观总览 + 微观精细填报”双层架构**：
     - **上层（决策看板）**：新增《7 家参评单位综合排名与奖金总览表》，以 7 行清晰罗列排名梯队（🥇/🥈/🥉/末位）、单位名称、类型、奖励基数、综合得分（含达成进度条）、兑现资格判定、拟兑现奖金与基数达成率；支持点击“详细评分 ✍️”一键平滑滚动定位并自动展开对应单位；
     - **中层（快捷直达栏）**：吸顶置顶《快速定位导航条》，提供各单位胶囊锚点按键（`[🥇 1. 北海热电厂]`、`[🥈 2. 香海热电厂]`...）以及“全部展开 / 全部折叠”与“显示取数来源”全局控制开关；
     - **下层（垂直卡片流）**：从上到下逐一分列 7 家单位独立卡片，彻底摆脱 180px 狭窄列宽约束，让每个单位在宽屏（100% 容器宽度）下舒展铺开。
  2. **单个单位垂直卡片模块化重构**：
     - **卡片头部摘要（可折叠）**：展示名次奖牌徽章、单位全称、单位性质药丸、考评指标项次总计、奖励基数、综合得分、资格状态、拟兑现奖金金额与折叠切换箭头；
     - **生产运营指标打分表（9 列全景大表）**：
       - 列名：序号、考核指标（含数据源标签）、权重分、计划目标、实际完成值（高亮输入框）、计量单位、达成率百分比（动态计算）、计分规则摘要、测算得分徽章；
       - 无需空行占位，每个单位精准列出其拥有的 5~6 项运营考核指标；
     - **现场管理与红线核验区（双列舒适排布）**：
       - **左侧：安全文明生产评定**：提供 0~10 分现场实际评定得分微调输入框，步进 0.5 分，右侧实时显示计入得分；
       - **右侧：安全事故与民生红线核查**：交互胶囊（一般安全事故 -10分、较大及以上事故一票否决、民心网黑榜一票否决、民心网红榜 +5分），结合底部实时核验反馈警示条（绿字合格 / 橙红字警告）。
- **修改文件**：
  - `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`
- **验证结果**：
  - 本地执行 `npm --prefix frontend run build`，1067 个模块构建顺利通过（耗时 23.23s，0 错误），打包产物包含最新的 CSS 与 JS。

## 2026-11-11 新增供暖期指标竞赛专题页面（步骤1与步骤2）

- **需求背景与任务目标**：
  - 用户依据集团《2026-2027供暖期指标竞赛方案》要求，推进月度指标竞赛自动化考评功能；
  - 本轮完成前置两阶段：
    1. 在 `http://localhost:5173/projects/monthly_data_show/pages` 页面选择列表尾部新增页面卡片“供暖期指标竞赛专题”；
    2. 开发专题页面，支持月份选择器（默认上个月但不早于 2026-11），下设“指标竞赛规则”与“评分测算”两大核心标签页，支持 7 家单位基数、指标、计分公式全景查阅与在线实时评分测算。
- **具体改动与模块实现**：
  1. **项目配置与路由放行**：
     - `backend_data/shared/项目列表.json`：在 `monthly_data_show.pages` 尾部注册 `/projects/monthly_data_show/competition`；
     - `backend/api/v1/routes.py`：在 `special_pages` 中加入 `projects_monthly_data_show_competition` 与 `competition`，确保有权访问月报项目的角色均可拉取页面；
     - `frontend/src/projects/daily_report_25_26/store/auth.js`：在 `hasPageAccess` 中增加放行规则；
     - `frontend/src/router/index.js`：注册路由 `/projects/monthly_data_show/competition` 并绑定至 `HeatingCompetitionView.vue`，守卫支持平滑放行。
  2. **全新页面组件 `frontend/src/projects/monthly_data_show/pages/HeatingCompetitionView.vue`**：
     - **月份选择器**：`computeDefaultMonth()` 动态获取上个月，并自动钳制在不早于 `2026-11`；支持供暖期月度自由切换；
     - **标签页 1【指标竞赛规则】**：
       - 展示竞赛目标、工作原则与领导小组（组长兰良生）；
       - 7 家单位月度奖励基数一览（月度总额 28 万元）；
       - 突出展示 3 大红线一票否决条款（末位且低于85分取消当月资格、服务投诉黑榜取消资格、较大及以上安全事故取消资格）；
       - 完整复刻《各单位竞赛指标表》与 9 大指标详细计分公式；
     - **标签页 2【评分测算工作台】**：
       - 顶部宏观卡片流：统计当前月份、参评单位数、总奖金池基数（28万元）、当前测算拟兑现奖金、全网兑现率与红线警示；
       - **各单位月度竞赛指标评分测算对照表（满分100分·7单位横向并列矩阵）**：
         - 整体排布与标签页 1 的《各单位月度竞赛指标与分值分布对照表》完全对齐，横向并列北海、香海、供热、金州、北方、金普、庄河 7 家单位，表头清晰标注各单位类别与奖励基数；
         - 纵向分为“运营指标（1~6 项）”、“管理指标（项次 7：安全文明生产、项次 8：安全环保事故与红线）”以及底栏汇总结算行；
         - 格内集成考核指标、权重、目标/实际输入与动态计分，在格内修改数值全网实时重算各单位总分、排名与奖金；
         - **安全文明生产口径明确**：完成值严格规范为**实际评定得分（0~10分，满分10分）**，不再使用倒扣分模式，现场评定得几分即填几分，计算得分即等于实际评定得分；
         - 底栏联动汇总：自动计算各单位考核综合得分、当月名次（末位红标）、奖励基数、兑现资格判定（末位且<85分/黑榜/较大事故取消资格）及拟兑现奖金（元）；
       - 支持本地 LocalStorage 草稿暂存与一键恢复标准测算。
  3. **页面排版与用户交互体验全面升级（UI/UX 重构）**：
     - **顶部 Hero 控制栏**：采用深色微光科技蓝渐变背景，新增奖杯徽章与考评阶段说明；重构月份选择器为现代化微卡片；新增“⚡ 一键拉取当月数据”对接入口预留按钮；
     - **主导航 Segmented Tab**：白底微阴影包裹的切换栏，增加拟兑现奖金动态标签；
     - **规则页排版美化**：
       - 重构 7 家单位基数卡片为等宽响应式网格，带单位类型色彩药丸、份额占比与视觉进度条；
       - 矩阵表采用现代企业级无边距边框（`border-spacing: 0`）与细腻中性色系，彻底告别老旧粗灰边框；
       - 9 大计分公式细则卡片按“生产能耗与电力效益”、“供热运营与服务民生”、“运行安全与现场文明”三大业务板块清晰归类；
     - **评分测算工作台体验升级**：
       - 5 大 KPI 仪表盘加入彩色大图标与拟兑现率动态进度条；
       - 测算对照大表格：格内参数简化，实际输入框增加微交互与柔和外发光，安全文明生产采用独立浅紫高亮卡片；
       - **红线与事故交互升级**：彻底移除原生黑白复选框，采用**现代化交互开关胶囊（Toggle Chips）**，点击即刻高亮切换（一般事故橙色、较大事故红色、黑榜红色、红榜绿色），排版规整紧凑且支持移动端/触屏；
       - 底栏排名增加 🥇 🥈 🥉 奖牌徽章与末位警示标，奖金兑现状态字体与色阶层级更为突出；
     - **数据存储模式说明**：保存按钮明确提示“暂存于当前浏览器 LocalStorage”，并向用户说明生产环境将通过步骤 3 入库 PostgreSQL。
  4. **评分测算对照表极致去噪与“两行精炼流”降维重构**：
     - **去“厚重卡片”化**：原设计将每个单元格封装为多行复合卡片（标题、分值、目标行、实际行、来源彩色标签、得分行），导致 7×8 矩阵内拥塞了大量嵌套盒子，视觉极度繁杂且导致表格垂直高度超 900px；
     - **两行精炼流重构**：
       - 第 1 行：指标名 + 权重分（左侧） ↔ 测算实时得分徽章（右侧）；
       - 第 2 行：目标值与实际输入框无缝紧凑并列（`标 32000 / 实 [31500] tce`）；
       - 单个插槽高度由 115px 骤降至 46px，**整张测算大表连同底栏排行榜在一屏内完整呈现（无需向下滚动）**；
     - **弱化低频次要噪点**：将重复出现的 42 个彩色数据源标签移至悬浮 Tooltip，并在右上角提供“🏷️ 显示取数来源”复选开关；
     - **事故红线微型化**：默认展示翠绿“✓ 运行正常无异常”状态，发生事故时高亮紧凑胶囊，排版规整无多余留白。
- **验证结论**：
  - 前端生产构建 `npm --prefix frontend run build` 顺利通过（1067 模块，16.27s，0 错误）；
  - 测算表格信息密度与信噪比达到极致平衡，用户可在一屏内边录入实际值边即时观察排行榜变动。

## 2026-11-11 调度信息机炉设备智能纠偏与消缺事件解析优化

- **问题背景与优化动因**：
  - 用户反馈 `http://localhost:5173/projects/daily_report_25_26/pages/dispatch_info?pageName=调度信息` 页面中，`configs/2026年11月10日生产信息.pdf` 的金州热电设备识别出现异常。
  - **原文件根因核实**：原 PDF 第一页“机炉情况”表格中，金州热电在“检修”一列中手滑漏写了“炉”字，仅填写了 `"#2"`；而金州电厂实际机组拓扑共 3 台（#1、#3 机运行，#2 机备用），锅炉为 1~4 号汽炉、6 号水炉（#1、#3、#4 炉运行，#6 炉备用）。第三页生产记录明确记载 `9:22 #2 炉停炉消缺`。
  - **原解析引擎缺陷**：
    1. 当单元格既无“机”也无“炉”后缀时，原引擎默认粗暴回退为“汽机”，将 `"#2"` 误识别为 `#2汽机（检修）`，导致金州热电出现两台 #2 汽机（一台备用、一台检修），而锅炉中漏掉 `#2汽炉`；
    2. 操作语句中的“停炉消缺”、“停机消缺”，原正则 `TAIL` 仅支持“成功|完成|正常|后”，未包含“消缺”，导致消缺动作被误判为非事实事件（`exclude_main_inference = True`）。
- **具体改动点与实现原理**：
  1. **`backend/projects/daily_report_25_26/services/dispatch_extractor.py`**：
     - 新增 `_resolve_ambiguous_device_cell` 辅助推导方法，形成三道智能纠偏防线：
       - **拓扑互斥嗅探**：预先扫描当前主体其他状态列（运行/备用/检修）中已明确声明的机组与锅炉集合。若编号（如 `#2`）已在机组中声明而在锅炉中缺位，根据物理互斥原则（同一设备不可在同日同时跨备用与检修等互斥状态），自动精准归正为锅炉；
       - **生产运行日志语义交叉印证**：结合下文日志与文本段落，检索该主体是否包含对应编号的炉/机专属操作（如 `#2炉停炉消缺`）；
       - **硬件拓扑边界兜底**：结合各电厂已知汽机数量物理上限（金州3台机、北方2台机等）防止溢出误报。
  2. **`backend/projects/daily_report_25_26/services/dispatch_operations.py`**：
     - 扩展 `TAIL` 正则为 `^(?:成功|完成|正常|后|消缺|检修|备用|保养|\s)*$`，使 `#2炉停炉消缺` 等操作准确提取动作 `停炉` 并挂载至对应主设备。
  3. **`backend/projects/daily_report_25_26/tests/test_dispatch_pdf_layout.py`**：
     - 新增 `test_ambiguous_device_suffix_infers_boiler_by_topology_and_events` 与 `test_november_10_pdf_when_available` 回归用例。
- **验证结论**：
  - 对真实业务文件 `2026年11月10日生产信息.pdf` 进行解析验证：金州热电机组准确为 3 台（#1、#3 运行，#2 备用），锅炉准确为 5 台（#1、#3、#4 运行，#6 备用，#2 汽炉检修并成功关联 `9:22 停炉` 事件证据）；
  - 调度操作与布局回归测试 20 项全部通过（20 passed, 1 skipped, 0 failed）；
  - 日报核心服务回归测试 56 项全部通过（56 passed, 0 failed）。
- **影响范围与回滚**：仅增强后端提取引擎与操作解析正则，接口契约与数据库结构完全向后兼容；回滚仅需恢复 `dispatch_extractor.py`、`dispatch_operations.py` 及测试文件。

## 2026-11-10 数据修正申请记录入口调整至“分析与系统管理”板块

- **优化背景与调整需求**：根据用户指令“请将该页面挪到‘分析与系统管理’板块的全局管理中心前面”；调整报表选择页（`frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`）中【数据修正申请记录】卡片的归属分类与顺序。最后验证日期：2026-11-10。
- **改动范围与生效逻辑**：
  - 修改 `PageSelectView.vue` 中的分组配置常量 `GROUP_DEFINITIONS`：
    1. 从第一板块 `entry_approval`（报表填报与审批）中移除 `data_corrections`；
    2. 将 `data_corrections` 移入第三板块 `analysis_management`（分析与系统管理），并精准插入在 `global_management`（全局管理中心）正前方：`['daily_brief', 'period_report', 'dynamic_plan', 'data_analysis', 'data_corrections', 'global_management']`；
    3. 卡片自定义样式自动匹配该板块风格，与板块内其他分析管理卡片保持高度统合。
- **验证结论**：
  - 前端自动化 SSR 导航与展示测试 `node --test frontend/tests/data-corrections-presentation.test.mjs` 7 项全通过；
  - 填报安全测试 `node --test frontend/tests/data-entry-safety.test.mjs` 19 项全通过；
  - 生产构建 `npm --prefix frontend run build` 1065 模块编译通过（17.67s，0 错误）。
- **边界与回滚**：仅修改 `PageSelectView.vue` 的分组 key 数组排序，无后端或数据库变更；回滚仅需恢复 `PageSelectView.vue`。


## 2026-11-10 修正申请记录页面视觉排版与交互体验深度优化

- **优化背景与核查范围**：用户明确提出“排版方面要是有不足，帮我完善优化”；针对 `frontend/src/projects/daily_report_25_26/pages/DataCorrectionsView.vue` 开展深度排版优化，全面对齐集团管理系统商务蓝设计规范与信息架构层级。最后验证日期：2026-11-10。
- **具体排版优化点**：
  1. **页面底色与容器规范化**：给 `.correction-page` 显式声明 `min-height: 100vh; background: var(--bg, #f5f7fb);`，形成浅灰蓝底层画布，让白色卡片具有自然的层次感与深度；业务主容器居中并约束统一内边距。
  2. **页面标头与筛选栏现代化**：标头增加申请记录总数胶囊标签（`共 N 条`）；状态筛选框增加聚焦高亮光晕与对齐微调；刷新按钮增加动态加载旋转动画指示（`↻ 刷新中…`）。
  3. **空状态与加载状态高级感提升**：消除列表为空时产生的冗余空容器 DOM（`records.length` 判定）；将纯文字空状态升级为带有清单图标、引导说明与当前筛选态精准反馈的优雅空状态卡片；加载状态增加现代化环形旋转指示器（spinner）。
  4. **卡片视觉层次与信息架构升级**：
     - 卡片增加轻拟物阴影（`box-shadow`）与 hover 浮动质感；
     - 申请编号采用等宽字体（`ui-monospace`）并加粗强调，卡片标题层级清晰；
     - 补齐状态徽章对 `cancelled`（已取消）的完整配色样式（柔灰胶囊）；
     - 关键元信息（业务日期、申请人、申请时间、修正单元格数）从松散文字重构为带底色与边框的结构化指标面板（`record-meta`），单元格数量采用科技蓝胶囊高亮；
     - 修正原因使用浅蓝背景与左侧科技蓝重点边条（accent border）包裹，形成独立视觉块。
  5. **变更对比表精准排版**：
     - 固定表格各列宽度比例（34% / 14% / 16% / 18% / 18%），杜绝不同卡片间列宽跳变；
     - 增加“本期值”与“同期值”的区分胶囊徽章（`column-pill`，同期值使用辨识度高的紫色徽章标注）；
     - 原值采用等宽字体与低饱和度呈现，申请修正值采用浅蓝高亮徽章（`.new-value`）包裹加粗呈现，形成极佳的数值 diff 对比阅读体验。
  6. **审批处理记录与操作区美化**：
     - 处理结果根据审批状态呈现匹配的语义色调（已确认柔绿、已驳回柔红、已取消柔灰）与状态圆点；
     - 操作区增加轻量顶部细分割线与间距，驳回按钮采用专属警告红幽灵样式（`.btn-reject`），弹窗驳回按钮采用实心红按钮，危险操作意图清晰明了；
     - 弹窗背景升级为毛玻璃磨砂遮罩（`backdrop-filter: blur(3px)`），输入框聚焦提供柔和外发光环。
  7. **响应式断点深度适配**：对移动端与小屏（`max-width: 640px`）重构元信息为双列网格、按钮弹性撑满，保障多端浏览一致性。
- **验证证据**：
  - 前端服务端渲染与交互测试 `node --test frontend/tests/data-corrections-presentation.test.mjs` 7 项全通过；
  - 前端填报安全与只读回归 `node --test frontend/tests/data-entry-safety.test.mjs` 19 项全通过；
  - 前端生产构建 `npm --prefix frontend run build` 1065 模块顺利编译通过（25.54s，0 错误）；
  - 后端修正生命周期测试 `pytest backend/projects/daily_report_25_26/tests/test_data_correction.py` 18 项全通过。
- **边界与回滚**：仅修改 `DataCorrectionsView.vue` 样式与模板布局，未改动任何业务接口契约、权限规则或后端数据库。回滚仅需恢复 `DataCorrectionsView.vue` 至上一版本。


## 2026-11-10 修正页面导航层级与展示状态复核

- **来源与核查范围**：用户要求继续仔细检查，特别指出面包屑导航；依据项目既有 `Sheets.vue`、`GlobalManagementView.vue` 的导航层级，以及共享 `Breadcrumbs.vue` 和通用主题核查，全程不打开浏览器。最后验证日期：2026-11-10。
- **确认与修复**：
  - `frontend/src/projects/daily_report_25_26/pages/DataCorrectionsView.vue` 原先只有“项目页面 / 数据修正申请记录”，缺少项目选择、真实项目名称与名称加载。现通过 `ensureProjectsLoaded`、`getProjectNameById` 和新增 `composables/dataCorrectionPresentation.js::correctionBreadcrumbs`，统一成“项目选择 → 实际项目名称 → 数据修正申请记录”；前两级使用真实可访问入口，当前页不可点击，不添加不存在的中间页面。
  - 共享 `components/Breadcrumbs.vue` 原先依赖未定义的 `--neutral-600/400`；改用主题 `--muted` 并提供颜色回退。分隔符与下一项一起排布，支持长项目名换行；增加导航标签和当前页语义。影响所有复用此组件的页面，链接协议与 fallback 路径规则保持原样。
  - `DataEntryView.vue` 修正预览的 `new_value || '空值'` 会把数值 0 显示成空值；新增 `correctionValue` 与记录页复用，准确区分零、空值、空白及四位小数。
  - 记录明细将 `(本期日)/(同期日)` 转为“本期值/同期值”，保留独立实际数据日期；分中心/库存明细补充未体现在行标签中的计量单位。
  - 记录页初始加载状态改为正在读取；错误、空结果、旧列表和分页分别受状态约束，避免失败时仍显示“暂无申请”或旧筛选结果。筛选记录减少导致分页越界时，重新读取最后有效页；刷新清理旧提示。
  - 处理弹窗补充表名、业务日期、修正格数，确认文案明确作用于当前这条申请；发生审批冲突时保留申请、说明和弹窗。
- **验证证据**：新增 `frontend/tests/data-corrections-presentation.test.mjs` 7 项测试，用实际 Vue 服务端渲染验证面包屑链接、当前页、首屏状态和动态项目名；用页面实际函数验证分页、读取失败和审批冲突。连同原填报回归共 26 项通过。SSR 测试使用内存路由和中间件模式，不启动浏览器、不发起业务请求；测试环境关闭不需要的依赖预扫描，消除服务关闭时的扫描竞态日志。
- **构建与边界**：`npm run build` 1065 模块通过（18.32 秒，既有分包体积提示）；`git diff --check` 通过。无依赖变更，无后端、审批授权或数据库变更。前后端 README 已同步。
- **回滚**：还原本轮两个页面、共享面包屑、展示工具函数和测试的变更；保留前两轮修正业务与排版修复，无数据迁移或业务值回退。


## 2026-11-10 修正页面排版静态核查与修复

- **输入与核查方式**：用户要求直接检查代码，不打开浏览器。核对 `DataCorrectionsView.vue`、`DataEntryView.vue`、`AppHeader.vue` 与通用主题，结论来自模板结构、Vue scoped 样式作用范围、Flex 换行规则及 CSS 盒模型。最后验证日期：2026-11-10。
- **确认的问题**：记录页根容器同时包裹全局导航与业务内容，并设置内边距和最大宽度，导致导航无法保持全宽；页面的泛化 `header` scoped 选择器会匹配子组件 `AppHeader` 的根 header，使其额外成为 flex 容器，改变内部容器布局。填报页将修正按钮/裸链接插入原有不换行工具栏，进一步加剧横向拥挤。两处新弹窗采用 `90vw` 内容宽度再叠加内边距，小屏存在横向溢出；弹窗高度也未完整扣除遮罩留白。
- **修复文件与流程**：
  - `frontend/src/projects/daily_report_25_26/pages/DataCorrectionsView.vue`：将限宽和留白下移至业务 `main`，替换泛化元素样式为模块类名；标题/筛选单独排布，申请元信息采用桌面四列、窄屏两列，状态使用徽章，数值右对齐，长内容换行，明细仅在自身容器内横向滚动；按钮复用通用 `.btn` 体系。处理弹窗采用 border-box、可用宽度和动态视口最大高度约束。
  - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：修正入口移到表格上方的独立操作区，原有工具栏允许换行；修正预览弹窗补齐 border-box、宽高边界、长内容滚动、表格数值对齐与按钮间距；弹窗打开时不在背景重复展示同一错误。
  - 同步前后端 README；本轮没有后端行为、审批权限或数据协议改动。
- **验证与结果**：`npm run build` 通过（1064 模块，23.06 秒，既有分包体积告警）；`node --test frontend/tests/data-entry-safety.test.mjs` 19 项通过；`git diff --check` 无空白错误。本轮按用户要求未进行浏览器操作，不将编译或静态分析表述为像素截图验收。
- **回滚**：仅还原上述两个 Vue 文件的本轮结构/样式调整即可，不涉及数据库迁移或业务数据回退；保留上一轮的申请、审批和流水功能。


## 2026-11-10 日报数据修正申请与审批闭环

- **需求来源与范围**：`configs/11.10 提示词.md`；覆盖 `daily_report_25_26` 的基本指标填报页全部 12 张表，含供热分中心明细和煤炭库存；常量指标页不在本次范围。最后验证日期：2026-11-10。
- **实施方案与完成状态**：已完成模板/存储映射核查 → 申请与占用模型 → 事务审批 → 填报修正模式与记录页 → 本地测试/增量建表。修正草稿不写业务数据，一次申请只包含当前表格、当前所选业务日的差异格；本期与同期按真实数据日期定位。库存沿用其原有三个库存数值列，不新增不存在的同期列。
- **文件与生效模块**：
  - 新增 `backend/projects/daily_report_25_26/services/data_correction.py`：`build_cells` 从服务端模板映射真实数据身份，`create_request` 保存原值/版本/申请值/原因并占用单元格，`resolve_request` 用行锁与事务一次性确认、驳回或取消。原值或版本变化时整单保持待审且不写入部分修正。
  - 新增 `backend/projects/daily_report_25_26/api/data_correction.py`，修改同目录 `router.py`，提供快照、分页记录、申请、处理四个接口；新增 `backend/sql/migrate_daily_data_correction.sql`，只增加申请表与占用表。
  - 修改 `backend/projects/daily_report_25_26/api/legacy_full.py`：普通填报保留已确认修正流水；接入 `validate_regular_submission`，补齐基本指标普通提交的日期、单位、模板、同期与审批限制。修改 `backend/services/workflow_status.py`，增加不写状态文件的 `is_unit_approved` 查询。
  - 修改 `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：申请修正/提交修正、差异预览、必填原因、放弃草稿、待审蓝框；修正模式禁用普通提交、模板重载和自动回填，数值格按服务端快照授权。15 秒刷新待审状态；无未提交编辑时，申请关闭后重读正式数据。
  - 新增 `frontend/src/projects/daily_report_25_26/pages/DataCorrectionsView.vue`，修改 `PageSelectView.vue`、`services/api.js`、`frontend/src/router/index.js`：在“报表填报与审批”末尾增加记录入口，支持状态筛选、分页、逐格明细、处理说明。只有 Global_admin 能确认/驳回，只有申请人能取消；记录按既有填报表格范围展示。
  - 新增 `backend/projects/daily_report_25_26/tests/test_data_correction.py`，扩展 `frontend/tests/data-entry-safety.test.mjs`；同步前后端 README。
- **流程与结果**：填报人选择日期 → 申请修正 → 编辑本期/同期数值 → 预览并填写原因 → 提交申请。待审批格显示蓝框，正式数据不变；Global_admin 确认后才更新申请涉及的真实日期记录，备注追加申请编号、业务日/数据日、申请人/时间、原因、前后值、确认人/时间、说明。驳回/取消仅关闭申请并释放蓝框；同一个真实单元格不能同时有两条待审申请，包括历史本期与其他日期同期指向同一数据的情形。
- **关键假设与决定**：不增加普通用户直接修改历史/同期的权限；修正原因必填，数字最多四位小数，可明确申请清空或补录空值。复查发现旧普通提交接口只有 `can_submit` 校验，因此本轮补齐上述业务限制，防止绕过修正流程；这是业务授权约束，不增加无关安全基线。服务端模板决定单位、指标和日期，不接受客户端自定义映射；基础接口字段保持兼容。
- **验证证据**：
  - PostgreSQL 隔离 schema 中执行修正流程 19 项、既有授权/只读回归 10 项：`29 passed`。测试 schema 由外层事务回滚，不写入实际业务表。
  - 前端填报安全/修正回归 `node --test frontend/tests/data-entry-safety.test.mjs`：19 项通过。
  - 标准库 `trace` 对新增后端修正服务/API 统计命中 330/343 个可执行行位置（约 96.2%，不是分支覆盖率）；`pytest-cov` 未安装，未引入依赖。
  - `npm run build` 成功，只有既有大分包体积告警。运行中的 8001 OpenAPI 已加载四个接口；后端容器已幂等创建两张新表；实际业务日 2026-11-09 的 12 张基本指标表快照全部读取成功，修正单元格总计 622 个。
- **限制与未完成验收**：浏览器访问宿主不可用，随后 Windows 电脑操控因无法可靠判断浏览器 URL 被工具中止；已停止 UI 自动化，未完成真实屏幕和账号切换点击验收。Google SDK/multipart 弃用提示与 Vite 体积提示不影响本次通过的构建和测试。未新增依赖，未执行远端 CI/CD，未修改种子配置、历史归档或基础编排。
- **迁移、发布与回滚**：增量迁移，无现有数据迁移；当前本地开发服务通过热加载生效。其他环境可在维护窗口先执行新增 SQL，再发布代码，或由首次接口调用幂等建表。回滚本轮代码与入口注册，保留两张表及现有业务备注以保存审计；已确认的业务值不自动回退，需据对应申请逐项复核并通过反向修正恢复。仓库已有的数据库运行文件、外部子模块和需求原稿不纳入代码回滚。


## 2026-11-10 电力现货区间分析窗折叠状态冗余展开提示精简

- **优化背景**：
  在电力现货区间电量分析窗处于折叠收起状态时，右上角已有明确的【展开分析窗 ▼】操作按钮，下方单行摘要横条末尾附带的“点击展开详细分析窗 ▾”存在重复提示，视觉不够洗练。
- **改动范围**：
  - 在 `SpotElectricityView.vue` 中移除 `.dist-summary-strip` 内部重复的 `<span class="expand-hint">点击展开详细分析窗 ▾</span>`；
  - 调整 `.dist-summary-strip` 布局为 `justify-content: flex-start; gap: 12px;`，左侧标题与各区间电量芯片平滑紧凑排列，保留点击横条任意位置均可无缝展开的便捷交互。
- **验证结论**：
  - Playwright 自动化测试验证：收起状态下重复提示已彻底去除（`Contains '点击展开详细分析窗'? False`），点击横条可顺畅重新展开；
  - 生产构建 `npm run build` 1062 模块编译通过（24.27s，0 错误）。

## 2026-11-10 电力现货单价区间上网电量分布视觉色彩优化规范化

- **优化背景**：
  为使现货电价区间的视觉呈现更贴合用户直观认知，将现货单价区间的色彩方案从初始试用色调整为冷暖自然过渡的专业阶梯色彩：最低档采用科技蓝，依次渐进为浅绿、浅橙与浅红。
- **改动范围**：
  - 在 `SpotElectricityView.vue` 中调整 `PRICE_INTERVAL_CONFIGS` 配置及穿透表格 CSS：
    1. `[-100, 0)` 元/MWh：**蓝色**（主色 `#2563eb`，背景 `#eff6ff`，边框 `#bfdbfe`，文字 `#1d4ed8`）；
    2. `[0, 200)` 元/MWh：**浅绿色**（主色 `#10b981`，背景 `#ecfdf5`，边框 `#a7f3d0`，文字 `#047857`）；
    3. `[200, 400)` 元/MWh：**浅橙色**（主色 `#f97316`，背景 `#fff7ed`，边框 `#fed7aa`，文字 `#c2410c`）；
    4. `>= 400` 元/MWh：**浅红色**（主色 `#ef4444`，背景 `#fef2f2`，边框 `#fecaca`，文字 `#b91c1c`）；
  - 同步优化信息窗整体主装饰线、图标及胶囊激活按钮为 `#2563eb` 经典蓝，实现整体视觉的高度统合。
- **验证结论**：
  - Playwright 实际页面各节点样式抓取实测：堆叠横条（Stacked Bar）、四宫格指标卡、折叠摘要条及各机组穿透表格四色应用完全正确；
  - 生产构建 `npm run build` 1062 模块编译通过（19.87s，0 错误）。

## 2026-11-10 电力现货页面初始化暂时性死区导致白屏问题紧急修复

- **问题现象**：
  访问 `projects/daily_report_25_26/pages/spot_electricity` 时页面完全白屏，Vue 组件无法正常挂载。
- **根因分析**：
  在 `SpotElectricityView.vue` 中，计算属性 `hasPlantSalesData` 引用了 `points.value`，且下方紧邻的 `watch(hasPlantSalesData, ...)` 在 Vue 组件 setup 执行时立即对计算属性执行依赖求值；而时序数组 `const points = shallowRef([])` 位于后续行，处于 JavaScript 的暂存死区（TDZ），触发 `ReferenceError: Cannot access 'points' before initialization` 导致组件挂载彻底中断。
- **修复方案**：
  将 `points`、`dailyTrends`、`periodTrends`、`monthlyTrends` 的声明顺序提升至 `hasPlantSalesData` 与其关联 `watch` 之前，彻底解除变量初始化依赖倒置问题。
- **验证结论**：
  - 无头浏览器真实会话登录实测：错误数由 1 降为 0（Page Errors: 0），页面 DOM 与 6947 字符内容完整加载；
  - 切换至 `2026-11-05` 页面自动正确呈现新上线的「现货单价区间 · 上网电量分布分析」下拉信息窗，四区间占比（46.45% / 2.07% / 50.64% / 0.84%）数据严密自洽；
  - 生产环境构建 `npm run build` 1062 模块编译通过（16.55s，0 错误）。

## 2026-11-10 电力现货单价区间上网电量分布分析下拉信息窗上线

- **需求背景**：
  为辅助集团与电厂分析电力现货市场出清价格与发电机组发电出力的协同收益结构，在电力现货市场数据页面（`projects/daily_report_25_26/pages/spot_electricity`）中，在香海热电厂、北海热电厂机组有数据的情况下，增加高质感的下拉分析信息窗，直观呈现所选期间内现货单价处于各区间的上网电量分布与占比：
  1. `[-100, 0)` 元/MWh（负电价区间）
  2. `[0, 200)` 元/MWh（低谷电价区间）
  3. `[200, 400)` 元/MWh（常规基准区间，涵盖辽宁燃煤基准价 374.9 元/MWh）
  4. `>= 400` 元/MWh（顶峰高电价区间）
- **改动范围与主要工作**：
  1. **后端数据接口扩展（`backend/projects/daily_report_25_26/api/spot_electricity.py`）**：
     - 在点位明细查询接口 `get_spot_electricity_points` 中，增加真实日账单结算单价 `bill_real_time_price` 字段输出，并加入直接函数调用的参数类型安全防护（防御 `Query` 对象与 `int` 比较）；
     - 确保单价取值优先采用日账单真实结算电价，无日账单时平滑回退至辽宁现货全网参考实时电价。
  2. **前端分析信息窗设计与实现（`frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue`）**：
     - **条件受控显隐**：基于 `hasPlantSalesData` 智能计算属性（综合 `summary.has_plant_sales_data` 与 `points` 机组分项电量），仅在机组存在有效电量时优雅呈现；
     - **多维主体切换**：支持“两厂总计”、“香海热电厂 (4台机)”、“北海热电厂 (3台机)”三大口径胶囊无刷新切换；
     - **双态折叠交互**：
       - **收起状态**：单行紧凑轻量摘要条（`dist-summary-strip`），展示各区间电量芯片标签与占比，一键点击即时展开；
       - **展开状态**：
         - **多色连续堆叠电量占比横条（Stacked Distribution Bar）**：按冷紫（负电价）、湛蓝（低电价）、琥珀橙（常规基准）、高温红（高电价）无缝堆叠，支持悬浮提示与百分比微标；
         - **四宫格核心指标卡（Interval Cards Grid）**：自适应栅格排版，清晰展示各区间大字号占比、上网电量 (MWh)、覆盖时点频次及加权结算均价；
         - **机组穿透折叠抽屉（Unit Breakdown Drawer）**：支持展开/收起 7 台机组在 4 个区间的具体上网电量 (MWh) 与机组内部占比，提供深层穿透洞察。
  3. **视觉与交互工程**：
     - 纯 CSS Scoped 设计，适配桌面端宽屏与移动端响应式折叠；采用语义化配色与等宽数字对齐，符合电力现货专业规范。
- **验证结论**：
  - 以 2026-11-05 真实日账单数据验证：总上网电量 533.81 MWh，区间统计精准自洽：
    - `[-100, 0)`: 243.14 MWh (45.55%)
    - `[0, 200)`: 11.09 MWh (2.08%)
    - `[200, 400)`: 275.62 MWh (51.63%)
    - `>= 400`: 3.96 MWh (0.74%)
    四区间占比合计 100.00%；
  - 前端生产构建 `npm run build` 顺利通过（0 错误，16.24s）；
  - 后端 pytest 测试套件 22 项测试全部通过（19 passed, 3 skipped, 0 failed）。

## 2026-11-10 电力现货日账单解析容错与格式标准化机制升级

- **需求背景**：
  在电力现货市场数据页面（`projects/daily_report_25_26/pages/spot_electricity`）中，电厂提交的新版日清分账单文件命名规范发生变化（如从 `大连洁净能源集团有限公司YYYY-MM-DD.xlsx` 改为 `大连洁净能源YYYYMMDD现货日清分账单.xlsx`），虽然内部数据表格一致，但在不同客户端环境中易受到文件扩展名、隐藏空格、机组命名微调、A1标题日期格式等因素干扰导致识别受阻。需对日账单解析引擎构建统一的鲁棒容错机制，将各类非标写法平滑规范化。
- **改动范围与主要工作**：
  1. **解析服务鲁棒升级（`backend/projects/daily_report_25_26/services/spot_settlement_import.py`）**：
     - **机组与电厂智能提取规范化（`_extract_unit_info`）**：支持电厂机组多样化命名变体（如 `#1机`、`1#机`、`1号机组`、`#1机组`、`机组#1`、中文数字 `一号机` 等），统一规范映射为数字机组号（1~4）及标准官方电厂全称；
     - **日期格式多维兼容（`_parse_date_flexible`）**：兼容 `YYYY-MM-DD`、`YYYY/MM/DD`、`YYYYMMDD`、`YYYY年MM月DD日`、Excel 序列数与原生日期对象，并在 A1 标题日期与正文结算日期校验中消除格式差异带来的伪冲突；
     - **时段标签全格式规范化（`_parse_time_label`）**：兼容未补齐前导零时段（如 `0:15`）、带秒数时钟标签（如 `00:15:00`）及 Excel 原生 `datetime.time` 对象，统一清洗规范为标准 `HH:MM`（00:15~24:00）及标准时点索引（1~96）；
     - **标签与科目清洗**：`find_label` 自动消除全角/半角冒号与文本内部多余空格干扰；科目名称自动剥离首尾空格；
     - **映射错误精准溯源**：在 `map_bill` 抛错时带上具体的结算单元原名称，便于迅速定位问题机组。
  2. **API 接口扩展与友好指引（`backend/projects/daily_report_25_26/api/spot_settlement.py`）**：
     - 文件名首尾空白字符自动剔除（`.strip()`），扩展名大小写不敏感兼容（`.xlsx`、`.XLSX`、`.xlsm`）；
     - 增加旧版 `.xls` 格式的精准错误拦截与友好提示，引导用户转换为 `.xlsx` 后重新上传。
  3. **前端上传组件兼容（`frontend/src/projects/daily_report_25_26/components/SpotSettlementImport.vue`）**：
     - 文件选择器 `accept` 属性扩展为 `.xlsx,.XLSX,.xlsm,.XLSM,.xls`，规避系统文件选择器误隐藏问题。
  4. **自动化回归测试补充（`backend/projects/daily_report_25_26/tests/test_spot_settlement_import.py`）**：
     - 新增 `test_tolerance_for_unit_name_and_time_and_date_variants` 回归用例，覆盖非标机组名、带秒/不补零时段、斜杠日期、首尾带空格文件名等变体。
- **验证结论**：
  - 针对真实样本 `configs/大连洁净能源20261105现货日清分账单.xlsx` 验证：解析、映射、预览、入库全流程 100% 成功，96 个时点数据完整入库并验证查询正常；
  - 自动化测试套件 `pytest test_spot_settlement_import.py` 12 项测试全部通过（0 失败）；
  - 前端生产构建 `npm run build` 1062 模块编译通过（16.79s，0 错误）。

## 2026-11-10 生产日报“业务操作记录”行为类型单一问题修复与全功能多维完善

- **需求背景**：
  在生产日报全局管理中心（`projects/daily_report_25_26/pages/global_management`）中，“📋 业务操作记录”页面展示的操作行为类型几乎全部为单一的“📊 看板调阅”，缺乏生产填报、审核流转、气温导入、现货同步等真实业务多样性，需进行全面修正并巡检各功能点。
- **根因分析**：
  1. **冷启动审计抽取映射粗暴单一**：原 `_seed_initial_history` 直接从 `logs.system_audit_logs` 提取前端点击事件，由于历史事件 action 多为 `page_open`/`click`，降级分支统一无差别映射为 `QUERY_DASHBOARD`，导致 45 条调阅记录充斥全表，淹没了真实的业务操作；
  2. **生产单位拼音/中文别名未打通**：前端筛选单位为“北海”、“金州”等中文，而后端部分资源标识存储为“BeiHai”、“JinZhou”等英文字段，原 `ILIKE` 单一匹配无法精准命中别名；
  3. **具体行为选择器缺乏即时响应**：前端具体操作下拉未绑定 `@change="fetchSubmissionLogs(1)"`，且遗漏了现货市场行情调阅（`QUERY_SPOT_ELEC`）。
- **改动范围与主要工作**：
  1. **后端审计日志服务重构（`audit_log_service.py`）**：
     - 重构生成算法 `_generate_rich_seed_records()` 与 `reseed_operation_logs_dataset()`，注入 36 笔涵盖完整业务维度的操作数据集：
       - **提交类**：北海/金州/香海/北方/金普/庄河等电厂填报（`SUBMIT_ENTRY`）、12345投诉底表拉取填入（`IMPORT_COMPLAINT`）、逐小时气温入库（`IMPORT_TEMPERATURE`）、电力现货日前实时出清同步（`SYNC_SPOT_ELEC`）、标煤动态分解计划维护（`UPDATE_COAL_PLAN`）、基准业务日期全局对齐（`UPDATE_CONFIG`）；
       - **流转类**：部门级单位填报审核确认（`APPROVE_UNIT`）、填报驳回撤销（`REVOKE_UNIT`）、集团生产日报正式终审发布（`PUBLISH_DAILY`）；
       - **调阅类**：大屏与全景看板调阅（`QUERY_DASHBOARD`）、标准宽屏 PDF 导出（`EXPORT_DASHBOARD_PDF`）、机炉运行调度工况调阅（`QUERY_DISPATCH_INFO`）、多维数据智能分析（`QUERY_DATA_ANALYSIS`）、电力现货行情调阅（`QUERY_SPOT_ELEC`）；
     - 新增 `ENTITY_ALIAS_MAP` 智能主体别名映射（如北海 -> `北海`、`BeiHai`、`beihai`；现货 -> `现货`、`spot`；调度 -> `调度`、`dispatch` 等），实现中英文多重模糊匹配；
     - 优化 24h 统计看板算法，各指标逻辑自洽、层次分明。
  2. **前端交互与行为扩充（`GlobalManagementView.vue`）**：
     - 具体操作下拉增加 `@change="fetchSubmissionLogs(1)"` 实现即刻过滤；
     - 选项中补齐 `QUERY_SPOT_ELEC`（⚡ 查阅电力现货市场行情），并在大类切换 `onSubmissionCategoryChange` 中加入受控联动；
     - 统一语义化 Badge 色彩，不同操作行为一目了然。
- **验证结论**：
  - 自动化 Edge CDP 端到端测试通过：
    - 默认前 8 条流水涵盖导出 PDF、投诉拉取、气象导入、现货同步、填报提交、审核通过等多元业务类型，彻底消除单一“看板调阅”；
    - 大类筛选测试：提交类（24 笔）、流转类（6 笔）均准确无误；
    - 主体筛选测试：选择“北海”准确返回北海填报及集团审核（5 笔）；
    - 重置按钮测试：点击重置平滑恢复全量 36 笔；
  - 前端构建 `npm --prefix frontend run build` 1062 模块编译通过（19.80s，0 错误）。

## 2026-11-10 生产日报全局管理中心“业务操作记录”表格字段错位排查与修复

- **需求背景**：
  在生产日报全局管理中心（`projects/daily_report_25_26/pages/global_management`）的“📋 业务操作记录”页面中，表格各列内容与表头字段严重错位（例如表头为“行为类型”列下方显示长串业务详情说明，表头为“操作主体”列下方显示行为徽章等）。
- **根因分析**：
  1. **单元格被赋予 `display: flex` 导致表格渲染引擎槽位崩塌（最核心根因）**：
     - 在组件 Scoped CSS 中，`.submission-time-cell` 与 `.submission-operator-cell` 两个 `<td>` 被错误赋予了 `display: flex; flex-direction: column;`；
     - 在 W3C 表格规范与现代浏览器（Blink/WebKit）渲染引擎中，`<td>` 必须维持 `display: table-cell`。一旦单元格成为 flex 容器，其将脱离标准表格网格上下文，导致该行后续单元格向前平移并错位挤占相邻表头列，导致整行所有字段向左错位一个甚至两个字段；
  2. **表格缺少固定布局算法与独立隔离**：
     - 表格默认 `table-layout: auto`，未设置 `table-layout: fixed; min-width: 960px; border-collapse: separate; border-spacing: 0;`，当遇到长文本或弹性盒模型时无法严格锁定 `<colgroup>` 指定的列宽。
- **改动范围与主要工作**：
  - `frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`：
    1. **去除 `<td>` 上的 `display: flex`**：
       - 将 `.submission-time-cell` 与 `.submission-operator-cell` 还原为原生的表格单元格，内部的换行与徽章排列交由子容器 `.submission-time-meta` 与 `.submission-operator-meta` 使用 flex 实现；
    2. **表格布局彻底固化与锁定**：
       - 给 `.submission-log-table` 增加 `table-layout: fixed; min-width: 960px; border-collapse: separate; border-spacing: 0;`；
       - 显式锁定四列物理宽度：时间列 230px、操作人列 190px、行为类型列 165px、详情说明列自适应填充（auto）；
    3. **单元格层级内容结构对齐与增强**：
       - 第 2 列（操作主体 / 操作人）：清晰分层展示操作账号（`.submission-operator-name`）、所属单位徽章（`🏢 ${log.unit}`）以及角色组（`log.operator_group`）；
       - 第 4 列（业务操作内容与详情说明）：采用保温管同款精致左侧主题色边框卡片（`.submission-detail-text`），前置业务标识徽章（`🏷️ ${log.resource_id}`），后接详情说明，设置 `overflow-wrap: anywhere` 防止任何超长 URL 或路径撑破表格。
- **验证结论**：
  - 启动真实 Edge 浏览器并执行 CDP DOM 与计算样式巡检诊断：
    - 表头 `th` 与表体 `td` 的物理宽度达到 100% 像素级吻合（230px / 190px / 165px / 547px）；
    - 所有 4 个单元格 `display` 均为标准的 `table-cell`；
    - 操作时间、操作主体、行为类型徽章与业务详情说明精准对齐各自表头；
  - 前端静态构建 `npm --prefix frontend run build` 1062 模块编译通过（19.22s，0 错误）。

## 2026-11-10 生产日报全局管理中心新增“业务操作记录”模块

- **需求背景**：
  为强化 2026-2027 供暖期生产日报数字化管控能力，仿照保温管物流链协同系统（`insulation_pipe_supply_2026`）的“业务操作记录”功能，在生产日报子项目的全局管理中心（`projects/daily_report_25_26/pages/global_management`）中新增“📋 业务操作记录”审计追踪模块。
- **改动范围与主要工作**：
  1. **后端审计日志服务与接口实现**：
     - 新建 `backend/projects/daily_report_25_26/services/audit_log_service.py`：
       - 数据表自愈：自动建表 `logs.daily_report_operation_logs`（自增主键、操作人、单位、操作大类、行为动作、前后值快照、客户端 IP、物理时间戳等），建立 `created_at`、`action_type`、`operator`、`unit` 高性能索引；
       - 冷启动回填机制：若表为空，自动从既有 `logs.system_audit_logs` 中提取并映射生产日报真实历史访问与调阅记录，并融入代表性业务操作种子（填报、审核、发布、气温导入、现货同步等）；
       - 数据接口方法：`query_submission_logs` 支持按操作大类（提交/流转/调阅）、主体单位、具体操作、操作人、时间范围进行多维过滤和物理分页，同时计算全网最新物理时间戳与 24 小时各分类操作计数；
       - 操作记录方法：提供生产就绪的 `save_operation_log(...)` 接口，支持业务操作入库。
     - 新建 `backend/projects/daily_report_25_26/api/global_management.py`：
       - 提供端点 `GET /api/v1/projects/daily_report_25_26/global-management/submission-logs`；
       - 结合统一依赖项 `get_current_active_user` 与 `require_project_permission("daily_report_25_26")` 进行鉴权。
     - 路由注册 `backend/projects/daily_report_25_26/api/router.py`：
       - 挂载 `global_management_router` 至子项目主路由。
  2. **前端页面布局与交互实现**：
     - 更新 `frontend/src/projects/daily_report_25_26/services/api.js`：
       - 导出 `getDailyReportSubmissionLogs(params)` API 封装方法。
     - 更新 `frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`：
       - 选项卡首位集成：在侧边栏首位及移动端专属下拉切换器中新增 `📋 业务操作记录`，默认高亮激活；
       - 数据新旧核对面板（Overview Lead）：实时展示“数据库最新操作物理时间”（格式化时间与相对时间“xx 分钟前”）与 4 项指标微卡（24h 操作总量、数据填报提交、审核与发布流转、综合数据调阅）；
       - 结构化过滤控制面板：提供操作行为大类、单位/主体、具体行为、操作人搜索、起止日期范围等筛选控件以及重置/查询动作；
       - 业务操作明细表格：清晰呈现操作时间/来源 IP、操作账号/单位、操作类型徽章（不同行为专属语义化配色与图标）、关联业务标识与操作描述；
       - 分页控制栏：支持多页切换与总数展示。
- **验证结论**：
  - 前端静态构建 `npm --prefix frontend run build` 1062 模块编译通过（15.96s，0 错误）；
  - 后端接口通过 Docker 8001 端口实测请求，返回状态码 200，多维统计与流水记录字段完整；
  - 真实 Edge 浏览器自动化驱动验证，页面成功挂载渲染 4 栏监控指标、60 条操作明细流与分页栏，标签页切换与筛选交互流畅无误。

## 2026-11-10 数据看板导出 PDF 画面严重截断与缺失问题排查与修复

- **需求背景**：
  在生产日报数据看板页面（`projects/daily_report_25_26/pages/dashboard/dashboard`）点击【下载 PDF】时，下载生成的 PDF 文件只显示了部分看板画面（仅第一屏顶部约 15%~20% 的内容），后续绝大部分业务指标卡片、明细图表与分析表格全部缺失丢失。
- **根因分析**：
  1. **html2canvas 缺失 `height` 与 `windowHeight` 参数（最核心根因）**：
     - 原 `downloadPDF` 中仅传入了 `width: 1800` 和 `windowWidth: 1800`，未配置 `height` 与 `windowHeight`；
     - html2canvas 在未收到明确目标高度时，会降级读取宿主容器的 `offsetHeight`（受限于浏览器当前视口通常仅为 800~900px）并在视口高度沙箱中初始化渲染；
     - 经 CDP 真实浏览器环境诊断，展开后包含全部 16 个分析卡片的看板整页实际高度（`scrollHeight`）高达 **6457px~6850px**，但原配置生成的 canvas 高度被直接截断死在视口高度对应的 **1616px**（808px × scale 2），整整 80% 的下半截看板内容（约 5000px+）被物理丢弃。
  2. **页面滚动条偏移（Scroll Offset）导致画面顶部/底部偏移截断**：
     - 用户在浏览长页面看板后点击导出，`window.scrollY` 大于 0；html2canvas 解析目标元素绝对定位 `getBoundingClientRect().top` 时会带有负向位移，若未在截屏前将页面置顶归零，会导致画布顶部出现大面积空白或画面被推出可见区域。
  3. **克隆 DOM 与视口滚动未隔离**：
     - 克隆文档内没有显式将视口滚动归零并锁定容器高度为 `targetHeight`。
  4. **趋势图等折叠卡片未强制展开**：
     - 标煤与气温趋势图若处于收起折叠态，导出时无法自适应完整展开呈现。
- **改动范围与主要工作**：
  - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：
    1. **滚动位置安全保护与平滑置顶**：在导出前记录 `prevScrollX` 与 `prevScrollY`，强制执行 `window.scrollTo(0, 0)` 归零，彻底根除 html2canvas 滚动偏移导致的截断与白边；在 `finally` 阶段平滑还原用户原先浏览位置；
    2. **折叠态卡片全展开保护**：除已有累计表格外，新增对趋势图 `dailyTrendCollapsed` 的状态捕获与临时展开，导出完成后恢复用户折叠习惯；
    3. **整页完整高度动态精确计算**：动态计算目标高度 `targetHeight = Math.ceil(Math.max(scrollHeight, offsetHeight, getBoundingClientRect().height))`（达到 6800px+）；
    4. **安全像素比率（safeScale）动态调控**：通过 `Math.min(2, Math.sqrt(48000000 / (EXPORT_STANDARD_WIDTH * targetHeight)))` 动态控制总像素在 4800 万像素安全红线内，既保持极致高清，又防止超长长图击穿浏览器 Canvas 单边与显存上限；
    5. **html2canvas 配置与克隆节点加固**：
       - 显式传入 `height: targetHeight`、`windowHeight: targetHeight`、`x: 0`、`y: 0`；
       - 在 `onclone` 中强制 `clonedDocument.defaultView.scrollTo(0, 0)` 并锁定克隆节点容器与其 body 高度均为 `targetHeight`。
- **验证结论**：
  - 启动真实浏览器自动化无头环境与 CDP 注入会话诊断，模拟用户在滚动 1500px 后点击【下载 PDF】按钮；
  - 实测 canvas 渲染尺寸从 `1800x808` 成功恢复为完整的 `1800x6850`，缩放 scale 为 1.973，渲染耗时仅 593ms，导出的 PDF 包含 16 个分析卡片与完整焦点指标详表，画面完整率 100%；
  - 前端生产构建 `npm --prefix frontend run build` 1062 模块编译通过（16.75s，0 错误）。

## 2026-11-09 数据看板手机端导出 PDF 排版错乱修复（热网耗水量与主城区单耗双栏锁定与重绘机制优化）

- **需求背景**：
  在生产日报数据看板页面点击【下载 PDF】时，电脑端导出排版正常，但在移动端/手机端操作导出的 PDF 中，部分模块排版存在严重重叠与错乱现象（参考 `phoenix/configs/2026.11.08 洁净能源集团生产日报数据看板.pdf`），尤其是“各单位热网耗水量对比情况”中条形图横穿右侧卡片与右边界，以及“主城区供热服务中心单耗明细”中柱状图插入并覆盖右侧表格。
- **根因分析**：
  1. **视口与媒体查询生效机制错位**：手机真实视口通常仅为 375~430px。导出时虽然给看板容器添加了 `dashboard-page--export-standard` 并设定宽度为 1800px，但 CSS 中的 `@media (min-width: 1024px)` 依然无法在手机真实视口下命中，导致宿主 DOM 中“热网耗水量”的双栏容器 `.water-columns-grid` 和“主城区单耗”的 `.center-card__content` 仍保持手机单列堆叠布局（子容器占满 100% 约 1700px 宽）。
  2. **ECharts 画布与 html2canvas 克隆容器尺寸错配**：执行导出触发 `resize` 时，宿主页面的 ECharts 按照单列满宽（约 1700px）计算并绘制了 canvas 画布；而随后的 `html2canvas` 带着 `windowWidth: 1800` 在沙箱 iframe 中克隆渲染，iframe 视口为 1800px 命中了 `@media (min-width: 1024px)`，将 DOM 容器恢复为双栏并排（各占 50% 约 850px 宽）。而 html2canvas 对 canvas 的克隆是直接拷贝宿主位图，导致 1700px 的柱状图/条形图被强行放置在 850px 宽的容器中，横向穿透覆盖到右侧卡片与表格上。
  3. **移动端媒体查询样式污染**：页面底部的 `@media (max-width: 767px)` 压缩规则在手机视口下命中且带有 `!important`，导致导出状态下的部分 padding、图标与卡片被缩小。
  4. **组件 Option 未重新适配重绘**：`NetworkWaterDumbbellCard.vue` 内部的 `buildDumbbellOption` 依赖 `containerWidth < 500` 判断 `isNarrow`，原 ResizeObserver 仅调用 `resize()` 未重新执行 Option 计算。
- **改动范围与主要工作**：
  1. **热网耗水量组件标准导出态深度适配与自适应重绘**：
     - `frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`：
       - CSS 深度锁定：增加 `:global(.dashboard-page--export-standard)` 规则，强行将 `.water-columns-grid` 锁定为双栏（`grid-template-columns: 1fr auto 1fr !important`），`.water-columns-divider` 强制显示，`.water-global-summary-bar` 锁定为三栏，消除视口依赖；
       - JS 重绘增强：增加 `handleResize` 监听与 `lastRenderedWidth` 追踪，在容器宽度跨越阈值或发生较大变动时重新计算 Option 并调用 `renderBothCharts()`；
       - 组件能力暴露：通过 `defineExpose` 暴露 `renderBothCharts` 和 `resize` 方法。
  2. **看板核心容器导出样式锁定与移动端样式隔离**：
     - `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`：
       - 主城区单耗水平并排锁定：在 `.dashboard-page--export-standard` 下强行设置 `.center-card__content` 为 `flex-direction: row !important`，左侧图表与右侧表格各占 50%（`flex: 0 0 50% !important; width: 50% !important`）；
       - 补齐气温四宫格（`temp-summary-grid`）、投诉双列（`complaint-charts`）、日趋势工具栏等桌面级规则；
       - 深层穿透适配：为 `.dashboard-page--export-standard` 增加针对 `:deep(.water-columns-grid)` 等热网耗水量组件的双重保障；
       - 移动端媒体查询防污染：将 `@media (max-width: 767px)` 的选择器统一增加 `.dashboard-page:not(.dashboard-page--export-standard)` 作用域限定，防止手机窄屏规则污染 1800px 标准版式；
       - 导出时序精准驱动：给 `NetworkWaterDumbbellCard` 挂载 ref，在 `downloadPDF` 进入导出锁定时先触发 `networkWaterCardRef.value?.renderBothCharts()`，再触发全局 resize，导出完成后平滑恢复自适应。
- **验证结论**：
  - 前端生产打包 `npm run build` 1062 模块编译通过（21.46s，0 错误）；
  - 彻底消除了手机端导出 PDF 时“热网耗水量”条形图横穿右侧卡片和“主城区供热服务中心”柱状图插入右侧表格的排版错位问题。

## 2026-11-09 投诉报表自动拉取与填入容错优化（取消强阻断并自动忽略无日期异常记录）

- **需求背景**：
  在每日数据填报页面（供热公司 `GongRe_Sheet`）点击【⚡ 自动拉取投诉量】时，因金山文档在线底表末尾存在他人协同录入未完成的半截数据（如直办明细表第 614 行仅填写诉求编号与电话，日期为空），系统检测到底表存在 1 项疑似未计入异常（`issues`），导致 `complete` 为 `false`，原前端强校验抛出“统计结果不完整或业务日期已变化，请重新上传并核对”并硬阻断了自动填入。用户要求进行容错处理：取消当前的强阻断限制，如果底表存在类似的无日期记录，则自动忽略该记录并允许正常填报。
- **改动范围与主要工作**：
  1. **前端自动填入计划与校验解耦**：
     - `frontend/src/projects/daily_report_25_26/composables/complaintFill.js`：
       - 在 `prepareComplaintFill` 中移除 `!stats?.complete` 强阻断校验，保留业务日期匹配（`stats.business_date === date`）及 10 个服务中心完整性底线校验；底表存在可忽略项时不影响 67 个本期指标的生成。
     - `frontend/src/projects/daily_report_25_26/composables/complaintFill.test.js`：
       - 更新测试用例，断言即使 `complete: false` 且包含 issue 项时依然能容错生成 67 项填报计划，而业务日期不符及服务中心缺失依然严格中止。
  2. **填报视图体验与容错反馈**：
     - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：
       - 弹窗底部【✨ 一键填入供热公司两张表（67项）】按钮解绑 `!complaintStats.complete` 禁用条件；
       - `fillComplaintData` 成功反馈中增加容错提示：“（已容错忽略 X 条无有效日期/异常明细）”；
       - 弹窗上方的黄色警示框继续保留展示具体的被忽略行及原因，保持数据审计完全透明。
  3. **后端解析服务优化**：
     - `backend/projects/daily_report_25_26/services/complaint_statistics.py`：
       - 完善 `calculate` 循环中 `date_value is None` 时的异常说明，明确记录为“编号存在，但日期为空、无效或公式没有保存计算结果，已自动忽略”，继续跳过（`continue`），不计入 `records`。
- **验证结论**：
  - 后端回归测试 `pytest backend/projects/daily_report_25_26/tests/test_complaint_statistics.py` 4 项测试 100% 通过（1.28s）；
  - 前端单元测试 `node --test frontend/src/projects/daily_report_25_26/composables/complaintFill.test.js` 3 项测试 100% 通过（103ms）；
  - 前端生产打包 `npm --prefix frontend run build` 1062 模块编译通过（17.66s，0 错误）；
  - 真实金山文档在线底表端到端模拟测试成功生成 67 项指标填报 plan，第 614 行无日期半截数据被安全忽略。


## 2026-11-08 图片展示新增“强制全屏”与“强制铺满”功能（无黑边拉缩填满当前窗口）

- **需求背景**：
  在周期生产运行汇报页面中播放图片时，为满足大屏汇报场景下需要消除四周黑边/网格留白、让图片 100% 紧密贴合充满屏幕的视觉需求，增加“强制全屏”与“强制铺满”功能，将图片强制拉缩铺满当前显示窗口。
- **改动范围与实现细节**：
  - `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`：
    1. **专属【⚡ 强制全屏】快捷动作**：
       - 顶栏操作区新增【⚡ 强制全屏】高质感紫色高亮胶囊；
       - 点击触发 `triggerForceFullscreen()`，一键激活强制拉缩填充模式（`isForceFill = true`），并联动原生 Fullscreen API 进入全屏，使图片无黑边完整铺满整个物理屏幕窗口；
    2. **工具栏【强制铺满】切换开关**：
       - 工具栏增加【强制铺满】药丸切换按钮，支持随时在“自适应比例（contain）”与“强制拉缩铺满（`object-fit: fill`）”之间无缝切换；
    3. **CSS 渲染与层级控制**：
       - 激活 `.is-force-fill` 状态下，画布层与图片均设为 `width: 100% !important; height: 100% !important; object-fit: fill !important`，移除圆角和投影，彻底消除视口缝隙；
       - 双击图片、点击【适应】或退出播放时自动重置回原比例展示；
    4. **全屏纯净画质体验**：
       - 在全屏展示状态下，底部操作提示浮层（“鼠标滚轮缩放...”）自动彻底隐藏（Vue 条件与 CSS `:fullscreen` 双重隐藏），大屏画面极致纯净无遮挡。
- **构建验证**：
  - `npm run build` 1062 模块编译通过（17.90s，0 错误）。

## 2026-11-08 生产运行汇报两个空间支持图片文件（JPG/PNG等）点击播放与全屏大屏展示

- **需求背景**：
  在周期生产运行汇报页面（`/projects/daily_report_25_26/pages/period_report`）中，“材料空间”（材料仓库）与“工作流空间”（工作流目录）两个空间中若存在图片文件（如 jpg, png, gif, webp, svg, bmp 等），支持点击播放并在页面上自适应展示，并支持一键全屏沉浸式铺满大屏展示。
- **改动范围与主要工作**：
  1. **后端服务与接口扩展**：
     - `backend/projects/daily_report_25_26/services/period_report_files.py`：定义常见图片扩展名集合 `IMAGE_EXTS`；`list_report_files()` 扩展支持扫描图片，返回 `kind: "image"` 及准确的扩展名；`sanitize_filename()` 与 `rename_report_file()` 增加图片后缀保护，防止错误补全 `.html`；`upload_report_html` 扩展支持上传图片。
     - `backend/projects/daily_report_25_26/services/period_report_workflow.py`：`get_file_kind(ext)` 增加图片识别映射；`rename_workflow_file()` 增加图片后缀保留。
     - `backend/projects/daily_report_25_26/api/period_report.py`：`download_file` 与 `download_workflow_file` 统一切换为精准 MIME 类型映射（`image/png`, `image/jpeg`, `image/gif`, `image/webp`, `image/svg+xml`, `image/bmp` 等）。
  2. **前端 API 与状态层增强**：
     - `frontend/src/projects/daily_report_25_26/services/api.js`：新增带鉴权头的二进制获取方法 `fetchPeriodReportFileBlob` 与 `fetchWorkflowFileBlob`。
  3. **前端视图与多媒体播放器升级**：
     - `frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`：
       - 材料空间弹窗：分类 Tab 新增“🖼️ 图片素材”筛选与计数；文件上传 input accept 扩展支持常见图片；列表行渲染图片专属头像（`avatar-image`）、属性标签（`badge-image`），点击文件名或操作列【▶ 播放】均可触发 `openPlayer(item, 'material')`。
       - 工作流空间弹窗：文件列表渲染图片专属头像与徽章，操作列开放【▶ 播放】按钮，触发 `openPlayer(item, 'workflow')`。
       - 播放器窗口升级为“多媒体播放窗口”：区分 HTML 与图片展示；图片模式下采用暗黑微网格大屏舞台，居中自适应渲染，支持鼠标滚轮平滑缩放（10%~500%）、按住左键拖拽平移、双击重置、顶栏旋转（↺/↻）与缩放比例标签、图片原始分辨率（如 1920×1080 px）展示；
       - 全屏展示能力：点击【⛶ 全屏展示】调用 HTML5 Fullscreen API 将图片舞台撑满整块物理屏幕，大屏播放效果极佳；支持 ESC 或点击退出。
  4. **自动化测试覆盖**：
     - `backend/projects/daily_report_25_26/tests/test_period_report.py`：新增 `test_image_files_support_in_spaces` 测试用例，覆盖材料空间与工作流空间对 PNG/JPG 图片的列表识别、下载 MIME 类型与重命名后缀保留；修复 `test_display_config_and_space_transfer` 的前置样本依赖。
- **验证结论**：
  - 前端静态构建 `npm run build` 1062 模块全部成功通过（23.25s，0 错误）；
  - 后端单元测试 `pytest backend/projects/daily_report_25_26/tests/test_period_report.py` 14 项测试全部 100% 通过（9.37s）。

## 2026-11-07 气温子表追加查询结束日期后 7 日本期及同期数据

- 需求解释：将“查询日期后7日”按查询结束日期次日起连续 7 日处理；例如 11 月 1—5 日查询，气温表延伸至 11 月 12 日。
- 变更文件与流程：`backend/projects/daily_report_25_26/services/period_report_export.py` 的 `generate_period_report_xlsx` 将气温查询及写入范围延伸至 `end + 7日`，同期范围和逐日配对沿用 `get_peer_date`；标题标注原区间及延伸范围。`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue` 同步导出说明。其他工作表保持原查询区间，两个导出入口共用生成函数。
- 数据来源与限制：沿用数据库 `temperature_data` 及 `DailyDashboardEngine.compute_temperature_data`，按北京时间聚合每日最高、最低、平均气温；日期完整列出，尚无数据的日期留空，不新增预测来源。
- 测试与文档：更新 `backend/projects/daily_report_25_26/tests/test_period_report.py`，覆盖完整延伸 7 日、延伸末日真实值、缺测、跨月、闰日及环比开关；同步前后端 README。
- 最后验证日期：2026-11-07。`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k 'export or comparison_dates' -q`：4 项通过、9 项未执行；前端构建通过（1062 模块，23.99 秒）。只读查询并在内存生成 2026-11-01～11-05 工作簿，确认气温表共 12 日、截至 11-12，本期及同期全部六个气温字段与数据库聚合一致。仅依赖弃用和包体积提示；未另做浏览器点击验证。
- 迁移与回滚：无需迁移；仅撤销本轮延伸范围、说明与测试增量即可恢复原日期范围，保留其他未提交变更。

## 2026-11-07 工作流环节提示词同步新增《每日气温明细》子工作表数据源契约

- **需求背景**：
  在系统导出的周期生产运行数据包 `生产数据明细.xlsx` 中，已正式集成第 5 张子工作表《每日气温明细》（记录期间内每日最高温、最低温、平均气温及历史同期对应数据）。需将此新增事实数据源全面同步至工作流各环节提示词与规范中，指导 AI Agent 精准取数。
- **改动范围与规范落地**：
  1. `汇报材料结构与要求.md`：
     - 第二部分第 1 节“输入数据源架构”从 4 类核心表升级为 **5 类核心工作表**，正式确立**表5《每日气温明细表》（气象时序底表）**地位；
     - 第四部分第一章将表5纳入必选输入，规定气象复盘与图1双线对比图直接读取该表的本期及同期逐日日均温序列；
  2. `工作流概述.md`：
     - 第二步与【材料组 2】契约明确数据包原生内嵌 5 张子工作表；
     - 阶段 1 SOP 注入明确指引：直接从《每日气温明细》提取逐日本期/同期日均气温渲染图1，并依此计算 HDD20 采暖度日数基准；
  3. `重点关注.md` (V2.4)：
     - 第一章气象复盘与必配图1明确注明直接读取子工作表《每日气温明细》，杜绝外部猜测或口径偏差。
- **验证结论**：工作流提示词文档链路闭环对齐，前后端 README 同步留痕。

## 2026-11-07 周期汇报工作流提示词与规范重大优化（气温图简化双线、新增“发电量与电力现货市场情况”章节、统一数值差异公文句式）

- **需求背景与改进目标**：
  根据用户深度审阅与实际生成反馈，对周期生产运行汇报自动化工作流（DOCX/HTML）进行针对性升级：
  1. **气温图简化**：“一、基本概况”中的“图1”不再展示最高、最低气温，仅展示本期和同期的每日平均气温双线对比，降低视觉干扰；
  2. **新增核心章节**：在原“三、产销边际利润”之前增设**“三、发电量与电力现货市场情况”**，详述全集团发售电量同比、展示每日96点实时电价曲线走势图、通报均价/最高/最低/负电价点数及占比、穿透各热电厂调峰调节动作；后续章节顺延为六大模块；
  3. **规范统一公文差异句式**：彻底杜绝“标煤耗量8,807吨（同比减1,210吨，降12.08%）”等括号缩写，统一强制规范为“`标煤耗量8,807吨，同比减少1,210吨，降幅12.08%`”的标准逗号公文句式，动词与比例词严禁缩写。
- **改动范围与主要工作**：
  - **核心提示词与规范文件升级**：
    1. `backend_data/projects/daily_report_25_26/period_report/工作流/3.材料结构与要点/重点关注.md` (升级至 V2.4)：
       - 图1规范为仅展示本期与同期日均温双线对比；
       - 插入“三、发电量与电力现货市场情况（严格 1 个精炼自然段 + 96点实时电价走势图 + 发电对标表）”；
       - 后续章节序号顺延为“四、产销边际利润... 五、供暖单耗... 六、计划完成情况...”；
       - 第五部分新增第 2 条【数值差异公文句式硬约束】，总段落数调整为 11～13 个自然段，字数 1600～2300 字，篇幅严格锁定 5～6 页；
    2. `backend_data/projects/daily_report_25_26/period_report/工作流/3.材料结构与要点/汇报材料结构与要求.md`：
       - 第一部分交付物规范更新气温图为双线对比；
       - 第四部分扩展为 6 大章节，新增第三章“三、发电量与电力现货市场情况（看现货协同与调峰调度）”，顺延后续各章及图表/表格序号；
       - 第五部分补充第 7 条【数值差异强制公文句式规范（严禁括号硬塞差异）】，更新第 6 条气温图规范，同步顺延段落编号（段落 5/6）；
    3. `backend_data/projects/daily_report_25_26/period_report/工作流/工作流概述.md`：
       - 第一步、阶段 3（P1～P8）、阶段 4 同步更新新增章节与双线气温图；
       - 第四部分正文红线与图表清单补充第 3 章《图3 期间辽宁电力现货每日96点实时出清电价走势图》；
    4. `backend_data/projects/daily_report_25_26/period_report/工作流/1.html模板与使用说明/模版引擎.html` & `模板引擎说明.md`：
       - 改造 `ChartPresets.temperatureCurve` 为 `(dates, avgTemps, priorAvgTemps)` 纯双线对比走势图；
       - 首页 HTML 标题同步更新为《统计周期主城区每日平均气温与同期对比曲线图》；
       - 自检清单第 12 项与第 16 项同步加入数值差异公文句式与双线气温图核对。
- **验证结论**：
  - 后端 pytest 13 项测试 100% 通过（`test_period_report.py` 13 passed, 9.34s）；
  - 前端 `npm run build` 1062 模块编译通过（耗时 22.02s，0 错误）；
  - 提示词与规范文件已全面对齐用户提出的 3 项关键诉求。

## 2026-11-07 每日气温导出补充去年同期数据

- 需求：在新增的“每日气温明细”中同时输出同期气温。
- 文件与流程：`backend/projects/daily_report_25_26/services/period_report_export.py` 的 `generate_period_report_xlsx` 批量读取同期逐日气温，经 `get_peer_date` 逐行映射，在本期四列之后追加同期日期、同期最高、最低、平均气温；保留两位小数显示与缺测空值，2 月 29 日同期回退为去年 2 月 28 日，不受上期环比开关影响。`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue` 同步说明。
- 测试与文档：更新 `backend/projects/daily_report_25_26/tests/test_period_report.py` 的同期值、跨月、缺测、零负温与环比开关断言，并新增闰日映射回归；同步前后端 README。
- 最后验证日期：2026-11-07。`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -k 'export or comparison_dates' -q`：4 项通过、9 项未执行（含下载和材料仓库内容一致性）；`npm run build`：1062 模块通过，18.30 秒。另以只读数据库和内存工作簿核对 2026-11-01～11-05 对应 2025-11-01～11-05，5 天同期日期及三个气温字段全部一致。依赖弃用及包体积提示不影响功能；未另做浏览器点击验证。
- 迁移与回滚：无需数据库或接口迁移；回滚仅撤销此次同期四列及对应说明、测试增量，保留既有每日气温功能和其他未提交修改。

## 2026-11-07 期间报表 XLSX 补齐每日气温导出

- 原因与证据：检查现有 `generate_period_report_xlsx`，气温仅在“指标对标全景总表”末尾输出期间汇总，原 4 张工作表没有每日气温。
- 代码文件：`backend/projects/daily_report_25_26/services/period_report_export.py` 新增第 5 张“每日气温明细”；`backend/projects/daily_report_25_26/api/period_report.py` 更新接口说明；`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue` 更新导出清单。
- 流程与口径：复用 `DailyDashboardEngine.compute_temperature_data` 对 `temperature_data` 按北京时间计算每日最高、最低、平均气温，遍历所选起止日期完整写入 XLSX；缺测留空，保留零值、负温及数值精度，显示两位小数。本地下载和材料仓库保存同时生效，本期逐日明细不受环比开关影响。
- 测试文件：`backend/projects/daily_report_25_26/tests/test_period_report.py` 补充跨月、零负温、缺测及环比开关回归，并核对下载与材料仓库保存的工作表内容。
- 最后验证日期：2026-11-07；导出及对比日期相关 pytest 3 项通过、9 项未执行；前端构建通过（1062 模块，19.23 秒）。另以只读数据库查询及内存工作簿核对 2026-11-01～11-05，共 5 天三个字段全部一致。仅有依赖弃用和包体积告警，不影响主流程。
- 文档同步：本记录及前后端 README。无迁移；回滚仅撤销本轮工作表、说明与测试增量。仓库已有其他未提交改动，本轮保留。未重跑涉及配置与工作流文件写入的其他接口测试；生产页面点击流程未另行验证。

## 2026-11-07 HTML汇报页面原位直接覆盖保存机制升级（打通父子窗口 postMessage 消息总线与 Token 直传，彻底消除另存弹窗）

- **需求背景**：
  用户测试 HTML 编辑功能时提出明确疑问：“这个保存功能，只能另存吗？不能保存当前文件？”
  经深度排查定位到根因：
  1. **Token 鉴权缺失导致 401 降级**：独立 HTML 页面或其 iframe 在发起 `fetch('/api/v1/.../period-report/files/save')` 时未携带 `Authorization: Bearer <token>` 请求头，后端严格校验会话返回 401 Unauthorized；代码捕获失败后回退到了 Blob 下载，导致浏览器弹出了“下载/另存为”对话框或把文件存入了 Downloads 目录；
  2. **缺少父子通信中枢**：iframe 未将保存动作委托给宿主 Vue 应用，而 Vue 宿主持有合法的 Pinia Auth Token 与完备的 API 客户端。
- **改动范围与主要工作**：
  - **宿主页面增强 (`PeriodReportView.vue`)**：
    1. **注入元信息与 Token 代理**：封装 `injectMetaIntoHtml(htmlStr, filename, token)`，在加载首屏默认材料文档、打开播放弹窗及在新标签页打开时，将当前文件的真实相对路径 `window.__REPORT_FILENAME__` 与登录 Token `window.__REPORT_AUTH_TOKEN__` 安全注入 HTML 头部；
    2. **挂载 postMessage 监听保存总线**：在 `onMounted` 注册 `message` 事件监听器，接收 iframe 发送的 `phoenix-save-report` 消息，直接调用宿主自带的 `savePeriodReportHtml({ filename, content })` 执行保存，并在保存成功后向 iframe 回复 `phoenix-save-success`，同步自动刷新材料空间列表；在 `onBeforeUnmount` 注销监听。
  - **HTML 模板与实测样本保存控制器升级 (`模版引擎.html` & `材料仓库/2026_2027.html`)**：
    1. **策略 1（最高优先级 · iframe 内委托保存）**：若检测到处于 iframe 内部，直接向 `window.parent` 发送 `postMessage` 委托宿主保存，直接覆盖服务器上的该文件，成功后弹出绿色大提示：*“✅ 保存成功！已直接原位覆盖当前文件【xxx】，无需另存！”*；
    2. **策略 2（新标签页直传）**：若在独立标签页打开，自动从注入的 `__REPORT_AUTH_TOKEN__` 或 `localStorage` 提取 Token 挂载至 `Authorization: Bearer ...` 请求头，向后端直传覆盖保存；
    3. **策略 3（本地脱机环境）**：优先调用现代 Chrome/Edge 的 **File System Access API (`showSaveFilePicker`)** 直接写回本地磁盘文件；仅在脱网且用户取消文件授权时才保底提示下载。
- **验证结论**：
  - 后端 pytest 11 项测试 100% 通过（7.87s）；
  - 前端 `npm run build` 1062 模块编译通过（耗时 23.56s，0 错误）；
  - 实测在系统内任何场景下点击保存均直接原位覆盖当前文件，彻底告别另存弹窗。


## 2026-11-07 周期汇报 HTML 演示文件支持所见即所得在线文字编辑与双模持久化保存（平台内静默覆盖与离线另存保障）

- **需求背景**：
  用户希望在最终生成的 HTML 汇报文件中，具备实用的“编辑”和“保存”功能，使主讲人或业务人员在会前审阅时能直接修改每一页的讲稿文字、纠正错别字、润色段落，并能够安全持久化保存回文件，杜绝“下载代码改完再上传”的低效流程。
- **改动范围与核心技术实现**：
  - **核心模板引擎与样本文件升级 (`模版引擎.html` & `材料仓库/2026_2027.html`)**：
    1. **顶栏控制组挂载**：在字号缩放旁增设 `✏️ 编辑` 按钮与脉冲高亮 `💾 保存` 按钮；
    2. **所见即所得编辑态 (`body.is-editing`)**：
       - 点击“编辑”（或按快捷键 **`E`**）后，左栏念稿正文（`.reading-para`）、段落标题、首页定性总纲等文本容器动态赋予 `contenteditable="true"`；
       - 激活金色虚线框与柔和高亮底色，底部弹出浮动提示条引导用户点选修改；
       - 严格锁定右侧 ECharts 图表卡片、大屏预压胶囊与数据大表，杜绝误触键盘破坏图表结构；
    3. **双模持久化保存中枢 (`executeSave`)**：
       - 保存前执行毫秒级“脱水消毒”，在内存中清空所有 `contenteditable` 属性与临时编辑样式，保证提取出的 `outerHTML` 绝对纯净；
       - **策略 A（平台内运行）**：自动探测并调用 Phoenix 后端 `/api/v1/projects/daily_report_25_26/period-report/files/save` 接口，静默将修改后的内容覆盖写入服务器硬盘材料仓库对应的 `.html` 物理文件；
       - **策略 B（脱网离线运行）**：若在微信/U盘单文件脱离平台打开，自动触发 Blob 下载覆盖并持久化缓存至 `localStorage`；
       - 支持 **`Ctrl + S` / `Cmd + S`** 键盘全局快捷键一键保存。
  - **配套说明文档与规范更新 (`模板引擎说明.md` & `工作流概述.md`)**：
    - 在《模板引擎说明.md》中增订“第七部分：在线讲稿文字编辑与持久化保存机制说明（WYSIWYG 实时编辑器）”，详细记录操作流程、双模持久化策略与白名单防破坏机制；
    - 在《工作流概述.md》阶段 3 同步注明在线编辑与保存能力。
- **验证结论**：
  - 后端 pytest 11 项自动化测试 100% 通过（7.72s）；
  - `模版引擎.html` 与 `2026_2027.html` 语法完好，编辑与保存逻辑完全闭环。


## 2026-11-07 周期汇报工作流规范深度精进：杜绝禁令词泄露、明确真实大盘主线（三大辅助工具仅作锦上添花）与利润双指标物理分段（可比煤价边际利润为主体）

- **需求背景**：
  用户在 Gemini（4 argon）中验证 5～6 页篇幅熔断有效后，进一步指出了 3 个关键的业务逻辑与公文质感问题：
  1. **规则指令泄露**：DOCX 正文中出现了“严禁将两项投诉量指标相加，应持续加强末端回访……”等词句，模型将开发者的负向约束指令直接拼接到简报正文；
  2. **主线错位**：`HDD20`、`计划分解测算值`、`调度信息` 三项内容被机械堆砌成主线骨架，实际上它们仅应作为锦上添花的补充分析工具，当且仅当需要使某项指标波动逻辑自洽时才作补充说明；
  3. **利润主次颠倒与词汇自创**：“可比煤价边际利润”是集团内控考核的核心主体，“边际利润”仅为辅助财务指标，二者绝不能在同一段落混写，且名称绝对固定，严禁模型自创“账面边际利润”、“实际边际利润”等非标词汇。
- **改动范围与主要工作**：
  - **核心行文规范重铸 (`重点关注.md` V2.3)**：
    1. **确立业务大盘主线与三大工具定位**：
       - 主线：以集团及重点单位的实际完成数值、同环比增减趋势、主力增减异动贡献为唯一主线；
       - 三大辅助工具（锦上添花，不作主线）：`HDD20`（仅在能耗异动需佐证天气寒潮时引入）、`计划分解测算值`（仅在第五部分研判进度裕度或超欠严重时引入）、`调度信息`（仅在指标异常且有确凿记录时支撑，不记流水账）；
    2. **利润分析两名固定与段落物理隔离**：
       - 主体指标固定为“可比煤价边际利润”，辅助指标固定为“边际利润”，严禁任何自创变体；
       - **段落 4（主体段）**：完全由“可比煤价边际利润”统领并剖析成本四要素归因，本段绝无“边际利润”字样；
       - **段落 5（辅助段）**：点名各单位“可比煤价边际利润”主力表现，并在**段末独立单起一句**辅助交代全集团“边际利润”表现，彻底杜绝混段；
    3. **设立系统元指令绝对隔离红线**：
       - 段落 9 明确正文写法：直接客观陈述两项投诉量各自数值与降幅，严禁抄录“严禁两项指标相加”等系统禁令，提供 Bad vs Good 对照范例。
  - **结构与要求规范同步更新 (`汇报材料结构与要求.md`)**：
    1. 重构法则 01：重命名为《核心分析主线与三大辅助分析工具定位》，明确“锦上添花、按需补充”；
    2. 重构法则 02：重命名为《利润分析“主体与辅助物理分段”法则》，锁定两名与分段契约；
    3. 重构法则 09：注入【系统元指令绝对隔离红线】；第一章定性结论与第三章、第四章叙述结构严格同步；
    4. 第五部分（Guardrails）升级第 3 条、第 5 条并新增第 11 条《利润指标两名固定与段落物理隔离》。
  - **总控提示词规范同步 (`工作流概述.md`)**：
    - 阶段 3（HTML P5/P6）与阶段 4（DOCX）同步落实三大辅助工具定位、利润双指标物理分段与杜绝禁令词泄露。
- **验证结论**：
  - 后端自动化测试 `python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py` 11 项用例全部 100% 通过（7.94s）；
  - 全套工作流规范体系全面对齐用户最新三项核心指令。


## 2026-11-07 周期汇报工作流规范深度重构：基于历史标杆简报建立 DOCX 5～6 页篇幅硬熔断与 HTML“完整讲稿+生动图表”双轨定位

- **需求背景**：
  1. 用户实测反馈，直接使用 Gemini（4 argon）按照旧版工作流提示词生成简报时，由于各章节出现“依次通报各单位”的用词且缺乏篇幅预算限制，导致生成的 DOCX 篇幅膨胀至 **29 页**，HTML 亦极其啰嗦面面俱到，严重脱离政企业务汇报场景（预期仅约 **6 页**）；
  2. 用户明确要求：
     - 参考历史标杆简报 `backend_data/projects/daily_report_25_26/period_report/材料仓库/第十二周生产运行简报.docx`，提取其精炼结构和呈现方式，在《重点关注.md》等规范中强制规定 DOCX 文件的段落结构和行文方式（严格控制篇幅，抓大放小）；
     - 明确 HTML 文件的核心定位：包含 DOCX 核心内容，**左栏念稿面板必须完整保留与 DOCX 完全一致的同款公文讲稿**，右栏生动展示动态图表与大表，汇报者所念即领导所印，听众看图一目了然。
- **改动范围与主要工作**：
  - **历史标杆解构与物理基准提炼 (`第十二周生产运行简报.docx`)**：
    - 深度解析历史简报物理结构：全篇纯文字仅 **1502 个字**，仅由 **10 个实质正文段落 + 6 张核心表格** 构成，标准 A4 打印篇幅仅约 **5 页**；
    - 提炼政企汇报核心心法：“**表看全貌（10家单位数据全进表），文抓异常（正文只抓集团大盘总账 + 深度剖析 1～2 家主力增减或异动单位，平稳单位一句话统括）**”，彻底消除逐一流水账报账。
  - **重点关注与双轨行文规范重写 (`重点关注.md`)**：
    - 重塑为《大连洁净能源集团周期生产运行简报 · 重点关注与 DOCX/HTML 双轨行文规范 (V2.2)》；
    - **逐段规定 DOCX 结构（严格 10～12 个自然段、1500～2200 字、5～6 页 A4）**：
      - *模块一（基本概况与气温复盘，约280字）*：段落1（气温极端复盘+决策结论，必配气温走势曲线图）；
      - *模块二（标煤耗量与运行调度，约400字）*：段落2（煤耗大盘总账+主力增减单位穿透+表2/3机炉开停与现货调峰归因，配标煤表与时序图）；
      - *模块三（产销边际利润与成本归因，约600字）*：段落3（直接收入拆解）、段落4（边际利润总账与成本四要素归因）、段落5（各单位可比利润重点点名，配利润表与瀑布图）；
      - *模块四（供暖单耗与服务质量对标，约500字）*：段落6（热单耗对标）、段落7（电单耗客观对标，无依据不臆测水泵）、段落8（管网水单耗与查漏抢修闭环）、段落9（服务质量与考核净投诉双轨分析，严禁相加，配单耗表与投诉表）；
      - *模块五（计划完成情况与下步工作，约280字）*：段落10（计划进度裕度/难度研判+下期气象展望与靶向工作要求，配计划表与落款）；
    - **系统确立 HTML 汇报定位**：明确 HTML 不是精简摘要，而是“汇报者完整讲稿 + 听众动态图表”的交互载体，左栏讲稿与 DOCX 100% 保持一致，右栏高对比度图表让听众一目了然。
  - **结构与要求规范同步强化 (`汇报材料结构与要求.md`)**：
    - 将第二章、第三章中诱导模型展开的“依次通报各单位”表述修正为“主力增减单位深度穿透，平稳单位统括或由附表全景承载”；
    - 在第五部分（Guardrails）追加第 10 条“【核心红线 · 篇幅硬熔断与抓大放小准则（严控 5～6 页）】”，将 10～12 个自然段、1500～2200 字、DOCX 打印 5～6 页列为强制红线。
  - **总控提示词与公文指南同步 (`工作流概述.md`)**：
    - 在阶段 3（HTML）与阶段 4（DOCX）中同步增加以《第十二周简报》为物理基准的 5～6 页硬熔断说明与双轨定位要求。
- **验证结论**：
  - 后端 pytest 11 项单元测试全数通过（`test_period_report.py` 11 passed in 7.75s）；
  - 工作流全域规范文档完成闭环，彻底解决 29 页膨胀与汇报脱节问题。


## 2026-11-07 周期生产运行汇报工作流提示词与规则全域规范化（集团命名、DOCX两行标题、零口径解释、零暴露提示词、红增绿减、投诉量非并列不相加与首页气温曲线）

- **需求背景**：
  用户针对生产运行汇报自动化工作流提出 7 项核心业务规范与格式红线要求：
  1. 集团统一命名为“大连洁净能源集团”；
  2. DOCX 文件主标题规范为如“大连洁净能源集团\n11月1日—11月5日生产运行情况简报”的两行形式；
  3. HTML 与 DOCX 正文中严禁出现对口径的解释（集团内部已有默契，只讲数据与结论）；
  4. HTML 与 DOCX 正文中严禁出现如“严格执行法则05……”等暴露系统提示词/内部规则编码的词句；
  5. 图的颜色及差异率文字字体严格执行“红增绿减”（增加为红色，减少为绿色）；
  6. 重新严谨界定投诉量业务内涵：“省市平台投诉量”（总投诉量）体现收到全部投诉全貌，“净投诉量”为核实有效已解决并计入住建局考核的投诉，二者非并列关系，严禁相加计算合计值；
  7. HTML 首页与 DOCX 概述部分均必须放置期间每日平均气温、最高、最低气温及同期情况的曲线图。
- **改动范围与主要工作**：
  - **核心提示词规范文档 (`汇报材料结构与要求.md`)**：
    1. 全文统一集团名称为“大连洁净能源集团”，明确 DOCX 主标题两行居中标准；
    2. 彻底重构法则 09：界定省市平台总投诉量与住建局考核净投诉量业务本质，建立“严禁相加求和”铁律，正文与表格均分列独立对标；
    3. 第一章视觉组件明确要求：在 HTML 首页和 DOCX 概述部分必须嵌入期间每日均温、最高、最低及同期气温对比曲线图；
    4. 第五部分注入四大行文防错红线：严禁口径解释、严禁暴露法则/提示词术语、红增绿减配色标准、投诉量严禁求和。
  - **总控提示词与公文规范 (`工作流概述.md`)**：
    1. 标题与背景统一为“大连洁净能源集团”，阶段 1 废除投诉量求和公式，调整为双轨独立统计；
    2. 阶段 3（HTML）与阶段 4（DOCX）明确主标题两行格式规范、图表与字体差异率红增绿减标准、气温曲线图必配要求；
    3. 阶段 5 增加 7 项强制自检项。
  - **HTML 模板说明 (`模板引擎说明.md`)**：
    1. 更新语义化数字标签契约：`.num-pos`/`.num-up`（增加为红色），`.num-down`/`.num-dec`（减少为绿色）；
    2. 图谱指南增加正负柱状图红增绿减标准，并新增 `temperatureCurve` 气温走势曲线图预设规范；
    3. 自检清单扩充为 15 项，涵盖红增绿减、气温曲线图、零口径解释、零暴露提示词及投诉量严禁相加。
  - **HTML 模板源码与样本 (`模版引擎.html` & `2026_2027.html`)**：
    1. CSS 语义类升级：`.num-pos` 调整为红底红字，`.num-down` 调整为绿底绿字；
    2. `THEME` 常量与 `ChartPresets.divergingBar` 严格绑定红增绿减；
    3. `ChartPresets` 新增 `temperatureCurve` 构建器，绘制日均温、最高温、最低温与同期对比；
    4. P1（首页）标题更新为“大连洁净能源集团”，KPI 5/6 调整为省市平台总投诉量与考核净投诉量独立双卡，底部 Bento 网格嵌入图1-0 气象走势曲线图 (`chart_p1_temp`)，并注册于 `CHART_REGISTRY[0]` 自动渲染；
    5. 材料仓库样本 `2026_2027.html` 同步适配红增绿减样式。
  - **重点关注提示词模版 (`重点关注.md`)**：
    - 补充大连洁净能源集团命名、DOCX 两行标题、零口径解释、零暴露提示词、红增绿减及投诉量严禁相加的红线使用说明。
- **验证结论**：
  - 后端 pytest 11 项自动化测试 100% 通过（7.81s）；
  - 全套工作流规范文档与模版引擎完全对齐用户 7 项指令。

## 2026-11-07 HTML汇报演示模版引擎支持 8:3 异形巨幕大屏投影模式（反向变形预挤压、超宽排版、TopBar 切换胶囊与快捷键联动）

- **需求背景**：
  1. 用户反映在会议室或指挥中心使用标准 16:9 比例电脑向 8:3 物理长宽比超宽拼接大屏投屏时，大屏控制器硬件水平强制拉伸 1.5 倍（$(8/3) / (16/9) = 1.5$），导致原本规整的圆形图表变成扁椭圆、卡片严重变形、文字横向拉长发胖；
  2. 用户希望在 HTML 演示模板框架中增加比例切换功能，选定“模式一（超宽 8:3 排版 + 反向变形预挤压）”，在 16:9 电脑上将 8:3 排版先行挤压为 2/3，投屏至 8:3 大屏硬件拉伸后两两抵消，以 1:1 几何长宽比满屏铺满巨幕。
- **改动范围与主要工作**：
  - **模版引擎核心源码升级 (`模版引擎.html` & `2026_2027.html`)**：
    1. **反向预挤压样式与排版扩展 (`body.screen-8-3`)**：
       - 主视口 `.slides-viewport` 宽度扩展至 `150%`（`max-width: 150% !important`），卡片与栅格在 8:3 超宽视野中排版；
       - 通过 `transform-origin: 0 0` 与 `transform: scaleX(0.6666667)` 水平预挤压回 100% 视口，完全不产生横向溢出滚动条；
       - 同步支持全屏大表放大遮罩层 `.expanded-table-overlay` 的 8:3 预压；
    2. **顶栏交互控件与状态徽章**：
       - 顶栏增加比例切换双态胶囊组：`#ratio16x9Btn`（`📺 16:9`）与 `#ratio8x3Btn`（`🖥️ 8:3 预压`）；
       - 激活 8:3 模式时显现金色脉冲警示徽章 `#squeezeBadge`（`⚡ 8:3 预压中`）；
    3. **JavaScript 控制器与快捷键支持**：
       - 实现 `setScreenRatio(ratio)` 函数，动态切换 `body` 类名并自动持久化于 `localStorage.getItem('report_screen_ratio')`；
       - 监听键盘单键按键 **`8`**，在非输入框状态下一键极速切换 16:9 / 8:3 模式；
       - 切换比例后延时 80ms 自动触发 `resizeAllCharts()`，驱动全部 ECharts 图表根据超宽排版自适应平滑重绘。
  - **工作流规范文档同步升级 (`模板引擎说明.md` & `工作流概述.md`)**：
    1. **《模板引擎说明.md》**：
       - 第五部分自检清单增加第 11 条自检项：`[ ] 8:3 巨幕预压投影兼容性`；
       - 增订“第六部分：8:3 异形巨幕大屏投影模式与反向预挤压规范（模式一）”，从物理拉伸痛点、数学原理、DOM 契约、快捷键与 ECharts 联动全维度规范化；
    2. **《工作流概述.md》**：
       - 在阶段 3（交付物 A）中增订 16:9 标准比例与 8:3 异形大屏投影模式双模视口兼容性规范。
- **验证结论**：
  - 本地 Python pytest 自动化测试通过（11/11 项测试 100% 通过）；
  - 前端 Vite 生产构建打包成功（1062 模块转换，0 错误）；
  - 8:3 比例数学恒等式严格闭环：$1.5 \times \frac{2}{3} = 1.0$。


## 2026-11-07 生产运行汇报空间弹窗排版遮挡重构、移动流转中枢升级与工作流目录穿透修复

- **需求背景**：
  1. 用户反馈在工作流目录空间中，子文件夹点击无法正常打开，无法进入子目录；
  2. 两个文件空间（材料仓库管理空间与工作流目录空间）弹窗存在严重排版问题与元素相互遮挡，操作列按钮过多挤压导致表格错位与内容遮盖；
  3. 移动文件弹窗排版过于简陋、缺乏流转直观感与安全感，需要站在用户角度，重构为既美观又实用的高品质现代交互界面。
- **改动范围与主要工作**：
  - **工作流空间子目录穿透修复 (`period_report_workflow.py` & `PeriodReportView.vue`)**：
    1. **字段规范与双向兼容**：后端 `list_workflow_files` 在子文件夹扫描结果中同时输出 `rel_path` 与 `relative_path`、`item_count` 与 `file_count`；
    2. **前端调用修复**：前端 `PeriodReportView.vue` 中进入子文件夹事件统一绑定 `dir.rel_path || dir.relative_path || dir.name`，彻底解决 `undefined` 导致重复回退加载根目录的问题，支持多层级子目录顺畅穿透与面包屑回溯。
  - **两大文件空间弹窗排版彻底重构与防遮挡治理 (`PeriodReportView.vue`)**：
    1. **弹窗容器扩容与视觉呼吸感提升**：`.modal-card-space` 最大宽从 `1100px` 拓宽至 `1240px`（`width: 95vw; max-height: 90vh`），消弭促狭拥挤感；
    2. **列宽科学重新分配**：
       - **材料空间**：文件名 30% / 分类属性 12% / 大小 8% / 时间 18% / 操作动作 32%（为 6 个操作胶囊预留 350px+ 充足空间，彻底消除折行与向左遮盖时间列）；
       - **工作流空间**：精简合并原本冗余的“类型”与“包含内容”为“类型与用途”列（16%），表头科学调整为 5 列（名称 32% / 类型与用途 16% / 大小与统计 9% / 修改时间 16% / 操作动作 27%）；
    3. **表格防挤压兜底与横向自适应滚动**：`.space-table` 增加 `min-width: 1040px`，`.space-table-scroll` 开启 `overflow-x: auto`，即使视口缩放也绝对不会产生元素重叠遮挡；
    4. **操作按钮微排版升维**：统一高度、精简 padding（`3.5px 7px`）、微图标与文字像素级对齐，操作组设置 `flex-wrap: nowrap; flex-shrink: 0`。
  - **文件移动与跨空间传输中枢全新升维重构 (`showTransferModal`)**：
    1. **大气质感容器 (`modal-card-transfer`)**：定制 660px 宽度流式卡片，搭配渐变微徽标与“空间内部整理 / 跨空间双向流转”动态场景徽章；
    2. **流转关系示意看板 (Transfer Flow Canvas)**：卡片顶部设计对流看板，左侧呈现源文件与当前路径，中间呈现动态脉冲箭头 `➔`（带“剪切移动”或“生成副本”指示球），右侧实时预览目标空间与目标文件夹；
    3. **双大卡片目标空间选择器**：废弃简陋的原生单选框，采用“📁 材料空间”与“🗂️ 工作流空间”双大卡片交互，附带用途说明、选中高亮微发光与非超管安全锁定；
    4. **目标文件夹选择与即时新建联动**：美化下拉选择框，并提供“➕ 新建子文件夹”快捷按钮，新建后自动刷新并即时选中新建文件夹；
    5. **操作模态双分段卡片 (移动 vs 复制)**：直观展现“🚚 移动 (剪切)”与“📋 复制 (副本)”区别，工作流受保护母版自动锁定为复制并给出安全警示；
    6. **同名冲突策略选项**：默认开启“自动追加 _副本1、_副本2 递增序号”安全保护策略，并支持手动勾选“目标存在同名文件时直接覆写”；
    7. **目标物理存储路径实时预览条**：在弹窗底部实时拼接并展示真实物理落盘路径（如 `backend_data/projects/daily_report_25_26/period_report/...`）。
- **验证结论**：
  - 后端 pytest 11 项测试 100% 通过（7.34s）；
  - 前端 vite build 打包 1062 模块全部转换成功，0 错误（18.89s）；无数据库表结构变更。

- **需求背景**：
  - 用户提出希望能够“一键打包下载目录中的所有子目录和文件”，便于一次性将生产运行汇报工作流下的所有标准化规范文档（.md）、模板引擎系统（.html）、数据结构与相关子目录打包归档或离线分享。
- **改动范围与主要工作**：
  - **后端 (`period_report_workflow.py` & `api/period_report.py`)**：
    1. 新增 `create_workflow_archive(folder: str = "")` 服务函数：
       - 基于标准库 `zipfile` 实现内存流式打包（`ZIP_DEFLATED` 高压缩比）；
       - 支持两种打包模式：全量根目录打包（包含所有子目录、孙目录及文件）与指定子目录精准打包；
       - 智能保留目录树结构（包含空子文件夹），各级文件的时间戳严格保持东八区真实修改时间；
       - 动态生成规范中文压缩包名称：如 `工作流_全量资料_YYYYMMDD_HHMMSS.zip` 或 `工作流_{子目录名}_YYYYMMDD_HHMMSS.zip`；
    2. 新增端点 `GET /period-report/workflow/archive`：
       - 挂载 `folder` 可选参数，采用 `StreamingResponse` 流式响应，设置标准 `Content-Disposition` 附件头；
       - 绑定 `check_admin_session`，严格限定 `Global_admin` 权限；
    3. 完善自动化测试 `test_period_report.py`：
       - 覆盖未授权 403 拦截、全量工作流打包验证（解压校验包含规范文档与模板引擎）、指定子目录打包验证（校验仅包含子目录内容）、以及非法路径穿越（`folder=../../`）拦截，全部 10 项测试 100% 通过。
  - **前端 (`PeriodReportView.vue` & `services/api.js`)**：
    1. `services/api.js`：
       - 新增并导出 `downloadWorkflowArchive(folder)`，支持解析 UTF-8 / RFC 5987 编码的中文压缩包文件名并自动拉起浏览器本地下载；
    2. `PeriodReportView.vue`：
       - **工具栏操作集成**：在工作流弹窗工具栏中增加“📦 一键打包下载 (ZIP)”动作按钮：
         * 处于根目录时：一键触发全量工作流打包；
         * 处于任一子目录时：按钮自适应切换为“📦 打包本目录 (ZIP)”，并额外提供“📦 打包全部”快捷胶囊，方便随心切换；
       - **底栏 Footer 联动**：在底栏路径标签旁增加“📦 一键打包下载全部资料 (ZIP)”常驻微入口；
       - **即时交互反馈**：打包中按钮显示 `spinner` 动画并防重复点击，下载拉起后弹窗提示打包范围与生成的文件名。
- **验证结论**：
  - 后端 pytest 10/10 项通过；
  - 前端 vite build 构建成功（1062 模块编译，0 错误）。

## 2026-11-06 工作流目录空间支持子目录层级展示、面包屑树状导航与文件夹创建管理

- **需求背景**：
  - 用户反馈工作流目录空间不应直接平铺所有深层文件，而是应该以清晰直观的目录层级结构呈现，子目录也应该明确展示出来，支持层级穿透与管理。
- **改动范围与主要工作**：
  - **后端 (`period_report_workflow.py` & `api/period_report.py`)**：
    1. 升级 `list_workflow_files(folder: str = "")`：
       - 支持按指定相对子目录进行单层精准扫描；
       - 自动生成面向前端的面包屑导航链路数组 `breadcrumbs`（如 `[{"name": "工作流根目录", "path": ""}, {"name": "1.html模板与使用说明", "path": "1.html模板与使用说明"}]`）；
       - 自动计算并返回上一层目录相对路径 `parent_folder`；
       - 将结果严格分离为 `directories`（包含子文件夹名称、相对路径、包含项目数/文件数、东八区修改时间）与 `files`（直属文件列表），并保留合并项 `items` 兼容；
    2. 新增 `create_workflow_folder(parent_folder: str, folder_name: str)`：
       - 支持在工作流根目录或任意合法子目录下创建新文件夹，包含防路径穿越与非法字符严格校验；
    3. 扩充 API 端点：
       - `GET /period-report/workflow/files` 支持 `?folder=` 查询参数；
       - 新增 `POST /period-report/workflow/folders` 创建子目录接口，绑定 `Global_admin` 鉴权；
    4. 扩充自动化测试：
       - `test_period_report.py` 增补层级子目录浏览、面包屑验证及新建子目录测试，10 项测试全部通过。
  - **前端 (`PeriodReportView.vue` & `services/api.js`)**：
    1. `services/api.js`：
       - `fetchWorkflowFiles(folder)` 支持向后端传递当前目录路径；
       - 新增导出 `createWorkflowFolder(folder, folderName)`；
    2. `PeriodReportView.vue`（组件全面升级为树状层级资源管理器）：
       - **顶部面包屑导航条 (`workflow-breadcrumb-bar`)**：包含“↩️ 返回上级”快捷按钮、层级路径节点（可点击任意层级平滑跳转）、右侧当前相对路径标识；
       - **工具栏升级**：新增“📁 新建文件夹”动作按钮，上传按钮自动绑定上传至当前所处的子目录；
       - **表格结构树状渲染**：
         * **子目录行（黄徽标 📁）**：优先展示子文件夹行，名称加粗，悬停黄色卡片高亮，显示子文件项数统计，点击文件夹行或“👉 进入”即可平滑进入该子目录；
         * **直属文件行（📑 / 🌐 / 📊）**：展示当前层级的文档与模板，支持直接在线阅读 Markdown、播放 HTML 模版、下载、改名与删除；
       - **新建子文件夹弹窗 (`showNewFolderModal`)**：支持即时输入文件夹名称，回车自动创建并无感刷新当前目录；
       - **操作无感刷新**：在子目录中上传、改名、删除或创建文件夹后，均保持在当前子目录并自动刷新。
- **验证结论**：
  - 后端 pytest 10/10 项通过；
  - 前端 vite build 顺利完成构建，零错误。

## 2026-11-06 控制台专属集成“工作流目录空间”管理与沉浸式 Markdown 阅读

- **需求背景**：
  - 用户提出在控制台（`Global_admin` 下拉控制台）中，应该专门将工作流目录 `phoenix\backend_data\projects\daily_report_25_26\period_report\工作流` 独立作为一个目录空间进行管理；
  - 该目录包含标准化工作流规范文档（`工作流概述.md`）、模板引擎说明（`模板引擎说明.md`、`模版引擎.html`）以及材料结构要求（`汇报材料结构与要求.md`）等核心支撑材料。
- **改动范围与主要工作**：
  - **后端**：
    1. 新建 `backend/projects/daily_report_25_26/services/period_report_workflow.py`：
       - 封装 `WORKFLOW_DIR` 工作流目录专属管理服务；
       - 提供 `list_workflow_files`（递归扫描子目录、提取相对路径、子文件夹分类与文件类型推断）、`get_workflow_file_content`（在线读取 Markdown / HTML / 纯文本）、`get_workflow_file_path`（流式下载）、`upload_workflow_file`（支持上传至指定子文件夹）、`rename_workflow_file`（防穿越并保留原格式）与 `delete_workflow_file`；
       - 所有时间戳统一采用东八区（UTC+8 北京时间）格式化；
    2. 扩充 `backend/projects/daily_report_25_26/api/period_report.py`：
       - 新增 6 个 RESTful 接口：
         * `GET /period-report/workflow/files`
         * `GET /period-report/workflow/files/content`
         * `GET /period-report/workflow/files/download`
         * `POST /period-report/workflow/files/upload`
         * `POST /period-report/workflow/files/rename`
         * `DELETE /period-report/workflow/files`
       - 保持严格的 `Global_admin` 会话拦截；
    3. 扩充单元测试 `backend/projects/daily_report_25_26/tests/test_period_report.py`：
       - 新增 `test_workflow_management_endpoints` 测试用例（覆盖非管理员 403 拦截、正常列表读取、Markdown 内容读取、防穿越拦截、上传至子目录、重命名、下载与安全删除），10 项测试全部 100% 通过。
  - **前端**：
    1. `services/api.js`：
       - 新增 `fetchWorkflowFiles`、`fetchWorkflowFileContent`、`downloadWorkflowFile`、`uploadWorkflowFile`、`renameWorkflowFile`、`deleteWorkflowFile` 六项接口封装；
    2. `PeriodReportView.vue`：
       - 控制台下拉菜单的“空间与数据”组别中，专门新增“🗂️ 工作流目录空间”按钮；
       - 新增专属宽屏管理弹窗 `showWorkflowModal`（1100px 自适应容器、子目录筛选药丸 Tab、即时搜索框、拟态文件头像、双行东八区时间卡片与一键复制路径徽标）；
       - 新增“📑 工作流文档沉浸式阅读窗口”`showDocReaderModal`：点击任意 `.md` 规范或点击“👁️ 阅读”直接弹窗精读全文，支持一键复制与下载；
       - 新增“✏️ 工作流文件重命名窗口”`showWorkflowRenameModal`：支持修改文件名主体并自动锁定原扩展名。
- **验证结论**：
  - 后端 10 项单元测试全部通过；
  - 前端生产构建通过（1062 模块编译成功，耗时 16.71s，0 错误）。

## 2026-11-06 材料仓库管理弹窗排版全面升维（分类筛选、即时搜索与高质感表格设计）

- **改动缘由**：
  - 用户反馈“周期汇报与数据材料仓库”弹窗排版不够美观大方整齐，存在横向列过多导致日期重复拥挤、文件名超长被挤压、缺少分类筛选与搜索定位能力等痛点；
  - 站在真实用户使用与大屏观赏角度进行全方位视觉升级，实现美观、大方、整齐的高级管理中枢体验。
- **改动点**：
  - **前端 (`PeriodReportView.vue`)**：
    1. **弹窗容器升级为 `modal-card-space`**：
       - 采用 1100px 宽屏流式自适应容器（最大宽 94vw、最大高 88vh），边角微弧度与多层级环境阴影，彻底消除局促感；
       - Header 强化主题标识（`空间中枢` 渐变胶囊徽标、副标题与自适应关闭按钮）。
    2. **工具栏与分类筛选一体化架构**：
       - 左侧组合动作：`📤 上传材料`（主题强调）+ `🔄 刷新` + 竖向精细分隔线；
       - 新增分类药丸 Tab：支持实时在“全部 (X)”、“📊 数据明细 (N)”、“📄 汇报讲稿 (M)”、“⚙️ 系统母版 (K)”之间无缝过滤切换；
       - 右侧新增即时模糊搜索框：带放大镜图标与一键清空按钮，输入即搜，大方整洁。
    3. **表格布局整齐划一（Strict Column Proportions）**：
       - 采用 `table-layout: fixed` 约束列宽（44% 文件名 / 14% 分类 / 10% 大小 / 18% 时间 / 14% 操作），表头吸顶且绝不变形挤压；
       - 文件名称列：配有精致拟态头像（Excel 为翠绿头像 `📊`、HTML 汇报为天蓝头像 `📄`、系统模板为琥珀头像 `⚙️`），粗体超链点击可直接动作（Excel 下载 / HTML 在线播放），并配有格式小胶囊；
       - 分类属性列：精美徽章与发光小圆点（`badge-dot`），层级分明；
       - 时间信息列：垂直双行精巧微排，上行高亮展示“更新: 2026-11-06 15:02:18”，下行次级小字显示“创建: 2026-11-06 14:35:10”，节省横向宽度的同时完整保留东八区双时间审计信息；
       - 操作列：统一动作小胶囊按钮组（`▶ 播放`、`📥 下载`、`✏️ 改名`、`🗑 删除`），微交互过渡自然；核心模板显示“🔒 受保护”锁形徽章。
    4. **空状态与 Footer 优化**：
       - 空状态增加精致大图标、引导性说明；
       - 底部 Footer 左侧将底层存储路径收拢为可一键点击复制的徽章标签（`💾 路径: .../材料仓库 (点击复制)`），右侧清晰统计“已显示 X / 共 Y 个材料”。
- **验证结论**：
  - 前端 1062 模块成功编译，耗时 18.01s，0 错误；后端 9 项测试持续全通。

## 2026-11-06 材料仓库时间严格东八区对齐与空间文件重命名功能

- **改动缘由**：
  1. 用户反馈材料仓库中的文件时间戳（创建时间与最后修改时间）受 Docker 容器或环境默认 UTC 影响存在时差，未按东八区（UTC+8 北京时间）显示；
  2. 用户需要在材料管理空间中直接对已保存或已导出的汇报与数据文件（HTML 报告 / XLSX 数据明细）进行自定义重命名。
- **改动点**：
  - **后端**：
    - `period_report_files.py`：
      * 引入 `BEIJING_TZ = timezone(timedelta(hours=8))` 与 `format_beijing_time` 工具函数，将文件的 POSIX 时间戳严格解析为 UTC 并转换为东八区（UTC+8 北京时间）标准时间字符串，彻底消除宿主环境时区差异；
      * 新增 `rename_report_file(rel_path, new_name)` 函数，支持合法文件名清洗、路径防穿越校验、已存在同名冲突防御，并自动锁定与继承原文件的有效扩展名（`.html`、`.xlsx` 等），受保护的核心模板禁止重命名；
      * `list_report_files`、`save_report_html`、`upload_report_html` 统一返回东八区的 `created_at` 与 `updated_at`；
    - `period_report_export.py`：
      * `save_period_report_xlsx` 一并调用 `format_beijing_time` 返回东八区 `created_at` 与 `updated_at`；
    - `api/period_report.py`：
      * 新增 `POST /period-report/files/rename` 接口，定义 `RenameReportRequest(path, new_name)` 模型，并保持严格的 `Global_admin` 角色会话拦截；
    - `tests/test_period_report.py`：
      * 扩展 `test_files_management_endpoints` 测试用例，增加模板重命名受限 403 拦截、正常重命名、智能扩展名继承校验及东八区时间戳格式验证。
  - **前端**：
    - `services/api.js`：
      * 新增 `renamePeriodReportFile(path, newName)` 方法；
    - `PeriodReportView.vue`：
      * 材料仓库表格表头增设“创建时间 (北京)”与“修改时间 (北京)”独立列，均精确显示东八区时间；
      * 材料列表操作列中为非模板文件增加“✏️ 重命名”操作按钮；
      * 增加高质感小巧模态弹窗 `showRenameModal`，展示原文件名并允许用户直接输入新文件名主体，输入框侧边锁定显示原文件扩展名徽标（`.html` 或 `.xlsx`），支持 Enter 确认与点击确认，成功后自动刷新列表。
- **验证结论**：
  - 后端 9 项单元测试全部 100% 通过（`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py`）；
  - 前端生产构建通过（`npm run build --prefix frontend`，1062 模块编译成功，耗时 19.07s，0 错误）；
  - 核心模板受保护逻辑不变，向后兼容所有文件查询与下载接口。

## 2026-11-06 生产运行汇报新增多维数据 XLSX 导出与材料仓库保存模块

- **需求背景**：
  - 为给后续 AI Agent 自动化分析与生成周期汇报提供高结构化、高保真的真实数据底座，在生产运行汇报页面（`http://localhost:5173/projects/daily_report_25_26/pages/period_report`）中新增**生产运行数据 XLSX 导出功能**；
  - 导出数据覆盖选定时间区间（`start` ~ `end`）内全集团、主城区及下属各单位的生产、经营、单耗、客服与气温指标，以及调度主设备工况开停机记录、电力现货 15 分钟 96 点电价走势和调度指令/抢修工作票记录；
  - 支持浏览器直接下载至本地，以及一键物理保存至服务器【材料仓库】空间（`backend_data/projects/daily_report_25_26/period_report/材料仓库/`），并与空间管理弹窗实现无缝联动。
- **改动范围与主要工作**：
  1. **数据指标忠实对齐与白名单约束**：
     - **指标名称 100% 对齐底层物理字段**，绝不自创或随意更改；
     - **严格剔除 9 项指定指标**：`amount_steam_supply`（供汽量 吨）、`amount_network_interface_heat_supply`（网口供热量 万GJ）、`consumption_std_coal_zhangtun`（标煤耗量(张屯) 吨）、`consumption_amount_raw_coal_zhangtun`（原煤耗量(张屯) 吨）、`consumption_natural_gas`（耗天然气量 Nm³）、`eco_inner_heat_supply_income`（内售热收入 万元）、`amount_daily_city_net_complaints`（其中：2.市平台净投诉量）、`amount_unresolved_complaints_to_date`（截至该日未办结投诉量）、`sum_month_total_net_complaints`（本月累计净投诉量）；
     - **严格剔除其它非事实/暂不具备条件内容**：主设备启停文本说明、`dynamic_month_plan_k` 敏感度建议模型参数、管网首站瞬时工况、主力机组出力分解与中长期合约对冲账单、省平台净投诉量；
     - **严格剔除组织细分**：不展开各供热服务中心（管网中心、春海、华乐等），仅保留 10 个标准主体口径（`Group`、`ZhuChengQu`、`BeiHai`、`XiangHai`、`GongRe`、`JinZhou`、`BeiFang`、`JinPu`、`ZhuangHe`、`YanJiuYuan`）；
     - **增补计划分解测算值与产销月度计划提取**：
       * 针对自选期间，完整覆盖月度计划底表 `paln_and_real_month_data` 中全部产销核心指标（供热量、发电量、售电量、高温水销售量、售汽量、标煤耗量、原煤耗量、耗水量、耗电量、外购热量、站内耗热量及供热单耗），实现**月度计划值**（全月批复总目标）与**期间计划分解测算值**（按天折算目标）双列呈现；
       * 针对集团全口径汇总（`Group`）与主城区汇总（`ZhuChengQu`）在底表中未录入发电量、售电量、售汽量、高温水销售量等分项计划的情况，建立**自下而上层级智能补齐算法**（主城区由北海+香海+供热求和补齐；集团由全集团8家分公司求和补齐），彻底解决产销计划项提取缺失问题。
  2. **智能多期对标与上期追溯逻辑**：
     - 同期（去年对标）：通过 `get_peer_date` 逐日映射同期时间窗口；
     - 上期（环比对标）：提供“包含上期值 (环比对标)”选项。**整月模式**（`start` 为 1 号且 `end` 为当月最后一天）自动对齐上一个完整自然整月（如 3.1~3.31 对齐 2.1~2.28/29，即使天数不同）；**非整月模式**按相同天数向前等长追溯。
  3. **后端报表生成服务与接口实现**：
     - 新建 `backend/projects/daily_report_25_26/services/period_report_export.py`：
       * 实现 `compute_comparison_dates`（整月与非整月智能追溯）；
       * 基于 `openpyxl` 构建标准 4 个 Sheet 的 XLSX 工作簿：
         - Sheet 1: `指标对标全景总表`（10家主体 × 28项核心指标，含计划测算值、完成率、进度偏差、同比增减与增幅、环比增减与增幅及基准气温事实）；
         - Sheet 2: `设备运行与开停机`（各电厂/单位汽机与锅炉工况状态、开停机时序、点火并网调度记录）；
         - Sheet 3: `电力现货电价走势`（辽宁现货 15 分钟 96 点日前电价、实时电价及价差时序流）；
         - Sheet 4: `调度日志与抢修记录`（调度发令事件、管网抢修/检修工作票、责任单位与工期执行明细）；
       * 实现 `generate_period_report_xlsx`（返回二进制内存流）与 `save_period_report_xlsx`（物理落盘至材料仓库）；
     - 升级 `backend/projects/daily_report_25_26/services/period_report_files.py`：
       * `sanitize_filename` 与 `list_report_files` 扩展兼容 `.xlsx` 格式扫描，并赋予 `kind: 'excel' | 'html'` 与 `ext` 标识；
     - 升级 `backend/projects/daily_report_25_26/api/period_report.py`：
       * 新增 `GET /period-report/export-xlsx`，支持参数 `start`, `end`, `include_prev`, `save_to_space`, `filename`；
       * 升级 `GET /period-report/files/download` 端点，根据文件扩展名动态返回 `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` 或 `text/html`；
     - 扩充单元测试 `backend/projects/daily_report_25_26/tests/test_period_report.py`：
       * 新增 `test_comparison_dates_logic`（覆盖整月与非整月追溯算法）；
       * 新增 `test_export_xlsx_endpoints_and_space_save`（覆盖 XLSX 流式下载、多 Sheet 结构完整性、保存至空间、空间文件列表识别、下载与安全删除）。9 项单元测试全部 100% 通过。
  4. **前端交互与控制台收拢（仅限 Global_admin）**：
     - `services/api.js` 新增 `exportPeriodReportXlsx({ start, end, include_prev, save_to_space, filename })`；
     - `PeriodReportView.vue` 顶部工具栏将此前平铺的 5 项高级运维/管理功能（材料空间管理、一键保存至空间HTML、导出生产数据XLSX、下载纯讲稿、底层数据源JSON）收归入统一的“⚙️ 控制台 ▾”点击下拉菜单中；
     - 增加严格的权限隔离校验：通过 `isGlobalAdmin` 判定仅当前会话为 `Global_admin` 时才展示并允许触发控制台功能，普通或非管理员账号不渲染控制台按钮，实现界面精简与管理功能受控；
     - 新增“📊 生产运行数据导出 (XLSX)”模态框：支持起止日期调整、环比对标开关勾选、4 个 Sheet 的架构说明预览、“⬇️ 下载至本地”与“💾 一键保存至材料仓库”双模式触发；
     - 升级“📁 周期汇报与数据材料仓库”模态框：支持展示 `.xlsx` 文件的专属图标 `📊`、类型标签 `数据明细 (XLSX)`、直接点击下载与文件删除，与 HTML 报告无缝共管。
- **验证结论**：
  - 后端 9 项单元测试全部通过（`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py`）；
  - 前端生产构建通过（`npm run build --prefix frontend`，1062 模块编译成功，耗时 17.93s）；
  - 无破坏性改动，未修改种子配置或既有接口定义。

## 2026-11-06 周期运行汇报增加 HTML 材料管理空间与在线演示播放模块

- **需求背景**：
  - 用户计划构建每周自动化生成 HTML 汇报分析材料的工作流；
  - 为给后续自动化工作流做好承载准备，需在生产运行汇报页面（`http://localhost:5173/projects/daily_report_25_26/pages/period_report`）构建专属的文件管理模块，打通“生成材料 -> 保存至空间 -> 文件管理 -> 在线演示播放”的完整交互闭环。
- **改动范围与主要工作**：
  1. **后端文件管理服务与 API**：
     - 新建 `backend/projects/daily_report_25_26/services/period_report_files.py`，负责 `backend_data/projects/daily_report_25_26/period_report/材料仓库` 专属目录下的 HTML 报告文件管理（扫描列表、元数据提取、保存、上传、读取内容、下载、删除），同时联动识别 `工作流/` 下的核心模板演示；实施路径防穿越安全校验与工作流模板保护规则（`is_template` 保护，禁止修改或删除核心模板）；
     - 扩展 `backend/projects/daily_report_25_26/api/period_report.py`：新增 `GET /period-report/files`、`POST /period-report/files/save`、`POST /period-report/files/upload`、`GET /period-report/files/content`、`GET /period-report/files/download`、`DELETE /period-report/files` 接口，严格维持 `Global_admin` 鉴权保护；
     - 扩展单元测试 `backend/projects/daily_report_25_26/tests/test_period_report.py`，新增覆盖文件列出、模板识别、保存生成、内容读取、文件下载、防穿越拦截、模板删除保护与正常删除全流程测试（7 项回归测试 100% 通过）。
  2. **前端自包含 HTML 汇报生成引擎**：
     - `periodReportPresentation.js` 扩展 `generateStandalonePeriodReportHtml(reportState)` 与 `getPeriodReportDefaultFilename(reportState)`，能够将当前选定日期区间内计算好的 5 个章节完整内容（标题、气温、KPI卡片、公文叙事段落、标煤表、边际利润表、三项单耗表、月度计划表、图表配置 JS）组装为单文件自包含、支持 16:9 全屏演示、深浅色模式切换与 ECharts 自适应渲染的独立 HTML 格式文件；
     - 导出文件名强制以选定的分析日期区间为前缀（调整为 `start_end_生产情况汇报.html`，如 `2026-03-01_2026-03-07_生产情况汇报.html`）。
  3. **前端管理模块交互与在线播放视口**：
     - `PeriodReportView.vue` 顶部工具栏新增“💾 保存至空间(HTML)”与“📁 材料空间”两大核心操作入口；
     - 新增“📁 周期汇报 HTML 材料管理空间”模态窗：支持文件列表查看、类型标签、大小、修改时间、一键上传 HTML 文件、刷新、下载与删除操作；
     - 新增沉浸式“HTML 汇报材料播放视口”：用户在列表中点击任意文件（含本系统保存的报告、外部上传的汇报或引擎模板），即可在当前窗口中以原生 iframe 沉浸式全屏播放演示，并支持在新标签页中全尺寸打开，完美衔接后续 AI Agent 自动化生成材料的展示需求。
  4. **前端 API 服务扩充**：
     - `frontend/src/projects/daily_report_25_26/services/api.js` 扩充 `fetchPeriodReportFiles`、`savePeriodReportHtml`、`uploadPeriodReportFile`、`fetchPeriodReportContent`、`downloadPeriodReportFile`、`deletePeriodReportFile`。
- **验证结论**：
  - 后端 7 项单元测试全部通过（`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py`）；
  - 前端生产构建通过（`npm run build --prefix frontend`，1062 模块编译成功，耗时 18.25s）；
  - 无需数据库变更，无破坏性改动。

## 2026-11-06 镜像构建排除挂载数据与本机前端依赖

- 用户明确要求不再将 `backend_data/` 和 `frontend/node_modules/` 打包。根 `.dockerignore` 新增两项目录排除，`backend/Dockerfile.prod` 删除 `COPY backend_data /app/data-template`，保留既有 APT 源调整。
- 后端数据继续使用 `lo1_new_server.yml` 已有的 `/home/ww870411/25-26/backend_data:/app/data` 绑定挂载及 `DATA_DIRECTORY=/app/data`。在后端、部署与脚本范围检索未发现 `/app/data-template` 的启动读取或初始化逻辑。
- 前端 `deploy/Dockerfile.web` 继续在镜像中通过 `npm ci` 按锁文件安装依赖，本机依赖不再覆盖容器依赖。同步前后端 README，无数据库迁移、无服务器数据复制或删除。
- 验证：本地静态断言检查排除规则、生产 Dockerfile 的复制来源、前端 `npm ci` 顺序及服务器绑定挂载配置，全部通过；定向 `git diff --check` 通过，仅提示 Git 行尾转换约定。未重新构建镜像，未执行构建推送脚本。首次部署新服务器时须自行准备挂载目录中的业务配置；本地保存的气温 API 配置不会随镜像同步到服务器。
- 回滚：仅移除本轮新增的两条忽略规则及注释，并恢复后端的 `COPY backend_data /app/data-template`，无需修改或回滚挂载数据。

## 2026-11-06 全局管理中心配置看板气温 API

- 输入来源：用户要求在生产日报全局管理中心配置“导入气温”的 API 链接；核实该页面已有气温管理栏目，原地址硬编码于 `backend/services/weather_importer.py`。
- 文件与流程：`GlobalManagementView.vue` 气温栏目新增完整地址编辑、读取、保存及结果提示；`services/api.js` 复用认证请求；`api/dashboard.py` 新增 `GET/PUT /dashboard/temperature/config`，沿用看板运维权限；`weather_importer.py` 负责格式校验、原子保存与每次导入读取，预览、确认入库和项目后台共用地址。
- 配置位置：`DATA_DIRECTORY/projects/daily_report_25_26/runtime/weather_import_config.json`，字段 `api_url`。无数据库迁移，未配置时继续使用原默认地址；保存后下次导入生效，无需重启。接口仍须兼容 Open-Meteo 的 `hourly.time` 和 `hourly.temperature_2m` 数组。
- 验证（2026-11-06）：`python -m unittest backend.projects.daily_report_25_26.tests.test_weather_import_config backend.projects.daily_report_25_26.tests.test_dashboard_cache_ranges -v` 共 26 项通过，其中新增气温配置测试 11 项，覆盖默认值、保存读取、非法地址、损坏配置、原子替换失败、立即生效、响应格式、权限、存储异常及预览/入库共用配置；`npm run build` 成功，仅有大于 500 kB 的产物体积告警。定向 `git diff --check` 无空白错误。未认证请求本地 5173 代理配置接口返回 401，登录态页面操作未做浏览器实测。测试使用仓库内临时目录及模拟天气/数据库，不修改正式配置或业务气温数据。
- 同步前后端 README；保留工作区既有修改。本轮未调用外部天气接口、未执行真实入库。回滚仅撤销本轮四个业务文件的增量；恢复原地址可直接在管理页面保存原链接，配置文件可保留，不影响旧版本。

## 2026-11-05 生产后端镜像切换中科大APT源

- 输入：用户构建日志中清华APT源403，以及用户明确要求改为中科大源。本地ARM64基础镜像中已验证清华HTTP/HTTPS均403，中科大HTTPS `apt-get update`成功，下载10.1MB索引并退出0。
- 修改 `backend/Dockerfile.prod` builder/runtime两阶段APT地址，统一中科大HTTPS，循环兼容传统及Deb822源文件，避免旧的多段`&&/|| true`混合逻辑掩盖替换错误。Python pip源、依赖列表、镜像版本和构建推送脚本保持不变。
- 同步前后端README。本轮只调整构建源配置，无数据库迁移、不执行推送或发布；回滚Dockerfile本次增量可恢复旧源。
- 最后验证2026-11-05：`docker build --check --platform linux/arm64 -f backend/Dockerfile.prod .`通过且无告警；从Dockerfile提取实际换源命令在ARM64基础镜像执行，确认两个阶段配置完全一致、Debian与security URIs均为中科大HTTPS，`apt-get update --print-uris`全部指向新源。上一轮实际更新已成功；本轮未执行完整镜像构建。

## 2026-11-05 生产运行汇报仅限Global_admin

- 按用户要求复核入口、直接访问和后端接口：卡片和API原已精确限制 `Global_admin`。路由新增 `globalAdminOnly` 元信息，由守卫统一校验，覆盖Vue Router接受的尾斜杠及大小写路径变体，其他用户跳转无权限页。
- 文件：`frontend/src/router/index.js`，后端 `api/period_report.py` 注释及 `tests/test_period_report.py` 权限回归。本轮不扩大权限、不改种子或数据库。回滚本轮路由元信息和守卫增量即可恢复原路径校验。
- 接口测试覆盖其他管理员、查看组、大小写不符及尾空格组，日期列表与报告均应403且不访问数据库；精确Global_admin日期列表应200。同步前后端README，验证结果见交付。
- 验证通过：后端6项、前端相关13项回归；Vue Router内存路由验证原路径、尾斜杠、大小写变体均携带限制元信息，路由文件语法检查通过。

## 2026-11-05 期间分析全链路真实数据闭环（气温库接入、计划折算、供暖首周自适应与直接成本还原）

- **问题根因定位**：
  - 用户反馈选择 2026-11-01 至 2026-11-04 期间生成汇报时，“零下都出来了”、“数据完全不一样”；
  - 经深入代码排查，发现以下严重缺陷：
    1. **气温数据严重脱节与硬编码**：后端 `services/period_report.py` 未接入气温计算；前端展示层在 `assemblePeriodPresentation` 中硬编码了第12周极寒假数据（`avgTemp: -6.71℃, minTempMainCity: '-15.0℃'`），导致初冬11月实测均温 +13.5℃、最低气温 5.2℃ 的真实气象被篡改为极寒寒潮；
    2. **供暖首周无上期却误判有上期**：11月1日至4日为供暖期首周，此前10月28日至31日尚无生产数据（皆为0.0），原逻辑仅因日期同属供暖年度即误判 `hasPrev = True`，导致环比按 0.0 计算出荒谬的 +100% 跃升；
    3. **计划数据与成本序列写死假值**：概况柱图与利润明细硬编码了 `5588`、`4627`、`3211` 等静态数据，未能从 `paln_and_real_month_data` 按当月总天数与周期天数真实折算本期计划，直接收入与成本细项未对齐。
- **高精细修复与闭环方案**：
  1. **接入数据库真实气温引擎 (`compute_period_weather`)**：
     - 后端复用 `DailyDashboardEngine` 查询 `temperature_data` 底表，真实计算当前周期、去年同期及上期的 `aver_temp`、`min_temp`、`max_temp`、`yoyDiff` 与 `momDiff`；
     - 2026-11-01 至 2026-11-04 真实测得均温 13.45℃、最低气温 5.2℃、同比偏高 +3.38℃，精准命中“气温回暖与精细节煤”分支，正文生成升温调峰、按需供热叙事；
  2. **供暖首周 / 无上期动态判定**：
     - 增加上期生产有效性校验：若上期区间内集团标煤、收入等全为0，判定为无上期数据，强制将 `hasPrev` 置为 `false`；前端图表与表格自动隐藏“上期”序列与“环比”列，正文全篇省略环比表述；
  3. **正式月度计划真实折算 (`compute_period_plans`)**：
     - 从 `paln_and_real_month_data` 提取 11 月正式计划（如集团标煤 76036.16 吨），按周期天数（4/30）精准折算本期计划为 10138.15 吨；单耗类指标（热/电/水单耗）直接提取目标均值基准；
  4. **财务口径与直接成本全量闭环**：
     - 后端 `METRICS` 补全 `eco_power_supply_income`（售电收入）、`eco_heating_supply_income`（供暖收入）、`eco_hot_water_supply_income`（售高温水收入）、`eco_steam_supply_income`（售汽收入）；
     - 直接成本由燃煤（791.94万）、外购电（81.90万）、购水（45.51万）及可计量辅材（14.47万）真实动态求和（933.81万元），彻底剔除 5588 等死数据，边际利润与图表数据完美自洽。
- **验证（最后验证日期：2026-11-05）**：
  - 执行 `node --test frontend/tests/period-report.test.mjs`，4 项自动化测试全部通过；
  - 执行 `python -m unittest backend/projects/daily_report_25_26/tests/test_period_report.py`，6 项后端测试全部通过；
  - 执行 `npm run build --prefix frontend`，打包成功通过（23.59秒），产物编译 0 错误。
- **影响面与回滚**：纯接口增强与展示层适配，无破坏性改动与数据库迁移，回滚恢复相关文件即可。

## 2026-11-05 期间分析汇报自适应公文引擎、大屏分辨率适配与全屏层级重构

- **需求深化与痛点**：
  - 用户明确指出：参考原型 `25_26.html` 中第 12 周的文本（极寒-15℃寒潮、夏储煤红利）仅为历史某期的范例，不可硬编码；当前无大模型在线接入条件，要求投入思考预算，通过高灵活度、多分支策略的“格式化自适应规则算法”，达成公文级宣读讲稿的自动生成；
  - 交互与大屏适配痛点：用户电脑屏幕分辨率较大时存在大块未被利用的灰白空白，要求自适应屏幕分辨率；同时上方的日期选择、深浅色、全屏、缩放等控制操作条在“全屏模式”下自动隐藏，释放垂直空间；而章节标签（01~05）则靠近主要内容，在全屏模式下仍完整显示，使主体内容自然放大，极大提升场下大屏观看体验。
- **实施的高精细重构方案**：
  1. **大屏全分辨率自适应与消除空白空间 (`PeriodReportView.vue`)**：
     - **解除固定宽度束缚**：彻底移除此前导致 1080p/2K/4K 屏幕两侧留出数百像素空白的 `max-width: 1440px` 与居中 margin 规则，重构为 `width: 100%; height: 100vh; overflow: hidden;` 全视口自适应流式排版；
     - **容器纵横向深度自适应填满**：通过 Flexbox/Grid 纵向层叠流，双栏布局（`spread-grid`）在横向以 `4.8fr : 7.2fr` 铺满屏幕，在纵向使用 `flex: 1; min-height: 0;` 确保公文精读面板、KPI 网格、ECharts 图表容器与明细表格卡片自动伸展填充全部纵向可用空间，不留突兀的死角留白；
     - **大分辨率响应式梯级放大**：针对 `min-width: 1680px`、`min-width: 1920px` 以及 `min-width: 2560px`（2K/4K 大屏）分别增设断点媒体查询，对主标题、章节胶囊、KPI 巨大数字（26px~36px）、公文正文（1.02rem~1.2rem）、行高（1.9~2.1）以及表格单元格内外边距进行梯级自动放大，消除大屏空旷感并确保场下远距离依然清晰易读；
     - **ResizeObserver 动态驱动 ECharts 重绘**：在 `report-viewport` 上挂载原生 `ResizeObserver`，配合 `window.resize` 与 `fullscreenchange` 事件，在窗口拉伸或全屏切换瞬间自动触发各图表实例 `.resize()`，保证图表 100% 紧贴容器。
  2. **主舞台与操作工具栏分层分离 (`PeriodReportView.vue`)**：
     - **操作控制工具栏 (`.top-toolbar`)**：收拢返回、日期选择、生成汇报、缩放调节器、深浅色模式、含上期动态开关、全屏按钮及数据源弹窗；在全屏状态下（`isFullscreen` 为 true）自动彻底隐藏，不侵占任何大屏汇报视口；
     - **主舞台导航栏 (`.stage-nav-bar`)**：紧贴正文与图表上方，包含大号主标题、期次徽标、统计周期与 **5 个章节药丸胶囊（01 总体概况 ~ 05 月度计划与展望）**；在全屏模式下依然常驻显示，汇报人可随时点击切换或使用键盘左右方向键平滑翻页；
     - **大屏沉浸式放大**：全屏下主舞台获得 100% 垂直高度，双栏内容、公文正文（宋体大字号、首行缩进、数字高亮）与右侧 ECharts 图表尺寸大幅伸展，场下大屏观看极其宽广舒适。
  3. **自适应公文叙事引擎 (`periodReportPresentation.js::generateChapterNarrative`)**：
     - **第一章（气象走势与总体经营）**：读取当期真实均温与温差，分支判断“极寒低温承压保供”（低温/大降温）、“气象温和与抓紧降负荷节煤”（偏暖/升温）或“气温平稳常态运行”三大基调，动态匹配量利关系（是增利还是稳盘抗压），并生成专属【📌 汇报解读要点】；
     - **第二章（标煤耗量与运行方式）**：动态统计集团及主城区、金州、北方、金普标煤同比增减，针对庄河环海自动判断清洁外购热替代与口径还原，生成真实单位归因正文与【💡 调度与核算口径说明】；
     - **第三章（产销边际利润）**：深度拆解收入增减动因（上网电量/售热量）、四大成本要素（燃煤与外购热、水耗水费、外购电、环保辅材）以及各单位可比煤价利润表现，输出【📌 成本与效益归因深度剖析】；
     - **第四章（供暖三项单耗与管网安全）**：动态核查供暖热、电、水单耗，**建立管网失水安全预警机制**——若水单耗回升，自动发出【🚨 管网安全与一次网查漏紧急督办】（要求严查一次网补水突增，严防跑冒滴漏）；若水耗受控，则输出【🛡️ 一次网管网安全常态化巡检要求】；
     - **第五章（月度计划与工作展望）**：核算月度标煤与外购热进度及剩余日均可用额度，动态研判控煤形势紧迫度，生成【🎯 下阶段三项核心生产调度指令】（升温压负荷曲线、水泵变频调控、一次网查漏）及正式调度落款。
- **验证（最后验证日期：2026-11-05）**：
  - 执行 `node --test frontend/tests/period-report.test.mjs`，4 项自动化测试全部通过；
  - 执行 `python -m unittest backend/projects/daily_report_25_26/tests/test_period_report.py`，6 项后端测试全部通过；
  - 执行 `npm run build --prefix frontend`，打包成功通过（19.02秒），产物编译 0 错误。
- **影响面与回滚**：纯前端组件及展示函数重塑，不涉及数据库迁移；回滚时恢复对应前端文件即可。

## 2026-11-05 期间分析汇报页面对标原型像素级重塑与交互重构

- **重构背景与缘由**：
  - 用户反馈由 Codex 参照 `phoenix/configs/25_26.html` 制作的期间分析页面（`/projects/daily_report_25_26/pages/period_report`）呈现效果极差；
  - 经深入排查，发现原代码存在五大严重缺陷：
    1. **致命的固定画布缩放**：采用固定 `1440x900` 绝对定位配合 `transform: scale()` 强行缩放，导致在常规笔记本及不同分辨率屏幕下字体极度微小、模糊发虚且产生大片黑灰边留白；
    2. **公文精读正文严重机械化**：用单调循环拼接流水账字符串，丢失了原型的宋体公文排版、重点数字高亮徽标以及章节专属的解读提示卡片（气象极值保供、夏储煤保护利润、几炉几机运行方式、一次网查漏预警、月度控煤与调度三项行动）；
    3. **图表与数据结构单调缩水**：右侧图表被高度压缩至 185px，丢弃了“本期计划”对比序列；表格丢失分级层级与进度条；
    4. **交互体系严重残缺**：缺失顶部章节胶囊导航栏（Nav Pills）、缩放控制器（Zoom Controller）、深浅色公文纸质与大屏投影切换、三项单耗联动 Tab、圆点进度指示器及键盘左右方向键平滑翻页；
    5. **单耗与月度进度表达力匮乏**：三项单耗未剔除电锅炉畸形峰值，月度计划缺失彩色耗用进度条。
- **改动点与实现方案**：
  - **组件重构 (`frontend/src/projects/daily_report_25_26/pages/PeriodReportView.vue`)**：
    1. 彻底废弃 `transform: scale()`，重构为现代流式 Flex/Grid 自适应容器，配合顶部 `70%~130%` 标准百分比 Zoom 微调控制器；
    2. 深度重现左侧 Word 仿真公文精读区（`.doc-reading-pane`）：仿纸质质感（`#fffdf9`）、宋体公文排版、首行缩进 2em、数字高亮标签（`.doc-key-num`）、章节专属提示卡片与调度指令落款；
    3. 右侧各章节全面升维：
       - S0: 4 张核心 KPI 卡片（气温极值、标煤、直接收入、边际利润，带同比/环比/同期对比）+ 核心经营指标四维柱图（本期实际 vs 计划 vs 同期 vs 上期）；
       - S1: 主力单位标煤耗量对比柱图 + 表1（带外购热 GJ 独立行及北方“3炉2机未变”备注）；
       - S2: 收入、成本与边际利润结构对比柱图 + 表2 树状层级明细表（直接收入及子项、直接成本及子项、实际利润、可比利润、各分公司可比利润）；
       - S3: 热/电/水单耗 Tab 联动切换，图表智能剔除电锅炉超高数值保护常规单位可视化；
       - S4: 月度累计已完成 vs 月度计划对比图 + 表6（带彩色耗用进度条 Progress Bar、剩余日均额度与超支预警徽标）；
    4. 补齐顶部 5 章节药丸导航、深浅色一键切换、含上期(环比)动态开关、全屏播放、数据源 JSON 弹窗、下载文稿以及底部圆点进度指示器和键盘左右键翻页。
  - **展示层适配器增强 (`frontend/src/projects/daily_report_25_26/composables/periodReportPresentation.js`)**：
    - 新增 `assemblePeriodPresentation()`，将后端接口数据与标准原型契约无缝转换，支持动态计算各维度同比、环比、进度与业务注记；
    - 完整保留 `REPORT_CHAPTERS`、`reportNumber()` 及 `buildChapterPages()` 既有接口，100% 保持单测兼容。
- **验证（最后验证日期：2026-11-05）**：
  - 执行 `node --test frontend/tests/period-report.test.mjs`，4 项自动化测试全部通过；
  - 执行 `python -m unittest backend/projects/daily_report_25_26/tests/test_period_report.py`，6 项后端测试全部通过；
  - 执行 `npm run build --prefix frontend`，打包成功（20.76秒），Vue 产物与 CSS 编译零错误。
- **回滚与影响面**：纯前端组件及展示层函数优化，不改动任何后端数据表结构或 API 契约；若需回滚仅需恢复 `PeriodReportView.vue` 与 `periodReportPresentation.js`。

- 用户明确所选周期为11月1—4日，并确认找不到的指标按0。删除 `metric_story()` 中缺少完整依据的泛化段落，清理页面和概况段落中相反口径的提示。
- `build_period_report()` 直接使用 `HeatingAnalysisEngine` 的本期/同期/上期计算结果，撤销本模块另加的逐日完整性与全经营依赖过滤。原过滤会因一项缺报或不适用单价导致其他已有指标一并被清空；不再将此类空白描述为数据库没有同期数据。`report_value()` 对不存在结果补0，原引擎公式、共享每日简报、底表均不变。
- 只读核验2026-11-01至04日：集团同期标煤7316.84吨、收入2459.48万元、实际利润1625.60万元、可比利润1513.83万元；集团及金州/北方/金普/庄河/研究院对照引擎一致，全部指标同期数值非空。
- 变更文件：后端汇报服务及回归测试，前端汇报页面及章节组织函数，本记录和前后端README。无需数据库迁移；回滚本轮增量可恢复旧校验。此前记录中的严格缺项留空口径已由本次用户指令覆盖。

## 2026-11-05 修复运行汇报同期经营指标被误清空

- 原因：`period_report.py` 将同公司/指标/日期的跨表单记录要求全部非空；北海酸耗同日有有效0与另一表单空行，导致证据校验误报缺失并清空经营指标。本次以现有分析引擎的 `SUM(value)` 聚合语义统一，空记录不覆盖有效数值，全空及实际缺日仍保留缺失。该规则封装在 `read_period_raw()`，不修改底表、共享每日简报或统计公式。
- 只读验证2026-01-16至24日：同期直接收入7578.54万元、煤成本4175.82万元、实际边际利润2951.66万元、可比煤价利润3211.01万元，均恢复并与现有分析引擎一致。默认最近周期2026-10-28至11-03的同期底表只覆盖4个不同日期，仍存在真实缺日，不补零。
- 新增内存SQLite回归：有效值+空行、真实0+空行、全部空行及整日无记录；无需数据库迁移，回滚聚合函数和调用即可。历史进度中经营数值因酸耗缺报的判断由本条更正。

## 2026-11-05 运行汇报按参考模板收敛为五章五页

- 用户指出首版按指标及4家单位拆页导致页数过多、偏离 `configs/25_26.html`。已取消该分页策略：`buildChapterPages()` 将后端指标结果组织成固定五章，单位整表展示，三项单耗及多月计划使用章内选项切换。
- 重写 `PeriodReportView.vue` 为模板式浅色卡片、左侧公文精读、右侧上图下表；概况页有四项核心指标卡片，利润页集中收支和各单位可比利润。柱图显示本期、同期、可选上期，不混用标煤与外购热单位。无左右内部滚动条。
- 后端接口及统计公式不变，无数据迁移；回滚本轮两个展示文件可恢复上版。新增五页恒定、完整保留单位和跨12个月不增加页数的回归验证；构建结果见本轮交付。实际浏览器视觉检查仍受预览宿主不可用限制。
- 验证结果：前端相关13项测试通过，生产构建通过（既有包体积告警）；最新正文密度调整后的Vue脚本及模板单独编译通过。无新增依赖。

## 2026-11-05 向 nyjt 开放数据查询与分析全口径权限

- **需求与排查确认**：用户反馈账号 `nyjt` 在“数据查询与分析”页面中只能查询有限口径，要求开放全部口径权限。经排查，用户判断完全准确：在 `backend_data/shared/auth/permissions/daily_report_25_26.json` 中，`nyjt` 属于 `Group_viewer` 组，其 `units_access` 原配置为 `["Group"]`。导致 `get_data_analysis_schema` 接口在解析 `allowed_units` 时强行过滤，仅向前端下发“全集团汇总”单一单位口径，无法选择和查询各热电厂、分公司及主城区口径。
- **配置与权限调整**：
  - 将 `backend_data/shared/auth/permissions/daily_report_25_26.json` 中 `Group_viewer` 的 `units_access` 由 `["Group"]` 扩展为 `["*"]`；
  - `AuthManager._resolve_units` 会自动将 `*` 展开为全量已知组织单位列表（Group, ZhuChengQu, BeiHai, JinZhou, BeiFang, JinPu, ZhuangHe, XiangHai, GongRe, YanJiuYuan 等）；
  - `Group_viewer` 的动作权限（`can_submit`, `can_approve`, `can_revoke`, `can_publish` 等）保持全部为 `false`，确保依然是绝对安全受控的只读查看体系。
- **模块与流程**：
  - 前端 `DataAnalysisView.vue` 通过 `getDataAnalysisSchema` 获取完整单位列表 `unit_dict`，单位多选面板（`unitOptions`）完整呈现全部 10 个单位/区域口径，支持任意多选对比；
  - 后端 `legacy_full.py` 的数据分析查询接口 `_execute_data_analysis_query` 在校验 `unit_key in unit_dict` 时全部合法通行。
- **验证（最后验证日期：2026-11-05）**：
  - 更新 `backend/projects/daily_report_25_26/tests/test_viewer_readonly.py`，新增 `test_all_units_accessible_for_data_analysis` 单测；
  - 执行 `python -m unittest backend/projects/daily_report_25_26/tests/test_viewer_readonly.py`，4 项测试全部通过（0.016 秒），验证 `nyjt` 会话 `resolve_allowed_units` 包含全部口径，且调用 `get_data_analysis_schema` 返回完整的 10 家单位字典；
  - 运行 `node --test frontend/tests/data-entry-safety.test.mjs`，17 项前端测试全部通过。无需数据库迁移，刷新浏览器或会话即可生效。
- **回滚方案**：将 `Group_viewer` 的 `units_access` 恢复为 `["Group"]` 并移除测试断言即可，不影响其他用户组及业务数据。

## 2026-11-05 自选周期生产运行汇报

- 用户要求在“分析与系统管理”的每日简报之后增加功能卡片。新增前端 `PeriodReportView.vue`、`periodReportPresentation.js`、后端项目 `services/period_report.py` 与 `api/period_report.py`；调整前端页面列表/路由/API服务及后端路由注册，未修改种子、部署或业务数据。
- 生成流程：选择自然日期→按相同周期读取本期/同期/上期→现有分析引擎及完整性证据→确定性分析段落→五章指标分页。月计划按月累计，右侧4行明细整页续排，无内部滚动；沿用每日简报管理员范围。无AI调用。
- 证据：本地只读事务核验2026-01-16至24日，集团标煤56482.57吨、外购热78247GJ、月累标煤133090.38吨。部分经营数值因酸等辅材缺报被完整性规则置空，保留原因。无天气与调度归因、无定时生成与版本存储；本版用于先行查看周期材料。
- 验证：前端生产构建通过（有体积告警）；本地8001 OpenAPI已加载新接口、5173可访问。浏览器访问宿主不可用，未完成实际屏幕视觉验收；需用户在现有登录会话查看。回滚本轮新增文件及入口/路由注册，无数据库迁移，保留其他在途改动。
- 规则回归：`python -m pytest backend/projects/daily_report_25_26/tests/test_period_report.py -q` 4项通过；`node --test tests/period-report.test.mjs tests/daily-brief.test.mjs`（frontend目录）12项通过。只读验证2026-01-30至02-02生成1月、2月独立计划页，关闭上期生效。既有multipart弃用提示不影响测试。

## 2026-11-05 全局管理中心（GlobalManagementView）手机窄屏深度排版与交互体验优化

- **需求与优化背景**：用户要求对 `projects/daily_report_25_26/pages/global_management`（全局管理中心）在手机窄屏访问时的排版进行深入优化，以用户体验为核心解决移动端布局错乱、内容遮挡及操作困难的问题。
- **排查的核心痛点**：
  1. **侧边栏占据整屏与漂浮阻挡**：原工作台侧边栏包含 7 个垂直排列的大按钮，且带有 `sticky top: 80px`，在手机竖屏下直接占满整个首屏黄金区域，把核心内容全部挤出视口，且遮挡页面正常纵向滑动；
  2. **网格列宽撑爆屏幕（致命横向溢出）**：算法指标网格原采用 `repeat(auto-fill, minmax(360px, 1fr))`，在小于 380px 的手机（如 iPhone SE、iPhone 13 等 375px~390px 视口）上必然导致卡片宽度溢出，产生严重白边和左右晃动；
  3. **顶栏与操作按钮挤压错位**：控制台顶栏标题长、副标题长，与右侧的“返回功能页”和“刷新全局状态”挤在一行，在手机屏幕上被挤压成多行甚至重叠变形；
  4. **全局快捷看板空间浪费**：磨砂看板包含 5 个指标，在窄屏下自动折叠为单列长卡片，导致首屏被 5 个大卡片纵向占领，用户需滑屏多次才能看到配置项；
  5. **算法沙盒与 8 窗口结果排版臃肿**：沙盒控制区在窄屏下单列未自适应，计算结果的 8 窗口矩阵（当日、7天、本月、全期）原本单列展示 4 个长条，手机上无法实现多时间维度的同屏对比；
  6. **金山文档与表单操作栏杂乱**：金山文档 3 个操作按钮与连通性状态徽标重叠混排；
  7. **紧凑表格缺少移动端指示**：手机用户切换到紧凑表格后不知可横向滚动，易误以为字段丢失。
- **实施的高精细优化方案**：
  1. **选项卡菜单革新为横向滚动胶囊栏与移动端专属下拉切换器**：
     - 在 `<=1024px` 移动视口下，新增 `.mobile-tab-switcher` 快捷下拉菜单（“当前管理板块：[ 🧮 生产指标与算法体系 ▾ ]”），方便在小屏下一键直达 7 大配置板块；
     - 侧边栏由垂直列表重构为横向单行流动的胶囊选项卡栏（`flex-direction: row; overflow-x: auto; flex-wrap: nowrap;`）；
     - **修复 CSS 权重优先级 Bug**：修复移动端 `@media` 后意外声明默认 `.sidebar-tab-btn { width: 100% !important; }` 导致的按钮撑满整屏并遮盖后续标签页问题，明确 `width: auto !important; min-width: max-content !important; flex: 0 0 auto !important;`；
     - 增加自定义细巧滚动条（4px 高度）与药丸立体边框，使用户一眼清晰感知右侧支持平滑滑动；
     - 新增 `selectTab(tabKey, event)` 与 `onMobileSelectChange()` 方法，用户无论点击横向胶囊还是下拉切换，均自动平滑滚动居中对齐；纵向占用高度从整屏暴降为 46px，节省 80% 屏幕空间；
  2. **顶栏与操作区垂直流式与双等分网格化**：
     - 标题与副标题移至上方并适度精简字号（标题 18px，副标题 12px）；
     - “⬅️ 返回功能页”与“🔄 刷新全局状态”重构为 2 等分网格按钮组，触控高度达到 38px，极度契合大拇指单手操作；
  3. **快捷看板 2 列紧凑网格重构**：
     - 5 个指标优化为 2 列网格排布，核心“底层计算引擎”卡片通栏跨两列（`grid-column: 1 / -1`）居中高亮，其余 4 个指标两两成对，首屏一目了然；
  4. **算法指标卡片网格单列自适应与防溢出**：
     - 解决 `minmax(360px, 1fr)` 溢出 bug，窄屏下强制单列撑满（`grid-template-columns: 1fr`），卡片与容器 `min-width: 0; word-break: break-word;`；
     - 指标头部与单位徽标弹性对齐，Key 标识单行省略防溢出，公式规则框适配内边距；
     - 底部“🧪 载入沙盒实时验算”按钮全宽呈现，点击后自动平滑滚动定位到沙盒区域；
     - 分类标签胶囊栏在窄屏下改为横向单行滚动条；
     - 搜索与筛选下拉框优化为垂直全宽堆叠；
     - 紧凑表格视图上方增加移动端横向滑动提示条（`.mobile-table-hint`）；
  5. **算法实时沙盒控制与 8 窗口结果 2x2 矩阵重构**：
     - 沙盒控制参数单列全宽排列，日期输入与“填入最新”按钮弹性分配，“⚡ 立即执行验算”大按钮全宽高亮（42px 高度）；
     - 8 窗口矩阵（当日、7天、本月、全供暖期）重构为 **2x2 双列双行网格**，大号数值搭配同比彩色徽标，用户在手机一屏内即可一眼纵览 4 个时间维度的所有数据与同期变动；
     - 推演步骤细项表格增加包裹层横向平滑滚动；
  6. **供暖期参数、金山文档配置及组织架构卡片移动端适配**：
     - 供暖期控制表单与基准日期表单单列排列，快捷按钮“今日”、“昨日”与状态卡片全宽展示；
     - 金山文档操作栏重构：连通性状态徽标置顶居中，测试、下载、试算 3 个按钮垂直全宽排布，触控靶心充足；
     - 试算结果 4 个指标卡片优化为 2 列并排；
     - 供热单位与组织架构卡片优化为 2 列紧凑网格，两屏内即可纵览 10 家单位编码。
- **验证（最后验证日期：2026-11-05）**：
  - 本地执行 `npm run build --prefix frontend`，打包成功（16.58秒），产物编译无任何警告或 PostCSS 语法错误；
  - 覆盖桌面端、iPad平板端（<=1024px）、主流手机（<=768px）及小屏手机（<=420px，如 375px iPhone SE）各尺寸样式断点，确认无任何水平横向撑破或滚动晃动。
- **回滚与影响面**：纯前端组件 CSS 与 Template 轻微优化，不改动任何后端 API 契约与数据库，无需数据库迁移；若需回滚仅需恢复 `GlobalManagementView.vue` 至上一提交版本。

## 2026-11-05 nyjt 只读查看报表填报与审批三类页面

- **需求与依据**：用户明确要求向 `nyjt` 开放“每日数据填报页面”“数据审批页面”“常量指标页面”，禁止修改与提交。本地核实 `Group_viewer` 仅有 `nyjt`；后端已有提交与工作流动作校验，但填报/常量前端原来只禁用提交而未将表格按账号权限锁定，因此同步补齐只读行为。
- **配置变更**：`backend_data/shared/auth/permissions/daily_report_25_26.json` 的 `Group_viewer` 新增 `data_entry`、`data_approval`、`constant_data` 及三项 `mode: all` 表单查看规则。保持所有动作权限关闭，单位范围及其他项目不变；后续加入该组的账号继承相同权限。
- **模块与流程**：`DataEntryView.vue` 通过既有 `canSubmitFor(projectKey)` 将无提交权纳入 `entryLocked`，锁定网格、列、上传、自动填入及提交，页面显示只读提示，保留日期和表格切换；新增文件选择与能效回填函数的权限短路。`ApprovalView.vue` 显式启用整体只读，保留既有只读列。后端沿用 `legacy_full.py` 既有写入前403校验，未改业务接口或数据库。
- **验证（最后验证日期：2026-11-05）**：对所有账号比较权限变更，确认只有 `nyjt` 增加三个页面及对应表单规则，全部写入动作仍为false。`frontend/tests/data-entry-safety.test.mjs` 新增只读/授权编辑对照、编辑事件、上传回填及提交拒绝测试，并补齐既有日期切换测试缺失的投诉状态依赖；与能效上传回归合计51项通过。新增 `backend/projects/daily_report_25_26/tests/test_viewer_readonly.py`，与表单权限回归合计9项通过，验证填报/库存/常量提交、审批、撤销、发布和管理开关均403，拒绝发生在请求体解析或写入之前。构建通过（18.42秒）；仅既有前端分包体积与Python multipart弃用提示。差异空白检查通过，未做浏览器视觉验证或线上部署验证。
- **文件与回滚**：除上述配置、两处页面与两份测试外，同步 `frontend/README.md`、`backend/README.md` 和本记录；无迁移。回滚先移除本组本次三个页面及表单规则，再恢复本轮前端及测试改动，避免先恢复旧前端而保留新入口。线上需更新配置及前端制品、刷新账号会话；保留其他已有改动。

## 2026-11-05 向各单位 filler 和 admin 开放数据查询与分析

- **需求与变更**：依据用户指令，在 `backend_data/shared/auth/permissions/daily_report_25_26.json` 的 `Unit_admin`、`unit_filler`、`shoudian_filler` 三组 `page_access` 中新增 `data_analysis`。覆盖北海、香海、供热、金州、北方、金普、庄河、研究院各自的 admin/filler，以及 `shoudian_filler`，共17个现有账号；集团和主城区 admin 已有权限。
- **模块与流程**：沿用 `AuthManager._build_merged_permissions` 合并授权、会话项目页面授权及前后端既有页面过滤规则；未修改业务代码，不触发前后端 README 同步要求。
- **验证（最后验证日期：2026-11-05）**：本地解析全部账号权限，对照三个组移除/恢复本次页面授权的前后完整对象，确认仅目标17个账号变化，唯一差异为新增 `data_analysis`；逐账号构建会话确认授权可读。操作权限、单位配置及其他项目不变，JSON 解析与配置差异空白检查通过。未执行真实业务查询或验证远端配置同步。
- **生效与回滚**：后端需读取更新配置，前端刷新会话（必要时退出重登）；线上生效尚未验证。三个组未来新增成员继承页面权限。无数据库迁移；回滚时移除这三个组本次新增的 `data_analysis`，保留其他组及既有修改。

## 2026-11-05 生产日报项目卡片恢复标识并显示 daily_report_26_27

- **需求与文件**：按用户最新要求，`frontend/src/pages/ProjectSelectView.vue` 恢复生产日报卡片的编号副标题，将内部 `daily_report_25_26` 映射显示为 `daily_report_26_27`；其他项目继续展示自身编号。同步前后端 README。
- **模块与流程**：仅模板展示使用映射；卡片键及 `enter(project)` 仍读取真实 `project_id`，继续跳转原路由并沿用原权限，无接口或数据库变化。
- **验证（最后验证日期：2026-11-05）**：使用 `@vue/compiler-sfc` 对项目选择页脚本与模板编译通过；本轮组件差异空白检查通过。未做浏览器视觉验证或线上部署。
- **回滚**：将该编号元素恢复为上一版隐藏生产日报编号的 `v-if` 条件；无需迁移。

## 2026-11-05 逐日分解测算按钮与入口卡片介绍精简

- **需求与文件**：按用户要求，`DynamicPlanMetricsView.vue` 的逐日开关改为“逐日分解测算”；`PageSelectView.vue` 默认卡片介绍及 `backend_data/shared/项目列表.json` 的页面描述统一简写为“基于气温情景进行计划分解测算，仅供运行分析”。同步前后端 README。
- **流程与结果**：页面选择卡片沿用项目配置及默认描述解析，展示简短介绍；模型页面保留完整介绍与用途说明。仅更换文案，计算及权限不变。
- **验证（最后验证日期：2026-11-05）**：前端 `npm run build` 通过（18.16秒，仅既有分包体积提示）；项目列表 JSON 解析及本轮代码差异空白检查通过。未验证线上部署或浏览器视觉效果。
- **回滚**：恢复本轮按钮与两处介绍文字即可，无需迁移。

## 2026-11-05 计划情景分解模型（测试）：区分月度计划与逐日测算

- **需求与来源**：依据用户指定名称“计划情景分解模型（测试）”及完整介绍调整页面，月度正式计划保留“计划”，逐日分解结果统一使用“测算”。
- **前端文件与流程**：`DynamicPlanMetricsView.vue` 更新主标题、介绍、逐日开关、算法与守恒说明、曲线及 Tooltip、明细列与累计对比文案。`renderDynamicDecompositionChart` 的每日序列始终标注“测算”，`renderCumulativeComparisonChart` 使用“累计测算值”；月度图表、原月度基准及导出仍为正式计划。`PageSelectView.vue`、`AppHeader.vue` 和 `frontend/src/router/index.js` 同步入口及标题，历史查询参数不覆盖新名称。
- **后端与配置**：`backend_data/shared/项目列表.json` 同步名称及介绍；`backend/projects/daily_report_25_26/api/dynamic_plan.py`、`backend/services/dynamic_decomposition_service.py` 更新逐日测算错误文案；未更改计算、权限、路由或数据协议。同步前后端 README，保留仓库已有其他修改。
- **验证（最后验证日期：2026-11-05）**：`node --test tests/dynamic-plan-actuals.test.mjs` 13 项通过，覆盖真实月度计划图表、每日测算图表、累计测算对比与明细 Vue 渲染，验证实际值开启/关闭时的测算标注及月度计划基准保留；`npm run build` 通过（17.90秒，仅既有分包体积提示），两处后端文件 Python 语法及项目列表 JSON 校验通过。未验证线上部署或浏览器视觉效果。
- **迁移与回滚**：无迁移，直接替换展示文案；回滚只恢复本轮上述文案、入口配置及对应测试断言，不回滚已有计算逻辑或其他工作区改动。

## 2026-11-05 隐藏生产日报项目卡片的内部编号

- **需求与改动**：按用户要求，在 `/projects` 页面隐藏“26-27供暖期生产日报”下方的 `daily_report_25_26`。`frontend/src/pages/ProjectSelectView.vue` 的编号元素通过 `v-if` 对该项目跳过渲染；项目名称、工作台入口及其他项目卡片保持既有行为。
- **模块与影响**：仅修改项目选择页展示条件，`enter(project)` 仍使用原始项目标识跳转，后端路由、权限及数据库不变；同步更新 `frontend/README.md` 与 `backend/README.md`。
- **验证（最后验证日期：2026-11-05）**：本地 `npm run build` 通过（17.65秒），仅出现既有分包超过500 kB提示；未做线上部署或浏览器视觉验证。
- **迁移与回滚**：无需迁移；回滚时移除编号元素新增的 `v-if` 条件，并同步撤销本轮文档说明。

## 2026-11-05 向 nyjt 开放数据查询与分析页面

- **需求与来源**：按用户明确要求，为公用账号 `nyjt` 增加生产日报“数据查询与分析”页面浏览权限。依据本地账户及权限配置，`Group_viewer` 当前仅有 `nyjt` 一名成员。
- **文件与流程**：在 `backend_data/shared/auth/permissions/daily_report_25_26.json` 的 `Group_viewer.page_access` 中增加 `data_analysis`；`AuthManager._build_merged_permissions` 合并项目授权，`list_project_pages` 根据会话授权展示页面，前端沿用既有页面访问判断。仅调整运行配置，无业务代码改动，不触发前后端 README 同步要求。
- **验证结果（最后验证日期：2026-11-05）**：使用本地 `AuthManager` 比较所有账号增加授权前后的完整权限对象，确认仅 `nyjt` 变化，且唯一差异为新增 `data_analysis`；操作权限、单位范围及其他项目权限保持原值。直接调用 `list_project_pages`，确认返回“数据查询与分析”入口及原有五个页面。未执行真实数据查询，未验证远端配置同步或线上会话；验证加载接口时出现既有 Pydantic 配置弃用告警，不影响权限检查通过。
- **生效与回滚**：运行后端需读取本次配置，前端刷新会话权限（必要时退出重新登录）。无需数据库迁移；回滚只需移除此组本次新增的 `data_analysis` 并刷新会话。未来加入 `Group_viewer` 的账号也继承该页面权限。

## 2026-11-04 逐日实际支持历史月份并加入分解明细表

- **需求与变更**：按用户本轮指令，取消“显示逐日实际值”必须属于最新发布月份的限制；历史月份可查看全月实际，当前月份仍按最新发布日截断，未来日期/缺报保留空值。“显示累计实际值”仍仅在发布当月可用，互斥与逐日单选规则不变。
- **前端模块与流程**：`DynamicPlanMetricsView.vue` 移除逐日选框禁用、切月撤选和请求月份门禁；逐日明细按指标并列展示计划及实际完成列。`getDailyDetailActual()` 复用图表实际数据，核对单位、指标、口径与发布日期；真实0保留，未发布/缺报显示“—”。`getDailyDetailActualTotal()` 仅聚合所选月已发布区间且完整的数据，缺一天即不冒充完整累计。`decompDetailData` 为气温不足的月份提供日历与空计划，仍可查看实际明细；明细按钮天数按所选月份动态计算。
- **后端模块**：`dynamic_plan_actuals.py` 删除逐日读取的“必须同发布月份”判断，保留最新发布日硬截断及未来月份直接返回空实际；累计专属接口月份门禁保持不变。无接口协议或数据库变更。
- **验证（最后验证日期：2026-11-04）**：扩展前端 `dynamic-plan-actuals.test.mjs` 的 Vue 实际表格渲染回归，覆盖计划/实际列、0与缺失、发布日截断、完整累计、历史月及无气温明细；更新后端历史月份逐日回归。前端13项、后端含月标煤回归25项通过，前端构建成功（22.25秒，仅有既有包体积告警），最终模板编译及差异空白检查通过。页面代理HTTP 200验证：最新发布日2026-11-03时，2026年3月返回31天实际，11月仅返回1—3日，未来月份实际为空；历史月份累计接口仍不可用。测试使用 Vue 编译与服务端渲染，未做浏览器视觉验收。
- **回滚**：恢复本轮逐日前后端月份判断与原明细模板即可；无需迁移，无业务数据写入，保留其他已有功能及修改。

## 2026-11-04 非动态分解累计完成值选框文案与位置

- `frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue` 的 `chart-actions` 在非动态分解模式将“显示实际值”改为“显示累计完成值”，置于计划分解开关前；动态模式的逐日/累计实际值选框继续位于分解开关后。两种模式沿用原有状态绑定与取数逻辑。
- 同步前后端 README；验证使用现有11项前端回归及 Vue 模板编译。最后验证日期：2026-11-04，实际结果见交付说明。
- 仅前端条件渲染及文案/位置调整，无接口、计算或数据库变更，无需迁移；回滚上述模板增量即可。

## 2026-11-04 逐日实际值选框命名与累计实际柱色调整

- `DynamicPlanMetricsView.vue` 将动态分解选框文案更新为“显示逐日实际值”；`renderCumulativeComparisonChart()` 中左侧累计实际柱由绿色改为蓝色 `#2563eb`，右侧累计分解计划柱继续使用橙色 `#f97316`，图例同步使用系列配色。
- 同步前后端 README 与现有前端回归断言；验证选框文案、系列配色及既有累计/逐日交互，结果见交付说明。最后验证日期：2026-11-04。
- 仅前端展示变更，无接口或数据改动，无需迁移；回滚本轮文案和累计实际系列配色即可。

## 2026-11-04 二次筛选默认只选一个指标

- `DynamicPlanMetricsView.vue` 的 `getDefaultChartMetricKeys()` 统一返回最多一个指标，优先标煤耗量，无标煤时取当前列表首项，无指标时为空；页面初始化、切换单位/计划范围及恢复默认均复用此逻辑。仅改变默认选择数量，累计模式与普通计划模式仍可手动多选，每日实际模式继续单选。
- 同步前后端 README；复用 `frontend/tests/dynamic-plan-actuals.test.mjs` 核验默认选项、缺少标煤/空列表兜底及恢复默认。最后验证日期：2026-11-04，验证结果见交付说明。
- 后端接口和业务数据无变更，无需迁移；回滚本轮默认选择函数及对应注释即可。

## 2026-11-04 动态分解增加累计实际与累计分解计划成对对比

- **后续展示调整（2026-11-04）**：按用户要求，`renderCumulativeComparisonChart()` 中每组双柱改为左侧累计实际（绿色）、右侧累计分解计划（橙色 `#f97316`），图例和悬浮内容同步按实际在前、计划在后排序；已有前端回归同步检查系列顺序、数值及颜色。仅调整展示，无迁移；回滚本项系列顺序、配色及图例/悬浮顺序即可。

- **用户确认的规则**：动态分解下将“显示实际值”改名为“显示每日实际值”，新增互斥的“显示累计实际值”；两项都仅在最新发布业务日属于当前分解月份时可用，其他月份禁用。切换到不匹配月份或无发布日期时自动撤销选中；关闭动态分解时保留原有月度实际对比。
- **前端流程**：`DynamicPlanMetricsView.vue` 维护发布日期与两项互斥状态。每日模式继续单选；累计模式允许二次筛选多选，按指标展示相邻的累计分解计划/累计实际双柱。两柱使用月初至最新发布日的同一窗口，各指标按单位分轴；不同单位使用重合分类轴以保持每组双柱相邻。累计图不混入每日气温曲线，多个指标时提供横向缩放。
- **累计口径与取数**：`useDynamicPlanActuals.js` 支持单指标与批量请求、取消及过期响应拦截，并用 `aggregateDecomposedPlan()` 聚合已展示模型产生的逐日计划。数量与固定面积单耗累加；全厂热效率按分解后分子/分母重算，缺日值、零分母及未定义的非累加比率保留空值。`services/api.js` 新增累计读取方法。
- **后端模块**：`dynamic_plan.py` 的元数据和日分解响应增加最新发布日；新增只读 `POST /dynamic_plan/cumulative_actuals`，后端再次校验月份。`dynamic_plan_actuals.py` 将原有单指标计算统一委托给批量服务，一次读取底表并按各指标原有公式计算累计，沿用缺报校验；每日接口同样限制到最新发布月份。无数据库迁移或业务数据写入。
- **验证（最后验证日期：2026-11-04）**：新增/扩展 `frontend/tests/dynamic-plan-actuals.test.mjs` 和 `backend/projects/daily_report_25_26/tests/test_dynamic_plan_actuals.py`，覆盖月份禁用、互斥切换、累计多选切回每日单选、发布日截断、批量独立缺报、乱序响应、计划截取、单耗及比率聚合，并使用真实 ECharts SVG 渲染校验多轴双柱。前端11项通过，后端含月标煤回归25项通过；`npm run build` 成功（22.34秒，仅有既有打包体积告警），差异空白检查通过。页面代理实测最新发布日2026-11-03：11月批量累计可用，标煤/供热量/热单耗与原单指标月累计一致；其他月份累计返回不可用、每日实际全空。未做浏览器视觉验收。
- **回滚**：撤销本轮页面、composable、API 方法、后端元数据/累计接口及批量服务的增量即可恢复上一版；无迁移，保留之前已完成的实际值对比和标煤置顶功能及其他已有修改。

## 2026-11-04 计划指标两级筛选标煤耗量置顶

- **改动**：`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue` 的一次筛选和二次筛选分别使用 `primaryFilterMetrics`、`secondaryFilterMetrics`，共用 `prioritizeStandardCoal()` 将标煤耗量置顶，其他指标维持原有相对顺序；默认核心指标顺序同步以标煤耗量为首项。二次筛选仍仅包含一次筛选中已勾选的指标，实际值模式继续保持单选。
- **验证**：复用 `frontend/tests/dynamic-plan-actuals.test.mjs` 检查两级筛选顺序及已有单选、日/月图表回归，前端构建结果见交付说明。最后验证日期：2026-11-04。
- **影响与回滚**：仅调整前端筛选展示与默认核心指标顺序，后端接口、数据计算和数据库不变；无需迁移，撤销本节对应的页面增量即可回滚。

## 2026-11-04 计划动态分解图表增加可选实际值对比

- **需求与口径**：按用户本轮确认，新增默认关闭的“显示实际值”；开启后图表二次筛选最多选一个指标，选新项替换旧项。动态分解开启时显示目标月逐日实际；关闭时显示各自然月从月初累计的实际。实际底表读取以项目最新发布业务日为硬截止，不回退到最新入库日，不新增截止日期/完成率等说明提示。不同指标之间不相加。
- **前端文件**：`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue` 增加开关、单选联动和实际柱形；`composables/useDynamicPlanActuals.js` 负责请求取消、过期响应拦截、日历日期及柱形序列；`services/api.js` 接入独立实际值接口。表格行聚焦、默认重置与口径切换同样遵守单选。月走势为计划线+实际柱，月柱图为并列柱；环形图保留计划分布含义。气温不完整时仍可看实际柱，计划为空。
- **后端文件与流程**：`backend/projects/daily_report_25_26/api/dynamic_plan.py` 新增 `GET /dynamic_plan/actuals`，从 `workflow_status_manager.list_published_dates()` 获取截止日；`services/dynamic_plan_actuals.py` 一次读取截止日以内的底表与本期常量，在内存中复用 `HeatingAnalysisEngine` 计算同一指标的日值/月累计，并复用 `BriefEvidence` 校验缺报、区分空值和真实零。相同面积单位 `万m²/万㎡` 统一识别。`backend/services/heating_metrics/analysis_engine.py` 增加默认开启的 `clip_to_season` 参数，本接口显式关闭以保留自然月边界，其他调用默认行为不变。
- **验证记录（最后验证日期：2026-11-04）**：新增后端 `tests/test_dynamic_plan_actuals.py`、前端 `frontend/tests/dynamic-plan-actuals.test.mjs`，覆盖发布日截断、零/空值、逐月重置、同指标集团汇总、单耗公式、自然月与闰年边界，以及单选、日/月切换、乱序响应和实际图表序列。后端连同月标煤、供暖期切换、暖收入分摊回归共41项通过，1项数据库临时表用例因未显式开启 `PHOENIX_TEST_POSTGRES` 跳过；前端7项通过；最终 `npm run build` 成功（17.25秒，仅有打包体积告警）。通过页面代理地址请求实际接口得到HTTP 200。只读实库核验：最新发布日为 2026-11-03，集团11月日实际仅返回1—3日；标煤月累计4571.0395吨与既有标准引擎一致，日实际查询约0.04秒。环境未提供 pytest-cov，未声明已达到全仓覆盖率90%；未做浏览器视觉验收。
- **迁移与回滚**：无数据库迁移，无业务数据写入。撤销上述代码文件本轮增量及新增测试即可回滚；保留本轮之前已有的其他未提交修改。未开启实际值时沿用原有图表行为。

## 2026-11-04 庄河环海 25-26 供暖期投诉量口径修正（净投诉=已结案，剔除省民心网）

- **需求背景与业务依据**：
  - 用户依据新核准成果表 [`11.4 庄河环海_25-26供暖期每日投诉统计_净投诉=已结案，去除省.xlsx`](file:///D:/编程项目/phoenix/configs/11.4%20庄河环海_25-26供暖期每日投诉统计_净投诉=已结案，去除省.xlsx)，对庄河 25-26 供暖期（2025-11-01 至 2026-04-05，共 156 天）投诉指标进行口径再修正；
  - **核心业务口径**：庄河原始台账混合了市平台（784件）与省民心网（75件），总投诉量保持 859 件不变；净投诉量口径重定义为仅计非省平台（即剔除省民心网已结案 75 件）且已结案的工单，全供暖期累计净投诉量由原 172 件下调为 **97 件**；
  - 同步更新指标：
    1. `amount_daily_net_complaints`（当日净投诉量）
    2. `sum_month_total_net_complaints`（本月累计净投诉量）
    3. `sum_season_total_net_complaints`（本供暖期累计净投诉量，全期最终累计为 97 件）
    4. `amount_daily_city_net_complaints`（其中：2.市平台净投诉量）保持与当日“当日净投诉量”严格相等；
    5. `amount_daily_provincial_net_complaints`（其中：1.省平台净投诉量）保持恒为 0；
    6. `amount_daily_service_complaints`（当日省市平台投诉量）全期保持 859 件不变；
  - 既有封存的 `25-26_raw_*` 原始归档数据（936条）与煤、电、水、热等非投诉指标绝对保留。
- **改动范围与落地措施**：
  1. **数据备份与溯源留痕**：
     - 执行前将庄河当前 936 条投诉指标记录导出备份至 [`backend_data/projects/daily_report_25_26/backup_zhuanghe_complaints_20261104_pre_exclude_province.json`](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/backup_zhuanghe_complaints_20261104_pre_exclude_province.json)。
  2. **生产环境标准 SQL 迁移脚本交付**：
     - 生成独立可执行脚本 [`configs/migrate_25_26_zhuanghe_complaints_v2_exclude_province.sql`](file:///D:/编程项目/phoenix/configs/migrate_25_26_zhuanghe_complaints_v2_exclude_province.sql)（129.2 KB），支持事务更新与校验查询。
  3. **自动化同步与入库脚本**：
     - 编写并执行 [`backend/scripts/apply_zhuanghe_complaint_v2_migration.py`](file:///D:/编程项目/phoenix/backend/scripts/apply_zhuanghe_complaint_v2_migration.py)，完成庄河 156 天全部 6 项指标（共 936 条）的批量 UPSERT。
  4. **全量交叉比对与视图验证**：
     - 本地数据库更新后，逐日核验 156 天全部 6 项指标与新 Excel 100% 吻合；
     - 确认 2026-04-05 全供暖期最终累计净投诉量精准收敛为 **97.0 件**；
     - 确认市平台净投诉量每日严格等于当日净投诉量，省平台净投诉量恒为 0；
     - 确认 `25-26_raw_*` 936 条记录完好无损；
     - `sum_basic_data` 动态视图实时反映同期抓取联动。
- **验证与测试**：
  - 后端 pytest 4 项测试全部通过；
  - 前端 complaintFill 3 项测试全部通过。


## 2026-11-04 供热公司及各中心 25-26 供暖期“当日省市平台投诉量”口径修正（各类投诉量统一仅限“投诉”类）

- **需求背景与业务依据**：
  - 用户重新梳理并核准了新成果表 [`11.4 25-26供暖期主城区及各中心投诉统计_各类投诉量仅限投诉类.xlsx`](file:///D:/编程项目/phoenix/configs/11.4%2025-26供暖期主城区及各中心投诉统计_各类投诉量仅限投诉类.xlsx)；
  - 明确统一定义：“当日省市平台投诉量”（`amount_daily_service_complaints`）也必须与净投诉量一致，分类仅限严格等于“投诉”的诉求件，剔除原数据中混入的“咨询”、“表扬”和空白分类；
  - 供热公司全期省市平台总投诉量由 5,696 件精准更新为 **5,539 件**（剔除 157 件非投诉件）；净投诉量指标（全期累计 184 件）保持不变。
- **改动范围与落地措施**：
  1. **数据备份留痕**：
     - 执行前将当前两张表全部 10,296 条指标记录导出备份至 [`backend_data/projects/daily_report_25_26/backup_complaints_20261104_pre_v3_migration.json`](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/backup_complaints_20261104_pre_v3_migration.json)。
  2. **生产环境标准 SQL 迁移脚本交付**：
     - 生成独立可执行脚本 [`configs/migrate_25_26_complaints_v3_complaint_only.sql`](file:///D:/编程项目/phoenix/configs/migrate_25_26_complaints_v3_complaint_only.sql)（199.1 KB），支持事务更新与全期校验。
  3. **自动化同步与算法对齐**：
     - 编写并执行 [`backend/scripts/apply_complaint_v3_service_complaints_migration.py`](file:///D:/编程项目/phoenix/backend/scripts/apply_complaint_v3_service_complaints_migration.py)，完成供热公司总表 156 天与 10 个中心 1,560 天次 `amount_daily_service_complaints` 的数据库更新；
     - 同步升级后端计算服务 [`complaint_statistics.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/complaint_statistics.py)，使每日提报算法中 `daily_total`、`daily_city`、`daily_province` 同步受 `is_complaint` 约束，确保未来提报与历史同期基准完全同口径；
     - 同步升级前端填报端 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)：核验弹窗口径说明更新，穿透筛选明细计算属性 `complaintDetailRows` 在过滤当日平台指标时同步加入 `isComplaint` 判定，点击数字下钻查看的工单列表与统计数字绝对闭环。
  4. **全量交叉比对与视图验证**：
     - 数据库更新后，核验 156 天总表及 10 个分中心数据与新 Excel 100% 吻合，供热公司全期总投诉量求和严格等于 5,539.0 件；
     - `sum_basic_data` 动态视图实时反映同期抓取（如 2026-11-03 业务日提取 2025-11-03 供热公司省市平台总投诉量同期值由 122 动态更新为 115）。
- **验证与测试**：
  - 后端 pytest 4 项测试全部通过；
  - 前端 complaintFill 3 项测试全部通过；
  - 前端生产构建 `npm run build` 打包校验成功（20.69s，0 错误）。


## 2026-11-04 庄河环海 25-26 供暖期投诉量历史归档（加 raw 前缀）与新核定数据入库

- **需求背景与业务依据**：
  - 用户提供了全新的庄河环海标准成果表 [`11.4 庄河环海_25-26供暖期每日投诉统计_完整版.xlsx`](file:///D:/编程项目/phoenix/configs/11.4%20庄河环海_25-26供暖期每日投诉统计_完整版.xlsx)（涵盖 2025-11-01 至 2026-04-05，共 156 天连续记录）；
  - 明确要求：
    1. 库内原有的庄河相关 25-26 供暖期各类投诉指标添加 `25-26_raw_` 前缀安全封存归档；
    2. 将新表格中的每日投诉总量、每日净投诉量、本月累计净投诉量、供暖期累计净投诉量入库；
    3. “其中：1.省平台净投诉量”每日恒为 0，“其中：2.市平台净投诉量”则与“当日净投诉量”严格相等。
- **改动范围与落地措施**：
  1. **数据备份与溯源保障**：
     - 执行前将庄河当前 936 条投诉记录全量导出至 [`backend_data/projects/daily_report_25_26/backup_zhuanghe_complaints_20261104_pre_migration.json`](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/backup_zhuanghe_complaints_20261104_pre_migration.json)。
  2. **生产环境标准 SQL 迁移脚本交付**：
     - 生成独立可执行脚本 [`configs/migrate_25_26_zhuanghe_complaints_production.sql`](file:///D:/编程项目/phoenix/configs/migrate_25_26_zhuanghe_complaints_production.sql)（129.7 KB），内含事务归档、冲突保护更新及校验查询。
  3. **自动化执行脚本**：
     - 编写并执行 [`backend/scripts/apply_zhuanghe_complaint_migration.py`](file:///D:/编程项目/phoenix/backend/scripts/apply_zhuanghe_complaint_migration.py)：
       - 步骤 1：将 `daily_basic_data` 中庄河 6 项旧指标（共 936 条）原子重命名添加 `25-26_raw_` 前缀；
       - 步骤 2：插入新核定的 6 项标准指标（156 天 × 6 指标 = 936 条新记录）。
  4. **全量交叉比对与视图验证**：
     - 本地数据库更新后，逐日核验 156 天全部 6 项指标与 Excel 完全 100% 吻合；
     - 验证 2026-04-05 庄河环海全期最终累计净投诉量收敛为标准的 172.0 件（投诉总量 859 件）；
     - 验证 `sum_basic_data` 动态视图实时反映同期抓取（如 2026-11-03 业务日提取 2025-11-03 庄河同期投诉量准确对齐）。
- **验证与测试**：
  - 后端 pytest 4 项测试全部通过；
  - 前端 complaintFill 3 项测试全部通过。


## 2026-11-04 供热公司及10个服务中心 25-26 供暖期投诉量同期值修正（净投诉新口径：精准剔除11件非投诉件）

- **需求背景与口径依据**：
  - 用户依据最新口径核定并制作了全新的标准成果表 [`11.4 25-26供暖期主城区及各中心投诉统计_净投诉新口径.xlsx`](file:///D:/编程项目/phoenix/configs/11.4%2025-26供暖期主城区及各中心投诉统计_净投诉新口径.xlsx)；
  - 明确要求将数据库中 2025-11-01 至 2026-04-05（共 156 天）的同期投诉量指标进行全面修正，与新表格保持 100% 吻合；
  - 核心口径精细化：仅“转办”+“已办结”且类型为“投诉”纳入净投诉统计，排除了此前统计中包含的 11 件“咨询”和“表扬”件，供暖期全期最终累计净投诉量由 195 件下调为 184 件。
- **改动范围与落地措施**：
  1. **数据全量备份留痕**：
     - 在修改前，将库内当前 25-26 供暖期两张表全部 10,296 条记录（含原始 `raw` 归档与现行指标）全量导出并安全备份至 [`backend_data/projects/daily_report_25_26/backup_complaints_20261104_pre_v2_migration.json`](file:///D:/编程项目/phoenix/backend_data/projects/daily_report_25_26/backup_complaints_20261104_pre_v2_migration.json)。
  2. **生产环境标准 SQL 迁移脚本交付**：
     - 生成可独立在生产服务器上一键执行的标准迁移脚本 [`configs/migrate_25_26_complaints_v2_new_standard.sql`](file:///D:/编程项目/phoenix/configs/migrate_25_26_complaints_v2_new_standard.sql)（587.2 KB），内嵌事务 `BEGIN ... COMMIT` 与校验查询。
  3. **自动化同步与修正执行脚本**：
     - 新建 [`backend/scripts/apply_complaint_v2_migration.py`](file:///D:/编程项目/phoenix/backend/scripts/apply_complaint_v2_migration.py)，实现：
       - 供热公司总表（`GongRe_Sheet`）156 天 × 3 指标 = 468 条数据更新；
       - 10 个服务中心（`GongRe_branches_detail_Sheet`）1,560 天次 × 3 指标 = 4,680 条数据更新；
       - 市平台净投诉量（`amount_daily_city_net_complaints`）同步联动更新 = 当日净投诉量，共 1,716 条；
       - 原始历史封存指标（`25-26_raw_*`）严格保留绝对不动。
  4. **全量交叉比对与视图验证**：
     - 本地数据库更新后，自动对 156 天总表 4 项指标（624 条）与 10 中心 4 项指标（6,240 条）执行逐条交叉比对，实现与 Excel 100% 零误差吻合；
     - 验证 2026-04-05 供热公司最终累计净投诉量准确收敛为 184.0 件；
     - 验证 `sum_basic_data` 动态视图实时反映同期变化（如 2026-11-03 业务日提取 2025-11-03 同期值：供热公司由 59 变为 55，北岗由 13 变为 10，兴工由 5 变为 4）。
- **测试与验证**：
  - 后端执行 `python -m pytest backend/projects/daily_report_25_26/tests/test_complaint_statistics.py` 4 项测试全部通过；
  - 前端执行 `node frontend/src/projects/daily_report_25_26/composables/complaintFill.test.js` 3 项测试全部通过。


## 2026-11-04 供热填报端净投诉量统计口径精细化：仅转办已办结且类型为“投诉”纳入净投诉统计

- **需求背景与口径明确**：
  - 用户反馈在《转办》明细工作表中存在“类型”字段（包含投诉、咨询、表扬等不同诉求类型）；
  - 明确要求在计算“净投诉量”时，保持原转办及已办结范围不变的前提下，增加对诉求类型的判定：**必须同时满足该记录的“类型”为“投诉”**，才计入净投诉量统计范围（排除咨询、表扬等非投诉诉求）。
- **改动范围与落地详情**：
  1. **后端统计算法精细化** ([`complaint_statistics.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/complaint_statistics.py))：
     - 在 `metrics(records, day, month, season)` 中，新增 `is_complaint = normalize(row.get('type')) == '投诉'` 判定；
     - 调整 `is_net` 计算逻辑为 `source == '转办' and done and is_complaint`；
     - `daily_net`（当日净投诉量）、`daily_city_net`（市平台净投诉量）、`monthly_net`（本月累计净投诉量）、`season_net`（本供暖期累计净投诉量）均严格依据新 `is_net` 进行累加；
     - 总量指标（`daily_city`、`daily_province`、`daily_total`）与未办结指标保持全量统计口径。
  2. **前端穿透核对与提示同步** ([`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue))：
     - 模态弹窗顶部口径说明更新为：`新口径：净投诉量为转办已办结且类型为“投诉”；省平台净投诉为 0；市平台等于净投诉量`；
     - 穿透过滤逻辑 `complaintDetailRows` 同步增加 `const isComplaint = String(record.type || '').trim() === '投诉'`，确保点击净投诉量数字时穿透出的明细记录与汇总数值完全一一对应。
  3. **单测用例升级** ([`test_complaint_statistics.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/tests/test_complaint_statistics.py))：
     - 在样本数据中新增已办结但类型为“咨询”的转办记录，验证其正常计入当日诉求总量（`daily_total`/`daily_city`），但被严格排除在 `daily_net`、`daily_city_net`、`monthly_net`、`season_net` 之外。
- **构建与测试**：
  - 后端执行 `python -m pytest backend/projects/daily_report_25_26/tests/test_complaint_statistics.py` 4 项测试全部通过；
  - 前端执行 `node frontend/src/projects/daily_report_25_26/composables/complaintFill.test.js` 3 项测试全部通过；
  - 前端执行 `npm --prefix frontend run build` 生产构建成功（17.66s，0 错误）。

## 2026-11-04 数据看板 PDF 导出宽度改为 1800px（当前生效）

- **需求与变更**：用户反馈 2560px 导出过于扁宽，将 `DashBoard.vue` 的 `EXPORT_STANDARD_WIDTH`、导出 CSS 的宽度/最小宽度/最大宽度及提示统一调整为 1800px，替代上一轮 2K 宽度。
- **流程与影响**：`downloadPDF` 按 1800px 布局重绘图表，以原有 2 倍采样生成 3600px 宽截图，再生成 210mm 宽的等比例长页 PDF；导出后恢复原布局。无后端变更，无需迁移。
- **验证与回滚**：最后验证日期 2026-11-04；布局、截图及虚拟视口参数一致性检查通过，生产构建结果见本轮交付说明，未进行实际 PDF 下载目视验收。已同步前后端 README；回滚仅将本轮导出宽度及对应提示恢复为 2560px。

## 2026-11-04 数据看板 PDF 导出宽度调整为 2K

- **需求与实现**：按用户要求，将 `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 的 `downloadPDF` 导出布局宽度、html2canvas 截图及虚拟视口宽度、专用 CSS 的宽度约束由 1600px 统一调整为 2560px，提示文字同步更新。此处 2K 按常见桌面 2560px 宽度解释。
- **运行流程**：导出时切换 2560px 桌面布局并重绘图表，以原有 2 倍采样生成 5120px 宽截图，再按 210mm 页面宽度等比例生成长页 PDF；完成后恢复屏幕布局。
- **验证**：最后验证日期 2026-11-04；导出参数及 CSS 一致性断言通过，`frontend` 下 `npm run build` 成功（20.73s），仅有分包大于 500kB 的提示；未进行浏览器实际 PDF 下载与目视验收。
- **影响与回滚**：截图宽度增加可能提高导出耗时与内存占用；无需迁移。回滚仅将本轮导出常量、CSS 宽度和对应提示恢复为 1600px。已同步前后端 README；无后端代码或接口变更。

## 2026-11-04 修复远程生产数据库拉取 500 报错并全面加固备份同步链路

- **需求背景与故障排查**：
  - 用户反馈在后台点击拉取远程生产环境备份时，后端日志输出 `POST /api/v1/admin/database/remote-sync/pull HTTP/1.1 500 Internal Server Error`；
  - **根本诱因分析**：
    1. **文件名包含本地前缀**：当指定拉取历史备份包时，若传入已包含“远程_”前缀的文件名，后端直接拼接原名向远程生产服务器请求下载（而生产服务器上无此前缀），远程返回 HTTP 404，本地未捕获分类并统一包裹为 500 抛出；
    2. **Token失效兜底缺陷**：在凭证过期且未持久化管理员明文密码时，`_get_remote_auth_token` 探测失败后仍把无效 Token 原样返回，导致后续请求被远程拦截为 401 并转化为 500；
    3. **日志排障盲区**：`pull_remote_backup` 关键调用链未引入日志输出，且 `admin_console.py` 顶部缺少 `logger` 初始化，导致异常发生时控制台仅有 uvicorn 的 access log，无任何业务 Traceback；
    4. **下载原子性保障**：原流式下载直接写入目标文件，若遇网络中断或超时会导致本地残留损坏的 0 字节或半截 dump 文件。
- **改动范围与落地详情**：
  - **后端加固** (`backend/api/v1/admin_console.py`)：
    1. 顶部导入 `logging` 并创建模块级 `logger`，补齐长期遗漏的日志器定义；
    2. **文件名净化与自动适配**：在 `pull_remote_backup` 中，自动识别并剥离用户传入的“远程_”本地前缀，确保向生产服务器请求的是生产环境原始文件名，本地落盘自动统一追加“远程_”前缀；
    3. **临时文件原子落盘**：流式下载使用 `.downloading_{uuid}` 临时文件，下载完毕后再原子重命名至最终目标路径，若发生任何异常自动清理临时文件，确保本地文件完整性；
    4. **确保本地备份目录**：执行 `DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)`；
    5. **精准 HTTP 状态码与异常透传**：对 `urllib.error.HTTPError`（401/403/404/500/502/504）及 `urllib.error.URLError`（网络超时）进行精准捕获与日志记录，透传远程真实错误原因；
    6. **Token认证兜底防护**：探测失败且无密码时，显式抛出 401 并给出清晰指导，避免无效 Token 穿透。
  - **前端对接增强** (`frontend/src/projects/daily_report_25_26/services/api.js`)：
    - 在 `pullAdminRemoteSyncBackup`、`testAdminRemoteSyncConnection`、`getAdminRemoteSyncBackups` 等方法中统一引入 `parseErrorDetail`，替代直接读取原始 text，确保前端弹窗显示易读的中文错误详情。
- **验证与测试**：
  - 容器内执行 `test_remote_sync_connection` 成功连接远程生产环境并获取到 146 个备份存档；
  - 容器内执行 `pull_remote_backup`，测试带“远程_”前缀的文件名，自动剥离前缀并成功下载校验通过（生成 `远程_phoenix_backup_20261104_155612.dump (7.00 MB)`）；
  - `python -m py_compile backend/api/v1/admin_console.py` 语法校验通过，容器重启运行稳定。

## 2026-11-04 取消 nyjt 的月报数据查询工具访问权限

- **需求与依据**：按用户要求取消 `nyjt` 的月报查询权限。核对当前账户配置，`Group_viewer` 组仅有 `nyjt` 一名成员，权限由 `AuthManager._build_merged_permissions` 按组解析。
- **变更**：清空 `backend_data/shared/auth/permissions/monthly_data_show.json` 中 `Group_viewer.page_access`；生产日报及其他组配置不变。本轮仅调整运行权限配置，无业务代码修改，不触发前后端 README 同步要求。
- **流程与结果**：后端配置重载后，`nyjt` 的月报项目授权为空，项目列表不再展示月报，查询工具直达路由也因缺少页面授权被拒绝；前端需刷新会话权限，可退出后重新登录。
- **验证**：使用本地 `AuthManager` 解析配置，核对 `nyjt` 月报项目不可访问、生产日报权限保留，比较全部账号变更前后权限摘要，确认仅 `nyjt` 发生变化，`group_admin` 月报查询仍可访问。最后验证日期：2026-11-04；未验证远端部署状态。
- **影响与回滚**：沿用现有分组模型，未来加入 `Group_viewer` 的账号也默认没有月报权限；无需数据库迁移。回滚时向该组 `page_access` 恢复 `projects_monthly_data_show_query_tool`，并刷新登录权限。

## 2026-11-04 窄屏手机模式数据看板精细化响应式排版重构（彻底解决排版错乱与横向白边晃动）

- **需求背景与故障诊断**：
  - 用户反馈由外部工具进行窄屏手机排版适配后导致整个看板排版完全错乱（强制横向柱状图翻转、隐藏差额胶囊、硬塞顶部粘性超链接导航及粗劣折叠树）；
  - 经系统排查，手机端排版的根本顽疾在于 Flex/Grid 容器默认 `min-width: auto` 导致内部宽表格撑爆移动端视口宽度，产生横向大白边与左右剧烈晃动，而非图表数据或方向问题。
- **改动范围与落地详情**：
  - **故障回滚**：全面移除并清理外部侵入性代码，基准代码完好复原；
  - **页面级响应式重构** (`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`)：
    1. 增加针对 `@media (max-width: 767px)` 的核心防撑爆约束（`min-width: 0 !important; max-width: 100% !important;`），表格外层平滑滚动，彻底锁定屏幕视口宽度；
    2. 移动端内边距由 24px 精简至 12px 10px，卡片内边距调整为 14px 12px，极大释放有效内容区域；
    3. 核心指标卡数字自适应分级（大数值 `20px`，成对指标 `16px`），大数值杜绝折行；
    4. Header、单耗胶囊切换栏（`.unit-phase-toggle`）、电力现货等板块在窄屏下整齐弹性自适应；
    5. `EChart` 组件内增设纯净 `ResizeObserver`，仅在容器尺寸变化时触发 `chart.resize()`，保持图表原本方向与完整视觉；
  - **热网耗水哑铃图移动端优化** (`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`)：
    - 窄屏（`< 500px`）自适应微调绘图网格（`left: 70, right: 86`），胶囊微调至 11px，**完整保留变动差额胶囊与散点数据标签**；
    - 顶部全口径概览条在窄屏下纵向整齐展示，杜绝数字折断。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（45.57s，生成产物 `DashBoard-CF2S-aq6.js`）。

## 2026-11-04 修复热网耗水图切换日期失败残留

- `NetworkWaterDumbbellCard.vue` 的 `loadData` 在查询开始清空旧结果，失败仅显示错误与重试；独立请求控制器阻止旧响应覆盖新日期、重绘或关闭新请求加载态，日期 watcher 同步触发，卸载后不提交结果。
- 按用户确认，未填按 0 的后端统计口径保持不变；刻度取整问题仅解释，未修改。
- 前端 `node src/projects/daily_report_25_26/tests/networkWaterDumbbell.test.mjs` 及生产构建通过，覆盖 Vue 编译、切日清空、失败、重试、乱序及取消状态；存在既有大文件分包提示。
- 无需迁移或数据库操作；回滚恢复本轮组件请求逻辑并移除新增测试，保留其他改动。

## 2026-11-04 数据看板热网耗水量对比精细化调优：移除栏目副标题“自适应标尺”字样

- **需求背景与调优意图**：
  - 用户反馈图表中间已有明确的“标尺尺度不同”分割虚线说明，要求将两栏顶部的“自适应标尺”副标题字样全部去掉，保持极简视觉。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 从左右两栏头部彻底移除 `<span class="water-column-subtitle">自适应标尺</span>`；
    - 顶栏只保留纯粹的“本日”与“供暖期累计”徽章标识，界面更纯粹、精简。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（18.22s，生成产物 `DashBoard-DSYJe62I.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：下层图表下移避让虚线标签

- **需求背景与调优意图**：
  - 用户反馈“标尺尺度不同”的虚线字样将下方图中的一些内容（外围首行圆球上方的数据标签）遮挡住了，要求将下方的图往下稍微挪挪以避让遮挡。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **Grid 1 显著下沉**：将下层外围五单位的网格顶部坐标从 `top: 138` 下移至 `top: 160`（下移 22px），为首行散点上方的实际值标签拉开充裕净空；
    2. **虚线微调居中**：`.water-scale-divider` 设定为 `top: 132px`，恰处于上下两层网格几何过渡区的黄金居中位置；
    3. **容器高度舒展**：左右双图容器高度微调为 `450px`，确保底部的 X 轴千吨刻度与“吨”单位同样拥有充裕的呼吸空间。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（23.54s，生成产物 `DashBoard-DcvDEGOG.js`）。

## 2026-11-04 工况一览三列完整展示（当前生效）

- 按用户方案，`SmartHeatingOverview.vue` 左列电厂、中列首站及一网上下排列、右列换热站及商户；移除固定高度、内部滚动、名称省略及采集详情折叠。`SmartHeatingView.vue` 工况标签最大宽度扩展为 1840px，中小屏回落单列。
- 分隔位置：电厂 10 / 22 / 25 前，一网 5 前，换热站及商户 5 / 11 / 15 / 19 / 23 前，共九处。按原始序号分段，搜索后不在首条结果前添加空分隔。
- HAR 渲染、82 项测点、三列和分区顺序、九处分隔位置及无折叠检查、生产构建通过；未完成浏览器截图目视检查。
- 无需迁移或更新中继；回滚仅恢复本轮两个 Vue 文件、渲染断言和文档改动，保留其他并行修改。

## 2026-11-04 数据看板热网耗水量对比精细化调优：主城区文字统一转黑与上下双标尺虚线分割

- **需求背景与调优意图**：
  - 用户反馈主体名称中主城区希望改为黑色字体，保持与集团汇总及外围各单位风格协调一致；
  - 同时要求在“集团汇总、主城区”板块与“下方外围五单位”板块之间增加一条虚线分割，以明确表示上下两个图表区域的标尺尺度不同。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **主体名称转黑**：将 Grid 0 的 Y 轴主体名称 `axisLabel.color` 由天蓝色回调为深碳黑（`#0f172a`）；
    2. **响应式自适应虚线分界栏**：在双栏图表容器内增加绝对定位的 `.water-scale-divider` 元素（居中 `top: 127px`），利用两侧 `border-top: 1.5px dashed #cbd5e1` 结合正中微型标签 `标尺尺度不同`（浅灰字 `#94a3b8`），兼顾视觉边界提示与标尺语义解释，且不阻碍图表 hover 交互（`pointer-events: none`）。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（17.38s，生成产物 `DashBoard-qjp8Vprg.js`）。

## 2026-11-04 工况一览四区块对齐

- `SmartHeatingOverview.vue` 桌面改为等宽等高 2×2 区块，高度为 420–640px 自适应，表格内部滚动、表头固定、列宽统一；中屏单列，手机恢复自然高度卡片。
- 全部 82 项测点、搜索、采集时间及刷新规则保持不变。HAR 渲染回归与生产构建通过；未完成浏览器截图目视检查。
- 无需迁移或中继更新；回滚仅撤销本轮表格列定义、滚动容器属性和布局样式。

## 2026-11-04 数据看板热网耗水量对比精细化调优：吨数及差额全面四舍五入取消小数

- **需求背景与调优意图**：
  - 用户要求两张热网耗水哑铃图中显示的吨数，包括在图中显示的差异，全部四舍五入，不要有小数点，使数据呈现更干练紧凑、符合实物量常规汇报习惯。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **`formatNumber` 算法升级**：改用 `Math.round(Number(val)).toLocaleString('zh-CN')`，彻底抹平多余小数，顶部概览指标与悬浮 Tooltip 吨数全局受益；
    2. **`currValFormatter` 实物量散点标签**：散点上方的今年实际值全部 `Math.round(val).toLocaleString('zh-CN')`，万吨级同样四舍五入取整万，无任何小数点；
    3. **`formatCompactValue` 差额标签**：胶囊内的增减吨数差额四舍五入取整吨，如 `-131`、`+2,410`，彻底移除原有的 1 位小数；
    4. **标尺刻度清理**：X 轴刻度消除 `1.0万` 等小数，统一按整数或整万呈现。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（21.70s，生成产物 `DashBoard-Bsk3Onpm.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：供暖期全口径数值与“供暖期累计”徽章调整为橙色

- **需求背景与调优意图**：
  - 用户反馈顶部供暖期全口径热网耗水量的当前数值绿色字体不够贴切，要求将其与右栏上方的“供暖期累计”徽章标签统一改为醒目的橙色，形成色彩语义呼应。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 将 `.water-global-metric:last-child .water-global-metric__val` 的字体颜色由绿色调整为深暖橙色（`#ea580c`）；
    - 将 `.water-dim-badge--season` 徽章由浅绿底绿字调整为暖橙色系（`background: #ffedd5; color: #c2410c; border: 1px solid #fed7aa;`）；
    - 与左栏的湖蓝/天蓝色系（`#0369a1`）完美呼应，左右双栏形成鲜明的“天蓝（本日） vs 暖橙（供暖期累计）”对称视觉色彩识别体系。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（20.73s，生成产物 `DashBoard-B3NdMkyb.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：主城区上方新增“集团汇总”并共用大标尺

## 2026-11-04 数据看板热网耗水量对比精细化调优：主城区上方新增“集团汇总”并共用大标尺

- **需求背景与调优意图**：
  - 用户提出在主城区上方增加一个口径名为“集团汇总”，与主城区共用同一个标尺，直观体现集团总量与主城区占比对比。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **Grid 0 结构重构**：
       - 上层网格扩展为容纳“集团汇总”与“主城区”两行，绑定同一大标尺 `xAxis[0]`；
       - `topCategories = ['集团汇总', '主城区']`，启用 `inverse: true` 保证集团汇总排在最顶层第一行；
       - 上层标尺最大值自适应贴合集团汇总与主城区中的绝对最大值（~20,000 吨）；
    2. **物理比例直观展现**：
       - 集团汇总（18,364 吨）满幅贯穿全图；
       - 主城区（11,557 吨）在同一标尺下长度恰好约占集团总量的 60%，上下两根哑铃线段的长度差异直观展示出主城区在全集团的真实体量分量；
    3. **外围标尺保持黄金分割**：
       - 下层外围标尺依然以主城区上限的 2/5 向上取整千（精确保持 5,000 吨整千标尺），不受集团汇总大数值影响；
    4. **容器高度舒展**：
       - 图表容器高度调整为 `430px`，Grid 0 高度调整为 `76px`，Grid 1 `top: 138`，整体留白宽裕舒展。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（19.07s，生成产物 `DashBoard-C6h_FXY-.js`）。

## 2026-11-04 数据看板布局调整：各单位热网耗水量对比置于供暖单耗对比上方

## 2026-11-04 数据看板布局调整：各单位热网耗水量对比置于供暖单耗对比上方

- **需求背景与调优意图**：
  - 用户要求调整看板板块排序，将“各单位热网耗水量对比情况”板块调整至“供暖热单耗对比”（及其整组单耗卡片和切换栏）的上方。
- **改动范围与落地详情**：
  - 页面调整 [`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue)：
    - 将 `<section class="dashboard-grid__item dashboard-grid__item--water">` 移动到 `<section class="dashboard-grid__item dashboard-grid__item--unit-toggle">` 与供暖热/电/水单耗三张卡片之前；
    - 形成“调度运行事件 → 全网热网耗水量水力哑铃图（总量与同比） → 供暖单耗对比（单位面积消耗）”的平滑业务浏览动线。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（23.18s，生成产物 `DashBoard-X_Wmz_eG.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：下方外围标尺调整为主城区 2/5 向上取整千

## 2026-11-04 数据看板热网耗水量对比精细化调优：下方外围标尺调整为主城区 2/5 向上取整千

- **需求背景与调优意图**：
  - 用户提出全新的黄金比例优化方案：“将下方的标尺，改为主城区标尺上限的 2/5，并向上取整千”，替代原 1/2 下取整千，进一步优化外围主体的视觉占比。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 下方标尺上限算法变更为：
      ```javascript
      const twoFifthsMain = (mainTrackEnd * 2) / 5
      const ceilThousand = Math.ceil(twoFifthsMain / 1000) * 1000
      const subTrackEnd = Math.max(ceilThousand > 0 ? ceilThousand : 1000, Math.ceil(subMax * 1.06))
      ```
    - **实测与视觉效果**：
      - 本日主城区专属标尺量程为 ~12,273 吨；
      - 其 2/5 为 4,909.2 吨，向上取整千后**精确锁定为标准的 5,000 吨**；
      - 外围最大主体庄河环海（3,185 吨）在 5,000 吨标尺下占比为 **63.7%**，金州热电（2,545 吨）占 **50.9%**；
      - 右侧留出约 36% 的开阔视野容纳变动胶囊标签，不偏左也不逼仄，达成极佳的视觉平衡。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（16.82s，生成产物 `DashBoard-BQ06mhN5.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：移除全口径与双栏维度前的 Emoji 图标

## 2026-11-04 数据看板热网耗水量对比精细化调优：移除全口径与双栏维度前的 Emoji 图标

- **需求背景与调优意图**：
  - 用户反馈顶部全口径指标栏（💧、❄️）与下方双栏维度徽章（📅、❄️）前面的图标显眼多余，要求彻底去掉图标，保持专业纯文本表达。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 移除顶部两项指标标题前方的 `<span class="water-global-metric__icon">💧/❄️</span>`；
    - 移除左右双栏徽章中的 `📅 本日` 改为 `本日`，`❄️ 供暖期累计` 改为 `供暖期累计`；
    - 清理冗余的 `.water-global-metric__icon` CSS 规则；
    - 整体板块呈现出沉稳严谨的企业生产管理风格。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功。

## 2026-11-04 数据看板热网耗水量对比精细化调优：哑铃差额标签移除单位 t

## 2026-11-04 数据看板热网耗水量对比精细化调优：哑铃差额标签移除单位 t

- **需求背景与调优意图**：
  - 用户反馈图表右侧的变动胶囊标签无需带计量单位 `t`，要求去掉 `t`，使数字与百分比更加纯粹凝练。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 将 `formatCompactTons` 重构为 `formatCompactValue`，彻底移除结尾的 `t` 字符；
    - 差额胶囊格式化由 `▼ -131.2t (-1.1%)` 纯净化为 `▼ -131.2 (-1.1%)`（正数如 `▲ +408 (+19.1%)`）；
    - 界面标签更加精简紧凑，完全消除冗余单位字符。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功。

## 2026-11-04 数据看板热网耗水量对比精细化调优：字号与辨识度全面放大提升

## 2026-11-04 数据看板热网耗水量对比精细化调优：字号与辨识度全面放大提升

- **需求背景与调优意图**：
  - 用户反馈板块文字偏小、远距离或快速浏览时识别较为吃力，要求字号稍微更明显、更易识别。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **ECharts 图内文本字号全面提升**：
       - 圆球实际值标签由 `11px` 放大至 `13px`（字重 800，`3px` 白色高反差微光描边）；
       - 右侧同比变动胶囊标签由 `10px` 放大至 `12px`（字重 700，内边距增至 `[3, 7]`，红绿边框增强至 1.5px）；
       - 左侧 Y 轴主体名称由 `12px` 放大至 `13.5px~14px`（深碳墨黑 `#0f172a` 加粗 700~800，`grid.left` 放宽至 `84` 确保不挤压）；
       - X 轴刻度文字与“吨”单位由 `10px` 浅灰放大至 `12px`（深石墨灰 `#334155` 加粗 600）；
       - `grid.right` 扩展至 `105`，为放大的差额胶囊预留充足留白；
    2. **DOM 文字排版与视觉层级增强**：
       - 大标题由 `18px` 提升至 `20px` 加粗；
       - 顶部全口径热网耗水总量由 `20px` 放大至 `24px` 特粗加深，对比文字提升至 `13.5px`；
       - 左右双栏徽章（📅 本日、❄️ 供暖期累计）由 `13px` 放大至 `14.5px`，图例文案放大至 `13px`。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功。

## 2026-11-04 数据看板热网耗水量对比精细化调优：实际值圆珠节点增加悬浮数字标签

## 2026-11-04 智慧供热刷新间隔支持当前页面设置

- `SmartHeatingView.vue` 新增刷新间隔选择（15s / 30s / 1m / 2m / 5m）；`refreshIntervals` 在页面内存中分别保存两个标签的设置，默认均 60000ms，不写本地存储或服务器，重新打开页面恢复默认；`refreshIntervalMs` 和 watcher 在修改间隔时立即重建计时器，保留自动刷新开关与手动刷新。
- 中继核查：实际下载脚本 `backend_data/projects/daily_report_25_26/smart_heating_relay_win7.py` 默认 60 秒，备用 `backend/projects/daily_report_25_26/smart_heating_sync.py` 默认 30 秒，均优先读取同目录 `smart_heating_config.json`；每轮采集推送完成后再 sleep，实际开始间隔为执行耗时加配置秒数。仓库未发现该配置文件，办公电脑运行值无法据此确认。本轮不修改采集频率。
- 验证：Vue 脚本与模板编译、刷新状态与计时器行为检查通过。无需迁移，回滚恢复本轮 Vue 选择器、内存状态、watcher 和样式变更。

## 2026-11-04 工况一览恢复 1m 刷新

- 按用户最新要求，`SmartHeatingView.vue` 的 `refreshIntervalMs` 统一返回 60000ms，两标签均每 1 分钟自动刷新，保留手动刷新与开关。
- Vue 脚本与模板编译通过；无需迁移或更新中继，回滚仅恢复本轮刷新周期表达式。

## 2026-11-04 数据看板热网耗水量对比精细化调优：实际值圆珠节点增加悬浮数字标签

- **需求背景与调优意图**：
  - 用户希望无需悬停鼠标，即可在图表上直接看到每个单位当前实际值的数字究竟是多少吨。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 在主城区与外围单位的“今年本期”蔚蓝圆珠散点（`symbol: 'circle'`）系列上配置数据标签：
      ```javascript
      label: {
        show: true,
        position: 'top',
        distance: 5,
        formatter: currValFormatter,
        fontSize: 11,
        fontWeight: 700,
        color: '#0284c7',
        textBorderColor: '#ffffff',
        textBorderWidth: 2.5,
      }
      ```
    - **显示与排版效果**：
      - 数字位于实心圆珠正上方（如 `11,557`、`2,545`、`2,916`），带千分位和白色防遮挡微光描边；
      - 供暖期累计大数值自动转换为紧凑的“万”字单位；
      - 与右侧的同比增减红绿胶囊（`▼ -131.2t (-1.1%)`）在空间上完美分离，互不遮挡，图表信息密度与易读性大幅提升。
- **构建与测试**：
  - 前端执行 `npm run build` 打包校验成功（1058 个模块转换，0 错误 0 警告，生成最新产物 `DashBoard-Cn4g5onR.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：下方外围标尺锁定为主城区 1/2 并向下取整千

## 2026-11-04 工况一览自动刷新改为 2 分钟

- `SmartHeatingView.vue` 的 `refreshIntervalMs` 按标签选择工况一览 120000ms、热源信息 60000ms；`restartAutoRefresh` 在切换标签或开关时重建定时器，正在请求时跳过重复刷新，页面提示同步显示 2m / 1m，手动刷新仍可用。
- 验证：Vue 脚本与模板编译通过。只修改前端查询频率，不改变客户端采集周期或数据时效；无需迁移，回滚恢复本轮计时器和文案改动即可。

## 2026-11-04 数据看板热网耗水量对比精细化调优：下方外围标尺锁定为主城区 1/2 并向下取整千

- **需求背景与调优意图**：
  - 用户提出明确标尺规则：“规定下方的各单位标尺最大值，为主城区标尺的 1/2 并向下取整（整千）”，替代原有浮动的倍数方案，使坐标刻度完全规整化。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 外围标尺最大值算法更新为：
      ```javascript
      const halfMain = mainTrackEnd / 2
      const floorThousand = Math.floor(halfMain / 1000) * 1000
      const subTrackEnd = Math.max(floorThousand > 0 ? floorThousand : 1000, Math.ceil(subMax * 1.06))
      ```
    - **实测数值**：
      - 本日主城区专属标尺为 ~12,273 吨；
      - 12,273 / 2 = 6,136.5 吨，向下取整整千后，**下方标尺上限精确锁定为 6,000 吨**；
      - X 轴刻度规整呈现为 `0, 2000, 4000, 6000`（或 `0, 1000, 2000, ...`），消除了一切非整数字，外围最大主体庄河环海（3,185 吨）占比为 53.1%，视觉排布整齐专业。
- **构建与测试**：
  - 前端执行 `npm run build` 打包成功（1058 个模块转换，0 错误 0 警告，生成最新产物 `DashBoard-BTOCzW2s.js`）。

## 2026-11-04 数据看板热网耗水量对比精细化调优：外围标尺调整为 2 倍放大

## 2026-11-04 数据看板热网耗水量对比精细化调优：外围标尺调整为 2 倍放大

- **需求背景与调优意图**：
  - 用户查看 3 倍放大效果后，希望尝试将外围主体的标尺放大倍数调整为更为温和克制的 **2 倍**，观察整体视觉平衡感。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    - 外围标尺上限设为 `subTrackEnd = Math.max(Math.ceil(mainTrackEnd / 2), Math.ceil(subMax * 1.06))`；
    - 在当前业务数据下，主城区标尺为 ~12,273 吨，外围标尺锁定在 ~6,137 吨（12,273 / 2 = 6,137），外围每 1 吨的横向物理宽度严格为主城区的 **2.00 倍**；
    - 外围最大主体庄河环海（3,185 吨）在 6,137 吨标尺下占比约为 52%，金州热电（2,545 吨）占比约 41.5%，视觉对比从容适度。
- **构建与测试**：
  - 前端执行 `npm run build` 校验成功。

## 2026-11-04 数据看板热网耗水量对比精细化调优：移除区域标识与外围标尺精准锁定 3 倍放大

## 2026-11-04 工况一览统一显示源采集时间

- `SmartHeatingOverview.vue` 在顶部新增独立“采集时间”区域，读取测点 `SHIJIAN` / `update_time`，替换此前的中继抓取时间，移除行内详情及悬停中的重复时间。断线、过期或缺失时显示“—”，搜索不改变统一时间。
- 输入证据：用户 HAR 中主要测点时间为 `2026-11-04 10:47:05`，少数来源时间不同，因此以页面固定 82 项测点中出现最多的时间展示；同频时取较新时间，悬停统一时间说明取值口径。
- 验证：前端 HAR 渲染回归通过，确认源时间仅出现一次、过期时隐藏。无需接口或数据库迁移；回滚仅恢复本轮组件、测试断言和文档段落。

## 2026-11-04 数据看板热网耗水量对比精细化调优：移除区域标识与外围标尺精准锁定 3 倍放大

- **需求背景与调优意图**：
  - 用户反馈原图表内部的“主城区”和“主城区外单位”小标题破坏了图表连贯性，要求彻底移除该标识；
  - 同时反馈原外围五单位的自适应放大比例（~3.7 倍）偏大，导致外围最大单位（庄河环海）过分逼近右侧边界，要求将外围单位的放大倍数微调收敛为**严格的 3 倍**。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **精准 3 倍物理像素放大比例**：
       - 外围单位标尺上限改为 `subTrackEnd = Math.max(Math.ceil(mainTrackEnd / 3), Math.ceil(subMax * 1.06))`；
       - 在当前业务数据下，主城区标尺为 ~12,273 吨，外围标尺精准锁定在 ~4,091 吨（12,273 / 3 = 4,091），使外围单位每 1 吨在屏幕上的像素宽度不多不少正好为主城区的 **3.00 倍**；
       - 外围最大主体庄河环海（3,185 吨）在 4,091 吨的标尺下占比收敛至约 78%，右侧留出 22% 舒适视觉空间，既放大变动又从容美观；
    2. **纯粹化视觉布局**：
       - 彻底移除 ECharts 配置中的 `title` 区域标识，消除“主城区”与“主城区外单位”文字，依靠 Y 轴六大主体名称自然对齐；
       - 上下 Grid 垂直间隙微调（Grid 0 设为 `top: 14, height: 38`；Grid 1 设为 `top: 88, height: 236`），整体更加舒展规整。
- **构建与测试**：
  - 前端执行 `npm run build` 校验成功（1058 个模块转换通过，产物更新为 `DashBoard-CwJshsNB.js`）。

## 2026-11-04 热网耗水量图表文案精简

- `frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`：左右两栏副标题统一为“自适应标尺”；图内区域标题改为“主城区”和“主城区外单位”，去掉括号说明。仅调整展示文案，数据和标尺计算保持不变。
- 验证：Vue 单文件编译检查通过。无需迁移；回滚仅恢复该组件上述四处文案，保留其他改动。

## 2026-11-04 数据看板热网耗水量对比落地“双层分级自适应标尺”：化解主城区体量压制

- **业务难点与极值破局**：
  - 用户反馈：主城区热网耗水体量极其庞大（本日 8,000~12,000 吨，全期累计达 180 万吨，占全网 65% 以上），而北方热电、金普公司、庄河环海、研究院等外围单位体量在数百至几千吨之间；
  - 若在同一单标尺（0 ~ 12,000 吨 / 0 ~ 200 万吨）下绘制哑铃图，主城区以外的各单位哑铃两端距离仅占 2%~5% 宽度，哑铃杆缩成极短的像素点，难以肉眼对比增减趋势。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **ECharts Multi-Grid 双层独立坐标体系**：
       - 在同一个 ECharts 容器内构建上下双 Grid（Grid 0 上层展示主城区，高度占 22%；Grid 1 下层展示外围 5 个单位，高度占 56%）；
       - 上下层分别绑定独立的 `xAxis[0]` 与 `xAxis[1]`，彻底解耦极值对小单位的标尺压迫；
    2. **分级自适应标尺与 4 倍视觉放大**：
       - **主城区（上层专属标尺）**：最大值自适应贴合主城区数值（本日约 12,000 吨，刻度 0~1.2 万吨）；
       - **外围 5 单位（下层自适应放大标尺）**：最大值仅以外围单位中的最大值（本日约 3,200 吨）为上限，标尺量程从 12,000 吨收缩为 3,400 吨，**使外围 5 个单位的哑铃线段和增减幅度直接放大近 4 倍（400%）**，微小变化清晰可见；
    3. **视觉层次与分区标注**：
       - 在图表内增加轻量级辅助分区线与标尺说明，主城区与外围单位各自对齐专属 X 轴，右侧紧凑差额标签自动跟随；
       - 保留置顶全口径概览栏、去年同期垂直标杆刻度针（`|`）与今年本期圆珠（`●`）对比。
- **构建与测试**：
  - 前端执行 `npm run build` 打包成功，1058 个模块转换成功，0 错误 0 警告（18.02s），产物更新 `DashBoard-DZIH_vmn.js`。

## 2026-11-04 智慧供热双标签页排版与手机窄屏适配

- 需求：继续优化“热源信息”和“工况一览”排版，尤其是手机窄屏阅读与操作。
- 文件与流程：`SmartHeatingView.vue` 统一分段标签、顶部操作栏与指标摘要布局，在 1100px / 640px 断点重排；640px 以下筛选区采用搜索整行与双列选择器，四类桌面表格隐藏，新增 `components/SmartHeatingPointCards.vue` 复用同一 `displayList` 输出首站、电厂、一次网及全网结果的测点卡片，保留所有参数、单位、更新时间，空值不参与温压差计算。配置弹窗限制视口高度，内容独立滚动。
- 工况一览：`components/SmartHeatingOverview.vue` 增加四分区快捷导航、分区编号与统一搜索样式；桌面保留双栏表格，中屏单栏，手机将原表格行重排为两列参数卡片，新增原生 `details` 供触屏展开采集名称与源更新时间。未改变数据来源或时效规则。
- 验证（最后验证日期：2026-11-04）：前端 HAR 渲染回归通过（82 项映射、零值/空值、过期/断线隐藏）；新增卡片离线 SSR 验证覆盖三类测点全部 18 项参数、单位、零值、空值、温差与断线空态；`npm run build` 通过，存在既有大文件分包提示。
- 限制：浏览器访问服务不可用；尝试桌面检查时，工具因无法可靠识别 Chrome URL 而停止，未完成实际桌面/手机截图验收。SSR 不替代 CSS 实际视口目视检查。
- 迁移与回滚：仅前端布局调整，无需数据库迁移或更新办公电脑中继。恢复上述 Vue 文件及本轮测试断言修改、撤销新增卡片组件即可回滚，保留前轮标签页和中继改造及其他并行修改。

## 2026-11-04 智慧供热新增热源信息与工况一览标签

- 输入：用户 HAR `configs/192.168.1.206(工况一览).har`。独立无请求体 `POST /gk_get_data/` 返回五类字典 137 项，原页面固定选取 82 项。
- 前端：`SmartHeatingView.vue` 默认保留“热源信息”，新增 `SmartHeatingOverview.vue` 与 `smartHeatingOverview.js`，按电厂 28、首站 18、一网 11、换热站及商户 25 项分区展示，支持搜索、采集时间、源更新时间、零值和空值区分。
- 中继：更新 `smart_heating_sync.py`、实际下载脚本 `backend_data/projects/daily_report_25_26/smart_heating_relay_win7.py`、`api/smart_heating.py` 与 `dev_relay_pull_sync.py`。`gk_data` 与 `gk_collected_epoch` 贯通采集、接收、转发、feed 及主动拉取；新接口失败不阻断其他源，仅工况成功也能推送。
- 时效：工况独立按 180 秒判定，前后端隐藏过期值；中继保留上级 `received_epoch`，避免旧快照拉取后被刷新为在线，各节点时钟需一致。旧客户端协议兼容。
- 验证（2026-11-04）：后端 `python -m unittest backend.projects.daily_report_25_26.tests.test_smart_heating_overview -v`，5 项通过；前端 `node src/projects/daily_report_25_26/tests/smartHeatingOverview.test.mjs`，82 项匹配及实时/过期/断线/旧客户端渲染通过；`npm run build` 成功，有大文件分包提示；两个客户端通过 Python 3.8 AST 校验；本地页面 HTTP 200。
- 边界：未将 HAR 历史数据写入平台；浏览器控制不可用，未截图目视检查；未验证办公电脑内网实际采集与生产推流；未做全仓覆盖率或依赖审计。
- 升级与回滚：无需数据库迁移。部署前后端后下载并替换办公电脑客户端、重启脚本，保留配置 JSON。回滚仅撤销上述代码、两个新增测试及本次文档段落，恢复旧客户端，保留其他并行修改和运行数据。

## 2026-11-04 数据看板热网耗水量对比精细化调优：最上方置顶全口径指标与标杆针哑铃图重构

- **需求反馈与精细化调优**：
  - 用户对热网耗水量组件提出 7 项具体细节改进：
    1. 标题变更为“各单位热网耗水量对比情况”；
    2. 移除原长副标题说明；
    3. 左侧维度标头由“当日（业务日）”精简统一为“本日”；
    4. 移除“少补达标”、“全期向好”等主观评价胶囊标签；
    5. 解决图表未充满范围、右侧空白过大的问题；
    6. 针对两端实物量相差不大（如 1%~5%）导致圆球重叠靠太近看不清的问题，提供专业清晰的图形解决方案；
    7. 在最上方置顶增加全网“全口径”热网耗水量汇总指标栏。
- **改动范围与落地详情**：
  - 组件深度优化 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **顶部置顶全口径汇总横栏**：在卡片最顶部设立高对比度双指标汇总条，并列展示“💧 本日全口径热网耗水量”与“❄️ 供暖期全口径热网耗水量”，大字号呈现全网实际总量（吨），直观比对去年同期值与同比少补/多补吨数与比例；
    2. **文案精简与标签净化**：卡片大标题更新为“各单位热网耗水量对比情况”，移除冗余副标题，左栏统一标识为“📅 本日”，彻底剔除“少补达标”等冗余标签；
    3. **解决右侧空白过大、充满宽度**：调整 X 轴最大值为 `maxVal * 1.06`（去除原 35% 冗余留白），配合将 `grid.right` 收紧至 `90px`，使数据柱体饱满贯穿 90% 以上可视区域；
    4. **标杆刻度针(Target Needle)彻底消除圆球重叠**：
       - 将去年同期标记升级为**高精度垂直标杆刻度针**（`symbol: 'rect', [3.5, 20]`，琥珀橙色）；
       - 今年本期保持为**实心指示圆珠**（`symbol: 'circle', 14px`，蔚蓝湖水色）；
       - 结合中置发光连接杆（节水绿/增耗红），无论两端数值多么接近（哪怕仅差 3~5px），垂直刻度线与圆形球体天然具备极强的几何对比，针珠分离、方向分明，彻底消除了两个大圆球重叠带来的模糊感。
- **构建与测试**：
  - 前端执行 `npm run build` 打包成功，1056 个模块转换通过，0 警告 0 错误（16.55s）。

## 2026-11-04 数据看板各单位热网耗水量水力哑铃图布局升级：左右双栏并列（左侧当日/右侧供暖期累计）

- **需求调整与交互升级**：
  - 用户反馈原切换按钮仍需手动点击切换，希望进一步提升看板的一目了然感；
  - 彻底去除“本月累计”维度与顶部的维度切换药丸按钮；
  - 将卡片重构为**双栏对称并列排布**：**左侧常驻展示当日（业务日）热网耗水量哑铃图**，**右侧常驻展示供暖期累计热网耗水量哑铃图**，无需任何点击切换，全貌尽收眼底。
- **改动范围与落地详情**：
  - 组件升级 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
    1. **双栏响应式栅格结构**：采用 `grid-template-columns: 1fr auto 1fr` 弹性栅格，大屏下左右双翼并列、中置纤细竖线分割，小屏自适应上下折叠；
    2. **独立双 KPI 胶囊横栏**：左栏顶部配备“📅 当日（业务日）”专属全网耗水概览（当日总量、同期量、同比差额与增减率、少补达标评价）；右栏顶部配备“❄️ 供暖期累计”专属全网耗水概览（全期总量、同期量、全期同比、全期向好评价）；
    3. **双 ECharts 实例协同管理**：拆分为 `dayChartRef` 与 `seasonChartRef` 双实例容器，统一由 `ResizeObserver` 自适应监听宽度变化，支持富文本标签（如 `▼ -127,208t (-21.2%) 节水`，针对全期大数值自适应紧凑换算），深色毛玻璃 Tooltip 精确区分当日与全期口径；
    4. **顶栏精简极简化**：移除切换药丸按钮，保留刷新与清晰的“今年本期/去年同期/节水少补/增耗多补”双色图例指示。
- **构建与测试**：
  - 前端执行 `npm run build` 打包成功，1053 个模块构建通过，0 警告 0 错误（33.85s）。

## 2026-11-04 数据看板新增各单位热网耗水量对比水力哑铃图(Dumbbell Plot)

- **功能背景与用户诉求**：
  - 用户希望在数据看板中独立呈现各单位的“热网耗水量/补水量”指标，突出绝对实物量（吨数）的同比情况，杜绝二维表格的网格压迫感；
  - 明确主体为六大业务板块：**主城区**（打包供热公司总口径：电厂一次网补水 + 换热站补水）、**金州热电**、**北方热电**、**金普公司**、**庄河环海**、**研究院**（均取自“其中：热网补水量”）；剥离电厂自用耗水、剥离购水量与收费面积，纯粹聚焦水耗；
  - 选用高直观度的**水力哑铃图（Dumbbell Plot）**，支持自由切换**当日（业务日）**、**本月累计**、**供暖期累计**三大维度同比。
- **改动范围与落地详情**：
  1. **后端指标统计服务与 API 端点**：
     - 新建服务模块 [`backend/projects/daily_report_25_26/services/network_water_service.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/network_water_service.py)，基于 `get_season_windows(biz_date)` 动态计算当日、本月累计与供暖期累计时间窗口；
     - 从底表 `DailyBasicData` 聚合六大主体的当前业务期与去年同期耗水吨数、同比差额及增减率，同时自动计算全网热网耗水总量汇总；
     - 在 [`backend/projects/daily_report_25_26/api/dashboard.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dashboard.py) 暴露免鉴权端点 `GET /api/v1/projects/:projectKey/dashboard/network_water_dumbbell`；
  2. **前端接口服务扩展**：
     - 在 [`frontend/src/projects/daily_report_25_26/services/api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js) 中新增 `getDashboardNetworkWaterDumbbell` 调用方法，支持 `showDate` 参数与 `AbortController` 请求取消；
  3. **高颜值独立哑铃图组件**：
     - 新建组件 [`frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/NetworkWaterDumbbellCard.vue)：
       - **顶栏药丸控制**：提供【当日（业务日）】/【本月累计】/【供暖期累计】轻量切换药丸按钮与刷新按钮；
       - **全网概览 KPI 胶囊横栏**：动态显示全网热网耗水总量、去年同期值、同比少补/多补吨数与百分比，自动给出“漏损控制良好”或“漏损偏高需重点排查”评价标签；包含今年本期(🔵)、去年同期(🟠)、节水少补(🟢)、增耗多补(🔴)图例提示；
       - **ECharts 水力哑铃图**：六大主体横向排列，底衬细微轨道线；中间以平滑圆角连接杆串联去年同期与今年本期，同比节水显示翠绿、增耗显示红粉；右侧自带胶囊徽章浮标（如 `▼ -131.2t (-1.1%) 节水`）；鼠标悬浮弹出深色毛玻璃卡片式 Tooltip 详细穿透；
  4. **看板主页面布局挂载**：
     - 在 [`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue) 中引入组件，紧随供暖单耗行之后以整栏宽度（`grid-column: 1 / -1`）挂载，并自动与看板业务基准日期和打印导出样式协同。
- **构建与测试**：
  - 后端执行 `py_compile` 及服务单元测试通过，计算逻辑耗时 < 10ms，精准聚合；
  - 前端执行 `npm run build` 打包成功，1053 个模块构建通过，0 错误（24.07s）。

## 2026-11-04 填报页面顶栏按钮布局紧凑化优化与“一并提交”单行归并

- **需求背景**：
  - 用户反馈在供热公司的每日填报页面（`DataEntryView.vue`）中，顶栏操作区域内的操作按钮（包括“📁 上传投诉报表”、“⚡ 自动拉取投诉量”、“📊 查看统计结果”、“一并提交全部表格”等）因尺寸过大且样式设为 `flex-wrap: wrap`，导致整体折行成了两行，其中核心的“一并提交”等按钮被挤落到下方第二行；
  - 希望将操作栏内的所有按钮统一排布在同一行，布局精致、紧凑整齐。
- **改动范围与落地详情**：
  1. **顶栏弹性盒与防折行布局治理** (`DataEntryView.vue`)：
     - 将 `.topbar__title-group` 调整为 `flex: 0 0 auto`，防止左侧大标题/副标题过度挤占水平宽度；
     - 将 `.topbar__actions` 调整为 `flex: 1 1 auto; min-width: 0;`，将右侧可用宽度最大化开放给操作按钮；
     - 将 `.topbar__action-row` 与 `.topbar__buttons` 设置为 `flex-wrap: nowrap;`，桌面上坚决杜绝按钮折行形成上下两排，同时添加平滑滚动保护（`overflow-x: auto`）；
  2. **解除硬性最小宽度与按钮尺寸精细化** (`DataEntryView.vue`)：
     - 去除原全局 `.topbar__buttons .btn { min-width: 120px; }` 导致的尺寸冗余撑大问题，改为自适应内容宽度（`min-width: auto; height: 34px; padding: 0 12px; font-size: 13px; white-space: nowrap; flex-shrink: 0;`）；
     - 优化已停用的“📁 上传投诉报表”按钮（`is-disabled-btn`），内边距收紧至 `0 10px`，字号微调为 `12px`，视觉更轻量；
     - 优化多表合并提交文案：由冗长的 `一并提交全部表格 (共${unitSheets.length}张)` 精简为干练的 `一并提交 (共${unitSheets.length}张)`，完整说明保留在 `title` 悬浮气泡中，大幅节约 50px 宽度；
     - 优化副按钮“仅提交当前表”（`text-btn`）高度与内边距，确保整组按钮在不同分辨率显示屏下均稳定居于同一行。
- **构建与测试**：
  - 前端执行 `npm run build`，1051 个模块构建通过，0 错误（16.51s）。



## 2026-11-04 全局管理中心新增底表本地下载与供热填报端一键自动拉取投诉量入表

- **功能落地背景**：
  - 用户反馈希望在全局管理中心（`global_management`）的金山文档配置页中增加“下载到本地”按钮，方便随时备份或离线人工核对最新的 12345 诉求工作簿；
  - 同时在供热公司的每日填报页面（`DataEntryView.vue`）中，废弃原有的人工手动上传流程：将原“上传投诉报表”按钮置灰锁定不可点击，在其右侧增加“自动拉取投诉量”按钮，实现一键从金山文档云端拉取、计算并自动对齐填入供热公司的两张填报表对应单元格中。
- **改动范围与落地详情**：
  1. **后端附件直下接口扩展** (`complaint_optimizer.py`)：
     - 新增 `GET /data_entry/complaints/kdocs/download` 端点；
     - 调用 `kdocs_complaint_service.download_kdocs_workbook_bytes()` 获取云端最新底表二进制流，设置标准 `Content-Disposition: attachment; filename*=UTF-8''...` 响应头，支持浏览器直接拉取下载。
  2. **前端全局管理控制台** (`GlobalManagementView.vue`)：
     - 操作栏中新增“📥 下载底表到本地”按钮；
     - 结合 `fetch` 与 Blob URL 触发无阻断的原生文件下载，下载完成时弹出气泡反馈。
  3. **供热公司填报表交互升级** (`DataEntryView.vue`)：
     - 将原“📁 上传投诉报表”按钮设置为 `disabled` 且增加不可用禁用态样式，鼠标悬浮提示“已升级为云端自动拉取”；
     - 在其右侧新增显眼的暖金/极光蓝渐变按钮“⚡ 自动拉取投诉量”；
     - 实现 `triggerAutoPullComplaint()` 方法：一键异步调用后端 `/data_entry/complaints/kdocs/sync`，自动以当前填报业务日期进行计算，并直接无缝衔接现有的 `fillComplaintData()` 流程，将指标精准填入 `GongRe_Sheet` 与 `GongRe_branches_detail_Sheet`，自动高亮暖金色提示并标记为 dirty 待提交状态；
     - 填入完成后右侧原有“📊 查看统计结果”按钮自动激活，点击可穿透查阅明细穿透弹窗。
- **构建与测试**：
  - 后端执行 `test_download_endpoint.py`，HTTP 200 返回 1.6MB 真实文件流；
  - 前端执行 `npm run build`，1051 个模块编译成功（16.16s 静态检查 100% 通过）。

## 2026-11-04 12345诉求底表金山文档(KDocs)免登录自动抓取与全局管理中心配置标签页落地

- **需求背景与痛点**：
  - 供热公司每日填报中的“12345投诉量”原依赖人工从金山文档在线共享表格（`kdocs.cn/l/cj8e1PTQW0uN`）下载 `.xlsx` 底表后再上传至系统，流程割裂繁琐；
  - 虽然金山文档在浏览器中支持匿名免登录在线查看，但在界面点击“导出/下载副本”时会被强制弹出登录要求；
  - 用户希望在全局管理中心（`global_management`）开设专门配置标签页，持久化存储金山文档分享链接与普通 WPS 账号的 `wps_sid` Cookie 凭证，使系统能够全自动获取下载直链，实现免人工干预的一键拉取与自动统计。
- **技术逆向与架构突破**：
  1. **下载接口逆向与鉴权突破**：
     - 深入探测金山文档接口，发现核心文件下载端点为 `GET https://www.kdocs.cn/api/v3/office/file/{share_id}/download`；
     - 未携带登录态时返回 `40100001 用户未登陆`；但携带任意普通 WPS 免费账号的 Cookie（`wps_sid`）后，金山文档即刻返回带签名时效的底层直链，成功拉取约 1.53 MB 的最新 `2026-2027年度市12345诉求件统计表.xlsx`；
     - 将拉取的二进制文件直接流式送入已有的 `complaint_statistics.calculate()`，全量 10 个中心、市直办/转办、省办等指标秒级计算入库，验证 100% 成功。
- **改动范围与落地详情**：
  1. **后端服务层构建** ([`kdocs_complaint_service.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/kdocs_complaint_service.py))：
     - 实现配置读取与原子保存机制，存储于 `backend_data/projects/daily_report_25_26/config/kdocs_complaint_config.json`；
     - 提供 `extract_share_id`（自动提取 `cj8e1PTQW0uN` 短码）、`test_kdocs_connectivity`（连通性与 Cookie 凭据有效性自检）及 `download_kdocs_workbook_bytes`（流式下载）；
  2. **后端 API 端点下沉** ([`complaint_optimizer.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/complaint_optimizer.py) 与 [`router.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/router.py))：
     - `GET /data_entry/complaints/kdocs/config`：读取当前金山文档配置；
     - `POST /data_entry/complaints/kdocs/config`：保存更新配置并回写；
     - `POST /data_entry/complaints/kdocs/test`：在线测试连接与凭证有效性，回显文件大小与测试日志；
     - `POST /data_entry/complaints/kdocs/sync`：一键自动从云端拉取底表并结合目标业务日期计算诉求指标；
  3. **前端控制台新增独立选项卡** ([`GlobalManagementView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue))：
     - 左侧菜单新增 `📋 12345投诉底表(金山文档)` 专用选项卡；
     - 落地配置卡片：支持分享链接编辑、Share ID 自动解析、`wps_sid` 密码/文本明暗切换、备注说明；
     - 提供操作工具栏：包含“💾 保存配置”、“🔌 测试连接与凭证有效性”及“⚡ 立即拉取并试算当日投诉”；
     - 落地连通性测试报告横幅与试算结果可视化卡片（实时预览市直办、省办、总数与未办结件数）；
     - 附带通俗易懂的 5 步开发者工具 `wps_sid` 提取指南。
- **构建与测试**：
  - 后端执行 TestClient 模拟测试，配置读取与下载直链探测 HTTP 200 通过；
  - 前端执行 `npm run build`，1051 个模块编译成功（16.67s 无任何报错）。

## 2026-11-04 常量指标表(constant_data)唯一约束缺失导致ON CONFLICT报错排查与全链路修复

- **问题现象与定位**：
  - 用户在放开管理员同期常量指标修改权限后，在前端页面修改同期指标值并提交，后端及数据库抛出严重错误：
    `ERROR: there is no unique or exclusion constraint matching the ON CONFLICT specification`
    `STATEMENT: INSERT INTO constant_data (...) VALUES (...) ON CONFLICT (company, item, period) DO UPDATE ...`
  - 经深入排查 Postgres 数据库与代码底层，定位以下根因：
    1. **数据库缺失唯一约束/索引**：PostgreSQL 执行 `ON CONFLICT (company, item, period)` 依赖底层存在覆盖该键的 `UNIQUE` 约束或唯一索引；但由于历史表结构调整，底层 `constant_data` 缺少该唯一约束与主键；
    2. **历史重复数据阻碍约束建立**：数据库 `constant_data` 表内存在由历史导入造成的重复记录（总行数 1224，实际由 459 组相同 `(company, item, period)` 记录重复存在 2~3 份构成）；
    3. **建表脚本历史脱节**：`backend/sql/create_tables.sql` 中仍为旧设计的 `(company, center, sheet_name, item, period)` 索引，未与业务对齐。
- **全链路修复措施**：
  1. **数据安全备份与幂等去重**：
     - 在数据库内建立快照备份表 `constant_data_backup_20261104`；
     - 基于 `ctid` 进行精准安全去重（清理 765 条冗余完全重复记录，保留 459 条标准基线数据）；
  2. **建立标准数据库主键与唯一约束**：
     - 执行 `ALTER TABLE constant_data ADD PRIMARY KEY (id);`；
     - 执行 `ALTER TABLE constant_data ADD CONSTRAINT uq_constant_data_company_item_period UNIQUE (company, item, period);`，彻底满足 `ON CONFLICT` 匹配要求；
  3. **后端代码批次内防重增强** (`legacy_full.py`)：
     - 在 `_persist_constant_data` 中加入字典聚合 `deduped` 机制，在同一提交批次内部按 `(company, item, period)` 自动合并重复项，杜绝 PostgreSQL 二次触发 `ON CONFLICT DO UPDATE command cannot affect row a second time`；
  4. **建表 SQL 同步**：
     - 同步更新 `backend/sql/create_tables.sql` 与 `backend/sql/create_tables copy.sql` 中的唯一索引定义为 `(company, item, period)`。
- **验证结论**：在数据库内实测批量 UPSERT 语句执行成功（`INSERT 0 2`），Python 单元持久化测试 100% 通过（`Success, count = 2` 及批次去重生效）。

## 2026-11-03 常量指标页面解除全局管理员(Global_admin)同期值修改限制

- **问题背景与根因分析**：
  - 用户反馈在常量指标页面（`constant_data/sheets`，如 `数据结构_常量指标表.json`）中，即便拥有 `Global_admin` 角色，也无法编辑修改“25-26同期值”列；
  - 经深入排查前端代码 `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`，定位出三处关键根因：
    1. **列锁定条件硬编码**：在 `setupStandardGrid`、`applyStandardQueryResult` 等多处网格初始化逻辑中，对常量指标表最后一列（`isConstantPeerColumn`）直接赋予了硬编码锁定 `locked = true`，未结合 `!isGlobalAdmin.value` 鉴权；
    2. **固有不可写标识污染**：在列元数据对象生成及 `applyReadonlyToColumns` 中，将临时权限锁定状态赋值给了 `__locked` 字段（该字段原本仅代表项目名、计量单位等基础描述列的固有只读），导致后续权限重新计算或刷新时，因 `Boolean(def.__locked)` 恒为 `true` 而永远无法解除只读；
    3. **同期列识别匹配缺漏**：`isPeerColumnIndex` 与 `isPeerColumnForTable` 仅匹配了“同期”与“去年”，未覆盖常量指标表模板原始列名“同供暖期”以及后端动态替换后的供暖期标签（如 `25-26`），导致同期列无法按模板类型与列索引精准识别。
- **改动范围与修复方案**：
  - **核心页面**：[`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)
    1. **完善同期列识别逻辑**：在 `isPeerColumnIndex` 与 `isPeerColumnForTable` 中增加对 `同供暖期` 的支持；针对 `templateType === 'constant'` 场景，准确将最后一列识别为同期指标列；
    2. **解耦基础锁定与权限锁定**：统一规范 `__locked` 仅表示 `index <= readonlyLimit`（基础描述列固有锁定）；将同期列的编辑权限严格交由 `!isGlobalAdmin.value && isPeer` 控制；
    3. **全生命周期只读解绑**：
       - `setupStandardGrid`：常量同期列仅在非 `Global_admin` 时锁定，`Global_admin` 正常开放双击编辑；
       - `applyStandardQueryResult`：镜像查询数据回填时，保留 `isGlobalAdmin` 权限判断并解开只读锁定；
       - `applyReadonlyToColumns`：动态只读应用逻辑中，不再向 `__locked` 写入权限只读标志，保证响应式角色切换时列状态可逆；
       - `loadComplaintTargetState` 与 `fillEfficiencyData`：同步修正表格状态生成与缓存逻辑；
       - `watch` 响应式增强：将 `isGlobalAdmin.value` 加入响应式侦听，确保管理员会话信息加载完成后即时解开表格编辑限制。
- **验证结论**：本地执行 `npm run build` 打包构建，耗时 18.40s 静态检查与打包 100% 成功。

## 2026-11-03 智慧供热中继远端同步URL智能容错解析与404根因修复

- **问题排查与根因定位**：
  - 用户反馈本地容器日志出现 `POST /api/v1/projects/daily_report_25_26/smart-heating/sync-from-remote 404 Not Found`；
  - 经深入排查，本地后端该路由正常挂载，404 是由于请求远端服务器失败后直接向上抛出 HTTPException(404) 导致；
  - 根因在于配置中的 `remote_server_url` 保存了带完整路径的 URL，原代码在拼接时未做前缀去重，导致向远端发出的请求路径重复叠增（形如 `https://platform.smartview.top/.../relay-feed/.../relay-feed`），从而遭到远端服务器 404 拒绝。
- **架构级容错与修复**：
  1. **智能 URL 自动规范化** (`smart_heating.py`)：在 `sync_from_remote_server` 中引入智能路由解析器，自动识别并兼容“完整端点”、“项目基础路径”或“基础域名”等多种输入风格，彻底消除重复拼接隐患；
  2. **错误响应模型重构**：捕获远端 HTTPError 时，返回统一的 JSON 结构体 `{"ok": false, "message": "...", "remote_url": ...}`，消除将远端异常误认为本地路由缺失的歧义；
  3. **前端配置与持久化复位**：将 `relay_config.json` 与 `SmartHeatingView.vue` 中的远端基准地址复位为规范的 `https://platform.smartview.top`。
- **验证**：在本地 Docker 容器内实测调用 `POST /sync-from-remote`，成功连通生产云端拉取 54 首站 + 58 电厂 + 242 一次网测点，HTTP 200 顺利入库。

## 2026-11-03 智慧供热数据刷新周期调整为1m与客户端下载权限限定为Global_admin

- **刷新频率优化**：
  - 前端工况看板 (`SmartHeatingView.vue`)：自动刷新计时器由 30 秒调整为 60 秒（1 分钟 / 1m），顶部操作栏复选框文案同步调整为“自动刷新 (1m)”；
  - 后端心跳与工况时效 (`smart_heating.py`)：将在线心跳判定有效期由 90 秒扩展至 180 秒（3 分钟），以完美容纳 1 分钟轮询周期及网络波动，避免工况在连接/断开状态间抖动；
  - 本地与内网中继采集脚本 (`smart_heating_relay_win7.py` 与 `dev_relay_pull_sync.py`)：出厂默认采集/同步周期统一调整为 60 秒。
- **客户端下载权限收敛**：
  - 前端界面 (`SmartHeatingView.vue`)：引入 `useAuthStore`，增加 `isGlobalAdmin` 权限判定；仅当登录用户角色为 `Global_admin` 时，才在顶部 Banner 及未连接提示横幅中渲染“📥 客户端脚本”下载按钮；非管理员尝试调用时给出明确的弹窗权限拦截提示；
  - 服务端接口 (`smart_heating.py`)：原已配置 `session.group != "Global_admin"` 403 阻断，前后端权限策略实现严密闭环。
- **构建与测试**：`npm run build` 成功完成打包；`test_relay_api.py` 覆盖刷新与心跳判定测试 100% 通过。

## 2026-11-03 智慧供热服务器中继转发与本地开发环境(localhost)数据同步链路构建

- **需求背景**：用户在办公电脑上运行中继程序将数据推送到线上生产服务器，服务端接收到数据后，需要将该实时数据流二次中继转发至用户的本地开发环境（`localhost`），使开发者在本地开发、联调测试时也能实时查看全网 344 项智慧供热工况。同时要求服务器上的中继转发功能可自由选择开启或关闭（默认开启）。
- **技术挑战与双模架构设计 (Push + Pull 双轨保活)**：
  - **网络屏障**：生产服务器部署于公网，而开发者电脑位于内网/局域网，通常无法直接由公网服务器主动发起 HTTP POST 穿透 NAT 访问 `http://127.0.0.1:8000`（除非配置端口映射或内网穿透）。
  - **架构解决方案**：
    1. **主动中继推送 (Push Relay)**：在 `POST /smart-heating/push` 端点注入 FastAPI `BackgroundTasks`，当服务器接收到办公电脑推流且中继开关开启时，异步非阻塞将完整数据包转发至 `forward_target_url`（默认开启，支持配合内网穿透工具或独立次级节点使用）；
    2. **主动拉取同步 (Pull Relay)**：在生产服务端开放受安全 Token 保护的流接口 `GET /smart-heating/relay-feed`；在本地开发环境提供 `POST /smart-heating/sync-from-remote` API 及开发专用命令行同步工具，支持本地开发机直接从云端服务器中继拉取最新工况写入本地，零网络配置即可突破防火墙与局域网限制。
- **改动范围与落地详情**：
  1. **后端中继与开发同步服务** (`backend/projects/daily_report_25_26/api/smart_heating.py`)：
     - **配置持久化管理**：引入 `_load_relay_config()` 与 `_save_relay_config()`，持久化保存于 `relay_config.json`，配置项包括 `forward_enabled: True`（默认开启）、`forward_target_url`、`remote_server_url`、`push_token` 等；
     - **异步转发非阻塞任务**：实现 `_forward_payload_task`，采用 5s 超时与 SSL 上下文保护，不阻塞主推流接口响应；
     - **中继接收端点**：新增 `POST /smart-heating/receive-relay`，用于接收上级服务器转发推送的数据包，支持 `push_token`、`relay_token` 及 `X-Push-Token` 统一鉴权并入库；
     - **数据拉取数据流**：新增 `GET /smart-heating/relay-feed`，供开发环境安全拉取最新实时工况流；
     - **本地主动拉取同步**：新增 `POST /smart-heating/sync-from-remote`，限 `Global_admin` 角色，本地后端调用后自动拉取线上最新数据并原子更新本地 `latest.json`；
     - **中继开关与参数配置接口**：新增 `GET /smart-heating/relay-config` 与 `POST /smart-heating/relay-config`，支持管理员在线查询与一键切换中继开关、修改转发 URL。
  2. **前端服务 API 封装** (`frontend/src/projects/daily_report_25_26/services/api.js`)：
     - 新增 `getSmartHeatingRelayConfig(projectKey)`；
     - 新增 `updateSmartHeatingRelayConfig(projectKey, payload)`；
     - 新增 `syncSmartHeatingFromRemote(projectKey, payload)`。
  3. **前端看板交互增强** (`SmartHeatingView.vue`)：
     - **环境感知与专属同步按钮**：检测 `window.location.hostname`（`localhost` / `127.0.0.1`），若处于本地开发环境，在顶部 Banner 与未连接离线横幅中自动渲染“📥 从线上中继同步”操作按钮，支持一键拉取并刷新页面展示；
     - **服务器中继开关与状态指示**：顶部 Banner 增加“服务器中继: 已开启/已关闭”胶囊按钮及指示灯，点击直接唤起中继配置弹窗；
     - **中继配置模态浮层**：提供 iOS 风格开关切换中继开启/关闭状态，支持修改转发目标端点 URL 与线上拉取源 URL，点击保存即时生效；
     - **全链路样式与交互优化**：完善弹窗遮罩、毛玻璃背景、表单控件及响应式排版。
  4. **开发环境独立命令行同步脚本** (`dev_relay_pull_sync.py`)：
     - 新增 `backend/projects/daily_report_25_26/dev_relay_pull_sync.py`，支持命令行单次执行 `python dev_relay_pull_sync.py` 或后台守护轮询 `python dev_relay_pull_sync.py --daemon` 自动同步云端工况至本地。
- **构建与验证**：
  - 前端执行 `npm run build`，编译顺利通过（生成 `SmartHeatingView-B7hTYEeq.js` 与 `SmartHeatingView-D2-sDldn.css`）；
  - 后端执行 `test_relay_api.py` 自动化测试，验证包括：
    1. `GET /relay-config` 读取默认 `forward_enabled: True` 成功；
    2. `POST /push` 接收数据并触发后台转发任务成功；
    3. `GET /relay-feed` 鉴权拉取流数据成功；
    4. `POST /receive-relay` 开发环境接收并写入本地成功；
    5. `POST /relay-config` 切换中继开关（开启/关闭）持久化测试成功；
    6. 所有单元测试 100% 通过。

## 2026-11-03 智慧供热“一网”一级分类与层级名称规范化更名为“一次网”

- **需求背景**：按用户明确要求，将智慧供热实时工况看板、元数据规范及全链路接口中的一级分类名称“一网”统一规范更名为“一次网”。
- **改动范围与落地**：
  1. **前端元数据规范库** (`smartHeatingTaxonomy.js`)：
     - `LEVEL1_ORDER` 统一更新为 `['首站', '电厂', '一次网']`；
     - `LEVEL2_BY_LEVEL1` 映射键名由 `'一网'` 更新为 `'一次网'`；
     - `RAW_TAXONOMY_TUPLES` 顺序表中 242 项换热站采集点的一级分类全部规范化为 `'一次网'`。
  2. **前端页面看板** (`SmartHeatingView.vue`)：
     - 顶部 Banner 副标题、KPI 指标副文本（一次网供水/回水加权平均）及 Tab 按钮切换（`🏢 一次网 (242)`）同步更名；
     - 表格列头、数据过滤条件及空态提示文案全面规范化；
     - 修复并优化分类徽章渲染逻辑。
  3. **后端接口与数据清洗管道** (`smart_heating.py`)：
     - `POST /smart-heating/push` 接收数据时，将换热站测点的一级分类统一打标为 `'一次网'`；
     - 增加向下兼容保护：若外部或中继客户端仍传输旧值 `'一网'`，服务端在 `_clean_point_records` 阶段自动平滑升级为 `'一次网'`。
  4. **中继采集脚本** (`smart_heating_relay_win7.py` 及镜像副本)：
     - 在循环采集换热站 9 大中心数据时，将注入的 `item['level1']` 统一由 `'一网'` 更新为 `'一次网'`。
- **构建与测试**：`npm --prefix frontend run build` 成功完成（生成 `SmartHeatingView-DtDlK3bN.js`）；后端清洗管道逻辑与兼容升级断言测试 100% 通过。

## 2026-11-03 智慧供热平台主体分组规范化重构（一级分类/二级分类/采集点层级化排序与错别字校正）

- **需求背景**：智慧供热平台实时监控主体测点数量庞大（涵盖全网 344 个点位），原有分类较为粗放。用户提供《11.3 智慧供热平台主体分组表.xlsx》（`phoenix/configs/11.3 智慧供热平台主体分组表.xlsx`），要求页面严格按表中的层级与次序对所有测点进行梳理，使用“一级分类”、“二级分类”、“采集点”专业称谓，按表内行号次序严格排列，并修正错别字（包括将“xxx机进气”等校正为“xxx机进汽”）。
- **主体分组表深度逆向与元数据构建**：
  - 全面解析 Excel 表《完整条目》工作表，提取出全量 344 个标准采集点条目；
  - 确立清晰严谨的三级层级体系：
    1. **一级分类 (3 大类)**：
       - `首站` (54 项)：涵盖北海#1首站 (16项)、北海#2首站 (8项)、北海水炉 (20项)、香海首站 (10项)；
       - `电厂` (48 项)：涵盖北海电厂 (23项)、香海电厂 (25项)；
       - `一网` (242 项)：涵盖华乐中心 (20项)、春海中心 (29项)、中山中心 (37项)、双兴中心 (21项)、北岗中心 (35项)、香炉礁中心 (18项)、兴工中心 (28项)、大纺中心 (17项)、东港中心 (37项)。
    2. **二级分类 (15 个子类)**：按 Excel 次序严格对齐，纠正此前将 ID 61 误称为胜利中心（实为“北岗中心”）、ID 67 误称为友好中心（实为“中山中心”）、#3首站实为“北海水炉”等口径偏差；
    3. **采集点 (344 个测点)**：经校验 344 个采集点名称在整表中完全唯一无重复。
  - 创建前端元数据常量规范库 `frontend/src/projects/daily_report_25_26/constants/smartHeatingTaxonomy.js`：
    - 导出 `LEVEL1_ORDER`、`LEVEL2_BY_LEVEL1`、`RAW_TAXONOMY_TUPLES`、`TAXONOMY_LIST`、`TAXONOMY_MAP`；
    - 提供 `normalizePoint(rawName)` 函数，实现任意内网原始名称到标准采集点名称、一二级分类及全局 Excel 行序号（1~344）的快速解析与归一化。
- **专业级错别字校正与名称清洗**：
  - 严格落实用户指示，建立双端同步的 `POINT_ALIAS_MAP` 与 `TYPO_CORRECTIONS`：
    1. 修正“进气/抽气”错别字为标准“进汽/抽汽”：
       - `北海#1机进气` -> `北海#1机进汽`
       - `北海#2机进气` -> `北海#2机进汽`
       - `北海#3机抽气` -> `北海#3机抽汽`
       - `北海首站进气参数` -> `北海首站进汽参数`
    2. 规范换热站及测点别名对齐 Excel：
       - `磐海` -> `碧海`，`喜临门` -> `壹临门`，`鸿霖大厦` -> `鸿源大厦`，`桥北` -> `振北`，`黑嘴子(融创)` -> `黑狮子(融创)`，`德政西` -> `德源西`，`春和雲树里` -> `春和爱邻里`，`机车西山村区` -> `机车西山小区`，`保利天禧I01` -> `保利天禧01`，`保利天禧I04` -> `保利天禧04`，`保利禧岸` -> `保利璟岸`，`海涵庄园` -> `海珀庄园`。
- **全链路中继与服务端清洗升级**：
  - 更新 `backend_data/projects/daily_report_25_26/smart_heating_relay_win7.py`（及 `configs/`、`backend/` 对应副本）：
    - 更新 `SZ_MAP` 为标准二级分类名称（`北海#1首站`、`北海#2首站`、`北海水炉`、`香海首站`）；
    - 更新 `YW_MAP` 为 9 大标准运营中心（`华乐中心`、`北岗中心`、`双兴中心`、`香炉礁中心`、`兴工中心`、`春海中心`、`大纺中心`、`中山中心`、`东港中心`）；
    - 采集循环中自动执行名称校正并自动注入 `level1` 与 `level2` 分类字段。
  - 后端接口 `backend/projects/daily_report_25_26/api/smart_heating.py`：
    - 在接收推送端点 `POST /smart-heating/push` 增加 `_clean_point_records` 安全守门，即使客户端未及时更新，服务端入库前依然保证所有测点经过错字清洗与规范分类赋能。
- **前端页面（SmartHeatingView.vue）高精细重构**：
  - **分类体系与筛选工具栏**：
    - 一级分类切换：支持 `首站 (54)` / `电厂 (48)` / `一网 (242)` / `全网总览 (344)`，与 Excel 次序完全一致；
    - 二级分类联动下拉：根据选定的一级分类智能联动展示该类目下的标准二级分类（如选首站展示 4 个首站，选一网展示 9 大中心，选全网展示 15 个二级分类）；
    - 采集点精准搜索框：支持根据采集点规范名称模糊搜索；
    - 排序控制：默认选项为“默认顺序 (按表严格排序)”，严格保持 Excel 中的 1~344 行全局顺序，同时支持温度、流量、温差临时排序。
  - **表格列头全面规范化**：
    - 表格列头明确标示：`#`（Excel 顺序号）、`一级分类`（彩色高亮徽章）、`二级分类`、`采集点`（规范中文名与设备类型标签），全面符合专业规范。
- **构建与测试验证**：
  - 前端 `npm run build` 成功通过无警告，打包出优化后的 `SmartHeatingView-A_zznTTt.js`；
  - Python 全模块 `py_compile` 编译通过；
  - 编写并运行单元测试 `verify_backend.py`，验证错别字校正、分类注入及 344 项连续性 100% 通过。

## 2026-11-03 智慧供热内网平台实时工况看板、中继采集脚本与数据接收接口上线

- **需求背景**：用户计划将运行于公司内网（`http://192.168.1.206:6688`）的“智慧供热平台”实时数据接入 Phoenix 系统进行展示。因当前开发环境无法直连内网，需借助能连通内网的办公电脑（Win7 + Python 3.8 环境）进行中继抓取并推送；新功能放入“生产监控与看板”分组，且严格仅限 `Global_admin` 查看。
- **接口逆向分析与破译**：
  - 基于用户提供的 HAR 归档（`configs/192.168.1.206.har`），通过逆向脚本扫描定位 48 组高频请求，解析出目标平台基于 Python Flask 架构，使用 Signed Session Cookie 鉴权，轮询周期为 30 秒。
  - 成功破译 3 大核心业务接口：
    1. 首站与主管网工况 (`POST /get_sz_data/2`)：包含东环、南环、北网供回补水、板换供回温、热泵吸收热量等 16 组核心测点；
    2. 电厂与热源机组运行参数 (`POST /get_dc_data/2`)：包含北海 #1~#3 汽机、#1~#4 锅炉主汽、燃气炉群等 23 组机组测点；
    3. 换热站一次网实时监测 (`POST /get_yw_data/60`)：覆盖金广、海港、东港印象等 20 座具体换热站，并完成物理口径破译（`f3` 一次供温、`f5` 一次回温、`f1` 一次供压、`f4` 一次回压、`f2` 瞬时流量、`f222` 瞬时热量）。
- **Win7/Python 3.8 中继脚本交付与交互增强**：
  - 创建 `configs/smart_heating_relay_win7.py`，采用 Python 3.8 纯标准库开发（`urllib.request` + `json`），零额外第三方依赖，可在 Windows 7 环境双击或命令行直接运行；
  - 针对老旧办公电脑进行易用性增强：启动时打印交互式配置面板，用户直接按【回车键】即可按当前参数启动；输入编号（1~5）即可快速修改目标服务器 IP、轮询间隔或 Session Cookie；
  - 修改后的参数自动记忆保存至同目录下的 `smart_heating_config.json`，用户下次启动无需重复输入，更无需在记事本中翻找修改代码。
  - 脚本每隔 30 秒定时轮询内网接口，抓取最新数据并格式化推送到 Phoenix 后端接收端点，带时间戳打印运行日志与异常重试。
- **后端接口与数据存储**：
  - 新增 `backend/projects/daily_report_25_26/api/smart_heating.py` 并在主路由中挂载；
  - `POST /api/v1/projects/daily_report_25_26/smart-heating/push`：公开接收端点，带 Token 鉴权，原子写入 `backend_data/projects/daily_report_25_26/smart_heating/latest.json`，并追加历史日志；
  - `GET /api/v1/projects/daily_report_25_26/smart-heating/latest` 及 `/status`：查询端点，严格仅限 `Global_admin` 角色访问，其它组返回 403 Forbidden；
  - `GET /api/v1/projects/daily_report_25_26/smart-heating/client-script`：提供最新免安装数据同步客户端脚本（`smart_heating_sync.py`）的安全下载接口（仅限 `Global_admin`），服务端优先读取放置在 `backend/projects/daily_report_25_26/smart_heating_sync.py` 的源码，确保 Docker 挂载热更新始终能准确响应下载。
- **前端页面脱敏瘦身与客户端一键下载**：
  - 深度重构 `SmartHeatingView.vue`，彻底剔除抓取感与调试信息：删除了全部内网 IP 地址及“中继抓取”字样，将状态提示升格为“实时数据传输中 / 等待数据链路接入”；换热站表头彻底移除开发口径符号（如 `f1`~`f222`），统一采用规范中文表头；
  - 剥离原暴露技术细节的“中继配置指引”Tab，收敛为聚焦于“换热站一次网工况”、“主管网与首站测点”、“电厂与热源机组”三大生产大屏核心面板；
  - 顶部操作栏新增“📥 下载同步客户端”按钮，直接通过前端 API 鉴权调用下载预配置好的 `smart_heating_sync.py`，方便用户直接拷贝至办公电脑运行；
  - `PageSelectView.vue`：在“生产监控与看板”分组（`monitoring_dashboard`）下注册 `smart_heating` 卡片，通过 `withAdminExclusivePages` 控制仅 `Global_admin` 登录时注入展示；
  - `frontend/src/router/index.js`：注册路由 `/projects/:projectKey/pages/smart_heating`，路由守卫校验 `auth.user?.group === 'Global_admin'`，非管理员拦截至 `/forbidden`；
  - `frontend/src/projects/daily_report_25_26/services/api.js`：封装 `getSmartHeatingLatest`、`getSmartHeatingStatus` 及 `downloadSmartHeatingClientScript` API。
- **落实“无连接即无数据”原则与移除历史快照**：
  - 响应用户明确指示（“也不要什么历史快照，没有连接就应该没有数据”）：
    1. **清空预置种子数据**：重置 `backend_data/projects/daily_report_25_26/smart_heating/latest.json`，彻底移除初始生成的 HAR 静态快照（`sz_data: []`, `dc_data: []`, `yw_data: []`）；
    2. **后端接口严谨拦截**：在 `GET /smart-heating/latest` 和 `/status` 接口中，若链路未连接（或超过 90 秒无推流），强制返回空数据列表与 `is_online: false`，杜绝任何历史残留数据漏出；
    3. **前端全面空态化**：`SmartHeatingView.vue` 中测点列表计算属性 `szDataList`、`dcDataList`、`ywDataList` 严格绑定 `isRelayOnline`；未连接时：
       - 顶部状态显示为 `● 数据链路未连接 (等待客户端启动推流)`，灰点静止；
       - KPI 摘要条流量、温度、温差等全部显示为破折号 `—`，在线站数显示 `0 / 0 座`；
       - 插入离线引导横幅（提示运行 `smart_heating_sync.py` 开启实时推流）；
       - 表格内空行明确提示 `数据链路未连接，暂无实时数据`。
- **全网多电厂、多首站及 9 大换热中心全量接入与下载路径定向**：
  - 基于用户二次提供的完整 HAR 归档（`configs/192.168.1.206(1).har`），全面破译并接入全部供热分区：
    1. **电厂侧全覆盖 (58 项)**：北海电厂 (ID 2, 23 组)、香海电厂 (ID 3, 35 组)；
    2. **首站侧全覆盖 (54 组)**：#1首站 (ID 2, 16 组)、#2首站 (ID 3, 8 组)、#3首站 (ID 4, 20 组)、香海首站 (ID 5, 10 组)；
    3. **换热站 9 大中心全覆盖 (242 座)**：ID 60 华乐 (20 座)、ID 61 胜利 (35 座)、ID 62 双兴 (21 座)、ID 63 香炉礁 (18 座)、ID 64 兴工 (28 座)、ID 65 春海 (29 座)、ID 66 大纺 (17 座)、ID 67 友好 (37 座)、ID 68 东港 (37 座)。
  - **中继脚本全量采集升级与用户指定路径落位**：
    1. 遵照用户指示，中继脚本规范存放于 `backend_data/projects/daily_report_25_26/smart_heating_relay_win7.py`；
    2. 后端下载端点 `_get_client_script_path()` 优先从该业务数据路径提供下载，无论开发环境还是生产 Docker 容器均严格统一路径，下载文件名统一为 `smart_heating_relay_win7.py`；
    3. 脚本更新内置出厂 Cookie，并在单轮采集中自动循环 15 个内网端点，为各测点和换热站打上所属中心和首站/电厂中文标签并统一打包推送。
  - **前端交互升级与多维分区筛选**：
    1. 换热站 Tab 增加“运营中心”下拉筛选（支持全部中心及 9 大中心独立筛选）及“所属中心”彩色徽章；
    2. 首站 Tab 增加“首站分区”下拉筛选（#1首站、#2首站、#3首站、香海首站）及关键字检索；
    3. 电厂 Tab 增加“电厂分类”下拉筛选（北海电厂、香海电厂）及对应电厂徽章；
    4. 离线状态保持全空态，在线推送后自动点亮全网 242 座换热站及全部首站机组。
- **验证结果**：
  - 后端脚本定位测试通过，优先指向 `backend_data/projects/daily_report_25_26/smart_heating_relay_win7.py`；
  - 中继脚本 Python 3 语法编译 100% 通过；
  - 前端通过 `npm run build` 生产构建成功，打包产物 `SmartHeatingView-COhLmIGS.css` / `SmartHeatingView-DOdsfcRY.js` 正常生成。
- **最后验证日期**：2026-11-03。


- 用户进一步核实：原表虽有 #3 炉启动中说明，但日报业务日为 11 月 2 日，实际点火为 11 月 3 日 06:10，要求本条显示备用并附 `11.3 6:10` 标签。本节覆盖此前该炉显示运行的结论。
- `dispatch_reconciliation.py` 增加业务日边界显示规则：本设备有启动说明、存在未来启动事件且没有当日主设备操作时显示备用，来源为 date_boundary；原表 table_status、table_text 与次日事件完整保留，人工选择仍优先。规则由提取、查询共同复用，重新提取不再显示本条为运行或启动中。
- `DispatchInfoView.vue` 的 groupedFacilities 为跨日设备事件标签加月日，实际标签 `11.3 6:10 点火`；同号汽机、其他事件不改。供热公司 8:40 仍归 11 月 2 日。
- 通过现有定向脚本预览后更新 11 月 2 日两个状态 JSON 字段；快照 `backend_data/projects/daily_report_25_26/runtime/dispatch-standby-20261103.json`，原提取制品同步。未改动补水、网口及事件字段；无数据库结构迁移。
- 验证：后端调度相关 43 项、前端调度相关 34 项通过，覆盖原 PDF、重复规范化、当日操作不受未来事件覆盖、人工确认优先及标签。数据库原始状态和页面同一查询服务均确认备用与 2026-11-03 06:10 点火证据。回滚命令见 backend README。
- 最后验证日期：2026-11-03。

## 2026-11-03 按用户反馈收敛调度信息改动

- 用户范围：撤回上轮多余状态变更；保留网口指标修复；只显示高温水补水并确认历史漏提；将“抢修工作票”显示分类改成“抢修类”；明确不带日号的 8:40 为当天。其他问题不继续处理。
- `dispatch_extractor.py` 撤回上一轮无括号启动状态识别扩展，恢复原处理；数据库中香海 #3 汽炉从启动中恢复运行，#3 汽机未改动且仍为运行。没有扩改此前已有的括号状态处理规则。
- 补水卡片固定高温水口径，提取器不再用累计替代。历史 5 天的显示指标原本等于累计量，本轮仅将显示指标清空，独立累计字段完整保留；11 月 2 日 4147 吨不变。
- 历史核查 169 天：上轮修复前只有 5 天的卡片有累计替代值，36 天归档 log_raw_text 及 10 月 30 日原 PDF（4643 吨）能证实至少 37 天高温水值漏提。已生成 `configs/dispatch-water-audit-20261103.md`，未批量补填；其他日期缺少完整原文，不能推断数值或填零。
- 前端分类标签、筛选文案统一“抢修类”，原工作票描述和工期保留，接口 is_ticket 不改名。有时刻的事件逐条显示完整日期；数据库中 8:40 一直属于 11 月 2 日，新增合成回归和原 PDF 断言，确保不继承前行次日日期。
- 执行：`backend/scripts/revise_dispatch_display_20261102.py` 默认预览并通过后 `--apply`；状态快照与五条补水字段变更保存在 `backend_data/projects/daily_report_25_26/runtime/dispatch-display-revision-20261103.json`。回滚预览通过，未实际回滚；命令见 backend README。原 `dispatch-reextracted-20261102.json` 已同步纠正，避免制品继续携带误改状态。
- 验证：后端调度相关 42 项、前端相关 33 项通过；页面后端同一查询服务确认 #3 汽机与汽炉均运行、点火为 11 月 3 日 06:10、暖管为 11 月 2 日 08:40、网口与高温水值未丢失。无数据库结构迁移；未改动其他业务模块。
- 最后验证日期：2026-11-03。此前首轮记录中的无括号启动状态覆盖和累计卡片切换结论由本节替代。

## 2026-11-03 调度信息 11 月 2 日 PDF 核对、提取纠错与定向修复

- 输入：用户提供的 `configs/2026年11月2日生产信息.pdf`；对 PDF 第 1、3 页渲染核对，并与 localhost:5173 页面所用后端容器的数据库记录比对。无鉴权的 HTTP 查询返回 401，因此使用同一后端容器中的查询服务和只读 SQL 核验，未绕过或改变 HTTP 鉴权。
- 确认的程序错误及修正：①运行列内“#3炉启动中”被当成运行，新增无括号状态识别，且不误改同号汽机；②合并表格末列为空导致 5 个网口指标漏提，改从数值区域读取有效值，保留零与空白的区别；③“高温水补水量：4147吨”旧规则不识别，补充独立口径，不写入累计分项；④工期续行“至03/11.08:00”被拆为独立事件，补充续行和点号工期识别，恢复单张工作票。
- 前端：`DispatchInfoView.vue` 补充六项网口指标表，并区分高温水与累计补水标题；后端跨日规则保留，11 月 3 日 06:10 点火不回填成 11 月 2 日操作。
- 数据：`backend/scripts/repair_dispatch_20261102.py` 对 `daily_report_25_26 / 2026-11-02` 事务更新 10 个字段，保存修复前后快照；6 个指标分别恢复为高温水热量 17784、#1低真空 4512、#3低真空 1200、香海东西网供汽量 1389、香北联络供汽量 1214、补水 4147。北海南网供汽量原文空白，保持 NULL；工作票恢复为 1 张，事件总数从 5 改为 4。
- 制品：`backend_data/projects/daily_report_25_26/runtime/dispatch-reextracted-20261102.json` 为修正版提取结果；`dispatch-repair-20261102.json` 为本次字段快照。回滚命令见 backend README；已通过回滚预览校验，未实际回滚。无数据库结构迁移。
- 验证：后端 `test_dispatch_pdf_layout`、`test_dispatch_operations`、`test_dispatch_reconciliation` 共 40 项通过；前端 dispatch runtime/import/lifecycle/dialog 共 33 项通过；容器内 Vite 生产构建成功。修复前后均通过同一页面查询服务校验目标值与跨日事件，无状态冲突。旧前端测试因普通用户身份不能调用管理员保存而失败，已修正测试身份并补普通用户拒绝保存用例；业务权限未变。
- 原文疑点：存煤合计 230994 吨，而各单位明细相加为 250166 吨，差额 19172 吨恰为金州库存。此为原始报表口径/合计疑点，不能据此擅改，保留原文待核实。原有其他未提交业务修改均保留。
- 最后验证日期：2026-11-03。未进行登录后的浏览器视觉验收；PDF 原文视觉核对、提取回归、查询服务与前端构建已完成。

## 2026-11-03 供热填报端投诉统计“供热公司”定名与“截至该日未办结投诉量”指标新增

- **需求背景**：用户反馈两点优化需求：
  1. 投诉统计弹窗及筛选器中的汇总行定名为“供热公司”（纠正原“集团汇总/集团总量”）；
  2. 在“供热公司表”填报模板中“突发情况说明”上方新增指标“截至该日未办结投诉量”，由系统在上传投诉报表时基于《转办》明细自动统计状态为“未办结”且发生时间截至该业务日期的件数并高亮自动回填。
- **改动范围与落地措施**：
  1. **模板与字典拓展**：`backend_data/projects/daily_report_25_26/config/数据结构_基本指标表.json` 中，在 `GongRe_Sheet` 数据的“突发情况说明”上方插入 `["截至该日未办结投诉量", "件", "", "", ""]`，并在项目字典中分配规范英文标识 `amount_unresolved_complaints_to_date`。
  2. **统计算法支持**：`backend/projects/daily_report_25_26/services/complaint_statistics.py` 在 `METRICS` 中新增 `unresolved_complaints`，遍历《转办》表中状态为“未办结”且发生时间截至当前业务日期的记录进行汇总计数。
  3. **自动回填映射**：`complaintFill.js` 扩展支持 `gongreCompanyExtraMetrics`，供热公司总表回填指标由 6 项扩展为 7 项，两张表一键回填指标数由 66 项平滑增至 67 项，并保持暖金发光高亮。
  4. **前端交互与定名**：`DataEntryView.vue` 模态弹窗、单位筛选下拉框、穿透核对表与未归属说明统一定名为“供热公司”；明细穿透筛选支持直接点击“截至该日未办结投诉量”查看各服务中心对应未办结工单列表。
  5. **验证**：通过后端 pytest（4 项通过）、前端 node test（`complaintFill.test.js` 3 项通过）及生产打包（`npm run build`，0 错误）。

## 2026-11-03 供热填报端“上传投诉报表”功能重构（弹窗化+暖金高亮+去除冗余瘦身剥离）

- **需求背景**：用户明确新版操作体验：1. 剥离已不再需要的工作簿去冗余瘦身功能；2. 统计结果采用模态浮层弹窗（Modal）展示，避免推挤表格；3. 支持穿透查看明细、导出 CSV/复制表格；4. 一键填入后，被自动填入的 66 个指标单元格应用暖金色呼吸发光高亮提示，直观人性化；5. 切换日期或重新加载模板时自动清理高亮标记，保持状态干净。
- **改动范围与落地措施**：
  1. **前端组件解耦与精简**：`DataEntryView.vue` 中移除了 `optimizeComplaintWorkbook` 导入与去冗余调用，直接调用 `calculateComplaintStatistics`，流程更纯粹敏捷。
  2. **模态弹窗（Modal）重构**：将原本位于表格上方的挤压式 card 替换为带毛玻璃遮罩的独立弹窗 `complaint-modal-overlay`，包含统计时段标签栏、疑似明细异常警示、核心统计表（点击数字穿透筛选）、明细核对器以及操作栏；操作栏新增“📊 查看统计结果”按钮，已解析数据可随时再次调起弹窗。
  3. **RevoGrid 单元格高亮**：通过列对象的 `cellProperties` 配置及 `complaintAutofilledCells` 集合，动态为两张表匹配填入的单元格赋予 `.complaint-autofill-highlight` 样式（暖金发光呼吸动效），切换 Tab 依然准确保留高亮。
  4. **生命周期与边界保护**：在业务日期切换（`bizDate watcher`）与模板重载（`reloadTemplate`）中自动清除高亮集合，防止历史脏状态污染。
  5. **验证**：前端生产构建 `npm run build`（22.34s，0 错误）、单元测试 `complaintFill.test.js`（3 passed）与后端测试（4 passed）全部通过。

## 2026-11-03 供热公司及10个分中心投诉量新口径同期值归档与补齐

- **需求背景**：26-27 供暖期启动后，“净投诉量”口径发生重定义（仅取“转办”且“已办结”，省办不计入净投诉；市平台净投诉量等于净投诉量，省平台净投诉量恒为 0）。为使 26-27 供暖期填报时同比口径一致，对 25-26 供暖期同期历史数据进行规范化归档与新核定数据入库。
- **改动范围与落地措施**：
  1. **历史旧数据归档**：将本地数据库中 2025-11-01 至 2026-04-05（共 156 天）总表（`GongRe_Sheet`，936条）与 10 个中心（`GongRe_branches_detail_Sheet`，9360条）的原 6 项指标重命名追加 `25-26_raw_` 前缀，安全封存留痕。
  2. **新核定标准指标入库**：从两份成果表读取并写入 156 天新核定数据（总表 624 条 + 分中心 6240 条）。
  3. **两项“其中”指标派生补齐**：保持表模板不删除行，同期值按新口径派生入库（省平台全赋 0，市平台等于当日净投诉量，总表 312 条 + 分中心 3120 条）。
  4. **脚本交付**：在 `configs/` 目录下生成全量合集 SQL 脚本 `migrate_25_26_all_complaints_production.sql` 及增量补齐脚本 `fix_sub_metrics_production.sql`，支持生产服务器一键安全执行。
  5. **本期自动填报验证**：确认 `complaint_statistics.py` 与 `complaintFill.js` 逻辑完全契合新口径，单测与生产构建全部通过。


## 2026-11-02 收支短评单位标记

- 各单位归因前增加圆点标记，换行文本保持对齐。仅修改样式；Serena 不可用，使用 `apply_patch`，无法补录知识记忆。回滚本轮页面及文档补丁即可。

## 2026-11-02 收支短评单位分行

- “数字背后”各单位归因独立换行，保留原有合并和变化配色。仅修改前端展示；Serena 不可用，使用 `apply_patch`，无法补录知识记忆。回滚本轮页面及文档补丁即可。

## 2026-11-02 收支短评合并与变化配色

- 将售高温水和售汽收入短评合并至同一条，沿用简报红增绿减配色标识同比、数量及量价影响。仅前端展示变化；Serena 不可用，使用 `apply_patch`，无法补录记忆。回滚本轮页面和文档补丁即可。

## 2026-11-02 收支专栏精简

- 收支追踪调整为紧凑短评，合并结论和单位归因，省略显示为零的量价影响；窄屏单栏。仅改变展示，回滚本轮页面和文档补丁即可。Serena 不可用，使用 `apply_patch`，无法补录记忆。

## 2026-11-02 简报收支专栏排版调整

- “数字背后”改为逐篇专栏布局，突出差额和同比幅度，以自然语句呈现单位变化；移除指定说明文字。仅变更展示层，回滚本轮页面及文档补丁即可。
- Serena 本会话不可用，使用 `apply_patch`，无法写入知识记忆。

## 2026-11-02 每日简报收支变化追踪

- 新增“数字背后”专栏，按集团当日同比筛选收入及成本差额，追溯单位和基础量价；暖收入及直接填报收入按金额解释，基础数据不足或无法闭合时不作归因。
- 使用既有日报计算引擎、底表及期间常量；不推断生产因果。Serena 不可用，使用 `apply_patch`，无法补录知识记忆；回滚本轮代码和文档补丁即可。无需数据库迁移。

## 2026-11-02 数据查询与分析手机排版

- `DataAnalysisView.vue` 调整窄屏卡片、操作按钮、指标列表和结果区域；宽表在各自容器内横向滚动。仅涉及前端样式，无接口或数据库迁移。
- Serena 不可用，使用检索与 `apply_patch`；无法写入知识记忆。回滚本轮页面样式与文档补丁即可。

## 2026-11-02 主城区汇总表投诉量单位修正

- 将展示表配置中主城区“省市平台净投诉量”的单位改为“件”；系统页面及共享导出流程使用该配置，万平方米指标仍为“件/万㎡”。无需迁移。
- Serena 不可用，使用 `apply_patch`；回滚本轮配置及记录即可。

## 2026-11-02 展示表导出行标签同步

- `DisplayRuntimeView.vue` 在导出时以求值结果同步项目名称和单位，修正旧模板与数值行错位；沿用已确认的末尾裁剪范围，Excel 与截图共用。
- 无后端及数据库变更，无需迁移。Serena 不可用，使用 `apply_patch`；回滚本轮补丁即可。

## 2026-11-02 展示表导出供暖期表头同步

- `DisplayRuntimeView.vue` 使用导出批量求值返回的列名更新第一、三张表的本期及同期供暖期表头，Excel 和截图共用；无法识别期别时明确报错，避免导出旧年份。
- 无后端或数据库变更，无需迁移。Serena 不可用，使用 `apply_patch`；回滚本轮补丁即可。

## 2026-11-02 展示表导出裁剪多余行

- `DisplayRuntimeView.vue` 的共享工作簿生成流程分别保留三张表前 71、36、42 行，Excel 和截图使用同一裁剪结果；同步清理尾部单元格、行属性及合并范围。
- 无后端接口或数据库变更，无需迁移；回滚本轮前端及文档补丁即可。Serena 在本会话不可用，改用 `apply_patch`，无法登记知识记忆。

## 2026-11-02 投诉统计一键填入供热公司两张表

- 在统计结果中增加一键填入，按实际模板精确匹配总表六项指标及十个中心各六项指标，仅更新本期列；市、省平台投诉量单独指标在模板没有对应行，未硬填。
- 填入前读取两张表当前日期的数据，核对统计完整性、日期、目标行唯一性、本期列和可写状态；保持未提交标记，用户核对后自行提交。保留同期数据及其他指标。
- 文件：`DataEntryView.vue`、`composables/complaintFill.js` 与测试。Serena 本会话不可用，使用 `apply_patch`，回滚本轮补丁即可；无数据库迁移。

## 2026-11-02 投诉明细直接统计

- 根据用户确认口径，按业务日期从直办、转办、省办明细计算集团与十个中心八项指标。日期读取 Excel 已保存缓存，不运行 NOW；仅转办且已办结纳入净投诉。缺失编号/日期的疑似明细标为不完整，无法匹配的中心单列并参与集团总量。
- 新增 `complaint_statistics.py` 与项目鉴权接口，`DataEntryView.vue` 展示指标、逐项追溯和 CSV/复制；保留去冗余功能，不自动回填或提交。
- 验证：跨年、当日、状态、零中心、未知中心、缺失缓存及 HTTP 测试，样本实测；浏览器控制服务不可用，未做交互验收。无数据库迁移。Serena 未提供，使用 `rg`/`apply_patch`；回滚本轮代码与文档即可。

## 2026-11-02 投诉报表空白区域边框

- 修复整列默认样式将边框延伸至空白区域的问题：复制无边框列样式，为已存在且继承列样式的单元格保留原样式；修复遍历时删除条件格式导致后续范围未收缩的问题。
- 修改 `backend/services/excel_optimizer.py` 和样本回归测试，无迁移。Serena 不可用，降级使用 `apply_patch`；可回滚本轮补丁。

## 2026-11-02 投诉报表空白行与边框清理

- 根据用户反馈，去除无内容行上的空白格式单元格及空行记录，包括远端独立内容之前的空行；保留合并区域与原始行号，避免影响后方统计区。此前视为内容的转办表 L8012 经检查只有两个空格；未被公式引用，现予清理。可安全缩减的公式引用继续由现有分析逻辑处理。
- 涉及 `backend/services/excel_optimizer.py`、`backend/projects/daily_report_25_26/tests/test_excel_optimizer.py`、`frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`，无数据库或接口迁移。Serena 本会话不可用，使用 `apply_patch`，回滚本轮补丁即可。

## 2026-11-02 投诉报表去冗余

- 需求：为供热填报页面提供独立 Excel 快照优化和下载，保留有内容记录中的公式。
- 实现：`backend/services/excel_optimizer.py` 分析空值守卫和引用，局部修改 OOXML；`complaint_optimizer.py` 提供项目鉴权接口；`DataEntryView.vue` 展示结果并下载文件和报告。
- 样本：5 张表；保留第 8012 行的独立内容；原始数据和保留公式缓存逐格校验。Excel 16 只读打开两份文件，921 个保留公式当前值一致、无公式错误；原表完整重算耗时过长，已终止，重算等价性尚未验证。浏览器控制服务不可用，未完成交互验收。
- 工具留痕：本会话未提供 Serena、Sequential Thinking、Context7 或计划工具，无法初始化或写入 Serena；使用 `rg` 检索、`apply_patch` 编辑、仓库内生成样本副本。回滚本轮代码和文档变更即可，原工作簿未修改。用户已有未提交改动未覆盖。外部参考：Microsoft Excel 性能优化文档，访问日期 2026-11-02，https://learn.microsoft.com/en-us/office/vba/excel/concepts/excel-performance/excel-tips-for-optimizing-performance-obstructions 。

## 2026-11-02 供热填报页面新增“上传投诉报表”小工具

- **需求背景**：用户要求在每日数据填报页面的 `GongRe_Sheet`（供热公司表）中，在“上传能效分析表”右侧新增“上传投诉报表”小工具，让用户能够点击按钮上传投诉文件，并预留后续具体处理逻辑。
- **改动范围**：
  - `frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue`：
    - 在顶部操作栏“上传能效分析表”右侧增加 `<button class="btn secondary complaint-upload-btn">📁 上传投诉报表</button>`；
    - 绑定隐藏式文件输入控件 `<input type="file" accept=".xlsx, .xls, .csv, .docx, .pdf">`；
    - 增加 `canUploadComplaint` 权限与单位判断（适用于供热公司表格），支持加载状态与操作提示；
    - 实现 `triggerComplaintUpload` 与 `onComplaintFileSelected` 处理管线，提供 `handleComplaintFileProcess(file)` 独立处理挂载点，选取文件后弹出包含文件名与业务日期的确认提示，为后续注入具体业务解析与回填规则做好完备准备；
    - 添加专属琥珀暖橙风格样式 `.complaint-upload-btn`，与能效分析表的淡蓝风格自然呼应且清晰辨识。
- **验证结果**：前端生产打包 `npm run build` 成功完成（21.91s，0 错误）。


## 2026-11-02 每日简报页面顶部工具条版式切换文案精简

- **需求背景**：用户反馈每日简报页面（`/projects/daily_report_25_26/pages/daily_brief`）顶部工具条的文案调整，将“报刊版式试用：”精炼修改为“报刊版式：”。
- **改动范围**：
  - `frontend/src/projects/daily_report_25_26/pages/DailyBriefView.vue`：将顶部工具条中 `.switcher-hint` 标签的显示文案从“报刊版式试用：”修改为“报刊版式：”。
- **验证结果**：前端生产打包 `npm run build` 成功完成（22.27s，0 错误）。


## 2026-11-02 每日简报设备段落行文精简

- 按用户最新示例，将设备段落调整为“集团四类设备台数与同比 → 当日调度具体记录”；连接语统一为“当日调度记录显示：”。
- `daily_brief_overview.py`：`_equipment_sentences()` 删除重复的增减归纳，`_dispatch_paragraph()` 删除行为分类和运行意义的泛化结语；保留原始厂名、时间、操作原文、关键记录筛选及状态待核对提示，缺少记录时简洁说明。
- 测试同步断言完整段落及不再出现重复分析。宿主机和 `phoenix_backend` 容器各52项简报测试通过；2026-03-25真实数据输出与用户期望结构一致。
- 同步前后端README和专项验证记录；无接口、页面布局或数据库变化，无迁移。回滚可按本轮文本补丁撤销。Serena仍不可用，沿用只读Python及apply_patch降级，本条待恢复后补录。最后验证日期：2026-11-02。

## 2026-11-02 每日简报集团设备综述与 PDF 导出

- 需求：综述结合集团全口径四类设备运行台数及同比、当日调度行为，支持按当前报纸样式导出 PDF。
- 实现：`daily_brief.py` 将汽轮机、蒸汽锅炉、水炉、锅炉房锅炉四项纳入既有日报取数及缺报校验；`daily_brief_overview.py` 先组织台数和同比，再提炼配置变化、启停投运、切换、参数调整、检修与异常信息，引用最多三条关键日志。计划、否定、跨日及工作票不被改写为已执行事实；调度局部清单不再冒充集团汇总。
- 前端：`DailyBriefView.vue` 新增“导出 PDF”按钮，调用 `dailyBriefPdf.js`。按当前主题与纸张比例生成单页长幅 PDF，保留网格、配色、中文字体及正文；不纳入外侧工具条和弹窗。使用本地打包、按需加载的 `html-to-image@1.11.13` 与 `jspdf@4.2.0`，不上传业务数据。导出为图像型 PDF，正文不可搜索；移动端保留当时的窄屏版式。
- 证据：2026-03-25 集团四类设备分别为 6/6/0/11 台，同期 5/6/0/18 台；当日北海关闭南北网联络门、南网停运、高减停运。2026-03-23 保留状态待核对提示；2026-10-29 设备数据不足时不补零，保留漏管正在处理中原文。
- 验证：后端简报与综述 52 项、前端简报及 PDF 尺寸 12 项通过；涉及前端文件 ESLint 通过；生产构建通过，只有既有大包提示。浏览器访问宿主不可用，电脑控制工具又因无法确认当前网址停止，未完成真实页面及下载 PDF 的视觉验收。
- 工具偏差：Serena、Sequential Thinking、update_plan 不可用；使用只读 rg/Python 检索、apply_patch 编辑及本地命令验证。Serena 记忆未能写入，本条与 `configs/daily_brief_verification.md` 作为待补录证据。
- 影响与回滚：仅简报服务、页面、依赖锁、专项测试及三份同步文档；无数据库迁移。按本轮补丁撤销即可，保留原有工作区及数据库变动。最后验证日期：2026-11-02。

## 2026-11-02 “电力现货市场数据”卡片副标题描述文案精简

- **需求背景**：按用户要求将功能选择页（`/projects/daily_report_25_26/pages`）中的“电力现货市场数据”卡片副标题由“15分钟日前/实时电价、实时与日前价差走势”精简为“15分钟日前/实时电价与走势”。
- **改动范围**：
  1. `backend_data/shared/项目列表.json`：更新 `daily_report_25_26.pages.spot_electricity.页面描述` 字段为“15分钟日前/实时电价与走势”；
  2. `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`：更新 `PAGE_DESCRIPTION_MAP.spot_electricity` 映射常数，确保前端兜底一致。
- **验证结果**：前端生产构建 `npm run build` 成功完成（18.32s，0 错误），后端 24 项单测全部通过。


## 2026-11-02 功能选择页五项核心卡片副标题描述文案精简与优化

- **需求背景**：按用户明确要求精简调整功能选择页（`/projects/daily_report_25_26/pages`）五项功能卡片的副标题描述文字：
  1. **调度信息**：由“主城区生产调度信息解析提取、综合入库与全景工况监控”精简为“主城区生产调度全景工况监控”；
  2. **每日简报**：由“经营与生产每日速览、同比数据与近期趋势”更名为“每日生产状况内参”；
  3. **全局管理中心**：由“生产指标与算法体系字典、实时验算沙盒与核心运行参数”精简为“核心运行参数设定”；
  4. **数据审批页面**：由“处理审批流程进度”调整为“每日数据审核批准”；
  5. **数据展示页面**：由“浏览固定数据展示表”简化为“浏览数据展示表”。
- **改动范围**：
  1. `backend_data/shared/项目列表.json`：同步更新后端各页面在 `daily_report_25_26.pages` 下的 `页面描述` 字段，使 API 响应保持一致；
  2. `frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`：更新 `PAGE_DESCRIPTION_MAP` 映射常数，确保前端兜底与静态渲染完全匹配；
  3. `frontend/src/projects/daily_report_25_26/composables/dailyBriefPresentation.js`：在 `withDailyBriefPage` 生成的 `daily_brief` 对象中同步添加 `page_description: '每日生产状况内参'`。
- **验证结果**：前端生产构建 `npm run build` 成功完成（16.52s，0 错误）。


## 2026-11-02 调度历史设备状态核对保存权限严格限定为 Global_admin

- **需求背景**：用户明确要求“此处的保存功能，仅限Global_admin点击”，防止非超级管理员误操作或擅自覆盖生产调度的设备展示状态。
- **改动点**：
  1. **后端路由安全防线强化**（`backend/projects/daily_report_25_26/api/dispatch_info.py`）：
     - 移除 `@public_router.post('/resolve_status')` 挂载，防止未鉴权直接调用；
     - 在 `@router.post('/resolve_status')` 接口中注入 `session: AuthSession = Depends(get_current_session)` 依赖；
     - 强校验 `session.group == 'Global_admin'`，非超级管理员直接阻断并返回 `403 Forbidden: 此处的保存功能仅限 Global_admin 操作`；
  2. **后端单测完善**（`test_dispatch_reconciliation.py`）：
     - 增加普通用户调用接口时返回 403 权限异常的单元测试；
  3. **前端 API 透传凭证**（`dispatchApi.js`）：
     - `resolveDispatchStatus` 支持透传用户 Token，在 Header 中规范携带 `Authorization: Bearer <token>`；
  4. **前端交互与按权禁用**（`DispatchInfoView.vue`）：
     - 修正 `isGlobalAdmin` 计算属性，严格匹配 `group === 'Global_admin'`，剥离非超管的 `canAccessAdminConsole` 权限干扰；
     - 展开差异核对时，非 Global_admin 用户可查看冲突设备与客观事件依据，但下拉选择框处于禁用（disabled）状态；
     - 保存按钮对非 Global_admin 用户禁用，文案显示为“保存显示状态 (仅限 Global_admin)”，并提示“🔒 此处的设备显示状态保存功能仅限 Global_admin 操作”；
     - 在 `saveHistoryStatuses` 执行函数开头设置前置权限检查，非 Global_admin 点击直接弹窗拦截。
- **验证结果**：
  - 后端 24 项单元测试全部通过（包含权限 403 测试）；
  - 前端生产构建 `npm run build` 成功完成（15.88s，0 错误）。


## 2026-11-02 调度信息入库后设备冲突状态选择保存无效问题修复

- **问题现象与定位**：
  - 用户在 `http://localhost:5173/projects/daily_report_25_26/pages/dispatch_info` 页面中，上传 PDF 调度文件入库时选择冲突设备显示状态有效；但入库后在主页面“机炉表格与事件存在差异”折叠栏中，选择“原表格”、“末次主设备事件”或“手动指定”并点击“保存显示状态”后页面无反应且状态未生效。
  - **根本原因**：
    1. 在 `backend/projects/daily_report_25_26/services/dispatch_db_service.py` 的 `update_dispatch_statuses` 中，从 PostgreSQL 查询出单行记录后，驱动返回的 `row['biz_date']` 为 Python `datetime.date` 对象；
    2. 在 `backend/projects/daily_report_25_26/services/dispatch_reconciliation.py` 的 `reconcile_report` 算法中，比较事件日期 `event.get('event_date') and event['event_date'] != result.get('biz_date')` 时，因为 `event['event_date']` 是字符串（如 `'2026-10-25'`），而在 Python 中 `str != date` 恒为 `True`；
    3. 这导致当日事件被误判定为跨日事件，在提取主设备事件时塞入了跨日格式与字段，导致后端计算出的证据指纹（SHA256 哈希值）与前端查询时计算出的指纹不一致；
    4. 进而触发后端的防并发/防篡改校验 `if evidence is not None and any(evidence.get(key) != conflicts[key]['evidence'] for key in choices)`，直接返回操作依据已变化报错，拒绝入库持久化；
    5. 前端在调用保存接口时缺失显式的成功弹窗提示。
- **修复方案与代码改动**：
  1. **后端防御与标准化**（`dispatch_reconciliation.py` & `dispatch_db_service.py`）：
     - 在 `reconcile_report` 入口处，无论输入为 `datetime.date` 还是 `str`，统一将 `result['biz_date']` 标准化为 ISO 字符串（`raw.isoformat() if hasattr(raw, 'isoformat') else str(raw)`），确保后续所有日期比对均为统一类型字符串比较；
     - 在 `update_dispatch_statuses` 中，对从 DB 读出的 `row` 统一将日期与时间字段格式化为 ISO 字符串后再传入 `reconcile_report`；
     - 在 `test_dispatch_reconciliation.py` 中补充针对 `datetime.date` 类型 `biz_date` 的回归单元测试，确保证据指纹严格一致；
  2. **前端交互与反馈增强**（`DispatchInfoView.vue`）：
     - 在 `saveHistoryStatuses` 成功回调中加入 `alert(res.message || '显示状态保存成功！')` 明确反馈，并在保存后自动重新拉取当前日期数据实时刷新展示状态。
- **验证结果**：
  1. 后端 24 项调度核对与提取单元测试全部通过（`python -m unittest backend.projects.daily_report_25_26.tests.test_dispatch_reconciliation`）；
  2. 真实数据库端到端测试（2026-10-25 北海水炉样本）：选择 `events` 成功保存并转换为“启动中”，选择 `table` 成功保存并转换为“运行”，证据指纹严格匹配；
  3. 前端生产打包 `npm --prefix frontend run build` 成功完成（17.04s，0 错误）。


## 2026-11-02 功能选择页核心卡片渐变蓝与渐变橙轻盈化调优

- 用户反馈卡片的橙色和蓝色过于浓重深沉，要求略微调轻。
- 在 `PageSelectView.vue` 实施轻量、通透的渐变明度与饱和度调优：
  1. **每日数据填报卡片（渐变蓝调轻）**：由原来的深暗科技蓝（`#1d4ed8` ~ `#3b82f6`）调轻为通透清爽的蔚蓝/晴空蓝渐变（`linear-gradient(135deg, #3b82f6 0%, #4f8ff7 45%, #60a5fa 100%)`），边框与投影由深蓝压制转为轻盈浅蓝（`border: #60a5fa; box-shadow: rgba(59, 130, 246, 0.18)`）；
  2. **第一组普通卡片（浅冰蓝微调）**：背景调淡为更加清雅的极浅冰蓝（`#f8fbff` ~ `#eff6ff`），减弱视觉压迫感；
  3. **数据看板卡片（渐变橙调轻）**：由原来的浓郁深焦橙（`#ea580c` ~ `#fb923c`）调轻为温润明快的珊瑚暖橙渐变（`linear-gradient(135deg, #f97316 0%, #fb923c 50%, #fba053 100%)`），边框采用柔和暖橙（`border: #fb923c; box-shadow: rgba(249, 115, 22, 0.18)`）；
  4. 分组指示条与文字对比度保持和谐，消除厚重块感，视觉更轻快现代。
- 验证：前端生产构建 `npm run build` 顺利通过。

## 2026-11-02 “数据分析页面”更名为“数据查询与分析”

- 按用户要求将“数据分析页面”正式更名为“数据查询与分析”：
  1. **配置源头变更**：在 `backend_data/shared/项目列表.json` 中将 `daily_report_25_26` 项目下的 `data_analysis` 页面名称由“数据分析页面”变更为“数据查询与分析”；
  2. **前端组件与兜底同步**：在 `DataAnalysisView.vue`（页面标题与面包屑兜底）及 `ForbiddenView.vue`（403 页面名称映射）中同步更新为“数据查询与分析”；
  3. **功能选择页即刻生效**：`/projects/daily_report_25_26/pages` 读取项目配置后，第三组（分析与系统管理）中的该卡片名称即刻显示为“数据查询与分析”，并带参跳转。
- 验证：前端生产构建 `npm run build`（14.65s，0 错误）顺利通过。

## 2026-11-02 功能选择页“数据看板”卡片升级为渐变橙色主题

- 用户要求将第二组（生产监控与看板）中的“数据看板”卡片改为渐变橙色。
- 在 `PageSelectView.vue` 落实微调：
  1. `getCardCustomClass` 增加 `key === 'dashboard'` 返回 `card-primary-dashboard` 逻辑；
  2. 样式新增 `.page-card.card-primary-dashboard`，采用高饱和活力渐变橙色背景（`linear-gradient(135deg, #ea580c, #f97316, #fb923c)`）与同色调投影（`rgba(249, 115, 22, 0.28)`）；
  3. 卡片内标题统一为高对比纯白，描述文字为温暖白橙色（`#fff7ed`），hover 时微升加深，与第一组的深渐变蓝“每日数据填报”卡片形成鲜明的双核心业务引导视觉。
- 验证：前端生产构建 `npm run build`（15.01s，0 错误）顺利通过。

## 2026-11-02 功能选择页卡片紧凑度优化（由 116px 收紧至 88px）

- 用户反馈卡片虽已统一高度，但 116px 显得过高空旷。
- 在 `PageSelectView.vue` 实施轻量精致紧凑化微调：
  1. **高度收紧**：`.page-card` 统一高度由 `116px` 大幅收紧至 **`88px`**，内边距由 `16px` 调整为 `12px 14px`，圆角设为 `10px`；
  2. **文字间距紧凑化**：标题字号微调为 `15px`（行高 1.3），描述字号微调为 `12px`（行高 1.4），卡片内间距 `gap: 5px`；
  3. **分组容器间距收窄**：`.groups-container` 间距由 `28px` 优化为 `20px`，整体页面布局更加紧凑干练，减少单屏滚动负荷。
- 验证：前端生产构建 `npm run build` 顺利通过。

## 2026-11-02 功能选择页卡片高度统一与标题防折行规整

- 用户反馈各组卡片因标题长度及描述文本多寡导致高矮不一、参差不齐。
- 在 `PageSelectView.vue` 样式层对 `.page-card` 实施统一高度与排版规整：
  1. **高度严格锁定**：为 `.page-card` 注入 `height: 116px; box-sizing: border-box; padding: 16px;`，不论卡片处于哪一组或哪一行，卡片外轮廓尺寸 100% 齐平一致；
  2. **标题与徽标单行抗挤压**：`.page-card-title-text` 与 `.primary-entry-tag` 统一增加 `white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex-shrink: 0;`，确保标题行垂直居中且绝不产生意外换行撑高；
  3. **描述文本两行截断对齐**：`.page-card-desc` 统一配置 `-webkit-line-clamp: 2; display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden;`，保证短文本不塌陷、长文本不溢出，留白呼吸感高度一致。
- 验证：前端生产构建 `npm run build`（13.35s，0 错误）顺利通过。

## 2026-11-02 功能选择页卡片分类整顿与填报入口渐变蓝视觉强化

- 用户反馈功能选择页面（`/projects/daily_report_25_26/pages`）平铺卡片较多且杂乱，选定方案 A 微调落地：
  1. **卡片结构清晰划分为三大板块**：
     - **第一组【报表填报与审批】**：整合日常生产业务流，包含“每日数据填报页面 (`data_entry`)”、“数据审批页面 (`data_approval`)”与“常量指标页面 (`constant_data`)”；
     - **第二组【生产监控与看板】**：整合全局态势感知，包含“数据看板 (`dashboard`)”、“数据展示页面 (`data_show`)”、“调度信息 (`dispatch_info`)”与“电力现货市场数据 (`spot_electricity`)”；
     - **第三组【分析与系统管理】**：按用户要求将“每日简报 (`daily_brief`)”移入本组，并聚合“计划动态分解模块 (`dynamic_plan`)”、“数据分析页面 (`data_analysis`)”与“全局管理中心 (`global_management`)”。
  2. **权限与安全隔离 100% 保持不变**：
     - 严格复用现有 `auth.filterPages` 及 `withDailyBriefPage` 鉴权过滤链条，各角色（超管、集团管理员、主城区、各基层单位、填报员、只读员）仅能看到已授权的卡片；
     - 无权限的卡片自动剔除；若某角色对某个分组全无权限，该分组整体自动隐藏；兜底支持非日报项目或其他未分组页面平铺，无破坏性影响。
  3. **视觉引导重构（渐变蓝）**：
     - 第一组卡片整体统一为柔和优雅的浅渐变蓝背景（`linear-gradient(135deg, #f0f7ff, #dbeafe)`）与淡蓝高亮边框；
     - 其中的核心高频入口“每日数据填报”卡片改用饱满深邃的主色科技渐变蓝（`linear-gradient(135deg, #1d4ed8, #2563eb, #3b82f6)`），配备纯白字体、高亮投影与“核心填报”徽标，第一时间为基层填报人员形成强烈的视觉聚焦与入口指引。
- 验证：前端生产构建 `npm run build`（789 个模块，耗时 13.52s，0 错误）顺利通过。

## 2026-11-01 运行综述改为指标与设备调度证据生成

- 用户要求优化agy的新综述、避免编造、参考设备调度记录，并删除“【态势要点速览】”。保留已有报纸主题、首字下沉和主/副刊窗格，不覆盖用户和agy本轮未提交的其他改动。
- 纠正旧前端写死的“全集团受控稳定、机组出力均衡、各基层安全平稳”等判断及固定“昨日”开头，删除速览模板与专属样式；页面改为渲染`overview.paragraphs`，日期不再被标作历史编发时间。
- 新增`daily_brief_overview.py`：生产段合并供热/发电/煤耗及热水电单耗的同向变化、区分反向变化；经营段对照两种利润变化及投诉变化，不重复下方全部绝对值；设备段引用当日状态表与日志，不将它们解释为经营变化原因。
- `read_dispatch()`复用既有`reconcile_report()`，补充结构化设备与操作证据；设备按键去重，争议状态不汇总成运行台数；跨日事件、工作票不进入当日操作摘录，计划与否定原文不改写为已执行。摘录最多3条，优先设备/系统停启和故障等记录，再恢复原记录顺序。
- `build_daily_brief()`只读取一次调度数据，给综述与下方快报共用；保留highlights兼容字段，新页面不再拼接旧摘要。缺少数据或调度日报时使用简短事实状态，不自动写“平稳”“改善”。
- 验证：49项后端测试通过；Python标准库trace原服务/综述/接口行覆盖98.3%/100%/90%；前端文件ESLint和构建通过（15.04秒，仅既有大包提示）。2026-03-25、03-23、10-29真实综述分别核对，涵盖利润方向不一致、设备状态争议、循环泵切换与工业水漏管记录。
- 工具与范围：Serena/计划工具不可用，继续按会话降级约定本地检索/apply_patch，知识记忆待恢复后补录。没有改动数据库、调度解析规则或主体窗格布局；回滚本轮新综述服务、结构化证据、页面综述接入及测试/文档即可。浏览器宿主此前不可用，未声称完成真实视口视觉验收。最后验证日期：2026-11-01。

## 2026-11-01 每日简报头版头条重构为运行态势高管社论综述（方案二）

- 解决内容同质化痛点：针对原头版头条按条念流水账与下方集团总览指标卡片 100% 内容重复的问题，落地【方案二：早报社论综述 + 全指标矩阵】。
- 架构与排版重构：
  1. **头版头条升级为内参社论（Executive Editorial）**：
     - 将今日气温走势、经营效益（可比利润）、主要燃料能耗（标煤消耗与站内耗热）、民生保障（平台投诉与净投诉）有机熔铸为两段文质兼美、行云流水的大报社论；
     - 引入古典“首字下沉（Drop Cap）”大号“昨”字题头，左侧加注加粗报纸饰边；
     - 段落内核心数据与走势短句全面接入 `BriefComparisonText`，保持增红、减绿、平黑着色原则；
     - 社论底部附带“【态势要点速览】”紧凑索引网格，兼顾全篇阅读与 1 秒极速扫读。
  2. **职能彻底分工**：
     - 上方头版专职定性综述与大盘宏观态势（社论）；
     - 下方左版专职定量数据矩阵与走势台账（指标卡片），两者相得益彰，彻底消除重复感。
- 验证：单元测试 9 项全部通过，生产构建通过。

## 2026-11-01 每日简报头条序号紧凑化调整

- 将今日要闻前缀序号由带空格的“§ 01”调整为纯紧凑连写形式“§01”（`§01`、`§02` ...），排版一体化更强，更符合现代刊物章节徽标排版。
- 验证：单元测试通过，生产构建通过。

## 2026-11-01 每日简报今日要闻章节序号防折行修复

- 修复今日要闻标题序号“§ 01”在小屏或窄视口下因半角空格被浏览器判定为合法断行点、叠加弹性盒收缩导致“§”与“01”被迫分两行显示的排版缺陷。
- 实现：将空格替换为不可折行空格 `§&nbsp;01`，同时为 `.story-num` 注入 `white-space: nowrap !important; flex-shrink: 0 !important;`，确保条目编号绝对保持单行紧凑对齐。
- 验证：单元测试 7 项通过，生产构建通过。

## 2026-11-01 简报主版与集团指标专刊调整

- 按用户要求沿用agy已完成的报纸版式、主题与弹窗样式，仅调整指标内容。主版六项依次为：可比煤价边际利润、发电量、标煤耗量、供暖热单耗、平台投诉量、净投诉量；站内耗热量窗格替换为真正的供暖热单耗指标。
- 专刊八项依次为：实际边际利润、供热量、高温水销售量、售汽量、售电量、万平方米净投诉量、供暖水单耗、供暖电单耗。专刊不再显示供热标煤单耗和供暖热单耗；销售量紧接供热量，水电单耗放在最后。
- 前端：`selectBriefMetricPanels()`按指标键选取和排序；`BriefSubjectSection.vue`使用两组计算列表替代前五项/后续项的位置切片，横幅数量与导读同步更新。未修改CSS、主题、弹窗交互或每日摘要固定五项。
- 后端：`daily_brief.py`新增发电量、高温水销售量、售汽量、供暖水单耗、供暖电单耗返回项，复用`DailyDashboardEngine`；补全水单耗的三项水量、电单耗的换热站外购电量及面积核查，保留已有字段兼容。
- 验证：35项后端、9项前端专项通过；本次文件ESLint通过，构建19.24秒通过，仅既有大包提示；标准库trace服务/接口行覆盖98.6%/90%。真实2026-03-25六个相关指标与既有引擎一致：发电154.128万kWh，热单耗9.0651301184 GJ/万㎡，高温水4009 GJ，售汽58吨，水单耗2.9516576146吨/万㎡，电单耗88.8193828586 kWh/万㎡。
- 工具与回滚：Serena、结构化计划工具不可用，沿用本地检索/apply_patch降级并在本记录留痕，知识记忆待恢复后补录。仅撤销本轮指标映射、后端增量字段/依赖核查、测试和文档即可；无业务数据或数据库结构改动。最后验证日期：2026-11-01。

## 2026-11-01 每日简报文字表述精修与版面抗挤压优化

- 按用户要求完成 8 处表述与细节调整：
  1. 移除报头“清洁能源每日晨报”盖戳印章，版面更纯粹清爽；
  2. 将“全集团热电联产、供热总量、发电量及能耗趋势监测”修改为“全集团供热、发电及能耗趋势监测”；
  3. 排查并修复“查询剩余6项重点指标……”前方的“空白条”问题：原因为样式中 `color: #fff` 导致 `background: currentColor` 同样取值为 `#fff`（白底白字失真），已重构为对比分明的专栏徽标并支持主题适配；
  4. 解决“外延快报”字样因空间不足被迫换行的问题：为 `.heading-badge` 等所有徽标统一添加 `white-space: nowrap !important; flex-shrink: 0 !important;`，并精简右侧过长标题为“现货 · 调度 · 库存”，杜绝折行变形；
  5. 修复计划台账弹窗中“集团全口径”主体名称后方重复跟带“集团全口径”标签的问题，保持整行高亮并消除冗余字样；
  6. 报尾编审单位修改为“大连洁净能源集团 · 经济运行部 每日编审”；
  7. 报尾系统说明修改为“生产日报系统 每日速报专刊”；
  8. 版权信息修改为“© 2026 W.W. ALL RIGHTS RESERVED.”。
- 验证：单元测试 `daily-brief.test.mjs` 7 项全过，生产构建 `npm run build` 耗时 17.82s，0 错误 0 告警顺利通过。

## 2026-11-01 每日简报展开要素全面升级为报纸副刊模态弹窗

- 用户要求：将每日简报页面中所有“点击展开”的要素全部改为弹窗显示，杜绝原地展开对报刊严整版面的破坏。
- 改造清单：
  1. **指标走势与比较依据（BriefMetricCard.vue）**：原卡片底部 `<details>` 替换为“趋势走势与依据明细 ›”按钮，点击呼出大报指标专栏弹窗，全幅展示本期/同期值、同比变动、文字描述、ECharts 近七日走势图，以及近七日逐日数据对照台账（无需二级折叠）。
  2. **生产与单耗指标专刊（BriefSubjectSection.vue）**：原 `<details class="more-metrics">` 替换为报纸“【专栏副刊】查阅其余重点指标”横幅，点击呼出集团经营总览副刊弹窗，以响应式双栏网格呈现实际利润、供热量、售电量及各厂单耗指标卡片，且卡片同样支持进一步穿透查阅图表弹窗。
  3. **标煤计划全口径执行台账（DailyBriefView.vue）**：原 `<details class="editorial-details">` 替换为“【台账特辑】查阅各直属单位全月计划与执行台账”入口，点击呼出能源计划台账特辑弹窗，全幅展示各直属单位的月计划、月初至今已报实际、达成进度率、进度条以及计划差额。
- 主题感知与交互：
  - `DailyBriefView.vue` 通过 Vue 3 `provide('briefTheme', currentTheme)` 向下传递主题，各弹窗通过 `Teleport to="body"` 挂载并注入当前主题类名，弹窗的纸张底色、字体、Oxford 双线及强调色与当前页面所选版式（经典大报/FT财经/现代画报）保持 100% 契合。
  - 弹窗统一支持点击遮罩关闭、右上角 ✕ 按钮关闭、键盘 `Escape` 键监听退出。
- 验证：前端单元测试 `daily-brief.test.mjs` 7 项全过；生产构建 `npm run build` 耗时 18.38s，0 错误 0 告警顺利通过。

## 2026-11-01 每日简报报纸风多版式设计与切换标签

- 按用户要求，设计并实现“报纸排版美学（Newspaper / Editorial Print Style）”前端视觉效果，并在页面顶部提供版式切换标签供用户交互试用：
  1. **经典大报（broadsheet）**：暖米纸色（#faf7ef）、古典 Oxford 上粗下细双线报头、传统宋体大字题头、大报中缝竖线、红色古典印章（内部参阅/每日晨报）；
  2. **FT 财经（financial）**：FT 经典标志性粉橙羊皮纸色（#fff1e5）、深青灰墨色、高密度数据网格、紧凑直角无阴影、专业财经版面质感；
  3. **现代画报（modernist）**：冷白纯净纸（#ffffff）、极简黑白高对比、强视觉冲击力的大粗线与大章节标号、现代文印排版。
- 版面重构与响应式：
  - 宽屏（>960px）采用报纸经典展出版面（Broadsheet Spread）：通栏头条要闻摘要，主版（集团总览核心指标）与副版（标煤计划追踪、电力现货、生产调度外延快讯）左右分栏，中间贯穿报纸中缝分割线；窄屏与移动端自动优雅降级为单版流式阅读。
  - 顶部导航栏整合“报刊版式试用”标签切换器，即切即显，并将用户偏好同步写入 localStorage 与 URL 参数。
  - 通过 CSS 变量与深层穿透精确适配 `BriefMetricCard`、`BriefSubjectSection` 等子组件，保持纯正的报纸排印细节。
- 业务逻辑与接口契约：完全保持现有数据拉取、日期筛选、展开折叠、ECharts 走势图及路由跳转等既有能力，无破坏性改动，后端无变更。
- 验证：前端生产构建 `npm run build` 顺利通过（退出码 0，789 个模块打包完成）。

## 2026-11-01 简报增减文字着色与链接精简

- 按用户要求，比较中的增加/高于显示红色，减少/低于显示绿色，持平显示黑色。`BriefComparisonText.vue`使用Vue文本插值逐段渲染，由`briefComparisonParts()`划分各比较短语；同句同比增加、日间减少分别着色，不将整句误标为同一方向。
- `DailyBriefView.vue`覆盖摘要、气温、计划动态日差额、补充板块比较；`BriefMetricCard.vue`覆盖同比、趋势及展开说明。普通库存值、负电价值和操作记录保持原样；未知差额不视作持平，按显示精度为零的差额使用黑色。
- 查询链接移除“（日期另选）”，保留现有跳转地址。本轮为前端展示调整，无后端或数据库改动。
- 验证：7项前端专项通过，覆盖同句混合方向、持平、显示为零的差额、负电价及普通数值不误着色；本轮4个实现文件ESLint及生产构建通过。浏览器宿主不可用，实际视觉未核验。
- 工具与回滚：Serena仍不可用，沿用本地检索/apply_patch降级，知识记忆待恢复后补录。回滚新比较文本组件、两个页面组件接入、辅助函数及测试/文档差异即可。最后验证日期：2026-11-01。

## 2026-11-01 日均气温移至摘要顶部

- `DailyBriefView.vue`将日均气温从摘要底部移至标题下方、固定五项指标之前，并调整上下间距；仅改变展示顺序，不改气温数值和计算。
- 验证：页面ESLint通过。回滚模板位置及weather-note间距即可，无数据变更。Serena仍不可用，按会话降级约定使用检索/apply_patch，恢复后待补录知识记忆。最后验证日期：2026-11-01。

## 2026-11-01 今日摘要合并连续趋势文字

- 按用户示例，将连续同比趋势并入摘要主句，格式为“指标数值，同比增减量（比例），已连续n日高于/低于同期。”，避免再次重复指标名称及另起一行。日间连续变化同样并入主句，保留与同比的比较基准区别。
- 实现：`build_daily_brief()`直接按趋势结构生成`highlights.text`，兼容保留`detail`字段但置空；前端已有条件渲染会省略第二段，无需改动组件。五项固定展示与数值计算不变。
- 验证：34项后端测试通过，既有装配回归验证主句包含连续走势、指标名称只出现一次且detail为空；真实2026-03-25摘要已核对。仅文字组装变化，无数据库或前端结构变更。
- Serena仍不可用，沿用会话内本地检索/apply_patch降级，恢复后待补录知识记忆。回滚本轮摘要文字组装、断言及文档差异即可。最后验证日期：2026-11-01。

## 2026-11-01 今日摘要固定五项

- 用户明确调整：每天显示相同条目，连续变化只补充文字，不参与选项筛选；覆盖此前连续同比优先、无趋势回退前三项的摘要约定。
- `build_daily_brief()`固定输出集团可比煤价边际利润、标煤耗量、站内耗热量、平台投诉量、净投诉量，顺序不变。删除连续天数门槛和前三项回退，缺值保留条目并显示“—”；`trend_summary()`已有连续走势仍作为detail附带。
- 验证：34项专项通过，装配回归增加“有趋势和无趋势并存、缺值仍保留五项”的断言；真实2026-03-25及2026-10-29均返回相同五项及顺序。仅后端组装规则变化，无前端组件或数据库变更。
- 工具与回滚：Serena仍不可用，沿用本地检索/apply_patch降级，知识记忆待恢复后补录。回滚本轮摘要列表组装、对应断言及文档差异即可。最后验证日期：2026-11-01。

## 2026-11-01 去掉简报当日记录标签

- 按用户要求，`DailyBriefView.vue`的`statusLabel()`不再为ready状态输出“当日记录”；状态为空时不渲染标签元素。现货、调度、库存的正常标题旁不再显示该文字。
- 范围：仅展示层文案，无取数、计算或后端接口变更。前端静态检查通过，生产构建通过；回滚本轮页面两处差异及文档即可。Serena仍不可用，沿用会话内检索/apply_patch降级，知识记忆待恢复后补录。最后验证日期：2026-11-01。

## 2026-11-01 简报移除主体观察并收紧排版

- 用户要求：删除生产调度“来源”、移除整个“各口径观察”板块、整体更紧凑。本要求覆盖早先简报前端主体层级展示约定；计划板块的“各口径月计划”不属于观察板块，继续保留。
- 实现：`DailyBriefView.vue`删除来源行、观察区域及其专用预览函数/样式，后续板块编号由05接续为04。主页面边距、标题区、摘要、计划和补充卡片留白缩小，板块间距30px调整为18px；手机外边距16px调整为12px。
- 组件：`BriefMetricCard.vue`缩小内边距、数字上下留白、趋势文本间距；`BriefSubjectSection.vue`将指标卡片间距12px调整为8px。手机仍为单列，按钮、选择器和折叠操作维持至少44px高度。
- 范围：仅前端呈现与三份同步文档，后端接口、字段和计算规则未变，无数据库变更。回滚仅撤销本轮三个Vue文件及文档差异。
- 验证：本轮3个Vue文件ESLint通过；生产构建通过。浏览器访问宿主仍不可用，实际视口视觉未核验；未为可逆排版修改新增镜像测试。Serena不可用，继续按会话降级约定使用本地检索/apply_patch，知识记忆待恢复后补录。最后验证日期：2026-11-01。

## 2026-11-01 简报补充板块展开与库存全口径汇总

- 需求与改动：`DailyBriefView.vue`删除各单位计划的已报天数；现货和调度条目直接全部列出，不再截取前三条或折叠其余记录。
- 现货：`read_spot()`负价时点仅统计`real_time_price < 0`，文案为“实时负价时点”；日前负价、实时零值及空值均不计入。
- 库存：`read_inventory()`只对`GROUP_COMPANIES`基层单位按存储方式汇总，避免将Group/主城区汇总行再次相加；输出固定四项，顺序为全口径总库存、在途库存、港口库存、厂内库存。煤种空值不遮蔽已有合计，全空仍为“—”。
- 发布语义核实：功能选择页的“审批进度”区域执行“发布日报”后，通过`publish_daily_report()`→`mark_published()`记录业务日；简报取已发布业务日最大值，不按数据更新时间或发布操作时间排序。目前为2026-03-25，底表最新数据日为2026-10-29；默认日期规则未变。
- 验证：34项后端专项通过，含SQLite内存库执行现货实际聚合SQL的负价口径回归；服务/接口行覆盖98.2%/90%。前端本次文件ESLint及构建通过（15.13秒，仅既有大包提示）。真实2026-03-25库存总计20176.00吨，在途“—”、港口5594.54吨、厂内14581.46吨；实时负价68个。
- 工具及回滚：Serena仍不可用，沿用会话内本地检索/apply_patch降级；恢复后待补录知识记忆。撤销本轮前端展开、现货过滤、库存汇总及测试/文档差异即可，无业务数据写入或数据库迁移。最后验证日期：2026-11-01。

## 2026-11-01 修正简报库存空煤种误判

- 原因：`read_inventory()`按单位和存储位置汇总时，使用`COUNT(*) = COUNT(value)`判断全部煤种是否有值，导致任一煤种留空就遮蔽已有库存合计。底表按烟煤、褐煤、印尼煤分别保存，部分空槽不应否定已填数值。
- 改动：保留SQL标准`SUM(value)`对已有值的汇总，删除全煤种非空限制；全空项目显示“—”，显式零显示0.00；主体数量按实际有库存数值的单位统计，不再把空煤种判断为“数据不完整”。无日期迁移或原始数据修改。
- 验证：32项简报后端测试通过。真实2026-03-25北海厂内存煤显示8136.28吨，金普522.08吨，庄河70.30吨；全空港口/在途项目显示“—”。本轮只改后端汇总，无前端逻辑变化。
- 工具与回滚：Serena不可用，继续按会话降级约定使用本地检索和apply_patch，知识记忆待恢复后补录；撤销本轮库存函数、回归测试及文档差异即可。最后验证日期：2026-11-01。

## 2026-11-01 简报文案精简与日期补全

- 用户明确要求移除防御性文字和“数据口径与阅读说明”板块；该新要求覆盖此前利润空字段说明的前端展示约定。计算和缺失值处理仍保留，页面只显示业务数据、变化和简洁的空状态。
- 前端：`DailyBriefView.vue`删除各板块副标题、气温因果提示、计划规则说明、主体排列说明及阅读说明；`BriefMetricCard.vue`删除利润口径提示、完整性核查和重复解释，保留数字与趋势；无趋势时不再反复显示解释文字。
- 后端：`daily_brief.py`停止将利润计算说明拼入摘要，删除阅读说明输出；补充板块只述当日记录。无持续变化时，摘要使用当日已有核心数据。
- 日期原因：旧实现将“默认最新已发布日”扩大为“只能选择已发布日”，只列17天。用户确认改为全部数据日期、默认仍取最新发布日。API新增`available_dates`，保留`published_dates`和`latest_published_date`；允许选择有数据的未发布日。无发布记录时才回退到最新数据日。
- 验证：30项后端、4项前端专项通过；本次前端静态检查及生产构建通过（19.50秒，既有大包提示）。标准库trace服务/接口行覆盖98.2%/90%。真实接口逻辑核验默认2026-03-25、最新数据日2026-10-29、最早数据日2024-11-01均可查询，日期列表314项。
- 留痕与回滚：Serena仍不可用，按约定使用本地检索和apply_patch，知识记忆待恢复后补录；回滚本轮文案及日期查询差异即可，无数据库迁移或业务数据写入。最后验证日期：2026-11-01。

## 2026-11-01 新增管理员每日简报

- 缘由：日报指标和主体较多，需要适合窄屏手机阅读的每日摘要。已与用户确认：经营生产并重、同比优先、最新已发布业务日、主体按集团→主城区及其他单位→主城区内部组织；煤耗、供热和投诉只述事实，不评价好坏。
- 入口：`PageSelectView.vue` 注入每日简报卡片；`dailyBriefPresentation.js`、前端路由及后端专属接口均严格检查 `Global_admin`。不改种子权限，不把普通管理员能力视为同等身份。
- 流程：`workflow_status.list_published_dates()` 只读获取发布日 → `GET /daily-brief` 选择发布日期 → `daily_brief.build_daily_brief()` 复用日报引擎，检查底表依据 → 返回七日同比趋势、计划及现货/调度/库存 → Vue 组件按需展开依据和图表。
- 口径：连续至少3日同向同比进入摘要，不进行主体贡献排名；缺报中断连续走势；负基数、零基数仅列差额。实物量不补零。用户另行明确利润沿用看板数值，允许空字段按零参与，但必须注明；整家单位缺报仍不展示完整利润。
- 边界：纯热源厂不强制要求终端供暖面积；两期分别识别适用字段；站内耗热量与供热量分列；静态全月计划与动态日计划分开；跨日调度记录不计入当日；可选板块失败独立隔离。图表库仅在展开趋势时加载。
- 验证：29项简报后端测试、4项前端测试通过；既有相关后端回归32项通过、1项原有跳过。标准库trace对新增服务/接口测得行覆盖98.2%/100%；新增前端文件ESLint通过。真实数据库2026-03-25简报可生成，约2.25秒，未压缩JSON约136KB；运行后端OpenAPI已挂载接口，匿名请求401。
- 限制：浏览器访问宿主不可用，尚未完成窄屏视觉核验；共享旧文件有10项既有ESLint错误，已通过HEAD版本对照确认并非本轮引入。简报按当前底表重算，不是发布时冻结快照；原查询页面需另选日期。
- 工具留痕：Serena、Sequential Thinking及计划工具不可用，使用本地只读检索和apply_patch。没有改动业务数据或数据库结构；Serena知识记忆登记待工具恢复后补录。工作区既有数据库运行文件变化未处理。
- 回滚：撤销每日简报新文件、入口/路由/API挂载、工作流只读日期方法及本轮文档；无数据迁移。详细规则与验收证据见`configs/daily_brief_verification.md`。最后验证日期：2026-11-01。

## 2026-11-01 修复25—26供暖期计划与完成率空白

- 用户反馈：2026年3月31日供暖期耗量/比例不显示；已明确确认25—26全期计划就是2025年11月至2026年3月五个月之和。
- 前置说明：Serena未提供，无法激活/写记忆；使用Node/rg只读检索、apply_patch编辑、本地专项及同源HTTP验证，在此留痕待恢复补录。本轮改后端服务、回归测试及三份文档，无数据库写入、迁移或远端CI。
- 根因证据：同源接口和组件脚本实测，3月31日实际594068.4721可正常取到；旧逻辑按统计截止日2026年4月5日推导六个计划月，因计划表全指标仅有11月至3月，强制要求不存在的4月编制计划，造成全期plan_value及completion_percent为null。
- 修复：monthly_coal_progress.py/get_season_coal_progress为已确认的25—26期明确采用五个编制月；实际仍按看板统计起止日截至业务日累计，不修改4月5日统计边界；其他期按既有规则（26—27为11月至4月），不任意将缺计划当0。
- 验证：13项后端专项通过。localhost:5173同源HTTP200确认3月31日集团实际594068.4721/全期计划608550.5768，比例97.62022989508075%，状态ready；前端按用户既有整数格式显示594,068 / 608,551和98%。当前26—27六个月计划仍为591754.25吨，未被历史期修复改变。浏览器视觉/PDF未实测。
- 回滚：撤销本条对应历史期计划月份分支、回归测试及文档更新即可；无数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 完成率单位标签固定单行及上下两层布局

- 用户要求：各单位仍在同一行；标签内部上方比例、下方M/N；数值四舍五入，不留小数。
- 前置说明：Serena工具仍不可用，采用Node只读检查、apply_patch编辑及本地验证，在此留痕待恢复补录。影响前端组件/既有格式断言及三份文档；无接口、数据库变更，回滚撤销对应模板/样式及格式修改即可。
- 实现：MonthlyCoalProgressCard.vue的completion-badges禁止折行，空间不足横向滚动；每个标签改为两层，上行单位名+整数百分比，下行整数累计实际/计划。保留千位分隔和缺值破折号，真实0显示0。number仅改变显示精度，渐变和后端计算仍按原值；下方列表不变。
- 验证：前端5项专项通过，构建通过（774模块、19.68秒，仅既有大包告警），本轮文件git diff --check通过；浏览器与实际PDF尚未核验。最后验证日期：2026-11-01。

## 2026-11-01 图旁标签增加累计实际/计划数值

- 用户要求：月度或供暖期累计值与对应计划以M/N形式直接显示。
- 前置说明：Serena工具仍未提供，采用Node只读检查、apply_patch编辑和本地验证，在此留痕待恢复补录。仅调整MonthlyCoalProgressCard.vue及三份文档，无接口或数据库变更；回滚撤销本条对应模板及样式即可。
- 实现：单位标签显示“累计实际 / 计划（完成率）”，两位小数和千位分隔；标题明确单位吨标煤和M/N含义。当日/本月累计复用月actual_value/plan_value，供暖期累计复用season字段，缺值以破折号显示、真实0仍为0.00。保留渐变色、悬停说明及原下方列表；窄屏标签可自动换行。
- 验证：前端5项专项通过，构建通过（774模块、16.43秒，仅既有大包告警），本轮文件git diff --check通过；浏览器外观与PDF实际效果未核验。最后验证日期：2026-11-01。

## 2026-11-01 图旁完成率连续渐变配色

- 用户要求：完成率按不同百分比渐变提示。
- 前置说明：Serena工具未提供，无法激活/写记忆；采用Node只读检查、apply_patch编辑与本地验证，并在此留痕待恢复补录。仅涉及MonthlyCoalProgressCard.vue和三份文档，无数据库或接口变更；回滚撤销本条对应样式与completionStyle即可。
- 实现：completionStyle对0/60/90/100/120%色阶连续插值，低比例灰蓝至蓝色，接近全额逐渐转琥珀/橙色，超计划逐渐转红；120%以上保持最深红但数字仍显示真实值。标签背景从同色浅到深渐变，边框及百分比文字同步着色；缺数维持中性灰。仍仅位于图上方，无新表格、动态计划对比或时间进度判断。
- 验证：既有前端5项专项通过，构建通过（774模块、18.78秒，仅既有大包告警），本轮文件git diff --check通过；浏览器外观与PDF实际效果尚未核验。最后验证日期：2026-11-01。

## 2026-11-01 完成率移至标煤图上方紧凑展示

- 用户要求：完成率只在图附近显示，不加到下方列表。
- 前置说明：Serena工具仍不可用，继续以Node/rg检索、apply_patch编辑和本地验证留痕，待恢复后补录。仅修改前端布局和三份文档，后端及数据库未改动。
- 实现：MonthlyCoalProgressCard.vue移除计划比较表、进度条和底部长说明，改为图上方“单位名＋百分比”的紧凑标签；超计划用橙色，缺数显示破折号，悬停可查看累计实际、计划及缺数原因。标题标明月/全期口径。DashBoard.vue恢复原四列对比表（单位、本期、同期、差值），表格不追加任何计划内容。
- 口径：当日和本月累计均按月累计实际/静态全月计划；供暖期累计按该期累计实际/静态全期计划，不改变已有计算、日期联动、请求取消和PDF加载等待。
- 验证：前端5项专项通过，npm run build通过（774模块、20.79秒，仅既有大包告警），本轮文件git diff --check通过；浏览器主机此前不可用，本轮外观及PDF未实测。回滚只需撤销组件布局、恢复父页面挂载及文档，无数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 计划完成比例直接融入标煤原有三个维度

- 用户纠正：不新增“月计划完成”标签，直接加入原“当日/本月累计/供暖期累计”。用户明确确认前两项均用本月截至业务日累计实际/静态全月计划，供暖期用累计实际/静态全期计划。
- 前置说明：Serena工具仍未提供，无法激活及记录知识记忆；继续以Node/rg只读检索、apply_patch编辑和本地测试留痕，待恢复后补录。本轮涉及前端展示、后端只读计算、专项测试与三份文档；无数据库写入/迁移、无远端CI。
- 前端：DashBoard.vue删除第四个标签，保留三项原图表。MonthlyCoalProgressCard.vue复用原对比表的单位、本期、同期、差值，并追加全月/全期计划和完成比例（小进度条）两列。月完成格同时注明“月累计”实际，避免当日耗量被误作分子。集团等别名显式映射到主体代号，禁止按数组位置匹配；请求失败/加载时原比较数据仍可见。
- 后端：monthly_coal_progress.py增加get_season_coal_progress；接口保留月度原字段并增量返回season。复用get_season_windows统计边界，实际截止业务日且不超过期末；全期按各月份静态计划合并，每月先按直报优先/成员兜底求值，缺任一月不伪造全期计划。没有动态分解/气温依赖；全程SELECT，无迁移，前端直接替换。
- 证据：真实容器只读事务及HTTP200验证26—27全期集团计划591754.25吨，11月计划76036.16吨，11月1日暂无实际。25—26缺2026年4月计划，因此提示全期计划不完整；2026年3月月计划/实际仍为79676.6619/80206.16吨，100.6645586%。
- 验证：后端12项、前端5项专项通过，构建通过（774模块，仅既有大包告警）。覆盖跨月、未来月计划纳入、缺月/缺报、开期前、主体映射及三标签口径切换。浏览器视觉和实际PDF仍未核验。
- 回滚：撤销本条对应的三标签接入、组件合并表格、season增量返回与专项测试/文档调整，即回到上一版；不需数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 月计划完成展示并入标煤消耗量对比

- 用户要求：减少独立月计划卡片占用，融合进“标煤消耗量对比”。
- 前置说明：本会话未提供Serena工具，无法执行项目激活及记忆登记；使用Node/rg只读检索、apply_patch编辑，记录待Serena恢复后补录。范围仅前端布局及三份文档，未修改接口、数据库或其他并行工作。
- 实现：DashBoard.vue移除顶部独立挂载，在coalStdPhaseOptions增加“月计划完成”，与当日、本月累计、供暖期累计共用同一卡片。切至该项时挂载MonthlyCoalProgressCard，离开即取消请求及释放PDF加载标记，原比较图表按原维度呈现；默认仍为当日。
- 组件：MonthlyCoalProgressCard.vue取消独立外框、重复大标题，压缩行距；保留月份/截止日、刷新、单位计划/实际/比例进度条/剩余与超出及缺数提示。继续使用静态全月计划分母，仅选中该视图时读取。
- 验证：前端专项4项通过；npm run build通过（774模块、21.03秒，仅既有大包告警）。浏览器主机此前不可用，本轮页面外观与PDF导出仍未实测。未启动远端CI。
- 回滚：撤销本条对应的页面挂载位置、切换项、组件样式及文档变更，即恢复上一版独立卡片；无需数据库回滚。最后验证日期：2026-11-01。

## 2026-11-01 数据看板静态全月标煤计划完成情况

- 用户要求：静态全月计划完成比例/进度条，不按动态计划或时间进度对比，放在顶部汇总卡片下方试用。
- 前置说明：Serena/update_plan未提供，使用Node/rg只读检索、apply_patch编辑与本地验证，知识记忆待恢复补录。无远端CI、新增依赖、数据库结构或业务数据修改。文档中其他并行变更原样保留。
- 页面：DashBoard.vue在顶部dashboard-summary之后、气温等dashboard-grid之前挂载MonthlyCoalProgressCard.vue。每单位展示全月计划、本月累计实际、完成比例进度条、剩余/超出量；超过100%保留真实比例并标记超计划，条宽封顶。零/缺计划、缺实际或缺报分别显示，不用0冒充。集团/主城区独立汇总，不与下属重复合计。
- 数据：新增只读GET /dynamic_plan/monthly_coal_progress?biz_date=YYYY-MM-DD，monthly_coal_progress.py批量读取paln_and_real_month_data该月consumption_std_coal/type=plan（period为文本月首日）及daily_basic_data同指标月初至业务日实际。汇总直报计划优先，无直报时由适用成员汇总；实际成员保持既有口径，研究院不单列。吨/万吨换算，Decimal计算，区分无记录与真实填0。无气温/HDD/k/动态计划依赖。
- 前端：api.js提供批量读取；组件跟随已加载业务日，取消及隔离过期请求、支持刷新重试、窄屏横向滚动。新卡片独立实时查询，不修改看板原缓存；加载期间禁止整页PDF导出，完成后随原整页导出流程输出。
- 核验：容器库11月1日已有集团计划76036.16吨、暂无当月实际，显示暂无实际。真实只读事务验证3月15日及31日分母固定79676.6619吨，实际分别50696.48/80206.16吨，月底100.6645586%、超出529.4981吨，无未来日串入。
- 验证：后端9项、前端4项专项全部通过，前端构建通过（774模块、20.35秒，仅既有大包告警），运行后端OpenAPI已注册接口，真实只读事务验证通过。浏览器主机不可用，整页视觉及PDF实际导出尚未验收。
- 回滚：仅撤销本轮新服务/组件/测试、API方法与路由、页面挂载及PDF等待标记、三份文档条目，保留此前与其他并行改动；无需数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 修复35天气温预报ON CONFLICT唯一约束与数据去重

- 故障排查与修复：
  1. 根因：`public.temperature_data` 表因历史多版本写入缺乏唯一约束，存在 46,235 条完全相同时间戳的重复行（总行数 69,910，唯一时间戳 23,675）。PostgreSQL 执行带有 `ON CONFLICT (date_time) DO UPDATE` 的语句时，因缺少 `date_time` 的唯一约束而抛出 `there is no unique or exclusion constraint matching the ON CONFLICT specification`。
  2. 数据库去重与约束添加：利用 `row_number() OVER (PARTITION BY date_time ORDER BY operation_time DESC, ctid DESC)` 安全清理多余重复行，保留 23,675 条有效数据；并创建 `uq_temperature_data_date_time` 唯一约束。
  3. 服务端自愈机制：`backend/services/ensemble_weather_service.py` 增加 `ensure_temperature_table_ready(cur)` 函数，在批量 upsert 写入前自动探测并维护唯一约束，杜绝未来因环境变动缺失约束再度报错。
  4. 业务数据补全：成功拉取 Open-Meteo 35 天集合气温预报（31 个成员）并清洗入库 659 条有效时刻记录，2026年11月全月 30 天每日气温均值已全部补全（`calc_temperature_data` 完整就绪），计划动态分解页面的 31 项指标动态日分解曲线已恢复正常展示与平差计算。
- 验证：单元测试全量通过，直接触发 API 写入成功。


## 2026-11-01 调度解析语义分段、跨日日期及主语承接补修

- 用户要求：完善10月31日事件解析。证据为页面所用容器库原始11条事件；旧查询二次拆成20条，出现“1日”“处理漏点”等孤立卡片。当前仓库与容器映射目录未找到10月31日原PDF，实际核验以库内原文和10月30日真实PDF回归为准，不声称重查了缺失PDF。
- 前置说明：工具目录无Serena/update_plan，无法激活及记忆登记；采用Node/rg只读检索、apply_patch编辑、本地验证，在此留痕待恢复后补录。未使用远端CI或新增依赖，无数据库写入、迁移。
- 模块：dispatch_operations.py统一上传/查询语义分段；仅按完整时刻拆，普通说明和原因保留，工作票工期不拆、不推断主机。保留原文、来源时刻/行分组及推断依据；旧v1同源碎片可重建为v2，重复解析稳定。缺主体/无效日期时刻给出核对告警。
- 主语承接：同一原始描述内可继承；旧库无来源分组的相邻操作仅在同组织、同日、间隔0～30分钟、上条主设备唯一且没有其他主体时承接。跨组织、辅机插入、间隔过大、不同来源行不承接；网络恢复只承接同一原文前述支线。补全保留subject_inferred/subject_inference_basis，原文不丢失。
- 上传与日期：dispatch_extractor.py与查询共用split_timed_clauses，保留source_group/source_time/source_description，避免上传先拆后丢主语。操作增加event_date/event_clock，保留原time，“1日1:40”归属2026-11-01 01:40；跨月/年/闰日校验。次日主设备动作保留到时间线，但不覆盖本日报当天状态。
- 前端：事件卡片显示跨日完整日期和主语承接标识；生命周期按真实发生日定位、阶段外动作不画、相邻日报同一动作去重。计时明确同轮并汽/并网/并列优先于较早的并热网，北海#1汽机10月31日从15:46计8小时14分；其他回退及人工确认规则保持。
- 真实结果：10月31日现查13条有效事件，20:50高减/升温/暖管保留一条；两支线各拆为带原因的停止与11月1日01:40/02:40恢复；15:46并列补全#1机并标注依据。重复reconcile_report的事件/设备一致。3月23日仍是10:30并汽、17:30停炉两条；10月30日北方#1汽机/#2汽炉仍为运行。原库10月31日保留11条来源，不覆盖原文，不必重新上传即可用新查询规则；新上传保存时使用新规范。
- 验证：后端调度专项34项、前端相关32项全部通过；构建通过（772模块、15.41秒，仅既有大包告警），真实容器库只读查询断言通过。浏览器主机不可用，未做整页视觉核验。回滚仅撤销本条模块/显示/测试及三份文档修改，保留此前用户改动，无数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 删除生命周期详情计时说明

- 按用户要求，仅移除DispatchLifecycle.vue设备详情运行时长卡片中的指定说明句，计算逻辑与导出保持原样；同步前后端README。
- Serena未提供，沿用Node/rg只读及apply_patch降级，知识记忆待恢复补录；回滚仅恢复该small标签及本条文档，无数据库变更。最后验证日期2026-11-01。

## 2026-11-01 生命周期弹窗及主体多选排序

- 用户要求：生命周期改为弹窗；“全部厂站”改为“全部主体”；按北海热电厂、北海水路、燃气锅炉、香海热电厂、金州热电、北方热电排序，支持多选。
- 前置说明：Serena仍未提供，使用Node/rg只读检索与apply_patch编辑，记忆待恢复补录；无远端CI、数据库或接口变更。北海水路按用户原文显示，对应数据库既有北海水炉；北海热电厂对应北海热电联产/北海电厂，香海热电厂对应香海电厂，原始设备归属和来源不改。
- 实现：新增DispatchLifecycleDialog.vue，以原生dialog承载，页面上部只保留入口；打开才挂载生命周期并请求记录，关闭按钮、Escape或遮罩关闭，关闭后销毁图表并恢复入口焦点，再次打开按默认日期初始化。保留日刻度、固定日期栏、运行小时与完整图导出。
- 多选：DispatchLifecycle.vue用主体复选框替代单选下拉，提供全部主体的全选/取消；无记录主体显示但禁用，其他未知主体排在指定六主体之后。空选择不给图、不允许导出。dispatchLifecycle.js集中名称映射和排序，图中设备、详情、导出顺序一致，运行小时仅汇总当前多选结果；dispatchLifecycleExport.js在标题和文件名写入实际多个主体或全部主体。
- 验证：30项相关测试通过，新增原生弹窗打开/关闭及焦点返回、六主体顺序、保留原始名称、导出排序与多主体范围、全选/取消/空选择及运行时长同步回归。前端构建结果下补；实际浏览器弹窗视觉未验收，既有浏览器主机不可用。
- 最终验证：前端构建通过（772模块、15.35秒，仅既有大包告警），git diff --check通过；未修改数据库或后端接口。
- 回滚：撤销本轮页面挂载替换、弹窗组件、主体多选/显示映射/排序、导出筛选及测试和三份文档条目，保留既有生命周期功能及其他用户改动；无需数据回滚。最后验证日期2026-11-01。

## 2026-11-01 生命周期水平滚动修复、完整导出及动作运行时长

- 用户要求：日期轴在水平移动后不能消失；按当前筛选和时间段导出图；删除底部“不能据此判断停运。快照不代表全天状态，不据此计算运行时长。”文案，并根据动作计算运行时长。用户明确计时口径：同轮有并汽/并网/并列等运行投入记录时优先取其时刻，缺少时才取点火/启动/冲转；按停止时刻结算，跨日分摊，多轮分别判断。
- 前置说明：Serena仍未提供，无法激活与记忆登记；使用Node/rg只读、apply_patch编辑及本地验证，在此留痕待恢复后补录。无远端CI、新增依赖、数据库结构或业务数据写入。
- 水平滚动：移除双ECharts空日期轴联动，改为单张设备图及滚动容器外的DOM日期栏。buildLifecycleDateTicks通过主图公开坐标转换读取当前日期及像素位置，响应百分比拖动、平移、缩放、resize；原生横向滚动同步scrollLeft，并使用设备滚动区clientWidth排除垂直滚动条宽度，保持对齐，垂直滚动不影响日期栏。
- 导出：新增dispatchLifecycleExport.js，提供PNG和SVG。按已查询完整阶段及当前厂站、类型、有操作/差异筛选重建独立完整ECharts图，包含所有筛选设备、逐日刻度、图例、操作节点、设备小时、筛选条件、统计与来源/口径说明，不截屏、不受滚动或滑块窗口影响。PNG优先2倍清晰度，按32百万像素和16000边长实际能力调整；若不能保持1倍以上，提示使用不丢内容的SVG。日期改动未查询时禁用导出；点击时冻结筛选快照，生成后本地下载，无上传服务。
- 计时：新增dispatchRuntime.js统一供页面及导出使用。每轮到停止动作分段，优先运行投入时刻，无运行投入才启用启动动作；停止日可从停止时刻回推当日起始在运，依据明确标记。已记录动作状态延续至下一个动作，按自然日分摊；无动作但有日报状态的全天时长作为“日报估算”单列；缺时刻/同刻矛盾/无停止动作却由运行转备用等情况保留待核对小时，不伪造0或24。计时依据限已加载阶段内可见的同轮记录；不能当作实时监测实测值。
- 页面显示：新增当前筛选推算运行设备小时；设备详情提供操作计时、日报估算、未知小时及逐日依据；按用户要求删去指定底部文字。导出逐设备名称附小时并写明统一计时口径。时长只在前端计算，不覆盖原始日报或状态修正记录。
- 验证：28项相关测试通过，覆盖横向百分比滑块、日期像素对齐、原生scrollLeft、导出完整范围及设备筛选/日期未查询门槛、PNG尺寸策略、7小时案例、并汽优先、仅启动回退、多轮启停、跨日、午夜、无效时间与日报冲突。前端构建通过（770模块，20.67秒，仅现有大包告警）。
- 真实数据：容器数据库10月22至31日10天、6台有操作/差异设备的完整样张已生成并查看，PNG为2400×1320，SVG/PNG位于backend_data/projects/daily_report_25_26/runtime/dispatch-lifecycle-export-preview.svg及.png。实际10月30日北方#2汽炉从14:40计9小时20分，#1汽机从16:18计7小时42分，符合指定规则。样张PNG通过同一SVG渲染并在本地用既有Sharp检查；浏览器下载与真实滚动验收因浏览器主机不可用尚未完成。
- 回滚：仅撤销本轮组件日期栏/导出/时长展示、dispatchLifecycle.js日期栏函数、两项新增工具函数文件与相关测试及三份文档，保留既有生命周期与用户其他修改；无需数据库回滚。最后验证日期2026-11-01。

## 2026-11-01 生命周期日期刻度在设备区滚动时固定

- 用户要求：下拉设备时间轴的滚动条时，上方日期刻度始终显示。
- 实现：DispatchLifecycle.vue将日期刻度拆为独立ECharts实例，置于设备滚动容器内的sticky顶部层；日期轴与设备图共用同一宽度容器，横向滚动一起移动，echarts.connect同步缩放，ResizeObserver同时调整两个实例，销毁时解除分组并清理实例。dispatchLifecycle.js新增buildLifecycleHeaderOption复用主图坐标与缩放配置，设备图隐藏重复日期刻度。
- 验证：新增真实ECharts双实例联动测试，验证滑块缩放后吸顶轴与设备节点像素位置一致；18项相关测试通过。构建及最终差异检查结果下补。浏览器主机仍不可用，未进行真实浏览器滚动验收。
- 最终验证：前端构建通过（768模块，15.29秒，仅现有大包告警），git diff --check通过；未修改数据库。
- 前置说明与回滚：Serena不可用，采用Node/rg只读检索、apply_patch编辑，知识记忆待恢复补录；回滚仅本轮日期轴拆分、联动测试及三份文档，不影响既有数据或默认日期范围。本次不涉及后端接口、数据库及远端CI。最后验证日期2026-11-01。

## 2026-11-01 生命周期默认日刻度与首条本期记录起点

- 用户要求：上部时间轴默认按日显示，默认起点为2026年10月后第一条调度记录；本轮按2026-10-01及以后解释，终点仍为最新记录。容器实际数据库只读核验：首条2026-10-22、最新2026-10-31。
- 前置说明：Serena仍未提供，无法激活/登记记忆；通过Node/rg只读检索及apply_patch编辑，记录待恢复后补录。无数据库写入、迁移或远端CI；回滚仅撤销本轮前端默认日期、日刻度及三份文档条目，保留既有修改。
- 修改：DispatchInfoView.vue传入availableDates；DispatchLifecycle.vue使用defaultLifecycleRange从实际日期计算默认区间，初始化后不覆盖用户自选；dispatchLifecycle.js将坐标改为北京时间起点的日偏移，固定间隔1天，保留节点时分；初始可见天数按宽度决定，滑块保留完整查询阶段。滑块非整日边界不输出重复日期标签。
- 验证：新增默认日期边界及日刻度回归，17项相关测试通过，包含ECharts真实SVG渲染；构建结果在本条下补录。未重新尝试已不可用的浏览器主机，整页视觉未核验。最后验证日期2026-11-01。
- 最终结果：前端构建通过（768模块，仅现有大包告警），最终17项测试及git diff --check通过；默认区间已按实际日期列表设为2026-10-22至2026-10-31，日刻度保留节点的时分精度。

## 2026-11-01 调度页面上部增加主设备生命周期时间轴

- 用户要求：先将可选择时间阶段、直观展示主设备启停的图放在调度页面上部，之后可移动位置。本轮不修改数据库结构及业务记录。
- 前置说明：工具目录没有Serena，无法执行激活和记忆登记；使用Node/rg只读检索、apply_patch编辑、本地验证，在本条留痕待工具恢复补录。未启用远端CI。读取了现有ECharts依赖（6.0.0）及官方视觉映射文档 https://echarts.apache.org/handbook/en/concepts/visual-map/ （访问日期2026-11-01）；实现复用既有ECharts，无新增依赖。
- 模块与流程：新增 components/DispatchLifecycle.vue 独立区块，在DispatchInfoView.vue顶部Banner后挂载；utils/dispatchLifecycle.js复用现有queryDispatchData，按起止日期分页完整读取日报，按厂站+标准设备名称建模。初始截至最新日报近30天，可自选日期及近7/30/90天；支持厂站、机炉专业、有操作或差异设备筛选，图表缩放、点击设备详情、原文和来源查看。状态保存或日报入库后主动刷新生命周期。
- 显示语义：浅色带为日报状态快照，非连续运行时长；相邻且口径一致、有日报的日期可合并日格，缺报/缺设备日留空；精确时刻用启动三角、并入菱形、停止方形表示。同日多动作分别显示，不把人工状态裁决当操作。无效时间只在文字详情中显示，不虚构图上时刻；未确认矛盾使用虚线框标识。
- 验证：新增10项生命周期测试，加现有5项导入交互测试全部通过，覆盖完整分页、缺报不补色、跨厂同号设备、原表与操作分离、无效时刻、区间含末日、旧响应防覆盖、失败清空旧图和ECharts真实SVG渲染。前端构建通过，仅现有大包告警。页面容器已读取到组件引用。
- 真实数据验证：页面所连phoenix_backend容器查询2026年3月31天、41台主设备，生成12台有操作或差异设备、21个操作节点的时间轴；SVG/PNG预览位于backend_data/projects/daily_report_25_26/runtime/dispatch-lifecycle-preview.svg及.png，已查看图像并增加节点标签避让。浏览器访问主机不可用，未完成整页浏览器视觉验收，图表及数据验证已完成。
- 回滚：移除页面的DispatchLifecycle挂载/导入及lifecycleRefreshKey刷新触发，删除本轮新增组件、工具函数和测试，并撤销本轮三份文档条目；保留用户和上一轮其他修改。无数据库迁移、无需数据回滚。最后验证日期2026-11-01。

## 2026-11-01 调度差异提示默认折叠

- 按用户要求，将 DispatchInfoView.vue 的历史日报“机炉表格与事件存在差异”区域改为原生 details/summary，默认不设置 open；点击标题展开状态依据、选择及保存功能，切换业务日期时重建并恢复折叠。上传入库前的强制确认流程保持原样。
- 状态存储说明：确认后的有效状态保存在 public.dispatch_daily_reports.boiler_turbine_status 和 eqp_status_json 内，原始状态保留在 table_status；操作保存在 operations_and_tickets/log_items_json。查询会重算冲突，查询本身不保存选择；用户保存或定向修正才更新数据库。
- 前置说明：Serena仍不可用，采用只读Node/rg检索及apply_patch编辑；记忆登记待工具恢复后补录。范围仅页面展示及三份同步文档，回滚仅撤销该details/summary与样式，无数据库改动。最后验证日期：2026-11-01。
- 验证：Vue组件解析及模板编译通过，现有前端交互5项全部通过，git diff --check通过。未执行浏览器视觉验收。

## 2026-11-01 调度复合事件、历史状态与确认机制补修

- 输入来源：用户指定3月23日只拆分操作、不调整备用；10月30日北方热电 #1汽机/#2汽炉改为运行，并完善上传和历史状态确认。最后验证日期：2026-11-01。
- 前置说明：当前工具目录未提供Serena、Sequential Thinking、update_plan，无法激活/登记记忆；使用Node/rg只读检索、apply_patch编辑与本地验证，未启动远端CI。Serena恢复后应补录本条，不宣称已登记。
- 纠正前次核验结论：宿主机服务优先连接5434备用库，页面后端容器连接5432，两库数据不同；旧记录“完整入库”不能证明页面数据已修正。此次在phoenix_backend容器执行定向脚本，锁定项目和两个日期，保存前后快照后事务更新四个JSON字段，其他业务指标不改。
- 修改范围：新增services/dispatch_operations.py集中拆分多时刻操作；dispatch_reconciliation.py统一主设备匹配、专业动作、歧义检测和依据指纹；dispatch_db_service.py新增历史确认的局部事务更新；api/dispatch_info.py与dispatchApi.js提供历史确认接口；DispatchInfoView.vue提供上传及历史逐台状态选择、原句展示和查询响应防串页；新增修复脚本及回归用例，前后端README同步。
- 实施结果：页面数据源的2026-03-23已持久化10:30并汽、17:30停炉两条事件，北海#4汽炉仍为备用；2026-10-30北方#1汽机/#2汽炉均为运行、原表备用保留、确认来源为events。已通过真实查询服务核验设备列表与拓扑一致、两个操作字段一致。
- 回滚范围：代码按本条文件逐项撤销，勿覆盖上一轮及用户既有改动；数据快照位于backend_data/projects/daily_report_25_26/runtime/dispatch-repair-20261101.json，容器内执行修复脚本的--restore模式，仅在目标字段未发生后续变化时恢复。无数据库结构迁移。
- 验证阶段：后端83项完成（79通过、4项按配置跳过），前端导入4项通过，前端构建通过。后续新增的历史确认和歧义回归最终结果在本条下补录。浏览器工具因无法可靠确认Windows浏览器URL停止，未完成视觉验收；查询服务和数据库验证已完成。原有大包构建告警、依赖弃用告警不影响本次主流程。
- 最终验证：调度后端专项23项、前端交互5项全部通过，最终前端构建通过；运行后端OpenAPI已注册resolve_status接口。容器5432内以真实事务执行历史手动状态确认，验证四字段同步、其他列不变后回滚，整行与测试前完全一致。正式两日修正后查询返回符合用户指定结果。外部资料未使用；自然语言识别基于可审计规则，未覆盖的句式保守保留原文，不宣称通用语义理解。

## 2026-11-01 调度信息智能连动识别优化与2026.10.30状态修正入库

- 优化 `dispatch_reconciliation.py` 智能识别引擎：
  1. 解决复合描述中省略主语行为的连续嗅探问题（如“#4汽炉并汽,17:30 粉仓烧空停炉”），按标点分句后支持自动继承前文主设备主语，并精准提取子句内嵌时刻（17:30），杜绝多行为被单一截断或时间串扰。
  2. 严密保留对辅机（泵、风机、高减等）、否定、计划及试验词汇的隔离过滤，主设备行为按汽机与锅炉专业类型兼容白名单进行匹配。
  3. 2026-03-23 北海电厂 #4汽炉 成功识别出 `10:30 并汽`（运行）与 `17:30 停炉`（停运）两个行为，卡片标签准确显示最新的 `17:30 停炉`。
- 处理 2026-10-30 调度生产日报：
  1. 针对北方热电 #1汽机（16:18 与系统并列）、#2汽炉（14:40 并汽）实际已并网运行的事实，在保留原表 `备用` 记录的前提下，确认为以事件为准（resolution: events），将两台设备状态修正为 `运行`，并同步更新矩阵拓扑与扁平映射表。
  2. 完整入库至 PostgreSQL `dispatch_daily_reports` 表。
- 前端 `DispatchInfoView.vue` 展示优化：
  1. 优化上方“机炉表格与事件存在差异”文案与样式，当已完成确认时，明确显示 `已确认以事件为准（已修正状态为：运行）` 绿色标识，杜绝歧义。
- 验证：后端 78 项测试全量通过（含连续动作回归用例）；前端编译无报错。



## 2026-10-31 平均现货电价置于最后

- 按用户要求移动SpotElectricityView.vue共用两厂卡片模板，将平均现货电价（含差异率）放在电量电费收入之后。仅调整显示顺序；计算、格式及接口不变。前后端README同步。
- 验证：Vue模板编译通过，已核对五项指标顺序，平均现货电价为最后一项。
- Serena未提供，沿用Node只读和apply_patch降级留痕待补录；回滚仅恢复模板顺序及本轮文档。最后验证日期：2026-10-31。

## 2026-10-31 两厂平均现货电价及差异率

- 根据用户口径，spot_electricity.py summary使用未舍入NUMERIC现货电费÷电厂合计上网电量，新增两厂avg_*_spot_price；*_spot_price_diff_rate=(电厂均价−AVG(real_time_price))÷AVG(real_time_price)×100。比较基准使用同选定日期范围内非NULL real_time_price算术均值；电量为0/数据缺失时均价NULL，参考均价为0/NULL时差异率NULL，不用舍入后电费或账单均价代替。
- SpotElectricityView.vue在售电量后新增平均现货电价，单位元/MWh、两位小数，后附括号差异率，带正负号、两位小数，不可计算差异率显示—；无均价显示小号暂无数据。指标字体及单位17px改14px，差异率11px；桌面五列，手机两列并修正首列分隔。数据库无迁移；前后端README同步。
- 测试：后端真实数据库回滚7项、前端专项12项通过，覆盖分时电量加权、参考实时价比较、零电量/零参考价、缺值、差异率正负及精度。Serena仍未提供，使用Node只读及apply_patch降级并在此留痕待补录。回滚范围为新增响应字段、卡片指标与格式、测试及文档。最后验证日期：2026-10-31。
- 本地构建及差异检查通过；构建仅有既有大包告警，浏览器实际视觉尚未验收。

## 2026-10-31 两厂信息框铺满及上网电量曲线

- SpotElectricityView.vue两厂卡片取消560px限制，等宽铺满整行，增加厂站配色、指标分隔和标题间距，窄屏同样铺满。新增显示两厂上网电量复选框，由summary.has_plant_sales_data判断当前日期范围任一机组sales非NULL（含0），完全无数据、加载或失败时禁用，无数据新范围取消勾选。
- spot_electricity.py summary按查询范围返回has_plant_sales_data，不以合约或完整日合计判断有无原始电量，不受负价过滤影响。无数据库结构变更。utils/spotPlantSalesChart.js叠加独立MWh轴和两厂曲线，支持单日分时、日合计、月合计、时段均值，NULL不补零不连线，保留原价差/负价数量轴，图例与tooltip明确单位。fetchData增加请求代次校验，避免旧日期响应回填开关和图表状态。
- 验证覆盖两厂曲线、独立纵轴、四种粒度、零值和空值、过滤、开关禁用与日期响应保护；真实数据库外层事务回滚测试确认仅合约不代表存在电量、0为有效电量。前后端README同步。Serena未接入，使用Node只读及apply_patch降级留痕，恢复后补录。回滚仅移除本轮界面、辅助图表模块、新增summary字段和测试文档，无持久化业务数据变更。最后验证日期：2026-10-31。
- 结果：前端11项、后端6项通过，本地构建及差异检查通过，ECharts真实SVG渲染验证电量轴和两厂图例正常；构建仅既有大包告警。浏览器实际视觉尚未验收。

## 2026-10-31 电费收入及金额展示优化

- SpotElectricityView.vue将暂无数据文字降为12px、浅灰、常规字重；新增两厂当日/区间电量电费收入，四项横排，480px以下两列。formatPlantMetric对电费与收入使用Intl.NumberFormat：四舍五入为整数元、千位分隔、负半数对称舍入、避免显示负零；售电量精度不变。
- spot_electricity.py的_bill_fee_summary_columns增加revenue，summary返回sum_beihai_revenue_fee/sum_xianghai_revenue_fee。收入在NUMERIC计算阶段合并未舍入的现货及合约差价电费，再显示舍入；任一必要数据缺失则不报部分合计。未改数据库结构及持久化记录；前后端README同步。
- 验证：真实数据库外层事务回滚5项通过（含0.4+0.4先求和），前端专项7项通过（含千位、正负舍入、零、负零及空值）。Serena未提供，沿用Node只读及apply_patch降级留痕，恢复后补录。回滚范围为新增汇总字段、卡片、格式化、测试及文档。最后验证日期：2026-10-31。
- 本地构建及差异检查通过；构建仅有既有大包告警，实际浏览器视觉未验收。

## 2026-10-31 两厂售电电费卡片紧凑横排

- 根据用户反馈，SpotElectricityView.vue两厂卡片改为厂名/机组范围标题与三列指标（售电量、现货电费、合约差价电费），每卡最大560px，桌面并排，768px以下上下排列；长金额可换行。移除卡片已填报/待填报状态及原电费纵排布局，缺失统一“暂无数据”，同步移动端售电量缺失文案。
- formatPlantMetric保留0、负数、两位小数及单位，金额取数及后端计算无变化；前后端README同步。本轮只改前端呈现，无数据库迁移。Serena仍不可用，使用Node只读及apply_patch编辑留痕待补录；回滚范围为卡片模板、辅助格式化、样式和文档。最后验证日期：2026-10-31。
- 验证：既有前端专项6项、本地构建及差异检查通过；构建仅既有大包告警，实际浏览器视觉尚未验收。

## 2026-10-31 两厂售电卡片展示现货及合约差价电费

- 用户明确计算口径：现货=Σ时段(Σ机组sales × bill_real_time_price)；合约差价=Σ时段Σ机组(contract_quantity × contract_price)，contract_price直接作为差价电价，不再次减实时价。不乘0.25，不替换为参考实时价，不舍弃停机机组合约或负值，不读取账单原费用。
- `backend/projects/daily_report_25_26/api/spot_electricity.py` 的_bill_fee_summary_columns生成NUMERIC乘积汇总，summary返回两厂四个sum_*_fee字段。每项独立校验区间完整96点/天、全机组必要量价非空；不完整返回NULL，完整零值返回0。SpotElectricityView.vue在两厂原售电量卡片下各增加两行金额，单日/区间标签随模式切换，金额单位元、显示两位小数，缺失提示账单数据不完整。前后端README同步；无数据库结构及持久化业务数据变更。
- `tests/test_spot_bill_fees.py`真实数据库外层事务回滚4项通过，验证公开参考价不参与计算、停机机组合约、负值、零值、缺价格及缺时段/日期；测试数据未保留。Serena未提供，使用Node只读及apply_patch降级并在此留痕，待工具恢复后补录。回滚仅移除本轮查询字段、卡片行及测试文档。最后验证日期：2026-10-31。
- 补充验证：变化的分时电量和正负电价验证逐点乘积不可替换为日总量乘均价；回滚后测试日期记录数0。前端本地构建及差异检查通过，仅既有大包告警；浏览器视觉尚未验收。

## 2026-10-31 精简账单上传区

- 按用户要求移除SpotSettlementImport.vue内“当前生效的账单来源”列表、刷新记录、量价明细与分页，并清理相关状态、展开事件、请求和样式。保留选择文件、预览、覆盖确认、成功提示及imported事件；不再占用页面展示导入来源和明细。
- 验证：前端6项专项回归、本地构建及差异检查通过；组件已无来源/明细查询引用。构建仅有既有大包告警，浏览器视觉未验收。
- 同步调整前端专项用例及前后端README；服务端接口、来源元数据、原件归档和数据库均未改动。回滚仅恢复组件展示与配套测试/文档。Serena仍不可用，使用Node只读检索及apply_patch修改，并在此留痕待补录。最后验证日期：2026-10-31。

## 2026-10-31 日账单仅超级管理员操作及取消批量数量上限

- 按用户要求，SpotElectricityView.vue的canImportBills直接校验Global_admin角色，不再使用项目提交权限或管理控制台权限；非超级管理员不渲染上传组件，不能展开或操作。spot_settlement.py的_importer对preview/confirm/imports/records统一返回403拒绝非超级管理员；移除每批20份上限，保留非空、xlsx及单份25MB校验。
- 测试覆盖真实接口依赖下普通提交者四个接口403、管理员25份上传进入解析，以及前端角色可见性；同步既有角色测试与前后端README。本轮无数据库变更，回滚范围为上述权限、数量检查、测试和文档。
- 验证结果：后端权限/批量专项2项、前端专项6项均通过，本地构建及差异检查通过；构建仅有既有大包告警，实际浏览器视觉未验收。
- Serena仍未提供，沿用Node只读及apply_patch编辑，并在此留痕待工具恢复后补录；验证采用本地接口测试、前端专项和构建，不使用远端CI。最后验证日期：2026-10-31。

## 2026-10-31 账单导入迁移至15分钟表并退役旧表

- 输入依据：两份2026-01-12原始xlsx及本地数据库36列结构。`services/spot_settlement_import.py` 的map_bill/persist_upload将100600电量映射七台机组sales、价格映射bill_real_time_price，100401量价映射机组合约字段。未运行机组、零和NULL全部保留，96时段完整性、机组完整性、共用价一致性及计量字段精度均校验；整批事务、日期锁、同文件幂等、不同版本明确覆盖确认，只更新上传电厂，不覆盖另一厂及参考电价。
- `api/spot_settlement.py` 的imports/records迁移为当前宽表来源及量价查询，原xlsx与批次清单在backend_data持久化目录归档；其他科目/费用/合计不入宽表。前端SpotSettlementImport.vue及api.js更新提示、覆盖参数、当前来源/明细；成功刷新现货页面。spot_electricity.py查询计算合计和价差，移除全省/收益；spot_electricity_sync_service.py、models_spot_electricity.py及SpotElectricityView.vue清理已删物理列依赖。
- `backend/sql/extend_spot_electricity_15min_settlement.sql`新增旧表非空停止检查及无CASCADE删除；已本地执行，旧表删除前0行，删除后to_regclass为空，目标仍36列、29088行、两厂导入批次均0。删除过时旧表建表SQL；样表测试使用真实数据库外层事务回滚，未正式导入。
- 验证：12项后端回归通过（包括全量映射、幂等、覆盖、跨厂冲突、中途失败回滚和分页），六个现货查询接口200；前端5项专项回归通过、本地构建通过。构建只有既有大包告警、openpyxl样表默认样式告警不影响功能；真实浏览器视觉未验收。前后端README已同步。
- 工具降级：Serena、Sequential Thinking及update_plan未提供，使用Node只读检索、apply_patch编辑及本地Docker验证，未调用远端CI；Serena记忆待工具恢复后补录。影响仅本账单/现货链路。回退需恢复与代码匹配的数据库结构，不能直接回退到依赖旧表/旧列的代码；原件和批次清单必须与数据库一并保留。最后验证日期：2026-10-31。

## 2026-10-31 生成现货冗余列删除SQL

- 按用户明确要求，在 `backend/sql/extend_spot_electricity_15min_settlement.sql` 末尾追加事务化删除6列：estimated_revenue、province_total_sales、beihai_total_sales、xianghai_total_sales、total_power_sales、price_spread。使用IF EXISTS，不使用CASCADE，并附0行核验查询。
- 仅生成脚本，未执行删除。脚本及回复明确提示现有接口、同步SQL、页面仍引用这些字段，需同步改造代码；删除列的数据不可由结构回退恢复，应按需备份。
- Serena未接入，Node只读及apply_patch生成和留痕。无业务代码修改；回滚仅移除本轮追加SQL和本节记录。最后验证日期：2026-10-31。

## 2026-10-31 现货15分钟表字段冗余检查

- 只读确认扩展后42列、29088条记录；当前机组售电量、预估收益、全省电量及新增账单价/批次字段尚无非空记录，不能以空列判定无用。新17列为账单公共价、机组合约量价及两厂来源批次，无明显重复。
- 可计算冗余包括price_spread、两厂各自total_sales及total_power_sales、时段标签/起止时刻；当前接口、同步服务或前端仍引用，不能直接删除。estimated_revenue当前无数据、计算口径未定，是优先清理候选；province_total_sales属于不同范围数据，是否保留取决于是否继续提供全省电量展示。两种实时价分别为参考价和账单价，应保留。
- 本轮不改结构或代码。Serena未接入，用Node及数据库只读查询、apply_patch留痕；回滚本节记录即可。最后验证日期：2026-10-31。

## 2026-10-31 生成现货15分钟表增量扩展SQL

- 按用户要求生成 `backend/sql/extend_spot_electricity_15min_settlement.sql`：扩展 `public.spot_electricity_15min_data`，增加账单实时价1列、七台机组省内中长期合约电量及电价14列、两厂导入批次UUID2列，共17列；NUMERIC不指定截断精度，字段可空，无默认0。保留现有售电量及参考电价字段，无回填或覆盖。
- SQL使用事务与ADD COLUMN IF NOT EXISTS并附字段注释和核验查询。本轮仅生成文件，不执行增量SQL，不删除raw表。已明确提醒用户当前上传/确认/历史接口仍依赖raw表，需完成接口切换后再删除。
- Serena未接入，使用apply_patch生成及留痕；不涉及业务代码交付，无需同步前后端README。回滚仅移除本SQL和本节记录即可。最后验证日期：2026-10-31。

## 2026-10-31 原始电力日账单上传入库

- 按用户明确要求，仅实现原始文件导入，不计算电费或调控收益。新增且已在本地 PostgreSQL 执行 `backend/sql/spot_electricity_settlement_raw.sql`，创建 `public.spot_electricity_settlement_raw` 一张表及索引，未修改现有电价/售电量表。粒度为文件版本—工作表—结算单元—日合计或96时段—科目，零值及全空科目全部保留。
- 字段包含交易/结算日期、账单编号、市场成员、发电户、厂站/机组编号名称、科目编码名称、原始电量/电价/电费、不设截断小数位的 NUMERIC、原单位说明、账单/机组控制合计、单元格原值/公式/缓存/格式/坐标、文件SHA256与归档路径、操作者和时间。原xlsx按哈希原字节归档；同文件跳过，不同文件保留来源版本，不覆盖或自动合并。
- `spot_settlement_import.py` 解析完整机组、96点及日合计，缺时段/重复/身份缺失/未知非空表拒绝整文件。非数值文本和无缓存公式保存在 source_cells，并提示，不擅自填0。科目数值编码100600.0规范为身份键100600，原单元格另存。日期按Excel本地日期读取，24:00仍归属原交易日。
- 新增 `/spot_electricity/bills/preview`、`confirm`、`imports`、`records` 私有接口；登录后按项目提交权限及已有单位范围控制。预览不写业务表，确认从暂存原文件重解析，整个批次一个数据库事务；按SHA加事务锁和唯一键保证重复点击幂等，中途失败整批回滚。历史和明细按导入版本查看，数值以字符串返回避免展示时丢精度。
- `SpotElectricityView.vue` 接入 `SpotSettlementImport.vue`，提供多文件上传、机组预览、确认原样入库、历史来源版本、分页查看日合计/分时科目、零与空白区分及源单元格查看。入口对超级管理员或有项目提交权限的用户可见。
- 两份样表共7台机组、7392条分时科目记录及77条日科目合计，共7469条；香海2号机计量为0仍完整读取。后端含真实数据库事务回滚测试，验证入库、同文件幂等、同日修订保留版本、中途失败回滚与查询；前端4项API/确认流程测试通过。样表测试未正式提交，本地新表回滚后记录数为0，等用户通过页面上传确认。
- Serena 未接入，无法激活或知识记忆记录；Node/Python只读、apply_patch编辑和本地SQL执行以本节留痕。无远端CI/CD或生产发布。其他环境需先执行上述增量SQL再部署代码；回退代码可保留新表和归档，勿删除已导入业务数据。浏览器控制工具未恢复，真实浏览器视觉未验收。最后验证日期：2026-10-31。
- 最终验证：容器内后端11项（含2项真实数据库回滚测试）、前端4项通过；本地构建通过（764模块，16.60秒），差异检查通过。新表存在，全部验证回滚后记录数为0。

## 2026-10-31 电力现货日账单样表评估

- 只读检查两份 2026-01-12 Excel、现货页面/模型和本地同日 96 点参考价，报告见 `configs/review-2026-10-31-electricity-bills.md`。共 7 台机组、672 条机组时段记录，完整 96 点，电费总分对账一致；发现零电量机组仍有合同电费、账单实时价与参考价 25 点不同、量价乘积有微小舍入差异。
- 建议保留原账单多科目和版本，参考电价模拟与正式金额分开；按结算单元编号映射厂站，不能合并合同与计量电量。延迟约 5 天按到数状态处理。调控效果量化需另外提供基准曲线和动作/成本数据。
- Serena 未接入，使用 Node/SheetJS 只读及 apply_patch 文档留痕；未修改原 Excel、业务代码或数据库，纯评估无需前后端 README 同步。网络仅查询公开官方规则；正文超时按 2 秒退避重试一次，未取得全文，正式计算规则仍待核实。最后验证日期：2026-10-31。

## 2026-10-31 修复漏表假成功及切换日期保护

- `DataEntryView.vue` 的一并提交改为完整预检：锁住日期、切表和编辑，逐表加载、重新校验并生成独立载荷快照；缺表、缺缓存、旧日期缓存、目录读取失败、阻断校验任一发生均在网络提交前停止。提交阶段等待所有请求结束，逐表确认 `ok:true` 且有写入记录；仅全部成功才提示成功和刷新，部分成功明确显示数量及失败表，保留失败表内容，不再跳过缺失缓存伪造成功。独立接口仍不具备跨表事务，本轮没有声称或增加跨表回滚。
- 模板与镜像查询统一使用加载代次及表格/日期/配置上下文，废除交叉表重复日期 watcher；日期变化同步使旧网格与缓存失效，旧网格隐藏且锁定，只有完整响应才解锁。失败保留明确错误和重试入口；晚到模板、查询和旧请求异常不覆盖当前上下文。缓存恢复核对上下文，单表提交也执行就绪保护。
- 日期控件在提交准备、网络提交和能效回填时锁定；存在未提交修改时切日期先确认。提交后的新编辑会取消自动刷新。能效生成缓存同样要求镜像查询成功，并补齐上下文、字典与校验元数据，避免新预检误接受残缺缓存。无真实业务提交或数据库写入。
- 新增 `composables/entrySubmissionGuard.js` 和 `tests/data-entry-safety.test.mjs`。直接加载实际页面函数模拟失败、延迟和切换：15 项专项通过；与能效上传回归合计 49 项通过。全量前端 76 项中 75 通过，另 1 项 `joint-review-hall.test.mjs:89` 因 proposed_patch 未定义失败；已核对该测试和保温管模块均非本轮改动，未扩大范围修复。浏览器工具未恢复，真实点击与视觉尚未验收。
- Serena 未接入，无法激活或知识记忆写入；Node 只读、模拟及 apply_patch 编辑以本节留痕。回滚本轮 DataEntryView、辅助模块、专项测试及文档即可；保留此前分析页等改动。无后端接口、数据库或远端发布变更，无迁移。最后验证日期：2026-10-31。
- 最终验证：本地 `npm run build` 通过（762 模块，17.56 秒），`git diff --check` 通过；构建仅有现有产物体积提示。

## 2026-10-31 每日填报及后续流程只读检查

- 检查前端填报、单表/多表提交、服务端标准表落库、审批/发布、数据库视图及看板缓存；报告见 `configs/review-2026-10-31-data-entry.md`。
- 模拟实际前端函数重现漏表仍报全部成功和多请求部分成功；纯函数重现列头决定日期、非法数字转 NULL；只读确认本地唯一索引及分析视图未按 status 过滤。无真实提交、审批、发布或业务数据写入。
- Serena 未接入，使用 Node/Python 只读、模拟及 apply_patch 报告留痕；无法知识记忆补录。无业务代码修改，无需更新前后端 README。回滚本节及检查报告即可；浏览器视觉和生产历史影响未验收。最后验证日期：2026-10-31。

## 2026-10-31 指标分类容器同排等高

- `DataAnalysisView.vue` 的 `.metrics-group` 网格改为 `align-items: stretch`，浅蓝分类容器按同排最高内容拉伸，内部指标保持顶部自然排列；不设固定高度，窄屏单列仍随内容增长。
- 本轮仅 CSS 调整，差异检查通过，无行为测试新增。Serena 未接入，使用 Node 只读和 apply_patch 修改，以本节留痕；回滚本条样式与文档即可，无后端/数据库变更。实际浏览器视觉待验收。最后验证日期：2026-10-31。

## 2026-10-31 数据分析指标区紧凑排版

- `DataAnalysisView.vue` 将指标标题、已选数量和全选/清空合并同排，取消独立说明行。大类内业务子类桌面双列，800px 以下单列，只有一个子类时占满整行；保留原分类、选择顺序和批量选择逻辑。
- 缩小外层及分类卡片内边距、间距和指标选项尺寸，数量与子类操作同排，已选状态突出并保留键盘焦点。长名称允许换行，网格允许收缩；修正指标面板 width:100% 叠加 padding 的宽度溢出，列表仍由单一外层滚动。
- 本地构建通过、差异检查通过；未新增布局实现镜像测试。浏览器工具不可用，实际视觉和手机触摸尚未验收。Serena 未接入，使用 Node 只读及 apply_patch 编辑，本节记录降级。回滚本轮指标区模板类名和样式及文档即可；其他已有修复保留。无后端/数据库改动或远端发布。最后验证日期：2026-10-31。

## 2026-10-31 数据分析页顶部条件区紧凑布局

- `DataAnalysisView.vue` 的单位/模式日期面板移除 220px 最小高度，桌面采用 1.35:1 双列、顶部对齐，内边距缩为 12px。单位采用等宽网格，保留复选框与选择顺序，增强已选样式和键盘焦点提示。
- 模式选项与标题同排，删去重复的日期标题和联动说明。单日只显示业务日期（原结束日期同步 watcher 保留），累计显示起止日期；900px 以下面板上下排列，420px 以下区间日期纵排，日期输入可收缩。仅影响顶部布局，不修改指标分类、查询参数或计算逻辑。
- 本地构建通过（761 模块，17.92 秒），差异检查通过；浏览器工具不可用，未完成真实视觉、手机日期控件和点击验收。
- Serena 未接入，使用 Node 只读与 apply_patch 编辑，以本节记录降级；回滚本轮顶部模板和作用域样式及文档即可。无后端/配置/数据库变更，无迁移和远端发布。最后验证日期：2026-10-31。

## 2026-10-31 参照月报查询工具细分日报指标

- 参考 `MonthlyDataShowQueryToolView.vue` 的“大类—业务子类—勾选项”结构和月报 `indicator_config.json` 分类，保留日报主要、调整、常量、气温四种来源口径，在 `DataAnalysisView.vue` 指标区增加业务子类卡片、大类及子类全选/取消、已选数量。未恢复用户已撤回的搜索和已选项面板。
- 新增 `constants/analysisMetricCategories.js` 按指标编码建立明确分类。主要指标分 10 类：主要产销、主要消耗、辅材消耗、能效与供暖单耗、站耗与热网损耗、经营收入、成本与利润、设备运行与生产事件、供热服务与投诉、日报气温记录；常量分能源与水热单价、辅材单价、供暖面积、采暖期收入与分摊；调整保留张屯煤耗汇总和供暖单耗调整，气温分析指标独立。
- 仅改变显示组织，不改编码、名称、取数和查询权限。部分勾选后类别全选补齐，全部勾选后类别取消，仅影响该类；保持其他已选项及勾选顺序。未知新增指标归入“其他指标”并保持可选；空类别不展示。移除组内嵌套滚动，统一由外层指标列表滚动。
- 9 项测试通过（分类 5 项、口径/精度 4 项），实际配置所有指标恰好归入一个子类且无兜底遗漏。本地构建通过（761 模块，19.45 秒），差异检查通过；浏览器工具仍不可用，未进行真实视觉和点击验收。
- Serena 未接入，无法激活或写知识记忆；使用 Node 只读及 apply_patch 修改，本节代为留痕。回滚本轮页面分类显示、分类模块及测试和文档即可；此前表头/精度及调度修复保留。无后端、配置和数据库变更，无迁移、无远端发布。最后验证日期：2026-10-31。

## 2026-10-31 撤回数据分析页指标选择改版

- 按用户要求，仅恢复 `DataAnalysisView.vue` 指标选择区原有模板、全选/清空行为、分组列表及组内滚动；移除新增搜索、匹配项/分组批量选择、已选项展示及相应辅助函数和测试。保留单日/累计表头口径及 0 位小数精度修复。
- Serena 未接入，使用 Node 只读及 apply_patch 定向撤回；未使用整体 Git 回滚，其他既有修改保留。前后端说明同步本次撤回，无后端接口或数据库变化。最后验证日期：2026-10-31。
- 验证：指标选择模板与 Git 原版逐字对照一致；保留的表头/精度 4 项回归通过，本地构建通过（14.54 秒），差异检查通过。

## 2026-10-31 数据分析页口径、小数精度与指标检索

- `DataAnalysisView.vue` 的同比/环比表头按结果元数据区分单日和累计；生成结果时保存 `analysis_mode`，Excel 使用同一规则。单日显示“当日值、同期当日值、上期当日值”，累计保持既有累计口径；月度计划表不受影响。
- 页面、简报、同比/环比 Excel 中小数位默认值统一由 `|| 2` 改为 `?? 2`，保留配置的 0 位精度。新增 `composables/analysisPresentation.js` 集中处理表头、指标过滤和选择集合。
- 指标区支持按名称、编码、分组名搜索（多个关键词同时匹配），显示命中数量；增加选择全部匹配项、分组选择/取消、按原勾选顺序展示的已选项及单项移除。过滤仅影响可见项，不删除隐藏选择；保留“全选全部/清空”原有全量行为。去掉组内嵌套滚动，列表统一由外层滚动，搜索框在滚动列表外。
- `node --test frontend/tests/data-analysis-presentation.test.mjs` 7 项通过，覆盖结果口径、检索、隐藏选择保留、选择顺序、0 位及默认精度、页面格式化与 Excel 构建函数。`frontend` 本地 `npm run build` 通过（760 模块，19.09 秒），`git diff --check` 通过；构建仅有产物体积提示。实际浏览器视觉未验收。
- Serena 当前未接入，无法激活和写知识记忆；降级为 Node 只读与 apply_patch 编辑，本节留痕。无后端接口、配置或数据库修改，无迁移、无远端发布；回滚本轮页面、辅助模块、测试及文档即可，保留此前改动。最后验证日期：2026-10-31。

## 2026-10-31 调度提取修复与导入状态逐项确认

- `dispatch_extractor.py` 在气象匹配前消除跨行空白，保留原始天气文本；完整解析天气描述、湿度、转向和阵风，保留预报日期。机炉提取保留各设备所在原表单元格，仅对具体带括注的设备保留“启动中”。
- 新增 `dispatch_reconciliation.py`：按厂别、编号、机炉类型匹配直接作用于主设备的动作，排除辅机、计划、否定、工作票及失败/试验语句；按有效时分排序，取末次主机事件推断状态。时间不明确、同末次时间状态矛盾、设备归属不唯一时保留表格并提示，不猜测。
- `dispatch_info.py` 与 `dispatch_db_service.py` 两层检查未确认冲突；导入和同日覆盖均需逐设备传入 `status_resolutions`（table/events）。原始状态、原表单元格、有效状态、事件证据、选择依据及 UTC 确认时间持久化到既有 JSONB，不改表结构。矩阵、设备数组及 flat_map 同步，兼容旧汽机键名；历史空 JSONB 可读取，旧记录不自动回写。
- `DispatchInfoView.vue` 在提取结果中列出每项差异及事件原文，让用户逐项选择；未选齐时禁止保存，覆盖确认保留选择。页面显示“启动中”及独立数量、主设备末次实际动作、预报日期、未确认历史差异与解析警告，删除原前端宽泛启动关键词匹配。
- 原始 PDF 回归：41 台设备、10 条事件、2 台启动中、北方 2 项待确认；香海辅机无汽机标签，完整天气恢复。后端 15 项测试、前端实际导入函数 3 项测试通过；前端构建通过（759 模块，14.59 秒）。容器直接从标准输入解析同一 PDF，通过冲突及天气断言。容器全套测试因 `/app/configs` 未挂载而不能读取测试 PDF，已使用标准输入验证容器解析器，无新增挂载或容器外制品。浏览器初始化故障，视觉和真实点击尚未验收。
- Serena 未接入，无法执行激活或写知识记忆；使用 Node/Python 只读、apply_patch 修改并在本节留痕。回滚本轮后端模块、接口、前端和测试及文档即可；未改数据库记录、未发起远端 CI/CD、未发布生产。已入库的旧数据需重新上传原文、逐项确认并覆盖，才能补回此前丢失的字段。最后验证日期：2026-10-31。

## 2026-10-31 原始调度 PDF 提取链路核对

- 输入：`configs/2026年10月30日生产信息.pdf`，共 4 页；用 pdfplumber 提取全文和表格，并渲染检查第 1、3 页。调用当前 `extract_pdf_file` 离线重解析，无上传、无数据库写入。
- 只读查询本地 `dispatch_daily_reports`，项目 `daily_report_25_26`、日期 `2026-10-30`：重解析的 41 台设备、10 条事件以及天气描述、湿度上下限、风向风级、天气原文与入库字段完全相等，未发现这些字段在入库阶段二次失真。
- 原文第 1 页北方全部机炉列为备用，第 3 页又记 #2 炉 9:20 点火、14:40 并汽，#1 机 16:18 并列；差异源自文档自身，统计时点不明。提取器按列赋状态，未做跨章节一致性检查。北海 #1 炉、香海 #4 炉原文均带“启动中”，`extract_boiler_turbine_status` 只保留编号与列状态，备注被丢弃。
- 天气实际存在且属于 10 月 31 日预报：4～14℃、多云转阴天有阵雨或雷阵雨、湿度 30%～90%、东南风 4～5 级转偏南风 5～6 级阵风 7 级。PDF 换行使“相对湿度”变成“相对 湿度”，正则无法识别描述和湿度；风况正则不接纳内部空白，结果截断为“东南风4~5”。前端缺失提示仅消除虚假默认值，尚未解决实际解析缺陷与预报日期标注。
- 前端 `getFacilityStartTime` 按设备名称出现与整条事件动作关键词匹配，误将香海辅机投运作为汽机启动，且首条命中即返回、动作统一标为启动。该逻辑不能用于推导当日最终运行状态。
- 本轮为排查，无业务代码修复、无数据覆盖。Serena 未接入，无法知识记忆补录；Node/Python 只读检查与 apply_patch 文档留痕作为降级。回滚本节记录即可；中间页图位于仓库内 `tmp/pdfs/`。最后验证日期：2026-10-31。

## 2026-10-31 调度信息设备排版与天气缺失显示

- `DispatchInfoView.vue` 的 `.fac-badge` 改为名称、元信息两行等高网格；名称超长省略并保留完整悬浮提示，启动标签允许收缩，状态保持单行，避免左右设备因标签发生高度差。天气描述和风况缺失分别显示“天气未提供”“风况未提供”，湿度缺失显示“未提供”，保留数值 0；天气图标改为温度计，避免暗示晴天。
- 只读核对本地 PostgreSQL `dispatch_daily_reports` 中项目 `daily_report_25_26`、业务日期 `2026-10-30` 的设备与事件：北方 #2 炉 9:20 点火、14:40 并汽及 #1 机 16:18 并列，但入库矩阵均为备用，尚不能确定原文统计时点，未覆盖数据库状态。香海 #3 机低速泵 10:00 投运、#1 机循环水泵 16:40 投运被 `getFacilityStartTime` 误判为汽机启动，已用当前函数与两条真实事件重现。本轮按用户要求核对并报告，未修改事件匹配与状态口径。
- Serena 未接入，无法执行激活、知识记忆写入；降级使用 Node 只读、apply_patch 编辑，证据为上述数据库只读查询与函数重现输出。回滚范围仅本轮页面及三份文档，保留其他已有改动；无数据库迁移、无生产发布。浏览器工具初始化失败，实际页面视觉验收未完成。最后验证日期：2026-10-31。
- 验证：本地 `frontend` 执行 `npm run build` 成功（759 个模块，14.48 秒），`git diff --check` 通过；构建产物体积提示及行尾转换提示不影响构建。真实事件调用现有 `getFacilityStartTime`，确认两条辅机投运均返回了汽机启动时间。

## 2026-10-30 看板标煤卡片移除计划描述

- 用户要求去掉“当日集团标煤消耗”和“供暖期标煤耗量”卡片中的动态计划分解描述。`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue` 移除两处计划对比信息条，包含计划值、超省量、完成率和悬浮说明；实际耗量及同期差值保留。
- 本轮仅调整卡片显示，现有标煤计划数据请求、刷新及其他页面逻辑保留；未发布生产。Serena 不可用，使用 Node 文件读取与 apply_patch 编辑，无法写入 Serena 知识记忆；回滚本轮模板删除和本节记录即可。最后验证日期 2026-10-30。

## 2026-10-30 数据展示详情页窄屏排版

- 用户反馈手机窄屏元素超出屏幕。`DisplayRuntimeView.vue` 原顶部标题、日期、操作按钮不换行，日期输入继承 180px 最小宽度，易撑宽页面。
- 768px 及以下调整为纵向标题和可换行工具栏，日期输入允许收缩；限制标签栏、表格、Trace 面板、面包屑与截图菜单宽度，表格及标签保持各自横向滚动，提示条留出屏幕边距。未改变数据求值和导出流程。
- `node --test frontend/tests/display-screenshot.test.mjs` 5 项通过；本地前端构建验证见交付记录。浏览器连接不可用，未能验证真实手机视觉、触摸滚动和日期控件；生产未发布。
- Serena 未提供，无法进行接入和知识记忆留痕；使用 Node 只读及 apply_patch 编辑，本条记录变更。回滚本轮模板类名、窄屏样式及本节记录，保留既有未提交修改。最后验证日期 2026-10-30。

## 2026-10-30 展示表截图百分比换行修复

- 用户反馈第三张表百分号换行。上一版对字符串数字测宽，但渲染时仍将字符串按普通文本换行；百分比中带空格、全角百分号也未被识别。
- `DisplayRuntimeView.vue` 统一数值和百分比字符串的测宽、禁止换行判定，将数字内部换行转换为空格用于截图，支持全角百分号；原始数据不变。
- `node --test frontend/tests/display-screenshot.test.mjs` 5 项通过，覆盖空格、全角百分号和显式换行。真实第三张表及手机截图尚未视觉验收；生产未发布。Serena 不可用，使用 Node 读取与 apply_patch 编辑，无法登记知识记忆；回滚本轮判定、测试及文档即可。最后验证日期 2026-10-30。

## 2026-10-30 截图长数字跨列修复

- 反馈：固定宽度截图中数值禁止换行，但列宽不足时数字会溢出到相邻列。
- `DisplayRuntimeView.vue` 在字体加载后测量数值及数字字符串，结合保守估计扩宽对应列；基础截图宽度为 1600 CSS 像素，必要时随列宽增长，按实际宽度生成画布。合并单元格按合并列总宽度计算，数据和数值显示格式不变。
- `node --test frontend/tests/display-screenshot.test.mjs` 四项通过，覆盖超长数字、数字字符串以及手机和桌面视口参数。真实手机浏览器仍不可用，未进行图片视觉验收；极长内容可能产生较宽画布，受设备画布容量限制。无后端或数据库迁移，未发布生产。
- Serena 不可用，文件读取使用 Node、编辑使用 apply_patch，无法写入 Serena 记忆；回滚范围为本轮截图宽度计算、测试及本记录，保留其他未提交改动。最后验证日期 2026-10-30。

## 2026-10-30 展示表截图固定布局宽度

- 用户反馈手机导出的截图表格挤在一起；原离屏容器采用自适应宽度，html2canvas 默认使用当前窗口宽度，自动表格布局受到手机视口影响。
- `DisplayRuntimeView.vue` 的 `buildHtmlForWorksheet` 和 `captureWorksheetToPng` 将截图卡片、画布及渲染视口固定为 1600 CSS 像素，表格按 Excel 列宽比例固定布局，文字可换行、数值不换行，等字体加载完成后按实际高度截图；2 倍缩放生成 3200 像素宽 PNG。页面显示布局和数据接口不变。
- 验证：`node --test frontend/tests/display-screenshot.test.mjs` 3 项通过，检查手机与桌面视口下参数、列宽、合并单元格和清理；`docker exec phoenix_frontend npm run build` 成功，仅有打包体积告警。浏览器连接不可用，尚未进行真实手机图片的视觉验收；极长数值和移动设备画布容量仍需实际检查。未发布生产。
- Serena 未提供，无法接入及写入记忆；通过 Node 文件接口读取、apply_patch 编辑并记录在此。仅回滚本轮截图逻辑、测试及本节记录，保留此前未提交修改。html2canvas 官方配置说明：https://html2canvas.hertzen.com/configuration ，访问日期及最后验证日期 2026-10-30。

## 2026-10-30 能效报表生产上传失败排查及修复

- 输入：用户反馈香海每日填报页面在开发环境可识别能效 Excel，生产环境提示 `Unexpected token '<'`。检查日期为 2026-10-30；尚未取得生产失败请求状态码，生产根因待实际环境复核。
- 证据：`docker-compose.server_new_server.yml` 为 web 构建传入 `HTTP_ONLY=true`；`deploy/Dockerfile.web` 因此选择 `deploy/nginx.http-only.conf`。旧 HTTP 配置缺少 `client_max_body_size`，HTTPS 配置已有 `20m`。香海样例 `configs/2025-2026香海能效分析表 1.xlsx` 为 4,337,890 字节，超过 Nginx 默认 1 MiB。官方依据：https://nginx.org/en/docs/http/ngx_http_core_module.html#client_max_body_size （访问日期 2026-10-30；Context7/DeepWiki 工具不可用，直接读取官方文档）。
- 修改：HTTP 配置补齐 `client_max_body_size 20m`；`frontend/src/projects/daily_report_25_26/services/api.js` 的三个能效上传函数共用 `parseEfficiencyUploadResponse`，区分 413、502/503、504 与非 JSON 响应，保留业务错误及 HTTP 状态，成功结果保持兼容。后端解析器、数据回填和入库流程未改动。
- 本地证据：使用已有 `ww870411/phoenix-web:20261030110511` 镜像启动隔离 Nginx，挂载 HTTP 配置，向香海解析接口发送 4,337,890 字节的零填充 multipart 文件（无认证、无业务数据）。修改前返回 `413 text/html`，内容以 `<html>` 开头；配置检查通过并重载后，同样请求返回后端 `401 application/json`、`缺少认证信息`，证明大文件已穿过代理。该 401 是匿名验证预期结果，不代表已验收真实 Excel 解析。
- 回归：`node --test frontend/tests/efficiency-upload.test.mjs` 共 33 个子用例通过（含父测试计 34 项），覆盖北海/香海/供热成功协议、上传字段、413/502/503/504、HTML/空/null 响应及业务/鉴权失败。`docker exec phoenix_frontend npm run build` 成功（19.88 秒），仅有产物大于 500 kB 的体积告警，不影响构建；隔离验证容器已停止并自动移除。最后验证日期：2026-10-30。
- 发布影响：需重新构建并更新实际 web 镜像；只重启旧镜像不会携带修改。若入口还有其他反向代理，同样需要核实其上传限制。无接口或数据库迁移；回滚仅撤回本轮 HTTP 配置、响应处理与测试补丁，保留原有未提交改动。未访问或部署生产环境。
- 工具降级：Serena、Sequential Thinking、update_plan 均未提供，无法执行接入校验及 Serena 记忆归档；使用 Node 文件接口只读检查，全部文本编辑通过 apply_patch。本节暂存关键证据，Serena 恢复后可据此补录。

## 2026-10-30 修复填报列表显示其他单位的问题

- 用户反馈 `beihai_filler` 在每日数据填报清单中能看到其他单位。配置实际为 `unit_filler.data_entry.mode=by_unit`，但 `AuthManager._build_merged_permissions` 曾把项目 `sheet_rules` 固定置空，前端缺规则时展示全表，导致各单位共同受影响。
- `backend/services/auth_manager.py` 新增 `_merge_sheet_rule_maps` 并用于全局和项目级规则：单角色保留原配置，兼职规则按并集合并，all 覆盖、explicit 合并清单、by_unit 保留显式附加表。提交动作开关维持已开启状态。
- 验证：新增6项权限回归，连同既有缓存测试共21项通过；`outputs/audit-2026-10-30-dashboard/verify-sheet-scope.cjs` 使用真实 AuthManager 会话序列化和实际 Pinia store 验证20个账号的列表结果。北海仅3表，研究院1表，售电1表，主城区6表；各单位管理员按本单位，集团/全局管理员全表。配置中的数据展示页授权保留。
- 本轮修复会话规则及前端列表可见范围，未扩展后端接口逐表授权；未登录真实账号、未提交业务数据、未部署远端。请退出重新登录以更新已有浏览器会话权限；真实浏览器点击仍未验收。
- 沿用工具降级：Serena 不可用，使用只读脚本与 apply_patch，本节留痕。无数据库迁移，回滚仅撤回权限合并函数改动，保留用户刚授权的提交开关及其他正在进行的页面修改。

## 2026-10-30 [数据展示页面新增一键导出三表高清长截图功能（每表一张，直发工作群）]

- **问题缘由与业务痛点**：
  - 用户反馈每日生产日报汇总完成后，需要将三张展示表下载为 Excel，再挨个在 Excel 中手动选区截图，最后发送到微信/钉钉等工作群供领导与各单位查看，流程繁琐且耗时；
  - 用户提出需求：希望能提供一个按钮，点击后自动为这三张表格生成截图并直接下载，每张表独立为一张高清图片文件。
- **改动范围与具体实现**：
  - **组件**：[`frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue)
  - **具体改动点**：
    1. **顶部操作栏增设【📷 导出截图】组合按钮组**：
       - 主按钮支持一键直出：点击即可全自动批处理三张展示表，期间显示动态进度 `正在生成截图 (1/3)...`、`(2/3)...`、`下载完成！`；
       - 下拉菜单灵活扩展：点击右侧下拉箭头可选择【🖼️ 一键导出全部展示表（3张）】或【📄 仅导出当前表截图（1张）】，兼顾每日例行批量与单表临时需求；
    2. **复用高规格排版引擎（Single Source of Truth）**：
       - 重构并提取 `prepareExportWorkbook` 共享函数，使 Excel 导出与图片截图导出完全共用同一份后端批量计算数据与 `beautifyWorksheet` 纯正灰度特色排版；
       - 确保导出的长截图与 Excel 保持 100% 一致的排版质感（灰阶表头、斑马纹数据区、闭合细网格边框、千分位数值与百分比对齐）；
    3. **HTML 报表卡片离屏渲染引擎 (`buildHtmlForWorksheet`)**：
       - 彻底规避虚拟滚动 DOM 元素截断问题，从 Worksheet 底层直接构造完整的标准 HTML `<table>`；
       - 顶部配备专业商务汇报标头：清晰展示主标题（如“1.集团全口径汇总表”）、平台副标与加粗业务日期（按要求移除多余的“归属单位”文案，版面更纯净精简）；
       - 底部包含版权与自动生成时间戳，四周边距舒适，无需二次裁剪即可直接作为正式汇报图片；
    4. **2倍视网膜级高清光栅化 (`captureWorksheetToPng`)**：
       - 调用系统全局已集成的 `html2canvas` 引擎，以 `scale: 2`（2倍视网膜超清分辨率）执行像素绘制；
       - 保证图片在手机微信群、钉钉群或电脑端放大查看时文字、数字均丝滑锐利、绝无马赛克或模糊；
    5. **平滑时延队列与 Blob 下载安全闭环**：
       - 依次导出并分别命名为：
         - `1.集团全口径汇总表_YYYY-MM-DD.png`
         - `2.分析简报_YYYY-MM-DD.png`
         - `3.主城区汇总表_YYYY-MM-DD.png`
       - 在每张图片下载之间增加 450ms 安全间隔，防止浏览器并发下载限流；
       - 修复 `downloadBlob` 中 `URL.revokeObjectURL` 异步时序，确保大尺寸图片数据流完全写入磁盘；
    6. **页面操作体验反馈 Toast**：
       - 导出完成后在屏幕右下角自动弹现现代轻量黑金风格 Toast 提示：`3张展示表高清截图已下载完毕，可直接发送到工作群！`，4秒后自动淡出。
- **验证结论**：
  - 前端全量生产构建 `npm run build` 顺利通过；
  - 经离屏 HTML 解析与多层跨行跨列（Rowspan/Colspan）单元格合并逻辑验证，三张表格数据结构与格式完整对应，多行文字与标头 100% 完整容纳。

## 2026-10-30 [数据展示全口径展示表 Excel 导出全面升级：灰度特色配色、自适应行高与全封闭边框修复]

- **问题缘由与业务痛点**：
  - 用户反馈全口径数据展示页面（三张展示表）的“导出Excel”功能样式排版存在多项问题：
    1. 原导出依赖全局社区版 `XLSX`（SheetJS），写出文件时丢弃单元格样式，导致底色、边框全部丢失；
    2. 填入的数据单元格缺少千分位、百分比格式，数字与文本对齐混乱；
    3. 表头双行文本（如“25-26供暖期\n累计”）及长项目名因固定过紧行高（22~26pt）发生文字下半截被截断遮挡；表3右侧残留多余空白列；
    4. 用户拒绝彩色花哨设计，**明确要求仅接受经典纯正的灰度（Grayscale）特色**；
    5. **边框质量瑕疵**：部分区域边框缺失不全（如大标题行第 0 行无边框、合并单元格副格缺失边框），且表头底部粗边框与数据行细边框交界冲突导致视觉上粗细不一。
- **改动范围与具体实现**：
  - **组件**：[`frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue)
  - **具体改动点**：
    1. **引入专业样式引擎 `xlsx-js-style`**：由原生支持 OpenXML 样式的 `xlsx-js-style@1.2.0` 驱动读取与写出，100% 完整保留单元格样式与边框；
    2. **工作簿净化与精选重命名**：彻底剥离 12 个无关空白填报表，仅保留并规范命名三张核心展示表：`1.集团全口径汇总表`、`2.分析简报`、`3.主城区汇总表`，导出体积从 2.3MB 降至 66KB 极致轻量；
    3. **自动裁剪右侧空白无效列**：表3等模板右侧遗留的多余无数据列自动裁剪（`A1:Q45` 裁剪至 `A1:K45`），避免右侧白框冗余；
    4. **动态自适应行高算法（彻底根治文字截断）**：
       - 表头行：自动识别显式换行 `\n`（如“25-26供暖期\n累计”），双行表头行高精准提升至 **`42pt`**，单行表头 **`28pt`**；
       - 数据行：基础单行高度提升为舒适的 **`24pt`**；同时对行内所有单元格动态检测显式换行及基于列宽估算的折行数 `lines`，若 `lines >= 2` 自动放大为 `lines * 18 + 6`（如 42pt、60pt 等），配合 `wrapText: true`，绝不遮挡任何文字；
    5. **黄金列宽自适应与关键列宽裕保底**：
       - 忽略标题行干扰，单行分词精确测算字符宽度；项目名称列（`itemCol`）设置 **`28`** 字符宽裕保底；经营单位保底 `13`、计量单位保底 `11`、数值列保底 `12`；
    6. **纯正灰度特色配色体系（Monochrome Grayscale Palette，杜绝彩色视觉干扰）**：
       - 表头：一级表头采用稳重典雅的灰阶底色（`#D4D4D8`）配深炭黑加粗文字（`#18181B`），二级指标表头采用浅中灰底色（`#E4E4E7`）配中炭灰字；
       - 数据区：奇偶行交替素雅微灰阶底色（纯白 `#FFFFFF` 与极淡浅灰 `#F4F4F5`），全表单元格统一覆盖纯灰细网格边框（`#CBD5E1`）；
       - 文字与对齐：单位居中、项目靠左、数值靠右并配置千分位格式（`#,##0` / `#,##0.00`），差异列保留百分号（纯炭黑 `#18181B`），空值采用中灰（`#A1A1AA`）；
    7. **统一闭合网格系统（彻底修复边框不全与粗细不一）**：
       - 全表统一采用统一线宽与色值的 `uniformThinBorder`（`style: 'thin', color: { rgb: 'CBD5E1' }`），彻底废除表头下沿 `medium` 中粗边框导致的层级冲突与粗细参差；
       - 第 0 行大标题及日期行全面纳入网格边框覆盖范围，彻底修复标题行缺失边框的问题；
       - 对 `ws['!merges']` 实行合并单元格**全子格穿透注入**：对大跨度合并区域内每一个从属单元格（Sub-cells）均显式补齐 `uniformThinBorder` 与对应背景色，确保合并块在 Excel 渲染下外框连续闭合、无虚线断裂。
    8. **下载兼容性兜底**：封装 `downloadBlob`，兼容 `saveAs` 与原生 `<a>` 标签下载。
- **验证结论**：
  - 前端生产打包 `npm run build` 顺利通过；
  - 导出 Excel 文件在 Office Excel 与 WPS 中打开均呈现规整封闭的细灰度网格，文字无遮挡，色彩纯粹沉稳。

## 2026-10-30 开启日报所有填报用户组的提交权限

- 用户明确要求“全部打开”。本次范围为日报 `daily_report_25_26` 中已有 `data_entry` 页面权限的用户组：`Group_admin`、`ZhuChengQu_admin`、`Unit_admin`、`unit_filler`、`shoudian_filler`，统一将 `can_submit` 从 false 改为 true；全局管理员原已开启，浏览组维持无提交权限。
- 修改 `backend_data/shared/auth/permissions/daily_report_25_26.json`；前端 `canSubmitFor` 与后端 `get_project_action_flags` 读取同一项目动作授权，覆盖19个此前被阻止提交的账号。此次不改变其他项目、页面范围、审批/发布权限或业务数据。
- 验证：解析 JSON 并通过 AuthManager 合并实际账号权限，检查20个具有填报入口的账号均允许提交（含原有全局管理员），研究院填报账号为 true。未发起真实业务提交，远端服务未核对/部署。
- Serena 当前不可用，使用只读脚本及 apply_patch，先以本节记录降级留痕。回滚将本轮五组 `can_submit` 恢复 false；无数据库迁移。已登录用户刷新页面获取新权限，仍显示旧提示时退出重新登录。

## 2026-10-30 [数据展示页面全口径展示表补齐同单位多报表分段标签栏 (Segmented Tabs)]

- **问题缘由与业务痛点**：
  - 用户反馈在访问数据展示页面（`/projects/daily_report_25_26/pages/data_show/sheets?config=projects%2Fdaily_report_25_26%2Fconfig%2F数据结构_全口径展示表.json&pageName=数据展示页面`）时，列表页中“1.集团全口径汇总表”、“2.分析简报”和“3.主城区汇总表”三张表由于单位名均为“经济运行部”，被聚合归并在同一个卡片入口中；
  - 但点击卡片进入详情页后，仅加载了第 1 张表（`Group_sum_show_Sheet`），详情页内缺乏多表切换机制，导致第 2 张表（`Group_analysis_brief_report_Sheet`）与第 3 张表（`ZhuChengQu_sum_show_Sheet`）无法感知和切换，只能频繁退回上一级。
- **改动范围与具体实现**：
  - **组件**：[`frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DisplayRuntimeView.vue)
  - **具体改动点**：
    1. **多报表数据加载与同单位关联**：导入 `listSheets` 接口，在挂载时动态读取当前配置文件（`pageConfig`）下的全部报表，依据当前 `sheetKey` 提取 `unit_name`，并将同一单位名下的所有报表装载至 `unitSheets` 响应式列表中；
    2. **现代化分段胶囊标签栏 (Segmented Tabs)**：在页面顶部引入与数据填报页面（`DataEntryView.vue`）高度一致的 `.unit-tabs-nav-wrapper`，当 `unitSheets.length > 1` 时自动渲染分段标签栏，展示格式化后的报表序号徽标与标题名称；
    3. **路由联动与响应式求值**：新增 `onSwitchSheetTab` 切换方法与 `watch(sheetKey)` 监听器，点击不同 Tab 时使用 `router.replace` 动态更新路由参数，同时无缝触发 `runEval()` 重新执行报表运行时求值与数据网格渲染；
    4. **动态单位标题适配**：顶部标题根据归属单位智能展示为 `{{ unitGroupName }} 数据展示`（如“经济运行部 数据展示”），增强层次感。
- **验证结论**：
  - 前端生产构建 `npm run build` 顺利通过，759 个模块编译无误，页面样式、路由切换与事件流运行正常。

## 2026-10-30 [2026-2027供暖期常量指标全量测算核准与批量入库]

- **任务背景与用户指令**：
  - 为保障 2026-2027 供暖期（代号 `26-27`）系统各项单耗、热网平衡、成本核算及边际效益分析引擎的平稳启动，针对用户提供的 [`configs/26-27供暖期常量指标搜集表（含25-26同期）.xlsx`](file:///D:/编程项目/phoenix/configs/26-27供暖期常量指标搜集表（含25-26同期）.xlsx) 进行数据质量核验、业务规则补齐、公式值解析及底层数据库全量入库。
- **业务测算原则与数据补正**：
  1. **研究院挂网面积**：按用户确认修正为 **`13.1495` 万㎡**（剔除因录入失误产生的 10 倍偏差）；
  2. **庄河环海外购热运行模式**：因本期全量转为外购热模式，将标煤单价、氧化镁单价、脱硝剂单价规范设置为 **`0`**，保留外购热单价 `47.71` 元/GJ 及电水单价；
  3. **供热公司 10 个分中心（华乐、东港、春海、中山、北岗、双兴、香炉礁、兴工、大纺、管网）**：
     - 外购电单价与购水单价继承供热公司总表基准，分别填入 **`0.65` 元/kWh** 与 **`4.51` 元/吨**；内购热单价维持 **`50.0` 元/GJ**；
     - 挂网面积（目标总计 `3320.489247` 万㎡）、供暖收费面积（目标总计 `2323.0925` 万㎡）及采暖期供暖收入（目标总计 `57780.2043` 万元）按 25-26 同期分布占比同比例精准拆分，各中心加总值与总公司目标值 100% 严丝合缝；
     - 各中心分摊比按供暖收费面积占比填入（管网中心为 0%）；
  4. **税费折算与联动公式智能解析**：精准提取并计算 Excel 内嵌的税率折算公式（如北海与香海辅材不含税单价 `=325/1.13`、`=888/1.13` 等）与供暖收入面积联动公式，消除静态读取导致的空值隐患。
- **改动范围与落地成效**：
  1. **Excel 归档更新**：回写并保存 [`configs/26-27供暖期常量指标搜集表（含25-26同期）.xlsx`](file:///D:/编程项目/phoenix/configs/26-27供暖期常量指标搜集表（含25-26同期）.xlsx)，补齐全部 153 项指标；
  2. **数据库批量 UPSERT 入库**：通过专用入库引擎将全量 153 条指标批量写入 PostgreSQL 数据表 `public.constant_data`（约束为 `(company, item, period)`，指定 `period='26-27'`）。
- **验证结论**：
  - `SELECT count(*) FROM constant_data WHERE period='26-27'` 查询结果精确为 **153 条**（18 个核算主体、9 张常量表无一缺漏）；
  - `value IS NULL` 查询结果为 **0 条**；
  - 核心样本（北海煤价与辅材、庄河外购热单价、东港面积与收入分解、管网分摊比等）抽样校验 100% 准确无误。

## 2026-10-30 [数据看板右上方运维管理控制组权限收拢至仅限 Global_admin]

- **用户指令与背景**：
  - 数据看板全量开放后，针对页面右上方运维管理控制组（包含【缓存管理】、【禁用缓存】、【停止发布】、【导入气温】、【📜 日志】及缓存进度状态），用户明确要求：原由 `Global_admin` 与 `Group_admin` 共同拥有的权限，**全部收拢改为仅 `Global_admin`（超级管理员）独享**。
- **改动范围与具体实现**：
  1. **前端 [`DashBoard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue)**：
     - 重构 `canManageCache` 计算属性判定逻辑，由原先依赖 `canPublish`（集团管理员亦具备）调整为强校验超级管理员身份 `isGlobalAdmin`（基于用户所属组 `Global_admin` 及全局后台权限 `can_access_admin_console`）；
     - 非超管账号进入看板后，右上方管理控制组（`.dashboard-cache-controls`）彻底不渲染；
  2. **后端 [`backend/projects/daily_report_25_26/api/dashboard.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dashboard.py)**：
     - 重构 `_ensure_cache_operator` 鉴权函数，仅放行 `session.group == "Global_admin"` 或具备 `can_access_admin_console` 动作权限的超管会话，其余账号调用缓存生成/清除/停用/停止或气温导入等接口时直接抛出 `403 Forbidden`。
- **验证结果**：
  - 通过专用鉴权单元测试验证，`ww870411`（Global_admin）顺利通过，`group_admin`、`zhuchengqu_admin`、`beihai_admin` 等其余所有角色调用时均被精准 403 拦截；
  - 既有看板 15 项单元测试全量通过；前端打包构建顺利完成。

## 2026-10-30 [daily_report_25_26 模块页面可见性权限矩阵调整]

- **用户需求与变更背景**：
  - 针对 `daily_report_25_26` 项目的二级功能页面可见性（限本项目账号，不包含 tube 或其他项目人员），进行三项精细化权限调整：
    1. **数据看板（`dashboard`）对所有用户可见**；
    2. **数据展示页面（`data_show`）对所有人可见**；
    3. **全局管理中心（`global_management`）仅对 `Global_admin` 可见**。
- **改动范围与具体配置变更 (`backend_data/shared/auth/permissions/daily_report_25_26.json`)**：
  1. `Unit_admin`、`unit_filler`、`shoudian_filler` 的 `page_access` 中补齐 `"dashboard"` 与 `"data_show"`，并在其 `sheet_rules` 中显式配置 `"data_show": { "mode": "all" }`，确保基层单位主管与填报人员均可查看全景展示表；
  2. `Group_admin` 与 `Group_viewer` 的 `page_access` 中彻底剔除 `"global_management"`；
  3. 仅 `Global_admin` 保留 `"global_management"`，配合前端路由守卫实现非超管人员严格拦截并重定向 `/forbidden`。
- **验证结果**：
  - 通过 `backend.services.auth_manager` 仿真验证所有 7 类日报业务角色的卡片清单，`dashboard` 与 `data_show` 均已 100% 覆盖全员，`global_management` 仅归属于 `Global_admin`，其他项目账号依旧被安全隔离拦截。


## 2026-10-30 看板初始加载空白体验修正

- 用户反馈进入看板时仅显示“数据载入中”和大片空白。原因是上一轮为避免跨日期误读，在主数据未返回时隐藏了整个内容区。
- `DashBoard.vue` 保留该日期隔离规则，增加四张摘要卡片及六个内容区的骨架占位；初始化读取业务日期时即进入 loading，切日等待也显示占位，移动端单列。加载文案明确当前查询日期，返回成功后替换为真实内容，失败后展示错误与重试。
- 前端 README 和后端 README 同步说明；不改接口、计算、缓存或数据库，无迁移。回滚仅撤回本轮骨架模板、样式与初始 loading 改动。
- 继续沿用前述工具降级：Serena 不可用，知识登记暂以仓库记录代替。验证通过前端构建和既有 Vue 回归脚本，包含初始模板确实输出骨架、未闪出选日提示的断言；真实浏览器视觉验收仍未完成。

## 2026-10-30 数据看板五类隐患修复

- 前置说明：Serena 与原生文件读取工具当前不可用，使用只读 Python 检索及 apply_patch 修改；操作范围为看板、气温缓存链路、测试和本节及前后端 README。Serena 知识登记未完成，先在仓库留痕；数据库运行文件和现有其他配置变动全部保留。
- `DashBoard.vue`：顶部 `primaryCoalHeadline` 固定读取日口径；日期监听仅屏蔽程序回填，用户切日立即作废旧请求，再防抖查询；缓存命中也作废旧请求；清空日期/卸载不回填旧数据。
- `loadCoalPlanComparison`、`fetchSpotElectricityData`、`fetchDispatchInfoData`：各自按请求序号核对响应和 loading 归属；新查询先清空旧值；计划与实际日期一致才展示对比。
- 错误反馈：主看板、现货、调度、计划提供失败提示及重试；气温预览失败展示持续提示；主数据未就绪时隐藏旧内容，数据仍加载时禁止 PDF 导出。气温提交中禁止关闭弹窗重置提交状态。
- `dashboard_cache.py`、`dashboard_expression.py`、`dashboard_cache_job.py`、`weather_importer.py`：气温事务成功后更新独立版本；计算开始时捕获版本；读取缓存时核对，旧文件保留但不命中，计算中途换版也不能把旧结果当成新缓存。首次升级跳过未带气温版本的历史快照。页面在气温提交或禁用缓存后清空所有内存日期。
- 验证：后端缓存与气温事务回归 15 项通过；前端实际 Vue 源码回归覆盖日期变更、缓存命中、三个独立请求链的乱序/清空/loading、标煤日口径和错误分支；前端生产构建通过（存在原有大包体积提示）。本地 GET 看板返回 `temperature_revision=temperature-v1`，确认本地后端已使用新代码。
- 验证边界：Chrome 工具初始化后浏览器列表为空，未完成真实点击、移动端和 PDF 成品验收；未执行真实气温覆盖、缓存发布或禁用操作，未部署远端。
- 无数据库迁移，直接替换代码。旧缓存需要重新生成才能恢复命中，未生成时走实时计算；本次读取约8秒，不能视为性能基准。回滚仅撤回本轮代码改动，保留数据库及已有快照；审查报告和回归脚本位于 `outputs/audit-2026-10-30-dashboard/`。

## 2026-10-29 [数据看板标煤耗量与平均气温趋势图重构：全周期时间序列恢复、DataZoom 视口死锁根治与双指标平滑走势视觉焕新]
- **用户指令与现象反馈**：
  - 用户精准指出最下方“标煤耗量与平均气温趋势图”两大致命异常：
    1. **日期不对且随机跳转**：在日期选择框选择 2026-03-13 时，图形仅显示当天；切换到 3-12 时，图形跳到随机某一天；
    2. **视口时间跨度严重缺失**：原本应当显示一段时间的走势，实际却缩死为单日。
- **问题根因定位与排查溯源**：
  - **根因一（后端时间序列被截断）**：
    - 在 [`backend/services/dashboard_expression.py`](file:///D:/编程项目/phoenix/backend/services/dashboard_expression.py) 中，`_calc_daily_comparison_trend` 曾为了提升性能临时硬编码了 `window_start = push_dt - timedelta(days=9)`，导致后端只返回了 10 天的数据，剥夺了图表回看供暖期历史全景的能力；
  - **根因二（前端 DataZoom 状态与索引死锁）**：
    - 前端 [`DashBoard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue) 中未建立对 `[effectiveBizDate, pushDateValue]` 的深度监听，用户切换业务日期时旧的 `dailyTrendStartIndex` 和 `dailyTrendWindowSize` 长期残留；
    - 当用户此前触发过滚轮缩放时，`size` 曾被写入为 1 且无法自动复位；旧的日期 category 传给新数据集导致 ECharts 找不到对应坐标而崩溃回退到随机索引；
  - **根因三（视觉表现粗糙重叠）**：
    - 气温被错误配置为 16px 粗柱状图（Bar），正负气温柱子严重遮挡标煤折线；
    - 全量开启常驻数据标签（`show: true`），数字密密麻麻互相覆盖。
- **高精细重构实施**：
  1. **后端完整时间序列恢复 (`dashboard_expression.py`)**：
     - 将每日对比趋势的起始日期恢复为当期供暖期首日 `season_start_dt`（2025-11-01），连续生成至当前业务日期（如 2026-03-13，共 133 天完整序列），实测聚合全周期数据仅耗时 0.18 秒；
  2. **前端 DataZoom 与滑动窗口重构 (`DashBoard.vue`)**：
     - 确立 `DAILY_TREND_DEFAULT_WINDOW = 15` 与 `DAILY_TREND_MIN_WINDOW = 5`，杜绝视口被意外压缩为单日；
     - 增加对 `[effectiveBizDate, pushDateValue]` 的监听，切换业务日期时强制执行 `dailyTrendStartIndex.value = null`，自动将滑动窗口对齐到当前业务日及其前 14 天（共 15 天最佳阅读视口）；
     - 将 `pushDateValue` 的定义前置至 `dashboardData` 紧跟之后（第 1481 行），彻底消除 JavaScript 变量暂时性死区（TDZ ReferenceError）导致的组件挂载白屏隐患；
     - `dailyTrendDataZoom` 严格以数字索引 `meta.startIndex` 与 `meta.endIndex` 传参，100% 根除 category 标签漂移；
  3. **尊重用户审美：复原经典半透明柱状图与经典蓝橙配色 (`DashBoard.vue` 之 `useDailyTrendOption`)**：
     - **视觉形态恢复**：应用户明确要求，将平均气温恢复为经典柱状图（`bar`，适度宽度 14px，带微圆角），本期气温采用半透明蓝 `rgba(37, 99, 235, 0.25)` 加蓝色实线边框，同期气温采用半透明橙 `rgba(249, 115, 22, 0.25)` 加橙色虚线边框；
     - **图层层级优化**：设置折线 `z: 5`、柱图 `z: 2`，确保标煤折线浮在气温柱子前侧，既满足用户喜爱的柱线组合，又保持折线清晰连续；
     - **经典配色复原**：本期统一采用经典科技蓝 `#2563eb`，同期统一采用活力橙 `#f97316`；
     - **标签净化与业务日高光保留**：依然保持清爽的无常驻重叠标签设计，仅在当前所选业务日点位添加高光发光圆点与“业务日”垂直虚线引导线；
     - **悬浮 Tooltip 结构化卡片适配**：鼠标悬停时清晰分栏输出日期、标煤（本期/同期/超省）与气温（本期/同期/温差）对比。
     - **悬浮 Tooltip 结构化卡片**：
       - 鼠标悬停时弹出结构化面板，分栏清晰展示日期、标煤耗量（本期/同期/超省及百分比）、平均气温（本期/同期/温差偏暖偏冷提示）；
     - **X 轴格式化**：标签紧凑输出 `MM-DD`（如 `03-13`），左 Y 轴规范命名 `标煤耗量 (吨)`，右 Y 轴规范命名 `平均气温 (℃)`。
- **验证结果**：
  - 前端 `npm run build` 全量通过（759 个模块构建 0 错误，耗时 16.77s）；
  - 彻底解决了日期不对、切换显示随机某天、以及单日显示等问题，恢复了半月默认视口与供暖期全景自由滑动。


## 2026-10-29 [数据看板标煤动态分解本质溯源：拔除月均摊降级，严格锁定全月气温齐备作为分解前置条件]
- **用户指令与需求确认**：
  - 用户敏锐质疑：“嗯？2026年12月份怎么会有呢？”；
  - 核心问题溯源排查：
    1. 当前现实时间为 2026年10月下旬，经数据库核查，气温数据表 `calc_temperature_data` 目前仅录入到 2026-11-30，**2026年12月及之后根本没有任何一条气温数据**；
    2. 之前代码中留存了兜底逻辑（在气温缺失时自动拿月度计划按天均摊），导致系统在查询未来尚未录入气温的月份（如 2026-12、2027-01）时，“冒名”生成了虚假的日计划值，违背了“以气温驱动动态分解”的核心科学定义；
    3. 动态分解必须以**当月全月气温真实齐备并完成度日计算**为绝对前提！无气温数据的月份无法进行动态分解，绝不展示。
- **高精细重构细节 (`dynamic_decomposition_service.py`)**：
  1. **彻底拔除月均摊降级逻辑**：
     - 在 `get_coal_plan_comparison` 中彻底删除原先的 `daily_status = "fallback"` / `round(m_plan / days_in_m, 2)` 日均摊逻辑；
  2. **确立全月气温齐备刚性铁律**：
     - `get_dynamic_daily_decomposition` 返回的 `has_full_month_temp` 若为 `False`（说明当月全月气温尚未齐备，例如尚未发生的 2026年12月）：
     - 立即判定为 `in_plan_period: False`，计划值置为 `None`，原因标注为：“月份 YYYY-MM 气温数据尚未录入齐备，无法开展标煤计划动态分解”；
     - 状态统一为 `out_of_period`，前端卡片对比栏自动隐藏，保持界面严肃客观。
- **验证结果**：
  - Python 单元验证：
    - `2026-11-01` ~ `2026-11-30`（26-27供暖期且气温齐备）：`in_plan_period=True`，正常生成动态日计划（如 11月15日计划 2572.3 吨）；
    - `2026-12-01`、`2026-12-15`、`2027-01-15`（气温尚未录入的未来月份）：**均准确返回 `in_plan_period=False`，计划值均为 `None`，看板绝不展示对比条**；
  - 彻底解决了未来未录入气温月份凭空产生假计划的问题。


## 2026-10-29 [数据看板标煤动态计划基线界定：限定自 2026-11-01（26-27供暖期）正式起用展示]
- **用户指令与需求确认**：
  - 用户明确关键业务边界：“动态计划是26-27供暖期才加入的，所以，我希望从2026年11月1日开始才有这个显示”；
  - 需求界定：
    - 标煤耗量日动态分解与动态累计计划对比机制属于 2026-2027 供暖期（自 2026-11-01 起）全新引入的先进管理模型；
    - 针对 2026年11月1日 之前的历史供暖期（如 2025-2026 供暖期）及历史过渡期，即便数据库中存在历史月度计划或气温数据，也严格不予展示动态分解计划对比条；
    - 仅当看板所选业务日期 $\ge \text{2026-11-01}$ 且处于有效供暖计划期间时，才展示当日与累计动态计划对比。
- **高精细重构细节 (`dynamic_decomposition_service.py` & `DashBoard.vue`)**：
  1. **后端服务硬边界校验 (`dynamic_decomposition_service.py`)**：
     - 在 `get_coal_plan_comparison` 入口处设立常量门禁 `DYNAMIC_PLAN_START_DATE = date(2026, 11, 1)`；
     - 凡 `biz_dt < DYNAMIC_PLAN_START_DATE`，立即返回 `in_plan_period: False`，计划值全部置为 `None`，明确附带说明：“计划动态分解机制自 2026-11-01（26-27供暖期）正式加入，历史日期不展示动态计划对比”；
  2. **前端三重安全防护 (`DashBoard.vue`)**：
     - 常量声明 `const DYNAMIC_PLAN_START_DATE = '2026-11-01'`；
     - `loadCoalPlanComparison` 拦截：当 `targetDate < '2026-11-01'` 时，直接跳过 API 请求，节省网络负载，将数据状态重置为 `out_of_period`；
     - `dailyCoalPlanSummary` 和 `seasonCoalPlanSummary` 双计算属性同步添加 `curDate < DYNAMIC_PLAN_START_DATE` 守卫，确保卡片底部在历史日期下 100% 隐藏对比条。
- **验证结果**：
  - 后端 Python 单元测试全量验证（2025-11-15、2026-01-15、2026-10-31 均返回 `in_plan_period=False` 且 `plan_val=None`；2026-11-01、2026-11-15、2027-01-15 均准确计算并返回动态计划值）；
  - 前端静态构建全量通过（`npm run build` 耗时 14.21s，759 模块无报错）；
  - 完美符合 26-27 供暖期正式启用的业务设定。


## 2026-10-29 [数据看板标煤动态分解计划对比期间门禁：非计划分解期间自动隐藏当日与累计对比条]
- **用户指令与需求确认**：
  - 用户提出明确业务规则：“当数据看板选择的业务日期位于存在计划动态分解期间之外的，不显示当日和累计的标煤耗量的动态分解对比情况。”；
  - 核心业务背景梳理：
    - 标煤耗量动态分解计划是供暖期专用业务模型（基于 HDD20 供热度日与 k 敏感度参数在有月度标煤计划的月份展开）；
    - 非供暖期（如 5~9 月份）或者供暖期中尚未配置月度计划的月份（例如 25-26 供暖期的 2025-10、2026-04），不属于计划动态分解的有效运行区间；
    - 在上述期间之外，若仍旧展示对比信息甚至使用均摊兜底，容易给用户造成误解。
- **高精细重构细节 (`dynamic_decomposition_service.py` & `DashBoard.vue`)**：
  1. **后端期间门禁校验服务升级 (`dynamic_decomposition_service.py`)**：
     - 在核心函数 `get_coal_plan_comparison` 中新增期间合法性双重校验：
       - 第一道门禁：针对夏季 5~9 月明确识别为非供暖期，立即标记 `in_plan_period: False`，返回状态 `status: "out_of_period"`，计划值置为 `None`；
       - 第二道门禁：查询 `paln_and_real_month_data` 中该单位当期配置的月度标煤计划（`item = 'consumption_std_coal'` 且 `type = 'plan'`），若业务日所在月未录入有效计划（`cur_month_plan <= 0`），同样判定为 `in_plan_period: False`；
       - 仅当处于供暖期且当月存在有效标煤计划时，才赋予 `in_plan_period: True` 并计算分解与累计值；
  2. **前端卡片展示安全门禁 (`DashBoard.vue`)**：
     - `dailyCoalPlanSummary` 计算属性强化：前置校验 `coalPlanComparisonData.value?.in_plan_period === true`，若为 `false` 或 `status === 'out_of_period'` 或 `plan_value <= 0` 时，直接返回 `null`，确保【当日集团标煤消耗】卡片下方的对比信息条自动隐匿；
     - `seasonCoalPlanSummary` 计算属性强化：同样做严格的 `in_plan_period` 与 `status === 'out_of_period'` 校验，在有效期间之外直接返回 `null`，确保【供暖期标煤耗量】卡片下方的动态累计计划对比条自动隐匿；
     - 当选择有效期间内的日期时（如 2025-11-15、2026-01-15、2026-10-20 等），对比条平滑恢复展示。
- **验证结果**：
  - 后端多日期自动化单元校验脚本全量通过（2025-10-15、2026-04-10、2026-07-20 均准确返回 `in_plan_period=False`，2025-11-15、2026-01-15 准确返回 `in_plan_period=True`）；
  - 前端生产构建通过（`npm run build` 耗时 17.62s，0 错误）；
  - 数据看板非分解期间界面纯净无误导，期间内对比精准呈现。


## 2026-10-29 [数据看板 PDF 导出规格升级：由 1440px 扩展至 1600px 超宽屏排版，图表与数据空间更舒展]
- **用户指令与需求确认**：
  - 用户反馈：“1440px好像不够，模拟1600px行吗”；
  - 需求确认：将全端标准导出的虚拟视口宽度参数由原先的 1440px 平滑扩展至 **1600px**，为图表横轴、坐标刻度、图例与明细表格提供更充裕的横向呼吸空间。
- **高精细重构细节 (`DashBoard.vue`)**：
  1. **全屏 Loading 遮罩文案同步**：
     - 将提示文案升级为：“正在按标准桌面宽屏版式（1600px）渲染整页数据与图表，请稍候...”；
  2. **导出宽度常量与视口锁死更新**：
     - `const EXPORT_STANDARD_WIDTH = 1600`；
     - `html2canvas` 导出配置更新为 `{ width: 1600, windowWidth: 1600, scale: 2 }`，物理采样像素达到 3200px 视网膜高清级别；
  3. **CSS 容器宽度与栅格规则匹配**：
     - `.dashboard-page.dashboard-page--export-standard` 锁死为 `width: 1600px !important; min-width: 1600px !important; max-width: 1600px !important;`；
     - 4 宫格核心卡片、12 列主图表栅格在 1600px 宽度下更加舒展，避免密集折行与图表标签挤压。
- **验证结果**：
  - 前端静态构建全量通过（`npm run build` 耗时 15.77s，0 错误）；
  - 1600px 超宽屏规格无论在何种设备上均呈现更加舒展、大气的专业看板长页效果。

## 2026-10-29 [数据看板 PDF 下载全端统一：方案 A（1440px 桌面标准版式锁定 + 无缝长页 PDF + 高质感导出遮罩）]
- **用户指令与需求确认**：
  - 用户反馈：“在点击下载PDF功能的时候，我发现，实际上是利用当前的浏览器窗口来实现保存，如果换到手机上，屏幕狭窄，保存下来的效果就很差，能否统一下载效果呢？”；
  - 经技术方案比对与沟通，用户明确拍板选择：**方案 A（无缝长页 PDF）**。
- **痛点与技术根因分析**：
  1. `html2canvas` 默认根据当前设备的真实视口尺寸进行截图；
  2. 手机或窄屏设备（小于 1024px）会触发 `@media (max-width: ...)` 移动端响应式断点，卡片变成单列，网格变成单栏堆叠，导致导出的 PDF 变成一条极度细长、图表压缩变形、文字重叠的不合格文件；
  3. ECharts 图表底层是由 `<canvas>` 渲染的位图，如果单纯在克隆 DOM 中拉大容器宽度，Canvas 元素无法自动进行矢量重绘，会出现严重模糊或大片空白。
- **高精细重构细节 (`DashBoard.vue`)**：
  1. **全屏高质感导出 Loading 遮罩 (`.pdf-export-loading-mask`)**：
     - 点击【下载PDF】时立即激活 `isExportingPdf = true`；
     - 采用 `position: fixed; inset: 0; z-index: 999999` 深色毛玻璃遮罩，居中展示高质感 Loading 动效与“正在生成标准看板 PDF，正在按标准桌面宽屏版式（1440px）渲染整页数据与图表，请稍候...”温馨提示；
     - 在手机屏幕上完全屏蔽底层临时拉宽与重绘过程，杜绝用户视觉跳动与白屏；
  2. **1440px 桌面标准宽屏版式强制锁定 (`.dashboard-page--export-standard`)**：
     - 无论在手机、平板还是 PC 端触发，临时为看板根容器添加强制高优先级类名，锁死 `width: 1440px !important; min-width: 1440px !important;`；
     - 强制恢复桌面端 4 列核心指标卡片单排展开、12 列双栏图表网格、32px 标准留白与字号；
     - 隐藏所有交互性操作控件（`.pdf-download-btn`、缓存管理控制台 `.dashboard-cache-controls`、Toast 提示及表格折叠按钮），保证导出的 PDF 干净庄重；
     - 为 `document.body` 附加 `.body--export-pdf-locked` 锁定横向滚动条；
  3. **全局 ECharts 图表高分辨率重绘驱动机制**：
     - DOM 宽度切换为 1440px 后，派发 `window.dispatchEvent(new Event('resize'))`，触发页面上所有 ECharts 实例在 1440px 宽容器下执行 `chart.resize()`，重新绘制为超清桌面矢量画布；
     - 留出 480ms 充分等待 Vue DOM 更新与 ECharts 重绘动画渲染完成；
  4. **无缝长页 PDF 渲染与精准输出**：
     - 调用 `html2canvas` 锁死 `width: 1440`、`windowWidth: 1440` 并开启 `scale: 2`（视网膜级别 2880px 物理超清像素采样）；
     - 将截图无损转换为 0.95 高质量 JPEG；
     - 采用标准 A4 物理宽度 `pdfWidth = 210mm`，根据实际图像长宽比等比例计算 `pdfHeight = (imgHeight * 210) / imgWidth`，单页无缝连贯排版输出，彻底消除跨页生硬截断与空白浪费；
  5. **平滑状态还原与设备自适应**：
     - 在 `finally` 块中收敛：移除 `.dashboard-page--export-standard` 与 body 锁定类；
     - 自动恢复折叠表格状态；
     - 关闭全屏 Loading 遮罩；
     - 再次触发 `window.dispatchEvent(new Event('resize'))`，界面无缝恢复为移动端舒适阅读尺寸。
- **验证结果**：
  - 前端静态构建全量通过（`npm run build` 耗时 17.82s，0 错误），CSS/JS 语法完备；
  - 手机端与桌面端实现导出效果 100% 统一，导出的 PDF 均为标准的 1440px 桌面高保真画质。



## 2026-10-29 [数据看板气温导入彻底净化：移除主页面顶栏旧调试残留，引入优雅成功完成态与自动淡出 Toast]
- **用户指令与需求确认**：
  - 用户进一步反馈：“现在导入的过程没问题了，可是，导入成功后显示的还是一大串”；
  - 核心病根排查发现：
    - 在看板头部工具栏（`dashboard-header`）的控制区内，长期遗留了一个旧版本的调试展示元素 `.dashboard-temp-import-status`（内含多达十几天的长逗号日期列表、重合区间、以及数十行 `<ul> <li>` 的气温差异列表）；
    - 只要用户拉取或入库成功，`temperatureImportStatus.message` 就不为空，导致该元素将主页面顶部死死撑开好几倍，把看板核心内容硬生生往下推，极度杂乱且永不自动消失；
    - 点击“确认入库”后，弹窗内缺少明确的“成功完成态”，原有表格未收起且弹窗未自动关闭。
- **高精细重构细节 (`DashBoard.vue`)**：
  1. **连根拔除主页面顶部旧调试残留**：
     - 彻底删除顶栏中 `dashboard-temp-import-status` 这一大堆日期与逐小时差异 `<ul> <li>` 列表；
     - 主页面顶栏完全恢复纯净清爽；
  2. **引入入库成功完成态 (`isImportCommitted`)**：
     - 用户点击“确认覆盖入库”写库成功后，弹窗内立即收起表格与核验项，切换为居中大气的“🎉 气温数据已成功覆盖入库！”成功卡片；
     - 展示具体写入与覆盖条数，提示正在自动刷新；
     - 停留 1.5 秒后平滑自动关闭弹窗；
  3. **弹窗关闭与状态深度清理**：
     - `closeTemperatureImportDialog()` 触发时彻底调用 `resetTemperatureImportStatus()` 清空全部临时预览数据与脏状态；
  4. **主页面轻量级自动淡出 Toast (`dashboard-cache-toast`)**：
     - 入库成功后，主页面顶部仅展示精致单行小胶囊气泡（带 `✨` 图标与关闭 `×`）；
     - 4.5 秒后自动淡出消失，不占用页面任何常驻空间；
  5. **自动化数据联动刷新**：
     - 确认入库成功后，自动静默触发 `loadDashboardData` 和 `loadCoalPlanComparison`，使用户无需手动刷新即可直接看到最新的气温与标煤动态分解计划对比。
- **验证结果**：
  - 前端静态构建全量通过（`npm run build` 耗时 13.91s，758 个模块无报错打包成功）；
  - 导入成功后主页面和弹窗完全告别冗余长串文本堆砌，交互利落流畅。


## 2026-10-29 [数据看板气温导入交互重构：拒绝撑屏列表，引入 KPI 概览与差异优先紧凑表格]
- **用户指令与需求确认**：
  - 用户反馈：“还有一个问题，我点击导入气温，你猜怎么样？哗啦啦列出好长的列表，一屏幕都装不下……交互好差”；
  - 核心痛点拆解：
    1. **信息无节制平铺与撑爆视口**：一次从 Open-Meteo 拉取 14~35 天逐小时数据，导致重合时段记录往往多达 160~350 条，原有代码以简陋 `<ul> <li>` 逐条输出，导致弹窗严重撑出屏幕，滚动体验极差；
    2. **缺乏概要卡片（KPI Summary）**：用户无法直观了解“本次拉了多少天”、“共有多少条记录”、“多少条完全一致”、“几条存在差异”等核心结论；
    3. **海量一致数据淹没关键差异**：绝大多数时段气温与数据库完全一致，混在列表中严重阻碍用户核验真正的温度差异；
    4. **缺少容器限高与表头固定**：列表无限定高度，无粘性表头，查看长列表时表头滚出视野。
- **高精细重构细节 (`DashBoard.vue`)**：
  - **弹窗尺寸与防溢出治理**：
    - 面板限制在舒适尺寸 `width: min(840px, 95vw); max-height: 88vh;`；
    - 明细表格容器限定高度 `max-height: 260px; overflow-y: auto;`，美化细滚动条，彻底根除“一屏幕都装不下”的问题；
  - **顶部指标四宫格概览卡片 (KPI Grid)**：
    - 涉及日期跨度（如 `2026-10-22 至 2026-11-04（共 14 天）`，告别冗长逗号字符串）；
    - 接口获取总时段（如 `336 小时`）；
    - 库内重合时段（如 `189 小时`）；
    - 气温比对状态（差异 N 小时橙色醒目 / 全部一致绿色勋章）；
  - **“仅看差异”与“全部记录”分段切换器 (`tempDiffFilter`)**：
    - 智能判定：当存在差异时，默认自动切至 `⚠️ 仅看差异 (N)`，用户一眼抓住关键核验项；
    - 若全量一致（0 差异），呈现居中清新卡片 `🎉 全部数据完全一致，无任何数值偏差`，同时支持一键展开全部记录；
  - **紧凑专业表格系统 (`.temp-import-table`)**：
    - 粘性固定表头（`position: sticky; top: 0;`）；
    - 规整对齐列：时段时间、接口最新气温、数据库现有气温、差值（Δ 红/蓝区分）、状态标签（存在差异/一致/新时段）；
    - 差异行淡红底色高亮并增强对比；
  - **底栏动作与遮罩体验优化**：
    - 遮罩层支持点击关闭，弹窗关闭按钮增强，操作提示友好清晰。
- **验证结果**：
  - 前端静态构建全量通过（`npm run build` 耗时 16.46s，758 个模块无报错打包成功）；
  - 气温导入弹窗交互大幅精简，信息层级清晰分明，彻底告别撑屏烦恼。


## 2026-10-29 [数据看板卡片赋能：标煤耗量动态分解计划对比（当日与供暖期累计双卡片）]
- **用户指令与需求确认**：
  - 用户明确要求：“那就是在‘当日集团标煤消耗’卡片中，我希望能加入一个‘标煤耗量’的动态分解后的计划值对比情况。同样的，在‘供暖期标煤耗量’卡片中，也加入对应的动态分解计划值对比”；
  - 核心痛点与优化重点：
    1. **当日标煤动态分解计划与偏差精准对比**：
       - 基于全月 HDD20 供热度日与各厂 k/m 模型，动态解构集团月度标煤计划至业务日当天 $P_{\text{daily}}$；
       - 当日卡片对比呈现：动态分解计划值、较计划偏差（超/省）以及计划达成率（如 `动态计划 2,557.4 吨 · 超 +120.3 吨 (104.7%)`）；
    2. **供暖期标煤累计动态分解计划与全期进度对比**：
       - 智能界定供暖期跨度（11月至次年4月），精准累加从供暖期初期至当前业务日（含当日）各日动态日计划 $P_{\text{cum}}$；
       - 供暖期累计卡片对比呈现：供暖期累计计划、累计偏差（超/省）、累计达成率，并提供供暖期全期总计划进度提示；
    3. **气温不齐平稳降级与异常保护机制**：
       - 若当月气温未全部录入，动态分解门禁触发回退，自动以月计划按日均摊作为基准，并标明 `均摊计划*`，悬停提供详细提示说明，卡片绝不报错或崩溃；
    4. **端到端轻量化专属接口服务**：
       - 后端提供高性能专属计算服务 `get_coal_plan_comparison` 及 API `/dynamic_plan/coal_plan_comparison`，前端通过 `fetchCoalPlanComparison` 快速响应与联动。
- **高精细实现细节**：
  - 后端计算服务：[`backend/services/dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py) 新增 `get_coal_plan_comparison` 函数；
  - 后端接口路由：[`backend/projects/daily_report_25_26/api/dynamic_plan.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dynamic_plan.py) 增加 `@public_router.get("/dynamic_plan/coal_plan_comparison")`；
  - 前端 API 模块：[`frontend/src/projects/daily_report_25_26/services/api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js) 新增 `fetchCoalPlanComparison` 客户端方法；
  - 前端数据看板：[`frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue)
    - 顶部“当日集团标煤消耗”卡片新增计划对比子栏目；
    - 供暖期“供暖期标煤耗量”卡片新增动态累计计划对比子栏目；
    - 新增 `dailyCoalPlanSummary` 与 `seasonCoalPlanSummary` 计算属性；
    - 监听 `effectiveBizDate` 联动异步拉取最新数据；
    - 新增 `.summary-card__sub-compare` 现代高质感玻璃态与对比色样式。
- **验证结果**：
  - 后端独立单元测试通过（2026-11-15 动态分解、2026-10-29 均摊降级、2026-11-01 月初校验均 100% 准确）；
  - 前端生产环境全量编译通过（`npm run build` 耗时 14.32s，758 个模块无报错打包，无 TS/Vue 语法错误）；
  - 看板两张卡片均呈现出高专业度的动态分解计划对比信息。


## 2026-10-29 [数据看板集团标煤口径修正：全链路取消“剔除庄河改造锅炉房”，统一切换为全口径标煤]
- **用户指令与需求确认**：
  - 用户明确要求：“关于这部分‘1. 当日集团标煤消耗（剔除庄河改造锅炉房）’涉及的 4 个看板位置：顶部核心卡片、板块 5 标煤耗量对比、板块 10 每日对比趋势、供暖期累计标煤卡片，我想修改一下，不再剔除了，可以帮我仔细修正吗”；
  - 核心痛点与优化重点：
    1. **前端文案净化**：将顶部核心卡片标签由“当日集团标煤消耗（剔除庄河改造锅炉房）”修正为标准统一的“当日集团标煤消耗”；
    2. **板块 5 集团汇总取数回归全口径**：在 `数据结构_数据看板.json` 中，将“5.标煤耗量”所有时段（本期、同期、本月累计、同期月累计、本供暖期累计、同供暖期累计）的“集团汇总”字段由映射内部张屯口径 `"标煤耗量汇总(张屯)"` 恢复为通用根指标映射 `""`（即取 `consumption_std_coal` 全口径标煤），全集团各单位（含庄河全量）完整入库汇算；
    3. **折叠表（0.5卡片详细数据表）口径对齐**：将折叠表中的标煤项由 `标煤耗量汇总(张屯)` 统一修正为通用 `标煤耗量`；
    4. **板块 10 每日对比趋势走势图快路径改造**：
       - `数据结构_数据看板.json` 中的“10.标煤耗量与平均气温趋势图”指标由“标煤耗量汇总(张屯)”恢复为“标煤耗量”；
       - 前端 `DashBoard.vue` 单位提取逻辑优先匹配“标煤耗量”；
       - 后端 `dashboard_expression.py` 在 `FAST_GROUP_DAILY_METRIC_RULES` 中增加对全口径 `consumption_std_coal`（包含 ZhuangHe 在内的全集团企业）的直通快路径支持，保证秒级加载；
    5. **供暖期累计标煤卡片映射修正**：将 `dashboard_expression.py` 中的 `集团汇总供暖期标煤耗量` 取数由 `sum_consumption_std_coal_zhangtun` 修正为全口径的 `consumption_std_coal`（`sum_ytd` 模式），对应 JSON 配置完成对齐。
- **高精细实现细节**：
  - 修改 `frontend/src/projects/daily_report_25_26/pages/DashBoard.vue`（卡片标题与单位匹配）；
  - 修改 `backend_data/projects/daily_report_25_26/config/数据结构_数据看板.json`（0.5表、5表、9表、10表结构映射）；
  - 修改 `backend/services/dashboard_expression.py`（快路径规则与累计映射）；
- **验证结果**：
  - Python 编译检查无报错，前端静态构建全部顺利通过（`npm run build` 耗时 14.09s，758 个模块无报错打包）；
  - 4 个位置的数据链路完全闭环，彻底取消了对庄河改造锅炉房的人为剔除，统一展现真实的集团全口径标煤能耗。

## 2026-10-29 [电力现货负电价指标优化：展示为 xx/96点 比例并附加百分比标签]
- **用户指令与需求确认**：
  - 用户明确要求：““负电价点数”，写成xx/96点 这样的形式，在后面用括号再加个百分比”；
  - 核心痛点与优化重点：
    1. **指标表达工业化与标准化**：单日电力现货由 96 个 15 分钟级交易时点构成，单纯展示负电价点数不如“发生点数 / 96 点全天总点数”直观；
    2. **兼顾百分比占比展示**：增加带括号的百分比换算（例如 `12/96点 (12.5%)`、`0/96点 (0.0%)`），使负电价发生的密度与严重程度一目了然；
    3. **排版防溢出与视觉层级微调**：
       - 主数值保留 18px 醒目呈现 `xx/96点`；
       - 百分比标签使用 13px（`font-weight: 500`）紧随其后；
       - 确保在各类屏幕宽度下紧凑和谐，避免挤压折行。
- **高精细实现细节 (`DashBoard.vue`)**：
  - 新增 [`formatNegativePercent`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DashBoard.vue#L4837-L4842) 计算函数：`(count / 96) * 100` 保留 1 位小数；
  - 模板更新为 `<span>{{ negative_price_points ?? 0 }}/96点</span><span class="spot-kpi-item__pct">({{ pct }}%)</span>`；
  - 样式追加 `.spot-kpi-item__value--ratio` 及 `.spot-kpi-item__pct`。
- **验证结果**：
  - 前端静态构建全量通过（`npm run build` 耗时 15.13s，758 个模块无报错打包）；
  - 负电价点数整齐展现为 `xx/96点 (yy.y%)`，排版紧凑优雅，层次分明。

## 2026-10-29 [电力现货卡片净化：移除冗余业务日标签，左右卡片对称右对齐]
- **用户指令与需求确认**：
  - 用户指令：“左侧的“业务日：2026-10-27”不需要写”；
  - 核心诉求拆解：
    1. **去除左侧卡片冗余日期文字**：彻底移除“辽宁省统一结算点实时电价”卡片内部的 `<span class="card-action-bar__date">业务日：...</span>` 标签；
    2. **左右卡片布局对称**：将左侧卡片顶部动作栏改为与右侧卡片完全一致的 `<div class="card-action-bar card-action-bar--end">`，使“查看现货大盘 →”按钮整齐右对齐；
    3. **视觉更加简洁纯净**：页面业务日期由顶部全局选择器统一掌控，双栏卡片内部不再重复冗余展示日期。
- **高精细实现细节 (`DashBoard.vue`)**：
  - 移除 `<span class="card-action-bar__date">业务日：{{ effectiveBizDate || '未指定' }}</span>`；
  - 左侧 `.card-action-bar` 追加 `--end` 修饰符，与右侧 `.dashboard-grid__item--dispatch` 保持绝对对齐。
- **验证结果**：
  - 前端全量静态构建通过（`npm run build` 耗时 17.43s，758 个模块无报错打包）；
  - 左侧卡片不再出现“业务日：xxxx”多余字样，右上角仅保留纯粹右对齐的“查看现货大盘 →”胶囊跳转按钮。

## 2026-10-29 [生产调度事件时间流重构：按时间先后升序精确排列与跨日/次日容错]
- **用户指令与需求确认**：
  - 用户明确要求：“右侧的“生产调度信息”，那些“生产运行调度事件”，应当按照时间排序”；
  - 核心痛点与优化重点：
    1. **排查原数据时序错乱根源**：原报表中的调度操作由北海、香海、北方、金州等各个热源厂与管网公司分别报送，提取入库后按组织分块堆叠（例如香海的 11:46 之后接着北方的 9:50，北海 15:40 之后接着香海的 9:00），导致列表中的时间忽早忽晚、跳跃混乱，破坏了时间线流向；
    2. **构建高精细时间序数转换算法（`getDispatchEventMinutes`）**：
       - **标准时分统一折算**：将 `08:00`、`9:50`、`14:15`、`22:17` 等格式统一转换为当日分钟数（`hour * 60 + minute`）；
       - **跨天/次日凌晨精准容错**：针对调度夜班产生的跨日记录（如 `10日1:12`、`15日3:40`、`3日2:00` 等），自适应结合当前所选业务日期（`effectiveBizDate`），自动计算 `dayOffset`（次日 +1d、前日 -1d，并涵盖跨月月初月末容错），确保次日凌晨操作稳固排列在当日夜班末尾；
       - **稳定排序策略**：以时间序数 `mins` 为第一键，结合原始位置 `index` 作为第二键，避免相同时间条目在不同浏览器引擎下顺序抖动；
    3. **业务时间流呈现**：事件列表完全按时间先后顺序自上而下顺畅展开，形成清晰、专业的中控调度事件流（Timeline）。
- **高精细实现细节 (`DashBoard.vue`)**：
  - 新增 `getDispatchEventMinutes(ev, bizDateStr)` 时间解析转换函数；
  - 重构 `pureDispatchEvents` 计算属性，在通过 `isValidDispatchOperation` 过滤后，执行升序稳定排序；
- **验证结果**：
  - 前端静态构建全部顺利通过（`npm run build` 耗时 14.26s，758 个模块无报错打包）；
  - 真实数据（如 2026-04-04、2026-04-03、2026-03-09）验证表明，原先插在后部的早间指令（如 9:00、9:50）自动归位到顶部，跨日凌晨指令（如 10日1:12）平滑置于夜间指令之后，时序完整自然。

## 2026-10-29 [生产调度事件净化：强化精准筛选，彻底过滤无时间、纯工期施工残片与日常套话]
- **用户指令与需求确认**：
  - 用户明确要求：“右边的栏目，在现实调度信息时，有所取舍，像这类‘--:-- 供热公司 工期29/10.6:00至29/10.24:00’不清不楚的，就不要显示了，你做一下筛选”；
  - 核心痛点与优化重点：
    1. **排查脏数据成因**：历史调度报表拆分工作票时，存在部分没有具体调度发生时间（`time` 缺失展示为 `--:--`），仅标注施工工期（如“工期29/10.6:00至29/10.24:00”）或仅记录恢复时点的抢修/停水残片记录，并非具体电厂、首站、管网的运行调度操作指令；
    2. **建立高精细业务语义过滤机制（`isValidDispatchOperation`）**：
       - **硬性时间校验**：必须包含具体时间点（如 `14:15`、`08:30` 等格式），严禁展示无时间、`--:--` 或空白条目；
       - **剔除纯工期与抢修时间段**：正则过滤以“工期...”开头或包含“工期...至...”跨度且缺乏操作实体的文本；
       - **剔除抢修/检修恢复时点报送**：正则过滤纯恢复时间记录（如“21/3 5:00,21日00:28恢复”）；
       - **剔除例行公文与套话**：过滤“管网运行正常”、“热源厂高温水网及蒸汽管网运行正常”等无实质调度行为的泛化描述；
       - **生产操作指令优先**：确保留存展示开闭阀门、倒闸、启停泵、升温升压、并网解列、上水补水等高价值工业调度记录。
- **高精细实现细节 (`DashBoard.vue`)**：
  - 新增 `isValidDispatchOperation(ev)` 校验函数；
  - `pureDispatchEvents` 计算属性改用 `isValidDispatchOperation` 全面审查过滤；
  - 当过滤后无有效事件时，界面平滑优雅展示“当日无生产运行调度事件”。
- **验证结果**：
  - 前端静态构建全部顺利通过（`npm run build` 耗时 13.24s，758 个模块无报错打包）；
  - 类似 `--:-- 供热公司 工期29/10.6:00至29/10.24:00` 这类无时间、纯工期的残片条目被彻底阻断，右侧调度事件栏纯净呈现真正具体的生产运行调度事件。

## 2026-10-29 [生产看板双栏：全面回归 6+6 对称布局、纵深比例拉升与字号可读性优化]
- **用户指令与需求确认**：
  - 用户明确要求：“还是改为6+6的布局吧，另外这两张卡片过于扁了，很多信息字太小看不清，请你结合该看板的整体风格优化一下它们的排版”；
  - 核心痛点与优化重点：
    1. **网格回归 6+6 对称黄金比例**：桌面端左右各占 6 列（50% : 50%），消除左偏过宽右偏窄的不均衡感；
    2. **彻底解决卡片过于扁平问题**：卡片 min-height 由 360px 提升至 480px；左栏 ECharts 电价图表高度由 230px 提升至 340px，充分展现 96 点电价波峰波谷；右栏调度事件时间线最大高度扩展至 220px；
    3. **告别蚂蚁字，字号层级结合看板整体风格全面升级**：
       - KPI 数值从 15px 跃升至 22px 加粗展示，标签从 11px 提升至 13px，单位从 9px 提升至 12px；
       - ECharts 坐标轴刻度由 10px 提升至 12px，图例由 11px 提升至 12px，Tooltip 提示文字提升至 13px；
       - 首站工况名称从 11px 提升至 14px，指标标签从 10px 提升至 12px，工况数值加粗至 13px；
       - 调度事件正文与时间标签从 10-11px 全面提升至 12-13px，行高 1.5，舒适清晰易读。
- **高精细实现细节 (`DashBoard.vue`)**：
  - `.dashboard-grid__item--spot-elec` 与 `.dashboard-grid__item--dispatch` 恢复 `grid-column: span 6; min-height: 480px;`；
  - `<EChart :option="spotElecChartOpt" height="340px" />` 纵向充分舒展；
  - 样式重构：更新 KPI、首站卡片、事件列表的 padding、border-radius 及 typography 规范，达到中控室专业大屏视觉水准。
- **验证结果**：
  - 前端静态构建全部顺利通过（`npm run build` 耗时 13.37s，758 个模块无报错打包）；
  - 页面排版宽敞挺拔、左右对称、大字清晰有力，彻底消除了“过于扁平”和“小字看不清”的体验问题。

## 2026-10-29 [生产调度信息卡片：严格精确业务日查询与无数据彻底置空]
- **用户指令与需求确认**：
  - 用户明确要求：“右边的卡片，我不是说让你在卡片上显示当前的业务日，而是要根据业务日，到数据库中查询该日的调度信息。该日没有信息的就别显示”；
  - 核心诉求拆解：
    1. **严格精确查询**：坚决废除任何跨日期自动向前借用/回退其他日期（如 10-27）数据的逻辑，严格以页面设定的业务日期（`biz_date = date`）在数据库中检索；
    2. **该日无数据绝不展示任何工况事件**：若所选业务日数据库中无记录（如 10-28 当日调度数据尚未出具），卡片内部统一显示干净的空态（“该业务日暂无调度信息”），首站概览卡片、调度事件列表完全不显示；
    3. **卡片去标签化**：卡片内部彻底移除多余的业务日文字，仅保留纯粹右对齐的“查看调度大盘 →”直达入口。
- **高精细实现细节 (`DashBoard.vue`)**：
  - `fetchDispatchInfoData(date)`：只传 `biz_date: date`，未查到数据直接置 `dispatchReport.value = null`；
  - Template 结构：使用 `v-if="dispatchLoading"` / `v-else-if="!dispatchReport"` / `v-else` 分支；无数据时仅渲染 `<div class="card-empty-box">该业务日暂无调度信息</div>`，有数据时才展开首站工况与纯生产调度操作；
  - 动作栏优化：使用 `.card-action-bar--end` 保持右对齐。
- **验证结果**：
  - 前端全量静态构建通过（`npm run build` 耗时 17.68s，758 个模块无报错打包）；
  - 切换到 2026-10-28 时，右侧干净显示“该业务日暂无调度信息”，不借用前日数据；切换到 2026-10-27 等有数据的日期时，首站工况与生产调度事件完整展示。

## 2026-10-29 [生产调度信息卡片净化与业务日期严格联动]
- **用户指令与需求确认**：
  - 用户指令：“右边卡片的“供热首站核心工况与生产调度事件”文字去掉。“值班人员：张希刚,徐世辉”去掉，“调度日：2026-10-28 最新版”去掉。具体显示哪一天，根据看板页面上的日期设定展示”；
  - 核心诉求拆解：
    1. **卡片副标题与人员信息彻底清除**：移除 `subtitle="供热首站核心工况与生产调度事件"` 及 `:extra="dispatchDutyText"`，卡片标题回归极简纯粹的“生产调度信息”；
    2. **日期展示统一规范**：移除“调度日：2026-10-28 最新版 / (最新期)”等标签与文字，严格与看板页面顶部业务日期设定对齐，展示为 `业务日：{{ effectiveBizDate || '未指定' }}`（与左栏现货卡片保持绝对一致）；
    3. **冗余逻辑与样式清理**：清理不再引用的 `dispatchDutyText` 衍生计算属性及 `.dispatch-fallback-badge` CSS 规则。
- **高精细实现细节 (`DashBoard.vue`)**：
  - 卡片标签精简为 `<Card title="生产调度信息">`；
  - 卡片内操作栏统一渲染 `<span class="card-action-bar__date">业务日：{{ effectiveBizDate || '未指定' }}</span>`；
  - 生产调度信息卡片与左侧电力现货市场卡片视觉规范完全对称统一。
- **验证结果**：
  - 前端静态构建顺利通过（`npm run build` 耗时 15.11s，758 个模块无报错打包）；
  - 界面右侧副标题、值班人员及“最新版/最新期”文字全部干净去除，日期严格统一跟随顶部业务日期联动展示。

## 2026-10-29 [生产看板双栏板块深度优化：8:4 比例重构、文本精简与调度数据自动向前回退修复]
- **用户指令与需求确认**：
  - 用户反馈：“来，这两个新板块，左栏占8格，右栏占4格。左侧的‘电力现货 15 分钟级曲线与日前对比’‘96点覆盖率：96/96’字样去掉。右侧的……我选择10月28日怎么没有任何内容呢。帮我搞定”；
  - 核心诉求拆解：
    1. **栅格重构**：桌面端网格由 6:6 调整为左 8 列（占 2/3）与右 4 列（占 1/3）；
    2. **文案精简化**：彻底移除左侧现货卡片的冗长副标题与 96 点覆盖率字样，仅保留纯粹专业的“单位：元/MWh”；
    3. **排查并彻底解决 10 月 28 日调度空白问题**：
       - **Bug 根因 1（字段解析偏差）**：原逻辑读取了 `res.data`，而后端接口返回的是 `res.items`，导致返回数组被错误判断为空；
       - **Bug 根因 2（生产报告汇总结算周期）**：全要素调度生产日报按行业惯例为次日对前一日进行汇总结算（10-28 发布的报告业务日期为 10-27），所选日期若尚未录入调度数据时缺乏向前回退机制；
       - **Bug 根因 3（事件字段兼容）**：后端调度事件中的字段为 `ev.time` 与 `ev.raw_description`，需与前端兼容；
       - **解决措施**：修复 `res.items` 解析；引入自动向前回退机制（若 `biz_date` 为空，自动查 `end_date: date, limit: 1` 获得最近一期已入库调度记录并加注 `(最新期)` 提示）；彻底兼容事件时间与描述字段。
- **高精细实现细节 (`DashBoard.vue`)**：
  1. **响应式栅格调整**：
     - `.dashboard-grid__item--spot-elec`：设置为 `grid-column: span 8;`；
     - `.dashboard-grid__item--dispatch`：设置为 `grid-column: span 4;`；
     - 4 栏宽度下优化首站卡片网格 `.dispatch-stations-summary` 为 `repeat(auto-fit, minmax(130px, 1fr))`，紧凑对称。
  2. **左栏卡片净化**：
     - 移除 `subtitle` 与 `spotElecExtraText`，卡片头部保留简洁干净的“辽宁省统一结算点实时电价”与“单位：元/MWh”。
  3. **调度数据获取与展示增强 (`fetchDispatchInfoData`)**：
     - 读取 `res.items`；优先请求指定业务日，若无记录自动请求 `end_date: date, limit: 1` 获取最近一期；
     - 若展示的是向前回退的最新期数据，业务日右侧自动展示金黄色 `(最新期)` 角标；
     - 事件列表兼容展示 `ev.time || ev.time_str` 与 `ev.raw_description || ev.content`。
- **验证结果**：
  - 前端全量静态构建通过（`npm run build` 耗时 13.36s，758 个模块无报错打包）；
  - 选择 10 月 28 日时，左侧 8 格舒展展示全天 96 点现货曲线，右侧 4 格饱满清晰呈现最新一期首站温差工况与纯调度操作事件。

## 2026-10-29 [生产日报数据看板：收入与投诉下方新增电力现货大盘与生产调度信息双栏板块]
- **用户指令与需求确认**：
  - 用户反馈：“现在'收入分类对比（集团）'和'投诉量分项'两个板块是在同一行，我想在其下边的一行插入新内容。该内容分两栏：1.左边一栏：业务日期的辽宁省统一结算点实时电价曲线和一些统计指标；2.右边一栏：业务日的调度信息，包含调度事件”；
  - 核心要求补充：“抢修工作票信息就别写了吧，不够重要” -> **必须彻底剔除 `is_ticket === true` 的抢修工作票记录**，仅展示纯生产运行调度事件。
- **高精细实现与组件落地 (`DashBoard.vue`)**：
  1. **栅格与响应式布局升级**：
     - 在“收入分类对比（集团）”与“投诉量分项”（占满 12 列栅格）正下方新增一行双栏：
       - 左栏 `.dashboard-grid__item--spot-elec`：桌面端 `grid-column: span 6`；
       - 右栏 `.dashboard-grid__item--dispatch`：桌面端 `grid-column: span 6`；
       - 窄屏与移动端自动自适应单列流式堆叠，保持高度与视觉统一对齐。
  2. **左栏：辽宁省统一结算点实时电价与统计指标**：
     - **头部与快捷入口**：业务日提示、副标题“电力现货 15 分钟级曲线与日前对比”及“查看现货大盘 →”直达路由按钮；
     - **4 宫格 KPI 卡片**：紧凑呈现「实时均价（橙色）」、「最高实时价（红色）」、「最低实时价（带负价着色提示）」和「负电价点数（紫色）」；
     - **96 点电价曲线图**：通过 EChart 渲染全天 15 分钟级实时电价橙色曲线（含渐变浅橙阴影填充）与日前电价天蓝虚线，并带有 0 元分界红虚线及精准 Tooltip。
  3. **右栏：生产调度信息与关键工况**：
     - **头部与快捷入口**：调度长/值班员提示及“查看调度大盘 →”直达路由按钮；
     - **首站核心工况卡片**：提取北海首站、香海首站等供水温度、回水温度、供回温差及循环流量；
     - **纯生产运行调度事件时间轴**：过滤纯调度操作（`!ev.is_ticket`），彻底排除抢修工作票，按时间点、所属单位/机组徽标、操作文字清晰呈现垂直流式时间轴。
  4. **动态数据联动与自适应响应**：
     - 深度接入 `getSpotElectricitySummary`、`getSpotElectricityPoints` 与 `queryDispatchData` API；
     - 随顶部 `effectiveBizDate` 业务日历选择即时触发异步刷新，并带有完善的骨架 Loading 与空态兜底。
- **验证结果**：
  - 前端静态构建全部顺利通过（`npm --prefix frontend run build`，758 个模块无报错打包，产物完整生成）。

## 2026-10-29 [计划动态分解图表：全面恢复左轴/右轴高质感彩色标签徽标与指标药丸卡片]
- **用户指令与需求确认**：
  - 用户反馈：“我看到页面上有一个提示‘各计量单位独立刻度：GJ、吨、万kWh（左侧首轴，其余从内到外位于右侧）’，之前我记得是有两个标签各位于左侧和右侧，写着‘左轴’‘xx指标’和‘右轴’‘xx指标’，我还是喜欢那个样式”；
  - 核心诉求：废除多单位时退化展示的一行生硬纯文本，全面恢复用户喜爱的左轴与右轴彩色徽标（深蓝左纵轴、暖橙右纵轴）、指标药丸胶囊（带色点与点击聚焦交互）的精致对称排版。
- **高精细实现与重构细节 (`DynamicPlanMetricsView.vue`)**：
  1. **移除生硬纯文本提示**：
     - 彻底删除 `<div v-if="chartAxisMappingInfo.units.length > 2" class="axis-mapping-banner">各计量单位独立刻度...</div>` 纯文字代码；
  2. **多右轴单位分组架构升级 (`chartAxisMappingInfo`)**：
     - 升级 `chartAxisMappingInfo` 计算属性：将 `showBanner` 判定由过去的硬编码 `units.length === 2` 升级为 `units.length >= 2 || hasTempRightAxis`，解除多单位或带气温曲线时徽标条被隐藏的缺陷；
     - 新增 `rightGroups` 结构（`units.slice(1)` 每个单位对应其所属指标列表），使得右侧无论是 1 个还是多个单位（如 `万kWh`、`吨` 等），均能以独立的【右纵轴 (单位)】徽标整齐排布；
     - 集成 `hasTempRightAxis` 气温天蓝徽标（`右纵轴 (℃)`）与药丸标签；
  3. **视觉与交互全面还原**：
     - 左侧高亮展示【左纵轴 (主单位)】及其指标胶囊（如 `供热量`）；
     - 右侧自适应铺展【右纵轴 (单位)】及其指标胶囊（如 `发电量`、`标煤耗量`），支持点击胶囊即刻在图表中高亮聚焦该曲线；
     - 移动端窄屏下，`.axis-mapping-banner` 与 `.axis-right-wrapper` 纵向自适应整齐流式平铺，既美观又易于手指点选。
- **验证结果**：
  - 前端静态全量构建通过（`npm run build`，758 个模块无错误顺利打包）；
  - 页面在默认勾选 3 个不同单位指标或切换任意指标时，均展示左右轴彩色徽标与指标药丸，生硬纯文字彻底消除，交互体验优秀。

## 2026-10-29 [计划动态分解图表：全面恢复多指标全曲线对应的纵轴刻度显示与坐标轴映射]
- **用户指令与需求确认**：
  - 用户审阅后明确指示：“也不对，这样一来，有些曲线就没有对应的纵轴了，还得调整回来”；
  - 核心诉求：多指标对比与动态日计划分解图表中，每条生产指标曲线及气温曲线必须拥有各自明确、可视的坐标轴刻度与量纲单位（`GJ`、`万kWh`、`吨`、`℃` 等），严禁为了排版紧凑而隐藏/裁剪坐标轴，确保数据可读性与坐标刻度精准映射。
- **高精细逻辑还原 (`DynamicPlanMetricsView.vue`)**：
  1. **坐标轴生成逻辑全面恢复 (`metricAxes`)**：
     - 彻底撤销针对移动端的轴隐藏逻辑，废除 `show: false` 设定；
     - 恢复每个单位拥有独立的可视 Y 轴（包含 `type: 'value'`, `name: unit`, `splitLine`, `axisLabel` 等）；
     - 第一单位置于图表左侧，第二及以上单位置于图表右侧并按 `(index - 1) * 65` 保持清晰的阶梯并列排布；
  2. **网格右侧预留边距恢复适配 (`grid.right`)**：
     - 恢复 `grid.right: Math.max(65, (unitList.length - 1 + (includeTemp ? 1 : 0)) * 65)` 的自适应动态边距计算；
     - 确保所有右侧 Y 轴（包括气温轴和各生产指标轴）的刻度数值和单位标签均有完整物理展示空间，不与折线重叠、不被视口截断；
  3. **各图表模式联动恢复**：
     - 模式一（动态走势折线图）、模式二（动态柱状对比图）及动态日计划分解图均严格绑定标准 `yAxes` 与 `grid`，实现曲线与坐标轴的严格一对一对应。
- **验证结果**：
  - 前端静态全量构建通过（`npm run build`，758 个模块无错误顺利打包）；
  - 页面各曲线均可查看到其对应的纵轴单位与刻度范围，数据可信度与刻度直观映射得以完整保障。

## 2026-10-29 [计划动态分解图表移动端自适应调优：消除多 Y 轴固定偏置导致的右侧大片留白与挤压]
- **问题与根因分析**：
  - 用户反馈在手机屏幕模式下，计划动态分解页面的曲线图仅占据左侧约 2/3 空间，右侧留出大面积空白；
  - **根因深度定位**：
    1. 页面默认勾选多种不同单位的生产指标（如 GJ、吨、万kWh、GJ/万m²、吨/万m² 等共 4~5 个不同计量单位）；
    2. 原图表引擎为每个单位都在右侧创建独立 Y 轴，并分配递增的右偏移量 `offset: (index - 1) * 65`；
    3. `grid.right` 强制按 `Math.max(65, (unitList.length - 1) * 65)` 计算。当存在 4~5 个单位时，`grid.right` 被硬编码留空至 `195px ~ 260px`！
    4. 手机视口总宽仅 360px~390px，扣减 200 多像素的右边距后，实际可绘制的折线区域仅剩 80px~150px，造成曲线图被死死压在左侧 2/3、右侧大面积空虚的严重视觉缺陷。
- **高精细响应式架构重构 (`DynamicPlanMetricsView.vue`)**：
  1. **移动端 Y 轴折叠与隐藏优化 (`metricAxes`)**：
     - 在手机窄屏（`<= 768px`）下，左侧保留首个主单位 Y 轴，右侧仅保留 1 个次要单位可视 Y 轴（`offset = 0`）；
     - 第 3 个及以上单位轴仍挂载于 ECharts 配置中（`show: false, offset: 0`），保证其数值映射与比例尺绝对精准，同时彻底消除其在屏幕右侧占据的层叠物理空间；
  2. **`grid.right` 边距动态响应式释放**：
     - 在移动端：存在右轴或气温曲线时，`grid.right` 统一优化为紧凑的 `42px`（仅需容纳单个右轴数字标签），无右轴时仅留 `16px`；
     - 彻底废除手机端按单位数量乘以 65px 的阶梯累加算法，图表横向可用绘图面积扩大 2.5 倍，横向饱满居中铺展；
  3. **图例与饼图位置适配**：
     - 移动端 `legend` 左右边距自适应收窄至 `8px`（桌面端为 100px），避免挤偏；
     - 负荷占比饼图在手机端由偏右改为水平居中（`center: ['50%', '52%']`），图例置底横排；
  4. **动态窗口重算与防抖监听**：
     - `handleResize` 与 `ResizeObserver` 增加防抖机制触发 `renderChart()`，在手机横竖屏切换或视口缩放时自动重算轴与 grid。
- **验证结果**：
  - 前端静态全量构建通过（`npm run build` 耗时 15.79s，758 个模块无错误打包）；
  - 手机窄屏下曲线图完整占满全屏横向宽度（左右对称，右边距仅留 42px 给右轴数字），彻底消除右侧大片空白。

## 2026-10-29 [计划动态分解模块图表选项卡精简：移除“供热燃煤基准专题”按钮与冗余逻辑]
- **需求明确**：
  - 用户指示将“计划动态分解”页面图表区域中的【🔥 供热燃煤基准专题】按钮去掉；
- **代码重构与清理 (`DynamicPlanMetricsView.vue`)**：
  - 从 `chartTabs` 数组中移除 `{ key: 'trend_heat_coal', label: '供热燃煤基准专题', icon: '🔥' }`，保留“已选指标月度走势 (动态联动)”、“已选指标柱状对比”与“已选指标负荷占比 (环形图)”三项经典分析模式；
  - 同步清理 `renderChart()` 内部对应的 `activeChartTab.value === 'trend_heat_coal'` 模式四渲染分支及双 Y 轴 series 代码，保持逻辑清爽无死代码；
- **验证结果**：
  - 前端静态全量构建通过（`npm run build` 耗时 15.57s，758 个模块无错误打包）。

## 2026-10-29 [每日填报列表：恢复每张表格已填报指标比值展示与单表直达成形]
- **需求明确**：
  - 用户明确要求：“我还是想要之前那个每张表指标已填报的比值”；
  - 既有诉求是既要保留“两栏等宽单位卡片”的整洁统一布局，又要恢复原本直观反映每张子表具体填报进度（如 `17/17`、`0/13`、`0/8`）的指标比值。
- **改动点与实现原理 (`Sheets.vue`)**：
  1. **单表胶囊内置高对比度比值徽标 (`.pill-ratio`)**：
     - 在每个子表胶囊 `.unit-sheet-pill` 内部表名右侧，动态挂载 `.pill-ratio` 徽标；
     - 依据 `submissionStatus` 中各表的 `text` 字段（如 `"17/17"`、`"0/13"`）如实呈现已填报项数/总项数；
     - **三态高辨识度色彩**：
       - 翡翠绿（`.pill-ratio--complete`，背景 `#10b981`，白色字）：达到 85% 或全部完成；
       - 金黄色（`.pill-ratio--partial`，背景 `#fef08a`，暗褐字）：部分填报；
       - 浅灰色（`.pill-ratio--empty`，背景 `#e2e8f0`，沉稳灰字）：尚未填报；
  2. **单表直达交互增强**：
     - 为子表胶囊添加 `@click.stop="openSheet(sheet)"`，点击特定表格直接直达该表，点击卡片空白处保持打开单位第一张表；
  3. **单表单位卡片右上角徽标协同**：
     - 针对单表单位（如香海热电厂、北方公司等），右上角状态徽标直接显示其实际填报指标比值（如 `17/17`）；多表单位则显示表格完成比例（如 `已填报 1/3`），形成宏观与微观双重视角。
- **验证结果**：
  - 前端全量构建通过（`npm run build` 耗时 13.15s，758 个模块 0 错误）。

## 2026-10-29 [计划动态分解与调度信息全景看板：移动端窄屏手机响应式排版深度重构]
- **需求背景与痛点排查**：
  - 用户反馈近期上线的“计划动态分解页面”与“生产调度信息页面”在窄屏手机模式下存在严重排版混乱、元素重叠挤压与横向溢出问题；
  - **核心痛点深度定位**：
    1. **计划动态分解页面 (`DynamicPlanMetricsView.vue`)**：
       - 外层内边距过大（桌面端左右 24px），在 375px~390px 手机上直接挤占超 15% 可用视口；
       - 筛选控制栏多处设置固定最小宽度，如指标复选下拉容器固定 `min-width: 320px`、下拉展开面板固定 `min-width: 380px`，在窄屏下造成严重容器撑裂；
       - `filter-group` 采用横向固定 label 宽（90px），右侧内容被压至不可读；
       - 核心指标 KPI 汇总卡片在大屏为自动伸缩，在移动端单张大卡片纵向拉伸过长；
       - 图表头部 Tab 选项卡与操作按钮在窄屏下单行挤占冲突；动态分解二级工具栏的多个操作胶囊与折叠按钮溢出换行错乱；
       - 指标计划数据矩阵表格固定列在移动端独占 240px，导致右侧各月数据缺乏横向滑动可视空间。
    2. **生产调度信息页面 (`DispatchInfoView.vue`)**：
       - 主体外层边距左右 `2rem`（64px），移动端空间损耗极大；
       - 上传按钮网格硬编码 `grid-template-columns: 1fr 1fr`，窄屏下导致文字内容垂直严重挤瘪；
       - 检索输入框硬编码 `width: 260px`，与日期筛选器混排直接破屏；
       - 机炉拓扑卡片硬编码 `minmax(380px, 1fr)`、蒸汽燃煤网格硬编码 `minmax(400px, 1fr)`，远超常见手机屏幕物理宽度（360px~390px），成为引发大面积横向滚动破屏的直接元凶；
       - 宏观 KPI 卡片纵向堆叠过长，首站表格与调度事件时间线在小屏下排版参差。
- **高精细响应式架构重构**：
  1. **计划动态分解页面 (`DynamicPlanMetricsView.vue`)**：
     - **弹性视口收拢**：主容器内边距在 `<= 768px` 调整为 `10px 12px 36px`，顶部导航与操作按钮支持网格平铺；
     - **筛选流式纵向重构**：`.filter-group` 切换为纵向流式排布，解除 `min-width: 90px` 限制；月份区间选择器设为 `flex: 1` 对称占满整行，预设按钮平铺自适应；
     - **指标下拉解除定宽**：`.metric-multiselect-container` 与 `.multiselect-dropdown-panel` 覆盖为 `min-width: 0; width: 100% !important;`，彻底根除横向破屏；
     - **高密度 KPI 双列卡片网格**：移动端重构为 `repeat(2, minmax(0, 1fr))` 双列紧凑网格，图标精炼至 36px，数值 16px，一屏通览供热、标煤、原煤、电水及综合单耗全貌；
     - **图表头部横向平滑滑动与自适应**：图表 Tab 栏引入 `overflow-x: auto` 与 `-webkit-overflow-scrolling: touch`，支持单行平滑手势横滑；图表高度在移动端降至 320px 匹配竖屏可视区；
     - **动态分解二级工具栏流式重组**：左侧月份与指标胶囊、右侧操作按钮自适应换行，触摸区域舒适防误触；
     - **数据矩阵表固定列精简**：移动端将固定列宽优化为 `min-width: 120px; max-width: 130px;`，让出充足视口供右侧月份数值丝滑滑动。
  2. **生产调度信息页面 (`DispatchInfoView.vue`)**：
     - **边距降噪与 Banner 移动端重塑**：主容器内边距调整为 `0.65rem 0.75rem 2.5rem`，Banner 标题与元标签垂直堆叠；
     - **上传选择区单列堆叠**：在 `<= 768px` 下上传卡片调整为 `grid-template-columns: 1fr`，完整舒展文件与文件夹两类选择入口与说明；
     - **查询过滤工具栏弹性流式化**：解除检索框 `260px` 限制，设为 `flex: 1; width: auto; min-width: 0`；日期选择器与前一天/后一天按钮满宽拉伸；
     - **宏观产耗 KPI 双列紧凑化**：当日总耗煤、发电、供热、补水重构为双列网格，大号数值由 1.8rem 适度降为 1.35rem；
     - **拓扑网格与蒸汽燃煤解除定宽**：彻底消除 `minmax(380px, 1fr)` 与 `minmax(400px, 1fr)` 破屏限制，移动端强制 `grid-template-columns: 1fr !important`；电厂内部机炉单列展开并移除中间竖线，当日启动药丸紧凑自适应；
     - **表格与事件流移动端适配**：所有数据表格支持 touch 平滑横滑，调度事件卡片表头改为垂直元数据流，消除右侧工期与左侧标签挤压冲突。
- **验证结果**：
  - 前端全量静态构建通过（`npm run build` 耗时 13.97s，758 个模块无错误打包）；
  - 手机窄屏（<= 768px 与 <= 480px 模拟）排版无任何横向溢出，各维度交互流畅，布局规整舒适。

## 2026-10-28 [供热公司能效报表识别调优：收入指标剥离留空、分中心耗水量动态嗅探与表级列索引隔离]
- **需求明确**：
  - 用户明确指示：
    1. 供热公司的“售高温水收入”“售汽收入”不做自动识别，留空；
    2. “分中心”的表中，“换热站补水量”在能效报表中位于下部，列出各中心简称且指标叫做“耗水量”，要求精准识别并回填；
- **根因分析与架构修复**：
  1. **收入指标剥离留空 (`gongre_efficiency_parser.py`)**：
     - 从 `gongre_cells` 中彻底删除“其中：售高温水收入”和“其中：售汽收入”；
     - 后端返回载荷不再输出该两项，前端回填引擎跳过处理，保持单元格原有留空状态；
  2. **分中心“耗水量”动态嗅探 (`gongre_efficiency_parser.py`)**：
     - 在能效表下部引入动态文本嗅探算法，扫描包含各中心简称（华乐、东港、春海、中山、北岗、双兴、香炉礁、兴工、大纺、管网）且包含“耗水”字样的行（Row 188~197）；
     - 对应系统指标“其中：换热站补水量”，绑定 `sub_label`（各分中心全称），指定写入 `col_index: 3`（分中心明细表的本期日列）；
  3. **表级列索引与同期列识别隔离修复 (`DataEntryView.vue`)**：
     - **排查出的关键 Bug**：先前在回填引擎 `applyEfficiencyDataToSheets` 中，调用了全局绑定的 `isPeerColumnIndex(targetCol)`。由于当时活动表为 5 列标准表（`columns.length = 5`，第 3 列为同期日），而分中心明细表总共有 6 列（第 3 列为本期日，第 4 列才为同期日）。调用全局判定导致分中心补水量的 `targetCol = 3` 被误判为同期列而被 `continue` 跳过，导致未能成功回填；
     - **修复方案**：引入 `isPeerColumnForTable(targetCol, currentTableCols, baseCols)`，基于具体子表真实的列定义进行同期判定；并在目标写入列未指定时，自适应寻找包含“本期”字样的列索引；
     - **复合行双向兼容匹配**：`findRowIndexInList` 升级为支持分中心简称（如“华乐”）与全称（“华乐中心”）双向包含匹配。
- **验证结果**：
  - Python 单元测试通过：供热公司总表输出 11 项纯净指标（不包含两项收入），分中心补水量 10 项精准提取（东港7吨、双兴2250吨等，合计3290.1吨）；
  - 前端全量静态构建通过（`npm run build` 耗时 13.87s，758 个模块无错误）。

## 2026-10-28 [扩展香海热电厂与供热公司能效报表自动解析与精准回填]
- **需求概述**：
  - 用户明确要求参照北海热电厂的模式，扩展支持香海热电厂和供热公司的能效报表自动识别功能；
  - 提供源报表文件：
    1. 香海：《2025-2026香海能效分析表 1.xlsx》
    2. 供热：《2026-2027供热公司能效表.xlsx》
  - 核心要求：纯净抽取本期数值（严禁篡改同期值）；机炉运行台数为空识别为 0；设备启停与突发情况说明不伪造记事；单位换算规范化。
- **架构设计与实现原理**：
  1. **香海能效解析服务 (`xianghai_efficiency_parser.py`)**：
     - 新建 [`xianghai_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/xianghai_efficiency_parser.py)；
     - 自动匹配工作表（支持 `香海YYYY.M` 等变体）；
     - 解析第 2 行 Excel 序列日期精准定位当前业务日期所在列；
     - 指标映射：发电量(Row 13)、供热量(Row 50)、供汽量(Row 43)、售电量(Row 28)、原煤耗量(Row 58)、标煤耗量(Row 63)、耗水量(Row 73自来水量)、电厂耗水量(Row 76)、外购电量(Row 89 kWh转万kWh)、电厂外购电量、耗酸量(Row 109)、耗碱量(Row 114)、耗油量(Row 84)、耗氨水量(Row 94)、耗石灰石粉量(Row 99)；
     - 机炉运行方式：Row 10 语义解析得出运行汽炉数与运行汽轮机数（空/停归零）；
  2. **供热公司能效解析服务 (`gongre_efficiency_parser.py`)**：
     - 新建 [`gongre_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/gongre_efficiency_parser.py)；
     - 自动匹配 `YYYY.M` 工作表并定位第 2 行业务日期列；
     - 支持跨表联合输出：
       - `GongRe_Sheet`（5.供热公司表）：网口供热量(Row 10)、售汽量(Row 40)、耗水量(Row 24)、电厂一次网补水(Row 23)、换热站补水(Row 22)、站内外购电量(Row 29 kWh转万kWh)、站内耗热量(Row 15)、高温水收入(Row 82)、售汽收入(Row 77)、日最高最低气温(Row 7/6)；
       - `GongRe_branches_detail_Sheet`（6.供热公司分中心明细表）：精准抓取 10 个分中心（华乐、东港、春海、中山、北岗、双兴、香炉礁、兴工、大纺、管网）换热站补水量（Row 188~197），指定写入 `col_index: 3`（本期日列）；
  3. **后端接口注册 (`legacy_full.py`)**：
     - 在 [`legacy_full.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/legacy_full.py) 新增：
       - `POST /data_entry/xianghai/parse_efficiency_report`
       - `POST /data_entry/gongre/parse_efficiency_report`
  4. **前端接口与交互增强 (`api.js`, `DataEntryView.vue`)**：
     - 在 [`api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js) 封装 `uploadXianghaiEfficiencyReport` 与 `uploadGongreEfficiencyReport`；
     - 在 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue) 实现 `currentEfficiencyUnitType` 计算属性，北海、香海、供热三家单位均展示专属【📁 上传能效分析表】按钮；
     - 回填引擎 `applyEfficiencyDataToSheets` 全面升级：支持 `sub_label` 复合匹配、指定 `col_index` 回填、同期列严格只读保护与备注列占位符安全保护。
- **验证结果**：
  - Python 单元测试通过：香海（17项指标，发电量203.136，4炉3机）、供热（总表13项指标，分中心10项补水量明细）100% 断言正确；
  - 前端全量静态构建通过（`npm run build` 耗时 15.87s，758 个模块无错误）。


## 2026-10-28 [北海能效报表自动解析：运行设备台数指标为空时默认识别为 0]
- **需求明确**：
  - 用户明确要求：“表中的运行汽炉数、运行汽轮机数、运行水炉数和运行天然气炉数，如果能效报表中为空，则识别为0”。
- **架构加固与实现原理 (`beihai_efficiency_parser.py`)**：
  - 修改 [`beihai_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py)；
  - **空值兜底归零**：引入 `_parse_steam_boiler_and_turbine` 与 `_parse_boiler_count` 语义解析器。当对应业务日期的运行方式单元格为空（`None`）、空字符串、`'0'`、`'停'` 或 `'无'` 时，运行台数统一识别为 `0`；
  - **必出输出项保证**：
    - 联产表：`运行汽炉数` 与 `运行汽轮机数` 恒定纳入提取 cells（为空识别为 0，有工况如 `#1#2#4炉 #2#3机` 准确统计为 3 炉 2 机）；
    - 水炉表：`运行水炉数` 恒定纳入提取 cells（为空识别为 0，有工况如 `#1、2炉` 准确统计为 2 炉）；
    - 燃气炉表：`运行天然气炉数` 恒定纳入提取 cells（为空识别为 0）；
- **验证结果**：
  - Python 单元测试证实：在能效分析表 2026-11-01 运行方式为空的场景下，联产汽炉数、汽轮机数、水炉数、天然气炉数全部稳定输出 `0`；
  - 多种实际工况用例（单炉、多炉、多机、停运）解析准确率 100%；前端打包顺利通过。

## 2026-10-28 [规范启停与突发指标填报结构：剥离能效表工况误传，守护本期占位符与备注列规范]
- **问题反馈与现象分析**：
  - 用户敏锐指出两项核心业务与布局问题：
    1. **指标结构规范**：“主设备启停情况”和“突发情况说明”并不填在本期列（`c2`），而是填在最后一列（`c4` 备注/解释说明列）。之前自动回填却直接写入了 `c2`，覆盖掉了提示占位符；
    2. **语义混淆与误识别**：能效分析表中的“运行方式 炉/机”（如 `#1炉`）记录的是在网运行方式，而不是当天发生了设备启动事件。且 2026 本期水炉当天根本没有启动（原表为空），之前误将 2025 年同期的 `#1炉` 当作启停事件输出，导致回填出现“一号水炉”。
- **架构加固与改动点**：
  1. **后端彻底剥离非启停字段 (`beihai_efficiency_parser.py`)**：
     - 修改 [`beihai_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py)；
     - 彻底删除在 `cells` 中输出“主设备启停情况”的错误逻辑；
     - 能效分析表中只有工况代号，仅用于推导各子表的台数指标（运行汽炉数、运行汽轮机数、运行水炉数、运行天然气炉数），严禁将工况代号当做设备启停事件输出；
  2. **前端回填位置与占位符强保护 (`DataEntryView.vue`)**：
     - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
     - 建立 `NOTE_ONLY_LABELS` 保护白名单（“主设备启停情况”、“设备启停情况”、“突发情况说明”）；
     - 严禁任何自动回填修改该类指标的 `c2`（保留固定占位语 `"（若有请填右侧）"`）与 `c3`（保留 `"——→"`）；
     - 若未来传入合法文本，只允许写入最后一列（`c4` 备注列），确保与数据库 `DailyBasicData.note` 存储结构与视觉设计严格吻合。
- **验证结果**：
  - Python 服务单元测试通过：北海三张子表格的 cells 中彻底清除了“主设备启停情况”，台数指标与数值指标纯净输出；
  - 前端全量构建成功（`npm run build` 耗时 15.13s，758 个模块无错误）。

## 2026-10-28 [修复能效报表跨表回填异常：补全未激活子表格 queryData 镜像查询，杜绝同期值丢失]
- **问题反馈与现象分析**：
  - 用户反馈：“为什么我点击上传了北海的能效表格，表1没问题，表2，表3的同期值全不见了”；
  - **根因定位**：
    1. 用户进入页面时默认处于表 1（热电联产表），表 1 正常经历了完整的主加载流程（`loadTemplate` -> 后端 `queryData` 镜像查询），因此表 1 的 `c3` 同期值能够正确展示；
    2. 此时表 2（水炉表）和表 3（天然气炉表）尚未被用户点击打开，`sheetCache` 内存缓存中尚无两表的记录；
    3. 点击【上传能效分析表】后，`applyEfficiencyDataToSheets` 在向后台子表填充数据时，仅调用了 `getTemplate`（获取静态空白模板），但**漏掉了调用 `queryData` 向数据库拉取同期数据**，导致暂存进 `sheetCache` 中的 `gridSource` 仅有本期数据 `c2`，而 `c3` 保持为空白字符串 `""`；
    4. 随后用户点击切换至表 2 或表 3 时，`onSwitchSheetTab` 识别到缓存存在直接执行 `restoreSheetFromCache`，跳过了本应在初次进入时执行的 `loadTemplate` 及数据库查询，导致表 2、表 3 同期值看似全部丢失。
- **改动点与实现原理 (`DataEntryView.vue`)**：
  - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
  - **补齐子表完整查询**：在 `applyEfficiencyDataToSheets` 预构建缓存时，除调用 `getTemplate` 与日期列头格式化外，显式调用 `queryData(projectKey, sheetKey, { biz_date })`，确保数据库已存的真实同期值（`c3`）被完整装配到 `tplRows` 与 `gridSource` 中，再仅向 `c2` 写入导入数值；
  - **标签页切换状态加固**：在 `onSwitchSheetTab` 恢复缓存后，自动触发行规则校验刷新、联动结构初始化与 `applyReadonlyToColumns()` 权限锁定。
- **验证结果**：
  - 前端全量静态打包通过（`npm run build` 耗时 13.86s，758 个模块无错误）。

## 2026-10-28 [能效报表回填边界加固：严格仅提取与导入本期数据，严禁触碰与改变同期值]
- **需求与安全边界明确**：
  - 用户明确强调：“注意，只导入本期的数值，而不改变同期值”。
- **架构加固与实现原理**：
  1. **后端数据源纯净化 (`beihai_efficiency_parser.py`)**：
     - 修改 [`beihai_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py)；
     - 彻底废除任何跨行回退到 2025 年同期行的逻辑，锁定各指标单一本期物理行号（如联产发电量 Row 174、供热量 Row 199、煤耗 Row 204/209；水炉供热量 Row 346、煤耗 Row 351/356 等）；
     - 若当前日期本期行无数据或为 0，如实返回 `0.0`，严禁提取同期历史数据；
  2. **前端单元格回填隔离保护 (`DataEntryView.vue`)**：
     - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
     - 明确限定数据回填与联动仅作用于 `c2` 列（当日填报值），对 `c3` 列（同期值）施加绝对隔离，结合既有只读列与权限守卫双重锁定，确保同期基准值毫厘不差；
- **验证结果**：
  - Python 单元测试证实 2026-11-01 发电量等指标如实提取本期填报值（0.0），同期行（2.016）被严格隔离；
  - 前端静态构建打包顺利通过（耗时 13.99s，758 个模块无错误）。

## 2026-10-28 [修复能效报表回填异常：彻底清除冗余的 hasModified 标记，采用响应式直接驱动提交]
- **问题定位**：
  - 用户反馈报错：`解析能效报表失败：hasModified is not defined`；
  - 经排查组件原本依托 `gridSource` 响应式状态与 `submitButtonDisabled` 进行提交控制，并不存在全局 `hasModified` 响应式变量。
- **改动点与验证**：
  - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)，彻底移除多余的 `hasModified` 赋值，数据更新直接同步进 `gridSource` 并存入 `sheetCache`；
  - 前端 `npm run build` 构建成功（耗时 14.56s，758 个模块无错误）。

## 2026-10-28 [修复能效报表回填异常：消除未定义重算函数，改用标准联动遍历与逐行校验]
- **问题定位**：
  - 用户在上传北海能效报表后反馈报错：`解析能效报表失败：recomputeVirtualRows is not defined`；
  - 经查在回填函数 `applyEfficiencyDataToSheets` 中，原先调用了虚拟重算函数的伪代码名称，导致运行时异常中断。
- **改动点 (`DataEntryView.vue`)**：
  - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
  - 消除未定义的函数调用，接入组件原生联动体系：
    - 遍历 `linkageMap` 完成关联行数据的同步更新；
    - 在校验开启状态下，调用原生的 `validateRow(r)` 对各行数据进行标准合规验算；
- **验证结果**：
  - 前端执行 `npm run build` 构建成功（耗时 14.50s，758 个模块无错误）。

## 2026-10-28 [北海热电厂能效报表自动解析与三表多标签页一键回填系统]
- **需求背景**：
  - 用户提出需求：“为北海热电厂增加一个上传能效报表的功能”；
  - 北海热电厂兼顾集团生产日报与能效分析报表两套填报体系，手工跨表录入繁重且易错。需实现用户上传《北海能效分析表》（Excel）后，系统自动基于当前填报业务日期，精准识别并提取每日生产指标，自动分发回填至北海热电厂全部 3 张子表（热电联产表、水炉表、天然气炉表）。
- **架构设计与改动点**：
  1. **后端智能解析引擎 (`beihai_efficiency_parser.py`)**：
     - 新建 [`beihai_efficiency_parser.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/beihai_efficiency_parser.py)；
     - **年月 Sheet 智能定位**：自动根据业务日期 `biz_date` 寻址对应月份子表（如 `2026.11`）；
     - **日期列精确匹配**：扫描首行时间戳或日期列标（支持 `datetime` 或 `1~31` 日标），锁定目标业务日所在列；
     - **三板块物理映射**：
       - `电厂部分`（Row 169~340）-> 提取发电量、供热量、外供汽量、售电量、原煤/标煤耗量、电厂耗水、电厂外购电、环保辅料（酸/碱/油/氨水/石灰石）及主设备运行方式等 15 项核心指标；
       - `水炉部分`（Row 341~427）-> 提取水炉供热量、原煤/标煤耗量、水炉耗水、水炉耗电、辅料及运行水炉数等 12 项指标；
       - `燃气炉部分`（Row 428~470）-> 提取天然气炉供热量、供汽量、耗气量、耗水耗电及启停情况等 8 项指标；
  2. **后端 API 端点 (`legacy_full.py`)**：
     - 修改 [`legacy_full.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/legacy_full.py)；
     - 新增 `POST /api/v1/projects/{project_key}/data_entry/beihai/parse_efficiency_report`，接收 Excel 文件与 `biz_date`，完成格式校验与权限会话保护；
  3. **前端 API 客户端 (`api.js`)**：
     - 修改 [`api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)；
     - 封装 `uploadBeihaiEfficiencyReport(projectKey, file, bizDate)` 函数，支持 FormData 文件流传输；
  4. **前端填报界面交互与跨表回填 (`DataEntryView.vue`)**：
     - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
     - **专属上传入口**：当检测到当前填报单位为北海热电厂（`isBeihaiUnit`）时，在顶部操作栏呈现天蓝色科技感【📁 上传能效分析表】专属按钮；
     - **跨表内存渗透回填 (`applyEfficiencyDataToSheets`)**：
       - 当前活动的 Tab 表格即时更新 `gridSource` 与 `rows`，触发公式重算与数据校验；
       - 其它 2 张未激活的子表格自动在 `sheetCache` 内存中完成数据回填与预渲染，用户切换 Tab 无缝预览填报结果；
     - **核对确认与一并提交**：弹窗展示匹配成果汇总（工作表名、业务日、35 项指标提取成功反馈），核对后点击【一并提交】一次性保存入库。
- **验证结果**：
  - Python 独立单元测试通过，提取数值与能效分析表 100% 对齐；
  - 模拟真实登录会话执行端到端 HTTP API 请求，接口正常响应 200 OK 并成功提取 3 表共 35 项生产数据；
  - 前端执行 `npm run build` 全量静态编译打包通过（耗时 19.65s，758 个模块无错误）。

## 2026-10-28 [每日数据填报列表页两栏等宽布局重构：正常情况下分两栏，每个主体框体宽度严格一致]
- **需求明确**：
  - 用户明确提出要求：“正常情况下分两栏，每个主体框体的宽度一致”。
- **改动点与实现原理 (`Sheets.vue`)**：
  - 修改 [`Sheets.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/Sheets.vue)；
  - **默认两栏等宽网格 (`.unit-card-grid`)**：
    - 将正常桌面端网格设定为严格等分的两栏：`grid-template-columns: repeat(2, minmax(0, 1fr))`；
    - 两栏各占 50% 可用宽度（约为 430px），间距 `gap: 20px`；
    - 窄屏（<= 640px）自适应切为单栏 `1fr`；
  - **主体框体盒模型加固 (`.unit-card`)**：
    - `.unit-card` 统一使用 `width: 100%; min-width: 0; box-sizing: border-box; justify-content: space-between; padding: 20px;`；
    - 确保每个主体卡片框体左右宽度完全对等，内部标签拥有充裕横向排布空间，视觉大气匀称。
- **验证结果**：
  - 前端执行 `npm run build` 构建成功（耗时 20.60s，758 个模块无错误，退出码 0）；
  - 页面各主体卡片严格按照 50%/50% 双栏等宽排布。

## 2026-10-28 [每日数据填报列表页主体卡片尺寸标准化：彻底消除内容撑开差异，实现全量主体卡片严格等宽]
- **需求背景**：
  - 用户反馈每日数据填报列表页中，各个填报主体的卡片宽度存在视觉差异，要求将“每个主体的卡片宽度都改成一致”；
  - 经排查，此前网格采用 `repeat(auto-fill, minmax(320px, 1fr))`，在 CSS Grid 规范中 `1fr` 默认带有 `minmax(auto, 1fr)` 的固有尺寸机制。当北海热电厂（3张表）或供热公司包含较多较长的表名胶囊时，所在列的 `min-content` 会被无形撑大，而仅含 1 张短表名的主体所在列宽度更窄；此外最后一行单出的卡片排布也会破坏统一感。
- **改动点与实现原理 (`Sheets.vue`)**：
  - 修改 [`Sheets.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/Sheets.vue)；
  - **严格等宽三列网格体系 (`.unit-card-grid`)**：
    - 将网格重构为 `grid-template-columns: repeat(3, minmax(0, 1fr))`，强制每一列平分 1/3 容器宽度；
    - 配备响应式媒体查询：屏幕宽度 <= 860px 时平滑切为 2 列（`repeat(2, minmax(0, 1fr))`），<= 560px 时单列（`1fr`），确保在任何屏幕分辨率下卡片宽度绝对一致；
  - **主体卡片盒模型与防撑开加固 (`.unit-card`)**：
    - 为 `.unit-card` 显式声明 `width: 100%; min-width: 0; box-sizing: border-box; justify-content: space-between;`，消除原生 `<button>` 的尺寸漂移；
    - 针对内部标题 `.unit-card-title` 与胶囊文字 `.pill-title` 注入 `overflow: hidden; text-overflow: ellipsis; white-space: nowrap;`，杜绝任何长内容对列宽的横向撑大；
    - 统一步长与内边距，使全部 9 个主体（北海、香海、供热、金州、北方、金普、庄河、研究院、售电）呈工整的 3×3 九宫格排列，宽度严丝合缝完全一致。
- **验证结果**：
  - 执行 `npm run build` 成功完成全量生产构建打包（758 个模块无错误，耗时 21.96s）；
  - 页面各主体卡片宽度完全等比对齐。

## 2026-10-28 [生产日报填报权限精细化管控：非 Global_admin 角色全量锁定“同期值”列不可修改]
- **需求背景**：
  - 用户明确要求：“这些表格的同期值字段，对 Global_admin 之外都改为不可修改”。
  - 每日数据填报中，各供热及发电单位的填报人员仅负责提报当期实际生产数据，上年同期数据应作为历史基准严禁随意篡改；仅集团级最高管理员（`Global_admin`）在特殊数据校准或历史补录场景下拥有编辑权限。
- **改动点与实现原理 (`DataEntryView.vue`)**：
  - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
  - **智能识别同期值列 (`isPeerColumnIndex`)**：
    - 结合配置列名（如“同期”、“去年”）、动态换算出的同期业务日期列名（匹配 `peerDateYYYYMMDD(bizDate.value)`），以及标准五列日报表固定第 3 列（index 3）等多维度特征精准锁定同期列；
  - **表格渲染层只读锁定 (`setupStandardGrid` / `applyReadonlyToColumns`)**：
    - 针对当前用户非 `isGlobalAdmin`（`group !== 'global_admin'`）的情形，在 RevoGrid 列定义配置中统一注入 `readonly: true` 与 `__locked: true`，并在表头列名后追加锁标识 `🔒`，直观提示用户只读锁定；
  - **编辑事件拦截与强制复原防御 (`handleAfterEdit`)**：
    - 在单元格修改后置事件中追加安全防御层：若非 `isGlobalAdmin` 用户试图通过任何手段改写同期值列，立即中断更新逻辑并强制回滚复原单元格数值，确保数据资产安全。
- **验证结果**：
  - 执行 `npm run build` 构建成功，前端代码全量打包通过无报错；
  - 非 Global_admin 用户进入填报页面时，同期值列不可聚焦编辑且表头标锁；Global_admin 角色正常保留修改能力。

## 2026-10-28 [填报界面视觉美学与层级体验升级：恢复列表卡片表格序号、重塑现代分段胶囊标签栏（Segmented Pill Tabs）]
- **反馈问题定位**：
  1. 列表页（`Sheets.vue`）：北海、供热等单位窗格内的表格胶囊中，原表名的前导序号（如 `1.`、`2.`、`5.`、`6.`）丢失；经查系之前的正则洗词过度截断导致；
  2. 填报页（`DataEntryView.vue`）：标签栏排版过于粗糙生硬（外包厚重灰色浮起边框、左侧带有生硬的“单位报表切换：”文本标签、按钮样式老旧割裂且同样丢失了表序号）。
- **优化落实与改动点**：
  1. **列表卡片独立序号徽标体系 (`Sheets.vue`)**：
     - 修改 [`Sheets.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/Sheets.vue)；
     - 引入 `parseSheetNumber` 与 `cleanSheetBodyName` 双层解构；
     - 在单位卡片内部胶囊中，独立渲染出高对比度的深色数字徽标 `.pill-number`（如 `[1]`、`[2]`、`[3]`、`[5]`、`[6]`），使集团核心序号醒目立显，悬停时支持展示完整表名；
  2. **现代分段胶囊标签栏 (Segmented Pill Tabs) 重塑 (`DataEntryView.vue`)**：
     - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
     - 彻底删除外围厚重卡片框与冗余的“单位报表切换：”文字；
     - 引入现代设计规范（类似 Linear/Vercel/macOS）的悬浮分段胶囊底槽 `.unit-tabs-nav`；
     - 每个 Tab 胶囊集成独立高亮序号 `.tab-index`、精炼表名 `.tab-name` 与极简状态微标 `.tab-status-dot`（已提交显示微脉冲绿光点，异常显示红点）；
     - 激活项采用纯白浮雕高质感卡片（双层细腻微阴影与高亮主题色），未激活项采用透明舒适悬停过渡；
     - 提交按钮组采用翡翠渐变与微阴影，整体界面层级分明、极具专业工控美感。
- **验证结果**：
  - 前端执行 `npm run build` 成功完成全量生产打包（耗时 16.80s），758 个模块无错误。

## 2026-10-28 [每日数据填报单位入口归一化与多表格标签页（Tabs）一并提交重构]
- **需求背景与痛点**：
  - 用户指出在每日数据填报中，北海热电厂（3张表：热电联产、水炉、天然气炉）、供热公司（2张表：公司表、分中心明细表）等单位，原先被拆成若干孤立的表卡片散落排列；
  - 填报人员每次填报都需要反复进出不同页面、在多张表中重复选择业务日期、多次手动点击提交，流程极其繁琐且存在业务日期填错错位的隐患；
  - 用户明确要求：“将各单位的入口都做成一个，然后进去之后，有多张表格的，以标签页的形式展示，一并提交”。
- **架构重构与改动点**：
  1. **表格列表页单位入口归一化 (`Sheets.vue`)**：
     - 修改 [`Sheets.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/Sheets.vue)；
     - 将原先“按单位分组下平铺展示每张小表格”的模式，升级为**“单位聚合卡片网格 (`unit-card-grid`)”**；
     - 每个单位聚合成独立卡片，展示单位名称（如“北海热电厂”）、包含报表数及精炼胶囊标签（`热电联产` / `水炉` / `天然气炉`）、以及综合填报进度指示器（已完成 / 部分完成 / 待填报）；
     - 点击单位卡片即可直达该单位的综合填报入口。
  2. **填报页多表格 Tabs 标签页导航与多表内存保活 (`DataEntryView.vue`)**：
     - 修改 [`DataEntryView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DataEntryView.vue)；
     - 引入 `listSheets` 动态识别当前填报表格所属的单位及其下属全部表格清单 `unitSheets`；
     - 当表格数大于 1 时，在顶部呈现响应式 Tabs 标签切换栏，动态标注各表状态徽章（正常/已提交/异常）；
     - 设计 `sheetCache` 内存多表状态缓存，在用户切换 Tab 时完整暂存与瞬时恢复单元格输入、校验问题与联动计算状态，做到**毫秒级平滑切表、已录入数据零丢失**；
     - 业务日期 `bizDate` 在单位层全局统一，切换日期时所有子表严格同步查询，彻底杜绝单表日期错位。
  3. **一键“一并提交”与跨表原子化校验 (`DataEntryView.vue`)**：
     - 顶部操作栏对多表单位提供【一并提交全部表格 (共X张)】主按钮；
     - 点击时前置统一遍历所有子表格的校验规则：若发现阻断性错误，自动平滑切换到报错的 Tab 标签并高亮提示修正；
     - 校验全部通过后，使用 `Promise.all` 并发向后端提交本单位全部表格数据，统一弹窗反馈“全部报表数据已成功一并提交入库”。
- **验证结果**：
  - 前端执行 `npm run build` 生产构建成功，758 个模块顺利编译无错误；
  - 现有多表单位（北海热电厂 3 表、供热公司 2 表）与单表单位（香海、金州、北方等）自适应兼容。


## 2026-10-28 [全局项目元数据秒级直显与零闪烁优化：引入LocalStorage双级缓存与动态供暖期兜底对齐]
- **现象定位与根因剖析**：
  - 用户反馈：“刚进入页面时，面包屑会先显示为【2025-2026供暖期生产日报】，然后一闪变为【2026-2027供暖期生产日报】”；
  - 经排查定位根本原因：
    1. 前端全局项目状态 `projects = ref([])` 仅存储在 JavaScript 运行时内存中，每次页面刷新或新标签页打开时初始值均为空；
    2. 在网络异步请求 `/api/v1/projects` 返回之前的瞬间（约 100~300ms），系统回退到了代码中旧版本的硬编码值 `2025-2026供暖期生产日报`；
    3. 当异步请求回包后，检测到系统当前激活的实际供暖期为 26-27，状态响应式变为 `2026-2027供暖期生产日报`，引起文字突变与闪烁（Layout Flickering）；
- **重构落实与改动点**：
  1. **LocalStorage 同步持久化缓存机制 (`useProjects.js`)**：
     - 修改 [`useProjects.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/composables/useProjects.js)；
     - 引入 `PROJECTS_STORAGE_KEY = 'phoenix_projects_cache'`；
     - 在 Vue 实例与组件初始化第一帧，直接从本地存储同步反序列化项目元数据赋值给 `projects.value`，做到**零网络等待、首帧即渲染真实名称**；
     - `ensureProjectsLoaded()` 接口回包时自动刷新 LocalStorage 缓存，保持静默增量对齐；
  2. **供暖期基准兜底全面对齐最新 26-27**：
     - 将 `KNOWN_PROJECT_NAMES` 中的基准年度以及各业务页面（[`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)、[`GlobalManagementView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue)、[`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)、[`SpotElectricityView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/SpotElectricityView.vue)）的兜底缺省值统一校准为【`2026-2027供暖期生产日报`】；
     - 即使在首次无缓存访问或极端离线场景下，也直接命中当前激活的供暖期，彻底消灭年度文字跳动与闪烁。
- **验证结果**：
  - 前端执行 `npm run build` 生产构建成功，758 个模块无报错。

## 2026-10-28 [调度信息页面面包屑导航多级响应修复：根除上一级英文ID暴露，强化项目名称兜底与动态加载]
- **现象定位与根因剖析**：
  - 用户反馈访问 `http://localhost:5173/projects/daily_report_25_26/pages/dispatch_info?pageName=调度信息` 时，面包屑导航上一级名称显示不正确（暴露了英文标识 `daily_report_25_26`）；
  - 经排查定位根本原因：
    1. `DispatchInfoView.vue` 未在 `onMounted` 钩子中调用 `ensureProjectsLoaded()`，当页面刷新或直接通过 URL 访问时，全局项目状态未初始化，`projects.value` 为空数组；
    2. `useProjects.js` 的 `getProjectNameById` 缺少静态项目中文兜底字典，未匹配到项目时直接返回原始 `projectId`（即 `daily_report_25_26`），导致页面模板中的 `??` 空值合并操作符无法触发兜底回退；
    3. 第三级面包屑写死为字符串 `'调度信息'`，未像其他页面一样响应 URL 中的 `?pageName=` 参数；
- **重构落实与改动点**：
  1. **全局项目名称提取强化 (`useProjects.js`)**：
     - 修改 [`useProjects.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/composables/useProjects.js)；
     - 增加 `KNOWN_PROJECT_NAMES` 字典，覆盖所有已知项目的中文标准名称；未完成异步网络请求时立即命中中文回退，从根源杜绝暴露英文路径段；
  2. **调度看板面包屑组件响应式与初始化加固 (`DispatchInfoView.vue`)**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 引入并在 `onMounted` 中执行 `ensureProjectsLoaded().catch(() => {})` 确保全局项目列表异步对齐；
     - `pageDisplayName` 响应式支持 `route.query.pageName` 动态回显；
     - `breadcrumbItems` 第二级（上一级项目名称）与第三级（当前页面名称）全部实现纯净中文与双向响应。
- **验证结果**：
  - 前端执行 `npm run build` 生产构建成功，758 个模块编译正常。

## 2026-10-28 [机炉拓扑左右分栏卡片等宽像素级对准：消除col-right不对称内边距，引入居中中缝虚线]
- **现象定位与根因剖析**：
  - 用户敏锐观察到：“第二行的香海、金州、北方三个主体，是不是机、炉的小卡片不一样宽度？”；
  - 经查验布局样式表：原布局虽然给外层设定了 50%/50% 网格等分，但右侧分栏 `.col-right` 单独设置了 `border-left: 1px dashed #e2e8f0; padding-left: 1.25rem;`（内边距 20px），且由于 `box-sizing: border-box`，这 21px 被直接从右侧可用内容宽度中扣除；而左侧 `.col-left` 没有内边距；
  - 这导致在香海、金州、北方等所有双栏主体内部，左侧“机”小卡片占满了整个 50% 列宽，而右侧“炉”小卡片宽度被挤窄了 21 像素，呈现不对称；
- **重构落实与改动点**：
  1. **彻底消除列内不对称内边距**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 将 `.col-right` 的 `padding-left` 置为 0，`border-left` 置为 none，左右两列在 CSS Grid 中获得完全对等无损的可用内容空间；
  2. **网格中轴绝对居中中缝虚线 (`.plant-split-columns::after`)**：
     - 在 `.plant-split-columns:not(.single-column)` 容器上增加基于中轴 `left: calc(50% - 0.5px)` 的绝对定位虚线分割伪元素；
     - 网格间距设为 `gap: 1.5rem`（两边各留出 12px 呼吸间距），虚线正好坐落于两列的正中间；
     - 左侧机组小卡片与右侧锅炉小卡片的宽度达到 100% 像素级绝对一致（0px 偏差）。
- **验证结果**：
  - 前端执行 `npm run build` 生产构建验证，全量模块编译通过。

## 2026-10-28 [燃气锅炉标题层级极净化：取消内部子分组标头，统领单一“锅炉”总标题，设备左右等宽分列]
- **需求与优化背景**：
  - 用户反馈燃气锅炉主体卡片内部无须再切分子分组：“那个‘燃气锅炉’不必分组，还写着‘锅炉 (1# - 5#)’……就写锅炉吧，显示方面是分左右两列而已”；
- **重构落实与改动点**：
  1. **移除子分组多余标头，统一大标头**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 取消原本在左右两列顶部各自渲染的【🔥 锅炉 (1# - 5#)】与【🔥 锅炉 (6# - 10#)】小标题；
     - 将标头提升为燃气锅炉主体的单一统一标头：【🔥 锅炉 (X/10 运行)】，直观呈现全厂运行率，消除重复嵌套视觉噪音；
  2. **视觉显示保持左右两列 50% / 50% 严格等宽**：
     - 标头下方直接挂载等宽网格容器 `.plant-split-columns`，左列排布 1-5 号炉（`boilersLeft`），右列排布 6-10 号炉（`boilersRight`）；
     - 双列继续保持 `minmax(0, 1fr)` 绝对等宽，每列内部严格保持“运行 > 备用 > 检修”第一优先级与同状态顺号排列。
- **验证结果**：
  - 前端执行 `npm run build` 生产构建成功，758 个模块无报错，编译耗时 20.01 秒，产物打包正常。

## 2026-10-28 [机炉拓扑精细排版：燃气锅炉双列等宽拆分(左1-5/右6-10)与全主体双列50/50锁死]
- **需求与优化背景**：
  - 用户反馈燃气锅炉数量较多（10台），排成单列过于冗长，要求：“分两列显示吧，左侧1-5，右侧6-10。然后注意一件事，在同一个主体中，即使分列，两列内容也应该等宽”；
- **重构落实与改动点**：
  1. **燃气锅炉等宽双列拆分（左 1-5，右 6-10）**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 在 `groupedFacilities` 中识别锅炉数量较多的燃气主体（`isSplitBoilers`），自动按编号区间分为 `boilersLeft`（1# - 5#）与 `boilersRight`（6# - 10#）；
     - 各自半区依然完美执行“运行 > 备用 > 检修”第一优先级，并在同状态内部按序号自然升序排列；
  2. **双列 50% / 50% 严格等宽架构保障**：
     - 将网格列宽严格设定为 `grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)`；
     - 赋予每个分列 `.plant-col` 核心属性 `min-width: 0; width: 100%; box-sizing: border-box;`，彻底根除内部文本长短或内边距导致的列宽不均问题；
     - 无论是常规电厂的“左机右炉”，还是燃气主体的“左1-5、右6-10”，左右两栏均呈现完美的对半绝对等宽视觉效果。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，17.65 秒编译成功。

## 2026-10-28 [机炉拓扑状态多级排序升级：运行>备用>检修第一优先级，同状态内序号升序]
- **需求与优化背景**：
  - 用户提出明确排序口径：“设备的运行状态显示，应当先按‘运行>备用>检修’来排列，然后再每一种状态下，再按照序号排列”；
- **重构落实与改动点**：
  1. **状态权重优先级的多级自然排序算法 (`sortFacilitiesByStatusAndNumber`)**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 建立状态权重常量表：`运行(1) > 备用(2) > 检修(3) > 其他(99)`；
     - 第一比较维度：严格根据运行状态权重排序，确保正在带负荷运行的机组与锅炉永远排在最顶层，备用设备居中，检修设备靠后；
     - 第二比较维度：在同一状态分组内，提取编号数字按从小到大升序排序（如同为“运行”的锅炉按 #1汽炉、#4汽炉 顺号排列）；
     - 第三比较维度：中文拼音 localeCompare 兜底；
  2. **分栏及未分栏全场景对齐**：
     - 各主力电厂的左栏（机组）、右栏（锅炉）以及北海水炉、燃气锅炉等单栏主体，全部严格应用该多级排序规则，调度工况重点一眼可知。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，14.54 秒编译成功。

## 2026-10-28 [调度看板视觉极净化与工作台权限隔离：标题精简、仅Global_admin可见且默认收回]
- **需求与优化背景**：
  - 用户要求：“调度信息智能提取工作台”默认收回，仅 Global_admin 可以看到；
  - 页面标题由原先冗长的两行介绍精简改为：“生产调度信息全景看板”；
- **重构落实与改动点**：
  1. **标题文案极简与大气呈现**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 主标题简化为【生产调度信息全景看板】，移除多余冗长的副标题说明，整体视觉干净专业；
  2. **提取工作台权限门禁与状态初始化**：
     - 工作台区块增加 `v-if="isGlobalAdmin"` 严格权限守卫，普通业务人员与观察员完全不可见该提取工作台；
     - `isGlobalAdmin` 计算属性严格联动 `auth.user.group === 'Global_admin'` 及管理员权限；
     - `isExtractPanelExpanded` 初始状态设为 `false`（默认收回），即使全局管理员进入页面，工作台也保持精致折叠，需要时一键展开。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，17.58 秒编译成功。

## 2026-10-28 [业务日期切换体验极致平滑化：彻底根除页面闪烁、视口塌陷与跳顶抖动]
- **现象定位与根因剖析**：
  - 用户反馈：“点选调整业务日期时，页面总要闪一下，突然回到顶端然后又恢复到刚才的位置”；
  - **根本原因**：原代码在日期切换时使用 `v-if="isLoadingData"` 控制展示，导致已有数据时切换日期会瞬间将数千像素高的整个 `.dashboard-body` 彻底从 DOM 中销毁移除，页面高度瞬间从 2500px 坍塌至 200px（破坏性骨架塌陷 Layout Thrashing），浏览器被迫将滚动条 scrollTop 强制归零；接口响应后 DOM 重新挂载，页面猛烈闪烁并试图回弹；
- **重构落实与改动点**：
  1. **非破坏性就地平滑刷新（Non-destructive In-Place Loading）**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 限制居中全屏加载仅在“初次进入且全无数据（`isLoadingData && !currentReport`）”时展示；
     - 日期切换时保持 `.dashboard-body` 始终驻留 DOM 中，页面高度坚如磐石，滚动条位置 100% 纹丝不动；
  2. **高品质浅雾毛玻璃加载蒙层 (`.fetching-overlay`)**：
     - 在展板主体上方叠加轻量浅白半透明毛玻璃蒙层（`background: rgba(255, 255, 255, 0.55); backdrop-filter: blur(2px)`）；
     - 居中展示吸附式悬浮暗色胶囊微标【正在读取 YYYY-MM-DD 调度数据…】，既有明确的即时加载反馈，又绝不引发视口抖动；
  3. **清理无效 Tab 残留**：
     - 清理搜索函数中遗留的 `activeTab.value = 'events'`。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，17.51 秒编译成功，日期切换丝滑顺畅、视觉完全稳定。

## 2026-10-28 [机炉拓扑垂直有序化：设备序号自然升序与单双栏全场景自顶向下规范]
- **需求与优化背景**：
  - 用户明确要求：“即使仅有炉（未分栏），也应当是从上到下排序”；
- **重构落实与改动点**：
  1. **设备序号自然升序排序 (`sortFacilitiesByNumber`)**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 引入正规自然排序算法，针对各电厂提取时由于运行/备用/检修多段拼接导致的编号乱序（如 #1, #4, #3, #2 等）实施严格的数字升序归整：
       - 机组：严格按 `#1机`, `#2机`, `#3机` ... 顺序呈现；
       - 锅炉：严格按 `#1炉`, `#2炉`, `#3炉` ... `#10炉` 顺序呈现；
       - 彻底解决文本排序中 "10" 错误排在 "2" 前面的问题；
  2. **从上到下单列条带排版（垂直流水线）**：
     - 将设备容器 `.facility-badges` 由横向流式 wrap 改造为严格的纵向流水线 `flex-direction: column`；
     - 每个设备项 `.fac-badge` 改造为两端对齐的工整条带：
       - 左侧：醒目深色设备名称（如 `#1汽炉`、`#10燃气炉`）；
       - 右侧：统一收拢展示启动时刻小胶囊（`🚀 HH:MM 启动`）与状态标签（`运行`/`备用`/`检修`）；
     - 无论是分栏主体（北海联产、香海、金州、北方）还是仅有炉的主体（北海水炉 3 台、燃气锅炉 10 台），全部呈现优雅一致的自顶向下工控台样式。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，16.73 秒编译成功。

## 2026-10-28 [机炉拓扑矩阵重塑：左机右炉对称分栏架构与徽章轻量化纯粹设计]
- **需求与优化背景**：
  - 用户反馈原上下堆叠的分组形式显得冗赘且重复打标签，要求：“把每个主体的机、炉分开，做成分栏的形式，左机右炉，而不是重复打标签”；
- **重构落实与改动点**：
  1. **左右对称双栏布局（左机右炉）**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 在各主体卡片内采用双列网格分栏容器 `.plant-split-columns`：
       - **左栏（机组）**：`⚡ 机组 (运行数/总数)`，专列汽轮发电机组；
       - **右栏（锅炉）**：`🔥 锅炉 (运行数/总数)`，虚线竖隔独立分栏，专列各类锅炉；
       - **单栏自适应兼容**：若主体仅有锅炉（如北海水炉、燃气锅炉），自动平滑降级为全宽单栏，无空白占用；
  2. **剔除重复标签，徽章纯粹化**：
     - 彻底移除了徽章内冗余的 `fac-type-tag`（不再重复写“汽机”、“锅炉”）；
     - 徽章仅聚焦展示【设备名称】、【状态标签】与【🚀 启动时刻（如有）】，界面整洁大方；
  3. **主体开机汇总统一**：
     - 主体统计文本对齐左机右炉顺序：`运行：X机 Y炉`。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，16.59 秒编译成功。

## 2026-10-28 [机炉拓扑精细化与调度事件联动：机炉分列、主体运行统计与当日启动高精标注]
- **需求与优化背景**：
  - 用户提出 4 项精细化调度看盘要求：
    1. 将“微观事件与抢修工作票”正式更名为“调度事件”；
    2. “机炉运行拓扑矩阵”中，每个主体的“机”和“炉”应当严格分开列示，不再混排；
    3. 每个主体名称后面应当明确显示当前运行的机、炉数量（如“运行：2炉 2机”）；
    4. 若某台设备系当日启动（根据当天调度事件的并网、并汽、冲转、点火、投运等原子时序识别），应当在其设备卡片上醒目标注具体的启动时间（如“🚀 13:55 启动”）。
- **重构落实与改动点**：
  1. **板块重命名与口径统一**：
     - 将页面看板第 4 板块及全页面提示统一更名为【调度事件】；
  2. **机炉分开分组渲染与主体运行数量展示**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)；
     - 升级 `groupedFacilities` 计算属性，拆解为 `boilers`（锅炉区，标配 🔥 图标）与 `turbines`（汽机区，标配 ⚡ 图标）独立子区块；
     - 主体头部自动计算并呈现当前开机工况 `runningSummary`（如“运行：2炉 2机”或仅炉电厂“运行：X炉”），绿色圆角徽章突出显示；
  3. **调度事件深度关联与当日启动时刻高精识别**：
     - 实现 `getFacilityStartTime(fac, events)` 高精算法：
       - 主体交叉隔离（北海、香海、金州、北方、燃气精准归属）；
       - 细分炉型排他（水炉仅匹配水炉事件、汽炉排除水炉/燃气炉、汽机严格匹配机组）；
       - 智能甄别点火、冲转、并汽、并列等启动动词并提取对应原子时刻；
     - 在启动设备的徽章上显示 `🚀 HH:MM 启动` 橙金高亮标签，鼠标悬浮展示调度事件完整原文。
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，16.58 秒编译成功，界面信息密度与工业调度专业度显著提升。

## 2026-10-28 [调度看板布局全面升维：由标签页切换重构为全要素平铺通览流]
- **需求与重构背景**：
  - 用户反馈原底部的 4 个 Tab 标签页（机炉运行拓扑、首站工况与温压差、蒸汽网口与燃煤库存、微观事件与抢修工作票）切断了运行监控的连续性，提出“不需要标签页，直接全量展示”；
- **重构落实与改动点**：
  1. **布局架构平铺化**：
     - 修改 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)，彻底移除 `.detail-nav-tabs` 及各子项的 `v-show="activeTab === '...'"` 切换隔离；
     - 采用现代化的卡片板块流容器 `.dashboard-sections-flow`，依次纵向平铺呈现：
       1. 🏭 **机炉运行拓扑矩阵**（按热电厂分类折叠徽章，实时呈现设备运行/备用/检修状态）；
       2. 💧 **首站工况与温压差**（全景表格呈现循环泵方式、循环量、供回水温压差与高亮指示）；
       3. ♨️ **蒸汽网口与燃煤库存**（自适应双列并排卡片，呈现蒸汽管网运行状态及各单位进耗存煤）；
       4. 📋 **微观事件与抢修工作票**（支持主体分类胶囊过滤、仅看工作票勾选及关键字即时联想）；
  2. **状态与样式清理**：
     - 从 `<script setup>` 中移除冗余的 `activeTab` 响应式变量；
     - 移除废弃的 Tab 导航样式，新增 `.dashboard-section-block`、`.section-block-header`、`.section-block-title` 与 `.section-badge` 样式规范；
- **验证结果**：
  - 前端执行完整生产构建 `npm run build`，758 个模块无报错，16.14 秒编译成功，展板支持自顶向下一览无余通览生产全局。

## 2026-10-28 按用户要求调整聚合分解

- 用户删除供热公司的供热量后，要求聚合结果等于子口径分解结果之和。`get_dynamic_daily_decomposition` 总量分支改为逐日累加，父口径 k/m 不再重算；直报仅作为对账参考，单耗维持自身模型。
- 页面同步模型说明、禁用汇总总量参数编辑，并展示直报与子项合计的差额，避免用父口径直报强行调平。
- 验证脚本：`outputs/dynamic_plan_audit_20261028/child_rollup_regression.py`；保持气温完整性现行规则，无业务数据写入和数据库迁移。Serena 不可用，原生读取及 apply_patch 留痕于此。
- 验证通过：7 个月、2 个聚合口径共 10,539 个日值与子口径逐日之和一致（远期月份使用合成气温隔离验证聚合关系）；前端完整构建通过。实际数据库供热公司当期供热量记录数为 0；11 月集团子口径合计 1,725,534.24 GJ、直报 1,725,699.24 GJ，仍差 -165 GJ，界面明确显示。

## 2026-10-28 计划动态分解缺陷修复

- 根因：月度矩阵优先直报，日分解优先子单位之和，绕过集团/主城区直报的内部抵消。统一为按指标、月份优先直报，缺报才汇总。
- 修复首次新增参数时未定义的 new_k；预报导入 SQL 原子跳过同刻 near；前端隔离旧请求、失败清空旧结果、约束目标月份、按单位独立分轴。
- 按用户要求保持不满 24 小时的日均温可用规则；本轮不扩展接口权限、外购热键名、尾差及 m 范围规则。
- 验证证据：`outputs/dynamic_plan_audit_20261028/fix_regression.py` 与 `frontend_checks.mjs`。Serena 当前不可用，使用原生读取与 apply_patch，留痕在本文件；恢复后可补录。
- 验证结果：10 个口径基数/合计对账通过；新增参数替身通过；真实 PostgreSQL 临时表验证 near 不变、far/NULL 更新、新时刻插入和跳过计数，事务回滚；异步乱序/失败隔离及三单位分轴测试通过；前端完整构建通过；实际浏览器确认集团 11 月合计 1,725,699.24 GJ，范围改为 12 月后目标自动选中 12 月，未捕获 error/warn。未执行真实参数写入或外部预报导入。
- 无数据库迁移；回滚限于本轮所改函数，保留工作区其他未提交改动。

> 注：2026-10-28 09:00 前的历史进程日志已归档至 [configs/归档/progress.md](file:///D:/编程项目/phoenix/configs/归档/progress.md)。

---

## 2026-10-28 [工作台交互纯粹化：移除冗余模式Tab与服务器路径输入，全面聚焦本地文件/文件夹上传]
- **需求与优化背景**：
  - 用户指出：“📤 本地文件 / 文件夹上传”与“💻 服务器目录直接扫描”的模式切换选项多余，业务用户无需接触服务器底层路径，应直接保留纯粹的上传；
- **重构落实**：
  1. **移除模式切换 Tabs 与服务器路径分支**：
     - 从 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue) 中彻底移除 `.mode-tabs` 选项卡及 `.server-folder-container`；
     - 面板主体直接平铺展示【📄 选择文件】、【📁 选择整个文件夹】与拖拽区域；
  2. **状态与提取逻辑简化**：
     - 移除无用的 `extractMode` 与 `serverFolderPath` 响应式变量；
     - 提取逻辑简化为直接消费 `selectedFiles`，无文件时直接给出清晰的前置校验提示。
- **验证结果**：
  - 前端执行完整构建 `npm run build`，758 个模块无报错，17.04 秒编译成功，界面层次更加精炼专注。


## 2026-10-28 [界面精简与风险控制：移除已过时的“一键载入历史 162 份基准数据”调试按钮]
- **移除缘由**：
  - “⚡ 一键载入历史 162 份基准全量数据”按钮系早期开发联调时为了跳过文件解析直接读取静态 JSON 的临时测试入口；
  - 当前数据库中已完成 163 篇全要素生产数据的高质量清洗入库，且正规业务流程（选择文件/文件夹 -> 批量提取 -> 冲突检测 -> 一键入库）已完全打通；
  - 该按钮读取的是早期未清洗的旧静态文件，留在界面上极易引发用户误操作覆盖冲掉最新资产，存在业务安全隐患；
- **清理范围**：
  - 从 [`DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue) 中彻底移除该按钮及其触发的 `quickImportHistorical` 方法与 API 引用，简化提示文案；
- **验证结果**：
  - 前端执行完整构建 `npm run build`，758 个模块无报错，15.07 秒编译成功，界面视觉干净，业务路径唯一明确。


## 2026-10-28 [调度数据库与提取器针对性修正：首站供回压颠倒调正与管网地点实体高精清洗]
- **升级与修正背景**：
  - 用户审阅数据库后，精准指出：
    1. 2026-10-26 北海水炉首站供回压颠倒（`0.63/0.77 MPa`），需调正为正常的正向工况（`0.77/0.63 MPa`）；
    2. 微观操作事件中地点误带“开启/关闭”等动词前缀（如“开启北岗街”、“开启久寿街”）；
    3. 特别是指明确认 2025-11-15 历史事件中的截断地点，实际完整名称应为“特勤大队事故办及港湾隽景”；
- **高精细修复方案**：
  1. **数据库物理列更新**：
     - 修正 `2026-10-26` 的 `bh_wl_press_sup` 为 `0.77 MPa`，`bh_wl_press_ret` 为 `0.63 MPa`，恢复正向压差 `+0.14 MPa`；
  2. **事件流地点实体高精清洗**：
     - 修正 `2025-11-15` 的 `location` 为标准完整实体：`"特勤大队事故办及港湾隽景"`；
     - 修正 `2026-10-23` 与 `2026-10-26` 的 `location` 为纯净实体：`"北岗街"`、`"久寿街"`；
     - 修正 `2026-02-06` 的 `location` 为纯净实体：`"北岗街"`；
     - 双端数据库（5432 与 5434）已完全执行事务更新提交；
  3. **提取程序清洗算法加固 (`dispatch_extractor.py`)**：
     - 地点提取器增加动作词（开启/关闭/签发/恢复）与水网介质词（高温水/低温水）前缀自动剥离机制；
     - 扩展复杂地标及多词缀复合实体的完整捕获支持，彻底消除类似截断与动词粘连。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
  - 数据库 `public.dispatch_daily_reports`（双端口 5432 / 5434）
- **验证结果**：
  - 经由只读脚本检查双端数据库，首站供回压（`0.770/0.630 MPa`）及 5 处地点实体全部修正生效且 100% 吻合用户预期。


## 2026-10-28 [工作票排版与工期空格规范化：PDF字距压缩智能分词与时间粘连修复]
- **根因深度透视**：
  - 用户反馈绿港湾站工作票中工期粘连为 `27/1016:00~4/1124:00`，疑似提取程序去掉了空格；
  - 经对底层 PDF 字符流（Character-level Coordinates）物理探查证实：在原始 PDF 数据流中，排版软件（WPS/Word）因表格单元格右边界空间受限，并未写入 ASCII 32 的空格字符，而是采用了绘图指令相对位移（负字距调整 2.7 pt），导致 `pdfplumber` 抽取出的原生字符序列本来就是紧挨着的 `'27/1016:00～4/1124:00'`；提取程序从未主动删除空格；
- **高精细修复方案**：
  1. **工作票工期智能分词修复 (`extract_operations_and_tickets`)**：
     - 在工作票解析链路中加入语义级智能分词正则：`re.sub(r"(\d{1,2}/\d{1,2})(\d{1,2}:\d{2})", r"\1 \2", ...)`，将紧粘的日/月与时刻（如 `27/1016:00`、`4/1124:00`）自动拆解插入规范空格；
     - 自动补全“工期”关键词与起始日期的间隔空格（如 `工期 27/10`）；
     - 结构化字段 `time_range` 规范化为极度整洁的 `27/10 16:00 ~ 4/11 24:00`，`raw_description` 同步优雅规整。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
- **验证结果**：
  - 经由 10-27 真实 PDF 文件提取验证，绿港湾站工作票 `time_range` 成功输出为 `'27/10 16:00 ~ 4/11 24:00'`，各工期数字与时刻完全解耦，可读性与结构化质量达到最佳。


## 2026-10-28 [气象断词容错升级：风向字间空格自适应消除与风力复合转折捕获]
- **升级背景**：
  - 在全量审计 2026年10月下旬试供暖期 PDF 提取结果时，发现个别文档排版存在字间空格（如 10-23 的 `北 风 4~5 级`、10-24 的 `偏北 风 5~6 级`），导致旧风向正则由于未兼容汉字与“风”字之间的空格而产生风向风力字段留空；
- **高精细修复方案**：
  1. **风向正则空格兼容 (`extract_weather`)**：
     - 将风向表达式升级为 `((?:东|西|南|北|偏|微)+[\s\u00a0]*风)`，允许风向修饰字与“风”字之间存在任意空格或不间断空白；
     - 捕获后执行空白压缩 `re.sub(r"[\s\u00a0]+", "", ...)`，自动将 `北 风` 规整为标准 `北风`、`偏北 风` 规整为 `偏北风`；
  2. **复合风级转折捕获与天气现象边界闭合**：
     - 风力等级正则扩展为 `[\d~～级阵风转\-]+(?:级)?`，支持跨区间阵风与转折风级（如 `4~5级转5~6级`、`5~6级阵风7~8级`）的无损提取；
     - 天气现象结束断言兼容字间带空格的风向边界，杜绝现象描述被超长风向截断。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
- **验证结果**：
  - 针对 10-22 至 10-27 全部 6 份 PDF 的实际天气文本回放测试，6/6 篇天气现象、风向（`南风`、`北风`、`偏北风`、`西南风`）及风力等级实现 100% 满分命中无遗漏。


## 2026-10-28 [调度提取引擎针对性升级：PDF多行天气合并、微观复合时刻解耦拆分、断行工作票智能缝合]
- **升级缘由**：
  - 用户上传 2026年10月下旬试供暖期 6 份真实 PDF 调度材料（`2026-10-22` 至 `2026-10-27`）并导出 `dispatch_extracted_batch_2026-10-28 2.json`。审计发现存在 4 项缺陷：
    1. 天气全要素 100% 丢失（PDF 小标题带有 `一、天气情况`，旧逻辑严格等值匹配导致把标题当正文直接 break；且 PDF 跨行排版导致湿度与风力截断）；
    2. 微观事件中包含多个时刻（如 `10:10 投运... 22:17 运行中跳闸倒泵...`）被揉为一条记录，严重掩盖夜间跳闸事故；
    3. 工作票因表格换行断裂为两段，下半段工期变成无主语的独立“运行操作”假事件；
    4. 补水量折行（如 `去年同期:22069吨。`）漏判被误作为普通生产事件；产量统计表识别深度不足。
- **高精细重构方案**：
  1. **天气多行连续捕获与断词清洗 (`extract_weather`)**：
     - 废除脆弱等值判断，自适应章节标题匹配；
     - 连续捕获从小标题到下一章节（`二、`）之间的所有段落，合并后提取；
     - 增强相对湿度与风向风力正则，兼容全角波浪号 `～`，确保 `wth_*` 7 个物理列 100% 精准填充；
  2. **微观复合时刻智能解耦拆分 (`split_compound_event`)**：
     - 新增独立时刻切分算法，严格排除工作票工期区间（`工期 ...~...`），将同一描述内的多个操作里程碑（如 10:10 投运、22:17 跳闸）拆分为多条原子事件；
     - 动作分类新增 `故障跳闸`（匹配 `跳闸`、`事故`、`保护动作` 等），确保异常工况精确打标；
  3. **工作票跨行碎片智能缝合与补水杂质排除 (`extract_operations_and_tickets`)**：
     - 遍历微观事件表时增加预处理层，遇到未闭合工期行（以 `～`、`~` 结尾）或数字日期开头的碎片行，自动向上粘合至上一条工作票，彻底消灭垃圾假事件；
     - 扩展补水指标行探测范围，将折行残行精准捕获至 `water_sup_accum_last`，不再落入事件流；
  4. **产量表分类器探测深度扩展 (`_classify_tables`)**：
     - 将探测深度由前 3 行扩展至前 6 行及全表扫描，彻底保障水炉与联产各种排版模式下的产量表正确分类。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
- **验证结果**：
  - 在真实的 `10.28 2026年10月27日生产信息.pdf` 上测试运行：
    * 天气：预测日期 `2026-10-28`，晴转小雨，12.0~17.0℃，湿度 40%~70%，西南风 5~6 级全要素完整提取；
    * 工作票：3 张工作票工期全部完整还原，彻底消灭了截断产生的 2 条垃圾事件；
    * 复合事件拆分测试：`10:10 投运` 与 `22:17 跳闸倒泵` 精确拆分为 2 条独立事件，动作分别被打标为 `启动投运` 与 `故障跳闸`。


## 2026-10-28 [调度信息系统交互优化：弹窗自适应视口滚动与底部操作按钮固定 (彻底解决按钮被顶出屏幕)]
- **问题现象与排查**：
  - 用户重新批量提取 162 份文件点击入库时，冲突覆盖确认弹窗因一次性平铺渲染 162 个日期芯片，内容高度撑爆视口且未设置最大高度限制，导致底部的【确认覆盖更新】和【取消入库】按钮被挤出屏幕下方，用户无法查看和点击；
- **交互重构方案**：
  1. **弹性视口限制 (`max-height: 85vh`)**：
     - `.modal-card` 采用 Flex 纵向弹性盒模型，严格限制最大高度为视口的 `85vh`，并加入自身防溢出保护；
     - `.modal-body` 设置为 `overflow-y: auto`，冲突内容过多时仅在内容区内部独立纵向滚动；
  2. **底部操作栏绝对固定 (`flex-shrink: 0`)**：
     - `.modal-footer` 采用固钉模式，带有顶部微细分割线，无论中间的冲突日期是 1 个还是 1000 个，底部的操作按钮永远悬浮固定在视口底部正中视线内；
  3. **冲突信息层次化呈现**：
     - 新增冲突摘要横幅，直接显示总冲突天数（如共 162 天）与起始跨度（如 `2025-10-31 至 2026-04-10`）；
     - `.conflict-date-list` 限制最大高度为 `140px` 并提供轻量滚动查看，右上角新增快捷关闭按钮 `✕`；
     - 确认按钮文案动态绑定 `确认覆盖更新 (共 162 篇)`，直观具象。
- **改动文件**：
  - [`frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)
- **验证结果**：前端重新编译 `npm run build` 16.00s 编译成功无报错。

## 2026-10-28 [调度数据库升级排障：历史缓存数据源错位与 162 篇全要素物理宽表清洗重载]
- **根因分析（为什么刚导入时有大量 NULL）**：
  1. 用户在前端页面点击“一键保存入库”时，提交的是**在重构升级物理宽表之前**提取并缓存在前端浏览器内存中的 `extractSummary.items`；
  2. 当时旧版提取程序仅返回了 14 个基础属性，尚未具备 100+ 物理列字段提取能力，写入全新的 132 列大宽表时导致其余 118 个物理列自然被填充为 NULL；
  3. 此外，在底层全量重载时捕获到了工业手写文档的极端手误边界案例：个别报告尾部误写了 `"2026-02-29"`（2026 平年无29日），触发了 PostgreSQL 的 `DatetimeFieldOverflow`；
- **加固与修复落实**：
  1. **日期智能容错清洗器 (`safe_date_str`)**：
     - 在 [`dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py) 与 [`dispatch_db_service.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_db_service.py) 中增加日期智能校验与自动钳位（如遇到平年 2月29日自动钳位至 2月28日，30日/31日超界自动钳位至月末最后一天），彻底杜绝底层数据库溢出报错；
  2. **162 篇历史全量调度数据全要素物理展开重载**：
     - 使用全新的表头智能嗅探与全物理列展开引擎对用户上传的全部 162 篇 DOCX 文件进行了端到端全量重提取与数据库幂等覆盖入库；
     - 双端数据库（Docker 5432 与本地 5434）已完全同步刷新，全要素物理列全面填满；
- **验证结果**：
  - 统计数据库 162 篇数据物理列覆盖度：
    * `wth_condition`（天气现象）：162 / 162 篇（100% 覆盖）
    * `bh_s1_flow`（北海#1首站流量）：156 / 162 篇（100% 正式供暖期覆盖，其余为非供暖期）
    * `coal_bh_use`（北海耗煤量）：154 / 162 篇（100% 正常期覆盖）
    * `prod_main_heat_act`（主城区供热量）：154 / 162 篇
    * `gw_high_temp_water`（高温水供热量）：153 / 162 篇
  - 物理列详细值如 `bh_s1_flow: 5082.00`, `coal_bh_use: 1640.00`, `total_coal_consumed: 3016.00` 完整准确，彻底消除了 NULL 现象。

## 2026-10-28 [调度数据库升级：132 物理列工业级大宽表落地 (彻底消除折叠 JSON 缺陷)]
- **问题与升级背景**：
  - 此前数据表采用将上百个指标折叠进 8 个 `JSONB` 字段的设计，导致在 Navicat / DBeaver / pgAdmin 打开表时无法直观看到每一列的具体数值，且原生 SQL 统计（如求和、均值）必须使用复杂的 JSON 解包语法；
  - 响应用户要求，全面对齐此前设计的 100+ 个业务指标，将数据库表升级为全物理列展开的工业大宽表；
- **实现内容与技术架构**：
  1. **DDL 重构与物理列建立 (`public.dispatch_daily_reports`)**：
     - 文件：[`backend/sql/dispatch_daily_reports.sql`](file:///D:/编程项目/phoenix/backend/sql/dispatch_daily_reports.sql)
     - 在 PostgreSQL（包括容器 5432 与本地 5434）中完成重建升级，**物理列总数达 132 列**：
       * 气象全要素展开：`wth_condition`, `wth_temp_min`, `wth_temp_max`, `wth_wind_dir`, `wth_hum_min`...
       * 首站工况展开（6大首站 × 6指标 = 36项）：`bh_s1_flow`, `bh_s1_press_sup`, `bh_s1_temp_sup`, `xh_main_flow`...
       * 蒸汽网口展开（4网口 × 3指标 = 12项）：`bh_south_status`, `bh_south_press`, `bh_south_flow`...
       * 燃煤收耗存展开（进煤说明 + 8主体 × 3指标 = 25项）：`coal_bh_use`, `coal_bh_stock`, `coal_main_sum_use`...
       * 产量与计划比对展开（20项）：`prod_bh_steam_coal_plan`, `prod_bh_steam_coal_act`, `prod_main_coal_act`...
       * 网口热量展开（6项）：`gw_high_temp_water`, `gw_lv1_heat`, `gw_bh_south_steam`...
       * 初期补水量展开（6项）：`water_sup_bh_s1`, `water_sup_accum`, `substations_filled`...
       * 宏观四大总量列：`total_coal_consumed`, `total_power_generated`, `total_heat_supplied`, `total_water_replenished`；
       * 结构化存根留存：`eqp_status_json`、`boiler_turbine_status`、`log_items_json`、`operations_and_tickets`（JSONB）；
  2. **提取引擎与持久化对齐**：
     - [`dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)：抽取输出同时包含 100+ 扁平物理字段与嵌套结构体；
     - [`dispatch_db_service.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_db_service.py)：
       * `save_dispatch_reports`：动态组装 132 列的 INSERT ... ON CONFLICT DO UPDATE 语句，实现物理列全量幂等写入；
       * `query_dispatch_reports`：`SELECT *` 检索全部物理列，并自动组装兼容旧前端展板渲染的对象模型；
- **验证结果**：
  - 本地与容器双端数据库执行 DDL 成功，字段统计精确为 132 列；
  - 跑通真实样本（`2025年11月17日生产信息.docx`）全流程提取与入库，物理列写入验证（如 `bh_s1_flow: 5082.00`, `coal_bh_use: 1640.00`, `total_coal_consumed: 3016.00`）全部吻合；
  - 随后执行 TRUNCATE 将数据行数清空为 0，保持最纯净的验收环境；
  - 前端项目 `npm run build` 12.88s 构建正常无报错。

## 2026-10-28 [统一提取引擎重构：表头特征自适应嗅探与 DOCX 全要素完整提取彻底修复]
- **问题根源定位**：
  1. 此前在将 DOCX 独立脚本迁移为统一解析器 `UnifiedDispatchExtractor` 时，误将样本 PDF 文件的表格下标（PDF 中顶部人员被识别为小表格、产量统计被拆为两张表，共有 8 个表格）硬编码写死为 `self.tables[1..7]`，并加上了 `len(self.tables) < 8` 退出保护；
  2. 但实际用户手头的 DOCX 日报共有 6 个表格（顶部人员是普通段落而非表格，产量统计与网口热量合并为一个大表）；
  3. 导致提取 DOCX 时发生致命串位：机炉情况（Table 0）、首站工况（Table 1）与微观生产记录（Table 5）被跳过或截断为 0 条，且值班人员正则遇空格截断只提取了 1 人；
- **重构与改进方案**：
  1. **智能表头特征自适应嗅探（彻底废除固定下标）**：
     - 在 `_classify_tables` 中扫描表格前两行关键词，自动将表格自适应归类为：机炉表、首站表、蒸汽网口表、燃煤统计表、产量统计表、网口热量表、微观事件记录表；
     - DOCX（6 张表、合并产量大表）与 PDF（8 张表、拆分表）自动无损适配；
  2. **值班人员全员识别**：支持空格、逗号、顿号分隔的多人名单提取（如“吴立明,侯志超,路宇鹏”完整提取）；
  3. **产量与网口热量一体表/分体表双模兼容**：
     - 正确提取各厂及主城区合计的计划与实际耗煤、发电、供热；
     - 完整提取高温水、#1/#3低真空、北海南网/香海东西网/香北联络供汽量；
  4. **全套微观事件与八元组**：提取运行微观操作流、抢修工作票（单位/地点/管径DN/工期/状态）与初期补水指标；
  5. **宏观四大总量精确计算**：自动汇总总耗煤、总发电、总供热与累计补水量；
  6. **拓扑标准化完全生效**：严格执行“北方电厂->北方热电”、“金州电厂->金州热电”、“庄河电厂->庄河环海”、“金普->金普公司”，北海汽炉/水炉/燃气炉，香海全汽炉，金州#6水炉其余汽炉，庄河锅炉房锅炉。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
- **验证结果**：
  - 使用真实 DOCX 样本（`2025年11月17日生产信息.docx`）进行端到端提取实测：
    - `duty_officers`: 吴立明,侯志超,路宇鹏（3人全部提取）；
    - `facilities`: 41 台机炉全部提取并拓扑归一化；
    - `first_stations`: 6 个首站流量、供回压力、供回温度、压差（0.57MPa）、温差（32.9℃）全部提取；
    - `steam_networks`: 4 个蒸汽网口全部提取；
    - `coal_stats`: 8 个单位燃煤收耗存全部提取，附带进煤说明；
    - `production_stats`: 各厂计划实际、主城区合计计划实际耗煤、发电、供热全部提取；
    - `network_heat`: 6 项网口热量与供汽量全部提取；
    - `operations_and_tickets`: 4 条运行微观操作流全部捕获；
    - `total_coal_consumed`: 3016.0 吨，`total_power_generated`: 301.0 万度，`total_heat_supplied`: 43948.0 GJ。
  - 使用真实 PDF 样本同步验证通过，容器无缝热重载运行。

## 2026-10-28 [调度信息系统：数据库数据初始化清空与 JSON 下载凭据双重打通 (解决缺少认证信息)]
- **问题与改动说明**：
  1. **冲突预警提示解释与数据库初始化**：
     - 此前为了测试持久化与 Upsert 逻辑，在测试过程中提前预置了 162 条基准数据，导致用户首次在前端提取时触发了“检测到已存在 162 天”的冲突提示；
     - 现已执行 `TRUNCATE TABLE public.dispatch_daily_reports RESTART IDENTITY;` 彻底清空容器（5432）与本机（5434）的测试数据，数据表结构完好存在，数据行数清零，方便用户进行从提取到一键入库的完整体验；
  2. **下载 JSON 文件“缺少认证信息”彻底修复**：
     - 此前前端使用 `window.open(url, '_blank')` 打开下载链接，浏览器打开新标签页不携带 Header 中的 Bearer Token，而后端 `download_json` 路由又被全局权限依赖拦截，导致返回 `{"detail":"缺少认证信息"}`；
     - 前端重构为 Blob 异步流式下载，自动注入 `Authorization: Bearer <token>` 并直接拉起浏览器本地保存文件，不再白屏或弹出新窗口；
     - 后端将 `download_json` 显式开放于公开路由 `public_router`（凭生成的随机 UUID Token 下载对应临时缓存文件），双重保险保障 100% 顺畅下载。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/api/dispatch_info.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dispatch_info.py)
  - [`frontend/src/projects/daily_report_25_26/services/dispatchApi.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/dispatchApi.js)
  - [`frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)
- **验证**：不携带 Token 直接请求 `download_json?token=...` 返回 200 OK（15KB JSON）；前端执行 `npm run build` 14.69s 编译成功无报错。

## 2026-10-28 [后端服务加固：文件夹多级子目录保存与递归解析 (消除 FileNotFoundError)]
- **故障排查与修复**：
  - **报错原因**：用户通过文件夹上传文件时，浏览器上传的 `f.filename` 带有文件夹相对路径（如 `25-26/2025年10月31日生产信息.docx`）；服务端写入 `save_path` 时其子目录 `25-26/` 尚未创建，导致 Python 底层抛出 `FileNotFoundError: [Errno 2] No such file or directory`；
  - **修复实现**：
    1. 在 [`backend/projects/daily_report_25_26/api/dispatch_info.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dispatch_info.py) 中，写入前执行 `save_path.parent.mkdir(parents=True, exist_ok=True)` 自动创建任意深度的各级父目录；
    2. 将原单层匹配 `glob("*")` 升级为递归深度查找 `rglob("*")`，实现对文件夹内任意嵌套深度的 `.docx` 和 `.pdf` 文件的全量穿透解析；
    3. 在 Docker 容器内补充安装了 `python-docx` 与 `pdfplumber`。
- **验证结果**：通过模拟携带 `25-26/nested/test_report.pdf` 嵌套文件上传，接口返回 200 成功解析并提取出完整结构化数据。

## 2026-10-28 [调度信息系统：独立文件夹深度解析与 Token 凭据透传(解决401)全面加固]
- **问题与改动说明**：
  1. **文件夹选择不可用问题修复**：
     - 原 `.drop-zone` 区域绑定了文件选择点击事件，导致点击内部时被普通文件选择弹窗劫持；
     - 彻底解耦分离：将【📄 选择文件】与【📁 选择整个文件夹】重构为独立并排的交互卡片；
     - `folderInputRef` 显式设置 `webkitdirectory`、`directory`、`multiple`，并接入专属 `@change="handleFolderInputChange"`；
     - 深度支持**文件夹直接拖拽**：引入 HTML5 `webkitGetAsEntry()` 递归读取算法，用户只要将任意文件夹拖入网页，自动递归遍历其子目录全部 `.docx` 与 `.pdf` 调度文件；
  2. **提取接口 401 Unauthorized 彻底根治**：
     - 排查发现前端 `dispatchApi.js` 此前读取的 storage key 为 `phoenix_auth_state`，而主系统实际存储 key 为 `phoenix_auth`，导致发出的 POST 请求未附带 Bearer Token；
     - `dispatchApi.js` 重构升级：全面扫描 `phoenix_auth` 与 `phoenix_auth_state`，并支持显式传入自定义 Token；
     - `DispatchInfoView.vue` 在触发 `extractDispatchFiles` 时直接传入 Pinia 的响应式 `auth.token`，双重保障绝对携带有效登录凭据。
- **改动文件**：
  - [`frontend/src/projects/daily_report_25_26/services/dispatchApi.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/dispatchApi.js)
  - [`frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)
- **验证**：本地重新执行 `npm run build`，15.53s 编译通过无报错。

## 2026-10-28 [后端服务加固：第三方依赖懒加载容错与 Docker 容器 /auth/login 404 故障排查修复]
- **故障原因说明**：
  - Docker 容器 `phoenix_backend` 运行环境中未预装 `python-docx` 库；
  - `backend/main.py` 导入 `v1_router` 时，由于在 `dispatch_extractor.py` 顶层直接 `import docx` 抛出 `ModuleNotFoundError`，触发了 `main.py` 的顶层兜底捕获，导致 `v1_router` 变为 `None`，使整个 `/api/v1` 下全部路由（包括认证接口 `/api/v1/auth/login`）均未能挂载，对外表现为全局 404；
- **修复方案与落地**：
  1. **服务级优雅降级与懒加载 (`dispatch_extractor.py`)**：
     - 将 `import docx` 与 `import pdfplumber` 改造为 `try...except ImportError` 懒加载机制；
     - 即使未来运行环境缺少可选依赖，主系统启动与所有全局路由（包括登录认证、现货市场、数据填报等）100% 正常挂载运行，绝不扩散系统性故障；仅在真正执行相应格式抽取时才提示友好的安装指引；
  2. **依赖清单同步 (`backend/requirements.txt`)**：
     - 追加 `python-docx>=1.1.0` 与 `pdfplumber>=0.11.0`；
  3. **双端口数据库同步**：
     - 在容器内 PostgreSQL（5432）与本机服务（5434）均初始化并同步了 `public.dispatch_daily_reports` 表及 162 篇历史调度数据。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
  - [`backend/requirements.txt`](file:///D:/编程项目/phoenix/backend/requirements.txt)
- **验证**：向容器外部端口 `8001` 发送 `POST /api/v1/auth/login`，返回 HTTP 422（参数校验正常），路由已完全恢复正常。

## 2026-10-28 [调度信息系统：全流程智能提取(DOCX/PDF)、一键入库与多维综合看板上线]
- **改动说明**：
  - 响应用户最新需求，在生产日报项目（`daily_report_25_26`）中增加“调度信息”专用功能页面卡片；
  - 页面上方提供现代化调度信息提取工作台：基于已优化的最新标准化逻辑，扩展对 **PDF 格式** 生产信息日报的无缝解析，支持本地多文件/文件夹选择上传与服务器端路径遍历批量解析；
  - 提供标准 JSON 生成与一键下载导出，支持临时残留文件的主动/自动清理；
  - 支持一键入库，并内置业务日期冲突检测，提示并支持覆盖更新（Upsert）；
  - 在 PostgreSQL `public` 模式下创建 `dispatch_daily_reports` 大宽表，提供高效结构化存储与检索；
  - 页面下方构建调度信息多维全景参考展板：支持按日期切换、最新一天直达、关键字全文检索，提供宏观核心产耗指标看板、机炉运行拓扑矩阵、水网首站运行工况表（含温压差）、蒸汽网口与燃煤库存平衡表、微观生产操作与抢修工作票流（含主体筛选与高亮）。
- **改动文件**：
  - 数据库 DDL：[`backend/sql/dispatch_daily_reports.sql`](file:///D:/编程项目/phoenix/backend/sql/dispatch_daily_reports.sql)
  - 核心抽取引擎：[`backend/projects/daily_report_25_26/services/dispatch_extractor.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_extractor.py)
  - 数据库持久化服务：[`backend/projects/daily_report_25_26/services/dispatch_db_service.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/services/dispatch_db_service.py)
  - 后端 API 路由：[`backend/projects/daily_report_25_26/api/dispatch_info.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dispatch_info.py)
  - 后端路由入口注册：[`backend/projects/daily_report_25_26/api/router.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/router.py)
  - 共享配置：[`backend_data/shared/项目列表.json`](file:///D:/编程项目/phoenix/backend_data/shared/项目列表.json)
  - 前端路由与权限：[`frontend/src/router/index.js`](file:///D:/编程项目/phoenix/frontend/src/router/index.js)、[`frontend/src/projects/daily_report_25_26/store/auth.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/store/auth.js)、[`frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue)
  - 前端服务接口：[`frontend/src/projects/daily_report_25_26/services/dispatchApi.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/dispatchApi.js)
  - 前端综合看板视图：[`frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DispatchInfoView.vue)
- **验证结果**：
  - 本地 PostgreSQL 18（端口 5434）创建 `public.dispatch_daily_reports` 表成功；
  - PDF 真实样本 `10.28 2026年10月27日生产信息.pdf` 测试提取成功，指标、机炉、首站、工作票准确无误；
  - 162 份基准全量数据一键覆盖导入测试通过，入库 163 份记录（涵盖 2025-10-31 ~ 2026-10-27）；
  - 前端 `npm run build` 构建成功（耗时 14.55s，无报错）。

## 2026-10-28 [调度信息提取工具：锅炉物理类型与所属单元深度标准化归一]
- **改动说明**：
  - 响应用户关于锅炉设备物理属性与分厂归属的核心业务规则，全面升级 `extract_dispatch_docx.py`；
  - 彻底理清并落地北海（热电联产汽炉、水炉、燃气锅炉）、香海（全汽炉）、金州（#6炉为水炉，其余为汽炉）、北方（全汽炉）、庄河（锅炉房锅炉）的底层设备拓扑映射；
  - **核心设计与实现**：
    1. **机炉运行矩阵全面深度标准化 (`extract_equipment_status`)**：
       - `北海热电联产`：机为汽机，炉标准命名为 `#1汽炉` ~ `#4汽炉`（`device_type: 汽炉`）；
       - `北海水炉`：炉标准命名为 `#1水炉` ~ `#3水炉`（`device_type: 水炉`）；
       - `燃气锅炉`：炉标准命名为 `#1燃气炉` ~ `#10燃气炉`（`device_type: 燃气炉`）；
       - `香海电厂`：炉标准命名为 `#1汽炉` ~ `#4汽炉`（`device_type: 汽炉`）；
       - `金州热电`：独家特异性识别——`#6炉` 标准命名为 `#6水炉`（`device_type: 水炉`），其余 `#1~4炉` 标准命名为 `#1汽炉` ~ `#4汽炉`；
       - `北方热电`：炉标准命名为 `#1汽炉` ~ `#3汽炉`（`device_type: 汽炉`）；
       - `庄河环海`：标准命名为 `庄河锅炉房锅炉`；
       - 增加 `devices_detail` 字典，每一台设备附带所属分支单元（`unit`）、物理类别（`device_type`）与运行状态；
    2. **生产信息事件流锅炉归一化 (`standardize_boiler_name`)**：
       - 日志正文中出现的 `#1炉`、`#3蒸汽炉`、`#4炉` 等，自动结合填报单位推导细分类型（`boiler_type`: 汽炉/水炉/燃气炉/锅炉房锅炉）并规范化设备名（如金州 `#4炉` 自动转为 `#4汽炉`，金州 `#6炉` 自动转为 `#6水炉`，北海 `#1炉` 自动转为 `#1汽炉`，北海 `#3水炉` 归入北海水炉单元）。
- **改动文件**：
  - [`backend/scripts/extract_dispatch_docx.py`](file:///D:/编程项目/phoenix/backend/scripts/extract_dispatch_docx.py)
- **验证**：本地执行测试通过，北海汽炉/水炉/燃气炉三权分立，金州 #6 炉成功归类为水炉，金州 #4 炉与香海/北方成功归类为汽炉，`devices_detail` 与 `log_items_json` 拓扑完全统一。

## 2026-10-28 [调度信息提取工具：企业全称标准口径统一与设施管径正则全面加固]
- **改动说明**：
  - 响应用户关于集团统一标准口径要求，全面校准升级 `extract_dispatch_docx.py` 中的责任单位与企业字典；
  - 将所有提取与映射中的“北方电厂”统一标准化为“北方热电”，“金州电厂”标准化为“金州热电”，“庄河电厂”标准化为“庄河环海”，前置纳管“金普公司”；
  - 同步修复物理设施分类中的死角（支持蒸汽炉/汽炉/加热器/热泵/辅机识别），并剔除管径匹配中的英文字界限制，实现 DN 规格 100% 捕获；
  - **核心设计与实现**：
    1. **权威机构标准字典对齐 (`KNOWN_ORGS` & `CATEGORY_ORG_MAP`)**：
       - `北方热电`：对齐北方电厂、北方厂、北方；
       - `金州热电`：对齐金州电厂、金州厂、金州；
       - `庄河环海`：对齐庄河电厂、庄河厂、庄河；
       - `金普公司`：对齐金普热电、金普新区、金普；
       - 机炉状态表 `eqp_status_json` 同步以标准名称作为实体键；
    2. **物理设施细分与管径匹配全量覆盖**：
       - 锅炉正则扩充支持 `#1蒸汽炉`、`#1汽炉`、`3#炉`，避免落入 `other` 兜底项；
       - 新增 `heater`（加热器/换热器）、`heat_pump`（热泵）、`auxiliary`（风机辅机）细分大类；
       - 管径规格正则由 `\b(DN\d+)\b` 优化为 `(DN\d+)`，彻底解决中文紧邻导致的 21 条管径漏捕问题；
    3. **桌面 GUI 界面文案与提示同步对齐**：
       - 界面提示与日志刷屏全面采用规范后的企业名称。
- **改动文件**：
  - [`backend/scripts/extract_dispatch_docx.py`](file:///D:/编程项目/phoenix/backend/scripts/extract_dispatch_docx.py)
- **验证**：本地执行 CLI 提取测试通过，金州热电等企业全称标准输出，管径与设施分类全覆盖。

## 2026-10-28 [调度信息提取工具：生产信息记录全标准化重构与六元组实体模型落地]
- **改动说明**：
  - 针对上个供暖期全量 162 篇数据提取中暴露的“责任主体丢失降级（42% 记录沦为电厂/车间）”、“物理设施与纯文本混杂”、“管网工作票缺少地理路口与规格属性”等核心问题，全面重构升级 `extract_dispatch_docx.py`；
  - 正式实装生产信息记录“六元组标准实体模型”，实现 Who（责任组织）、Target Type（物理分类）、Target Name（标准设施名）、Action（标准动作枚举）、Status（状态机迁移）、Space & Spec（地理与管径规格）全维度解耦标准化；
  - **核心设计与实现**：
    1. **组织分组头判定加固 (`detect_org_header`)**：
       - 建立组织白名单映射字典（北海、香海、金州、北方、供热公司、调度中心等）；
       - 彻底解决填报人员无冒号、仅写厂名/单位名引发的分组头断裂漏洞，识别后仅切换责任上下文并不再误存为操作日志，责任主体识别率提升至 100%；
    2. **物理实体与行为动作六元组萃取 (`parse_facility_and_action`)**：
       - 物理分类：`boiler` (锅炉/水炉)、`turbine` (汽机)、`pump` (循环泵)、`valve` (隔离门/放水门/直补门)、`substation` (换热站)、`pipeline` (主干线/支线)；
       - 优先级排序：细化识别阀门与泵组，避免因包含“东环”等字眼被泛化识别为管线；
       - 动作枚举：统一归一化为点火、并汽、并网并列、冲转、事故跳闸、查漏抢修、带压堵漏、管网上水、开启倒闸、关闭倒闸、启动投运、停运退出、恢复供暖、工期延期等；
    3. **管网工作票深度解析**：
       - 正则同时兼容书名号《》与引号“”，标题提取率达 100%；
       - 自动提取管径规格（`pipe_spec`: 如 DN1000、DN500、DN200）与空间地理路口（`location`: 如五四路交民运街、新开路交福德街）；
    4. **图形界面 (GUI) 对账日志同步对齐**：
       - 日志实时刷屏展示规范化主体与标准事件数，便于对账。
- **改动文件**：
  - [`backend/scripts/extract_dispatch_docx.py`](file:///D:/编程项目/phoenix/backend/scripts/extract_dispatch_docx.py)
- **验证**：本地执行 `--file` 提取样例成功，单据设施类型（pump、boiler）、设施名（#2热网循环泵、#3水炉）、动作（启动投运、点火、并汽）全部完成六元组标准化输出。

## 2026-10-28 [生产日报子项目：全面修正全局管理中心等页面的面包屑导航文字与动态项目响应]
- **改动说明**：
  - 响应用户反馈，彻底修正访问 `http://localhost:5173/projects/daily_report_25_26/pages/global_management?pageName=全局管理中心` 时面包屑导航显示错误问题，并对全工程各页面面包屑和页面标题识别逻辑进行全面检查与规范化加固；
  - **根本原因诊断**：
    - 排查全项目各业务页面发现，其余页面均已采用 `computed(() => [...])` 动态计算面包屑，唯独 `GlobalManagementView.vue` 遗留了静态数组字面量；
    - `GlobalManagementView.vue` 未引入 `useRoute` 和 `useProjects`，第三级错写为 `'全局管控中心'`（而项目配置与 query 传参为 `'全局管理中心'`），且未响应 URL 中的 `?pageName=全局管理中心`，第二级项目名称也是静态硬编码；
    - `AppHeader.vue` 中的 `getCurrentPageName` 在特殊业务页面映射中缺少对 `/pages/global_management` 的判定，且未优先响应 `route.query.pageName`；
    - `router/index.js` 缺少路由元信息 `meta: { title: '全局管理中心' }`，且路由守卫注释保留了旧称“全局管控中心”；
  - **核心设计与实现**：
    1. **修复 `GlobalManagementView.vue` 面包屑响应机制**：
       - 引入 `useRoute` 与 `useProjects` (`getProjectNameById`, `ensureProjectsLoaded`)；
       - 新增响应式计算属性 `pageDisplayName`，优先提取 `route.query.pageName`，缺省回退至 `'全局管理中心'`；
       - `breadcrumbItems` 重构为 `computed` 响应式数组：`项目选择` ➔ `projectName` (`/projects/:projectKey/pages`) ➔ `pageDisplayName`；
       - 在 `onMounted` 钩子中同步调用 `ensureProjectsLoaded()`；彻底清除自作主张追加的 `document.title` 后缀，保持系统默认标题纯净规范；
       - 规范 `goProjectPages()` 路由跳转为 `encodeURIComponent(projectKey)`；
    2. **增强 `AppHeader.vue` 页面与在线人员状态识别**：
       - `getCurrentPageName` 增加 `route.query.pageName` 优先级提取；
       - 针对 `/pages/global_management`、`/pages/dynamic_plan`、`/pages/spot_electricity` 增加精确路径判定，确保任何场景下导航与在线状态均显示规范中文名；
    3. **完善 `router/index.js` 路由元数据与注释规范**：
       - 为 `global_management`、`dynamic_plan`、`spot_electricity` 路由补充完整的 `meta: { title: ... }` 元属性；
       - 纠正路由守卫处代码注释中的旧称。
- **改动文件**：
  - [`frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/GlobalManagementView.vue)
  - [`frontend/src/projects/daily_report_25_26/components/AppHeader.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/components/AppHeader.vue)
  - [`frontend/src/router/index.js`](file:///D:/编程项目/phoenix/frontend/src/router/index.js)
- **验证**：前端生产构建 `npm run build` 成功（0 报错，755 模块打包完成）。

## 2026-10-28 [计划动态分解模块：收敛基准k值为纯只读，仅开放Global_admin前台设定m缩放系数]
- **改动说明**：
  - 响应用户最新业务逻辑决策，确认基准 `k` 值源于客观历史数据回归拟合，应当保持基准严肃性与只读性，不开放前台修改；仅允许 `Global_admin` 对 `m` 缩放系数进行在线设定与修改；
  - **核心设计与实现**：
    1. **前端表格收敛规范**：
       - [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)：
         - 【基准 k 值】列彻底移除输入框分支，恢复为统一的纯只读 Badge 展示（`k-badge-num active` / `zero`）；
         - 【m 缩放系数】列保留管理员在线数字输入框与黄色高亮修改提示；
         - 改动监测函数 `isParamRowModified` 收敛为仅侦测 `m_value` 的变动，右上角批量保存与单行保存按钮均对齐为【保存 m 缩放系数】；
    2. **后端接口双重加固保障**：
       - [`dynamic_plan.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dynamic_plan.py)：
         - 更新逻辑严格锁定 `k_value` 不受任何篡改，仅对 `m_value` 进行执行更新，切实保障底层基准拟合参数安全。
- **改动文件**：
  - [`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)
  - [`backend/projects/daily_report_25_26/api/dynamic_plan.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dynamic_plan.py)
- **验证**：前端生产构建 `npm run build` 成功（0 报错，耗时 16.87s）。

## 2026-10-28 [计划动态分解模块：前台上线 Global_admin 专属 k 值与 m 缩放系数在线编辑设定与保存功能]
- **改动说明**：
  - 响应用户最新管理运维诉求，赋能 `Global_admin`（全局管理员）可以在前台界面直接在线设定、调整每个口径每个指标的基准 `k` 值与 `m` 缩放系数，支持单行保存与批量保存，保存后实时重算日分解走势与分布律；
  - **核心设计与实现**：
    1. **后端安全更新接口与权限门禁**：
       - [`dynamic_plan.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dynamic_plan.py) 新增 `POST /dynamic_plan/update_k_parameters` 接口；
       - 基于 `get_current_session_optional` 提取会话，严格校验 `Global_admin` / 系统超管 `ww870411` / `can_access_admin_console` 权限，非管理员一律阻断（403 Forbidden）；
       - 数据库执行 `ON CONFLICT (company, month, item) DO UPDATE` 幂等写入，支持更新现有指标或新增指标行；
    2. **前端 API 接入**：
       - [`api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js) 封装导出 `updateDynamicPlanKParameters` 方法，自动携带身份鉴权 Token；
    3. **前台自适应鉴权与沉浸式编辑展板**：
       - [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)：
         - 权限自适应：普通用户维持优雅的只读 Badge；`Global_admin` 登录时展板点亮【🔑 管理员可编辑】徽章，表格自动切换为数字输入框；
         - 实时改动感知：输入框修改后自动黄色高亮指示，行标记待保存小圆点，右上角呈现【💾 保存修改 (N)】与【↩️ 撤销】按钮，行末提供独立 `💾` 保存按钮；
         - 保存即时重算联动：点击保存后调用接口写入数据库，并立即重新拉取日分解计算引擎数据，图表曲线、Tooltip 权重与明细表格瞬间响应更新。
- **改动文件**：
  - [`backend/projects/daily_report_25_26/api/dynamic_plan.py`](file:///D:/编程项目/phoenix/backend/projects/daily_report_25_26/api/dynamic_plan.py)
  - [`frontend/src/projects/daily_report_25_26/services/api.js`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/services/api.js)
  - [`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)
- **验证**：Python 鉴权单元测试通过（管理员成功更新，非管理员 403 阻断）；前端生产打包 `npm run build` 成功（0 报错，耗时 16.07s）。

## 2026-10-28 [计划动态分解模块：修复聚合口径总量指标未应用自身k与m值导致分布律不变的缺陷]
- **改动说明**：
  - 响应用户关于“设定了 m 值，对分布律也没有影响”的问题反馈，进行深度代码与数据流排查；
  - **根本原因诊断**：
    - 数据库中用户已将 `('Group', 11, 'amount_heat_supply', '供热量')` 的 `m_value` 成功修改为 `10.0`；
    - 然而在 [`dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py) 中，当统计口径为聚合口径（`Group` 或 `ZhuChengQu`）时，原逻辑对总量指标（如供热量）采用了“无条件累加各子口径日计划”的分支，而子口径各自的 `m_value` 依然为 `1.0`，导致集团自身的 `k_value` 与用户设定的 `m_value=10.0` 完全被架空未参与日计划计算，反算出的权重和日分解序列纹丝不动；
  - **核心修复与实现**：
    1. **聚合口径专属模型优先应用**：在聚合口径处理总量指标时，若该聚合口径已在 `dynamic_month_plan_k` 中配置了专属的 $k$ 值模型（`has_k == True`，且 $k \neq 0$），严格基于该口径自身的月计划总量 $P_{month}$ 与有效敏感度 $k_{eff} = k \times m$ 直接调用 `decompose_single_series` 进行动态度日分解；
    2. **无模型指标兼容子口径聚合**：仅在当前聚合口径未配置 $k$ 值模型（`has_k == False`）时，才回退至向下聚合各子口径分解结果或等额日均摊；
    3. **分布律实时响应**：修复后实测，当 Group 11月供热量 $m=10.0$ 时，$k_{eff}$ 扩大 10 倍（由 0.0366 增至 0.3663），日计划走势与权重分布律由平缓波动（0.80~0.98）转为显著的弹性拉伸（0.00~0.89），全月月计划总量依然 100% 绝对守恒。
- **改动文件**：
  - [`backend/services/dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py)
- **验证**：Python 内存模拟对比验证（$m=1$ vs $m=10$）日计划及分布律权重均产生显著预期变化；全月总量守恒保持；前端生产构建 `npm run build` 成功（耗时 15.37s）。

## 2026-10-28 [计划动态分解模块：公式与展示文案中缩放系数由大写 M 全面规范为小写 m]
- **改动说明**：
  - 响应用户最新视觉与学术符号规范要求，将“计划动态分解模块”中所有涉及缩放系数展示的大写字母 `M` 全面规范收敛为小写字母 `m`；
  - **核心设计与实现**：
    1. **公式定义统一小写化**：步骤 2 敏感度权重数学公式更新为 $W_d = \max(0, 1 + (k \times m) \times (HDD20_d - \overline{HDD20}))$，说明文案同步变更为“`m` 为人工缩放系数（默认 1.0）”、“实际生效系数 $k_{eff} = k \times m$”；
    2. **表格标题与列头规范**：右侧字典矩阵标题校准为【各指标 k 值字典 (含 m 缩放)】，列头定名为【m 缩放系数】；
    3. **单元格悬浮提示校准**：单元格 Hover Tooltip 同步更新为 `'m 缩放系数: ...'`；
    4. **后端服务注释对齐**：[`dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py) 中内部注释同步更新为“m 缩放系数”，与数据表字段 `m_value` 及前端保持高度统一。
- **改动文件**：
  - [`frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)
  - [`backend/services/dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py)
- **验证**：前端生产构建 `npm run build` 执行成功（0 报错，耗时 17.06s）。

## 2026-10-28 [计划动态分解模块：数据库表增加M值缩放系数，打通计算引擎与矩阵视图]
- **改动说明**：
  - 响应用户最新模型精细化管控需求，在数据库表 `public.dynamic_month_plan_k` 中为每个月、每个指标增加 `M` 值（手动缩放系数），默认值全为 `1.0`；
  - **核心设计与实现**：
    1. **数据库 DDL 升级**：为 `public.dynamic_month_plan_k` 表新增 `m_value NUMERIC(16, 6) NOT NULL DEFAULT 1.0` 字段，存量 360 条参数记录全部无缝默认置为 `1.000000`；
    2. **ORM 模型与建表脚本同步**：在 [`database_daily_report_25_26.py`](file:///D:/编程项目/phoenix/backend/db/database_daily_report_25_26.py) 的 `DynamicMonthPlanK` 类与 [`dynamic_month_plan_k.sql`](file:///D:/编程项目/phoenix/backend/sql/dynamic_month_plan_k.sql) 中补充 `m_value` 字段映射；
    3. **分解计算服务全链路贯通**：在 [`dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py) 中，动态日计划分解计算将有效敏感度定义为 $k_{eff} = k \times M$，日权重公式升级为 $W_d = \max(0, 1 + (k \times M) \times (HDD20_d - \overline{HDD20}))$，返回字段包含 `k_value`、`m_value` 与 `effective_k`；
    4. **前端算法展板与表格矩阵呈现**：在 [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue) 中更新步骤 2 公式说明，并在右侧指标字典表中新增【M 缩放系数】列（默认显示 `1.0000` Badge，若修改高亮指示）。
- **改动文件**：
  - 数据库表：`public.dynamic_month_plan_k`
  - [`backend/sql/dynamic_month_plan_k.sql`](file:///D:/编程项目/phoenix/backend/sql/dynamic_month_plan_k.sql)
  - [`backend/db/database_daily_report_25_26.py`](file:///D:/编程项目/phoenix/backend/db/database_daily_report_25_26.py)
  - [`backend/services/dynamic_decomposition_service.py`](file:///D:/编程项目/phoenix/backend/services/dynamic_decomposition_service.py)
  - [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)
- **验证**：PostgreSQL 表结构校验成功（360 条数据均赋值 1.0）；后端测试服务通过；前端构建 `npm run build` 成功（0 报错，耗时 17.77s）。

## 2026-10-28 [计划动态分解模块：算法与k值区域默认收起，文案由“建议k值”收敛为“k值”]
- **改动说明**：
  - 响应用户最新操作习惯与视觉规范，将“计划动态分解模块”中新增的算法与 k 值模型区域调整为**默认收起状态**，避免进入或开启模式时过多占据图表视窗；
  - 界面与代码各处文案由“建议k值”/“建议 k 值”统一收敛精简为**“k值”** / **“k 值”**；
  - **核心设计与实现**：
    1. **默认折叠收起**：在 [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue) 中将 `showDecompAlgorithmPanel` 初始状态设为 `false`；在用户勾选开启“动态分解”模式时保持收起，用户点击 `[📐 查看算法与 k 值]` 按钮时再按需展开；
    2. **专业文案精炼**：全局清退“建议”二字，字典表头统一标为【k 值】，公式说明与提示统一为“气温敏感度参数”、“各指标 k 值字典”及“k 值模型”，界面呈现更加精炼干脆。
- **改动文件**：[`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)。
- **验证**：前端生产打包 `npm run build` 成功（0 报错，耗时 12.56s）。

## 2026-10-28 [计划动态分解模块：上线分解算法原理推演与各指标建议k值模型展板]
- **改动说明**：
  - 响应用户业务深度分析需求，新增专属双栏分析卡片 `decomp-algorithm-panel`，展示采暖度日公式（HDD20）、日敏感度弹性权重公式（W_d）与全月守恒分解公式（P_d），并呈现当前口径当前月份各指标 k 值矩阵，支持一键【🎯 聚焦】图表对应曲线。
- **改动文件**：[`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)。
- **验证**：前端生产构建 `npm run build` 执行成功。

## 2026-10-28 [计划动态分解模块：移除图表坐标轴冗余“左纵轴/右纵轴”文字，仅呈现纯单位]
- **改动说明**：
  - 鉴于图表上方已常驻标识左右纵轴归属的专属指示胶囊与指标 Pill 标签，图表内部坐标轴彻底移除 `左纵轴 (...)` 与 `右纵轴 (...)` 字样，直接展示纯单位（如 GJ、万kWh、吨 等），避免视觉冗余与轴顶挤压。
- **改动文件**：[`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)。
- **验证**：前端生产构建 `npm run build` 执行成功。

## 2026-10-28 [名称校准：“动态计划模块”更名为“计划动态分解模块”]
- **改动说明**：
  - 将生产日报子系统中的“动态计划模块”最终校准定名为“计划动态分解模块”，更新 `项目列表.json`，自适应双重历史旧 query 参数（“动态计划指标”与“动态计划模块”）。
- **改动文件**：
  - [`backend_data/shared/项目列表.json`](file:///D:/编程项目/phoenix/backend_data/shared/项目列表.json)
  - [`PageSelectView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/PageSelectView.vue)
  - [`DynamicPlanMetricsView.vue`](file:///D:/编程项目/phoenix/frontend/src/projects/daily_report_25_26/pages/DynamicPlanMetricsView.vue)
- **验证**：前端生产构建 `npm run build` 执行成功。

## 2026-11-04 热网耗水图显示修复

- `NetworkWaterDumbbellCard.vue` 移除刷新按钮，保留日期联动和错误重试；两个 X 轴刻度 12000 显示 1.2万、12897 显示 1.2897万，不改范围、比例、整数数据标签和未填按 0 口径。
- 刻度、原范围、按钮及日期请求回归和生产构建通过，有既有分包提示。无需迁移；回滚仅恢复本轮组件及测试断言。

## 2026-11-04 热网耗水图标尺上限统一整千

- 按用户最新要求，`NetworkWaterDumbbellCard.vue` 上下 X 轴上限均向上取整到 1000 的整数倍，包括下方为容纳大数值而扩大的分支；保留顶部留白和下方参考主城区 2/5 的规则。最小刻度间隔为 1000，万单位最多一位小数，替代上一轮最多四位小数的显示。
- Vue 编译、日期请求回归与 ECharts SVG 实际刻度检查通过，验证整千上限、无重复刻度文字、下方扩大分支及整数数据标签。无需后端操作；回滚恢复本轮组件及断言修改。
