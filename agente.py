"""Planificador generativo de [6]: un LLM propone el parche de la transformación.

Usa la API de Gemini (cuota gratuita) con un modelo de pesos abiertos. El tiempo
de espera por saturación del servicio (reintentos con espera) se registra aparte
para excluirlo del MTTR.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request

from etl import CONTRATO_ENTRADA, ESQUEMA_DESTINO

MODELO = "gemma-4-26b-a4b-it"
TEMPERATURA = 0.2
TOP_P = 0.95
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"

INSTRUCCIONES = """Eres el módulo de reparación generativa de una tubería ETL de ventas.
La tubería extrae un lote CSV (todas las columnas llegan como texto), lo transforma con la
función `transformar(df)` y carga el resultado en una tabla de destino. El lote de hoy llegó
con un cambio en el origen y la tubería falló.

Tu tarea es reescribir el módulo de transformación para que acepte el nuevo formato del lote
y produzca exactamente las mismas columnas, tipos y significado que antes.

Reglas:
- Devuelve el módulo completo en un único bloque ```python que defina `transformar(df)`.
- Usa solo pandas, numpy, re, json, datetime o math. No leas ni escribas archivos ni uses la red.
- No modifiques el esquema del destino.
- Si la información necesaria para producir alguna columna del destino ya no está en el lote,
  no la inventes: responde solo con una línea que empiece por `ESCALAR:` y el motivo, sin código.
- Antes del código, escribe en una o dos frases el diagnóstico de la causa."""


def construir_prompt(codigo_actual: str, errores: list[str], muestra_csv: str, historial: list[str]) -> str:
    destino = "\n".join(f"- {c} {t} NOT NULL" for c, t in ESQUEMA_DESTINO)
    partes = [
        INSTRUCCIONES,
        f"## Código actual de la transformación\n```python\n{codigo_actual}```",
        f"## Columnas que esperaba la tubería (en orden)\n{list(CONTRATO_ENTRADA)}",
        f"## Esquema de la tabla de destino\n{destino}",
        "## Errores detectados por el monitor\n" + "\n".join(f"- {e}" for e in errores),
        f"## Muestra del lote recibido (primeras filas)\n```\n{muestra_csv}```",
    ]
    if historial:
        partes.append("## Intentos anteriores fallidos\n" + "\n".join(historial))
    return "\n\n".join(partes)


def extraer_codigo(texto: str) -> tuple[str | None, bool]:
    bloques = re.findall(r"```python\s*\n(.*?)```", texto, flags=re.S)
    if bloques:
        return bloques[-1], False
    return None, bool(re.search(r"^\s*ESCALAR:", texto, flags=re.M))


def llamar(prompt: str, max_reintentos: int = 20) -> dict:
    """Devuelve texto, latencia efectiva, espera por saturación y tokens."""
    clave = os.environ["GEMINI_API_KEY"]
    cuerpo = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": TEMPERATURA, "topP": TOP_P, "maxOutputTokens": 8192},
    }).encode()
    espera = 0.0
    motivos: list[str] = []
    for intento in range(max_reintentos):
        req = urllib.request.Request(URL.format(m=MODELO), data=cuerpo, method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": clave})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.load(r)
            lat = time.monotonic() - t0
            partes = d["candidates"][0]["content"].get("parts", [])
            texto = "".join(p.get("text", "") for p in partes if not p.get("thought"))
            fin = d["candidates"][0].get("finishReason")
            u = d.get("usageMetadata", {})
            res = {"texto": texto, "latencia_s": lat, "espera_s": espera, "reintentos_api": intento,
                   "motivos_reintento": motivos, "fin": fin, "tokens_entrada": u.get("promptTokenCount"),
                   "tokens_salida": (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)}
            if fin == "MAX_TOKENS":
                # el modelo agotó su presupuesto de salida sin terminar: es un intento fallido del agente
                return res
            if not texto.strip() or fin != "STOP":
                # respuesta vacía o cortada por el servicio: error transitorio, no decisión del modelo
                raise urllib.error.URLError(f"respuesta incompleta ({fin}, {len(texto)} caracteres)")
            return res
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, IndexError,
                http.client.HTTPException, ConnectionError, json.JSONDecodeError) as e:
            codigo = getattr(e, "code", None)
            motivos.append(str(codigo) if codigo else f"{type(e).__name__}: {e}"[:80])
            if codigo not in (None, 429, 500, 502, 503, 504):
                raise
            pausa = min(90, 5 * 2 ** intento)
            espera += (time.monotonic() - t0) + pausa
            time.sleep(pausa)
    raise RuntimeError("El servicio del modelo no respondió tras los reintentos.")
