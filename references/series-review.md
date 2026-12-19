# 整组图的设计与验收

从一张图扩大到一篇文章时，先把问题、证据、图型和交付检查分开。优先通读已有图注和输入表。若项目正在运行或只允许审查，在独立工作区用获准的文件或等结构模拟表复现。避免改动原图和运行环境。

## 单张连续出图

新项目第一轮也使用下列两步。固定项目根目录为工作目录。默认历史是 `lab-notebook/figure-series.json`。从别的工作目录运行，或同一项目内分稿件管理时，**两步都用同一条** `--series <稿件目录>/lab-notebook/figure-series.json`。别把它放在逐轮清空的临时目录、全局安装目录或共享到不同项目。输出和计划目录每次取新名称。

先写本轮 `design.json`。示例为一张普通图，主图或重要图设 `"important": true`。单图交付同样可以保留内部备选。

```json
{
  "id": "F01", "question": "哪些类别的总产出更大？",
  "unit": "独立批次，kg", "readout": "各组均值与样本标准差，原始观测保留",
  "task": "amount", "family": "bar", "alternative": "distribution"
}
```

先运行计划，再绘图、核对数据和检查两种格式的实际渲染，最后登记。下方 `scripts` 指安装目录下的脚本位置，运行时保持工作目录在项目根。老项目首次使用默认历史时，自动读取根目录 `figures/` 的最近六对同名 SVG/PDF。要改用别处的终稿，显式给 `--prior <目录>`。创建自定 `--series` 时只导入明确给出的 `--prior`。导入只看第一层，跳过常用草稿与面板后缀，按修改时间近似排序。混放时先在本项目单独列出终稿副本。已导入的历史保留到下一轮。

```sh
python -B scripts/batch_review.py --plan design.json --out lab-notebook/F01-plan
python -B scripts/batch_review.py figures/F01.svg --design lab-notebook/F01-plan/plan.json --out lab-notebook/F01-check --strict-print --fonts Arial
```

| task | 优先候选 family |
|---|---|
| amount | bar、distribution |
| composition | stack、matrix |
| transition | flow、matrix |
| distribution | distribution、scatter |
| interval | interval |
| paired | paired、scatter |
| profile | matrix、bar |
| trend | line、matrix |
| association | scatter、matrix |
| overlap | upset、venn |
| change | waterfall、bar、paired |
| other | other，记录具体读法 |

整版还要在设计中填 `panels` 数组，各元素均须有 `question`、`task`、`family`。以主读数为整图任务。无论哪个入口画图，先列清同一图的完整数据、零点、分母、量纲、估计和不确定性，再选两个不同家族。历史里同一图 ID 的修订不当成新图。

计划返回建议与信号。重要图、任务与图型不匹配、多个问题沿用同一画法、与最近六幅中两幅同型或沿用不同任务的图型时，需实际对照。验收会根据当时的历史和成图重新判断。只有配色相同无需换色。对照使用同一份数据、估计定义和最终栏宽。主读数或统计含义丢失的方案淘汰。示例在第二条命令后增加：

```sh
--alternative trials/F01.svg --reason "主稿保留柱高与全部观测，分布稿的组均值较难直接比较"
```

位置参数永远放要交付的那一稿。选择计划中的第二种方案时加 `--select alternative`，把另一稿放在 `--alternative` 后。两稿均需同名 PDF。打开联系表和原宽图，追踪具体数值并记录取舍。仅改点径、颜色或标题不能充当新结构。若用户明确指定、同任务同图型同单位需直接可比、或本题必须读效应区间，分别使用 `--keep specified`、`--keep comparable`、`--keep interval` 并附 `--reason` 说明具体依据。不可为做花样改画不合统计含义的图。

### 核对范围

- [项目历史](../scripts/series_review.py)只记项目标识、图号、设计摘要、文件摘要和图形类别。勿在问题或读数中填个人标识。计划与项目绑定，别把别篇文章的计划复制过来。相同 ID 修订后替换旧记录，重复运行不增加次数，给同一 SVG 换 ID 会被拦截。两人并行时，验收时重读历史。锁冲突等另一进程写完重试，同号版本有变化则重做计划。历史损坏应从备份恢复，禁止清空后跳过重复检查。
- [图形识别](../scripts/mark_profile.py)用单页矢量 PDF 的实际线段、点、柱、网格、分布轮廓和流带提供线索，另查 SVG 区间对象。四分位横线、柱上误差帽和矩阵旁的范围不直接等同于森林图。形态判断无法理解科学含义，复杂拼版、栅格、罕见图形可能无法分辨。识别不足时回到单面核对，保留待审状态，不能把改名当换图。
- 两稿的目标宽度相差超过 0.15 mm 时会拦截。需要同宽缩放时，用 `--print-width-mm` 指定共同宽度并复查缩放后字号。保留与 `figures/` 同级的绘图记录。能核实两稿的输出摘要时比对其中的输入摘要和单位。复制出来的单张成图、自写脚本或缺少这些记录时，`source_check: manual` 表示需手工回查两稿原表、单位、误差和变换。自动比对通过也不能代替逐值核对。
- 查 `review.json` 的 `series`。只有 `recorded` 或 `unchanged` 表示登记成功。`blocked` 表示内容、实际印刷或跨轮检查失败，退出 1，不会将失败稿计入历史。改稿用新验收目录。所有目检与解释单独记在项目日志，`visual_review` 不会被脚本自动签字。
- 旧式单图命令在当前工作目录内尝试对照同目录成图，返回 `untracked`，不写历史。已启用默认项目历史后，漏掉计划的单图登记会报错。明确只检查已有原稿用 `--standalone`。批量清单、目录审查、只做配色和版式检查均不能替代逐张登记。

## 开画前

1. 逐图写下读者能查的一件事、独立单位、分母、缺失、区间来源、栏宽和希望读者实际找到的一个值。先看[选图与二次加工](chart-selection.md)，为主图准备一种直接读数的画法和一种保留更多结构的候选。明确的单图请求只交约定数量。
2. 先按问题配图型。相同变量跨图保留颜色、组序和单位，改变读者任务时重新考虑构图。数量有合理零点时试[柱图](bars.md)。例如 8 组柱上叠重复点时，试加均值与误差读数，核对最密一对柱和最大的观测。回归系数、风险比的区间及其跨越参考值的情形则保留森林图和相应参考线。
3. 同表试绘时，先选最难读的对象。用[组成与转移](composition.md)比较总量、组内比例与真实转移。用[多来源矩阵](profile-matrix.md)区分原序查值、同尺度方向比较和聚类后的范围。用[连续测量](distribution.md)检查超限、个体和分箱敏感性。若换版使分母、原始点或缺测消失，退回更清楚的一版。
4. 选择一套可在相邻面追踪的编码。按[精修与打样](finishing.md)比较灰度与色觉模拟，在真实字号下检查柱端数字、误差帽、流带交叉和浅色格。备选只换色时用 `--recolor-of` 验证位置。试布局时保留原值和统计口径，另记录变更理由。

## 同一数据的两次阅读

调用柱图、组成、分布和矩阵脚本时，默认用 `--edition main`。另存 `--edition detail` 供核对。两版使用相同输入、统计方法、组序、阈值和轴限。要严格使用原色，另加 `--strict-colors`。主图减少重复数字后，必须还能找到真零、缺测、方向、组别和分母。不足时补回必要标注，例如不到半毫米的非零柱旁需要读数。

1. 把每张主图、对应查数稿和最贴近的参考原图按比较任务并排。先明确借鉴的是组距、色层、坐标、标签或跨面关系。参照中有显著性符号、分组或结构，但本表没有依据时，不照搬。只有局部可比就写清范围。
2. 隐去说明读图，先指出第一眼所见，再从原表指定一条最难核对的记录。沿行、列和跨面检查同一对象，比较两处同值的条长。按实际栏宽、灰度和色觉模拟检查。把读错的位置、修订前后文件及复查结果写入该图记录。
3. 压力测试用独立模拟表，不改变项目原值。用 `sorption.csv` 检查 4–6 个重复、不同离散度与端帽避让，用 `film.csv` 交叉查看 228 个观测的雨云与直方图。用 `composition_paths.csv` 核对相同计数、不同来源分母，用 `profile.csv` 核对并列值、近零柱、缺失和 A09 的真零。保持原表和模拟用途标识。
4. 批量审查可依据原色及允许的白底配方推测色卡。逐图的配方与对象仍须用 [style_guard.py](../scripts/style_guard.py) 对照绘制前的规则。评审记录注明最弱一项和所需补证。脚本不作审美评分。

## 单图、外来图与组图的实际栏宽

```sh
python /path/to/skill/scripts/batch_review.py Fig.svg --out proof --standalone --strict-print --print-width-mm 89 --fonts Arial
```

命令只读图件。`--print-width-mm` 为等比插入后的实际宽度，缺省取 PDF 自身宽度。用源文件的嵌字字号乘以实际宽度与原宽的比值。若把 180 mm 的 8.5 pt 原图缩到 89 mm，最小字只剩约 4.2 pt，应按单栏重排。若先裁边、非等比缩放或插入后另加文字，必须检查最后导出的整版文件。

`--min-pt` 默认 8。由目标期刊另定下限时写明依据。`--fonts` 可列多个获准字族，含空格的名称加引号。不传时报告字体并查嵌入，不限制具体字族。清单中每项可用 `"print_width_mm": 89, "min_pt": 8, "fonts": ["Arial"]` 覆盖全组设置。用 `--strict-print` 让过小、缺字层、越界、未嵌入及字族不符等错误中止验收。`review.json` 中的 `print_ok` 与内容项 `contracts_ok` 独立。逐项看 `figures[].print` 的实际字族、字号、缩放比与人工提示。文字碰撞、颜色、图例、脚注和必要性仍须逐图复看。

## 汇总审查

[batch_review.py](../scripts/batch_review.py) 接受单张 SVG、只含单页成图的目录或 JSON 清单。每幅 SVG 同目录下须有同名 PDF。目录模式只找顶层 `*.svg`，若同时有单独面板和整图，使用清单避免双计。不给 `checks` 时仍查印刷字号和版面，省去自定义内容计数。输出目录须为空或尚未创建，避免覆盖人审记录。

```sh
python /path/to/skill/scripts/batch_review.py figures --out lab-notebook/first-look
python /path/to/skill/scripts/batch_review.py plan.json --out lab-notebook/checked --strict-print
```

下面的 `plan.json` 对应[分布例 C11](distribution.md)的两面。图路径相对清单，图注路径相对其 SVG，示例 `caption.txt` 可写“共 6 批，每批分别统计两侧超限率。”。写清单时从原表或预先冻结的设计取得计数和位置。不要把导出图的实测数填回期望值。

```json
[
  {
    "id": "C11", "svg": "figures/C11.svg",
    "family": "ridgeline", "question": "超限集中在哪一侧",
    "checks": [
      {"match": "item0_item0_g*-shape", "count": 6, "panel": "p0",
       "inside_mm": [0, 0, 112, 119.2], "caption": "../caption.txt", "phrase": "共 {n} 批"},
      {"match": "item1_item0_g*-track*", "count": 12, "panel": "p1",
       "inside_mm": [113, 0, 180, 119.2]}
    ]
  }
]
```

- `id` 为简短、不重复的 ASCII 名称。`family` 与 `question` 由作者提供，同一问题或图型使用相同写法。`match` 为区分大小写的通配符，按唯一 SVG ID 匹配。一项规则中每个 ID 指向一个路径、文字或本地路径符号实例，或仅含该对象的组。不能把父组和子对象同时当成两条记录。`count` 为该规则的目标数量。可用 `phrase` 中唯一的 `{n}` 在纯文本中查找对应整数和上下文。此项不会理解整段语义或检查别处的矛盾。
- `panel` 查祖先组。`inside_mm` 从画布左上角量左、上、右、下边界，支持平移、绝对 M/L 路径顶点、文字基线锚点及 use 原点。复杂曲线、裁切后轮廓、字符包围框与完整 CSS 可见性需另查。先做[对象绑定和样式核对](style-check.md)，再核对 PDF 与 SVG 的版面。复查源数据时将缺测、真零、分母和误差端点作为独立检查项。
- `review.json` 记录已查规则、每图错误、重复提示与联系表 `sheet-*.png`。正常完成退出码为 0，内容规则不符、缺 PDF 或严格模式的印刷错误为 1，格式与读取错误为 2。即使 `contracts_ok` 为真，也只代表执行过的规则未报错。`visual_review` 保持 `pending`，实查结论另存。
- 整组提示来自作者的图型、矢量几何、能唯一对应的明示 HEX 色卡，或同前缀的 `-ci/-cap0/-cap1/-value` 组合。出现至少三张且涉及两类问题或覆盖至少半批时提示。看联系表中的主轮廓、信息密度和重叠编码，记录保留或替换的具体理由。没有最低图型数或色卡配额。

## 开发回归

在源码仓库根目录运行 `python -B -m unittest discover -s tests -p test_series.py`。这项测试在临时目录逐一重画 14 个模拟例子，再核对组合审查与预览页数。完整测试用 `python -B -m unittest discover -s tests`。便携包保留脚本、表格和复现说明，开发测试在仓库的 `tests/` 中。

## 最后复看

在原始宽度打开每张 SVG 和 PDF。从数据中选一条能跨面追踪的记录，逐面核对，放大极值和最拥挤位置。核对灰度、常见色觉缺陷下的区分线索。改稿后重跑检查，重开源文件，实改副本中的文字与图元，再恢复并重新导出。把设计取舍、预览、改前改后和未完成检查一起留在工作目录。
