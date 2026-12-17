# Technical Diagrams

面向科研、工程、软件架构和业务流程的技术绘图 Agent Skill。把原文里的任务、条件和依赖关系转换为可编辑的 draw.io 图，支持中文排版、原生连接线、多专题图文混排和 Word 插图字号检查。

![检测数据处理与质量复核](docs/illustrated.png)

## 安装

仓库发布后，在目标项目目录运行以下命令。

```bash
npx skills add icookie-tea/technical-diagrams --skill technical-diagrams -a codex
```

加 `-g` 可安装到用户范围。若已有同名自定义技能，请先备份。也可以在本地克隆后，切换到一个独立的使用项目，以仓库的绝对路径代替上面的 GitHub 地址。详见 [Skills CLI](https://github.com/vercel-labs/skills)。

安装后的提问示例

> 使用 technical-diagrams，依据附件绘制项目总体技术路线和质量复核流程。把并行任务分开，注明退回条件和再次审核的入口。提供 draw.io 源文件和 JSON，按 155 mm 插图宽度检查可读性。

## 直接运行

在仓库根目录用 Python 3.10 或以上版本运行，生成与检查只用标准库。安装技能不会自动安装 Python、字体和 draw.io 桌面版。

```bash
S=skills/technical-diagrams
python3 "$S/scripts/render_plan.py" "$S/assets/examples/illustrated.json" -o work/plan.drawio
python3 "$S/scripts/check_plan.py" work/plan.drawio --strict --width-mm 155 --min-pt 8
python3 "$S/scripts/test_examples.py"
```

如需 PNG 或 PDF，在渲染命令末尾加 `--export png,pdf`，并确保 `drawio` 或 `draw.io` 可从命令行启动。Linux 可选用 Noto Sans CJK SC，在主题的 font_family 中指定已安装的字体。

## 选择模板

- [17 页可编辑图册](skills/technical-diagrams/assets/gallery.drawio) 和 [JSON 样例集](skills/technical-diagrams/assets/examples)
- [技术路线、分层架构、回路和进度](skills/technical-diagrams/references/structures.md)
- [图文混排、局部插图及素材提取](skills/technical-diagrams/references/insets.md)
- [完整技能说明](skills/technical-diagrams/SKILL.md)

## 120 个离线图标

![监测预警组合示例](docs/monitoring.png)

40 个基础图标与 80 个 [Tabler Icons](https://github.com/tabler/tabler-icons) 线性图标可混合使用。查看[分类与完整名称](skills/technical-diagrams/references/icons.md)。按名称选择，无需安装运行时依赖或联网获取图标。

![五类线性图标](docs/icons.png)

![Tabler 图标索引，调用时加 tabler- 前缀](docs/tabler.png)

例如使用 `{"type":"icon","name":"tabler-flood","caption":"洪水预警"}`。上图每个名称均需加 `tabler-` 前缀。

在卡片 body 中使用 `{"type":"icon","name":"dam","caption":"水坝"}`。需要专业仪器、真实工程照片或地图时，通过 image.path 指向有使用权限的本地文件。图片相对 JSON 定位，移动模板时请一并移动素材或调整路径。

## 按需扩展图标

两个开源库合计索引 8,207 个名称，含 80 个已内置的 Tabler 图标。搜索和绘图均可离线完成，只有首次主动获取未缓存图标时需要联网。

```bash
S=skills/technical-diagrams
python3 "$S/scripts/icon_store.py" search waves
python3 "$S/scripts/icon_store.py" fetch lucide-waves tabler-lifebuoy
```

在配置里使用 `{"type":"icon","name":"lucide-waves","caption":"水波"}`。图标来自固定版本的 [Lucide](https://lucide.dev/license) 和 [Tabler](https://github.com/tabler/tabler-icons)，通过 jsDelivr 单独获取，按 SHA-256 校验后保存在仓库外。详见 [离线导入、缓存与复现](skills/technical-diagrams/references/optional-icons.md)。

## 使用边界

- 仅处理来源可信的绘图配置与素材。生成文件会嵌入引用的本地图片，公开前检查图内数据和源文件。
- 矩阵和立方体只表示概念。实际结果需来自项目数据。检查器估算原生文字字号，不读取图片内部小字，导出后仍需核对箭头、图例和打印效果。
- 颜色取自 [科研配色](https://color.amfe.space/)，[六组色值](skills/technical-diagrams/assets/palette-sets.json) 保留来源编号。仓库不含站点全量数据与同步工具。

## 许可与来源

项目采用 [MIT 许可证](LICENSE)。第三方资料和图标来源见 [素材说明](skills/technical-diagrams/THIRD_PARTY_NOTICES.md)。
