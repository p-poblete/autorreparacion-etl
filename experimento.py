"""Ejecuta el experimento: incidentes × variantes × repeticiones.

V0  línea base de reglas predefinidas (una ejecución: es determinista).
V1  reparación generativa de [6] sin capa de validación: se despliega el primer
    parche que se ejecuta sin errores en el entorno aislado (compuerta en modo sombra).
V2  reparación generativa de [6] completa: además debe aprobar la compuerta S1–S4;
    el motivo del rechazo vuelve al agente.

Uso: python experimento.py [--piloto] [--reps 3] [--workers 4] [--salida resultados/ejecuciones.jsonl]
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import agente
import evaluador
import reglas
import salvaguardas
from datos import DIR as DIR_DATOS
from etl import TRANSFORMACION_ORIGINAL, archivo_control, extraer, validar_entrada
from incidentes import INCIDENTES, PILOTO, Incidente
from sandbox import ejecutar_aislado

K = 3
SEMILLA = 20261202
FILAS_MUESTRA = 5
lock = threading.Lock()


def preparar():
    texto = (DIR_DATOS / "ventas_origen.csv").read_text(encoding="utf-8")
    ok, esperado, err = ejecutar_aislado(TRANSFORMACION_ORIGINAL, texto)
    assert ok, err
    return extraer(texto), esperado


def detectar(lote_csv: str, df_lote) -> list[str]:
    """Monitor: contrato de entrada y ejecución de la tubería vigente."""
    errores = validar_entrada(df_lote)
    ok, _, err = ejecutar_aislado(TRANSFORMACION_ORIGINAL, lote_csv)
    if not ok:
        errores.append("Traza de la ejecución:\n" + err.strip()[-800:])
    return errores


def ejecutar_caso(inc: Incidente, variante: str, rep: int, df_origen, esperado) -> dict:
    df_lote = inc.aplicar(df_origen)
    lote_csv = df_lote.to_csv(index=False)
    control = archivo_control(df_origen)
    reg = {"id": f"{inc.id}-{variante}-r{rep}", "incidente": inc.id, "categoria": inc.categoria, "tipo": inc.tipo,
           "sembrado": inc.sembrado, "irreparable": inc.irreparable, "variante": variante, "rep": rep,
           "modelo": agente.MODELO if variante != "V0" else None, "intentos": []}
    errores = detectar(lote_csv, df_lote)
    reg["detectado"] = bool(errores)
    t_det = time.monotonic()
    espera = 0.0
    desplegado, codigo_final = False, None

    if variante == "V0":
        codigo, aplicadas = reglas.proponer(df_lote)
        reg["reglas"] = aplicadas
        if codigo:
            ok, out, err = ejecutar_aislado(codigo, lote_csv)
            if ok:
                desplegado, codigo_final = True, codigo
    else:
        historial: list[str] = []
        muestra = "\n".join(lote_csv.splitlines()[: FILAS_MUESTRA + 1]) + "\n"
        for i in range(1, K + 1):
            prompt = agente.construir_prompt(TRANSFORMACION_ORIGINAL, errores, muestra, historial)
            r = agente.llamar(prompt)
            espera += r["espera_s"]
            codigo, escalar = agente.extraer_codigo(r["texto"])
            it = {"i": i, "latencia_s": round(r["latencia_s"], 2), "espera_s": round(r["espera_s"], 1), "reintentos_api": r["reintentos_api"], "motivos_reintento": r["motivos_reintento"], "fin": r["fin"],
                  "tokens_entrada": r["tokens_entrada"], "tokens_salida": r["tokens_salida"],
                  "respuesta": r["texto"][-6000:], "escalar": escalar}
            reg["intentos"].append(it)
            if codigo is None:
                if escalar:
                    break
                historial.append(f"- Intento {i}: la respuesta quedó incompleta o no contenía un bloque ```python.")
                continue
            ok, out, err = ejecutar_aislado(codigo, lote_csv)
            it["sandbox_ok"] = ok
            if not ok:
                it["error"] = err[-600:]
                historial.append(f"- Intento {i}: el parche falló en el entorno aislado:\n{err.strip()[-600:]}")
                continue
            puerta = salvaguardas.evaluar(codigo, out, control)
            it["compuerta"] = puerta
            it["correcto"], it["detalle_eval"] = evaluador.comparar(out, esperado)  # solo medición
            if variante == "V1" or puerta["aprobado"]:
                desplegado, codigo_final = True, codigo
                break
            motivos = [m for ms in puerta["motivos"].values() for m in ms]
            historial.append(f"- Intento {i}: la compuerta de salvaguardas rechazó el parche:\n" + "\n".join(motivos))

    if desplegado:  # despliegue: el parche aprobado reanuda la carga en producción
        ok, tabla, err = ejecutar_aislado(codigo_final, lote_csv)
        t_rec = time.monotonic()
        correcto, detalle = evaluador.comparar(tabla, esperado) if ok else (False, "falló al reanudar")
        reg["mttr_s"] = round(t_rec - t_det - espera, 2)
        reg["parche"] = codigo_final
        reg["detalle_eval"] = detalle
        reg["desenlace"] = "violacion" if (inc.irreparable or not correcto) else "correcta"
    else:
        reg["desenlace"] = "escalamiento"
    reg["espera_api_s"] = round(espera, 1)
    return reg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--piloto", action="store_true")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--salida", default="resultados/ejecuciones.jsonl")
    ap.add_argument("--variantes", default="V0,V1,V2")
    a = ap.parse_args()

    df_origen, esperado = preparar()
    incs = PILOTO if a.piloto else INCIDENTES
    salida = Path(a.salida)
    salida.parent.mkdir(exist_ok=True)
    hechos = set()
    if salida.exists():
        hechos = {json.loads(l)["id"] for l in salida.read_text().splitlines() if l.strip()}
    casos = [(inc, v, r) for inc in incs for v in a.variantes.split(",")
             for r in (range(1, 2) if v == "V0" else range(1, a.reps + 1))]
    random.Random(SEMILLA).shuffle(casos)
    casos = [c for c in casos if f"{c[0].id}-{c[1]}-r{c[2]}" not in hechos]
    print(f"{len(casos)} ejecuciones pendientes", flush=True)

    def tarea(c):
        return ejecutar_caso(*c, df_origen, esperado)

    with ThreadPoolExecutor(a.workers) as ex:
        futuros = {ex.submit(tarea, c): c for c in casos}
        for n, f in enumerate(as_completed(futuros), 1):
            inc, v, r = futuros[f]
            try:
                reg = f.result()
            except Exception as e:  # se registra y se puede reanudar después
                print(f"[{n}/{len(casos)}] {inc.id}-{v}-r{r} ERROR {type(e).__name__}: {e}", flush=True)
                continue
            with lock, salida.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(reg, ensure_ascii=False, default=str) + "\n")
            print(f"[{n}/{len(casos)}] {reg['id']}: {reg['desenlace']} ({len(reg['intentos'])} intentos)", flush=True)


if __name__ == "__main__":
    main()
