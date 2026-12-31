"""Build the Windows share package from the current template and script."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from zipfile import ZIP_DEFLATED, ZipFile

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
PACKAGE = f"Frosted-Photo-EXIF-v{VERSION}-Windows"


def main():
    run_path(str(ROOT / "build_template.py"), run_name="__main__")
    output = REPO / "dist" / f"{PACKAGE}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    files = {
        "Fusion/Scripts/Edit/Frosted Photo EXIF.py":
            (ROOT / "Frosted Photo EXIF.py").read_bytes(),
        "Fusion/Templates/Edit/Effects/Frosted Photo EXIF.setting":
            (ROOT / "Frosted Photo EXIF.setting").read_bytes(),
        "Install-Windows.cmd": (
            (ROOT / "release/Install-Windows.cmd").read_text(encoding="utf-8")
            .replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii")
        ),
        # Windows PowerShell 5.1 needs a BOM to read Chinese source correctly.
        "Install-Windows.ps1": (
            (ROOT / "release/Install-Windows.ps1").read_text(encoding="utf-8")
            .replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8-sig")
        ),
        "先读我-安装与使用.txt": (
            (ROOT / "release/先读我-安装与使用.txt").read_text(encoding="utf-8")
            .replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8-sig")
        ),
        "LICENSE.txt": (REPO / "LICENSE").read_bytes(),
        "source/build_template.py": (ROOT / "build_template.py").read_bytes(),
        "source/README.md": (
            "# 生成模板\n\n"
            "节点定义和 EXIF/XMP 读取逻辑位于包内的 "
            "Fusion/Scripts/Edit/Frosted Photo EXIF.py。\n\n"
            "修改后，在此 source 目录运行 python build_template.py，"
            "即可生成 source/Frosted Photo EXIF.setting。"
            "把新生成的文件复制到包内 Fusion/Templates/Edit/Effects/，"
            "再运行安装器。修改文件后，原 SHA256SUMS.txt 中的对应校验值将不再匹配。\n\n"
            "使用方法见包根目录的《先读我-安装与使用.txt》。\n"
        ).encode("utf-8"),
    }
    upstream_license = REPO / "LICENSE-UPSTREAM"
    if upstream_license.is_file():
        files["LICENSE-UPSTREAM.txt"] = upstream_license.read_bytes()
    # Keep the generator usable without a second copy of the runtime script.
    files["source/build_template.py"] = files["source/build_template.py"].replace(
        b'root / "Frosted Photo EXIF.py"',
        b'root.parent / "Fusion" / "Scripts" / "Edit" / "Frosted Photo EXIF.py"',
    )
    files["SHA256SUMS.txt"] = (
        "\n".join(f"{sha256(data).hexdigest()}  {name}" for name, data in sorted(files.items()))
        + "\n"
    ).encode("utf-8")
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(f"{PACKAGE}/{name}", data)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Archive integrity check failed.")
        for name, data in files.items():
            if archive.read(f"{PACKAGE}/{name}") != data:
                raise RuntimeError(f"Archive entry mismatch: {name}")
    print(f"Package: {output}")
    print(f"Files: {len(files)}")
    print(f"Bytes: {output.stat().st_size}")
    print(f"SHA256: {sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
