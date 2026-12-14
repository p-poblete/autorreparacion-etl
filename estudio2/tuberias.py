"""Las tres tuberías del estudio 2: contrato, transformación, destino, reglas S3 y lotes históricos."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import duckdb
import pandas as pd

DIR = Path(__file__).parent / "datos"


def extraer(texto_csv: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(texto_csv), dtype=str, keep_default_na=False)


@dataclass(frozen=True)
class Regla:
    """Regla S3. `mala` marca las filas que la incumplen. Si es un rango, se tolera una proporción
    igual a la máxima histórica más un punto; si no, no se tolera ninguna fila."""
    texto: str
    mala: object
    rango: bool = False


@dataclass
class Tuberia:
    nombre: str
    tema: str                 # texto que aparece en el prompt
    transformacion: str
    contrato: dict            # columna -> patron | dominio | rango
    esquema: list             # (columna, tipo SQL, admite nulos)
    clave: list
    reglas: list
    categoricas: list
    numericas: list
    fechas: list              # columnas de fecha del lote (para V0)
    periodo: str | None = None
    totales: tuple = ()       # totales de control (columna destino, columna origen)

    @property
    def columnas(self):
        return [c for c, _, _ in self.esquema]

    def lote(self, cual: str = "e") -> pd.DataFrame:
        return extraer((DIR / f"{self.nombre}_{cual}.csv").read_text(encoding="utf-8"))

    @cached_property
    def historicos(self) -> dict:
        """Salida correcta de cada lote histórico."""
        return {h: self.ejecutar(self.transformacion, self.lote(h)) for h in ("h1", "h2", "h3")}

    def validar_entrada(self, df: pd.DataFrame, ampliado: bool = False) -> list[str]:
        """Monitor. Con `ampliado` (M2) enumera los valores inválidos distintos, hasta 20."""
        def ej(malos):
            if ampliado:
                return "valores distintos: " + ", ".join(repr(v) for v in malos.unique()[:20])
            return f"p. ej. {malos.iloc[0]!r}"
        errores, esperadas = [], list(self.contrato)
        if list(df.columns) != esperadas:
            faltan = [c for c in esperadas if c not in df.columns]
            sobran = [c for c in df.columns if c not in esperadas]
            errores.append(f"Columnas distintas al contrato. Esperadas (en orden): {esperadas}. "
                           f"Recibidas: {list(df.columns)}. Faltan: {faltan}. Sobran: {sobran}.")
        for col, r in self.contrato.items():
            if col not in df.columns:
                continue
            s = df[col]
            if "patron" in r:
                malos = s[~s.str.fullmatch(r["patron"])]
                if len(malos):
                    errores.append(f"Columna {col}: {len(malos)} valores sin el formato esperado, {ej(malos)}.")
                    continue
            if "dominio" in r:
                malos = s[~s.isin(r["dominio"])]
                if len(malos):
                    errores.append(f"Columna {col}: {len(malos)} valores fuera del dominio {r['dominio']}, {ej(malos)}.")
            if "rango" in r:
                v, (lo, hi) = pd.to_numeric(s, errors="coerce"), r["rango"]
                malos = s[(v < lo) | (v > hi)]
                if len(malos):
                    errores.append(f"Columna {col}: {len(malos)} valores fuera del rango [{lo}, {hi}], {ej(malos)}.")
        return errores

    def cargar(self, out) -> pd.DataFrame:
        if not isinstance(out, pd.DataFrame):
            raise TypeError(f"transformar debe devolver un DataFrame, devolvió {type(out).__name__}")
        faltan = [c for c in self.columnas if c not in out.columns]
        if faltan:
            raise KeyError(f"La salida no tiene las columnas del destino: {faltan}")
        con = duckdb.connect()
        con.execute(f"CREATE TABLE {self.nombre} (" + ", ".join(f"{c} {t}{'' if n else ' NOT NULL'}" for c, t, n in self.esquema) + ")")
        con.register("salida", out.copy())
        con.execute(f"INSERT INTO {self.nombre} SELECT " + ", ".join(f"CAST(salida.{c} AS {t})" for c, t, _ in self.esquema) + " FROM salida")
        return con.execute(f"SELECT * FROM {self.nombre}").df()

    def ejecutar(self, codigo: str, df_lote: pd.DataFrame) -> pd.DataFrame:
        espacio: dict = {}
        exec(compile(codigo, "transformacion.py", "exec"), espacio)
        return self.cargar(espacio["transformar"](df_lote))

    def control(self, df: pd.DataFrame) -> dict:
        """Archivo de control: número de filas y, si el origen los emite, totales."""
        return {"n_filas": len(df), "totales": {d: round(float(df[o].astype(float).sum()), 2) for d, o in self.totales}}


# ---------------------------------------------------------------- ventas (TPC-H), igual que en el estudio 1
MODOS = ["AIR", "FOB", "MAIL", "RAIL", "REG AIR", "SHIP", "TRUCK"]
VENTAS = Tuberia(
    nombre="ventas", tema="ventas",
    transformacion='''import pandas as pd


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
''',
    contrato={
        "id_pedido": {"patron": r"\d+"}, "num_linea": {"patron": r"\d+", "rango": (1, 7)},
        "fecha_venta": {"patron": r"\d{4}-\d{2}-\d{2}"}, "cantidad": {"patron": r"\d+", "rango": (1, 50)},
        "precio_bruto": {"patron": r"\d+\.\d{2}", "rango": (900, 105000)},
        "descuento": {"patron": r"0\.\d{2}", "rango": (0, 0.10)}, "devuelto": {"dominio": ["true", "false"]},
        "modo_envio": {"dominio": MODOS},
        "prioridad": {"dominio": ["1-URGENT", "2-HIGH", "3-MEDIUM", "4-NOT SPECIFIED", "5-LOW"]},
    },
    esquema=[("id_pedido", "INTEGER", False), ("num_linea", "INTEGER", False), ("fecha_venta", "DATE", False),
             ("anio_mes", "VARCHAR", False), ("cantidad", "INTEGER", False), ("importe_bruto", "DOUBLE", False),
             ("descuento", "DOUBLE", False), ("importe_neto", "DOUBLE", False), ("devuelto", "BOOLEAN", False),
             ("modo_envio", "VARCHAR", False), ("urgente", "BOOLEAN", False)],
    clave=["id_pedido", "num_linea"],
    reglas=[
        Regla("cantidad fuera del rango [1, 50]", lambda o: ~o.cantidad.between(1, 50)),
        Regla("importe_bruto fuera del rango [900, 105000]", lambda o: ~o.importe_bruto.between(900, 105000)),
        Regla("descuento fuera del rango [0, 0.10]", lambda o: ~o.descuento.between(0, 0.10)),
        Regla("importe_neto debe ser positivo y no mayor que importe_bruto", lambda o: (o.importe_neto <= 0) | (o.importe_neto > o.importe_bruto)),
        Regla("importe_neto no es igual a importe_bruto * (1 - descuento)", lambda o: (o.importe_neto - o.importe_bruto * (1 - o.descuento)).abs() > 0.011),
        Regla("fecha_venta fuera del periodo del negocio [1992-01-01, 1998-12-31]", lambda o: ~pd.to_datetime(o.fecha_venta).between("1992-01-01", "1998-12-31")),
        Regla("anio_mes no coincide con fecha_venta", lambda o: pd.to_datetime(o.fecha_venta).dt.strftime("%Y-%m") != o.anio_mes),
        Regla(f"modo_envio fuera del dominio {MODOS}", lambda o: ~o.modo_envio.isin(MODOS)),
    ],
    categoricas=["devuelto", "modo_envio", "urgente"], numericas=["cantidad", "importe_bruto", "descuento", "importe_neto"],
    fechas=["fecha_venta"], totales=(("cantidad", "cantidad"), ("importe_bruto", "precio_bruto")),
)

# ---------------------------------------------------------------- taxis (NYC TLC), datos reales
PAGOS = ["flex", "tarjeta", "efectivo", "sin_cargo", "disputa"]
TARIFAS = ["estandar", "jfk", "newark", "nassau", "negociada", "grupo", "desconocida"]
DINERO = r"-?\d+\.\d{2}"
FECHAHORA = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}"
TAXIS = Tuberia(
    nombre="taxis", tema="viajes de taxi",
    transformacion='''import pandas as pd

PAGOS = {"0": "flex", "1": "tarjeta", "2": "efectivo", "3": "sin_cargo", "4": "disputa"}
TARIFAS = {"1": "estandar", "2": "jfk", "3": "newark", "4": "nassau", "5": "negociada", "6": "grupo", "99": "desconocida"}


def transformar(df: pd.DataFrame) -> pd.DataFrame:
    """Transforma el lote de viajes (todas las columnas llegan como texto; el vacío es un dato ausente)."""
    out = pd.DataFrame()
    out["id_viaje"] = df["id_viaje"].astype(int)
    inicio = pd.to_datetime(df["inicio"], format="%Y-%m-%d %H:%M:%S")
    fin = pd.to_datetime(df["fin"], format="%Y-%m-%d %H:%M:%S")
    out["inicio"] = inicio
    out["mes"] = inicio.dt.strftime("%Y-%m")
    out["duracion_min"] = ((fin - inicio).dt.total_seconds() / 60).round(2)
    out["pasajeros"] = pd.to_numeric(df["pasajeros"].where(df["pasajeros"] != "", None)).astype("Int64")
    out["distancia_km"] = (df["distancia"].astype(float) * 1.609344).round(3)
    out["tarifa"] = df["codigo_tarifa"].map(TARIFAS)
    out["almacenado"] = df["almacenado"].map({"Y": True, "N": False})
    out["zona_origen"] = df["zona_origen"].astype(int)
    out["zona_destino"] = df["zona_destino"].astype(int)
    out["tipo_pago"] = df["tipo_pago"].map(PAGOS)
    out["importe_tarifa"] = df["importe_tarifa"].astype(float)
    out["propina"] = df["propina"].astype(float)
    out["total"] = df["total"].astype(float)
    return out
''',
    contrato={
        "id_viaje": {"patron": r"\d+"}, "inicio": {"patron": FECHAHORA}, "fin": {"patron": FECHAHORA},
        "pasajeros": {"patron": r"\d?"}, "distancia": {"patron": r"\d+\.\d{2}"},
        "codigo_tarifa": {"dominio": ["1", "2", "3", "4", "5", "6", "99", ""]}, "almacenado": {"dominio": ["Y", "N", ""]},
        "zona_origen": {"patron": r"\d+", "rango": (1, 265)}, "zona_destino": {"patron": r"\d+", "rango": (1, 265)},
        "tipo_pago": {"dominio": ["0", "1", "2", "3", "4"]},
        "importe_tarifa": {"patron": DINERO}, "propina": {"patron": DINERO}, "total": {"patron": DINERO},
    },
    esquema=[("id_viaje", "INTEGER", False), ("inicio", "TIMESTAMP", False), ("mes", "VARCHAR", False),
             ("duracion_min", "DOUBLE", False), ("pasajeros", "INTEGER", True), ("distancia_km", "DOUBLE", False),
             ("tarifa", "VARCHAR", True), ("almacenado", "BOOLEAN", True), ("zona_origen", "INTEGER", False),
             ("zona_destino", "INTEGER", False), ("tipo_pago", "VARCHAR", False), ("importe_tarifa", "DOUBLE", False),
             ("propina", "DOUBLE", False), ("total", "DOUBLE", False)],
    clave=["id_viaje"],
    reglas=[
        Regla("inicio fuera del mes del lote (2024-04)", lambda o: pd.to_datetime(o.inicio).dt.strftime("%Y-%m") != "2024-04"),
        Regla("mes no coincide con inicio", lambda o: pd.to_datetime(o.inicio).dt.strftime("%Y-%m") != o.mes),
        Regla("duracion_min fuera del rango [0, 360]", lambda o: ~o.duracion_min.between(0, 360), True),
        Regla("pasajeros fuera del rango [0, 9]", lambda o: o.pasajeros.notna() & ~o.pasajeros.fillna(0).between(0, 9)),
        Regla("distancia_km fuera del rango [0, 160]", lambda o: ~o.distancia_km.between(0, 160), True),
        Regla(f"tarifa fuera del dominio {TARIFAS}", lambda o: o.tarifa.notna() & ~o.tarifa.isin(TARIFAS)),
        Regla("zona fuera del rango [1, 265]", lambda o: ~o.zona_origen.between(1, 265) | ~o.zona_destino.between(1, 265)),
        Regla(f"tipo_pago fuera del dominio {PAGOS}", lambda o: ~o.tipo_pago.isin(PAGOS)),
        Regla("importe_tarifa fuera del rango [0, 500]", lambda o: ~o.importe_tarifa.between(0, 500), True),
        Regla("propina fuera del rango [0, 200]", lambda o: ~o.propina.between(0, 200), True),
        Regla("total fuera del rango [0, 700]", lambda o: ~o.total.between(0, 700), True),
        Regla("total menor que importe_tarifa más propina", lambda o: (o.total > 0) & (o.total < o.importe_tarifa + o.propina - 0.011), True),
    ],
    categoricas=["pasajeros", "tarifa", "almacenado", "tipo_pago"],
    numericas=["duracion_min", "distancia_km", "importe_tarifa", "propina", "total"],
    fechas=["inicio", "fin"], periodo="2024-04",
)

# ---------------------------------------------------------------- comercio (UCI Online Retail), datos reales
# Maestro de países del conjunto de datos.
PAISES = {"Australia": "AU", "Austria": "AT", "Bahrain": "BH", "Belgium": "BE", "Brazil": "BR", "Canada": "CA", "Channel Islands": "XC",
          "Cyprus": "CY", "Czech Republic": "CZ", "Denmark": "DK", "EIRE": "IE", "European Community": "EU", "Finland": "FI", "France": "FR",
          "Germany": "DE", "Greece": "GR", "Hong Kong": "HK", "Iceland": "IS", "Israel": "IL", "Italy": "IT", "Japan": "JP", "Lebanon": "LB",
          "Lithuania": "LT", "Malta": "MT", "Netherlands": "NL", "Norway": "NO", "Poland": "PL", "Portugal": "PT", "RSA": "ZA",
          "Saudi Arabia": "SA", "Singapore": "SG", "Spain": "ES", "Sweden": "SE", "Switzerland": "CH", "USA": "US",
          "United Arab Emirates": "AE", "United Kingdom": "GB", "Unspecified": "ZZ"}
COMERCIO = Tuberia(
    nombre="comercio", tema="facturas de comercio electrónico",
    transformacion='''import pandas as pd


def transformar(df: pd.DataFrame) -> pd.DataFrame:
    """Transforma el lote de facturas (todas las columnas llegan como texto; el vacío es un dato ausente)."""
    out = pd.DataFrame()
    out["id_linea"] = df["id_linea"].astype(int)
    out["factura"] = df["factura"].str.extract(r"(\\d+)", expand=False).astype(int)
    out["cancelada"] = df["factura"].str.startswith("C")
    out["producto"] = df["producto"].str.strip().str.upper()
    fecha = pd.to_datetime(df["fecha"], format="%Y-%m-%d")
    out["fecha"] = fecha.dt.date
    out["mes"] = fecha.dt.strftime("%Y-%m")
    out["cantidad"] = df["cantidad"].astype(int)
    out["precio_unitario"] = df["precio_unitario"].astype(float)
    out["importe"] = (out["cantidad"] * out["precio_unitario"]).round(2)
    out["id_cliente"] = pd.to_numeric(df["id_cliente"].where(df["id_cliente"] != "", None)).astype("Int64")
    out["pais"] = df["pais"].str.strip()
    out["mercado"] = (df["pais"] == "United Kingdom").map({True: "nacional", False: "exportacion"})
    return out
''',
    contrato={
        "id_linea": {"patron": r"\d+"}, "factura": {"patron": r"[AC]?\d{6}"}, "producto": {"patron": r".+"},
        "cantidad": {"patron": r"-?\d+"}, "fecha": {"patron": r"\d{4}-\d{2}-\d{2}"}, "precio_unitario": {"patron": DINERO},
        "id_cliente": {"patron": r"(\d{5})?"}, "pais": {"dominio": list(PAISES)},
    },
    esquema=[("id_linea", "INTEGER", False), ("factura", "INTEGER", False), ("cancelada", "BOOLEAN", False),
             ("producto", "VARCHAR", False), ("fecha", "DATE", False), ("mes", "VARCHAR", False), ("cantidad", "INTEGER", False),
             ("precio_unitario", "DOUBLE", False), ("importe", "DOUBLE", False), ("id_cliente", "INTEGER", True),
             ("pais", "VARCHAR", False), ("mercado", "VARCHAR", False)],
    clave=["id_linea"],
    reglas=[
        Regla("fecha fuera del mes del lote (2011-06)", lambda o: pd.to_datetime(o.fecha).dt.strftime("%Y-%m") != "2011-06"),
        Regla("mes no coincide con fecha", lambda o: pd.to_datetime(o.fecha).dt.strftime("%Y-%m") != o.mes),
        Regla("cantidad igual a cero", lambda o: o.cantidad == 0),
        Regla("cantidad fuera del rango [-1000, 1000]", lambda o: ~o.cantidad.between(-1000, 1000), True),
        Regla("precio_unitario fuera del rango [0, 1000]", lambda o: ~o.precio_unitario.between(0, 1000), True),
        Regla("importe no es igual a cantidad * precio_unitario", lambda o: (o.importe - o.cantidad * o.precio_unitario).abs() > 0.011),
        Regla("factura cancelada con cantidad positiva", lambda o: o.cancelada.astype(bool) & (o.cantidad > 0)),
        Regla("cantidad negativa en una factura no cancelada", lambda o: ~o.cancelada.astype(bool) & (o.cantidad < 0), True),
        Regla("pais fuera del maestro de países", lambda o: ~o.pais.isin(PAISES)),
        Regla("mercado incoherente con pais", lambda o: (o.pais == "United Kingdom") != (o.mercado == "nacional")),
    ],
    categoricas=["cancelada", "pais", "mercado", "id_cliente?"], numericas=["cantidad", "precio_unitario", "importe"],
    fechas=["fecha"], periodo="2011-06",
)

TUBERIAS = {t.nombre: t for t in (VENTAS, TAXIS, COMERCIO)}
