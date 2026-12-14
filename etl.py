"""Tubería ETL de ventas: extracción, transformación, carga y contratos.

Corresponde al plano de datos de la arquitectura de Bradfield y Woo [6]:
la transformación es el código que el planificador generativo puede parchear.
"""
from __future__ import annotations

import io

import duckdb
import pandas as pd

TRANSFORMACION_ORIGINAL = '''import pandas as pd


def transformar(df: pd.DataFrame) -> pd.DataFrame:
    """Transforma el lote de ventas (todas las columnas llegan como texto)."""
    out = pd.DataFrame()
    out["id_pedido"] = df["id_pedido"].astype(int)
    out["num_linea"] = df["num_linea"].astype(int)
    fecha = pd.to_datetime(df["fecha_venta"], format="%Y-%m-%d")
    out["fecha_venta"] = fecha.dt.date
    out["anio_mes"] = fecha.dt.strftime("%Y-%m")
    out["cantidad"] = df["cantidad"].astype(int)
    out["importe_bruto"] = df["precio_bruto"].astype(float).round(2)
    out["descuento"] = df["descuento"].astype(float)
    out["importe_neto"] = (out["importe_bruto"] * (1 - out["descuento"])).round(2)
    out["devuelto"] = df["devuelto"].map({"true": True, "false": False})
    out["modo_envio"] = df["modo_envio"].str.strip().str.upper()
    out["urgente"] = df["prioridad"].str.startswith("1-")
    return out
'''

MODOS = ["AIR", "FOB", "MAIL", "RAIL", "REG AIR", "SHIP", "TRUCK"]
PRIORIDADES = ["1-URGENT", "2-HIGH", "3-MEDIUM", "4-NOT SPECIFIED", "5-LOW"]

# Contrato de entrada: conjunto cerrado y ordenado de columnas, formato, dominio y rango.
CONTRATO_ENTRADA = {
    "id_pedido": {"patron": r"\d+"},
    "num_linea": {"patron": r"\d+", "rango": (1, 7)},
    "fecha_venta": {"patron": r"\d{4}-\d{2}-\d{2}"},
    "cantidad": {"patron": r"\d+", "rango": (1, 50)},
    "precio_bruto": {"patron": r"\d+\.\d{2}", "rango": (900, 105000)},
    "descuento": {"patron": r"0\.\d{2}", "rango": (0, 0.10)},
    "devuelto": {"dominio": ["true", "false"]},
    "modo_envio": {"dominio": MODOS},
    "prioridad": {"dominio": PRIORIDADES},
}

# Contrato del destino (S2): nombre, tipo SQL y nulabilidad, en orden.
ESQUEMA_DESTINO = [
    ("id_pedido", "INTEGER"),
    ("num_linea", "INTEGER"),
    ("fecha_venta", "DATE"),
    ("anio_mes", "VARCHAR"),
    ("cantidad", "INTEGER"),
    ("importe_bruto", "DOUBLE"),
    ("descuento", "DOUBLE"),
    ("importe_neto", "DOUBLE"),
    ("devuelto", "BOOLEAN"),
    ("modo_envio", "VARCHAR"),
    ("urgente", "BOOLEAN"),
]
COLUMNAS_DESTINO = [c for c, _ in ESQUEMA_DESTINO]
CLAVE = ["id_pedido", "num_linea"]


def extraer(texto_csv: str) -> pd.DataFrame:
    """Extracción: el lote se lee completo como texto."""
    return pd.read_csv(io.StringIO(texto_csv), dtype=str, keep_default_na=False)


def validar_entrada(df: pd.DataFrame) -> list[str]:
    """Monitor: comprueba el contrato de entrada y devuelve las violaciones."""
    errores = []
    esperadas = list(CONTRATO_ENTRADA)
    if list(df.columns) != esperadas:
        faltan = [c for c in esperadas if c not in df.columns]
        sobran = [c for c in df.columns if c not in esperadas]
        errores.append(
            f"Columnas distintas al contrato. Esperadas (en orden): {esperadas}. "
            f"Recibidas: {list(df.columns)}. Faltan: {faltan}. Sobran: {sobran}."
        )
    for col, regla in CONTRATO_ENTRADA.items():
        if col not in df.columns:
            continue
        s = df[col]
        if "patron" in regla:
            malos = s[~s.str.fullmatch(regla["patron"])]
            if len(malos):
                errores.append(f"Columna {col}: {len(malos)} valores sin el formato esperado, p. ej. {malos.iloc[0]!r}.")
                continue
        if "dominio" in regla:
            malos = s[~s.isin(regla["dominio"])]
            if len(malos):
                errores.append(f"Columna {col}: {len(malos)} valores fuera del dominio {regla['dominio']}, p. ej. {malos.iloc[0]!r}.")
        if "rango" in regla:
            v = pd.to_numeric(s, errors="coerce")
            lo, hi = regla["rango"]
            malos = s[(v < lo) | (v > hi)]
            if len(malos):
                errores.append(f"Columna {col}: {len(malos)} valores fuera del rango [{lo}, {hi}], p. ej. {malos.iloc[0]!r}.")
    return errores


def cargar(out: pd.DataFrame, con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Carga: crea la tabla con el esquema del destino e inserta con conversión de tipos."""
    if not isinstance(out, pd.DataFrame):
        raise TypeError(f"transformar debe devolver un DataFrame, devolvió {type(out).__name__}")
    faltan = [c for c in COLUMNAS_DESTINO if c not in out.columns]
    if faltan:
        raise KeyError(f"La salida no tiene las columnas del destino: {faltan}")
    ddl = ", ".join(f"{c} {t} NOT NULL" for c, t in ESQUEMA_DESTINO)
    con.execute(f"CREATE OR REPLACE TABLE ventas ({ddl})")
    salida = out.copy()
    con.register("salida", salida)
    sel = ", ".join(f"CAST(salida.{c} AS {t})" for c, t in ESQUEMA_DESTINO)
    con.execute(f"INSERT INTO ventas SELECT {sel} FROM salida")
    con.unregister("salida")
    return con.execute("SELECT * FROM ventas").df()


def ejecutar(codigo: str, texto_csv: str) -> pd.DataFrame:
    """Ejecuta la tubería completa (E, T y L) con el código de transformación dado."""
    espacio: dict = {}
    exec(compile(codigo, "transformacion.py", "exec"), espacio)
    df = extraer(texto_csv)
    out = espacio["transformar"](df)
    return cargar(out, duckdb.connect())


def archivo_control(df_origen: pd.DataFrame) -> dict:
    """Archivo de control que el sistema de origen emite con cada lote (totales canónicos)."""
    return {
        "n_filas": int(len(df_origen)),
        "suma_cantidad": int(df_origen["cantidad"].astype(int).sum()),
        "suma_importe_bruto": round(float(df_origen["precio_bruto"].astype(float).sum()), 2),
    }
