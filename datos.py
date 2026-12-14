"""Genera el lote de origen de la tubería de ventas a partir de TPC-H (SF 0,01).

Las columnas se renombran al español y todo se guarda como texto (CSV),
que es como llega el lote a la tubería.
"""
from pathlib import Path

import duckdb

DIR = Path(__file__).parent / "datos"
FILAS = 2000


def generar() -> Path:
    DIR.mkdir(exist_ok=True)
    c = duckdb.connect()
    c.execute("INSTALL tpch; LOAD tpch; CALL dbgen(sf=0.01)")
    df = c.execute(
        f"""
        SELECT l.l_orderkey AS id_pedido, l.l_linenumber AS num_linea,
               strftime(o.o_orderdate, '%Y-%m-%d') AS fecha_venta,
               CAST(l.l_quantity AS INTEGER) AS cantidad,
               printf('%.2f', l.l_extendedprice) AS precio_bruto,
               printf('%.2f', l.l_discount) AS descuento,
               CASE WHEN l.l_returnflag = 'R' THEN 'true' ELSE 'false' END AS devuelto,
               l.l_shipmode AS modo_envio,
               o.o_orderpriority AS prioridad
        FROM lineitem l JOIN orders o ON l.l_orderkey = o.o_orderkey
        ORDER BY id_pedido, num_linea LIMIT {FILAS}
        """
    ).df()
    ruta = DIR / "ventas_origen.csv"
    df.astype(str).to_csv(ruta, index=False)
    print(f"{len(df)} filas -> {ruta}")
    return ruta


if __name__ == "__main__":
    generar()
