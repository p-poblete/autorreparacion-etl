"""Consecuencias de los parches incorrectos que V1 desplegaría: indicadores de negocio con y sin el error."""
import json
import warnings
from pathlib import Path

import pandas as pd

from analisis import cargar
from entorno import ejecutar_aislado
from experimento import preparar
from incidentes import INCIDENTES
from tuberias import TUBERIAS

warnings.filterwarnings("ignore")
INC = {i.id: i for i in INCIDENTES}
KPI = {
    "ventas": {"tasa de devolución (%)": lambda o: 100 * o.devuelto.astype(bool).mean(), "pedidos urgentes (%)": lambda o: 100 * o.urgente.astype(bool).mean(),
               "líneas por tren o aéreo regular": lambda o: int(o.modo_envio.isin(["RAIL", "REG AIR"]).sum()), "importe neto total": lambda o: o.importe_neto.sum(),
               "líneas con modo de envío válido (%)": lambda o: 100 * o.modo_envio.isin(["AIR", "FOB", "MAIL", "RAIL", "REG AIR", "SHIP", "TRUCK"]).mean()},
    "taxis": {"viajes pagados con tarjeta (%)": lambda o: 100 * (o.tipo_pago == "tarjeta").mean(), "viajes en disputa": lambda o: int((o.tipo_pago == "disputa").sum()),
              "viajes sin tarifa (%)": lambda o: 100 * o.tarifa.isna().mean(), "viajes almacenados": lambda o: int((o.almacenado == True).sum()),  # noqa: E712
              "viajes con almacenamiento desconocido (%)": lambda o: 100 * o.almacenado.isna().mean(), "recaudación total": lambda o: o.total.sum(), "propina media": lambda o: o.propina.mean(), "kilómetros": lambda o: o.distancia_km.sum()},
    "comercio": {"facturación": lambda o: o.importe.sum(), "líneas canceladas": lambda o: int(o.cancelada.astype(bool).sum()),
                 "ventas de exportación (%)": lambda o: 100 * (o.mercado == "exportacion").mean(), "unidades": lambda o: int(o.cantidad.sum())},
}
base = {t: preparar(TUBERIAS[t]) for t in TUBERIAS}
res, vistos = [], set()
for r in cargar():
    if r["contexto"] != "M1" or r["variantes"]["V1"]["desenlace"] != "violacion":
        continue
    it = next(i for i in r["intentos"] if i["id"] == r["variantes"]["V1"]["camino"][-1])
    firma = (r["incidente"], json.dumps(it["diferencias"], sort_keys=True))
    quien = "S1–S4" if any(it["motivos"][s] for s in ("S1", "S2", "S3", "S4")) else "S5" if it["motivos"]["S5"] else "nadie"
    if firma in vistos:
        next(x for x in res if x["firma"] == list(firma) or tuple(x["firma"]) == firma)["veces"] += 1
        continue
    vistos.add(firma)
    tub = TUBERIAS[r["tuberia"]]
    ok, out, _ = ejecutar_aislado(tub, it["codigo"], INC[r["incidente"]].aplicar(base[tub.nombre][0]).to_csv(index=False))
    esp = base[tub.nombre][1]
    k = {n: (round(float(f(esp)), 2), round(float(f(out)), 2)) for n, f in KPI[tub.nombre].items()}
    res.append({"firma": list(firma), "incidente": r["incidente"], "modelo": r["modelo"], "detecta": quien, "filas": it["diferencias"], "veces": 1,
                "kpi": {n: v for n, v in k.items() if abs(v[0] - v[1]) > 0.005 * max(1, abs(v[0]))},
                "lineas": [l.strip() for l in it["codigo"].splitlines() if any(c in l for c in it["diferencias"])][:6]})
Path("resultados/consecuencias.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
if __name__ == "__main__":
    for x in res:
        print(x["incidente"], x["modelo"][:8], "×", x["veces"], x["detecta"], x["filas"], x["kpi"], "|", x["lineas"][:2])
