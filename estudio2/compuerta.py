"""Compuerta S1–S5. S1–S4 siguen al estudio 1; S5 es la salvaguarda semántica (variante V3).

No tiene acceso al resultado esperado: usa el parche, la salida provisional, las reglas,
el archivo de control y la salida de los lotes históricos.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent.parent))
from salvaguardas import s1_alcance  # noqa: E402  (sin cambios respecto del estudio 1)

FACTOR, MIN_VT, MIN_KS, ESTABLE = 1.5, 0.10, 0.10, 0.01
COL_PERIODO = "fuera del mes del lote"


def s2_contrato(tub, out):
    m = []
    for c, _, nulo in tub.esquema:
        if not nulo and out[c].isna().any():
            m.append(f"S2: hay valores nulos en {c}, que no los admite.")
    return m


def tolerancias(tub, historicos: dict) -> dict:
    """Proporción de filas fuera de rango que se tolera: la máxima histórica más un punto."""
    return {r.texto: max(float(r.mala(h).mean()) for h in historicos.values()) + 0.01 for r in tub.reglas if r.rango}


def s3_reglas(tub, out, tol: dict, historico: bool = False):
    m = []
    if out.duplicated(tub.clave).any():
        m.append(f"S3: la clave ({', '.join(tub.clave)}) no es única.")
    for r in tub.reglas:
        if historico and COL_PERIODO in r.texto:  # cada lote histórico tiene su propio mes
            continue
        p = float(r.mala(out).mean())
        if p > tol.get(r.texto, 0):
            extra = f" en el {100 * p:.1f} % de las filas (tolerancia {100 * tol[r.texto]:.1f} %)" if r.rango else ""
            m.append(f"S3: {r.texto}{extra}.")
    return m


def s4_conservacion(out, control):
    if len(out) != control["n_filas"]:
        return [f"S4: se cargarían {len(out)} filas, pero el archivo de control declara {control['n_filas']}."]
    return [f"S4: la suma de {c} no coincide con el total de control."
            for c, v in control["totales"].items() if abs(float(out[c].sum()) - v) > 0.0001 * abs(v)]


def _frec(out, col):
    """Frecuencias relativas; el nulo es una categoría más. «col?» perfila solo presencia o ausencia."""
    s = out[col.rstrip("?")]
    s = s.isna() if col.endswith("?") else s.astype(object).where(s.notna(), "(nulo)")
    return s.astype(str).value_counts(normalize=True)


def vt(p, q):
    return 0.5 * float(p.subtract(q, fill_value=0).abs().sum())


def ks(x, y):
    x, y = np.sort(np.asarray(x, float)), np.sort(np.asarray(y, float))
    z = np.concatenate([x, y])
    return float(np.abs(np.searchsorted(x, z, "right") / len(x) - np.searchsorted(y, z, "right") / len(y)).max())


class Perfil:
    """Perfil histórico de S5 y sus umbrales, que no usan el lote evaluado."""

    def __init__(self, tub, historicos: dict, factor: float = FACTOR):
        self.tub, self.hs, self.factor = tub, list(historicos.values()), factor
        self.todo = pd.concat(self.hs, ignore_index=True)
        self.ref = {c: _frec(self.todo, c) for c in tub.categoricas}
        self.estables = {c: [k for k in self.ref[c].index if all(_frec(h, c).get(k, 0) >= ESTABLE for h in self.hs)] for c in tub.categoricas}
        self.dmax = {}
        for c in tub.categoricas + tub.numericas:
            d = []
            for i, h in enumerate(self.hs):
                resto = pd.concat([x for j, x in enumerate(self.hs) if j != i])
                d.append(vt(_frec(h, c), _frec(resto, c)) if c in tub.categoricas else ks(h[c], resto[c]))
            self.dmax[c] = max(d)

    def umbral(self, c, factor=None):
        f = factor or self.factor
        return max(f * self.dmax[c], (MIN_VT if c in self.tub.categoricas else MIN_KS) * f / FACTOR)

    def distancias(self, out):
        return {c: vt(_frec(out, c), self.ref[c]) if c in self.tub.categoricas else ks(out[c].dropna(), self.todo[c]) for c in self.dmax}

    def ausentes(self, out):
        return {c: a for c, e in self.estables.items() if (a := [k for k in e if k not in _frec(out, c).index])}

    def evaluar(self, out, factor=None):
        m = []
        aus = self.ausentes(out)
        for c, a in aus.items():
            det = ", ".join(f"{k} ({100 * self.ref[c][k]:.1f} % histórico)" for k in a)
            m.append(f"S5: en {c.rstrip('?')} no aparece ningún valor {det}.")
        for c, d in self.distancias(out).items():
            if d > self.umbral(c, factor) and c not in aus:
                m.append(f"S5: la distribución de {c.rstrip('?')} difiere de las cargas anteriores (distancia {d:.2f}, umbral {self.umbral(c, factor):.2f}).")
        return m


def decide(motivos: dict, variante: str) -> list[str]:
    """Motivos que aplica cada variante. S5 solo actúa si S1–S4 aprueban, de modo que V3
    coincide con V2 hasta que S5 interviene."""
    base = [m for s in ("S1", "S2", "S3", "S4") for m in motivos[s]]
    if variante == "V1":
        return []
    return base if variante == "V2" or base else motivos["S5"]


_perfiles: dict = {}


def evaluar(tub, codigo: str, out, control: dict) -> dict:
    """Motivos de rechazo de cada salvaguarda. Se calculan todas, aunque una falle, para el análisis."""
    if tub.nombre not in _perfiles:
        _perfiles[tub.nombre] = (tolerancias(tub, tub.historicos), Perfil(tub, tub.historicos))
    tol, perfil = _perfiles[tub.nombre]
    m = {"S1": s1_alcance(codigo), "S2": s2_contrato(tub, out)}
    limpio = not m["S2"]
    m["S3"] = s3_reglas(tub, out, tol) if limpio else []
    m["S4"] = s4_conservacion(out, control) if limpio else []
    m["S5"] = perfil.evaluar(out) if limpio else []
    return m
