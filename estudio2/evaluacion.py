"""Evaluador independiente, fuera del bucle. Tolerancia de ±0,005 en reales; igualdad exacta en el resto, nulos incluidos."""
from __future__ import annotations

import pandas as pd

TOL = 0.005


def comparar(tub, tabla, esperado) -> tuple[bool, dict]:
    """Devuelve si coincide y el número de filas distintas por columna."""
    if len(tabla) != len(esperado):
        return False, {"_filas": len(tabla) - len(esperado)}
    a, b = (x.sort_values(tub.clave).reset_index(drop=True) for x in (tabla, esperado))
    dif = {}
    for c, t, _ in tub.esquema:
        na, nb = a[c].isna(), b[c].isna()
        if t == "DOUBLE":
            d = (a[c].astype(float) - b[c].astype(float)).abs() > TOL
        elif t in ("DATE", "TIMESTAMP"):
            d = pd.to_datetime(a[c]) != pd.to_datetime(b[c])
        elif t == "INTEGER":
            d = pd.to_numeric(a[c]).astype("Float64").fillna(-1e18) != pd.to_numeric(b[c]).astype("Float64").fillna(-1e18)
        else:
            d = a[c].astype(str) != b[c].astype(str)
        d = (d & ~(na & nb)) | (na != nb)
        if d.any():
            dif[c] = int(d.sum())
    return not dif, dif
