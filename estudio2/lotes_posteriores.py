"""Falsas alarmas: aplica la compuerta congelada a la salida correcta de 22 lotes posteriores sin filtrar."""
import json
import warnings
from pathlib import Path

import compuerta as k
from tuberias import TUBERIAS

warnings.filterwarnings("ignore")
FACTORES = [0.5, 1, 1.5, 2, 3]
res = []
for n, t in TUBERIAS.items():
    tol, perfil = k.tolerancias(t, t.historicos), k.Perfil(t, t.historicos)
    for i in range(1, 7 if n == "comercio" else 9):
        df = t.lote(f"p{i}")
        o = t.ejecutar(t.transformacion, df)
        m = {"monitor": t.validar_entrada(df), "S2": k.s2_contrato(t, o), "S3": k.s3_reglas(t, o, tol, historico=True),
             "S4": k.s4_conservacion(o, t.control(df)), "S5": perfil.evaluar(o)}
        res.append({"tuberia": n, "lote": f"p{i}", **m, "S5_por_factor": {f: bool(perfil.evaluar(o, f)) for f in FACTORES},
                    "ausentes": perfil.ausentes(o)})
        print(n, i, {a: b for a, b in m.items() if b})
Path("resultados/lotes_posteriores.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
