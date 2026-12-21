# 工具选择与调用

路径相对本技能。实际工作中把脚本和输入换成绝对路径，在独立的项目输出目录中运行。避免覆盖已有同名文件。python -B scripts/discover.py 可选查找本机包和程序，能找到文件不保证能启动。python -B scripts/r_plots.py --probe 通过 Rscript 探测实际专业包。两者不装软件。先查现有分析环境；缺少关键能力时说明原因、选项和成本，按授权安排依赖。

## 选择合适的表达工具

数据已有 ggplot 或 Matplotlib 对象时可保留原图层做精修。ggplot2 适合映射和分面，Matplotlib 适合特殊坐标和精确几何。分布可考察 ggdist、ggridges、ggbeeswarm；估计可考察 DABEST；生存分析优先项目中的 survival、survminer 或 lifelines。基因组轨道、环图、聚类注释、流带、空间配准均优先找领域专业实现。遇到新任务，先确认原生工具支持哪些统计定义、能导出哪些对象，再决定定制程度。没有与数据相符的现成入口时可以写项目代码。以下是可用起点。

## R 专业图层

命令中的 references/inputs 均为示例。处理真实数据时替换为自己的表，确定单位、带宽和缺失策略。每次 --out 使用新目录。

```sh
python -B scripts/r_plots.py heatmap references/inputs/profile.csv --unit r --out trial/H
python -B scripts/r_plots.py upset references/inputs/upset.csv --unit Particles --out trial/U
python -B scripts/r_plots.py swarm references/inputs/film.csv --unit nm --out trial/S
python -B scripts/r_plots.py ridge references/inputs/deviation.csv --unit nm --bw 0.28 --out trial/R
python -B scripts/r_plots.py alluvial references/inputs/composition_paths.csv --unit Channels --out trial/A
```

- ComplexHeatmap 的示例用完整行、欧氏距离和平均连接，部分缺测行另放。有序时间轴或非中心化绝对测量应重新判断是否适合这些默认值。UpSet 的输入为 id 和二元集合列，核对全零记录。
- ggridges 与 ggbeeswarm 输入 id,group,value。前者共用带宽和网格，后者保留逐点位置和箱体。ggalluvial 需要逐阶段路径，色调跟随起点。R 运行依赖 jsonlite、svglite、systemfonts、Cairo 和对应绘图库。生成 code、data、layers、figures 与 lab-notebook。若 svglite 的 CSS 不兼容，先查看原生 layers，再用相容的方式重导。
- 可传 --palette "#B7B7EB,#F09BA0" 或 --color-map 指向包含 colors 名称表的 JSON，按实际系列数指定。模板选项通过 --help 查看。自定义 R 图可直接用 svglite 和 cairo_pdf，或复用 r_style.R 中的 figure_theme、figure_export，后者按预设标签调用 r_plots.py --custom 检查。

## Python 专项入口

查看 references/inputs 中同名示例表头。UTF-8 CSV 保留缺失；输入不符合脚本条件时另选实现。多数入口写入当前工作目录的 figures、layers、lab-notebook，先建立独立目录。

| 脚本 | 适用数据与调用提示 |
|---|---|
| bars.py | bars_grouped.csv 或 bars_replicates.csv，加 --unit，独立重复可选 --error sd。 |
| distribution.py | film.csv 配 --view rain --bw 2 或 --view hist --bins 20。deviation.csv 配 --view ridge --bw 0.28 --limits -1.5 1.5。均需 --unit。没有阈值时可直接用 R 的 ridge。 |
| composition.py | composition_counts.csv 配 --mode count 或 percent，composition_paths.csv 可配 --mode flow。需 --name 和 --unit。 |
| profile_matrix.py | profile.csv 配 --view heat、bars、cluster 或 atlas。依据实际测量确定 --unit 和 --step。 |
| venn.py、upset.py | id 和二元成员列，分别支持 2–3 与 3–6 个集合，检查精确交集和全零记录。 |
| waterfall.py | label,kind,value 及 --name、--unit。按 start、change、subtotal、end 处理可加总过程。 |
| ranked_change.py | id,before,after 及 --unit。基线正、末值非负的比率尺度。 |

特定案例的形状和分类上限只属于该脚本。主程序可直接使用专业库，再接入[拼版](assembly.md)与[检查](../production/review.md)。
