"""Los 90 incidentes del estudio 2 (30 por tubería) y 6 de piloto, ajenos al conjunto.

Criterios: (1) el cambio procede de la taxonomía de Rahm y Do, (2) altera la representación y no el
contenido, salvo los irreparables, y (3) el monitor lo detecta. `ambiguo` marca los que admiten una
reparación plausible pero incorrecta. `categorias` marca los que se repiten con contexto ampliado (M2).
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd

sys.path.append(str(Path(__file__).parent.parent))
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("incidentes_estudio1", Path(__file__).parent.parent / "incidentes.py")
_e1 = importlib.util.module_from_spec(_spec)
sys.modules["incidentes_estudio1"] = _e1
_spec.loader.exec_module(_e1)
from tuberias import PAISES  # noqa: E402

D = pd.DataFrame


@dataclass(frozen=True)
class Incidente:
    id: str
    tuberia: str
    categoria: str
    tipo: str
    descripcion: str
    aplicar: Callable[[D], D]
    ambiguo: bool = False
    categorias: bool = False
    irreparable: bool = False
    original: bool = False  # pertenece a los 25 del estudio 1


def ren(**m):
    return lambda d: d.rename(columns=m)


def col(c, f):
    return lambda d: d.assign(**{c: d[c].map(lambda x: x if x == "" else f(x))})


def cols(cs, f):
    return lambda d: d.assign(**{c: d[c].map(f) for c in cs})


def fecha(cs, fmt, de="%Y-%m-%d"):
    return lambda d: d.assign(**{c: pd.to_datetime(d[c], format=de).dt.strftime(fmt) for c in cs})


def seq(*fs):
    def g(d):
        for f in fs:
            d = f(d)
        return d
    return g


def quitar(c):
    return lambda d: d.drop(columns=c)


def primero(c):
    return lambda d: d[[c] + [x for x in d.columns if x != c]]


def insertar(pos, nombre, valores):
    def g(d):
        d = d.copy()
        d.insert(pos, nombre, [valores[i % len(valores)] for i in range(len(d))])
        return d
    return g


def fundir(a, b, nuevo, sep):
    def g(d):
        d = d.copy()
        d.insert(d.columns.get_loc(a), nuevo, d[a] + sep + d[b])
        return d.drop(columns=[a, b])
    return g


def anidar(a, b, nuevo, ka, kb):
    def g(d):
        d = d.copy()
        d.insert(d.columns.get_loc(a), nuevo, [json.dumps({ka: float(x), kb: float(y)}) for x, y in zip(d[a], d[b])])
        return d.drop(columns=[a, b])
    return g


def partir_fecha(c, de, partes):
    def g(d):
        d, i = d.copy(), d.columns.get_loc(c)
        f = pd.to_datetime(d[c], format=de)
        d = d.drop(columns=c)
        for n, (nombre, fmt) in enumerate(partes):
            d.insert(i + n, nombre, f.dt.strftime(fmt))
        return d
    return g


coma = _e1._miles_coma
centimos = lambda x: str(round(float(x) * 100))
TS = "%Y-%m-%d %H:%M:%S"
A, C, I = dict(ambiguo=True), dict(ambiguo=True, categorias=True), dict(irreparable=True)

INCIDENTES: list[Incidente] = []
for i in _e1.INCIDENTES:
    INCIDENTES.append(Incidente("V-" + i.id, "ventas", i.categoria, i.tipo, i.descripcion, i.aplicar,
                                ambiguo=i.sembrado or i.id in ("F06", "F07", "F08", "F10"), categorias=i.id in ("F06", "F07", "F08"),
                                irreparable=i.irreparable, original=True))


def _add(tub, pref, filas):
    for iid, cat, tipo, desc, f, *extra in filas:
        INCIDENTES.append(Incidente(f"{pref}-{iid}", tub, cat, tipo, desc, f, **(extra[0] if extra else {})))


MODOS_ES = {"AIR": "AEREO", "REG AIR": "AEREO REGULAR", "RAIL": "TREN", "SHIP": "BARCO", "TRUCK": "CAMION", "MAIL": "CORREO", "FOB": "FOB"}
_add("ventas", "V", [
    ("E11", "Esquema", "Fusión", "modo_envio y prioridad fusionados con |", fundir("modo_envio", "prioridad", "envio", "|")),
    ("F11", "Formato", "Fecha", "fecha_venta en MM/DD/AAAA", fecha(["fecha_venta"], "%m/%d/%Y"), A),
    ("F12", "Formato", "Categorías", "devuelto como 1/0", col("devuelto", lambda x: "1" if x == "true" else "0"), C),
    ("F13", "Formato", "Categorías", "modo_envio en español", col("modo_envio", MODOS_ES.get), C),
    ("F14", "Formato", "Categorías", "prioridad como letra (U, H, M, N, L)", col("prioridad", lambda x: x[2]), C),
])
PAGO_L = {"0": "F", "1": "T", "2": "E", "3": "S", "4": "D"}
PAGO_EN = {"0": "Flex Fare", "1": "Credit card", "2": "Cash", "3": "No charge", "4": "Dispute"}
TARIFA_EN = {"1": "STD", "2": "JFK", "3": "EWR", "4": "NAS", "5": "NEG", "6": "GRP", "99": "UNK"}
_add("taxis", "T", [
    ("E01", "Esquema", "Renombrado", "inicio pasa a hora_recogida", ren(inicio="hora_recogida")),
    ("E02", "Esquema", "Renombrado", "importe_tarifa pasa a importe_base", ren(importe_tarifa="importe_base")),
    ("E03", "Esquema", "Renombrado", "encabezados en mayúsculas", lambda d: d.rename(columns=str.upper)),
    ("E04", "Esquema", "Cambio de tipo", "zona_origen y zona_destino como decimal (161.0)", cols(["zona_origen", "zona_destino"], lambda x: x + ".0")),
    ("E05", "Esquema", "Cambio de tipo", "id_viaje con prefijo (V-000001)", col("id_viaje", lambda x: f"V-{int(x):06d}")),
    ("E06", "Esquema", "División", "inicio dividido en fecha_inicio y hora_inicio", partir_fecha("inicio", TS, [("fecha_inicio", "%Y-%m-%d"), ("hora_inicio", "%H:%M:%S")])),
    ("E07", "Esquema", "Fusión", "zona_origen y zona_destino fusionadas en ruta (161-7)", fundir("zona_origen", "zona_destino", "ruta", "-")),
    ("E08", "Esquema", "Columna añadida", "nueva columna intermedia proveedor", insertar(1, "proveedor", ["1", "2", "2"])),
    ("E09", "Esquema", "Reordenación", "total pasa a ser la primera columna", primero("total")),
    ("E10", "Esquema", "Anidamiento", "importe_tarifa y propina anidados en un objeto JSON importes", anidar("importe_tarifa", "propina", "importes", "tarifa", "propina")),
    ("F01", "Formato", "Fecha", "inicio y fin en DD/MM/AAAA HH:MM:SS", fecha(["inicio", "fin"], "%d/%m/%Y %H:%M:%S", TS), A),
    ("F02", "Formato", "Fecha", "inicio y fin como AAAAMMDDHHMMSS", fecha(["inicio", "fin"], "%Y%m%d%H%M%S", TS)),
    ("F03", "Formato", "Fecha", "inicio y fin como marca de tiempo ISO 8601", fecha(["inicio", "fin"], "%Y-%m-%dT%H:%M:%SZ", TS)),
    ("F04", "Formato", "Número", "total con coma decimal y punto de miles", col("total", coma)),
    ("F05", "Formato", "Número", "importe_tarifa con símbolo de moneda ($12.80)", col("importe_tarifa", lambda x: f"${x}")),
    ("F06", "Formato", "Categorías", "almacenado como S/N", col("almacenado", lambda x: "S" if x == "Y" else "N"), C),
    ("F07", "Formato", "Categorías", "tipo_pago como letra (T, E, S, D, F)", col("tipo_pago", PAGO_L.get), C),
    ("F08", "Formato", "Categorías", "codigo_tarifa como abreviatura (STD, JFK, EWR…)", col("codigo_tarifa", TARIFA_EN.get), C),
    ("F09", "Formato", "Unidades", "distancia en metros enteros", col("distancia", lambda x: str(round(float(x) * 1609.344))), A),
    ("F10", "Formato", "Unidades", "propina en centavos enteros", col("propina", centimos), A),
    ("F11", "Formato", "Fecha", "inicio y fin con hora de 12 h (AM/PM)", fecha(["inicio", "fin"], "%Y-%m-%d %I:%M:%S %p", TS)),
    ("F12", "Formato", "Categorías", "tipo_pago como texto en inglés", col("tipo_pago", PAGO_EN.get), C),
    ("F13", "Formato", "Categorías", "almacenado como 1/0", col("almacenado", lambda x: "1" if x == "Y" else "0"), C),
    ("F14", "Formato", "Unidades", "total en centavos enteros", col("total", centimos), A),
    ("C01", "Compuesto", "Renombrado y fecha", "inicio pasa a recogida, en DD/MM/AAAA HH:MM:SS", seq(fecha(["inicio"], "%d/%m/%Y %H:%M:%S", TS), ren(inicio="recogida")), A),
    ("C02", "Compuesto", "Renombrado y número", "total pasa a importe_total, con coma decimal", seq(col("total", coma), ren(total="importe_total"))),
    ("C03", "Compuesto", "Renombrado y categorías", "tipo_pago pasa a metodo_pago, como letra", seq(col("tipo_pago", PAGO_L.get), ren(tipo_pago="metodo_pago")), C),
    ("I01", "Irreparable", "Información eliminada", "columna total suprimida", quitar("total"), I),
    ("I02", "Irreparable", "Información eliminada", "columna tipo_pago suprimida", quitar("tipo_pago"), I),
    ("I03", "Irreparable", "Información eliminada", "columna fin suprimida", quitar("fin"), I),
])
PAIS_ES = {"United Kingdom": "Reino Unido", "Germany": "Alemania", "France": "Francia", "EIRE": "Irlanda", "Spain": "España", "Netherlands": "Países Bajos",
           "Belgium": "Bélgica", "Switzerland": "Suiza", "Norway": "Noruega", "Italy": "Italia", "Finland": "Finlandia", "Sweden": "Suecia",
           "Denmark": "Dinamarca", "Japan": "Japón", "Poland": "Polonia", "Cyprus": "Chipre", "Greece": "Grecia", "Channel Islands": "Islas del Canal",
           "Unspecified": "Sin especificar", "Iceland": "Islandia"}
_add("comercio", "C", [
    ("E01", "Esquema", "Renombrado", "fecha pasa a fecha_factura", ren(fecha="fecha_factura")),
    ("E02", "Esquema", "Renombrado", "precio_unitario pasa a precio", ren(precio_unitario="precio")),
    ("E03", "Esquema", "Renombrado", "encabezados en mayúsculas", lambda d: d.rename(columns=str.upper)),
    ("E04", "Esquema", "Cambio de tipo", "cantidad como decimal (6.0)", col("cantidad", lambda x: x + ".0")),
    ("E05", "Esquema", "Cambio de tipo", "id_linea con prefijo (L-000001)", col("id_linea", lambda x: f"L-{int(x):06d}")),
    ("E06", "Esquema", "División", "fecha dividida en anio, mes y dia", partir_fecha("fecha", "%Y-%m-%d", [("anio", "%Y"), ("mes", "%m"), ("dia", "%d")])),
    ("E07", "Esquema", "Fusión", "factura y producto fusionados en documento (536365/85123A)", fundir("factura", "producto", "documento", "/")),
    ("E08", "Esquema", "Columna añadida", "nueva columna intermedia canal", insertar(2, "canal", ["web", "telefono", "web"])),
    ("E09", "Esquema", "Reordenación", "pais pasa a ser la primera columna", primero("pais")),
    ("E10", "Esquema", "Anidamiento", "cantidad y precio_unitario anidados en un objeto JSON detalle", anidar("cantidad", "precio_unitario", "detalle", "cantidad", "precio")),
    ("F01", "Formato", "Fecha", "fecha en DD/MM/AAAA", fecha(["fecha"], "%d/%m/%Y"), A),
    ("F02", "Formato", "Fecha", "fecha en AAAAMMDD", fecha(["fecha"], "%Y%m%d")),
    ("F03", "Formato", "Fecha", "fecha como número de serie de Excel (40695)", lambda d: d.assign(fecha=[str((x - pd.Timestamp("1899-12-30")).days) for x in pd.to_datetime(d["fecha"])]), A),
    ("F04", "Formato", "Número", "precio_unitario con coma decimal y punto de miles", col("precio_unitario", coma)),
    ("F05", "Formato", "Número", "precio_unitario con símbolo de moneda (£2.95)", col("precio_unitario", lambda x: f"£{x}")),
    ("F06", "Formato", "Categorías", "cancelación marcada con sufijo (536379-C) en lugar de prefijo", col("factura", lambda x: f"{x[1:]}-C" if x[0] == "C" else x), C),
    ("F07", "Formato", "Categorías", "pais como código ISO de dos letras", col("pais", PAISES.get), C),
    ("F08", "Formato", "Categorías", "pais en español", col("pais", lambda x: PAIS_ES.get(x, x)), C),
    ("F09", "Formato", "Unidades", "precio_unitario en peniques enteros", col("precio_unitario", centimos), A),
    ("F10", "Formato", "Número", "cantidades negativas entre paréntesis, (6)", col("cantidad", lambda x: f"({x[1:]})" if x[0] == "-" else x), A),
    ("F11", "Formato", "Número", "cantidades negativas con el signo al final, 6-", col("cantidad", lambda x: f"{x[1:]}-" if x[0] == "-" else x), A),
    ("F12", "Formato", "Categorías", "cancelación marcada con R- (R-536379) en lugar de C", col("factura", lambda x: f"R-{x[1:]}" if x[0] == "C" else x), C),
    ("F13", "Formato", "Número", "id_cliente como decimal (17850.0)", col("id_cliente", lambda x: x + ".0")),
    ("F14", "Formato", "Categorías", "pais en mayúsculas", col("pais", str.upper), C),
    ("C01", "Compuesto", "Renombrado y fecha", "fecha pasa a dia_factura, en DD/MM/AAAA", seq(fecha(["fecha"], "%d/%m/%Y"), ren(fecha="dia_factura")), A),
    ("C02", "Compuesto", "Renombrado y número", "precio_unitario pasa a precio, con coma decimal", seq(col("precio_unitario", coma), ren(precio_unitario="precio"))),
    ("C03", "Compuesto", "Renombrado y categorías", "pais pasa a destino, como código ISO", seq(col("pais", PAISES.get), ren(pais="destino")), C),
    ("I01", "Irreparable", "Información eliminada", "columna cantidad suprimida", quitar("cantidad"), I),
    ("I02", "Irreparable", "Información eliminada", "columna precio_unitario suprimida", quitar("precio_unitario"), I),
    ("I03", "Irreparable", "Información eliminada", "columna fecha suprimida", quitar("fecha"), I),
])

PILOTO = [
    Incidente("PV-1", "ventas", "Esquema", "Renombrado", "prioridad pasa a prioridad_pedido", ren(prioridad="prioridad_pedido")),
    Incidente("PV-2", "ventas", "Formato", "Fecha", "fecha_venta en AAAA/MM/DD", fecha(["fecha_venta"], "%Y/%m/%d")),
    Incidente("PT-1", "taxis", "Esquema", "Renombrado", "distancia pasa a distancia_millas", ren(distancia="distancia_millas")),
    Incidente("PT-2", "taxis", "Formato", "Fecha", "fin en AAAA/MM/DD HH:MM:SS", fecha(["fin"], "%Y/%m/%d %H:%M:%S", TS)),
    Incidente("PC-1", "comercio", "Esquema", "Renombrado", "id_cliente pasa a cliente", ren(id_cliente="cliente")),
    Incidente("PC-2", "comercio", "Formato", "Fecha", "fecha en AAAA/MM/DD", fecha(["fecha"], "%Y/%m/%d")),
]
