# 经典卡片 JSON 编写说明

复杂嵌图、子模块并排、非等宽卡片与行间连接参见 [内嵌示意图](insets.md)。

## 最小结构

```json
{
  "name": "图名",
  "canvas": {"width": 1500, "margin": 22},
  "palette": "nature-teal-coral",
  "title": {"text": "课题X：总体技术路线", "color": 0},
  "connect_sections": true,
  "sections": [
    {
      "label": "专题一",
      "title": "研究内容总标题",
      "color": 0,
      "arrows": true,
      "columns": [
        {
          "title": "卡片标题",
          "items": ["条目一", "条目二", "条目三"],
          "icons": [{"name": "database", "caption": "数据底座"}]
        }
      ]
    }
  ]
}
```

## 字段表

### 顶层

| 字段 | 说明 |
|---|---|
| `name` | `.drawio` 页名，默认“实施方案示意图” |
| `canvas.width` | 画布宽，默认 1500；高度自动计算 |
| `canvas.margin` | 外边距，默认 22 |
| `palette` | `assets/palette-sets.json` 中的名称，或直接给 `["#...", ...]` |
| `title` | 字符串或 `{"text": "...", "color": 0}`；`color` 是色板索引/角色名/hex |
| `connect_sections` | 专题之间是否画向下块箭头，默认 true |
| `theme` | 可选，覆盖默认字号/间距/字体，见下 |
| `sections` | 专题数组；颜色不写时按顺序取色板颜色 |

### section

| 字段 | 说明 |
|---|---|
| `label` | “专题一”“课题二”等彩色小标签 |
| `title` | 黑色粗体专题名 |
| `color` | 专题主色（色板索引、角色名或 `#hex`） |
| `stroke_width` | 虚线外框宽度，默认 3 |
| `dash_pattern` | 虚线样式，默认 `10 6` |
| `arrows` | 列之间是否画空心块箭头，默认 true |
| `columns` | 直接列卡片数组；与 `rows` 二选一 |
| `rows` | 横向带数组；每个 row 自带 `title` / `color` / `columns` |

### row（横向带）

| 字段 | 说明 |
|---|---|
| `title` | 带标题，居中彩色小标题 |
| `color` | 本带颜色；不写用专题色 |
| `boxed` | 是否画细实线外框，默认 true |
| `arrows` | 本带列间箭头，默认继承 section |
| `columns` | 列卡片数组 |

### column（卡片）

| 字段 | 说明 |
|---|---|
| `title` | 卡片标题（彩色粗体） |
| `color` | 可选，覆盖本列主色 |
| `items` | 条目数组；元素可以是字符串或对象 |
| `image` | 可选，`{"path": "...", "height": 110, "width": 200, "caption": "..."}` |
| `icons` | 可选，`[{"name": "monitor", "caption": "平台发布"}]` |

条目对象（可选字段）：

```json
{"text": "重点条目", "height": 42, "color": 1, "fill": "#FFF4EC", "bold": true, "font_size": 13}
```

- 不写 `height` 时按文字行数自动计算；同列条目会统一成最高条目高度。
- `fill` 默认 `none`；可以给浅色底强调关键条目。
- 文本中的 `\n` 会触发强制换行；其余按中文宽度自动折行。

## 嵌图

- 路径相对于 JSON 所在目录，或绝对路径、`~` 路径。
- 支持 PNG / JPG / SVG；SVG 中可用 `{{color}}` 占位符，渲染时替换为当前专题色。
- 内置 SVG 的名称和分类见 [图标索引](icons.md)。
- 图片会以 `data:image/...;base64` 形式内嵌进 `.drawio`；移动 `.drawio` 文件不会丢图。
- 注意：draw.io 的 style 用分号分隔，所以脚本写入的是 `data:image/png,<base64>`（不带 `;base64`），这是参考图同款写法，不要手动改回带分号的形式。

## 图标行

```json
"icons": [
  {"name": "monitor", "caption": "平台发布"},
  {"name": "mobile", "caption": "短信/APP"},
  {"name": "speaker", "caption": "声光预警"}
]
```

- 同一行图标等分列宽，图标 32px，图注 11px。
- 图标颜色自动用当前专题色的可读加深色（`ink_color`）。

## 主题覆盖（可选）

```json
"theme": {
  "font_family": "Microsoft YaHei",
  "title_size": 26,
  "section_label_size": 19,
  "section_title_size": 21,
  "row_title_size": 15,
  "col_title_size": 15,
  "item_size": 13,
  "caption_size": 11
}
```

## 渲染与导出

```bash
python3 scripts/render_plan.py my-plan.json -o out/plan.drawio --export png,pdf,svg --scale 2
python3 scripts/check_plan.py out/plan.drawio
```

- `--export` 可逗号分隔 `png,pdf,svg`；依赖本机 `drawio` 命令行。
- PNG/JPG 默认 `--scale 2`；PDF 自动 `--crop`。
- 无 `drawio` 时仍会输出 `.drawio`，并给出 warning。显式请求导出但失败时退出状态为非零。

## 检查器的判定

`check_plan.py` 会检查：

1. XML 可解析、`pageWidth` 存在
2. `mxCell` id 不重复
3. 所有顶点在页面范围内
4. 带文字的顶点按中文字宽模型估算是否溢出（宽/高）
5. 非容器盒子之间是否存在部分重叠（包含关系豁免：外框/虚线框包住子元素）

它**不**检查：箭头方向是否符合语义、数值抄写是否正确、配色是否满足色盲安全。这些需要打开 PNG 人工确认。
