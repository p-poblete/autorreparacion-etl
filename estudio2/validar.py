"""Validación previa: lote evaluado sin alterar, 90 incidentes detectados y evaluador comprobado con errores inyectados."""
from __future__ import annotations

import json
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

import compuerta
import evaluacion
from experimento import detectar, preparar
from incidentes import INCIDENTES, PILOTO
from tuberias import TUBERIAS

warnings.filterwarnings("ignore")


def alteraciones(tub, o):
    """Errores conocidos que el evaluador debe rechazar, incluidos los de columnas con nulos."""
    yield "fila perdida", o.iloc[1:]
    yield "fila duplicada", pd.concat([o, o.iloc[:1]])
    for c, t, nulo in tub.esquema:
        if c in tub.clave:
            continue
        x = o.copy()
        i = x.index[x[c].notna()][0]
        x[c] = x[c].astype(object)
        x.loc[i, c] = {"DOUBLE": 12345.67, "INTEGER": 987, "BOOLEAN": not x.loc[i, c] if t == "BOOLEAN" else None, "VARCHAR": "otro",
                       "DATE": pd.Timestamp("1990-01-01"), "TIMESTAMP": pd.Timestamp("1990-01-01")}[t]
        yield f"valor alterado en {c}", x
        if nulo:
            y = o.copy()
            y[c] = y[c].astype(object)
            y.loc[i, c] = None
            yield f"nulo introducido en {c}", y


if __name__ == "__main__":
    base, res = {}, {}
    for n, t in TUBERIAS.items():
        df, esp, ctl = base[n] = preparar(t)
        mon, mot = t.validar_entrada(df), compuerta.evaluar(t, t.transformacion, esp, ctl)
        assert evaluacion.comparar(t, esp, esp)[0]
        alt = list(alteraciones(t, esp))
        for nombre, x in alt:
            assert not evaluacion.comparar(t, x, esp)[0], (n, nombre)
        res[n] = {"monitor_lote_sin_alterar": mon, "compuerta_salida_correcta": mot, "alteraciones_rechazadas": len(alt)}
        print(n, res[n])

    def det(i):
        lote = i.aplicar(base[i.tuberia][0])
        e, ok = detectar(TUBERIAS[i.tuberia], lote, lote.to_csv(index=False))
        return i, e, ok
    with ThreadPoolExecutor(6) as ex:
        filas = list(ex.map(det, INCIDENTES + PILOTO))
    for i, e, ok in filas:
        print(i.id, "DETECTADO" if e else "*** NO DETECTADO", "silencioso" if ok else "explícito", "|", (e or [""])[0][:130].replace("\n", " "))
    res["incidentes"] = {i.id: {"detectado": bool(e), "original_ejecuta": ok} for i, e, ok in filas}
    Path("resultados").mkdir(exist_ok=True)
    Path("resultados/validacion.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    assert all(e for _, e, _ in filas)
