from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path

root = Path(__file__).resolve().parent
(root / "dist").mkdir(exist_ok=True)
with ZipFile(root / "dist/Restretch-Simple-0.1.0.zip", "w", ZIP_DEFLATED) as z:
    z.write(root / "restretch_simple/__init__.py", "restretch_simple/__init__.py")
    z.write(root / "LICENSE", "restretch_simple/LICENSE")
