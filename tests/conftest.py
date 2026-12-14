import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
for ruta in (RAIZ / "app", RAIZ / "database"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))
