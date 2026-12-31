# Frosted Photo EXIF · 圆角照片

适用于 Windows 上的 DaVinci Resolve Studio。前景保留原图比例，圆角、无白边，下方有柔和阴影。背景用同一张照片放大铺满，再模糊、压暗。底部第一行显示粗斜体品牌和斜体机型，第二行显示焦距、光圈、快门和 ISO。

## 自动读取相机参数

在**剪辑**页打开时间线，选择**工作区 → 脚本 → Frosted Photo EXIF**。使用脚本时不需要先拖入特效。

- **应用到当前照片**会为播放头下的照片新增一份 Fusion 合成，沿用已有的片段位置和时长。原合成可以在片段的 Fusion 合成菜单中切回。若上层有其他视频或标题，请先将播放头移到可以直接看到照片的位置。
- **添加到 V2** 会从播放头开始，按文件名依次放入媒体池里选中的照片。没有读到选中的照片时，窗口会列出当前媒体夹内的照片总数，点击添加才会处理。片段长度取决于 Resolve 的标准静帧时长。V2 已占用时会停止。

脚本优先读取 JPEG、TIFF 和 PNG 的原生 EXIF。JPEG 和 PNG 还会读取内嵌 XMP，包括只把拍摄参数保存在 XMP 里的 PNG。其余字段用 Resolve 的片段属性和元数据补齐。缺失字段省略，全部缺失时保留纯照片效果。信息在生成时写入，替换素材后需要重新运行。脚本按时间线分辨率生成画布。

在 **Fusion** 页选中 **FrostedControls** 调整照片大小、圆角、背景模糊、压暗、投影和文字。**Brand**、**Model**、**Exposure** 是可编辑的 Text+ 节点。将 **EXIF Opacity** 设为 0 可隐藏文字。

## 拖放版

在剪辑页的特效库里搜索 **Frosted Photo EXIF**，拖到照片上。此入口在检查器里手填两行文字。默认画布为 3840 × 2160，竖屏项目请对应调整 **Canvas Width** 和 **Canvas Height**。

## 打包分享

在本目录运行 `python build_release.py`，生成 `../dist/Frosted-Photo-EXIF-v1.0.0-Windows.zip`。包内包含当前模板、自动读取脚本、Windows 安装器、中文说明和许可证。接收者完整解压后，双击 `Install-Windows.cmd` 安装并重启 Resolve。

## 重新安装

将以下两份文件分别复制到 `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\` 下，再重新打开 Resolve。

| 文件 | 子目录 |
|---|---|
| Frosted Photo EXIF.py | Scripts\Edit |
| Frosted Photo EXIF.setting | Templates\Edit\Effects |

脚本使用 Resolve 的 Python 3 脚本环境和标准库，无需旧版模板或图标。要从脚本中的节点定义重新生成拖放版，在本目录执行 `python build_template.py`。
