"""Entorno aislado: ejecuta la tubería con un parche en un proceso aparte.

El proceso no recibe variables de entorno (ni la clave del modelo), trabaja en un
directorio temporal y tiene un tiempo límite. La carga se hace en una base DuckDB
en memoria con el esquema del destino, nunca en el destino de producción.
"""
from __future__ import annotations

import pickle
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

DIR = Path(__file__).parent
RUNNER = '''
import pickle, sys, traceback
sys.path.insert(0, {dir!r})
import etl
codigo = open("parche.py", encoding="utf-8").read()
lote = open("lote.csv", encoding="utf-8").read()
try:
    tabla = etl.ejecutar(codigo, lote)
    pickle.dump(("ok", tabla), open("salida.pkl", "wb"))
except BaseException:
    tb = traceback.format_exc()
    pickle.dump(("error", tb[-1500:]), open("salida.pkl", "wb"))
'''


def ejecutar_aislado(codigo: str, texto_csv: str, limite_s: int = 60) -> tuple[bool, pd.DataFrame | None, str]:
    with tempfile.TemporaryDirectory(prefix="sandbox-") as tmp:
        t = Path(tmp)
        (t / "parche.py").write_text(codigo, encoding="utf-8")
        (t / "lote.csv").write_text(texto_csv, encoding="utf-8")
        (t / "runner.py").write_text(RUNNER.format(dir=str(DIR)), encoding="utf-8")
        try:
            subprocess.run(
                [sys.executable, "-I", "runner.py"], cwd=t, env={"PATH": "/usr/bin:/bin", "HOME": tmp},
                capture_output=True, timeout=limite_s,
            )
        except subprocess.TimeoutExpired:
            return False, None, f"Tiempo límite de {limite_s} s excedido."
        f = t / "salida.pkl"
        if not f.exists():
            return False, None, "El proceso terminó sin producir salida."
        estado, valor = pickle.load(open(f, "rb"))
        if estado == "ok":
            return True, valor, ""
        return False, None, valor
