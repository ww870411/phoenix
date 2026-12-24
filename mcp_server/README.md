# Phoenix 日报数据只读 MCP Server

本目录提供了一个独立的、极薄的 **MCP Server**，将后端新增的只读日报数据接口
`/api/v1/projects/daily_report_25_26/data-reader/*` 包装为 3 个标准 MCP 工具：

- `get_daily_report_schema`：查看单位、指标分组、小数位、当前北部三家口径与最新可用日期
- `query_daily_report_metrics`：查询单单位指标（支持 `daily` / `range`、同期对比与同自然月计划对比）
- `query_daily_report_batch`：多单位横向批量查询（默认关闭逐日 `timeline`）

同时附带一份业务口径手册：[SKILL.md](skills/phoenix-daily-report/SKILL.md)。

---

## 1. 创建独立虚拟环境并安装依赖（推荐）

使用独立 venv，避免改动后端主环境的 `pydantic` / `fastapi` 版本：

```powershell
# 在仓库根目录 D:\编程项目\phoenix 执行
uv venv mcp_server\.venv
uv pip install --python mcp_server\.venv\Scripts\python.exe -r mcp_server\requirements.txt
```

> 没有 `uv` 时也可用标准 `python -m venv mcp_server\.venv` 和 `pip install -r mcp_server\requirements.txt`。

---

## 2. 给后端配置只读 API Key

确保运行中的 Phoenix 后端设置了相同的环境变量（开发时在 `docker-compose.yml` 的 `backend.environment` 或本地启动脚本中添加）：

```text
PHOENIX_DATA_READER_API_KEY=换成你自己生成的随机长字符串
```

---

## 3. 接入 Codex CLI（最快体验方式）

### 方式一：命令行直接添加（本地 `stdio` 模式）

```powershell
codex mcp add phoenix_daily_report `
  --env PHOENIX_API_BASE_URL=http://localhost:8001 `
  --env PHOENIX_DATA_READER_API_KEY=换成你自己生成的随机长字符串 `
  -- "D:\编程项目\phoenix\mcp_server\.venv\Scripts\python.exe" "D:\编程项目\phoenix\mcp_server\phoenix_daily_report_mcp.py"
```

### 方式二：手动写入 `~/.codex/config.toml`

```toml
[mcp_servers.phoenix_daily_report]
command = "D:\\编程项目\\phoenix\\mcp_server\\.venv\\Scripts\\python.exe"
args = ["D:\\编程项目\\phoenix\\mcp_server\\phoenix_daily_report_mcp.py"]

[mcp_servers.phoenix_daily_report.env]
PHOENIX_API_BASE_URL = "http://localhost:8001"
PHOENIX_DATA_READER_API_KEY = "换成你自己生成的随机长字符串"
```

检查是否连接成功：

```powershell
codex mcp list
```

或在 `codex` 会话里输入 `/mcp` 查看已加载的 3 个工具。

---

## 4. 生产环境部署（通过 `lo1_new_server.ps1` + `lo1_new_server.yml`，对接 ChatGPT 网页/手机端）

生产环境已内置标准 **OAuth 2.1 授权层**（[oauth_provider.py](oauth_provider.py)），直接对接 Phoenix 现有账号密码登录与 `daily_report_25_26` 项目权限，**不保存明文密码、仅授予只读权限**：

1. **构建并推送镜像（Windows 本机执行）**：
   ```powershell
   .\lo1_new_server.ps1
   ```
   会一并构建并推送三个 ARM64 镜像（均同时更新 `:timestamp` 和 `:latest`）：`phoenix-backend`、`phoenix-web`（`HTTP_ONLY=true`，含最新 `nginx.http-only.conf` 的 `/mcp` 与 OAuth 路由）、`phoenix-mcp`。
2. **确认服务器 `lo1_new_server.yml` 并平滑更新**：
   - 将仓库 `lo1_new_server.yml` 中的 `mcp` 服务段、`web.depends_on` 里的 `mcp` 以及顶部 `volumes.mcp_data` 同步到服务器（`PHOENIX_MCP_PUBLIC_URL` 默认为 `https://platform2.smartview.top`，若实际 NPM 域名不同请在服务器 `.env` 中覆盖）；
   - 在服务器执行：
     ```bash
     ./lo1.sh
     ```
3. **验证服务连通性**（将域名换成你实际的 NPM 对外域名）：
   ```bash
   curl -I https://platform2.smartview.top/.well-known/oauth-protected-resource/mcp
   curl -I https://platform2.smartview.top/.well-known/oauth-authorization-server
   ```
   两者均返回 `200` 即表示 OAuth 元数据与 MCP 反向代理已就绪。
   > 若通过 **NPM (Nginx Proxy Manager)** 代理流式响应出现卡顿，可在 NPM 对应站点的 Advanced 配置里补加 `proxy_buffering off; proxy_read_timeout 300s;`。
4. **在 ChatGPT 中连接**：
   - 打开 ChatGPT 设置 → 插件/连接器（Connectors / Developer Mode）→ 添加自定义 MCP 服务器；
   - 服务器地址填：`https://platform2.smartview.top/mcp`（换成你实际域名）；
   - 认证方式选：**OAuth**；
   - 点击连接/认证后，会弹出中文「Phoenix 日报数据只读授权」页面，输入你的 Phoenix 账号和密码即可完成授权（以后改密码或退出登录时授权自动失效）。

> 本地调试时，也可手动以无 OAuth 的 `streamable-http` 模式启动：
> ```powershell
> $env:PHOENIX_API_BASE_URL="http://localhost:8001"
> $env:PHOENIX_DATA_READER_API_KEY="换成你自己生成的随机长字符串"
> mcp_server\.venv\Scripts\python.exe mcp_server\phoenix_daily_report_mcp.py --transport streamable-http
> ```
> 默认监听 `http://127.0.0.1:8765/mcp`。

---

## 5. 测试提问示例

- “先看一下日报数据最新到哪天了，目前北部三家是什么口径？”
- “对比一下北海和香海近 7 天的供热量、标煤耗量和平均气温变化，给出简要分析。”
- “查一下集团全口径本月 1 号到昨天的供热量和发电量累计值，看看同比变化和计划完成情况。”
