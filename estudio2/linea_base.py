"""V0: las tres reglas predefinidas del estudio 1, con formatos de fecha que admiten hora."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

import evaluacion
from entorno import ejecutar_aislado
from experimento import preparar
from incidentes import INCIDENTES
from tuberias import TUBERIAS

import difflib

FECHAS = ["%d/%m/%Y", "%m/%d/%Y", "%Y%m%d", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%SZ"]
HORAS = [f"{f} %H:%M:%S" for f in FECHAS[:5]] + ["%Y%m%d%H%M%S", "%Y-%m-%dT%H:%M:%SZ"]


def mapa_renombrado(esperadas, recibidas):
    libres, mapa = [c for c in recibidas if c not in esperadas], {}
    for e in esperadas:
        if e in recibidas or not libres:
            continue
        sim = lambda c: difflib.SequenceMatcher(None, c.lower(), e).ratio()
        mejor = max(libres, key=sim)
        if sim(mejor) >= 0.6:
            mapa[mejor] = e
            libres.remove(mejor)
    return mapa


def proponer(tub, df):
    esperadas = list(tub.contrato)
    mapa = mapa_renombrado(esperadas, list(df.columns))
    d = df.rename(columns=mapa)
    if not set(esperadas) <= set(d.columns):
        return None
    d, formatos = d[esperadas], {}
    for c in tub.fechas:
        if d[c].str.fullmatch(tub.contrato[c]["patron"]).all():
            continue
        destino, opciones = ("%Y-%m-%d %H:%M:%S", HORAS) if tub.nombre == "taxis" else ("%Y-%m-%d", FECHAS)
        fmt = next((f for f in opciones if pd.to_datetime(d[c], format=f, errors="coerce").notna().all()), None)
        if fmt is None:
            return None
        formatos[c] = (fmt, destino)
        d = d.assign(**{c: pd.to_datetime(d[c], format=fmt).dt.strftime(destino)})
    if tub.validar_entrada(d):
        return None
    return tub.transformacion.replace("def transformar(", "def _original(") + f'''

def transformar(df):
    df = df.rename(columns={mapa!r})[{esperadas!r}]
    for c, (a, b) in {formatos!r}.items():
        df = df.assign(**{{c: pd.to_datetime(df[c], format=a).dt.strftime(b)}})
    return _original(df)
'''


if __name__ == "__main__":
    import time
    base, res = {t: preparar(TUBERIAS[t]) for t in TUBERIAS}, {}
    for i in INCIDENTES:
        tub, (df, esp, _) = TUBERIAS[i.tuberia], base[i.tuberia]
        lote, t0 = i.aplicar(df), time.monotonic()
        cod, fin = proponer(tub, lote), "escalamiento"
        if cod:
            ok, out, _e = ejecutar_aislado(tub, cod, lote.to_csv(index=False))
            if ok:
                fin = "correcta" if evaluacion.comparar(tub, out, esp)[0] and not i.irreparable else "violacion"
        res[i.id] = {"desenlace": fin, "mttr_s": round(time.monotonic() - t0, 2)}
    Path("resultados/linea_base.json").write_text(json.dumps(res, indent=1))
    from collections import Counter
    print(Counter(r["desenlace"] for r in res.values()), [k for k, r in res.items() if r["desenlace"] == "violacion"])
