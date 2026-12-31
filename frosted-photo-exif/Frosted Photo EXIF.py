"""Frosted Photo EXIF — Resolve Edit script and source for the matching Fusion effect."""
import math
import re
import struct
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

NAME = "Frosted Photo EXIF"
EXTENSIONS = {".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff"}
TRACK = 2
XMP_LIMIT = 2**20
JPEG_XMP = b"http://ns.adobe.com/xap/1.0/\0"
PNG_XMP = b"XML:com.adobe.xmp\0"


def read_xmp(packet):
    """Map XMP properties to the TIFF tag IDs consumed by caption()."""
    if len(packet) > XMP_LIMIT or b"<!DOCTYPE" in packet or b"\0" in packet:
        return {}
    try:
        root = ET.fromstring(packet.decode("utf-8"))
    except (ET.ParseError, ValueError):
        return {}
    tiff = "{http://ns.adobe.com/tiff/1.0/}"
    exif = "{http://ns.adobe.com/exif/1.0/}"
    cipa = "{http://cipa.jp/exif/1.0/}"
    fields = {
        tiff + "Make": 0x010F, tiff + "Model": 0x0110,
        exif + "ExposureTime": 0x829A, exif + "FNumber": 0x829D,
        exif + "FocalLength": 0x920A, exif + "ISOSpeedRatings": 0x8827,
        cipa + "PhotographicSensitivity": 0x8827, cipa + "ISOSpeed": 0x8833,
    }
    tags = {}
    for node in root.iter():
        for key, value in node.attrib.items():
            if key in fields and value.strip():
                tags.setdefault(fields[key], value.strip())
        if node.tag in fields:
            # ISO is typically the first item of an rdf:Seq.
            value = next((s.strip() for s in node.itertext() if s.strip()), "")
            if value:
                tags.setdefault(fields[node.tag], value)
    return tags


def png_xmp(kind, data):
    if not data.startswith(PNG_XMP):
        return {}
    packet = data[len(PNG_XMP):]
    if kind == b"iTXt":
        if packet[:2] not in (b"\0\0", b"\1\0"):
            return {}
        compressed = packet[0]
        parts = packet[2:].split(b"\0", 2)  # language, translated keyword, text
        if len(parts) != 3:
            return {}
        packet = parts[2]
    elif kind == b"zTXt":
        if not packet.startswith(b"\0"):
            return {}
        compressed, packet = True, packet[1:]
    else:
        compressed = False
    if compressed:
        try:
            decoder = zlib.decompressobj()
            packet = decoder.decompress(packet, XMP_LIMIT + 1)
            if not decoder.eof:
                return {}
        except zlib.error:
            return {}
    return read_xmp(packet)


# Read only the relevant TIFF fields. Offsets are relative to the TIFF header.
def read_tags(data):
    endian = {b"II*\0": "<", b"MM\0*": ">"}.get(data[:4])
    if not endian:
        return {}

    def unpack(fmt, pos):
        return struct.unpack_from(endian + fmt, data, pos)

    def directory(pos):
        values = {}
        if not pos or pos + 2 > len(data):
            return values
        count = min(unpack("H", pos)[0], 2048, (len(data) - pos - 2) // 12)
        for i in range(count):
            entry = pos + 2 + i * 12
            tag, kind, n, offset = unpack("HHII", entry)
            if tag not in (0x010F, 0x0110, 0x8769, 0x829A, 0x829D, 0x8827, 0x8833, 0x920A):
                continue
            length = {2: 1, 3: 2, 4: 4, 5: 8}.get(kind, 0) * n
            start = entry + 8 if length <= 4 else offset
            if not 0 < length <= 512 or start + length > len(data):
                continue
            if kind == 2:
                values[tag] = data[start:start+length].split(b"\0")[0].decode("utf-8", "replace").strip()
            elif kind == 5:
                a, b = unpack("II", start)
                if b:
                    values[tag] = a / b
            else:
                values[tag] = unpack("H" if kind == 3 else "I", start)[0]
        return values

    tags = directory(unpack("I", 4)[0])
    sub = tags.get(0x8769)
    if isinstance(sub, int):
        tags.update(directory(sub))
    return tags


def file_exif(path):
    if not path:
        return {}
    tags, xmp = {}, {}
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            if head[:2] in (b"II", b"MM"):
                return read_tags(head + f.read(2**20))
            if head.startswith(b"\xff\xd8"):
                f.seek(2)
                for _ in range(512):
                    if f.read(1) != b"\xff":
                        break
                    marker = f.read(1)
                    while marker == b"\xff":
                        marker = f.read(1)
                    if marker in (b"", b"\xda", b"\xd9"):
                        break
                    size = int.from_bytes(f.read(2), "big") - 2
                    if size < 0:
                        break
                    if marker == b"\xe1":
                        payload = f.read(size)
                        if payload.startswith(b"Exif\0\0"):
                            tags.update(read_tags(payload[6:]))
                        elif payload.startswith(JPEG_XMP):
                            xmp.update(read_xmp(payload[len(JPEG_XMP):]))
                    else:
                        f.seek(size, 1)
            elif head == b"\x89PNG\r\n\x1a\n":
                for _ in range(4096):
                    size, name = struct.unpack(">I4s", f.read(8))
                    if name == b"IEND":
                        break
                    if name == b"eXIf":
                        count = min(size, 2**20)
                        tags.update(read_tags(f.read(count)))
                        f.seek(size - count, 1)
                    elif name in (b"iTXt", b"tEXt", b"zTXt") and size <= XMP_LIMIT:
                        xmp.update(png_xmp(name, f.read(size)))
                    else:
                        f.seek(size, 1)
                    f.seek(4, 1)  # CRC
    except (OSError, ValueError, struct.error, OverflowError):
        pass
    # Prefer native EXIF; use XMP for fields absent from the binary directory.
    xmp.update({key: value for key, value in tags.items() if value})
    return xmp


def number(value):
    if isinstance(value, (int, float)):
        return value if value > 0 and math.isfinite(value) else None
    match = re.search(r"(\d+(?:[.,]\d+)?)(?:\s*/\s*(\d+(?:[.,]\d+)?))?", str(value or ""))
    if match:
        a, b = (float(x.replace(",", ".")) for x in match.groups("1"))
        if a > 0 and b > 0 and math.isfinite(a / b):
            return a / b


def caption(clip):
    props = clip.GetClipProperty() or {}
    meta = clip.GetMetadata() or {}
    info = {}
    for source in (meta, props):
        for key, val in source.items():
            cleaned = " ".join(str(val or "").split())
            if cleaned.casefold() not in ("", "-", "n/a", "unknown", "none", "未知"):
                info[key.casefold()] = cleaned
    tags = file_exif(photo_path(clip, props))

    def get(tag, *names):
        return tags.get(tag) or next((info[k.casefold()] for k in names if k.casefold() in info), "")

    maker = str(get(0x010F, "Camera Manufacturer", "Camera Make", "Make", "相机制造商", "制造商"))
    model = str(get(0x0110, "Camera Type", "Camera Model", "Model", "相机型号", "摄影机类型", "相机类型"))
    brands = {"nikon": "Nikon", "canon": "Canon", "sony": "SONY", "fujifilm": "FUJIFILM",
              "leica": "Leica", "ricoh": "RICOH", "panasonic": "Panasonic", "apple": "Apple",
              "olympus": "OLYMPUS", "hasselblad": "Hasselblad", "dji": "DJI", "pentax": "PENTAX"}
    first = (maker or model or " ").split()
    brand = brands.get(first[0].casefold(), maker) if first else ""
    if brand.casefold() == model.casefold():
        model = ""
    focal = number(get(0x920A, "Focal Point (mm)", "Focal Length", "Focal Length (mm)", "焦距", "焦距 (mm)"))
    aperture = number(get(0x829D, "Camera Aperture", "Aperture", "F Number", "光圈", "摄影机光圈"))
    exposure = number(get(0x829A, "Shutter Speed", "Exposure Time", "快门速度", "曝光时间"))
    iso = number(tags.get(0x8833) or get(0x8827, "ISO", "ISO Speed", "感光度"))
    fields = []
    if focal:
        fields.append(f"{focal:g}mm")
    if aperture:
        fields.append(f"F{aperture:g}")
    if exposure:
        inverse = 1 / exposure
        if exposure < 1 and abs(inverse - round(inverse)) < 0.01:
            fields.append(f"1/{round(inverse)}s")
        else:
            fields.append(f"{exposure:.4g}s")
    if iso:
        fields.append(f"ISO{iso:g}")
    return brand.strip(), model.strip(), "   ".join(fields)


# Both entry points use this same node graph. The Edit effect exposes the controls
# through a macro. Batch imports use ordinary nodes so each caption can be edited.
def quote(value):
    return '"' + " ".join(str(value).splitlines()).replace("\\", "\\\\").replace('"', '\\"').replace("\0", "") + '"'


def link(tool, output="Output"):
    return f'SourceOp = "{tool}", Source = "{output}"'


def expr(formula, default=0):
    return f"Value = {default}, Expression = {quote(formula)}"


def graph(width, height, lines, effect=False):
    brand, model, exposure = lines
    nodes = []
    published = [('SourcePhoto', 'Input', None, None)]

    def node(name, kind, x, y, controls="", **inputs):
        rows = []
        for key, v in inputs.items():
            if v is None:
                continue
            body = v if isinstance(v, str) else f"Value = {v}"
            rows.append(f"                {key} = Input {{ {body}, }},\n")
        nodes.append(f"        {name} = {kind} {{\n            Inputs = {{\n" + "".join(rows)
                     + "            },\n" + controls
                     + f"            ViewInfo = OperatorInfo {{ Pos = {{ {x}, {y} }} }},\n        }},\n")

    def merge(name, bg, fg, x, y, **inputs):
        node(name, "Merge", x, y, Background=link(bg), Foreground=link(fg), PerformDepthMerge=0, **inputs)

    settings = [
        ("PhotoSize", "Photo Size", 0.82, 0.25, 0.86),
        ("Corners", "Corner Radius", 0.074, 0, 1),
        ("BlurAmount", "Background Blur", 58, 0, 160),
        ("Dim", "Background Dim", 0.19, 0, 1),
        ("ShadowOpacity", "Shadow Strength", 0.66, 0, 1),
        ("ShadowBlur", "Shadow Softness", 53, 0, 140),
        ("ShadowOffset", "Shadow Offset", 0.012, 0, 0.05),
        ("CaptionSize", "EXIF Size", 1, 0.5, 1.25),
        ("CaptionY", "EXIF Position Y", 0.054, 0.042, 0.95),
        ("CaptionOpacity", "EXIF Opacity", 1, 0, 1),
    ]
    controls = "            UserControls = ordered() {\n"
    defaults = {}
    for key, label, value, low, high in settings:
        defaults[key] = value
        published.append(("FrostedControls", key, label, value))
        controls += (f'                {key} = {{ LINKS_Name = "{label}", LINKID_DataType = "Number", '
                     f'INPID_InputControl = "SliderControl", INP_Default = {value}, INP_MinScale = {low}, '
                     f'INP_MaxScale = {high}, INP_MinAllowed = {low}, INP_MaxAllowed = {high}, '
                     'ICS_ControlPage = "Controls", },\n')
    controls += "            },\n"
    if not effect:
        node("MediaIn1", "MediaIn", -330, 0)
    node("SourcePhoto", "Transform", -220, 0, Input=None if effect else link("MediaIn1"))
    # Text+ has its own Layout input, which would shadow a node called Layout.
    node("FrostedControls", "Background", -220, 132, controls, UseFrameFormatSettings=0, Width=width, Height=height,
         TopLeftRed=0, TopLeftGreen=0, TopLeftBlue=0, TopLeftAlpha=1, **defaults)
    canvas = dict(UseFrameFormatSettings=0, Width=expr("FrostedControls.Width", width), Height=expr("FrostedControls.Height", height))
    node("ClearCanvas", "Background", -220, -99, **canvas, TopLeftAlpha=0)

    # Cover the canvas before blurring. Only the background may crop.
    sw, sh = "SourcePhoto.Output.Width", "SourcePhoto.Output.Height"
    cover = f":return 1.04*math.max(FrostedControls.Width/{sw},FrostedControls.Height/{sh})"
    merge("FillCanvas", "FrostedControls", "SourcePhoto", 0, 132, Size=expr(cover, 1), FilterMethod=8)
    node("Defocus", "Blur", 110, 132, Input=link("FillCanvas"),
         XBlurSize=expr("FrostedControls.BlurAmount*FrostedControls.Height/1080", 58))
    merge("Backdrop", "FrostedControls", "Defocus", 220, 132, Blend=expr("1-FrostedControls.Dim", 0.81))

    # The reference leaves 6% above and 12% below a 3:2 image. In Fusion, positive Y is up.
    fit = f"math.min(0.90*FrostedControls.Width/{sw},FrostedControls.PhotoSize*FrostedControls.Height/{sh})"
    center = expr("Point(0.5,0.53)", "{ 0.5, 0.53 }")
    node("RoundedCorners", "RectangleMask", 0, -165, MaskWidth=expr("FrostedControls.Width", width),
         MaskHeight=expr("FrostedControls.Height", height), PixelAspect="Value = { 1, 1 }",
         Width=expr(f":return ({sw}*{fit}-1)/FrostedControls.Width", 0.82),
         Height=expr(f":return ({sh}*{fit}-1)/FrostedControls.Height", 0.82),
         Center=center, CornerRadius=expr("FrostedControls.Corners", 0.074))
    merge("PhotoCard", "ClearCanvas", "SourcePhoto", 0, -66, Size=expr(":return " + fit, 0.82),
          Center=center, FilterMethod=8, EffectMask=link("RoundedCorners", "Mask"))
    node("Silhouette", "ColorGain", 110, 0, Input=link("PhotoCard"), GainRed=0, GainGreen=0, GainBlue=0)
    node("Feather", "Blur", 220, 0, Input=link("Silhouette"),
         XBlurSize=expr("FrostedControls.ShadowBlur*FrostedControls.Height/1080", 53))
    merge("Shadow", "Backdrop", "Feather", 330, 132, Blend=expr("FrostedControls.ShadowOpacity", 0.66),
          Center=expr("Point(0.5,0.5-FrostedControls.ShadowOffset)", "{ 0.5, 0.488 }"))
    merge("Framed", "Shadow", "PhotoCard", 440, 132)

    # Text+ sizes are relative to image width. Position in units of the shorter
    # canvas edge, with a common scale for vertical timelines and long model names.
    def advance(text):
        return sum(0.29 if c in " liI.,1" else 0.91 if c in "WM@" else 0.65 if c.isupper()
                   else 0.55 if c.isascii() else 1 for c in text)

    bw, mw = advance(brand) * 0.046, advance(model) * 0.030
    gap = 0.029 if brand and model else 0
    line_width = max(bw + gap + mw, advance(exposure) * 0.025, 0.01)
    unit = f"(math.min(FrostedControls.Height/FrostedControls.Width,1,{0.78 / line_width:.6f})*FrostedControls.CaptionSize)"
    both = bool((brand or model) and exposure) or effect
    row = "FrostedControls.CaptionY+0.017" if both else "FrostedControls.CaptionY"
    lower = "FrostedControls.CaptionY-0.020" if both else "FrostedControls.CaptionY"

    def text_node(name, label, value, size, style, offset, y, x):
        published.append((name, "StyledText", label, None))
        node(name, "TextPlus", x, -165, **canvas, StyledText="Value = " + quote(value),
             Font='Value = "Arial"', Style="Value = " + quote(style),
             Size=expr(f":return {size}*{unit}", size * height / width),
             Center=expr(f":return Point(0.5+({offset:.6f})*{unit},{y})", "{ 0.5, 0.07 }"),
             HorizontalJustificationNew=3, VerticalJustificationNew=3,
             Red1=1, Green1=1, Blue1=1)

    if effect:
        # A single centered manual field also works when only a model is entered.
        text_node("Camera", "Camera / Model", "", 0.039, "Bold Italic", 0, row, 440)
    else:
        text_node("Brand", "Brand", brand, 0.046, "Bold Italic", -(mw + gap) / 2, row, 330)
        text_node("Model", "Camera Model", model, 0.030, "Italic", (bw + gap) / 2, row, 440)
        merge("Camera", "Brand", "Model", 440, -99)
    text_node("Exposure", "Focal / Aperture / Shutter / ISO", exposure, 0.025, "Italic", 0, lower, 550)
    merge("Lettering", "Camera", "Exposure", 550, -99)
    node("Ink", "ColorGain", 660, -99, Input=link("Lettering"), GainRed=0, GainGreen=0, GainBlue=0)
    node("TypeShade", "Blur", 660, -33, Input=link("Ink"), XBlurSize=expr("4*FrostedControls.Height/1080", 4))
    merge("CaptionLayer", "TypeShade", "Lettering", 770, -33)
    merge("PrintPhoto", "Framed", "CaptionLayer", 770, 132, Blend=expr("FrostedControls.CaptionOpacity", 1))

    if not effect:
        node("MediaOut1", "MediaOut", 880, 132, Index='Value = "0"', Input=link("PrintPhoto"))
        return "Composition {\n    Tools = ordered() {\n" + "".join(nodes) + "    },\n}\n"

    published.extend([("FrostedControls", "Width", "Canvas Width", width), ("FrostedControls", "Height", "Canvas Height", height)])
    ports = []
    for i, (src, key, label, default) in enumerate(published):
        port = f"Input{i}" if i else "MainInput1"
        attrs = f', Name = "{label}"' if label else ""
        if default is not None:
            attrs += f", Default = {default}"
        ports.append(f'            {port} = InstanceInput {{ SourceOp = "{src}", Source = "{key}"{attrs}, }},\n')
    return ("{\n    Tools = ordered() {\n    FrostedPhotoEXIF = MacroOperator {\n"
            "        Inputs = ordered() {\n" + "".join(ports) + "        },\n"
            '        Outputs = { MainOutput1 = InstanceOutput { SourceOp = "PrintPhoto", Source = "Output", }, },\n'
            "        ViewInfo = GroupInfo { Pos = { 0, 0 } },\n"
            "        Tools = ordered() {\n" + "".join(nodes) + "        },\n"
            '    },\n    },\n    ActiveTool = "FrostedPhotoEXIF"\n}\n')


def photo_path(clip, props):
    return str(props.get("File Path") or props.get("文件路径") or clip.GetClipProperty("File Path") or "")


def still(clip):
    if not clip:
        return False
    props = clip.GetClipProperty() or {}
    kind = str(props.get("Type") or props.get("类型") or "").casefold()
    path = photo_path(clip, props) or clip.GetName() or ""
    if re.search(r"\[\d+-\d+\]", path):
        return False
    return kind in ("still", "静帧", "静态图像", "图片") or Path(path).suffix.lower() in EXTENSIONS


def photo_list(items):
    if isinstance(items, dict):
        items = items.values()
    return sorted((c for c in items or [] if still(c)), key=lambda c: c.GetName().casefold())


def dialog(text, choices):
    print(text)
    ui = resolve.Fusion().UIManager
    disp = bmd.UIDispatcher(ui)
    buttons = [ui.Button({"ID": k, "Text": label}) for k, label in choices]
    win = disp.AddWindow({"ID": "FrostedPhotoWindow", "WindowTitle": NAME, "Geometry": [400, 270, 580, 185]}, [
        ui.VGroup([
            ui.Label({"Text": text, "WordWrap": True, "Alignment": {"AlignHCenter": True, "AlignVCenter": True}}),
            ui.HGroup({"Weight": 0}, buttons),
        ]),
    ])
    result = []

    def pick(key):
        result.append(key)
        disp.ExitLoop()

    for key, _ in choices:
        getattr(win.On, key).Clicked = lambda ev, choice=key: pick(choice)
    win.On.FrostedPhotoWindow.Close = lambda ev: disp.ExitLoop()
    win.Show()
    disp.RunLoop()
    win.Hide()
    return result[0] if result else None


def notice(text):
    return dialog(text, [("Dismiss", "确定")])


def playhead(timeline):
    fps = float(str(timeline.GetSetting("timelineFrameRate")).split()[0])
    rate = round(fps)

    def frames(tc):
        h, m, s, f = map(int, re.split(r"[:;.]", tc))
        minutes = h * 60 + m
        skipped = rate // 15 if ";" in tc and fps != rate else 0
        return (minutes * 60 + s) * rate + f - skipped * (minutes - minutes // 10)

    return timeline.GetStartFrame() + frames(timeline.GetCurrentTimecode()) - frames(timeline.GetStartTimecode())


def import_card(item, path):
    comp = item.ImportFusionComp(str(path))
    if not comp or not comp.FindTool("PrintPhoto") or not comp.FindTool("MediaOut1"):
        raise RuntimeError("Resolve 未能载入完整的 Fusion 合成。")


def main():
    project = resolve.GetProjectManager().GetCurrentProject()
    tl = project and project.GetCurrentTimeline()
    if not tl or not tl.GetCurrentTimecode():
        return notice("请先在剪辑页打开时间线。")
    mp = project.GetMediaPool()
    get_selected = getattr(mp, "GetSelectedClips", None)
    selected = photo_list(get_selected() if callable(get_selected) else [])
    current = tl.GetCurrentVideoItem()
    source = current and current.GetMediaPoolItem()
    folder = mp.GetCurrentFolder()
    photos = selected or photo_list(folder.GetClipList() if folder else [])
    choices = [("CancelAction", "取消")]
    description = []
    if still(source):
        choices.append(("CurrentPhoto", "应用到当前照片"))
        description.append(f"播放头下的 {source.GetName()} 将新增一份 Fusion 合成。")
    if photos:
        scope = "选中的照片" if selected else "当前媒体夹内的全部照片"
        choices.append(("AddBatch", f"添加 {len(photos)} 张到 V{TRACK}"))
        description.append(f"批量添加会从播放头开始，将{scope}按文件名排列到 V{TRACK}。")
    if len(choices) == 1:
        return notice("请把播放头放在时间线的照片上，或在媒体池打开含有 JPEG、PNG、TIFF 的媒体夹。")
    action = dialog("\n\n".join(description), choices)
    if action not in ("CurrentPhoto", "AddBatch"):
        return
    if resolve.GetProjectManager().GetCurrentProject().GetUniqueId() != project.GetUniqueId() or project.GetCurrentTimeline().GetUniqueId() != tl.GetUniqueId():
        return notice("时间线已切换，请重新运行。")
    width = int(tl.GetSetting("timelineResolutionWidth"))
    height = int(tl.GetSetting("timelineResolutionHeight"))
    if width < 1 or height < 1:
        return notice("无法读取时间线分辨率。")
    with tempfile.TemporaryDirectory(prefix="FrostedPhoto-") as folder_path:
        path = Path(folder_path) / "Frosted Photo EXIF.comp"
        if action == "CurrentPhoto":
            lines = caption(source)
            path.write_text(graph(width, height, lines), encoding="utf-8")
            import_card(current, path)
            if not any(lines):
                notice("相框已添加。没有读到相机参数，可在 Fusion 页的 Brand、Model、Exposure 节点补填。")
            return

        position = playhead(tl)
        while tl.GetTrackCount("video") < TRACK:
            if not tl.AddTrack("video"):
                return notice(f"无法新建 V{TRACK}。")
        if tl.GetIsTrackLocked("video", TRACK) or not tl.GetIsTrackEnabled("video", TRACK):
            return notice(f"请先启用并解锁 V{TRACK}。")
        added = missing = 0
        try:
            for photo in photos:
                existing = tl.GetItemListInTrack("video", TRACK) or []
                if any(c.GetStart() <= position < c.GetEnd() for c in existing):
                    raise RuntimeError(f"V{TRACK} 已有片段，请留出空位。")
                lines = caption(photo)
                path.write_text(graph(width, height, lines), encoding="utf-8")
                result = mp.AppendToTimeline([{"mediaPoolItem": photo, "mediaType": 1,
                                               "trackIndex": TRACK, "recordFrame": position}])
                if not result:
                    raise RuntimeError(f"无法添加 {photo.GetName()}。")
                item = result[0]
                try:
                    end = item.GetEnd()
                    if item.GetStart() != position or end <= position or any(
                            c.GetStart() < end and c.GetEnd() > position for c in existing):
                        raise RuntimeError(f"V{TRACK} 没有足够空间。")
                    import_card(item, path)
                except Exception as error:
                    if not tl.DeleteClips([item], False):
                        raise RuntimeError(f"{error} 请检查刚加入的 {photo.GetName()}。") from error
                    raise
                position = end
                added += 1
                missing += int(not any(lines))
        except Exception as error:
            return notice(f"已添加 {added}/{len(photos)} 张。\n{error}")
        message = f"已在 V{TRACK} 添加 {added} 张照片。"
        if missing:
            message += f"\n其中 {missing} 张未读到相机参数，已保留空白。"
        notice(message)


if globals().get("__name__") != "build_frosted_template":
    try:
        resolve
    except NameError:
        resolve = bmd.scriptapp("Resolve")
    try:
        main()
    except Exception as exc:
        notice(f"无法完成操作。\n{exc}")
