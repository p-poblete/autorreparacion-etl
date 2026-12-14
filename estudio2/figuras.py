"""Figuras de la tesis a partir de resultados/resumen.json."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = json.loads(Path("resultados/resumen.json").read_text())
MODELOS = [("gemma-4-26b-a4b-it", "Gemma 4 26B"), ("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite")]
MODELOS = [m for m in MODELOS if m[0] in R]
DEST = Path("../../4-tesis/figuras")
plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
COL = {"correcta": "#4C78A8", "violacion": "#C44E52", "escalamiento": "#C9CCD1"}
NOM = {"correcta": "Correcta", "violacion": "Violación de integridad", "escalamiento": "Escalamiento"}

fig, ejes = plt.subplots(1, len(MODELOS), figsize=(6.6, 2.3), sharey=True, squeeze=False)
for ax, (m, t) in zip(ejes[0], MODELOS):
    for y, v in enumerate(["V1", "V2", "V3"]):
        n = R[m]["variantes"][v]["n"]
        tot, x = sum(n.values()), 0
        for d in COL:
            w = 100 * n.get(d, 0) / tot
            ax.barh(y, w, left=x, color=COL[d], edgecolor="white", hatch="///" if d == "violacion" else None, label=NOM[d] if y == 0 else None, height=.62)
            if w >= 4.5:
                ax.text(x + w / 2, y, f"{w:.1f}".replace(".", ","), ha="center", va="center", fontsize=8, color="black" if d == "escalamiento" else "white",
                        bbox=dict(facecolor=COL[d], edgecolor="none", pad=.8) if d == "violacion" else None)
            elif d == "violacion" and w > 0:
                ax.annotate(f"{w:.1f}".replace(".", ","), (x + w / 2, y - .31), (x + w / 2, y - .42), ha="center", va="bottom", fontsize=8, color=COL[d])
            x += w
    ax.set_yticks(range(3), ["V1, sin compuerta", "V2, S1–S4", "V3, S1–S5"])
    ax.set_title(t, fontsize=9)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Porcentaje de ejecuciones")
ejes[0][0].invert_yaxis()
h, l = ejes[0][0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(.5, -.06))
fig.tight_layout(rect=(0, .05, 1, 1))
for e in ("pdf", "png"):
    fig.savefig(DEST / f"fig_variantes.{e}", dpi=170, bbox_inches="tight")

# Compromiso entre errores no detectados y falsas alarmas al variar el umbral de S5
fs = ["0.5", "1", "1.5", "2", "3"]
fig, ax = plt.subplots(figsize=(5.2, 2.6))
for (m, t), mk in zip(MODELOS, ("o", "s")):
    tot = R[m]["parches"]["primeros_incorrectos"]
    ax.plot([float(f) for f in fs], [100 * R[m]["sensibilidad"]["factor"].get(f, 0) / tot for f in fs], marker=mk, label=f"Errores detectados, {t}", color="#4C78A8" if mk == "o" else "#7BA3C9")
ax.plot([float(f) for f in fs], [100 * R["S5_falsas_por_factor"][f] / 22 for f in fs], marker="^", ls="--", color="#C44E52", label="Falsas alarmas (22 lotes)")
ax.axvline(1.5, color="#888", lw=.8, ls=":")
ax.text(1.53, 50, "umbral fijado", fontsize=8, color="#555")
ax.set_xlabel("Factor del umbral de S5")
ax.set_ylabel("Porcentaje")
ax.set_ylim(0, 105)
ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.22), ncol=1)
for e in ("pdf", "png"):
    fig.savefig(DEST / f"fig_umbral.{e}", dpi=170, bbox_inches="tight")
