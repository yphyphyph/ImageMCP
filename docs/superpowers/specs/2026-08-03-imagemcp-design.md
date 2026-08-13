# ImageMCP 设计文档

> 日期：2026-08-03
> 状态：已定稿（§1-§8 全部完成；含 PyInstaller 打包分发方案）

## 1. 需求概述

部分大模型（如 DeepSeek）不具备图片识别（多模态）能力。本项目开发一个 **MCP 服务作为"视觉外挂"**：

- 受通往 MCP（`analysis_image`），由文本模型调用；
- 服务内部把图片转发给具备多模态能力的模型（当前使用 **小米 MiMo 2.5**，`mimo-v2.5`）；
- 附带一个**可视化配置窗口**（tkinter 原生 GUI，双击即开，无需浏览器），用于填写 API 地址、API 密钥、模型 ID。

**用户场景**：Claude Code / Cline 等编程助手接入本 MCP 服务，配以 DeepSeek 类文本模型，获得"看图"能力。

## 2. 方案决策

采用 **方案 A'：FastMCP `streamable-http` 服务 + 常驻托盘桌面应用（单 exe）**。

| 方案 | 说明 | 结论 |
| ---- | ---- | ---- |
| A' | 单 exe 托盘应用，内嵌 tkinter 设置窗口 + 后台 Streamable HTTP MCP 服务（127.0.0.1:9847/mcp）；客户端通过 URL 接入，应用常驻托盘期间服务持续可用 | ✅ 采用 |
| A | FastMCP stdio 模式 + 独立配置窗口（保留 `--serve` 备用） | 备用 |
| B | 手写 MCP JSON-RPC 协议，零依赖 | ❌ 维护差、易出错 |
| C | 单进程 HTTP 服务，同时提供 MCP SSE 端点和浏览器配置页 | ❌ 需额外开浏览器，无托盘体验 |

**选型原因**：用户要求"真正的桌面应用"——常驻托盘 + 单 exe。stdio 无法由常驻进程向多个客户端提供服务，因此改用 Streamable HTTP（`http://127.0.0.1:9847/mcp`），常驻进程可同时服务多个 MCP 客户端。

## 3. 架构与目录结构

```
E:\JavaWork\ImageMCP\
├── main.py              # 单 exe 入口：默认托盘应用；--serve stdio；--http headless
├── tray.py              # 托盘应用：pystray 图标 + 后台 uvicorn HTTP 服务 + 集成设置窗口
├── gui.py               # tkinter 设置窗口（配置 + 保存 + 测试连接 + 服务状态横幅）
├── server.py            # FastMCP 实例与 analyze_image 工具（供 http_app / stdio 复用）
├── logger.py            # 审计日志：记录每次调用的输入/输出，含大小轮转
├── icon.py              # 托盘图标程序内生成（PIL）
├── config.py           # 配置文件读写 + 校验（所有模式共用）
├── image_utils.py      # 图片输入解析：路径 / URL / base64 data URI → data URI
├── vision_client.py    # OpenAI 兼容请求封装：调多模态 API
├── tests/
│   └── test_*.py       # pytest 单测
├── build.bat           # PyInstaller 打包脚本（产出一个 imagemcp.exe）
├── requirements.txt    # fastmcp, httpx, uvicorn, pystray, pillow, pytest
├── requirements-dev.txt# requirements.txt + pyinstaller
├── README.md           # 分发版使用说明
├── config.json         # 运行时生成的配置 {api_base, api_key, model}
└── docs/superpowers/   # 设计文档与实施计划
```

服务关系（单进程常驻，客户端通过 HTTP 接入）：

```
任意 MCP 客户端 ──HTTP──▶ imagemcp.exe (127.0.0.1:9847/mcp) ──HTTP──▶ 多模态 API (MiMo)
                             ▲ 常驻托盘
                             │ 读/写 config.json（与 exe 同目录）
```

- 托盘应用常驻期间，MCP 服务持续可用；关闭设置窗口仅最小化到托盘；
- `--serve` 保留 stdio 模式作为备用接入（给只支持 stdio 的客户端）。

## 4. MCP 工具：`analyze_image`

**签名（MCP schema）：**

```json
{
  "name": "analyze_image",
  "description": "使用多模态视觉模型 analyze 图片并回答问题。图片支持本地文件路径、http(s) URL 或 base64 data URI。",
  "parameters": {
    "type": "object",
    "properties": {
      "image": { "type": "string", "description": "图片来源：本地绝对路径 / http(s) 链接 / data:image/...;base64,..." },
      "question": { "type": "string", "description": "关于图片的问题或指令，例如「描述这张图」「提取图中文字」" }
    },
    "required": ["image", "question"]
  }
}
```

**内部流程：**

1. **解析图片**（`image_utils.py`）：
   - `http(s)://` 开头 → httpx 下载，限时 30s，校验 Content-Type / 扩展名为图片，单图 ≤ 50MB；
   - `data:image/...;base64,` 开头 → 直接解析；
   - 其余 → 视为本地路径读取（相对路径按 `server.py` 工作目录解析），单图 ≤ 50MB；
   - 图片格式校验：JPEG / PNG / GIF / WebP / BMP（MiMo 官方支持范围）。
2. **组装请求**（`vision_client.py`）：OpenAI 兼容多模态格式：

   ```
   POST {api_base}/chat/completions
   headers:
     Authorization: Bearer {api_key}
     api-key: {api_key}            # MiMo 文档两种签名方式兼容
   body:
     model: "{model}"
     max_completion_tokens: 1024
     messages:
       - role: system
         content: "You are MiMo, an AI assistant developed by Xiaomi.
                   Today is date: {today}. Knowledge cutoff date is December 2024."
       - role: user
         content:
           - {type: "text", text: "{question}"}
           - {type: "image_url", image_url: {url: "data:{MIME};base64,..."}}
   ```

   - 图片统一转 base64 内联发送（不依赖图片 URL 白名单）；
   - `api_base` 尾部自动拼接 `/chat/completions`（已带 `/v1` 时直接拼，未带则先补 `/v1`），通用兼容其他供应商；
   - 响应优先取 `choices[0].message.content`。
3. **返回**：API 返回的纯文本回答直接作为工具结果交给文本模型；失败则抛明确中文错误（见 §6）。

## 5. 配置存储与热生效

**`config.json` 格式**（预填 MiMo 默认值，开箱即用）：

```json
{
  "api_base": "https://api.xiaomimimo.com/v1",
  "api_key": "你的 MiMo API Key",
  "model": "mimo-v2.5"
}
```

**读写规则（`config.py`，两服务共用）：**

- 三字段均必填非空字符串；保存时校验 `api_base` 必须 `http(s)://` 开头；
- **热生效**：`analyze_image` 每次被调用实时读取 `config.json`，配置页点保存后下一次调用立即生效，无需重启；
- 配置缺失/损坏时 → 工具返回明确错误信息（如"未配置 API 地址，请在配置页 http://localhost:8642 填写"），文本模型会把这条信息带给用户；
- `api_key` 仅写入本地 `config.json`；配置页**完整回显**（不做脱敏），保存时直接覆盖；
- **原子写入**：先写临时文件再替换，避免产生损坏的半成品 config 文件；
- **位置**：源码模式下 `config.json` 在 `config.py` 同目录；打包后（exe）在 `imagemcp.exe` 同目录，由 `config._app_dir()` 按 `sys.frozen` 判断解析。

**「测试连接」按钮逻辑（gui.py）：**

- 向 `{api_base}/chat/completions` 发最小文本请求（仅 "hi"，无图片），验证 地址/密钥/模型 三者有效；
- 请求头同时携带 `Authorization: Bearer {key}` 与 `api-key: {key}`；
- 成功 → 显示「连接成功」；失败 → 展示具体原因（401=密钥无效 / 429=限流 / 地址或模型名错误 / 超时等）。

**对 MiMo 官方文档的适配要点：**

- 图片上限 50MB（官方限制），格式仅 JPEG/PNG/GIF/WebP/BMP；
- `api_base` 默认 `https://api.xiaomimimo.com/v1`，模型默认 `mimo-v2.5`；
- 系统消息附带当天日期与知识截止说明（照官方示例），提高日期相关图片问答准确度；
- MiMo 响应含 `reasoning_content` 字段（深度思考），我们只需返回 `content` 正文，避免把思考过程丢给文本模型造成噪音。

## 5.5 设置窗口与托盘应用（`gui.py` + `tray.py`）

- `gui.py`：tkinter 设置窗口（由托盘应用内嵌，双击托盘图标打开）：
  - 三个输入框：`api_base`、`api_key`、`model`（**完整回显，不脱敏**）；
  - 「保存并检测」「测试连接」两个按钮 + 状态文字区 + **顶部服务状态横幅**（绿=服务正常 / 红=异常 / 橙=未配置 / 灰=检测中）；
  - 打开时自动读取当前 `config.json` 回填；保存即生效（热生效）；测试连接后台线程调用 `vision_client.test_connection`；
  - 保存与测试逻辑抽为纯函数 `make_cfg` / `save` / `run_test`，便于单测。
- `tray.py`：托盘应用：
  - pystray 常驻托盘图标（双击打开设置、菜单含「复制 MCP 地址」「退出」）；
  - 后台线程跑 uvicorn 启动 Streamable HTTP MCP 服务（`http://127.0.0.1:9847/mcp`）；
  - 关闭设置窗口 → 最小化到托盘，服务不中断；托盘「退出」→ 停止服务并退出；
  - 启动前检查 9847 端口占用，被占用则横幅提示并跳过 HTTP 服务。

## 6. 错误处理总览

三个自定义中文异常，`analyze_image` 捕获后 `return str(e)`（不 raise），消息直接交给文本模型，文本模型会原样转述给用户。**任何路径都不泄露 api_key。**

| 场景 | 检测位置 | 返回消息 |
| ---- | ---- | ---- |
| config.json 缺失 | `config.load_config` | 未找到配置文件 config.json，请打开配置程序 imagemcp.exe 填写 API 配置 |
| config.json 损坏 | `config.load_config` | 配置文件 config.json 损坏，请打开配置程序 imagemcp.exe 重新填写 |
| 配置不完整 / api_key 为占位符 | `config.is_configured` | 未配置 API 地址，请打开配置程序 imagemcp.exe 填写 api_base / api_key / model |
| 本地图片不存在 | `image_utils` | 图片文件不存在：{path} |
| 路径不是文件 | `image_utils` | 路径不是文件：{path} |
| 扩展名不支持 | `image_utils` | 不支持的图片格式：{path}（仅支持 JPEG/PNG/GIF/WebP/BMP） |
| 图片 > 50MB | `image_utils` | 图片文件超过 50MB 上限：{path} |
| URL 非 200 | `image_utils` | 图片下载失败：{url}（HTTP {status}） |
| URL 下载超时 / 网络错误 | `image_utils` | 图片下载失败：{url}（{原因}） |
| URL Content-Type 非图片 | `image_utils` | 目标不是图片：{url}（Content-Type: {ct}） |
| data URI 非法格式 / MIME 不支持 | `image_utils` | 不支持的图片来源格式（data URI 必须以 data:image/...;base64, 开头） |
| API 401 | `vision_client` | API 密钥无效（HTTP 401），请打开配置程序 imagemcp.exe 检查 API Key |
| API 429 | `vision_client` | 请求频率超限（HTTP 429），请稍后重试 |
| API 其他 ≥400 | `vision_client` | 多模态 API 请求失败（HTTP {status}）：{detail} |
| 网络错误 / 超时 | `vision_client` | 无法连接多模态 API：{原因}，请检查网络或 api_base 地址 |
| 响应格式异常 / 内容为空 | `vision_client` | 多模态 API 返回格式异常，请检查 model 名称是否正确 |

## 6.5 审计日志（`logger.py`）

程序运行后在 **exe 同目录**生成 `imagemcp.log`，记录每次 `analyze_image` 的输入与输出：

```
[2026-08-03 22:58:41.172] [OK] analyze_image 耗时2232ms
  输入 image : C:\Users\...\blue.png
  输入 question: 这张图是什么颜色？一句话
  输出        : 这张图是蓝色（纯蓝色）的。
```

- 字段：时间、状态（OK/ERROR）、工具名、agent 传入的图片来源与提示词、返回内容、耗时；
- **data URI 图片只记录前缀与 base64 长度**，避免日志膨胀；
- **自动轮转**：单文件默认超 5MB 归档为 `imagemcp.log.<时间戳>`，默认保留 3 份；`log_call` 内加锁、追加写、写失败静默（不影响主流程）；
- 环境变量：`IMAGEMCP_LOG=0` 关闭；`IMAGEMCP_LOG_MAX_MB` 调大小；`IMAGEMCP_LOG_KEEP` 调保留份数。

## 7. 测试策略

**单元测试（pytest，全部 mock 网络，无真实请求）：**

| 文件 | 覆盖 |
| ---- | ---- |
| `tests/test_config.py` | 默认值、保存往返、三字段必填、api_base 协议校验、原子写无 tmp 残留、缺失/损坏文件、占位 key 视为未配置、环境变量覆盖、frozen 路径解析 |
| `tests/test_image_utils.py` | data URI 透传/非法前缀、本地文件转 data URI/不存在/格式不支持/超限；URL 用 `httpx.MockTransport`：200 转码、404、非图片 Content-Type、超时、网络错误、超限、无 Content-Type 回退扩展名 |
| `tests/test_vision_client.py` | `normalize_api_base` 三种情况；payload 组装（model / 系统消息含日期与 cutoff / text+image_url）；双认证头 `Authorization` + `api-key`；401/429/5xx/超时/格式异常错误映射；`test_connection` 成功与失败 |
| `tests/test_server.py` | FastMCP 进程内 `Client`：工具 `analyze_image` 注册；成功路径（mock 内部函数）；未配置 / ConfigError / ImageError / VisionError 分支 |
| `tests/test_gui.py` | 纯逻辑 `make_cfg`（去空格）、`save`（成功/非法 api_base/缺字段）、`run_test`（mock `vision_client.test_connection` 成功与失败、非法 api_base） |
| `tests/test_tray.py` | `_port_in_use` 端口占用检测、MCP 常量路径、`server` 工具注册（Client 进程内）、`http_app` 含 `/mcp` 路由 |
| `tests/test_logger.py` | 日志写入/ERROR 状态/data URI 与长内容截断/多行归一/环境变量关闭/大小轮转与保留份数 |

运行：`python -m pytest tests/ -v`

**E2E 手动验证：**
1. 源码：`python main.py` 启动托盘 → 设置窗口填真实 MiMo key → 测试连接成功；`analyze_image` 分别用 本地路径 / URL / data URI 各调一次；
2. HTTP：`python main.py --http` 启动后，用 fastmcp Client 连 `http://127.0.0.1:9847/mcp` 调 `analyze_image`（需设置 `NO_PROXY=127.0.0.1,localhost` 绕过系统代理）；
3. 打包：`build.bat` 产出 `dist\imagemcp.exe`，双击启动托盘 + HTTP 服务，**任意两个 MCP 客户端**（如 Claude Code + opencode）通过 `http://127.0.0.1:9847/mcp` 真实提问「看这张图」。

## 8. 使用说明

### 8.1 分发版（接收方，无需安装 Python）

1. 将 `dist\` 内全部文件放到同一目录（如 `D:\ImageMCP\`）：
   - `imagemcp.exe`（托盘应用，含 HTTP MCP 服务）、`config.json`（预填占位 key）；
2. 双击 `imagemcp.exe` → 托盘图标出现 + 设置窗口弹出，填自己的 MiMo API Key → 保存并检测；
3. 在任意 MCP 客户端把服务器指向 `http://127.0.0.1:9847/mcp`（见 8.2）；
4. 对话中让助手「看这张图」即自动调用 `analyze_image`。程序常驻托盘期间服务持续可用。

### 8.2 任意 MCP 客户端接入（协议中立）

所有客户端都连同一个 **Streamable HTTP** 地址：

```
地址：http://127.0.0.1:9847/mcp
```

| 客户端 | 接入方式 |
| ---- | ---- |
| Claude Code | `claude mcp add --transport http imagemcp http://127.0.0.1:9847/mcp` |
| opencode | `opencode.json` 中 `mcp.imagemcp = {"type": "remote", "url": "http://127.0.0.1:9847/mcp", "enabled": true}` |
| Cline / Roo Code / Kilo Code 等 | 设置 → MCP Servers → 添加远程/HTTP 服务器，URL 填上面地址 |
| Claude Desktop | `claude_desktop_config.json` mcpServers 用 HTTP 类型添加同一 URL |

> 本机系统代理可能拦截 127.0.0.1 流量，连接失败时需将 127.0.0.1/localhost 加入代理排除（NO_PROXY）。

### 8.3 开发者运行（源码方式）

```bash
pip install -r requirements.txt
python main.py            # 托盘应用（默认）
python main.py --serve    # stdio MCP 服务（备用）
python main.py --http     # headless HTTP 服务（调试）
```

### 8.4 二次打包

```bash
pip install -r requirements-dev.txt
build.bat                # 产出 dist\imagemcp.exe
```

### 8.5 环境变量覆盖（可选）

`IMAGE_MCP_API_BASE` / `IMAGE_MCP_API_KEY` / `IMAGE_MCP_MODEL` 优先级高于 `config.json`（在 `config.load_config()` 中应用），适合不想把密钥写入配置文件时使用。