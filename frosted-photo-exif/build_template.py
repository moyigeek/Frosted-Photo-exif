"""Build a drag-and-drop Edit effect from the script's Fusion graph."""
from pathlib import Path
from runpy import run_path

root = Path(__file__).resolve().parent
studio = run_path(str(root / "Frosted Photo EXIF.py"), run_name="build_frosted_template")
output = root / "Frosted Photo EXIF.setting"
output.write_text(studio["graph"](3840, 2160, ("", "", ""), effect=True), encoding="utf-8")
print("Wrote", output)
