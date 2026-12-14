"""Evaluador independiente: compara la tabla cargada con el resultado esperado.

Está fuera del bucle de reparación; ni el agente ni la compuerta lo consultan.
Tolerancia de ±0,005 en columnas de importe; igualdad exacta en el resto.
"""
from __future__ import annotations

import pandas as pd

from etl import CLAVE, COLUMNAS_DESTINO

TOL = 0.005
REALES = ["importe_bruto", "descuento", "importe_neto"]


def comparar(tabla: pd.DataFrame, esperado: pd.DataFrame) -> tuple[bool, str]:
    if list(tabla.columns) != COLUMNAS_DESTINO:
        return False, "columnas distintas"
    if len(tabla) != len(esperado):
        return False, f"{len(tabla)} filas en lugar de {len(esperado)}"
    a = tabla.sort_values(CLAVE).reset_index(drop=True)
    b = esperado.sort_values(CLAVE).reset_index(drop=True)
    distintas = {}
    for c in COLUMNAS_DESTINO:
        if c in REALES:
            dif = (a[c].astype(float) - b[c].astype(float)).abs() > TOL
        elif c == "fecha_venta":
            dif = pd.to_datetime(a[c]) != pd.to_datetime(b[c])
        else:
            dif = a[c].astype(str) != b[c].astype(str)
        if dif.any():
            distintas[c] = int(dif.sum())
    if distintas:
        return False, "valores distintos: " + ", ".join(f"{c} ({n} filas)" for c, n in distintas.items())
    return True, "coincide"
