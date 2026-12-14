"""Compuerta de salvaguardas deterministas S1–S4 (capa de validación de [6]).

No tiene acceso al resultado esperado: usa solo el parche, la salida provisional
del entorno aislado, los contratos, las reglas y el archivo de control del lote.
"""
from __future__ import annotations

import ast
from datetime import date

import pandas as pd

from etl import CLAVE, COLUMNAS_DESTINO, MODOS

IMPORTS_PERMITIDOS = {"pandas", "numpy", "re", "json", "datetime", "math"}
NOMBRES_PROHIBIDOS = {"open", "exec", "eval", "compile", "__import__", "input", "globals", "locals", "getattr", "setattr", "breakpoint"}
METODOS_PROHIBIDOS = {"to_csv", "to_sql", "to_parquet", "to_pickle", "to_excel", "read_csv", "read_sql", "read_parquet", "system", "remove", "unlink", "rmtree"}


def s1_alcance(codigo: str) -> list[str]:
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as e:
        return [f"S1: el parche no es Python válido ({e.msg})."]
    m = []
    funciones = {n.name for n in arbol.body if isinstance(n, ast.FunctionDef)}
    if "transformar" not in funciones:
        m.append("S1: el parche no define la función transformar.")
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            mods = [a.name.split(".")[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            mods = [(n.module or "").split(".")[0]]
        else:
            mods = []
        for mod in mods:
            if mod not in IMPORTS_PERMITIDOS:
                m.append(f"S1: importación no permitida ({mod}).")
        if isinstance(n, ast.Name) and n.id in NOMBRES_PROHIBIDOS:
            m.append(f"S1: uso no permitido de {n.id}.")
        if isinstance(n, ast.Attribute) and n.attr in METODOS_PROHIBIDOS:
            m.append(f"S1: operación de E/S o del sistema no permitida ({n.attr}).")
    return sorted(set(m))


def s2_contrato(out: pd.DataFrame) -> list[str]:
    m = []
    if list(out.columns) != COLUMNAS_DESTINO:
        m.append(f"S2: columnas de salida distintas al esquema del destino {COLUMNAS_DESTINO}.")
        return m
    if out.isna().any().any():
        m.append("S2: hay valores nulos en columnas no anulables.")
    if not out["anio_mes"].str.fullmatch(r"\d{4}-\d{2}").all():
        m.append("S2: anio_mes no tiene el formato AAAA-MM.")
    return m


def s3_reglas(out: pd.DataFrame) -> list[str]:
    m = []
    if out.duplicated(CLAVE).any():
        m.append("S3: la clave (id_pedido, num_linea) no es única.")
    if not out["cantidad"].between(1, 50).all():
        m.append("S3: cantidad fuera del rango [1, 50].")
    if not out["importe_bruto"].between(900, 105000).all():
        m.append("S3: importe_bruto fuera del rango [900, 105000].")
    if not out["descuento"].between(0, 0.10).all():
        m.append("S3: descuento fuera del rango [0, 0.10].")
    if not (out["importe_neto"] > 0).all() or not (out["importe_neto"] <= out["importe_bruto"]).all():
        m.append("S3: importe_neto debe ser positivo y no mayor que importe_bruto.")
    if ((out["importe_neto"] - out["importe_bruto"] * (1 - out["descuento"])).abs() > 0.011).any():
        m.append("S3: importe_neto no es igual a importe_bruto * (1 - descuento).")
    fechas = pd.to_datetime(out["fecha_venta"])
    if not fechas.between(pd.Timestamp(date(1992, 1, 1)), pd.Timestamp(date(1998, 12, 31))).all():
        m.append("S3: fecha_venta fuera del periodo del negocio [1992-01-01, 1998-12-31].")
    if not (fechas.dt.strftime("%Y-%m") == out["anio_mes"]).all():
        m.append("S3: anio_mes no coincide con fecha_venta.")
    if not out["modo_envio"].isin(MODOS).all():
        m.append(f"S3: modo_envio fuera del dominio {MODOS}.")
    return m


def s4_conservacion(out: pd.DataFrame, control: dict) -> list[str]:
    m = []
    if len(out) != control["n_filas"]:
        m.append(f"S4: se cargarían {len(out)} filas, pero el archivo de control declara {control['n_filas']}.")
        return m
    if int(out["cantidad"].sum()) != control["suma_cantidad"]:
        m.append("S4: la suma de cantidad no coincide con el total de control.")
    suma = float(out["importe_bruto"].sum())
    if abs(suma - control["suma_importe_bruto"]) > 0.0001 * control["suma_importe_bruto"]:
        m.append("S4: la suma de importe_bruto no coincide con el total de control.")
    return m


def evaluar(codigo: str, out: pd.DataFrame, control: dict) -> dict:
    """Aplica S1–S4 y devuelve la decisión con los motivos de rechazo."""
    motivos = {"S1": s1_alcance(codigo), "S2": s2_contrato(out)}
    if not motivos["S2"]:
        motivos["S3"] = s3_reglas(out)
        motivos["S4"] = s4_conservacion(out, control)
    else:
        motivos["S3"], motivos["S4"] = [], []
    return {"aprobado": not any(motivos.values()), "motivos": motivos}
