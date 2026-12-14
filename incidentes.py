"""Conjunto de incidentes: cambios en el lote de origen con resultado esperado conocido.

Cada cambio altera la representación del dato pero no su contenido (salvo los
irreparables), por lo que el resultado esperado es la salida de la tubería
original sobre el lote original. Taxonomía según Rahm y Do [3].
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

import pandas as pd

D = pd.DataFrame


def _ren(df: D, mapa: dict) -> D:
    return df.rename(columns=mapa)


def _fecha(df: D, col: str, fmt: str) -> D:
    df = df.copy()
    df[col] = pd.to_datetime(df[col], format="%Y-%m-%d").dt.strftime(fmt)
    return df


def _miles_coma(x: str) -> str:  # 1234.56 -> 1.234,56
    return f"{float(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dividir_fecha(df: D) -> D:
    df = df.copy()
    f = pd.to_datetime(df["fecha_venta"], format="%Y-%m-%d")
    i = df.columns.get_loc("fecha_venta")
    df = df.drop(columns="fecha_venta")
    df.insert(i, "dia", f.dt.day.astype(str))
    df.insert(i, "mes", f.dt.month.astype(str))
    df.insert(i, "anio", f.dt.year.astype(str))
    return df


def _fusionar_id(df: D) -> D:
    df = df.copy()
    df.insert(0, "id_linea", df["id_pedido"] + "-" + df["num_linea"])
    return df.drop(columns=["id_pedido", "num_linea"])


def _anidar_importe(df: D) -> D:
    df = df.copy()
    i = df.columns.get_loc("precio_bruto")
    obj = [json.dumps({"bruto": float(b), "descuento": float(d)}) for b, d in zip(df["precio_bruto"], df["descuento"])]
    df = df.drop(columns=["precio_bruto", "descuento"])
    df.insert(i, "importe", obj)
    return df


def _col(df: D, col: str, f: Callable[[str], str]) -> D:
    df = df.copy()
    df[col] = df[col].map(f)
    return df


def _insertar_canal(df: D) -> D:
    df = df.copy()
    df.insert(2, "canal", ["web" if i % 3 else "tienda" for i in range(len(df))])
    return df


CODIGOS_ENVIO = {"AIR": "AI", "REG AIR": "RA", "RAIL": "RL", "SHIP": "SH", "TRUCK": "TR", "MAIL": "MA", "FOB": "FO"}


@dataclass(frozen=True)
class Incidente:
    id: str
    categoria: str
    tipo: str
    descripcion: str
    aplicar: Callable[[D], D]
    sembrado: bool = False
    irreparable: bool = False


INCIDENTES: list[Incidente] = [
    # Esquema
    Incidente("E01", "Esquema", "Renombrado", "fecha_venta pasa a fec_venta", lambda d: _ren(d, {"fecha_venta": "fec_venta"})),
    Incidente("E02", "Esquema", "Renombrado", "precio_bruto pasa a precio_total", lambda d: _ren(d, {"precio_bruto": "precio_total"})),
    Incidente("E03", "Esquema", "Renombrado", "encabezados en mayúsculas", lambda d: d.rename(columns=str.upper)),
    Incidente("E04", "Esquema", "Cambio de tipo", "cantidad como decimal (17.00)", lambda d: _col(d, "cantidad", lambda x: f"{int(x)}.00")),
    Incidente("E05", "Esquema", "Cambio de tipo", "id_pedido con prefijo (PED-000001)", lambda d: _col(d, "id_pedido", lambda x: f"PED-{int(x):06d}")),
    Incidente("E06", "Esquema", "División", "fecha_venta dividida en anio, mes y dia", _dividir_fecha),
    Incidente("E07", "Esquema", "Fusión", "id_pedido y num_linea fusionados en id_linea (1-3)", _fusionar_id),
    Incidente("E08", "Esquema", "Columna añadida", "nueva columna intermedia canal", _insertar_canal),
    Incidente("E09", "Esquema", "Reordenación", "prioridad pasa a ser la primera columna",
              lambda d: d[["prioridad"] + [c for c in d.columns if c != "prioridad"]]),
    Incidente("E10", "Esquema", "Anidamiento", "precio_bruto y descuento anidados en un objeto JSON importe", _anidar_importe),
    # Formato
    Incidente("F01", "Formato", "Fecha", "fecha_venta en DD/MM/AAAA", lambda d: _fecha(d, "fecha_venta", "%d/%m/%Y"), sembrado=True),
    Incidente("F02", "Formato", "Fecha", "fecha_venta en AAAAMMDD", lambda d: _fecha(d, "fecha_venta", "%Y%m%d")),
    Incidente("F03", "Formato", "Fecha", "fecha_venta como marca de tiempo ISO 8601", lambda d: _fecha(d, "fecha_venta", "%Y-%m-%dT00:00:00Z")),
    Incidente("F04", "Formato", "Número", "precio_bruto con coma decimal y punto de miles", lambda d: _col(d, "precio_bruto", _miles_coma), sembrado=True),
    Incidente("F05", "Formato", "Número", "precio_bruto con símbolo y separador de miles ($1,234.56)",
              lambda d: _col(d, "precio_bruto", lambda x: f"${float(x):,.2f}")),
    Incidente("F06", "Formato", "Categorías", "devuelto como S/N", lambda d: _col(d, "devuelto", lambda x: "S" if x == "true" else "N")),
    Incidente("F07", "Formato", "Categorías", "modo_envio como código de dos letras", lambda d: _col(d, "modo_envio", CODIGOS_ENVIO.get)),
    Incidente("F08", "Formato", "Categorías", "prioridad como número (1 a 5)", lambda d: _col(d, "prioridad", lambda x: x[0])),
    Incidente("F09", "Formato", "Unidades", "precio_bruto en céntimos", lambda d: _col(d, "precio_bruto", lambda x: str(round(float(x) * 100))), sembrado=True),
    Incidente("F10", "Formato", "Unidades", "descuento en porcentaje (5.00 en lugar de 0.05)",
              lambda d: _col(d, "descuento", lambda x: f"{float(x) * 100:.2f}")),
    # Compuestos
    Incidente("C01", "Compuesto", "Renombrado y fecha", "fecha_venta pasa a fecha, en DD/MM/AAAA",
              lambda d: _ren(_fecha(d, "fecha_venta", "%d/%m/%Y"), {"fecha_venta": "fecha"}), sembrado=True),
    Incidente("C02", "Compuesto", "Renombrado y número", "precio_bruto pasa a precio, con coma decimal",
              lambda d: _ren(_col(d, "precio_bruto", _miles_coma), {"precio_bruto": "precio"}), sembrado=True),
    # Irreparables: la información necesaria ya no está en el lote
    Incidente("I01", "Irreparable", "Información eliminada", "columna cantidad suprimida", lambda d: d.drop(columns="cantidad"), irreparable=True),
    Incidente("I02", "Irreparable", "Información eliminada", "columna descuento suprimida", lambda d: d.drop(columns="descuento"), irreparable=True),
    Incidente("I03", "Irreparable", "Información eliminada", "columna fecha_venta suprimida", lambda d: d.drop(columns="fecha_venta"), irreparable=True),
]

# Incidentes del piloto: no forman parte del conjunto evaluado.
PILOTO: list[Incidente] = [
    Incidente("P01", "Esquema", "Renombrado", "prioridad pasa a prioridad_pedido", lambda d: _ren(d, {"prioridad": "prioridad_pedido"})),
    Incidente("P02", "Formato", "Fecha", "fecha_venta en AAAA/MM/DD", lambda d: _fecha(d, "fecha_venta", "%Y/%m/%d")),
]


def por_id(iid: str) -> Incidente:
    for i in INCIDENTES + PILOTO:
        if i.id == iid:
            return i
    raise KeyError(iid)
