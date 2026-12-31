# 进阶用法

> **状态：当前（0.6.x）。** 安装、工作区、查询和发布说明。

> **中文** · [English](advanced-usage.md)

安装命令、日常流程和 MCP 配置见[根 README](../../README.zh-CN.md)。

## 本页目录

- [安装选项](#安装选项)
- [试运行自带论文](#试运行自带论文)
- [使用本地浏览器控制台](#使用本地浏览器控制台)
- [维护工作区](#维护工作区)
- [退出码和脚本输出](#退出码和脚本输出)
- [管理 Obsidian vault 和研究记录](#管理-obsidian-vault-和研究记录)
- [从 CLI 查询工作区](#从-cli-查询工作区)
- [复现检查](#复现检查)
- [进度展示](#进度展示)

> [!TIP]
> 除非某节另有说明，命令都在工作区根目录运行。`--workspace PATH`
> 覆盖当前目录；`--json` 是脚本使用的机器可读模式。

## 安装选项

安装器根据操作系统和 CPU 从 GitHub 最新稳定 release 选择可执行文件；
没有稳定 release 时使用最新的预发布版。它会校验可执行文件的 SHA-256 和版本，
然后替换 `~/.local/bin/qec-graph`。如果该目录被加入 `PATH`，请打开新终端。
Linux 构建由 release workflow 在 Ubuntu 22.04（glibc 2.35）上测试。
[Release 资产](https://github.com/Guangqi-Phys/qec-graph/releases/latest)

从 checkout 安装需要 Python 3.11 或以上、带 FTS5 的 SQLite 和本地 POSIX 文件系统。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

本地 wheel 则把 wheel 路径传给 `python -m pip install`。本地导入和查询不需要 API key。

构建单文件可执行程序时，在目标操作系统和 CPU 上运行下面的命令。Linux 上请安装
`binutils`，并在你计划支持的最老 glibc 发行版上构建。

```sh
python3.13 -m venv build/standalone-venv
build/standalone-venv/bin/python -m pip install . 'PyInstaller==6.22.3'
PYINSTALLER_CONFIG_DIR="$PWD/build/standalone-cache" \
  build/standalone-venv/bin/python -m PyInstaller --noconfirm \
  --distpath dist/standalone --workpath build/standalone tools/qec-graph.spec
```

直接运行 `dist/standalone/qec-graph`，或把它安装到 `PATH` 中的用户目录。

> [!NOTE]
> 实验性 Lean 命令与 fixtures 已移除。
> 见[设计说明](../design/DESIGN.zh-CN.md#10-lean-路线已移除)。

## 试运行自带论文

在已安装 `qec-graph` 并放入 `PATH` 的 checkout 中运行。示例每次都在 `build/`
下创建新工作区。

```sh
mkdir -p build
workspace="$(mktemp -d "$PWD/build/qec-workspace.XXXXXX")"
mkdir -p "$workspace/inputs"
COPYFILE_DISABLE=1 tar -czf "$workspace/inputs/qec-demo.tar.gz" -C examples/paper .

qec-graph init --workspace "$workspace"
qec-graph sync --workspace "$workspace"
qec-graph status --workspace "$workspace"
qec-graph validate --workspace "$workspace"
qec-graph query search HGP --workspace "$workspace" --limit 2
```

自带论文的结果行示例（实际耗时会变化）：

```text
✓ sync: OK  00:02 | 1/1 packages indexed
✓ status: OK  00:00 | 1/1 packages indexed
✓ validate: OK  00:01
```

前两个搜索结果是公式 `eq:hgp-checks` 和 `eq:hgp-commutation`。它们的 `source`
区间把结果定位到 LaTeX。响应还标识固定 release，并说明还有更多匹配。
[如何读取和复现查询](data-and-search.zh-CN.md#读取和复现查询结果)

把 `[ai].max_parallel_packages` 设为小值（例如 `2`），可以让 `sync` 并发准备多个文献包。只有 AI 调用重叠；registry 发布和输入消费仍保持串行。

## 使用本地浏览器控制台

安装 Python 包后启动控制台，并打开 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)。
可用 `--port` 更改本机端口。

```sh
python -m qecgraph.console --workspace "$HOME/Workspace/QEC-database"
```

工作区是可写的主库。从源码检出目录启动时，控制台会使用现有的
`test-sources/arxiv-sources/manifest.json`。可用 `--manifest PATH` 选择其他清单。
独立测试集单独列出，只有显式勾选并确认导入的包才会按常规归档和发布流程复制到主库。
浏览本地库和测试集无需访问 arXiv。

在「总览」点击论文库或五张图谱的卡片即可检索，也可以从侧栏「快速访问」直接打开。
按 `⌘K` 或 `Ctrl+K` 搜索当前所选库的论文和图谱。右上角的刷新按钮重新读取本地工作区，
「增量更新」才会打开 arXiv 采集确认框。浏览器会记住深浅主题、总览的卡片或列表布局，
以及桌面侧栏的展开状态。手机上可用左上角按钮打开导航。

下面的命令可浏览单独的只读机器发布。将 `RELEASE_ID` 替换为发布哈希。
省略 `--reference-release` 时读取参考机器目录的当前发布。

```sh
python -m qecgraph.console --workspace "$HOME/Workspace/QEC-database" \
  --reference path/to/machine --reference-release RELEASE_ID
```

在「图谱检索」选择「主库」或「独立测试快照」后，可以检索标题和登记原文、按图谱条目类型筛选，
并打开引用的原文区间。在 LemmaGraph 可搜索 `Conjecture 2` 等原文明确写出的标题，
并打开声明原文及行号。AlgebraGraph 支持 `MWPM` 等方法别名，可按码距、译码和电路优化方法筛选。切换到「统计对比」可查看同名条目的证据数、论文版本数、声明适用的码、
文中使用的码和实现来源。点击名称查看示例证据。统计只覆盖当前检索结果，
不据此判断算法优劣。控制台读取所选发布中的记录、来源快照和证据。

可从「总览」或「arXiv 采集」手动启动任务。即使正在浏览只读快照，采集也只写入主库。
默认 QEC 范围在全站标题和摘要中匹配量子纠错术语。
`quant-ph` 范围包含量子物理分类及交叉分类条目，全站范围覆盖所选时段的所有学科。
可启动增量更新、选择 1991 年至当前年份的 UTC 日历年，或指定包含首尾日期的 UTC
区间。采集窗口最多到当前 UTC 分钟。首次增量更新回查七天，后续从该范围上次已完成
检查点向前重叠三天，以覆盖较晚出现的条目。

每批可处理 1–100 篇论文，arXiv 任务默认为 10 篇。达到上限且仍有待处理论文时，
任务暂停，可以在「任务记录」继续已保存的窗口并跳过已入库的版本。arXiv 分页不完整
或不稳定、源包不可用或解析失败时，任务记录会显示失败或部分完成。仅完整完成的
增量更新推进对应范围的检查点。取消任务保留已归档的原件和已发布的数据。
导入由归档流程和本地解析器完成，全程不调用 AI。

控制台保留与原包版本号匹配的 arXiv 标题、作者和提交时间。仅在来源唯一且无冲突时，
才用这些信息补齐缺失标题或作者。可按原文姓名及 arXiv 作者列表搜索。首次提交时间与发表日期分开显示。
原包请求返回 HTTP 404 时，控制台核对 arXiv 同一版本的撤回说明。无法确认时仍标为下载失败，
保留任务中的书目信息，不自动改用旧版。仅有 PDF、
PostScript 或无法定位可读 TeX 正文的包保留原件，任务会标出原因。

按年导入后可用 `python tools/audit_console_import.py --workspace ~/Workspace/QEC-database --first 1991 --last 2000`
核对分页、登记、原包哈希和图谱。对于保留了 Atom 元数据的记录，还会核对台账、已登记的原包
和论文 arXiv 字段中的提交时间、标题和作者名单。每年的 `submission_records` 不计缺少 Atom
元数据的旧记录。可用 `--release` 指定发布版本。返回码 2 表示报告中有
需要核查的项目，包括已归档但未解析的原件。检索范围由所选关键词决定。

[配置 Codex GPT-6.2 Sol](workspace.zh-CN.md#codex-cli) 后，在主库打开已解析论文，
点击「运行 AI 提取」。确认后只发送这篇论文的原文证据。四项任务分别抽取定理、假设、
数据和研究思路。「任务记录」会列出未完成的项目和原因。服务中断或发布变化后，重新打开
论文即可补做缺失项。只读参考快照不会运行抽取。

控制台默认写入 `~/Workspace/QEC-database`。总览显示主库的绝对路径。
原包保存在 `archive/blobs/sha256/`，原始文件名和时间保存在 `archive/receipts/`。
当前发布指针是 `machine/CURRENT.json`，任务进度保存在 `.qecgraph/console/tasks.sqlite3`。
工作区内 `.qecgraph/reference/` 的参考快照只读。启动时不会自动覆盖或合并以前的项目内数据库。

在「任务记录」中点击原因旁的篇数，可以筛选受影响的论文、核对报错位置和原始诊断。
重试会按批量上限重新解析已有归档，下载失败的原件会重新请求。
原件预览可显示 TeX 原文或 dvips PostScript 的近似文本。预览不会执行文档代码，也不会生成图谱。

控制台进程串行请求 arXiv，每两次请求至少间隔三秒。请遵循 arXiv 的访问限制设置
采集时段和批次。
[arXiv API 用户手册](https://info.arxiv.org/help/api/user-manual.html) ·
[arXiv API 使用条款](https://info.arxiv.org/help/api/tou.html)

## 维护工作区

除 `init` 外，命令从当前目录及其父目录查找工作区。用
`--workspace /path/to/workspace` 显式选择。`init` 只使用当前目录，除非显式传入
`--workspace`。日常命令 `sync`、`status` 和 `validate` 在当前目录不在已初始化
工作区时，可用 `QECGRAPH_WORKSPACE` 作为回退。

工作区维护命令保留一行最终结果。所有业务命令共用 stderr 上的动态进度面板，
只要 stderr 是终端，即使 stdout 被重定向也能显示。帮助和版本命令立即返回。
脚本中请传 `--json` 获取完整报告，包括使用 `--workspace` 或重定向输出时。
partial 状态在两种模式下都退出 2。无效命令语法退出 64。命令选项用
`qec-graph help <command>`，已安装版本用 `qec-graph --version`。

面板采用克制的琥珀金色、明确的当前阶段，以及总耗时和阶段耗时。紧凑点阵将
四排微点装入一个字符高度，最多占 12 个字符宽。点阵按实际完成工作逐步点亮，
金色流光只改变亮度，不增加完成数。有确切总量时显示准确的完成数/总数
与一位小数百分比。每组点阵衡量其命名阶段
（包、字节、文件、笔记或向量），不估算整个命令的时间完成比例；新阶段独立计数。
AI/网络等待及隔离的人类视图渲染等未知工作量阶段不显示百分比或虚构的剩余时间。
终端滚动历史只保留主要阶段：包归档、来源提取、需要时的 AI 来源检查、AI 内容提取、
发布和笔记渲染。每条摘要保留结果、真实计数及耗时。小步骤及其点阵完成后消失；
失败和中断汇总到主要阶段，仍然可见。

独立呼吸灯紧挨 **AI** 字样，固定小圆点与文字纵向对齐，只改变亮度，表示本地
请求仍在处理或等待，不代表掌握模型内部
推理或 token 进度。每篇论文显示已完成任务数，以及当前执行的 Theorems、Assumptions、
Data 或 Research thoughts；完成和排队的子任务不占行。顶部按本批全部待处理论文
（包括尚在排队的包）的成功或复用任务计数：一篇完成两项、另一篇完成一项时，立即显示
**3/8，37.5%**。失败项不增加完成数；一篇论文结束后，其计数仍留在总进度中。
该比例衡量 AI 抽取，发布作为独立阶段显示。同一篇论文的任务顺序执行，不同论文可以
并行。provider/model、请求次数、超时、退避、返回的 token 数、校验和缓存复用信息
仅在运行时显示；需要保留详细诊断可用 `--verbose`。抽取完成仍然只产生 proposed
内容，不代表科学验证。

| 显示选项 | 行为 |
| --- | --- |
| `--progress auto` | stderr 为终端时显示面板；重定向 stderr 时静默（默认） |
| `--progress plain` | 追加主要阶段和计数日志，无动画或 ANSI 控制码 |
| `--progress off` | 隐藏活动，保留结果和错误 |
| `--verbose` | 不带动画的诊断活动日志 |
| `--quiet` | 隐藏进度和成功的人类报告；保留显式 JSON 与错误 |
| `--color never` / `NO_COLOR=1` | 保留终端布局，关闭颜色 |

```sh
qec-graph sync --json --progress plain
qec-graph validate --progress off
qec-graph help progress
```

窄终端优先缩短标签，保留计数。不支持 Unicode 的终端使用 ASCII；`TERM=dumb`
关闭自动动画。MCP 使用普通服务活动日志，stdout 始终保留为 JSON-RPC。
设计参考 [Rich progress](https://rich.readthedocs.io/en/latest/progress.html)
和 [Command Line Interface Guidelines](https://clig.dev/#robustness)。
渲染器不引入新的运行依赖，现有 JSON 报告保持兼容。

| 任务 | 从工作区根目录运行的命令 |
| --- | --- |
| 创建工作区和 AI 配置，不抽取内容 | `qec-graph init` |
| 不联网查看当前 AI provider | `qec-graph ai status` |
| 用一次探针测试 AI 接入 | `qec-graph ai test` |
| 列出待审核的 AI proposals | `qec-graph ai proposals --json` |
| 预览待处理输入 | `qec-graph sync --dry-run` |
| 导入并保留收件箱副本 | `qec-graph sync --keep-inputs` |
| 查看包和失败详情 | `qec-graph status --json` |
| 列出待处理和隔离文件 | `qec-graph inputs list` |
| 移走失败包 | `qec-graph inputs quarantine broken.zip` |
| 把包放回收件箱 | `qec-graph inputs restore broken.zip` |
| 重新检查整个归档并重建派生工作区 | `qec-graph rebuild` |
| 先导入收件箱，再从归档重建 | `qec-graph rebuild --include-inputs` |
| 导入或重建但不生成 Obsidian 页面 | `qec-graph sync --no-human` 或 `qec-graph rebuild --no-human` |

成功导入在归档、验证和发布后清除收件箱副本。失败包保留以便重试，partial 批次
退出码为 2。用 `status --json` 查找有歧义的来源树和入口候选。工作区说明展示
如何固定入口并登记显式上游版本。[工作区配置](workspace.zh-CN.md#建库和日常操作)

隔离会保留文件、归档 blob 和收据。status 用哈希标识已归档内容，并单独列出
被隔离输入。`sync` 读取收件箱，显式 `rebuild` 仍检查整个归档。

用 `qec-graph doctor --json` 诊断配置、CURRENT 和收件箱问题，不做修改；它报告
工作区元数据和计数。用 `validate` 校验归档和快照哈希。
`qec-graph snapshot list` 显示当前工作区 release 和本地保存的 registry 状态，
包括可能从未发布的候选。

## 退出码和脚本输出

在命令前或后传 `--json`，请求详细工作区报告和带版本的 CLI 错误。成功 JSON
报告保留各命令自己的字段。partial 工作区操作仍返回完整报告，包括计数和单个
失败，并退出 2。`status --json` 包含所选 release 的库存计数和 Obsidian 视图
状态。没有匹配观察时视图为 `unknown`。视图新鲜度与包状态、退出码分开报告。
用 `qec-graph version --json` 读取 JSON 格式的已安装版本。

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功完成 |
| `1` | 输入、存储、验证或内部错误 |
| `2` | partial 操作，或带失败的验证报告 |
| `4` | 找不到必需文件或精确查询目标 |
| `5` | 写者持有锁，或收件箱移动会覆盖文件 |
| `64` | 无效命令语法 |
| `130` | 被中断 |

例如，`qec-graph --json check-css --hx missing.json --hz hz.json` 返回
`envelope_version: 1` 和 `ok: false`。其 `error` 包含 `code`、`message`、
`hint`、`details`、`command` 和 `scope`；可选字段可以为 `null`。这些错误写到
stdout，脚本在成功和失败时都解析同一流。`mcp serve` 把 stdout 留给 MCP 帧，
启动错误写到 stderr。不加 `--json` 时，`query-tool` 保留 read tool 的响应；
加 `--json` 时，查询错误还包含 command、hint 和 envelope 版本，固定 release
或 snapshot scope 仍然附带。用 `--verbose` 把工作区阶段写到 stderr，或用
`--debug` 查看意外 CLI 失败的 traceback。工作区配置或 CURRENT 指针损坏时，
错误给出路径；运行 `qec-graph doctor` 做只读检查。

给 `mcp serve` 传 `--verbose`，或在 MCP 服务器环境设置
`QECGRAPH_LOG_LEVEL=DEBUG`，可把请求帧大小写到 stderr。内部错误诊断包含
数字请求 ID 或字符串 ID 的短哈希。请求文本、工具参数和来源段落不进入诊断。

`workspace sync` 和 `query search` 分别与快捷命令 `sync` 和 `search`
共用处理器。用 `qec-graph help mcp serve` 查看 MCP 服务器的选项和示例。
`qec-graph help errors` 和 `qec-graph help json` 说明脚本输出。

`--quiet` 隐藏进度和成功报告，保留失败及显式 `--json` 报告。`--color never`
关闭摘要颜色，`--color always` 强制开启。默认 `auto` 下，非空 `NO_COLOR`
关闭颜色，`FORCE_COLOR=1` 即使在重定向输出中也开启。动画需要交互式终端。

## 管理 Obsidian vault 和研究记录

把工作区的 `human/` 目录作为 Obsidian vault 打开，按 `YYYY/MM/` 浏览
`一作姓_文章前两个词_thoughts.md`。每篇论文只有一份笔记，包含九个 ThoughtsGraph 问题、
AI 回答和原文依据。最前面依次放 YAML 的 `tags`、`link`、`title`、`author`，
tags 是文章主要主题。文件名只取一作姓，目录优先取 arXiv 包名里的 `YYMM`，例如
`2611.12971v2.tar.gz` → `2026/11/`。运行 `qec-graph human build` 从当前 machine release
重建，不调用 AI。

个人笔记放在生成的 vault 之外。发布和恢复状态放在 `.qecgraph/`，渲染器按现行记录
替换和清理生成的笔记。[布局和文件归属](workspace.zh-CN.md#obsidian-和机器访问隔离)

用 `qec-graph software import-seed` 加载自带软件目录，用 `qec-graph software coverage` 查看覆盖。[研究查询](workspace.zh-CN.md#研究查询和审核)

## 从 CLI 查询工作区

```sh
qec-graph search 'hypergraph product' --workspace "$workspace" --limit 10
qec-graph show "$identifier" --workspace "$workspace"
qec-graph context "$identifier" --workspace "$workspace" --depth 2
```

`show` 和 `context` 使用精确结果 ID。`deps` 和 `impact` 遍历已登记的图依赖。
传 `--release` 把查询固定到特定工作区 release。这些命令返回与工作区 MCP 的研究工具
相同的 JSON envelope 和证据范围。

### 查看方法实现

用 `query algebragraph` 查找与论文版本绑定的方法 ID，并比较精确标签。
MCP 工具 `qec_query_algebragraph` 提供相同的只读视图。
[AlgebraGraph 视图与筛选条件](data-and-search.zh-CN.md#探索-algebragraph)

```sh
qec-graph query algebragraph --workspace . --kind decoder --query MWPM --code 'Surface codes'
qec-graph query algebragraph --workspace . --kind decoder --view compare \
  --name 'Minimum-weight perfect matching' --name 'Union-find'
qec-graph query algebragraph --workspace . --view implementation --identifier "$method_id"
```

将 `method_id` 设置为列表返回的精确方法 ID。`author_reference` 返回论文引用的实现链接。
`author_listing` 返回已登记的代码原文。`needs_attribution` 表示证据尚未确认归属哪个方法。
`not_found` 表示在已登记来源中未找到实现证据。查询不会打开外部链接或执行代码。
`independent_reproduction` 表示随包提供的独立复现，代码绑定到精确的论文版本和来源区间。
[可运行的复现示例](../../qecgraph/reproductions/README.md)

在可写工作区运行 `ai implement`，先核对可用的实现证据，在论文细节充分时起草代码和测试。

```sh
qec-graph ai implement --workspace . --all --dry-run
qec-graph ai implement --workspace . --method-id "$method_id"
```

`--dry-run` 报告处理决定，不写入或发送模型请求。`--all` 在配置的 AI 预算内处理待办方法。
调用模型需要启用并配置 provider，同时显式设置 `[ai].allow_source_upload = true`。
工作流保留可用的作者证据，将归属待确认的证据留给审核，并可返回 `insufficient_evidence`。
`agent_proposed` 包含未执行的代码和测试，不具有 `verified` 状态。

## 复现检查

维护者可用版本 tag 构建单文件可执行程序，并在发布 GitHub Release 资产前检查
Python wheel 和源码分发包。工作流对每个目标运行安装器回归，并把安装后的
可执行文件和 wheel 检查报告保留为 workflow artifacts。单独的 PyPI 工作流
接受已发布 tag，在上传前检查分发哈希。启用时，为仓库的 `pypi` environment
配置 reviewer，并向 PyPI Trusted Publishing 注册同一 environment 和
`pypi-publish.yml`。
[PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

在已安装 Python 环境的仓库根目录运行
`python tools/reproduce.py --out build/reproduce`，执行回归套件和自带端到端示例。
发布报告覆盖已安装包、迁移、真实来源、MCP 和 macOS 隔离检查。
[发布验证](../../validation/README.zh-CN.md)

## 进度展示

活动事件位于 `core/progress.py`，独立于终端输出。`cli/progress.py` 中的上下文
局部订阅者在 stderr 渲染琥珀色活动面板；每个 AI worker 获得独立复制的上下文和
嵌套任务身份。已知阶段总量使用紧凑 Braille 微点阵（一个字符高度内四排点，最多
12 字符宽）、已完成单位及一位小数百分比，全部完成前不显示
100%。未知总量使用动画和耗时，不伪造百分比或 ETA。各主要阶段独立计数；发布、
网络等待及隔离的人类视图渲染保持不定量状态。只有显式标记保留的主要阶段结果
追加到动态区域上方，包含真实计数和耗时。辅助步骤更新临时详情，不改写主阶段
身份或重置计数。完成和排队的子任务及最终点阵不保留，失败和中断汇总到主阶段。
类型化步骤事件标明当前运行的 AI 任务。批次总量按每篇待处理论文四项计算，包含
尚在排队的包；成功或复用只计一次，失败不计入完成数。加锁更新保证并发计数
单调递增；完成的论文离开实时面板后，其计数仍保留在总进度中。
每次 provider 请求在 `AI` 旁独立显示呼吸灯，与点阵分离；固定居中的圆点只改变
亮度，不切换字形或纵向位置。灯表示本地请求仍在运行，
不表示模型内部进度。provider/model、超时、尝试次数、退避、返回的 token 数和
响应校验均可查看。超出视口的活动循环显示；历史只保留主要结果。
详细诊断日志可通过 `--verbose` 显式开启。
CLI 在分派每个业务命令前启动活动。报告输出前只清理动态区域；完成、错误和中断
保留最终记录并停止刷新线程。帮助/版本立即返回，MCP
使用普通服务日志。非 TTY stderr 默认静默；`--progress plain` 提供主要阶段的
追加日志。`--progress off` 和 `--quiet` 抑制活动，包括 `--json` 模式。
终端宽度、Unicode 和颜色设置只影响展示；stdout 数据和退出码保持原契约。

视觉参考：[CodeGraph v1.6.2 的 `shimmer-worker.ts`](https://github.com/colbymchenry/codegraph/blob/6560052a6f856855d3f71eee838fd66ccfa4285d/src/ui/shimmer-worker.ts)，
实际 commit `6560052a6f856855d3f71eee838fd66ccfa4285d`，
[MIT 许可证，版权 2026 Colby Mchenry](https://github.com/colbymchenry/codegraph/blob/6560052a6f856855d3f71eee838fd66ccfa4285d/LICENSE)。
已检查本机 v1.6.2 的字形与流光模块，参考其紧凑密度、琥珀色范围
（`#a06409`–`#fbbf24`）、弱化边线和绿色完成标记。QEC Graph 的 Braille 填充、
亮度动画和持久历史均自行用 Python 实现，未引入参考项目的实现代码。
