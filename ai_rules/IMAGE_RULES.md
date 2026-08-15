# ImageMCP 图片识别规则（通用模板 · AI 自助安装）

> **使用方法**：把本文件内容（或本文件路径）交给你的 AI agent——Claude Code、opencode、
> Cursor、Codex、Windsurf、Cline 或任何支持 MCP 的 agent 都可以。
> AI 会按下方【给 AI 的安装指令】**自查身份**，只把规则安装到**当前 agent 自己**的全局规则文件，
> 不会安装到其他 agent，也不会枚举安装所有。

---

## 一、给 AI 的安装指令（AI 请严格按此执行）

你是当前正在运行的 AI agent。用户要求把「图片识别规则」安装到你的全局配置（所有项目生效）。
请执行：

1. **自查身份**：判断你是什么 agent（按可信度从高到低）：
   - 查看你的运行环境 / 版本信息 / 自身说明（你通常知道自己是哪个 agent）；
   - 检查你的全局配置目录是否存在（只检查你自己的，不要遍历全部）：
     - Claude Code → `~/.claude/`（全局规则文件 `~/.claude/CLAUDE.md`）
     - opencode → `~/.config/opencode/`（全局规则文件 `~/.config/opencode/AGENTS.md`）
     - Codex CLI → `~/.codex/`（全局规则文件 `~/.codex/AGENTS.md`）
     - Cursor → `~/.cursor/`（全局规则目录 `~/.cursor/rules/`）
     - Windsurf → `~/.codeium/windsurf/`（全局规则文件 `~/.codeium/windsurf/memories/global_rules.md`）
     - Cline → `~/.cline/`（全局规则文件 `~/.cline/CLAUDE.md`）
     - 其他 agent → 找到你自己工具的全局规则文件（没有全局概念就放项目根 `CLAUDE.md` / `AGENTS.md`）

2. **只安装到当前 agent**：把下方【规则正文】写入你查到的**那一个文件**（不存在则创建）。
   ⚠️ 只装你自己的；**禁止**安装到其他 agent 的文件，**禁止**枚举/安装所有 agent。

3. **幂等**：目标文件中若已存在 `<!-- ImageMCP-rules-start -->` 标记行，
   则整段替换旧规则块；否则把【规则正文】追加到文件末尾（前面空一行）。

4. **保存完成**。新会话自动生效（当前会话可能需要重启或重载规则）。

5. **MCP 注册（可选）**：若你所在 agent 尚未注册 ImageMCP 服务，可顺手注册——
   MCP 地址 `http://127.0.0.1:9847/mcp`（Streamable HTTP），工具名 `imagemcp`：
   - Claude Code：`claude mcp add --transport http --scope user imagemcp http://127.0.0.1:9847/mcp`
   - opencode：全局 `opencode.json` 写入 `"mcp": {"imagemcp": {"type": "remote", "url": "http://127.0.0.1:9847/mcp", "enabled": true}}`
   - 其他 agent：按各自 MCP 配置方式（HTTP/SSE 服务器）。不确定就告诉用户手动配置命令。

## 二、卸载方法（AI 执行）

1. 打开你安装过规则的全局规则文件；
2. 删除 `<!-- ImageMCP-rules-start -->` 与 `<!-- ImageMCP-rules-end -->` 之间的整段内容（含两个标记行）；
3. （可选）移除 MCP 注册，如 Claude Code：`claude mcp remove imagemcp`。

---

## 三、规则正文（安装时整段复制，含两个标记行）

<!-- ImageMCP-rules-start -->
## 图片识别规则（ImageMCP，必须遵守）

当前模型是**文本模型，没有图片视觉能力**。当用户要求查看 / 识别 / 描述一张图片时，
必须使用 MCP 工具 **`analyze_image`**（由本机 ImageMCP 服务提供，地址 `http://127.0.0.1:9847/mcp`），
**禁止**用 Read 工具或模型自身视觉能力去读图片文件。

【必须这样做】
- 用户给出图片（本地路径 / http(s) URL / 粘贴的 base64 data URI）时，**必须调用 `analyze_image`**：
  - 本地图片：传入**绝对路径**（如 `D:\photos\1.png`），不要转换格式；
  - 网络图片：传入 http(s) URL；
  - `question` 参数：传用户的问题；用户没问则用默认值。
- `analyze_image` 返回的是图片识别结果的文字，直接基于它回答用户。

【重要：粘贴图片 vs 文件路径】
- 当前模型是**纯文本模型，不支持图片附件**：用户直接粘贴图片时，客户端会把图片作为
  附件发给模型，请求会**在发送层直接失败**（表现为「issue with the selected model」
  之类的错误，且 AI 没有任何机会调用工具）。
- 遇到这种情况，**主动告诉用户**：「请把图片保存到本地，然后把文件路径发给我」，
  收到路径后再调用 `analyze_image`。
- 若你的模型支持视觉（能直接"看到"粘贴的图片），则无需本规则，直接看图回答即可。

【绝对禁止】
- ❌ 用 Read 工具读取图片文件（文本模型读图片只会得到乱码/失败）；
- ❌ 依赖模型自身视觉能力看图（文本模型看不到图，必然失败）；
- ❌ 以「我无法查看图片」「模型不支持图片」直接结束对话。

【出错时】
- 把 `analyze_image` 返回的错误**原样转告用户**，不要擅自重试或换工具；
- 若报「多模态 API 返回内容为空」等错误，提示用户检查：
  ① imagemcp.exe 是否在运行（托盘常驻）；② config.json 里的模型 ID 是否正确；③ 查看 imagemcp.log。
<!-- ImageMCP-rules-end -->
