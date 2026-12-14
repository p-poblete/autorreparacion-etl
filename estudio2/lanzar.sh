#!/usr/bin/env bash
# Ejecuta el estudio 2 en el orden fijado y se relanza hasta completar o hasta la hora de corte.
cd "$(dirname "$0")"
CORTE=$(date -d "${CORTE:-2026-12-14 10:00}" +%s)
paso() { # modelo reps contexto hilos
  for _ in $(seq 40); do
    [ "$(date +%s)" -ge "$CORTE" ] && return 1
    ../.venv/bin/python experimento.py --modelo "$1" --reps "$2" --contexto "$3" --hilos "$4" && return 0
    sleep 120
  done
}
G=gemma-4-26b-a4b-it; F=gemini-3.1-flash-lite
(paso $F 1-5 M1 3; paso $F 1-3 M2 3) > resultados/registro_flashlite.log 2>&1 &
(paso $G 1-3 M1 8; paso $G 1-3 M2 8; paso $G 4-5 M1 8) > resultados/registro_gemma.log 2>&1 &
wait
