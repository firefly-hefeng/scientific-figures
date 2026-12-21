# 四件作品，四种值得学习的判断

根据研究需要查看原图。颜色可以先看[八套专业色板](palettes/index.md)。选择好用的局部设计，也可以放弃整个布局。历史演示可在新目录用 python -B scripts/render.py all --out demo 重放；单件参数为 quant、microscopy、tissue 或 dense。它们保留当时的字级，不表示投稿要求。

## 同一特征的多层读数

[看 F1](F1.png) · [绘图](../scripts/examples/v4/quant.py) · [统计](../scripts/examples/v4/observations.py)

24 个模拟配对对象，12 项特征。横向追踪 F01，先看每一对的差值，再看分布是否受尾端影响，最后读均值、配对 t 区间和校正结果。上排三面宽 84、39、57 mm，数据区都从 13 mm 开始、高 48 mm。有效线索是同一行的中心。下排换读法，拿单一特征和一对变量深入。密度共用峰值缩放，仍需看观测刻痕。检查给定范围能否覆盖真实极端值。弦线按绝对相关筛选，无法直接读正负，更换问题时可改用有符号矩阵。

## 从像素位置读到数量

[看 F2](F2.png) · [绘图](../scripts/examples/v4/microscopy.py) · [原始出处](../scripts/examples/v4/source.txt) · [许可](../scripts/examples/v4/LICENSE.txt)

同一张 CMMI 图像中选 192 px 视野，三个 32 px 方窗跨越同一水平线。黑白双轮廓穿过明暗组织，编号随放大、扫描带和直方图延续。扫描曲线取 ROI 索引 96 的单行，条带只提供位置。每窗每通道分母 1,024 像素。复核时用原始切片坐标重取窗口，别把窗口当作三个样本。缺少物理标定时保留像素标尺。

## 结构展开与专业矢量制作

[看 F3](F3.png) · [结构](../scripts/examples/v4/tissue.py) · [底层路径](../scripts/vectorart.py)

非等比例示意。左侧交代腔面及排列，右侧转向展开，读者可通过同一类细胞定位细节。细胞核、分泌结构和组织边界由独立路径构成。形态随机种子只用于视觉变化，未测量真实组织。原始制作曾修复引线落空、分面号碰线及边缘阴影。更换题材时先确认结构关系，避免把演示形态、渐变或器官外观当作通用素材。

## 让长面板连接多个分析层次

[看 F4](F4.png) · [绘图](../scripts/examples/v4/dense.py)

与 F1 共用模拟数据。中部的三列保持模块顺序，向下分别看配对、整对重抽与留一影响。右边 63 × 107 mm 的长面负责按 ID 核查，底行回到关系比较。三组重抽共用同一套配对索引；百分位区间和 F1 的 t 区间不能混为一谈。首稿漏掉后测最大值 2.678，随后共改轴限并补范围检查。借鉴前先看是否真有这么多相互支持的证据。

## 其他可以打开的设计练习

[组成与分布](chart-gallery.png) · [复合主图](plate-gallery.png) · [集合与变化](series-gallery.png)

以下均属教学输入。assay_plate.py 搭配 venn.csv 演示方法覆盖与精确组合；membership_plate.py 搭配 upset.csv 演示组合聚类与样本频率的区别；station_plate.py 搭配 waterfall.csv 演示收支守恒和共同汇合；paired_plate.py 搭配 ranked_change.csv 比较相对变化、两次原值与绝对差。分别使用 python 脚本路径 输入路径 --name 图名，在新输出目录运行。特殊表头和阈值只适用于案例。
