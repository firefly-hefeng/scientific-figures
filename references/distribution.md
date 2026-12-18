# 独立连续观测的分布

[distribution.py](../scripts/distribution.py) 按原表首次出现顺序分行，横轴同单位同范围。示例 [deviation.csv](inputs/deviation.csv) 是 6 批共 237 次模拟膜厚偏差测量。三个视图给出不同的查数方法。按[环境要求](production.md)配置，在新的工作目录中运行，替换路径。

```sh
python /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C11 --view ridge --unit "Thickness deviation (nm)" --bw 0.28 --limits -1.5 1.5
python /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C12 --view rain --unit "Thickness deviation (nm)" --bw 0.28
python /path/to/skill/scripts/distribution.py /path/to/skill/references/inputs/deviation.csv --name C13 --view hist --unit "Thickness deviation (nm)" --bins 21
```

- **哪些批次在哪侧超限**。`ridge` 左侧呈现密度和观测位置，刻痕重合时加长，最多 2.8 mm。右侧两列微条按各组原始观测计算严格低于、严格高于限值的百分比，最右列为含两端点的区间内计数和分母。上下限由研究问题提供。切勿把核密度曲线的面积当作观测比例。
- **个体怎样聚集**。`rain` 同时呈现半密度、四分位区间、竖向中位刻线与每个样本。四分位数使用线性插值。所有点直径一致，避让只沿纵向移动。无法分开时改用分箱或扩大画面，保留原表。
- **峰形对平滑是否敏感**。`hist` 共用 4–40 个等宽箱和同一频数纵轴，默认 16 箱。左闭右开，末箱包含右端点。非空箱少量时直接标频数，密集时共用最大频数标尺。组量不均时看清 n，柱高代表频数。改变箱数和带宽，核对峰或尾部是否稳定。

CSV 必须按 `id,group,value` 排列。一行一个独立单位，ID 全局唯一，1–6 组，每组 1–250 个有限值，测量总体要有变化。缺失另表说明，不自动删行。重复测量需保留配对设计。分组标签需在 22 mm 内，单位与测量名合计在 76 mm 内。两种平滑图每组至少 8 个值及 3 个不同读数，此限制仅用于模板。带宽用横轴单位明确给定，共用高斯核、481 个横坐标和统一密度倍率。核尾部至少展示三倍带宽，坐标范围由所有组及指定界限确定。存在自然边界、离散取值或极少样本时，优先画实际观测或有明确边界的分箱。

输出为宽 180 mm 的 `figures/` 矢量图和预览、`layers/` 分层底图与文字、`lab-notebook/` 检查文件。`*-review.json` 记录输入及脚本摘要、轴限、分组分位数、分箱或尾部计数与版面检查。使用不同名称或目录保存候选稿。模板使用 Porcelain，同组跨图保持一致。可以加 `--palette Canopy` 等选择整套色卡。组数不能超过原始色数。跨图须保持分组集合和原表次序相同，复核[色彩与版面](finishing.md)。
