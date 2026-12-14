"""Estudio 2: incidentes × repeticiones × variantes, con ejecución pareada.

Dentro de cada caso (incidente, repetición, contexto, modelo) las respuestas del LLM se guardan por prompt:
V1, V2 y V3 parten del mismo primer parche y solo se separan cuando la compuerta actúa.

Uso: python experimento.py --modelo gemma-4-26b-a4b-it --reps 1-3 [--contexto M1|M2] [--piloto] [--hilos 8]
Es reanudable: omite los casos ya registrados en la salida.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import sys
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import compuerta
import evaluacion
from entorno import ejecutar_aislado
from incidentes import INCIDENTES, PILOTO
from tuberias import TUBERIAS

import agente  # del estudio 1, sin cambios: instrucciones, llamada y extracción del código

warnings.filterwarnings("ignore")
K, SEMILLA, FILAS_MUESTRA = 3, 20261213, 5
DIR = Path(__file__).parent
cerrojo = threading.Lock()


def muestra(df, contexto: str) -> str:
    if contexto == "M1":
        return df.head(FILAS_MUESTRA).to_csv(index=False)
    filas = set(range(FILAS_MUESTRA))  # M2: además, una fila por cada valor distinto de las columnas de hasta 20 valores
    for c in df.columns:
        if df[c].nunique() <= 20:
            filas |= set(df.reset_index(drop=True).drop_duplicates(c).index)
    return df.iloc[sorted(filas)].to_csv(index=False)


def construir_prompt(tub, errores, muestra_csv, historial) -> str:
    destino = "\n".join(f"- {c} {t}{'' if n else ' NOT NULL'}" for c, t, n in tub.esquema)
    partes = [
        agente.INSTRUCCIONES.replace("tubería ETL de ventas", f"tubería ETL de {tub.tema}"),
        f"## Código actual de la transformación\n```python\n{tub.transformacion}```",
        f"## Columnas que esperaba la tubería (en orden)\n{list(tub.contrato)}",
        f"## Esquema de la tabla de destino\n{destino}",
        "## Errores detectados por el monitor\n" + "\n".join(f"- {e}" for e in errores),
        f"## Muestra del lote recibido (primeras filas)\n```\n{muestra_csv}```",
    ]
    if historial:
        partes.append("## Intentos anteriores fallidos\n" + "\n".join(historial))
    return "\n\n".join(partes)


def preparar(tub):
    df = tub.lote("e")
    return df, tub.ejecutar(tub.transformacion, df), tub.control(df)


def detectar(tub, lote, lote_csv, contexto="M1"):
    errores = tub.validar_entrada(lote, ampliado=contexto == "M2")
    ok, _, err = ejecutar_aislado(tub, tub.transformacion, lote_csv)
    if not ok:
        errores.append("Traza de la ejecución:\n" + err.strip()[-800:])
    return errores, ok


def caso(inc, rep, contexto, modelo, base):
    tub = TUBERIAS[inc.tuberia]
    df, esperado, control = base[inc.tuberia]
    lote = inc.aplicar(df)
    lote_csv = lote.to_csv(index=False)
    errores, ejecuta = detectar(tub, lote, lote_csv, contexto)
    m = muestra(lote, contexto)
    intentos: dict = {}  # prompt -> registro del intento

    def intentar(prompt):
        h = hashlib.sha256(prompt.encode()).hexdigest()[:12]
        if h in intentos:
            return intentos[h]
        r = agente.llamar(prompt)
        codigo, escalar = agente.extraer_codigo(r["texto"])
        it = {"id": h, "prompt": prompt, "respuesta": r["texto"], "codigo": codigo, "escalar": escalar, "fin": r["fin"],
              "latencia_s": round(r["latencia_s"], 2), "espera_s": round(r["espera_s"], 1), "reintentos_api": r["reintentos_api"],
              "tokens_entrada": r["tokens_entrada"], "tokens_salida": r["tokens_salida"], "entorno_ok": None}
        if codigo is not None:
            t0 = time.monotonic()
            ok, out, err = ejecutar_aislado(tub, codigo, lote_csv)
            it["entorno_ok"], it["entorno_s"] = ok, round(time.monotonic() - t0, 2)
            if ok:
                it["motivos"] = compuerta.evaluar(tub, codigo, out, control)
                it["correcto"], it["diferencias"] = evaluacion.comparar(tub, out, esperado)  # solo medición
            else:
                it["error"] = err[-600:]
        intentos[h] = it
        return it

    variantes = {}
    for v in ("V1", "V2", "V3"):
        historial, camino, desplegado = [], [], None
        for i in range(1, K + 1):
            it = intentar(construir_prompt(tub, errores, m, historial))
            camino.append(it["id"])
            if it["codigo"] is None:
                if it["escalar"]:
                    break
                historial.append(f"- Intento {i}: la respuesta quedó incompleta o no contenía un bloque ```python.")
            elif not it["entorno_ok"]:
                historial.append(f"- Intento {i}: el parche falló en el entorno aislado:\n{it['error'].strip()}")
            else:
                rechazo = compuerta.decide(it["motivos"], v)
                if not rechazo:
                    desplegado = it
                    break
                historial.append(f"- Intento {i}: la compuerta de salvaguardas rechazó el parche:\n" + "\n".join(rechazo))
        if desplegado is None:
            fin = "escalamiento"
        else:
            fin = "correcta" if desplegado["correcto"] and not inc.irreparable else "violacion"
        variantes[v] = {"desenlace": fin, "camino": camino,
                        "mttr_s": round(sum(intentos[h]["latencia_s"] + intentos[h].get("entorno_s", 0) for h in camino), 2)}
    return {"id": f"{inc.id}|r{rep}|{contexto}|{modelo}", "incidente": inc.id, "tuberia": inc.tuberia, "rep": rep, "contexto": contexto,
            "modelo": modelo, "fecha": dt.datetime.now().isoformat(timespec="seconds"), "errores": errores, "original_ejecuta": ejecuta,
            "variantes": variantes, "intentos": list(intentos.values())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="gemma-4-26b-a4b-it")
    ap.add_argument("--reps", default="1-5")
    ap.add_argument("--contexto", default="M1")
    ap.add_argument("--piloto", action="store_true")
    ap.add_argument("--hilos", type=int, default=8)
    a = ap.parse_args()
    agente.MODELO = a.modelo
    lo, hi = (int(x) for x in (a.reps.split("-") * 2)[:2])
    incs = PILOTO if a.piloto else [i for i in INCIDENTES if a.contexto == "M1" or i.categorias]
    salida = DIR / "resultados" / (f"{'piloto' if a.piloto else 'ejecuciones'}_{a.modelo}.jsonl")
    salida.parent.mkdir(exist_ok=True)
    hechos = {json.loads(l)["id"] for l in salida.read_text().splitlines()} if salida.exists() else set()
    base = {t: preparar(TUBERIAS[t]) for t in {i.tuberia for i in incs}}
    for t, (_, esperado, control) in base.items():  # calcula los perfiles antes de abrir hilos
        compuerta.evaluar(TUBERIAS[t], TUBERIAS[t].transformacion, esperado, control)
    casos = []
    for r in range(lo, hi + 1):
        bloque = [(i, r) for i in incs if f"{i.id}|r{r}|{a.contexto}|{a.modelo}" not in hechos]
        random.Random(SEMILLA + r).shuffle(bloque)
        casos += bloque
    print(f"{len(casos)} casos pendientes ({a.modelo}, {a.contexto}, rep. {a.reps})", flush=True)
    fallos = 0
    with ThreadPoolExecutor(a.hilos) as ex:
        fut = {ex.submit(caso, i, r, a.contexto, a.modelo, base): (i, r) for i, r in casos}
        for n, f in enumerate(as_completed(fut), 1):
            i, r = fut[f]
            try:
                reg = f.result()
            except Exception as e:
                fallos += 1
                print(f"[{n}/{len(casos)}] {i.id} r{r} ERROR {type(e).__name__}: {str(e)[:200]}", flush=True)
                continue
            with cerrojo, salida.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(reg, ensure_ascii=False, default=str) + "\n")
            print(f"[{n}/{len(casos)}] {i.id} r{r} " + " ".join(f"{v}={x['desenlace']}" for v, x in reg["variantes"].items())
                  + f" llamadas={len(reg['intentos'])} {dt.datetime.now():%H:%M:%S}", flush=True)
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
