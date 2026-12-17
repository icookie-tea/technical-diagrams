---
name: technical-diagrams
license: MIT
description: >-
  将科研论文、算法说明、软件设计、工程方案与业务规范中的结构和流程绘成可编辑的 draw.io 技术路线图、分层架构图、判断流程、协同图或进度图。支持内嵌示意图、多专题图文混排、技术原理组合。适用于提炼原文、匹配参考图风格、校正已有方案图及检查 Word 插图可读性。纯统计图、原文润色或单纯排版另行处理。
---

# Technical Diagrams · 技术图解

先确定读者需要从图上追踪的关系。用户明确指定的内容、语言、画法和交付格式优先。示例仅供选择结构，不继承其专业术语、人物、技术方案或数值。

## 从原文选图

先找出输入、动作、责任主体、条件、输出、反馈和时间。给关键节点和箭头留一份可回查的原文依据，保留单位、阈值、否定词和版本限定。可以压缩长句。没有证据的因果、上下级、先后顺序、起止日期不要补画。涉及多个问题时优先拆成总览与局部图。若材料只说明模块组成，保留并列布局。

可在 draw.io 打开 [图型示例册](assets/gallery.drawio) 逐页预览。按下表选择最接近的 JSON 样例，复制到工作目录再改。图型由关系决定，与行业和配色独立。

| 读者需要看清什么 | 结构与样例 | 核对重点 |
|---|---|---|
| 怎样用局部图解释原理或结果 | [多行图文混排](assets/examples/illustrated.json)、[特征示意](assets/examples/features.json)、[双模块组合](assets/examples/coupling.json)、[图文左右排](assets/examples/media.json)、[仓储核对](assets/examples/warehouse.json) | 核实素材来源，概念示意须明确标注 |
| 各专题包含哪些任务 | 印刷卡片 [print-panel](assets/examples/print-panel.json)、[多专题嵌图](assets/example-plan.json) | 并列项关闭箭头，嵌图须有来源 |
| 技术如何从输入走到成果 | [roadmap](assets/examples/roadmap.json) | 每一阶段的产物与下一步输入能否对应 |
| 何时分支、失败后退到哪 | [退回起点](assets/examples/review.json)、[返回中间审核](assets/examples/recheck.json) | 每个出口有条件，退回后能重新进入主线 |
| 模块分几层、上下行传什么 | [layers](assets/examples/layers.json) | 物理层次与数据方向分别确定，反馈标出传递内容 |
| 多路输入如何合并 | [fusion](assets/examples/fusion.json) | 保持并行，汇合点写清融合动作 |
| 谁向谁负责 | [organization](assets/examples/organization.json) | 区分正式隶属与协作 |
| 多个角色怎样交接 | [handoff](assets/examples/handoff.json) | 按角色分带，交接点落到实际接收方 |
| 实体间有什么关系 | [relations](assets/examples/relations.json) | 顺着箭头读成主语、谓语、宾语 |
| 哪些任务并行、何时验收 | [timeline](assets/examples/timeline.json) | 日期边界、粒度、里程碑与计划表一致 |

## 绘制

- 用户要求丰富的技术图、图中嵌图、按复杂参考图排版时，先读 [内嵌示意图与图文组合](references/insets.md)。内置图标见 [分类索引](references/icons.md) 和 [监测预警组合示例](assets/examples/monitoring.json)。逐模块决定文字、局部原理图或真实结果的用途。优先还原布局逻辑，保留可编辑的局部组件。
- 关系图与进度图先读 [结构字段及排版](references/structures.md)。复杂原理图可组合基本节点或专门绘制原生 draw.io 元素。不要为了适配模板删去必要关系。
- 经典卡片适合专题总览，详见 [卡片字段](references/authoring.md) 和 [卡片视觉规则](references/style-guide.md)。带条件的箭头或需跟随节点移动的连接请用关系图。
- 有参考图时先核对背景、形状、字体、线宽、填充、箭头、间距和图题位置。将能复用的参数写入主题，必要时沿用参考文件原生样式。仅有截图时说明近似项。无指定样式再选 [本地色板](references/palettes.md)。保持术语和颜色语义跨图一致，不依靠颜色独自传达状态。文档已有图题可省略图内标题。

在技能根目录使用 Python 3.10+。输入、输出路径均可用绝对路径，默认只生成 draw.io 文件。

```bash
python3 scripts/render_plan.py assets/examples/review.json -o work/review.drawio
python3 scripts/check_plan.py work/review.drawio --strict --width-mm 155 --min-pt 8
```

需要预览时渲染命令追加 `--export png` 或 `--export png,pdf`，依赖本机 draw.io CLI。保留可编辑源文件和可重绘的 JSON。写入用户文档时沿用既有题注和编号，保护与本次修改无关的内容。

## 按需使用开源图标

优先选用随库的 120 个图标。若缺少对应图形，在技能根目录运行 `python3 scripts/icon_store.py search waves` 等英文关键词查询。搜索和绘图均为离线操作。若任务允许联网取材，可用 `python3 scripts/icon_store.py fetch lucide-waves` 显式获取缺失项，随后把完整名称写入 icon.name。不要向图标源发送用户文件或业务信息。离线导入、复现与许可见 [扩展说明](references/optional-icons.md)。若用户限定全程离线，选已有素材或本地导入。

## 交付前

1. 用实际插图宽度检查字号。示例的 155 mm、8 pt 是可替换的排版假设。过小先减列、拆图或调字号，导出倍率只影响清晰度。屏幕展示可省略宽度参数。
2. 对每张图按原文追踪一次主线、每个出口和回路。逐项对照所有交付物、数值和责任角色。检查器只做几何与部分结构检查。
3. 看真实导出图和目标尺寸下的效果，尤其是箭头与文字重叠、中文换行、字体替换、图注裁切、灰度辨认和跨页。发现问题修正后复验。未能导出或未核实的内容如实说明。
