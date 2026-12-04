from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path
import ast

root = Path(__file__).resolve().parent
(root / "dist").mkdir(exist_ok=True)
tree = ast.parse((root / "restretch_simple/__init__.py").read_text(encoding="utf8"))
info = next(
    n.value
    for n in tree.body
    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "bl_info"
)
version = ".".join(
    map(
        str,
        ast.literal_eval(next(k.value for k in info.keywords if k.arg == "version")),
    )
)
with ZipFile(root / f"dist/Restretch-Simple-{version}.zip", "w", ZIP_DEFLATED) as z:
    z.write(root / "restretch_simple/__init__.py", "restretch_simple/__init__.py")
    z.write(root / "LICENSE", "restretch_simple/LICENSE")
