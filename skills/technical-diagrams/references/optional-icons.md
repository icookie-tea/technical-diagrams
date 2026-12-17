# 离线检索与按需导入

下列命令在技能根目录运行。搜索使用英文标识的子串，不调用在线搜索。

```bash
python3 scripts/icon_store.py search waves
python3 scripts/icon_store.py fetch lucide-waves tabler-lifebuoy
```

- bundled 指 120 个随库 SVG。cached 指缓存目录有同名文件，使用前会再次校验。optional 表示尚未下载。
- Tabler 3.59.0 的 5,683 个 outline 名称和 Lucide Static 1.94.0 的 2,524 个名称共 8,207 项，其中含 80 个随库 Tabler 名称。不同名称可能对应相似图案。
- 仅 fetch 从 jsDelivr 的固定 npm 版本路径请求命名的 SVG。下载前检查名称，写入前按发布包的 SHA-256 校验。已通过校验的缓存不会重复下载。缓存损坏时渲染会中止，可再次 fetch 修复。
- 默认缓存位于 `$XDG_CACHE_HOME/technical-diagrams/icons`，未设置时使用 `~/.cache/technical-diagrams/icons`。可用环境变量 `TECHNICAL_DIAGRAMS_ICON_DIR` 指定可写的独立目录。按版本分别保存，不修改安装目录。
- 离线机器可用 `python3 scripts/icon_store.py fetch --from-dir /path/to/upstream/icons lucide-waves`。提供原始 `waves.svg`，必须与该版本发布包逐字节相符。Tabler 用上游 icons/outline 目录。自绘或其他版本请用 image.path。
- 在 JSON 中写 `{"type":"icon","name":"lucide-waves","caption":"波动"}`。渲染后 SVG 和许可嵌入 draw.io；离线重绘 JSON 时另需已验证的缓存，可连同版本子目录复制到目标机器。原始图标再分发请同时保留[第三方许可](../THIRD_PARTY_NOTICES.md)。

维护者可在仓库根目录运行 `python3 tools/build_icon_index.py tabler.tgz lucide.tgz`。参数依次为 npm 官方 @tabler/icons 3.59.0 与 lucide-static 1.94.0 的发布包。脚本校验固定 SHA-512，读取原始 SVG 字节并重建索引与许可，不运行包内代码。
