# 独立连续观测的分布

[distribution.py](../scripts/distribution.py) 按原表首次出现顺序分行，组间共用测量单位与横轴范围。D04 从 [deviation.csv](inputs/deviation.csv) 的 6 批、237 个模拟读数计算两侧超限率。D05 和 D06 用 [film.csv](inputs/film.csv) 的同一组模拟膜厚，比较个体、平滑峰形与原始箱频数。两份模拟表没有配对关系。

按[环境要求](production.md)配置，在空目录中运行并替换下列路径。命令行和 Python 的 `render()` 均默认生成主图 `main`，供比较形状和方向。逐项核对时加 `--edition detail`。比较两个版本时请分别运行在两个目录中，避免同名覆盖。

```sh
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name D04 --view ridge --unit "Thickness deviation (nm)" --bw 0.28 --limits -1.5 1.5 --edition main
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/film.csv --name D05 --view rain --unit "Film thickness (nm)" --bw 2 --edition main
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/film.csv --name D06 --view hist --unit "Film thickness (nm)" --bins 20 --edition main
```

## 从图回到原始记录

- **D04 超限方向**。`ridge` 左侧画高斯核密度和实际观测位置，同值刻痕加长。主图右侧共用零轴，左、右分别给出严格低于下限、严格高于上限的观测百分比，均以该批总数为分母。空心圆表示两侧都是零，最右列为含两端点的区间内计数及分母。查数版逐侧列数。D 批平滑曲线延伸到 1.5 nm 以外，原始值却有 44/44 在限内。超限率只从原始读数计算，限值须由研究问题提供。
- **D05 个体与分位数**。`rain` 主图用半密度显示平滑形状，彩点保留每条记录，黑线从第一四分位数连至第三四分位数，空心圆标中位数。查数版用竖线标中位数并另列数值。分位数按线性插值计算。点径全图一致，避让只沿纵向移动。点无法分开时改用分箱或增大版面。Film B 的中位数为 48.25 nm，单看中位数会漏掉右侧第二组点。
- **D06 箱频数**。`hist` 各组共用 4–40 个等宽箱和同一计数纵轴，默认 16 箱。各箱左闭右开，末箱含右端点。主图给零起点与整数刻度，查数版在箱数不超过 22 且最高频数小于 100 时直接标出非空箱计数。这里选 20 箱，范围 30–90 nm，宽度 3 nm。Film D 的 77.2 和 83.7 nm 各落入一个只有一条记录的箱。组量不等，跨组比较柱高时请同时看 n。判断峰形是否稳定时可改变箱数和带宽复查。

## 核对早期样图

[早期 C11](series-gallery.png)把低于下限和高于上限的读数分列。以下 C 系列查数版都使用 237 个模拟偏差值，C12、C13 与 D05、D06 的输入不同。

```sh
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C11 --view ridge --unit "Thickness deviation (nm)" --bw 0.28 --limits -1.5 1.5 --edition detail
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C12 --view rain --unit "Thickness deviation (nm)" --bw 0.28 --edition detail
python -B /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C13 --view hist --unit "Thickness deviation (nm)" --bins 21 --edition detail
```

## 模拟输入与适用范围

`film.csv` 的 Film A 至 E 分别有 38、52、43、63、32 条记录，共 228 条。为演示稀疏右尾，D 组最后两条大读数在模拟设计中指定，所有记录一并用于统计。任何一组都不代表实测材料性能。下列代码按原次序重建模拟值，CSV 按 `A01,Film A,51.9` 格式逐行写出，组内编号从 01 开始，数值保留一位小数。

```python
import numpy as np
r = np.random.default_rng(20261218)
film = [
    37 + r.gamma(2.0, 3.4, 38),
    np.r_[r.normal(47, 2.3, 32), r.normal(58.5, 1.8, 20)],
    r.normal(54, 4.1, 43),
    np.r_[51 + r.gamma(2.6, 3.0, 61), 77.2, 83.7],
    r.normal(69.5, 3.7, 32),
]
```

CSV 必须按 `id,group,value` 排列。一行一个独立单位，ID 全局唯一，1–6 组，每组 1–250 个有限值，测量总体要有变化。缺失另表说明，不自动删行。重复测量需保留配对设计。分组标签需在 22 mm 内，单位与测量名合计在 76 mm 内。两种平滑图每组至少 8 个值及 3 个不同读数，此限制仅用于模板。带宽用横轴单位明确给定，共用高斯核、481 个横坐标和统一密度倍率。核尾部至少展示三倍带宽，坐标范围由所有组及指定界限确定。存在自然边界、离散取值或极少样本时，优先画实际观测或有明确边界的分箱。

输出为宽 180 mm 的 `figures/` 可编辑 SVG、PDF 与 300 dpi PNG，`layers/` 分层底图与文字，以及 `lab-notebook/` 检查文件。`*-review.json` 记录输入及脚本摘要、版本选项、轴限、分组分位数、分箱或尾部计数与版面检查。以上命令用于检查布局。正式出图前核对参考图附带的色号，优先从对应色板为各组选择原色。用 `--palette` 传带引号的逗号分隔 HEX，按组首次出现顺序逐组匹配，允许跨卡。组名已充分区分对象时，可只传一个原色。需要限制来源时也可传单张卡名。换序、筛选或与柱图共享颜色时，传入同一份[名称配色表](style-check.md#按名称复用项目配色) `--color-map names.json`。

有明确对照目标时，可加 `--highlight "Film D"`，配合 `--palette` 依次指定背景、重点两色。只有 D 组用强调色和粗体组名。若组依次对应时间等有序水平，先按真实顺序排好输入，再加 `--ordered`，为至少两组按首次出现顺序指定由浅到深的原色，或传入符合该顺序的名称表。脚本不会按组名排序或推断时间。强调模式不可与名称表或有序模式同时使用。

山脊、半密度、直方柱和实测点均使用所选原色。灰色基线、刻痕与分隔线的中性灰配方记录在 `lab-notebook/rules/`。加 `--strict-colors` 可限定为所选原色、黑与白。检查深色峰上的界限线、浅色直方柱间的分界和雨云图的中位数，复核[色彩与版面](finishing.md)。
