# QEC Graph

> 保留来源的 LaTeX → QEC 知识工作区，带 CLI、本地只读 MCP 服务和 Obsidian 视图。

> **中文** · [English](README.md)

QEC Graph 归档原始 LaTeX 源包，按精确来源区间抽取结构，把类型化的 QEC 研究记录
和字段级证据链接起来，并发布不可变机器 release。同一个 release 同时服务 CLI、
只读 MCP 服务器和生成的 Obsidian 视图；人类视图不作为权威来源或检索输入，私人笔记放在 `human/` 之外。

## 安装

```sh
curl -fsSL https://raw.githubusercontent.com/Guangqi-Phys/qec-graph/main/install.sh | sh
```

再次运行同一命令即可更新。单文件可执行程序内置 Python。
下载支持 macOS 和 Linux，均提供 arm64 与 x86_64 架构。
[GitHub Releases](https://github.com/Guangqi-Phys/qec-graph/releases)

## 快速开始

独立的编译优先准备流程，从源码检出目录运行：

```sh
python tools/prepare_compiled.py source.tar.gz --out build/prepared/paper
python tools/prepare_compiled.py --out build/prepared/paper --check
python tools/extract_prepared.py build/prepared/paper --out build/extracted/paper.json
```

需要本地 TeX 工具，产出含 `normalized.tex`、独立来源映射校验和派生文件重编译证据的材料包，
并明确标注 `ready`/`partial`；作者文档类及剩余依赖仍保留。
材料包明确记录文档/书目作用域、源码宏参数语法及支持的非活动范围。
书目条目与最终 TeX 日志一并保留。TeX 拒绝 BBL 格式或报告未定义引用键时，材料标为 partial。
交叉引用歧义保留全部候选即可准备完成；缺失目标仍阻止 ready，ready 不保证每个引用都有唯一目标。
不调用模型、不生成科研记录。参见[准备层边界与产物](docs/design/DESIGN.zh-CN.md#54-离线来源准备)。
提取命令读取已验证的 v20 材料，交付带原文定位的结构、引用及字面候选，也可按需生成语义提议。
[从固定准备材料提取](docs/design/DESIGN.zh-CN.md#55-从固定准备材料提取)
在已初始化的工作区中运行
`qec-graph sync --workspace /path/to/workspace --prepared build/prepared/paper`
即可发布。可重复使用 `--prepared`，也可把材料目录放入 `inputs/` 后运行 `sync`。
经校验的 `entry.tex` 和准备后的结构提供提取、检索、引文和渲染的正文及坐标。
原文映射随准备验收证据保留。重建复用归档材料。仅含原始包的收件箱仍可按下方流程直接导入。

在一个空目录中运行，或只保留 `inputs/`。有其他条目时 `init` 会在写入前停止。

```sh
mkdir my-qec
cd my-qec
qec-graph init
# The command creates inputs/ and qecgraph.toml.
# AI: set [ai].allow_source_upload = true and configure OPENROUTER_API_KEY, then:
qec-graph ai status
qec-graph ai test
# Put downloaded LaTeX source packages in inputs/, then run:
qec-graph sync
qec-graph status
qec-graph validate
```

`init` 不抽取、不调用 AI，只准备收件箱和配置；导入由 `qec-graph sync` 执行。
普通包由本地解析器处理。默认禁止上传源码。显式启用上传并配置接入点后，
可对符合条件的解析失败和多入口歧义使用 AI，并执行语义提案抽取。
设置 `extract_proposals = false` 可跳过抽取 skill。`max_batch_requests` 限制整批
任务、重试和并发包的请求次数；`max_batch_cost_usd` 累计已报告费用，缺价和在途
请求使其不能成为硬美元上限。`sync --dry-run` 不调用 provider。

反复失败的包可用 `qec-graph inputs quarantine <name>` 处理。

成功导入后原始包留在 `archive/`，收件箱副本被清除。把 `human/` 作为 Obsidian
vault 打开，按 `YYYY/MM/` 浏览每篇论文的 `一作姓_文章前两个词_thoughts.md`，
包含九个问题、AI 回答和主题标签。
[笔记布局和文件归属](docs/user/workspace.zh-CN.md#obsidian-和机器访问隔离)

## 本地浏览器控制台

安装 Python 包后，从源码检出目录启动控制台，即可使用随仓库提供的样例清单。
macOS 上也可以双击 [tools/console.command](tools/console.command) 打开本地页面。
如果已有 `~/Workspace/QEC-database/.qecgraph/reference`，启动器会同时加载该只读快照。

```sh
python -m qecgraph.console
```

主库默认位于 `~/Workspace/QEC-database`。打开[本地控制台](http://127.0.0.1:8765/)。可以检索论文和五类图谱、查看原文证据，
也可以手动更新 arXiv 或按年补录。导入全程无需 AI。独立测试集保持单独登记，
勾选测试包后可显式导入副本到主库。使用 `--reference` 和 `--reference-release`
可查看单独的只读机器发布。[控制台选项和任务恢复](docs/user/advanced-usage.zh-CN.md#使用本地浏览器控制台)

[配置 Codex GPT-6.2 Sol](docs/user/workspace.zh-CN.md#codex-cli) 后，在主库打开论文，点击「运行 AI 提取」。
确认后只发送这一篇的原文证据，在「任务记录」中查看结果。

## AI 抽取

AI 是可选能力。选定原始入口后先运行本地解析器。符合条件的结构失败可让 AI
提出带行号的正文分块，程序校验区间并逐字复制进现有快照。块分类保留为
`proposed`。用 `qec-graph search TERM --workspace . --view reading` 搜索阅读
文本。原文查询和来源资源保留引文与参考文献。

`qecgraph.toml` 会预置以下接入点：

| 接入点 | 类型 | 默认凭据 |
|---|---|---|
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` |
| OpenRouter | `openai_compatible` | `OPENROUTER_API_KEY` |
| Claude Code | `cli` | bare 模式下的 `ANTHROPIC_API_KEY` |
| Codex | `cli` | Codex CLI 已保存在文件中的登录会话 |

默认接入点为 OpenRouter，模型为 `deepseek/deepseek-v4.1-flash-1017`，提案抽取默认开启。
生成的 `api_key` 留空，由用户填写，或设置 `OPENROUTER_API_KEY` 环境变量。
改用其他接入点时，同时修改 provider 和对应的模型 ID。

```toml
[ai]
enabled = true
provider = "openrouter"
model = "deepseek/deepseek-v4.1-flash-1017"
max_parallel_packages = 2
structure_fallback = true
extract_proposals = true

[ai.providers.openrouter]
kind = "openai_compatible"
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
api_key = ""
```

先检查配置（不会发送论文文本），再导入：

```sh
qec-graph ai status
qec-graph ai test
qec-graph sync
```

如果 `inputs/` 中有多个 TeX 根文档，normalizer 会提议一个带来源映射的
`main.tex`，然后由 parser 提取。AI 不可用时，多根包会保持归档并提示需要入口。

生成的数据、软件目录说明和 human 笔记统一使用英文。`sync` 会重新抽取旧中文 AI
提案，再由同一份英文机器结果生成 human。

## 工作流程

### 五种图视图

QEC Graph 从五个相互关联的视角组织同一套来源和记录：

| 视图 | 帮助理解什么 |
|---|---|
| SourceGraph | 定义、公式、证明等原文，以及文档层级和精确来源位置 |
| LemmaGraph | 原文明确声明的定理、引理、推论与猜想，附原文和行号 |
| DataGraph | 码实例、错误模型与硬件，在身份可确定时汇集跨论文的原文提及 |
| AlgebraGraph | 论文报告的码距、译码和电路优化方法及其适用性与实现证据 |
| ThoughtsGraph | 论文的问题、动机、方法、直觉、假设、结论、开放问题、反直觉发现和支线结果 |

在控制台打开 LemmaGraph，选择“猜想”，可逐条查看原文与行号。收录不要求论文附有证明。
[声明检索与收录范围](docs/user/data-and-search.zh-CN.md#五种图如何配合)

运行 `qec-graph query algebragraph --workspace . --kind decoder --view stats`
查看论文报告的方法及实现覆盖。授权上传来源后，`qec-graph ai implement` 可以为所选方法起草代码和测试。
[AlgebraGraph 查询与实现证据](docs/user/data-and-search.zh-CN.md#探索-algebragraph)

ThoughtsGraph 使用带原文引用的 `research_thought` 记录和类型化关系。
作者陈述与整理者解读分开，AI 输出保持 proposed。五种图共享身份与来源证据。
详见[图的分工与思路查询](docs/user/data-and-search.zh-CN.md#五种图如何配合)。

### 发布流水线

流水线是单 writer；每个节点都为下一节点留下具名产物。实现文档位于 `docs/user/`、`docs/design/` 和 `docs/operations/`。

| 节点 | 目的 | 实现文档 | 输入 | 输出 |
|---|---|---|---|---|
| `inputs/` | 接收候选源包 | [快速开始](docs/user/quickstart.zh-CN.md)、[工作区说明](docs/user/workspace.zh-CN.md) | `.tex`、`.tar`、`.tar.gz`/`.tgz`、`.zip`、`.gz` | 已认领的收件箱文件和 `.processing/<job>/job.json` |
| `archive/` | 保存原始字节和 receipt | [系统设计](docs/design/DESIGN.zh-CN.md#7-工作区事务与发布协议)、[工作区说明](docs/user/workspace.zh-CN.md) | 已认领的源包 | `archive/blobs/sha256/<sha256>`、`archive/receipts/<job>.json` |
| `source tree` | 验证、解包并选择或规范化入口点 | [工作区说明](docs/user/workspace.zh-CN.md)、[切割器](docs/user/splitter.zh-CN.md)、[AI 抽取](#ai-抽取) | 归档 blob | `sources/<tree-hash>/...`；可选派生 `machine/derived/normalizations/.../main.tex` |
| `parser` | 抽取 sections、environments、labels、refs 和区间 | [切割器](docs/user/splitter.zh-CN.md)、[系统设计](docs/design/DESIGN.zh-CN.md#5-来源抽取) | 已验证的 `.tex` 树 | store：`snapshots/<snapshot-id>/`；workspace：`machine/source_snapshots/<snapshot-id>/`；两者都含 `graph.json`、`manifest.json`、`report.json`、`graph.sqlite`、`nodes/<kind>/` |
| `research records` | 保存类型化 QEC 对象和字段证据 | [数据与检索](docs/user/data-and-search.zh-CN.md)、[系统设计](docs/design/DESIGN.zh-CN.md#4-数据契约) | 来源快照和 `research` JSON | `machine/research/<hash(id)>/<hash(revision)>.json`，含 `schema: qecgraph.research` |
| `release` | 验证全部内容并发布不可变 release | [系统设计](docs/design/DESIGN.zh-CN.md#7-工作区事务与发布协议)、[维护](docs/operations/maintenance.zh-CN.md) | staged records 和 snapshots | 含 `format`、`revision` 的 `machine/CURRENT.json`；`machine/states/<revision>.json` |
| `CLI` | 读取固定工作区发布 | [进阶用法](docs/user/advanced-usage.zh-CN.md)、[数据与检索](docs/user/data-and-search.zh-CN.md) | `--workspace` 或 `--machine`；`query-tool` 的 JSON 参数 | 终端文本或版本化 JSON |
| `MCP` | 通过本地 stdio 提供只读工具 | [MCP 设置](#mcp)、[数据与检索](docs/user/data-and-search.zh-CN.md) | stdio 上的 JSON-RPC 2.0；固定一个 release；research 或 compatible profile | JSON-RPC 帧、text/structured content、已登记资源 |
| `human/` | 渲染 Obsidian 视图，绝不回写 | [工作区说明](docs/user/workspace.zh-CN.md)、[系统设计](docs/design/DESIGN.zh-CN.md#9-人类视图) | 已发布机器 release | `human/YYYY/MM/一作姓_文章前两个词_thoughts.md`；管理状态在 `.qecgraph/` |

单个 writer 拥有整条流水线。读取端固定一个 `CURRENT` release；验证失败时旧
release 保持可读。人类笔记永不作为知识输入。

> [!NOTE]
> QEC Graph 不是 TeX 引擎、PDF/OCR 流水线、大规模码距求解器或形式化验证器。

## 一览

| 能力 | 已实现内容 |
|---|---|
| 导入 | TeX/gzip/tar/tar.gz/ZIP 识别、安全解包、SHA-256 blob 和 receipt、入口点选择 |
| 来源保真 | UTF-8 字节哈希、Unicode codepoint 半开区间、行号从 1 开始、稳定 ID 和修订 |
| 研究模型 | `qecgraph.research` 记录、类型化记录与关系、字段证据、显式 unknown/conflict 状态 |
| 审核证据 | 显式记录修订和哈希绑定，查询默认排除失效证据 |
| 查询 | 精确过滤、有界上下文、依赖/影响遍历、code/performance/software 查询 |
| MCP | 研究工具或 2 个通用 search/fetch 工具。支持已登记资源、预算与每会话固定 release |
| 知识检索 | 完整原文/章节/目录读取、可选本地或外部 embedding、混合搜索、任务上下文与覆盖报告 |
| AI 辅助 | 可选 provider 配置、多 TeX 根的来源映射规范化、定理/假设/数据/思路提议 |
| 人类视图 | 每篇论文一份 Obsidian thoughts 笔记，包含主题标签、书目信息和九问 |
| 接口面 | 查询和 MCP 使用工作区，独立 LaTeX 切割输出来源片段 |

## 已实现接口面

| 接口面 | 当前实现 |
|---|---|
| 工作区事务 | claim → archive → unpack → entry point → extract → stage → validate → publish → consume，带 POSIX writer lock 和崩溃恢复 |
| 来源抽取 | `pylatexenc==2.10`、来源保真区间、include/resource 解析、显式 diagnostics、内容校验的增量 AST cache |
| 研究记录 | `qecgraph.research` kinds，例如 `quantum_code`、`check_matrix`、`distance_estimate`、`performance_curve`、`experiment` 和 `software_usage` |
| 审核与证据 | `proposal` / `review` envelope、字段级证据、reviewed dependency closure；stale/unbound 默认排除 |
| 读取查询 | `search`、`show`、`deps`、`impact`、`context`、`codes`、`performance`、`datagraph`、`algebragraph`、`software`。SQLite/FTS5 检索提供确定性回退。 |
| 浏览器控制台 | 本机图谱检索、原文证据与可恢复的 arXiv 导入队列 |
| MCP 服务 | 本地 stdio JSON-RPC `2025-06-18`、只读工具、source resources、每调用 budget、不接受路径或 shell 参数 |
| 人类视图 | 确定性的 `human/YYYY/MM/*_thoughts.md`、逐文件原子写、过时笔记清理、`human_stale` 恢复 |
| AI 层 | provider 适配、schema 校验 client、版本化 skills、来源映射规范化、可审核 proposal |
| 分发 | wheel/sdist、standalone executable、research Compose profile 和只读 MCP 隔离 profile |

## MCP

MCP 服务器是固定到一个机器 release 的本地 stdio 进程。它只读：工具不能传入
文件系统路径、SQL、shell 命令、其他 workspace 或其他 release。来源文本作为
数据处理，绝不作为指令。

### 启动服务器

在工作区根目录：

```sh
qec-graph mcp config --workspace .
```

它会打印一个 `mcpServers.qecgraph` 对象，command 和 `--machine` 路径指向当前
固定 release。把这个对象放进客户端配置，或直接启动：

```sh
qec-graph mcp serve --machine "$PWD/machine"
```

严格部署只挂载 `machine/` 并传 `--machine`。`--workspace` 在本地方便，但不是
操作系统隔离边界。严格部署中 `human/`、`inputs/` 和私人笔记必须
不可读。

### 读取工具

Workspace MCP 默认使用 `research` profile，包括 `qec_list_papers`。
`--profile compatible` 提供通用 `search`/`fetch`，使用已登记的公开引用 URL。
完整原文读取、向量配置和任务上下文示例见[知识查询](docs/user/data-and-search.zh-CN.md#文档阅读-profiles)。

| 工具组 | 可用工具 |
|---|---|
| 论文与原文 | `qec_list_papers`、`qec_search`、`qec_fetch` |
| 上下文和关系 | `qec_get_context`、`qec_trace` |
| 精确查询和状态 | `qec_query_codes`、`qec_query_performance`、`qec_status` |
| DataGraph 发现 | `qec_query_datagraph` |
| AlgebraGraph 发现 | `qec_query_algebragraph` |

结果说明发布范围、来源及截断状态。原文位置使用 Unicode 代码点半开区间。

### 接入客户端

下面的例子使用 shell command；把 `/absolute/path/to/qec-graph` 和
`/absolute/path/to/machine` 换成已安装可执行文件和 workspace 的 machine 目录。
要固定特定 release，加 `--release <release-id>`。

#### Codex

```sh
codex mcp add qecgraph -- "$(command -v qec-graph)" mcp serve --machine "$PWD/machine"
codex mcp list
```

等价的 `~/.codex/config.toml`：

```toml
[mcp_servers.qecgraph]
command = "/absolute/path/to/qec-graph"
args = ["mcp", "serve", "--machine", "/absolute/path/to/machine"]
```

添加后打开新的 Codex 会话。Codex 启动 stdio 进程，把只读工具暴露给 agent。

#### Claude Code

```sh
claude mcp add --transport stdio qecgraph -- "$(command -v qec-graph)" mcp serve --machine "$PWD/machine"
claude mcp list
```

等价的项目 `.mcp.json`：

```json
{
  "mcpServers": {
    "qecgraph": {
      "type": "stdio",
      "command": "/absolute/path/to/qec-graph",
      "args": ["mcp", "serve", "--machine", "/absolute/path/to/machine"]
    }
  }
}
```

Claude Code 每会话启动服务器；出现提示时批准项目级 `.mcp.json`。

#### OpenCode

```sh
opencode mcp add qecgraph -- qec-graph mcp serve --machine "$PWD/machine"
opencode mcp list
```

等价的 `opencode.json` 或 `opencode.jsonc`：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "qecgraph": {
        "type": "local",
        "command": ["/absolute/path/to/qec-graph", "mcp", "serve", "--machine", "/absolute/path/to/machine"]
      }
    }
  }
}
```

用 `disabled: true` 可以保留配置但不连接。

### 固定和刷新

`qec-graph mcp config --workspace .` 默认带 `--release`，客户端得到生成配置时的
当前 release。`qec-graph sync` 发布新 release 后，重新运行该命令并替换客户端
条目；已有会话在重启前保持旧 release。只用 machine 挂载时使用
`qec-graph mcp config --machine /path/to/machine`。

## 文档地图

| 我想…… | 阅读 |
|---|---|
| 运行最短示例 | [快速开始](docs/user/quickstart.zh-CN.md) |
| 配置工作区、归档或 Obsidian | [工作区说明](docs/user/workspace.zh-CN.md) |
| 搜索记录、码或性能点 | [数据与检索](docs/user/data-and-search.zh-CN.md) |
| 理解五种图并阅读研究思路 | [图的分工与 ThoughtsGraph](docs/user/data-and-search.zh-CN.md#五种图如何配合) |
| 查命令、退出码或发布检查 | [进阶用法](docs/user/advanced-usage.zh-CN.md) |
| 理解身份、证据和发布 | [系统设计](docs/design/DESIGN.zh-CN.md) |
| 浏览文档索引 | [docs/README.zh-CN.md](docs/README.zh-CN.md) |
| 维护工作区 | [运维](docs/operations/README.zh-CN.md) |

## 许可证

MIT。开发与文档规则见 [LICENSE](LICENSE) 和 [CONTRIBUTING](CONTRIBUTING.md)。
