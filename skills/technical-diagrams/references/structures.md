# 原生关系图与离散进度图

从 assets/examples 中复制对应样例。两种模式都支持可选的 name（页名）、title（图内标题）、palette（内置名称或十六进制色值数组）、theme。未写 kind 时按经典 sections 卡片解析。不同模式字段不能混用。

## 关系图

```json
{
  "kind": "graph",
  "nodes": [
    {"id":"input","text":"记录","row":0,"col":0},
    {"id":"archive","text":"归档库","row":0,"col":1,"shape":"store"}
  ],
  "edges":[{"source":"input","target":"archive","label":"写入"}]
}
```

- nodes 按非负整数 row、col 定位，同一位置限一个节点。行从上到下按已有序号排列，列可留空。id 以英文字母开头，后续可用数字、字母、下划线或短横线。text 支持换行。shape 可选 box、terminal、decision、store、ellipse。decision 至少需要两条带不同非空标签的出边。
- bands 可选，每项如 `{"row":0,"text":"接入层","color":0}`，一行一个虚线分组。节点颜色默认继承分组。color 可取色板索引、角色名或 #RRGGBB。
- edges 必填，并列结构可显式给空数组。每条边必须指定 source 和 target，另可写 label、color、dashed 和 route。默认同行水平连，跨行垂直连。horizontal、vertical 指定出入端口方向。left、right 从外侧绕回，适合不同排的节点。top、bottom 绕过同行节点。回路用真实有向边，虚线仅是可选样式。多个回路同走一侧时需分道。
- via 可选，形如 `[[40,120],[40,350]]`，以页面左上为原点，覆盖默认折点并保留端口。先渲染查看坐标，再手动调。长边穿过中间节点时改侧绕或重排。不要让标签盖住邻近框或共用长线段。
- theme 默认 size 21、node_width 236、gap_x 102、gap_y 78、font_family 为 Microsoft YaHei、stroke 2、rounded 为 true、fill 0.90（向白色混合的比例）、edge_color 为 #45576A。用目标语言可用的字体。横向标签长时先增 gap_x，纵向标签长时注意左右空间并以实图为准。学术黑白风格可用单色 palette、fill 1、rounded false。保留原生对象，避免把整图贴成一张图片。

## 离散进度图

kind 取 timeline，periods 为唯一的等宽时段名称数组，tasks 为任务数组。每项含 text、start、end，可加 color 和 milestone。起止为从 0 开始的时段索引，含首尾。里程碑要求 start 等于 end；单期普通任务仍画条形。theme 中 size、node_width、font_family 分别控制字号、左栏和字体。等宽时段表达计划粒度，不代表不等长日期的精确时差。需要分钟级或不等距坐标时，按原始时间换算连续坐标并另绘，不能用等宽格伪装。

## 校验边界

检查器面向本工具生成的单页未压缩 XML。--width-mm 按整幅画布宽度估算最小字号，实际裁边可能改变结果。会检查断边、部分直线穿框、孤立节点及文本框尺寸。自动折线最终路径、边标签碰撞、图像内部文字和内容含义仍需在导出后检查。不要将多页或压缩文件直接交给单页检查器。
