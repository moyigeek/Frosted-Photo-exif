# Frosted Photo EXIF

用于 DaVinci Resolve 的圆角照片模板：同一张照片作为模糊背景，前景保留原比例，搭配柔和阴影和相机参数文字。

## 下载与安装

**[下载 Windows 安装包 v1.0.0](dist/Frosted-Photo-EXIF-v1.0.0-Windows.zip?raw=true)**

1. 下载 ZIP 后完整解压。
2. 双击 `Install-Windows.cmd`，等待安装完成。
3. 重新启动 DaVinci Resolve。

安装器安装到当前 Windows 用户目录，更新时会备份不同内容的旧文件。详细说明见压缩包中的 `先读我-安装与使用.txt`。

## 自动读取照片参数

把照片导入媒体池，在剪辑页打开时间线，再选择 **工作区 → 脚本 → Frosted Photo EXIF**。

- **应用到当前照片**：播放头放在照片上，生成带参数的 Fusion 合成。
- **添加到 V2**：从播放头开始，将媒体池照片按文件名排序添加到 V2。请留出空位，并启用、解锁 V2。

可显示相机品牌、机型、焦距、光圈、快门和 ISO。支持 JPEG、TIFF、PNG 原生 EXIF，以及 JPEG、PNG 内嵌 XMP；缺失字段会尝试读取 Resolve 素材元数据。不会读取外置 `.xmp` 边车文件。

参数在运行脚本时写入。替换原照片后需重新运行；缺失的参数可在 Fusion 页的 `Brand`、`Model`、`Exposure` 节点手动填写。

## 拖放特效

在特效库中搜索 **Frosted Photo EXIF**，拖到照片上。此入口在检查器中手动填写参数；自动读取请使用脚本入口。

默认画布为 3840 × 2160，其他分辨率请调整 `Canvas Width` / `Canvas Height`。

自动读取版可在 Fusion 页选中 `FrostedControls`，调整照片大小、圆角、模糊、压暗、阴影和文字。

## 环境

在 Windows + DaVinci Resolve Studio 21 Public Beta 中使用过。其他版本、免费版与 macOS/Linux 尚未验证。

自动读取脚本需要 Resolve 可识别的 **64 位 Python 3**，仅使用标准库，无需额外 pip 依赖。安装器和手动填写的拖放特效无需 Python。使用 Arial 字体。

## 源码与打包

源码、模板和中文说明在 [frosted-photo-exif](frosted-photo-exif/) 目录中。

```powershell
python -B frosted-photo-exif/build_release.py
```

输出：`dist/Frosted-Photo-EXIF-v1.0.0-Windows.zip`。

本版包含文字控制节点重名导致黑屏的修复，以及 PNG 内嵌 XMP 参数读取修复。安装新版不会自动改写旧时间线里的已生成合成。

## 许可证与来源

本仓库沿用已有的 [GPL-3.0 许可证](LICENSE)。保留原工具集合的 [MIT 版权声明](LICENSE-UPSTREAM)。分发包同时包含两份许可文件。
