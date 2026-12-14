"""Genera el lote evaluado y los lotes históricos y posteriores de cada tubería (2000 filas, todo texto).

Uso: python datos.py CARPETA_ORIGEN
  CARPETA_ORIGEN contiene taxi_2024-0M.parquet (NYC TLC, Yellow Taxi) y «Online Retail.xlsx» (UCI).
TPC-H se genera con la extensión de DuckDB (SF 0,01). Semilla de muestreo fija.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

DIR = Path(__file__).parent / "datos"
FILAS = 2000
SEMILLA = 20261213
# Evaluado (e) e históricos (h1-h3), fijados antes de mirar los lotes.
MESES_TAXI = {"h1": "2024-01", "h2": "2024-02", "h3": "2024-03", "e": "2024-04",
              **{f"p{i}": f"2024-{i + 4:02d}" for i in range(1, 9)}}  # p1-p8: posteriores, para falsas alarmas
MESES_COMERCIO = {"h1": "2011-03", "h2": "2011-04", "h3": "2011-05", "e": "2011-06",
                  **{f"p{i}": f"2011-{i + 6:02d}" for i in range(1, 7)}}


def guardar(df, nombre: str):
    df.fillna("").astype(str).to_csv(DIR / f"{nombre}.csv", index=False)
    print(nombre, len(df))


def ventas(c):
    c.execute("INSTALL tpch; LOAD tpch; CALL dbgen(sf=0.01)")
    for i, lote in enumerate(["e", "h1", "h2", "h3"] + [f"p{k}" for k in range(1, 9)]):  # el evaluado es el mismo lote del estudio 1
        guardar(c.execute(f"""
            SELECT l.l_orderkey id_pedido, l.l_linenumber num_linea, strftime(o.o_orderdate, '%Y-%m-%d') fecha_venta,
                   CAST(l.l_quantity AS INTEGER) cantidad, printf('%.2f', l.l_extendedprice) precio_bruto,
                   printf('%.2f', l.l_discount) descuento,
                   CASE WHEN l.l_returnflag = 'R' THEN 'true' ELSE 'false' END devuelto,
                   l.l_shipmode modo_envio, o.o_orderpriority prioridad
            FROM lineitem l JOIN orders o ON l.l_orderkey = o.o_orderkey
            ORDER BY id_pedido, num_linea LIMIT {FILAS} OFFSET {i * FILAS}""").df(), f"ventas_{lote}")


def taxis(c, origen: Path):
    for lote, mes in MESES_TAXI.items():
        guardar(c.execute(f"""
            WITH m AS (SELECT * FROM (SELECT * FROM read_parquet('{origen}/taxi_{mes}.parquet')
                       WHERE strftime(tpep_pickup_datetime, '%Y-%m') = '{mes}')
                       USING SAMPLE reservoir({FILAS} ROWS) REPEATABLE ({SEMILLA}))
            SELECT row_number() OVER (ORDER BY tpep_pickup_datetime, tpep_dropoff_datetime, PULocationID, DOLocationID, total_amount) id_viaje,
                   strftime(tpep_pickup_datetime, '%Y-%m-%d %H:%M:%S') inicio,
                   strftime(tpep_dropoff_datetime, '%Y-%m-%d %H:%M:%S') fin,
                   CAST(passenger_count AS VARCHAR) pasajeros, printf('%.2f', trip_distance) distancia,
                   CAST(RatecodeID AS VARCHAR) codigo_tarifa, store_and_fwd_flag almacenado,
                   PULocationID zona_origen, DOLocationID zona_destino, CAST(payment_type AS VARCHAR) tipo_pago,
                   printf('%.2f', fare_amount) importe_tarifa, printf('%.2f', tip_amount) propina,
                   printf('%.2f', total_amount) total
            FROM m ORDER BY id_viaje""").df(), f"taxis_{lote}")


def comercio(c, origen: Path):
    c.execute("INSTALL excel; LOAD excel")
    c.execute(f"CREATE TABLE r AS SELECT *, row_number() OVER () n, TIMESTAMP '1899-12-30' + to_seconds(round(InvoiceDate::DOUBLE * 86400)::BIGINT) f "
              f"FROM read_xlsx('{origen}/Online Retail.xlsx', all_varchar=true)")
    for lote, mes in MESES_COMERCIO.items():
        guardar(c.execute(f"""
            WITH m AS (SELECT * FROM (SELECT * FROM r WHERE strftime(f, '%Y-%m') = '{mes}' ORDER BY n)
                       USING SAMPLE reservoir({FILAS} ROWS) REPEATABLE ({SEMILLA}))
            SELECT row_number() OVER (ORDER BY n) id_linea, InvoiceNo factura, StockCode producto,
                   CAST(Quantity::DOUBLE AS INTEGER) cantidad, strftime(f, '%Y-%m-%d') fecha,
                   printf('%.2f', UnitPrice::DOUBLE) precio_unitario, CustomerID id_cliente, Country pais
            FROM m ORDER BY id_linea""").df(), f"comercio_{lote}")


if __name__ == "__main__":
    DIR.mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute("SET threads = 1")  # muestreo reproducible
    ventas(con)
    taxis(con, Path(sys.argv[1]))
    comercio(con, Path(sys.argv[1]))
