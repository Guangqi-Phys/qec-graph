# 数据与检索

> **状态：当前（0.6.x）。** 研究记录、证据策略和查询契约。

> **中文** · [English](data-and-search.md)

QEC Graph 保存原始来源、从来源抽取的图，以及带版本的研究记录。搜索结果指向
实际提供查询的机器 release，因此之后可以把结果追溯到同一份数据。

## 本页目录

- [工作区保存什么](#工作区保存什么)
- [五种图如何配合](#五种图如何配合)
- [研究记录类型](#研究记录类型)
- [按关键词、来源或结构化字段检索](#按关键词来源或结构化字段检索)
- [探索 DataGraph](#探索-datagraph)
- [探索 AlgebraGraph](#探索-algebragraph)
- [AI proposals](#ai-proposals)
- [读取和复现查询结果](#读取和复现查询结果)

> [!IMPORTANT]
> 字段标记为 `known` 只表示已绑定证据，不表示论文定理已获数学验证。
> 距离界、审核状态和 Lean（延期）是彼此独立的证据维度。

## 工作区保存什么

| 层 | 内容 |
| --- | --- |
| 原始来源 | `archive/` 按 SHA-256 保存提交包字节，并保存带原始文件名和认领时间的收据。registry 跟踪来源树、选定入口、处理结果，以及已知时上游 work/version。抽取失败仍可有已登记的 `source_artifact`。 |
| 来源图 | 解析后的 LaTeX 文件与块，如定义、定理、证明、公式、表格和图片。节点带来源路径、行/字符区间和内容哈希。边表示结构、引用，以及明确限定的证明或依赖关系。 |
| 研究记录和资产 | QEC 对象、实验和软件的类型化记录，以及精确修订链接和字段级证据。矩阵、电路或数据文件等登记资产带字节长度和内容哈希。查询只暴露绑定到合格记录的资产。 |
| Release 和状态 | `machine/` 保存不可变 release、来源快照、记录和查询索引。运行状态报告包计数及生成视图是否最新。 |
| 人类视图 | `human/YYYY/MM/*_thoughts.md` 每篇论文一份派生问答笔记。个人笔记放在 `human/` 之外。工作区 MCP 从 `machine/` 读取。 |

导入论文会为受支持 TeX 创建来源图，并可对识别出的参数记法生成
`code_parameters_mention` 提案。提案带来源位置和未解决字段。结构化码参数、距离界、
实验条件和性能点依赖显式记录和证据。来源链接保留论文实际报告的内容。
数学检查和语义审核携带独立证据。Lean 在 0.6.x 中延期；任何实验 Lean fixture
都不是验证结论。[图语义和数据契约](../design/DESIGN.zh-CN.md#4-数据契约)

## 五种图如何配合

SourceGraph 提供文档层级、原文与精确来源位置，包含定义、假设、证明、公式和正文中的
一般提及。LemmaGraph 只列出可识别的 TeX 写法中原文明确声明的定理（Theorem）、
引理（Lemma）、推论（Corollary）和猜想（Conjecture）。收录不要求有证明或经过验证。
正文中的一般提及和仅由 AI 提议的内容不收录。LemmaGraph 条目保留声明本身，证明文字可在
SourceGraph 阅读。

控制台从选定的发布版本读取原文，识别定理环境、作者通过
`\newtheorem` 声明的别名、`\proclaim` 和部分手排标题。打开来源证据可核对声明原文和行号。
手排声明的抽取状态为 `proposed`。在类型菜单选择“猜想”，可将筛选后的页面
`#search/lemma/conjecture` 存为书签。输入 `Theorem 12` 或 `Conjecture 2` 可匹配原文明确写出的对应标题，
同号的不同声明分别保留。由 TeX 自动排版、未写在源码中的编号不参与编号匹配。
新导出的 `lemmagraph.json` 使用同一规则。历史快照保持原样。

DataGraph 汇集码实例、错误模型与硬件，在身份可确定时合并跨论文的提及并保留原文位置。
AlgebraGraph 收录论文报告的码距、译码与电路优化方法及其实现证据。ThoughtsGraph 保存问题的重要性、
论文采用的思路以及遗留的问题。五种图共享来源版本与对象身份。

```mermaid
flowchart LR
    T["ThoughtsGraph：问题与思路"] -->|"相关记录"| D["DataGraph：码、噪声与硬件"]
    A["AlgebraGraph：算法"] -->|"来源证据"| S
    T -->|"原文引用"| S["SourceGraph：文本与版本"]
    D -->|"来源证据"| S
    L["LemmaGraph：定理、引理、推论与猜想"] -->|"声明区间和上下文"| S
```

例如，要理解某个 decoder 的改进，可以从 ThoughtsGraph 的动机与方法出发，在
AlgebraGraph 核对算法，在 DataGraph 核对报告的码和噪声，再通过 LemmaGraph 查找原文明确声明的结果。
整个过程都能回到 SourceGraph 阅读原文。图中箭头表示阅读路径；实际记录的依赖或关联
以显式、带证据的关系为准。

## 研究记录类型

代码示例使用自带的 13-qubit hypergraph-product（HGP）示例说明
`qecgraph.research` 记录。下面的实验使用假设设置和计数。
[自带 HGP 示例](../../examples/paper/sections/hgp.tex)

### 论文和码

论文列表和卡片离线显示 `arxiv_id` 及其来源。已登记的 arXiv 摘要页 URL 优先于归档文件名中的唯一编号。文件名给出多个不同编号时，编号留空并列出候选项。文件名不会更改已登记的论文身份或引用 URL。

| 记录 kind | 示例 |
| --- | --- |
| `paper_version` | 保存 `work_id`、`upstream_version` 和 `source_snapshot_id`。arXiv 论文的 `v2` 和 `v3` 可以在同一 work ID 下有不同来源快照。 |
| `code_parameters_mention` | 在受支持段落如“A CSS quantum code has parameters `[[13,1,3]]`”中，导入可提议 `n: 13` 和 `k: 1`，保留完整记法和来源区间，并让 `code_ref` 和 `distance_interpretation` 保持未解决。 |
| `classical_code` | 描述经典输入，如带 `2 × 3` 校验矩阵的二元长度三重复码。 |
| `code_family` | 描述普通 hypergraph-product 码这一类。一个 family 可包含许多不同 seed 选择的实例。 |
| `construction` | 指定从两个 repetition seed 构建 HGP checks 的配方。可重建的 `matrix_recipe` 包含域、形状、索引、bit order、公式、recipe 版本和精确 seed 修订。 |
| `quantum_code` | 标识由这些 seed 构建的特定量子码，带 `n: 13`、`k: 1`，并链接其 construction、check-matrix representations 和 distance estimates。 |
| `check_matrix` | 记录实例的具体表示，如 `H_X`/`H_Z` 校验矩阵资产和 qubit 顺序。check-weight 统计指定 check 集、sector 和范围，如 X stabilizers。 |
| `distance_estimate` | 绑定对象和度量。联合 CSS 距离 3 时，`relation: "exact"` 有 `lower_bound: 3` 和 `upper_bound: 3`。weight-3 逻辑 witness 支持 `relation: "upper_bound"` 且 `lower_bound: null`。 |

这些记录让你在 `code_ref` 解析后，从论文记法追到具体实例，再检查矩阵和
距离证据。历史 HGP 示例包含有限枚举检查。

### 电路、实验和结果

假设论文描述该码在三轮 syndrome 下的模拟，并报告 `p = 0.005` 处的逻辑失败率。

| 记录 kind | 示例 |
| --- | --- |
| `syndrome_measurement_circuit` | 把码表示链接到三轮 syndrome 电路，提供时带电路资产和边界条件。深度测量给出计数规则和单位，如 `layers` 中的 `two_qubit_layers`。 |
| `noise_model` | 描述错误发生位置，如每个 CNOT 后的两 qubit depolarizing noise。来源明确时记录是否包含 idle errors、loss、erasure 和 leakage。未解决 channel 字段保持 `null`。 |
| `noise_model_instance` | 把模型绑定到电路并保存 `reported_coordinates`，如 `{"p": 0.005}`。来源明确该轴值对门或其他 channel 的含义时，填写 `resolved_channel_parameters`。 |
| `decoder` | 绑定解码算法和本实验设置，如带指定加权规则的 minimum-weight perfect matching。 |
| `hardware_model` | 记录论文明确说明的假设，如哪些 qubit 可交互、所有 CNOT 是否同时长。 |
| `experiment` | 链接论文修订、码、表示、电路、噪声模型和解码器。精确链接标识报告结果属于哪个电路和解码器。 |
| `metric` | 定义事件、分母和单位，如每个 accepted shot 的错误最终逻辑 parity，以分数表示。每轮速率有自己的 metric 定义。 |
| `performance_curve` | 把同一 performance curve 上的 data points 分组，如三轮实验的逻辑失败率对 `p`。它链接精确实验和 metric 修订。 |
| `performance_data_point` | 链接实验、噪声实例、metric，可选 performance curve。10,000 shots 中 20 次失败、零丢弃时值为 `0.002`。真实记录中，报告值、计数和置信区间在提供时都需精确来源定位。 |
| `execution_environment` | 描述实际运行环境，如操作系统、CPU 架构、解释器和依赖版本。 |
| `execution_run` | 把具体执行绑定到环境和执行证据，如保存的日志和输出哈希。本地复现可用 `experiment_ref` 链接回报告实验。 |

合成 fixture 展示部分数据如何保存。`demo:noise-point` 有轴坐标，但 channel
映射未解决。链接的 `demo:point` 的 `value: null`，因为 fixture 未提供逻辑
失败率。[链接的合成 fixture](../../tests/fixtures/performance_context.synthetic.json)

### 软件和算法

| 记录 kind | 示例 |
| --- | --- |
| `algorithm` | Minimum-weight perfect matching（`MWPM`）标识 `decoder` 可引用的方法。 |
| `software_project` | `software:stim` 标识 Stim 项目及其仓库。 |
| `software_distribution` | `pypi` 生态中的 `stim` 包通过 `project_ref` 链接回项目。 |
| `software_release` | 保存精确包版本，如 manifest 固定该版本时 `version: "1.2.3"`。其 `distribution_ref` 标识所属包。 |
| `software_usage` | 引用可用 `usage_kind: "citation"`。若方法节明确说明 Stim 模拟了某实验，`source_reported_use` 绑定该论文和实验；`locally_observed_use` 绑定真实运行。版本未知时 `release_ref: null`。 |
| `software_catalog_observation` | 记录带日期的观察，如元数据刷新得到仓库的 `archived` 和 `disabled` 标志。字段证据链接记录 API URL 和响应哈希的 catalog 来源。 |
| `catalog_source` | 标识 catalog 或上游元数据来源及其检查范围，例如自带 seed 记录其覆盖并非穷尽。 |

导入自带 catalog 会创建 catalog、project、distribution 和 algorithm 记录。
usage 记录需要论文或运行实际使用内容的证据，包括已知版本。
[自带软件 catalog](../../qecgraph/catalog/software_catalog.seed.json)

### 研究思路 — ThoughtsGraph

`research_thought` 每条记录保存一项有来源依据的研究思路，九个类别对应
[Human.md](../design/Human.md) 中保留的问题：

| `category` | 保存什么 |
|---|---|
| `problem` | 论文针对的问题或已有工作的局限 |
| `motivation` | 这个问题为什么重要 |
| `approach` | 提出的方法或解决路线 |
| `intuition` | 论文明确描述的直觉或关键想法 |
| `assumption` | 对论证重要的前提或限制 |
| `conclusion` | 报告的结果及其适用范围 |
| `open_question` | 未解决的问题或提出的后续问题 |
| `surprising_result` | 来源指出的不同寻常或反直觉发现 |
| `side_result` | 主线之外的结果 |

“是否解决了问题”需要结合 `approach` 与 `conclusion` 阅读。
`relation_to_prior` 可记录对前人工作的补充、加强或矛盾；来源没有确立关系时保留未知。

每条记录包含 `statement`、逐字原文 `source_quote`、归属 `attribution`，以及指向
精确 `paper_version` 修订的 `source_ref`。`author_explicit` 要求陈述与引用完全相同；
`editorial_inference` 表示人工或 AI 根据引用做出的解读。真实记录的两项内容都需绑定
同一来源区间。引用校验通过不证明论文结论正确，也不会把解读变成作者的原话。

`addresses_refs`、`motivated_by_refs`、`extends_refs`、`contradicts_refs` 关联其他
思路的精确修订；`related_refs` 可关联构造、decoder、实验等研究记录。
`assumption` 思路保存论文前提，不会自动产生经审核的定理依赖。当前来源绑定的 AI 提案
与已登记思路汇入 `human/YYYY/MM/*_thoughts.md`，每篇论文一份，AI 回答仍是 proposed，
缺失答案明确显示。Skill 从 v3 开始同时抽取带引用的书目信息和主要主题，供 Obsidian 属性使用。
Skill v4 读取带行号的正文和附录文件，引用只保留关键短句（建议少于 240 字符，
新抽取最多 480 字符），解释留在回答中。已有提议仍可读取。
检索读取固定的机器 release。[笔记布局和文件归属](workspace.zh-CN.md#obsidian-和机器访问隔离)

### 字段、修订和证据

每条 `qecgraph.research` 记录有 `schema`、稳定 `id`、精确
`revision`、`kind`、`data`、`field_evidence` 和 `is_synthetic` 标志。
引用如 `{"id": "demo:source", "revision": "r1"}` 指定精确来源修订。证据也可
指定来源位置及抽取/检查限制。下面的合成代码示例中，fixture 提供 qubit 数，
construction 仍未知。

```json
{
  "data": {"n": 13, "construction_ref": null},
  "field_evidence": {
    "/data/n": {
      "status": "known",
      "source_ref": {"id": "demo:source", "revision": "r1"},
      "method": "synthetic_fixture"
    },
    "/data/construction_ref": {"status": "not_extracted"}
  }
}
```

未知字段用 `null`。`not_extracted` 表示抽取未完成；`unresolved` 表示链接有
歧义；`not_reported` 要求对来源指定部分做带日期检查；`not_applicable` 和
`conflicting` 记录字段为何没有单一值。默认工作区查询过滤 synthetic 记录和
过期 provider 批准；proposed/draft 记录仍可见并携带 `review_status`，但绝不当作已验证。

research schema 列出受支持 kinds、每种 kind 必填字段，以及可空 `{id, revision}`
链接形状。`x-qec-target-kinds` 注解描述允许的目标 kind。JSON Schema 校验器还
检查证据元数据、受管理资产 ID，以及矩阵 recipe、码参数、界方向、测量单位和
速率等可移植值约束。QEC Graph 检查相关值的一致性、精确目标修订是否存在、
指针是否解析到该值，以及记录是否一致。

[研究记录 schema](../../qecgraph/validators/schemas/research.schema.json)

## 按关键词、来源或结构化字段检索

MCP 的 research profile 与 `qec-graph query-tool` 提供同一套只读工具。
通过 JSON 参数指定视图或筛选条件。

| 目标 | 工具 | 如何开始 |
| --- | --- | --- |
| 按标题、作者、主题或年份找论文 | `qec_list_papers` | 用 `query` 搜索标题或作者，或按 `topic`、`year` 筛选。 |
| 查找术语、标签、来源或记录 | `qec_search` | 传 `query`，可选 `kind`、`limit`、`offset`。用 `kind: "code_parameters_mention"` 聚焦记法提议。 |
| 读取原始段落或记录 | `qec_fetch` | 把结果 `id` 作为 `identifier`。用 `view: "raw"` 读原文，或用 `view: "reading"` 读展示文本。来源区间用半开 Unicode codepoint 偏移。 |
| 读取上下文或跟踪图关系 | `qec_get_context`、`qec_trace` | 传精确 ID 和可选的记录 `revision`。可以限定深度或关系类型。 |
| 过滤码实例 | `qec_query_codes` | 用 `n_min`/`n_max` 过滤码大小。硬距离界需指定 metric ID 和 sector（默认 `joint`）。默认 `verified` 策略要求当前界证据，并接受精确 `metric_revision`。`source_reported` 策略的硬距离过滤要求 `metric_revision`。 工作区的 `source_reported` 硬筛选还要求距离估计绑定该码的校验矩阵表示，并引用当前来源投影中的区间。 |
| 查找性能点 | `qec_query_performance` | 按 `code_id`、`decoder_id`、`noise_model_id` 或 `metric_id` 过滤。`complete_only: true` 只取满足必需上下文的点。坐标选择支持精确或最近报告点，并返回实际报告坐标。 |
| 探索码、噪声模型与硬件 | `qec_query_datagraph` | 查看实体并对其原文提及分页。 |
| 探索论文报告的方法 | `qec_query_algebragraph` | 按类别、名称、码或来源版本缩小范围，并查看实现证据。 |
| 检查工作区状态 | `qec_status` | 传 `{}`，读取最新运行状态及连接的固定知识 release。运行报告缺失或格式错误时 `operational_status` 为 `null`，固定 release 及其覆盖仍返回。 |

例如，导入自带论文后搜索 HGP。

```sh
qec-graph query-tool qec_search --workspace . --arguments /dev/stdin <<'JSON'
{"query":"HGP","limit":5}
JSON
```

把结果 `id` 传给 `qec_fetch` 读取精确来源或记录。MCP 客户端可以列出论文资源，
也可以读取工具返回的 `qec://source/` 段落资源。在本地 CLI 中，`query show`
和 `query context` 接受 `--revision` 来选择精确研究记录修订。
`search TERM --view reading` 返回展示用摘录。`deps` 与 `impact` 分别跟踪依赖与
反向依赖。`query software` 搜索软件目录并返回相关的使用记录。

```sh
qec-graph query codes --workspace . --n-min 10 --n-max 100 --limit 5
qec-graph query performance --workspace . --coordinate-name p --coordinate 0.01 --selection exact
qec-graph query software --workspace . --query Stim --limit 5
```

传 `--release RELEASE_ID` 可对同一工作区 release 重复查询。用 `--machine`
直接查询挂载的 machine 目录。

只导入论文的工作区可以有记法提案和来源段落，而结构化实例或性能查询为空。
距离过滤前检查 metric、sector、界方向和证据策略。性能比较前，先比较返回的
metric 定义、实验和曲线修订、噪声、解码器及未解决条件。
[导入和审核记录](advanced-usage.zh-CN.md#管理-obsidian-vault-和研究记录)

## 探索 DataGraph

用 `qec-graph query datagraph` 或 MCP 工具 `qec_query_datagraph` 查询固定 release。
默认实体视图只涵盖码实例、错误模型与硬件，对应 `code`、`noise_model` 和 `hardware`。
明确的码身份和保守规范化的名称
可以将不同论文的提及归在同一实体下。实体列表省略仅有 `[[n,k,d]]` 等参数的提及和
一般码族。每个实体都保留匹配提及的原文位置。

用 `--mention-limit`（1–100，默认 5）和 `--mention-offset`（默认 0）对实体的
证据分页。对应的 MCP 字段为 `mention_limit` 和 `mention_offset`。继续查看时，
用实体 ID 选中同一实体，并将该实体的 `mention_continuation` 用作下一页偏移。
普通 `limit` 和 `offset` 对结果分页。

默认视图读取已发布的 `datagraph-v5` 投影。在可写工作区正常运行
`qec-graph sync` 会补建投影。重新连接至新 release 即可查询更新后的索引。
查询只读取已发布的产物。归档来源、旧发布、AI 抽取记录和人工整理记录继续沿用
原来的访问入口。使用 `query datagraph --legacy` 或传 MCP 参数
`graph: "legacy"` 可查看历史证据。原有的 `kind=performance` 也走这一视图。
经验证的码距界和绑定实验的性能记录仍可通过 `qec_query_codes` 与
`qec_query_performance` 查询。

## 探索 AlgebraGraph

用 `qec-graph query algebragraph` 或 `qec_query_algebragraph` 查看
论文报告的 `distance`、`decoder` 和 `circuit_optimization` 方法。
用 `query` 搜索名称或原文中的简称，用 `code` 按精确码标签筛选，用 MCP
的 `names` 或重复传入 CLI 的 `--name` 指定比较对象的精确标签。

| 视图 | 返回内容 |
| --- | --- |
| `list` | 方法的原文提及与研究记录，含 ID。 |
| `stats` | 按标签、来源类型与来源版本统计，并汇总适用性与实现状态。 |
| `compare` | 按标签分组，附示例 ID 与报告条件。 |
| `evidence` | 来源区间、引文和研究记录修订。 |
| `implementation` | 各个匹配方法在具体论文版本中的实现证据。 |

`applies_to` 记录论文声明的适用性，`used_with` 记录具体使用情况。
适用性缺失时保留为未知。电路优化条目要求原文明确指出优化方法。原有的
DataGraph 译码、码距或实现查询继续通过 AlgebraGraph 路由。
[CLI 示例和实现工作流](advanced-usage.zh-CN.md#查看方法实现)

从源码目录导出可离线打开的 HTML 目录。将 `$release_id` 设为要查看的机器发布 ID。

```sh
python tools/report_datagraph.py --machine ./machine --release "$release_id" --out build/datagraph.html
```

搜索名称、原文简称、码或论文标题，勾选 2 到 4 项后点 **Compare selected**。
切换筛选条件时会保留选择。点 **View** 可逐条核对论文位置、引文与实现来源。
目录内含来源片段，保存在机器目录和个人笔记目录之外。更新数据后需重新导出。

可选参数 `--assessments FILE` 只在 HTML 报告中附上待审核的复现说明。
JSON 文件的 `format` 为 `qecgraph.method-assessments/1`，`release` 为精确发布 ID。
`items` 数组每项需提供 `method_id`、对应的 `evidence_id`、英文 `reason`、
文件标签或 null 值的 `artifact`，以及 `status`。状态可选 `reference_found`、
`insufficient_evidence`、`needs_review` 或 `independent_reproduction`。
导出器只接受尚未确认实现的方法，校验匹配的 ID。文件标签仅作文字展示，
附加说明不会替换机器证据，也不会触发代码执行。

## AI proposals

可用 `qec-graph ai proposals` 列出 AI 抽取产物。通过校验的条目直接发布为研究记录，来源标为 `ai_extracted`。原文引用标注投影文件和从 1 开始、包含两端的行号范围。

### 提取与阅读研究思路

配置 provider 并启用 `[ai].extract_proposals = true` 后，`sync` 与其他抽取 skill
一起运行 `extract_thoughts`，同时要求 AI 已启用、凭据可用且允许上传来源。
新配置默认开启提案抽取，选择 OpenRouter 和 `deepseek/deepseek-v4.1-flash-1017`，
API key 留给用户填写。
`extract_proposals = false` 时不运行这一步语义抽取；AI 规范化与结构回退另有控制开关。
输出保留精确引用和来源位置，始终是提案；
即使 `attribution` 为 `author_explicit` 也不例外。审核决定不会自动将其转换为
`research_thought` 记录。

当前 [skill v7](../../qecgraph/llm/skills/extract_thoughts/SKILL.md) 给出具体抽取步骤、
九类内容的区分规则和完整 JSON 示例：先区分“要解决什么问题”“为什么值得解决”
“采用什么方法”“实际得到什么结果”，再检查直觉、假设、开放问题、意外结果和旁支结果。
噪声模型、idle/loss、解码器、模拟范围等条件必须与结论一起保留。
缺失类别或上下文写入 `unresolved`，不能凭空补齐；作者逐字原文标为
`author_explicit`，改写、概括和解读标为 `editorial_inference`。

该 skill 生成思路条目，不生成条目之间的关系。`addresses_refs`、`extends_refs`、
`contradicts_refs` 等关系需要另行整理成附证据的研究记录。程序检查输出格式、
来源区间和逐字引用，不能据此保证分类与解读在科学上正确。

输出校验要求回答、元数据、主题词和 `unresolved` 使用英文。开启 AI 的
`sync` 会重试无效或缺失的提议。符合校验的提议保留记录中的 skill 版本与来源绑定。
人类笔记读取相同的机器结果，不另行调用 AI。

通过研究 profile 搜索已绑定来源的思路提案：

```sh
qec-graph query-tool qec_search --workspace . --profile research --arguments /dev/stdin <<'JSON'
{"query":"decoder","kind":"research_thought_proposal","include_proposals":true,"limit":5}
JSON
```

将返回的 ID 传给 `qec_fetch`，查看提案与原文引用，核对原文后记录明确的审核决定。
要发布研究记录，需准备绑定来源的 JSON 并使用
[research 导入流程](advanced-usage.zh-CN.md#管理-obsidian-vault-和研究记录)；
记录仍保留明确的证据和审核状态。

另行搜索已登记的思路记录：

```sh
qec-graph query-tool qec_search --workspace . --profile research --arguments /dev/stdin <<'JSON'
{"query":"decoder","kind":"research_thought","limit":5}
JSON
```

将记录的 `id`、`revision` 传给 `qec_get_context`，设置 `purpose: "thought"`，
读取相关记录与证据；或使用 `qec_trace` 查看类型化关系。整理者解读的关系是 candidate，
跟随这些关系需要 `include_candidates`。缺失组件会明确列出。搜索为空不代表论文没有
相关想法，应继续查询原文并检查抽取覆盖。提案搜索需要显式开启；已登记记录也可能仍为
draft/proposed 审核状态。

## 读取和复现查询结果

用 `scope` 和 `knowledge_snapshot` 标识 release，用 `coverage` 查看已登记或
索引内容。结果 `truncated` 时，在工具支持分页时把 `continuation` 作为下一个
`offset`。响应预算会缩短一页，continuation 从下一个完整结果开始。来源段落
超过响应预算时，请求更小的字符区间。空结果描述你查询的搜索和 release。

MCP 连接在启动时固定知识 release。`sync` 后重新连接以读取新发布 release。
客户端配置来自 `mcp-config` 时，重新生成以更新显式 release ID。CLI 也接受
`--release`，对特定 release 重复查询。
[MCP 配置](../../README.zh-CN.md#mcp)

### 文档阅读 profiles

Workspace MCP 默认使用 `research` profile。`qec_fetch` 接受精确 `identifier`，以及 `view: "outline"`、
`"raw"` 或 `"reading"`。目录用 `limit`/`offset` 分页，来源范围用原始 Unicode
`char_start`/`char_end`。论文分别返回登记源文件，保留 include 边界；章节返回
到下一个章节边界的连续文本，包括子章节。精确 `source_version_id` 不回退版本。

对论文标识调用 `qec_fetch` 并传入 `view: "graph"`。分页结果提供按论文顺序排列的来源节点、父节点 ID、已登记研究记录的引用，以及论文内部的显式边。使用返回的 ID 读取准确原文和记录证据。关系状态保留文字引用与声明依赖的区别。当正文引用键对应唯一的本地 BibTeX 或 TeX 书目条目，且显式 DOI 或 arXiv 编号匹配唯一登记版本时，图谱还会返回出向 `cites_paper` 边。匹配在离线完成，重复键和冲突的身份保持未解析。

`--profile compatible` 只暴露 `search(query)` 和 `fetch(id)`，返回可引用证据单元。
在 `[sources."<source-tree-hash>"]` 中与 `work_id` 一起登记版本对应的公开
`canonical_url`，再 rebuild。不会为本地来源捏造 URL；它们仍可用研究 profile 访问。
通用 fetch 超预算返回 `BUDGET_TOO_SMALL`，可改用研究范围读取或增加会话预算。
`qec_status` 报告全文与仅元数据的覆盖情况。

对 `qec_search` 传入 `unit: "section"`，按原文最近的章节或子章节聚合来源命中。无章节的文字归在论文下。每组保留排名最高的证据及其准确出现位置 ID。默认的证据检索继续返回单独的来源块和记录。

### 可选混合检索

在 `qecgraph.toml` 启用本地投影，然后 sync 或 rebuild。本地模型对词法特征做哈希，
作为离线词法检索基线。可选索引将分块向量保存为按内容寻址的 float32 文件，
跨发布复用内容不变的分块。BM25 从登记原文建立词项，可独立于向量索引使用。
私人笔记不进入索引。

```toml
[retrieval]
enabled = true
provider = "local"
model = "qecgraph-word-char-hash"
model_revision = "1"
dimensions = 512
chunk_chars = 2048
allow_source_upload = false
```

语义 embedding 使用 OpenAI-compatible endpoint：设置 `provider` 为
`"openai_compatible"`，填入真实 `model`、由操作者固定的 `model_revision`、
`base_url`、支持的 `dimensions`、`api_key_env` 和 `allow_source_upload = true`。
表内不存 key。入库与查询必须使用同一个模型/版本空间，仅维度相同不够。

`qec_search` 支持 `mode: "keyword"`（默认使用 BM25）、`"vector"` 或 `"hybrid"`。
`kind` 和精确 `source_version_id` 在排序前过滤。结果报告索引身份与覆盖。
关键词模式先排全词命中，再在同类命中中按 BM25 跨论文排序。工作区 CLI
`search` 使用图文本索引直接查找图节点。`query-tool qec_search` 和 MCP 使用这里的段落发现排序。
embedding 不可用时 hybrid 明确报告关键词回退，纯向量模式返回错误。
原文和记录搜索结果都是发现候选，不证明硬条件成立。显式导入研究记录后用 sync 刷新投影。
写事务发布前检查 `max_chunks` 与 `max_total_chars`，失败时仍可发布来源。运行 rebuild 可重新生成旧格式或损坏的派生索引。

### 研究上下文与精确条件

研究 profile 的 `qec_get_context` 增加 `purpose`：`theorem`、`performance`、
`construction` 或 `thought`。返回完整来源块/记录、类型化证据关系、
`missing_components`、`unknown_fields` 和 `conflicts`。局部定义标为上下文，
不推断为依赖；根陈述不静默截断。

`qec_trace` 接受精确 identifier/revision、`relations`、`direction`
（`outgoing`、`incoming`、`both`）、`depth`、`max_nodes`、`include_candidates`。
stale/unbound/unresolved 边继续排除，候选关系需显式启用。

`qec_query_codes` 保留距离策略，增加 `k_min`/`k_max`、`classification`（如 `css`）
以及必须一起使用的 `check_weight_max`、`check_weight_sector`、`check_weight_scope`。
分类和权重需要当前来源证据；距离与权重必须在同一校验矩阵修订上满足。
`qec_query_performance` 增加精确 `circuit_id`、`source_version_id`、`idle` 和
`loss`（`included`/`excluded`）。未知噪声条件不能满足过滤；报告点不插值。
`comparison_group` 对绑定条件完全一致的结果分组，条件缺失则为 null，不断言数学有效性。

精确查询带分页和字段覆盖，枚举记录。传 `source_query` 可另获明确标记的有界原文候选，
这些候选不计为确认参数匹配。字段没有结果时始终保留原文搜索路线。
