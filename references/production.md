# V4 · 从底图到印刷稿

## 绘制新图

**先查项目历史，再复用旧脚本。** 每轮按[单张连续出图](series-review.md)记录设计，保留同一篇稿件的历史路径。自写 Matplotlib、ggplot2、外部工具和拼版也要在最终 SVG/PDF 上用保存的计划登记。一次只画一张时尤其要检查上轮图型与本轮问题是否相符。项目原有绘图函数可以复用数据处理和版面细节，不能替代本轮选图。

新图遵循[实际栏宽与字号检查](style-check.md)。[R 绘图入口](r-plots.md)可读取用户表格。下方的四套历史组图固定使用原有字号，以便复核旧稿。旧版 `scripts/examples/` 中的早期案例同样只供复现，重新设计时应采用新图规范。

### 一篇稿件共用一份设置

先定栏宽和字体。结合参考与科研问题优先从同一卡选色，必要时再补色，决定颜色与形状分别表示什么，把全部组名登记在[配色表](style-check.md#按名称复用项目配色)，包括暂时未绘出的组。用 [studio.py](../scripts/studio.py) 在项目目录生成新文件，保留原始名称表。无分类数据可用 `--palette` 传本图自选的原色序列，HEX 以逗号分隔，整个序列加引号。有中文时先检查两端已安装的黑体和字形，用 `--font` 指定同一字族。

```sh
python /path/to/skill/scripts/studio.py --style-out style.json --color-map groups.json
```

设置记录字体、四级字号、原色、按名称的颜色、输入色表摘要、轴宽、点径和端帽全宽。换顺序或筛子集照原名查色，禁用按位置循环配色。将同一文件交给 [R 的图层](r-plots.md)和自写 Python 脚本。内置脚本保留各自适合图型的几何，支持 `--color-map` 的入口传原始 `groups.json`。其他专业软件手工落实相同设置，按最终成图[复验](series-review.md)。

### 自写 Matplotlib 或叠加专业库

下例假定项目已从原表准备位置 `x`、每组值 `values`、组名 `groups`、每组符号 `markers`、类名 `names`、整数刻度 `yticks` 和纵轴名 `unit`。将技能的 `scripts` 加入该项目脚本的导入路径。预先列出所有可见文字及次数，包括图例与重复刻度。按任务选择几何，示例适用于独立类别的逐组点。

```python
import studio

with studio.publication("style.json") as s:
    fig, ax = studio.plt.subplots(figsize=(89/25.4, 66/25.4), layout="constrained")
    ax.set_label("Measurements")
    for group in groups:
        ax.plot(x, values[group], linestyle="none", marker=markers[group],
                color=s["colors"][group], label=group)
    ax.set(xticks=x, xticklabels=names, yticks=yticks, ylabel=unit)
    ax.legend()
    studio.export_checked(fig, "figures/Fig1", s,
                          labels=[*names, *yticks, unit, *groups])
```

只有字体、尺寸与线条需要统一时，`studio.publication()` 不预设任何彩色色板，图形循环用黑色，验收仅允许黑白。多组黑白图要另设形状、线型或直接标签。彩色图显式传入所选原色或名称表，旧样式文件按保存的色号复现。

在局部环境中创建画布、画图并导出，退出后恢复先前的 Matplotlib 样式。独立图也可用 `publication(palette=",".join(chosen_inks))`，其中 `chosen_inks` 为本图选择的原色列表。类别名挤压时尝试 35°、45°、55°、60°，优先能分离的浅角。手排或日期轴可传 `auto_angle=False` 并自行测字。无法放下时先换行、转置或拆面。使用 `scatter` 时面积单位是平方点，使用 `errorbar` 时传入的 `capsize` 是端帽全宽的一半。导出产生同名 SVG、PDF、300 dpi PNG 和检查 JSON。检查失败时保留现场，修订时换新文件名。用预定的 `bindings`、`appearance` 和 `tints` 做[对象检查](style-check.md)，组别对调需单独核对。机器无法替作者确认图例摆位和数据含义。

拼版使用 `studio.assemble_checked`，按毫米布置，完成后同样复查字体、8 pt 下限与版面。批准多字族时可传 `fonts=[...]`，须分别核对各字族的字符覆盖。无文字的单独底图仅核验可用的图形与版面项目。另行插入稿件时，按新的实际宽度再验。

### 将反馈保留给下一次调用

维护时先区分能跨数据集复用的决定、针对某类几何的条件，以及仅本稿的偏好。共性规则在主入口和共用实现各有落点。图型相关的修正在相应的绘图函数生效，说明触发条件和保留旧版的方法。换一份未参与修改的数据直接运行默认入口，再造一个应被拦截的错误，确认独立安装也能识别。只发布通用规则、实现和无敏感信息的测试。用户参考原件、实验表及人工复核记录留在获准的工作区。

## 复现随附示例

使用可访问技能文件的 Python 3.11 独立环境。将下列两个路径替换为技能目录和项目内的新目录或空目录。安装依赖后可以离线绘图。只需运行一张时，将 `all` 改成表内参数。

```sh
python -m pip install -r "/path/to/scientific-figures/requirements.txt"
python "/path/to/scientific-figures/scripts/render.py" all --out "/path/to/project/figure-demo"
```

| 参数 | 示例输入 | 版面 |
| --- | --- | --- |
| `quant` | 24 对模拟观测 | 热图、分布与效应量对齐 |
| `microscopy` | 同一视野的免疫组化影像 | 原图、放大窗、扫描曲线和直方图 |
| `tissue` | 代码定义的组织结构示意 | 矢量轮廓、材质和分层标注 |
| `dense` | 与 `quant` 相同的模拟观测 | 16 个分面与跨行布局 |

入口程序将所需脚本和输入复制到输出目录后执行。使用项目数据时在项目副本里修改字段、统计模型与版面。直接运行安装目录下的 `scripts/examples/` 子脚本可能写进技能目录。更换字体后，重新检查刻度、引线和文字边界。

## 对照参考图时看什么
按需打开下面匹配的案例。用参考目录中的同类型图片核对线条、留白和信息量。先做同尺寸少字版，只有读者无法定位时再加字。组图可以共享图例，单面用作独立交付时恢复必要图例和上下文。

- [分布、热图与估计](V4-F1.png) 同行比较时让热图单元、山脊轨道和区间中心一一对应，组别条与符号颜色一致。密度由数据计算，记录核、带宽、单位和显示范围。如果要比较峰高，固定带宽、纵向倍率并注明条件。辅助短线可表示观测位置。位置与颜色已编码的信息不再列一遍。需要相关数值用矩阵，聚焦连接结构时才用弦图。
- [显微图与直方图](V4-F2.png) 用相同窗口号直接关联原图、裁片、扫描带和分布。可比的直方图统一分箱、计数或百分比分母、横纵轴范围及色义。只保留一套图例和外侧刻度。给真实影像加外框、尺度或 ROI 时，保留原图及可隐藏标注。局部裁切从真实数组重取，禁止补画显微内容。
- [组织插画](V4-F3.png) 从可信结构参考核对极性、相邻关系、剖切方向和比例假设。相邻组织共用曲面边界，以路径控制点调整弯曲和宽度。新图选明度有序的离散原色表现方向一致的明暗，保留群体内可辨别的形态变化。低倍保留组织轮廓，高倍才细化胞内颗粒、核质、纤维等。层次与材质为理解服务，杜绝无依据的分子位置和功能箭头。引线端点放大检查，底图不留文字。真实影像和结构示意分开，概念放大写清重绘和转向。
- [16 分面](V4-F4.png) 先试写阅读顺序。横向主比较占据首行，跨行对象承接多个同类面，共享尺度的小图按列固定条件，末行回答剩余相关或敏感性问题。只在科研问题需要时增设分面。留给最小刻度足够空间，装不下先删重复图例或拆图，不以缩字掩盖。检查上下限、剪裁、抗锯齿接缝和跨行索引。类别轴去重叠不能改变实际数值，记录偏移规则。

## 可复用程序
复制脚本到独立项目的 code 文件夹再用，避免改到全局模板。示例以脚本父目录的上层为项目根，建立 data、figures、layers 和 lab-notebook，重放会覆盖同名派生文件。依赖 Python、Matplotlib 3.11、SciPy、NumPy、lxml、PyMuPDF、Pillow，插画另需 ReportLab。检测到 Arial 时优先使用，无该字体时回退到 DejaVu Sans。样例使用预设尺寸、三组各四个特征、24 对模拟数据和固定显微图坐标，迁移时重新计算范围和所有标注。
1. 所有示例复制 scripts/studio.py。定量示例复制 scripts/examples/v4/observations.py 和 quant.py 或 dense.py，复制 scripts/examples/pairs.csv 至 data。影像示例取 scripts/examples/v4/microscopy.py 和同目录 ihc.png、source.txt、LICENSE.txt，脚本放 code，影像及来源放 data。插画取 scripts/vectorart.py 和 scripts/examples/v4/tissue.py。运行对应主脚本。示例不要求启用外部服务。
2. 新图先按[验收清单](style-check.md)准备规则并复制 style_guard.py 和 palettes.py，调用 assemble_checked(name,w,h,panels,rules=rules)。随附旧例仍用 assemble(name,w,h,panels)。每项为分面号、左、上、宽、高、底图函数、可选标注函数，单位毫米。底图函数用 p.ax(x,y,w,h,name) 或 p.layer(name)。程序先导出单面 SVG 与 PDF，再建立相同画幅的透明标注层。按左上角坐标平移合成，自动为 SVG 标识符加前缀，记录轴位置和 SHA256。检查跨面裁切、图例和字号，矩形边界校验不能代替目视。
3. 若采用 R、ComplexHeatmap 或其他专业作图程序，也先导出文字可编辑的 SVG 和等尺寸 PDF。studio.join 接受成对的同名 SVG 和 PDF 路径前缀，SVG 需具有从零开始且单位与 PDF 点数相同的 viewBox。存在复杂 CSS、脚本或外部链接时先确认兼容性，必要时用专业矢量编辑工具拼版。不能仅嵌入一整张 PNG 作为矢量交付。
4. 验收前取原表复算标注，检查轴范围覆盖原始数据及置信带，核验单面与整图中的矢量路径和影像引用。分别重开 PDF 及 SVG，重点查字体替换、笔画、图层、渐变、透明度和标尺。预览不合格返回相应阶段修复，写明未实测的软件与打印条件。
