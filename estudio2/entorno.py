"""Entorno aislado: igual que en el estudio 1 (proceso aparte, sin variables de entorno, 60 s), para las tres tuberías."""
from __future__ import annotations

import pickle
import subprocess
import sys
import tempfile
from pathlib import Path

DIR = Path(__file__).parent
RUNNER = '''
import pickle, sys, traceback
sys.path.insert(0, {dir!r})
from tuberias import TUBERIAS, extraer
codigo = open("parche.py", encoding="utf-8").read()
try:
    tabla = TUBERIAS[{nombre!r}].ejecutar(codigo, extraer(open("lote.csv", encoding="utf-8").read()))
    pickle.dump(("ok", tabla), open("salida.pkl", "wb"))
except BaseException:
    pickle.dump(("error", traceback.format_exc()[-1500:]), open("salida.pkl", "wb"))
'''


def ejecutar_aislado(tub, codigo: str, texto_csv: str, limite_s: int = 60):
    with tempfile.TemporaryDirectory(prefix="sandbox-") as tmp:
        t = Path(tmp)
        (t / "parche.py").write_text(codigo, encoding="utf-8")
        (t / "lote.csv").write_text(texto_csv, encoding="utf-8")
        (t / "runner.py").write_text(RUNNER.format(dir=str(DIR), nombre=tub.nombre), encoding="utf-8")
        try:
            subprocess.run([sys.executable, "-I", "runner.py"], cwd=t, env={"PATH": "/usr/bin:/bin", "HOME": tmp},
                           capture_output=True, timeout=limite_s)
        except subprocess.TimeoutExpired:
            return False, None, f"Tiempo límite de {limite_s} s excedido."
        f = t / "salida.pkl"
        if not f.exists():
            return False, None, "El proceso terminó sin producir salida."
        estado, valor = pickle.load(open(f, "rb"))
        return (True, valor, "") if estado == "ok" else (False, None, valor)
