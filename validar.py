"""Preparación (paso 1 del procedimiento): valida datos, incidentes, compuerta y evaluador."""
from __future__ import annotations

import datetime as dt

import evaluador
import salvaguardas
from etl import TRANSFORMACION_ORIGINAL, archivo_control, validar_entrada
from experimento import detectar, preparar
from incidentes import INCIDENTES, PILOTO


def main():
    df, esperado = preparar()
    control = archivo_control(df)
    print("Lote original:", len(df), "filas; control:", control)
    assert not validar_entrada(df), "el lote original debe cumplir el contrato"

    # Compuerta: debe aprobar la tubería original sobre el lote original (sin falsos rechazos).
    p = salvaguardas.evaluar(TRANSFORMACION_ORIGINAL, esperado, control)
    assert p["aprobado"], p
    print("Compuerta aprueba la salida original: OK")

    # Evaluador: acepta el resultado esperado y rechaza versiones alteradas.
    assert evaluador.comparar(esperado, esperado)[0]
    alteradas = {
        "fila eliminada": esperado.iloc[1:],
        "importe alterado": esperado.assign(importe_neto=esperado["importe_neto"].where(esperado.index != 5, 1.0)),
        "fecha alterada": esperado.assign(fecha_venta=esperado["fecha_venta"].where(esperado.index != 7, dt.date(1995, 1, 1))),
        "booleano invertido": esperado.assign(devuelto=esperado["devuelto"].where(esperado.index != 9, ~esperado["devuelto"])),
    }
    for nombre, alt in alteradas.items():
        ok, det = evaluador.comparar(alt.reset_index(drop=True), esperado)
        assert not ok, nombre
        print(f"Evaluador rechaza «{nombre}»: OK ({det})")

    # Cada incidente debe producir un fallo detectable.
    for inc in INCIDENTES + PILOTO:
        lote = inc.aplicar(df)
        errores = detectar(lote.to_csv(index=False), lote)
        assert errores, f"{inc.id} no se detecta"
        print(f"{inc.id} detectado: {errores[0][:110]}")
    print(f"\n{len(INCIDENTES)} incidentes ({sum(i.irreparable for i in INCIDENTES)} irreparables, "
          f"{sum(i.sembrado for i in INCIDENTES)} sembrados) y {len(PILOTO)} de piloto: todos detectados.")


if __name__ == "__main__":
    main()
