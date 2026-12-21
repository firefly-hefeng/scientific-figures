# 单图、图层和跨软件拼版

## 原生作图

将技能的 scripts 目录临时加入当前绘图脚本的 sys.path，使用绝对路径或相对项目配置。下例中的 selected_inks 是已选择的色板名称或逗号分隔的 HEX 值，fig 是由真实数据生成的 Matplotlib Figure。坐标布局和视觉编码完全由制作者决定。

```python
import studio
import matplotlib.pyplot as plt
with studio.publication(palette=selected_inks):
    fig, ax = plt.subplots(figsize=(105/25.4,72/25.4),layout="constrained")
    ax.scatter(x,y,alpha=.55)
    ax.set(xlabel=x_unit,ylabel=y_unit)
    report=studio.export(fig,"figures/association")
```

export 保留文字、PDF、SVG、300 dpi PNG 和布局报告，使用新文件名。上下文可设置 font、color_map，也可直接用项目主题和自己的导出方法。省略 palette 和 color_map 时沿用当前颜色循环。用 python -B scripts/studio.py --style-out style.json 导出共享样式，按实际大小在 JSON 中修改 sizes、axis_pt、point_pt 和 cap_pt，分别通过 studio.publication("style.json") 与 R 的 figure_style("style.json") 读取。尺寸均为正值，单位为 pt。需要稳定图层名称时给 axes 取 label，系列加唯一 gid。按名称配色的项目表形如 `{"colors":{"First":"#4E1945","Next":"#8CBF87"}}`，不写 palette 时开放任意六位 HEX。使用专业库原生样式时可自定义字族、透明度、共享色、连续色阶和其他效果。

## 独立底图和透明标注

自写面板可用 studio.assemble(name,width,height,panels)。每个面板是 (letter,left,top,width,height,draw,annotate)，尺寸用 mm、左上角为原点。draw(panel) 中调用 panel.ax(x,y,w,h,label) 获得真实数据轴，annotate(panel) 可用 panel.layer(label) 添加比例尺、引线等独立标注，无需时传 None。底图、标注、单面和整图依次导出。使用新工作目录以保护旧图。历史示例见 scripts/examples/v4/quant.py。需要标签清单和数据绑定时才使用 assemble_checked。

## 跨工具组合

先从 R、Python 或矢量软件导出同名、同物理尺寸的 PDF 和 SVG。将下例保存为 layout.json，stem 以此文件所在目录为基准，不带扩展名。仅在需要文件级拼版时定义这些位置。

```json
{"size_mm":[180,96],"items":[
  {"name":"Main","stem":"panels/map","xy_mm":[2,3],"width_mm":108},
  {"name":"Detail","stem":"panels/profile","xy_mm":[114,3],"width_mm":64}
]}
```

运行 python -B scripts/assembly.py layout.json figures/plate。省略 width_mm 代表原宽，指定时等比缩放。保留分组和内部引用，输出放置坐标、比例和来源摘要。重叠只提示；有意覆盖可在后置项使用 overlay 为 true，确认标注层背景透明。验证最终图内字号、刻度和比例尺，特别检查截图与原片边界。

此入口支持静态自包含 SVG、成比例 viewBox 和单页无旋转 PDF。复杂 CSS 先在原生软件中内联或转为可编辑对象。对含滤镜、蒙版、特殊字体和复杂剪切的作品用 Illustrator/Inkscape 或其他专业编辑器复开，核实预览。R 内部组合可先用 patchwork/cowplot，Python 可先用 GridSpec，保留独立原稿与重建步骤。
