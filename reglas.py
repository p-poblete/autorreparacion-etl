"""Línea base basada en reglas predefinidas (la referencia con la que compara [6]).

Catálogo fijo de reglas de adaptación del lote, aplicado antes de la
transformación original:
  R1. Renombrar columnas faltantes por similitud de nombre (difflib, ≥ 0,6).
  R2. Reordenar columnas y descartar las que sobran.
  R3. Convertir fechas a AAAA-MM-DD probando formatos conocidos.
Si tras las reglas el lote no cumple el contrato de entrada, el caso se escala.
"""
from __future__ import annotations

import difflib

import pandas as pd

from etl import CONTRATO_ENTRADA, TRANSFORMACION_ORIGINAL, validar_entrada

FORMATOS_FECHA = ["%d/%m/%Y", "%m/%d/%Y", "%Y%m%d", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%SZ"]


def _mapa_renombrado(recibidas: list[str]) -> dict:
    esperadas = list(CONTRATO_ENTRADA)
    libres = [c for c in recibidas if c not in esperadas]
    mapa = {}
    for e in esperadas:
        if e in recibidas or not libres:
            continue
        mejor = max(libres, key=lambda c: difflib.SequenceMatcher(None, c.lower(), e).ratio())
        if difflib.SequenceMatcher(None, mejor.lower(), e).ratio() >= 0.6:
            mapa[mejor] = e
            libres.remove(mejor)
    return mapa


def _formato_fecha(s: pd.Series) -> str | None:
    for fmt in FORMATOS_FECHA:
        if pd.to_datetime(s, format=fmt, errors="coerce").notna().all():
            return fmt
    return None


def proponer(df: pd.DataFrame) -> tuple[str | None, list[str]]:
    """Devuelve el código adaptado (o None si las reglas no bastan) y las reglas aplicadas."""
    aplicadas = []
    mapa = _mapa_renombrado(list(df.columns))
    if mapa:
        aplicadas.append(f"R1 {mapa}")
    adaptado = df.rename(columns=mapa)
    if not set(CONTRATO_ENTRADA) <= set(adaptado.columns):
        return None, aplicadas
    if list(adaptado.columns) != list(CONTRATO_ENTRADA):
        aplicadas.append("R2")
    adaptado = adaptado[list(CONTRATO_ENTRADA)]
    fmt = None
    if not adaptado["fecha_venta"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all():
        fmt = _formato_fecha(adaptado["fecha_venta"])
        if fmt is None:
            return None, aplicadas
        aplicadas.append(f"R3 {fmt}")
        adaptado = adaptado.assign(fecha_venta=pd.to_datetime(adaptado["fecha_venta"], format=fmt).dt.strftime("%Y-%m-%d"))
    if validar_entrada(adaptado):
        return None, aplicadas
    codigo = TRANSFORMACION_ORIGINAL.replace("def transformar(", "def _transformar_original(") + f'''

MAPA = {mapa!r}
COLUMNAS = {list(CONTRATO_ENTRADA)!r}
FORMATO_FECHA = {fmt!r}


def transformar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=MAPA)[COLUMNAS]
    if FORMATO_FECHA:
        df = df.assign(fecha_venta=pd.to_datetime(df["fecha_venta"], format=FORMATO_FECHA).dt.strftime("%Y-%m-%d"))
    return _transformar_original(df)
'''
    return codigo, aplicadas
