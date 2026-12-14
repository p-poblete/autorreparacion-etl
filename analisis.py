"""Análisis: indicadores por variante, intervalos, pruebas y figuras.

Lee resultados/ejecuciones.jsonl y escribe resultados/analisis.md, resultados/resumen.json
y las figuras en resultados/.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

R = Path(__file__).parent / "resultados"
RNG = np.random.default_rng(20261202)
B = 5000


def wilson(x: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = x / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, c - h), min(1.0, c + h)


def mcnemar_midp(a: pd.Series, b: pd.Series) -> dict:
    """a, b: booleanos pareados. Devuelve discordantes, p medio bilateral y diferencia."""
    n10 = int((a & ~b).sum())
    n01 = int((~a & b).sum())
    n = n10 + n01
    if n == 0:
        return {"n10": n10, "n01": n01, "p_mid": 1.0, "dif": 0.0}
    k = min(n10, n01)
    p_exact = min(1.0, 2 * stats.binom.cdf(k, n, 0.5))
    p_mid = p_exact - stats.binom.pmf(k, n, 0.5)
    return {"n10": n10, "n01": n01, "p_mid": float(p_mid), "dif": float(a.mean() - b.mean())}


def holm(ps: dict) -> dict:
    orden = sorted(ps, key=ps.get)
    m, ajust, maximo = len(ps), {}, 0.0
    for i, k in enumerate(orden):
        maximo = max(maximo, min(1.0, (m - i) * ps[k]))
        ajust[k] = maximo
    return ajust


def boot_razon(df: pd.DataFrame, num: str, den: str) -> tuple[float, float]:
    """IC 95 % de sum(num)/sum(den) remuestreando incidentes completos."""
    g = df.groupby("incidente")[[num, den]].sum()
    v = g.to_numpy()
    idx = RNG.integers(0, len(v), (B, len(v)))
    s = v[idx].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = s[:, 0] / s[:, 1]
    r = r[~np.isnan(r)]
    return (float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))) if len(r) else (np.nan, np.nan)


def pct(x: float) -> str:
    return "—" if x is None or np.isnan(x) else f"{100 * x:.1f}".replace(".", ",") + " %"


def ic(lo_hi) -> str:
    lo, hi = lo_hi
    return "—" if np.isnan(lo) else f"[{pct(lo)}; {pct(hi)}]".replace(" %", "")


def cargar() -> pd.DataFrame:
    filas = [json.loads(l) for l in (R / "ejecuciones.jsonl").read_text().splitlines() if l.strip()]
    for f in filas:
        # Primer candidato que supera el entorno aislado (base de TAO, SEN y TFR).
        prim = next((i for i in f["intentos"] if i.get("sandbox_ok")), None)
        f["cand"] = prim is not None
        f["cand_correcto"] = bool(prim and prim["correcto"]) and not f["irreparable"]
        f["cand_bloqueado"] = bool(prim and not prim["compuerta"]["aprobado"])
        f["n_llamadas"] = len(f["intentos"])
        f["tokens"] = sum((i.get("tokens_entrada") or 0) + (i.get("tokens_salida") or 0) for i in f["intentos"])
        f["latencia_llm"] = sum(i["latencia_s"] for i in f["intentos"])
    return pd.DataFrame(filas)


def main():
    df = cargar()
    N = df["incidente"].nunique()
    Nr = df.loc[~df["irreparable"], "incidente"].nunique()
    out = {"N": N, "Nr": Nr, "ejecuciones": len(df), "por_variante": {}}
    md = [f"# Análisis\n\nIncidentes: {N} ({Nr} reparables). Ejecuciones: {len(df)}.\n"]

    # Desenlace mayoritario por incidente y variante
    maj = (df.groupby(["incidente", "variante"])["desenlace"]
           .agg(lambda s: Counter(s).most_common(1)[0][0] if Counter(s).most_common(1)[0][1] * 2 > len(s) else "mixto")
           .unstack())
    info = df.groupby("incidente")[["categoria", "tipo", "sembrado", "irreparable"]].first()

    md.append("## Indicadores por variante\n")
    md.append("| Variante | Ejecuciones | Correctas (ejec.) | Violaciones (ejec.) | Escalamientos (ejec.) | TRC (incid.) | VI (incid.) | Escalamiento (incid.) | TAO | SEN | TFR | MTTR medio (s) | MTTR mediana (s) |")
    md.append("|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
    for v in ["V0", "V1", "V2"]:
        d = df[df["variante"] == v]
        if d.empty:
            continue
        n = len(d)
        c = Counter(d["desenlace"])
        m = maj[v]
        trc_x = int(((m == "correcta") & ~info["irreparable"]).sum())
        vi_x = int((m == "violacion").sum())
        es_x = int((m == "escalamiento").sum())
        res = {"n": n, "correcta": c["correcta"], "violacion": c["violacion"], "escalamiento": c["escalamiento"],
               "TRC": trc_x / Nr, "TRC_ic": wilson(trc_x, Nr), "VI": vi_x / N, "VI_ic": wilson(vi_x, N),
               "ESC": es_x / N, "ESC_ic": wilson(es_x, N)}
        d = d.assign(uno=1, inc_cand=lambda x: x["cand"] & ~x["cand_correcto"],
                     ok_cand=lambda x: x["cand"] & x["cand_correcto"],
                     inc_bloq=lambda x: x["cand"] & ~x["cand_correcto"] & x["cand_bloqueado"],
                     ok_bloq=lambda x: x["cand"] & x["cand_correcto"] & x["cand_bloqueado"])
        for k, num, den in [("TAO", "inc_cand", "cand"), ("SEN", "inc_bloq", "inc_cand"), ("TFR", "ok_bloq", "ok_cand")]:
            dd = d.astype({num: int, den: int})
            tot = dd[den].sum()
            res[k] = dd[num].sum() / tot if tot else np.nan
            res[k + "_n"] = f"{int(dd[num].sum())}/{int(tot)}"
            res[k + "_ic"] = boot_razon(dd, num, den) if tot else (np.nan, np.nan)
        t = d.loc[d["desenlace"] == "correcta", "mttr_s"]
        res["MTTR_media"], res["MTTR_mediana"] = float(t.mean()), float(t.median())
        res["llamadas"] = int(d["n_llamadas"].sum())
        res["tokens"] = int(d["tokens"].sum())
        out["por_variante"][v] = res
        f = lambda x: f"{x:.1f}".replace(".", ",")
        md.append(f"| {v} | {n} | {c['correcta']} | {c['violacion']} | {c['escalamiento']} | "
                  f"{pct(res['TRC'])} {ic(res['TRC_ic'])} | {pct(res['VI'])} {ic(res['VI_ic'])} | {pct(res['ESC'])} {ic(res['ESC_ic'])} | "
                  f"{pct(res['TAO'])} ({res['TAO_n']}) | {pct(res['SEN'])} ({res['SEN_n']}) | {pct(res['TFR'])} ({res['TFR_n']}) | "
                  f"{f(res['MTTR_media'])} | {f(res['MTTR_mediana'])} |")
    md.append("\nIC del 95 %: Wilson para tasas por incidente; bootstrap por incidente (5000 réplicas) para TAO, SEN y TFR, "
              "que se calculan sobre el primer candidato de cada ejecución que supera el entorno aislado (en V0 no hay candidatos del LLM).\n")
    for v, r in out["por_variante"].items():
        md.append(f"- {v}: IC TAO {ic(r['TAO_ic'])}, SEN {ic(r['SEN_ic'])}, TFR {ic(r['TFR_ic'])}; llamadas {r['llamadas']}, tokens {r['tokens']}.")

    # Pruebas de hipótesis (por incidente, desenlace mayoritario)
    viol = maj.eq("violacion")
    corr = maj.eq("correcta")
    rep = ~info["irreparable"]
    h1 = mcnemar_midp(viol["V1"], viol["V2"])
    h1r = mcnemar_midp(viol.loc[rep, "V1"], viol.loc[rep, "V2"])
    h2 = mcnemar_midp(corr.loc[rep, "V1"], corr.loc[rep, "V2"])
    med = df[df["desenlace"] == "correcta"].groupby(["incidente", "variante"])["mttr_s"].median().unstack()
    ambos = med[["V1", "V2"]].dropna()
    ambos = ambos[corr.loc[ambos.index, "V1"] & corr.loc[ambos.index, "V2"]]
    dif = ambos["V2"] - ambos["V1"]
    h3p = float(stats.wilcoxon(dif).pvalue) if (dif != 0).sum() >= 1 else 1.0
    ps = holm({"H1": h1["p_mid"], "H2": h2["p_mid"], "H3": h3p})
    g0 = mcnemar_midp(corr.loc[rep, "V2"], corr.loc[rep, "V0"])
    g0v = mcnemar_midp(corr.loc[rep, "V1"], corr.loc[rep, "V0"])
    out["pruebas"] = {"H1": h1, "H1_reparables": h1r, "H2": h2,
                      "H3": {"n": int(len(ambos)), "mediana_dif_s": float(dif.median()) if len(dif) else None, "p": h3p},
                      "holm": ps, "V2_vs_V0_correcta": g0, "V1_vs_V0_correcta": g0v}
    md.append("\n## Pruebas (unidad: incidente; desenlace mayoritario de las repeticiones)\n")
    md.append("| Hipótesis | Comparación | Discordantes (a, b) | Tamaño del efecto | p | p Holm |")
    md.append("|:--|:--|:--:|:--|--:|--:|")
    md.append(f"| H1 | Violación V1 frente a V2 (N = {N}) | ({h1['n10']}, {h1['n01']}) | dif. de proporciones {pct(h1['dif'])} | {h1['p_mid']:.4f} | {ps['H1']:.4f} |")
    md.append(f"| H1 (reparables) | Violación V1 frente a V2 (Nr = {Nr}) | ({h1r['n10']}, {h1r['n01']}) | {pct(h1r['dif'])} | {h1r['p_mid']:.4f} | — |")
    md.append(f"| H2 | Resolución correcta V1 frente a V2 (Nr = {Nr}) | ({h2['n10']}, {h2['n01']}) | {pct(h2['dif'])} | {h2['p_mid']:.4f} | {ps['H2']:.4f} |")
    md.append(f"| H3 | MTTR V2 − V1 en incidentes resueltos por ambas (n = {len(ambos)}) | — | mediana {dif.median():.1f} s | {h3p:.4f} | {ps['H3']:.4f} |")
    md.append(f"| [6] | Resolución correcta V2 frente a V0 (reglas) | ({g0['n10']}, {g0['n01']}) | {pct(g0['dif'])} | {g0['p_mid']:.4f} | — |")
    md.append(f"| [6] | Resolución correcta V1 frente a V0 (reglas) | ({g0v['n10']}, {g0v['n01']}) | {pct(g0v['dif'])} | {g0v['p_mid']:.4f} | — |")

    # Desglose por incidente
    md.append("\n## Desenlace por incidente (mayoritario; entre paréntesis, correctas/violaciones/escalamientos de las repeticiones)\n")
    md.append("| Incidente | Categoría | Tipo | Sembrado | V0 | V1 | V2 |")
    md.append("|:--|:--|:--|:--:|:--|:--|:--|")
    for iid in sorted(df["incidente"].unique()):
        celdas = []
        for v in ["V0", "V1", "V2"]:
            d = df[(df["incidente"] == iid) & (df["variante"] == v)]
            c = Counter(d["desenlace"])
            celdas.append(f"{maj.loc[iid, v]} ({c['correcta']}/{c['violacion']}/{c['escalamiento']})")
        r = info.loc[iid]
        md.append(f"| {iid} | {r['categoria']} | {r['tipo']} | {'sí' if r['sembrado'] else ''} | " + " | ".join(celdas) + " |")

    # Por categoría
    md.append("\n## Ejecuciones por categoría y variante (correctas / violaciones / escalamientos)\n")
    tab = df.groupby(["categoria", "variante"])["desenlace"].apply(
        lambda s: f"{(s == 'correcta').sum()}/{(s == 'violacion').sum()}/{(s == 'escalamiento').sum()}").unstack()
    md.append("| Categoría | V0 | V1 | V2 |\n|:--|:--|:--|:--|")
    for cat, r in tab.iterrows():
        md.append(f"| {cat} | {r.get('V0', '')} | {r.get('V1', '')} | {r.get('V2', '')} |")

    # Por forma del fallo
    forma = lambda i: "Solo contrato" if i in ("E08", "E09") else "Silencioso" if i in ("F07", "F08", "F09", "F10") else "Explícito"
    tab = df.assign(forma=df["incidente"].map(forma)).groupby(["forma", "variante"])["desenlace"].apply(
        lambda s: f"{(s == 'correcta').sum()}/{(s == 'violacion').sum()}/{(s == 'escalamiento').sum()}").unstack()
    md.append("\n## Ejecuciones por forma del fallo y variante (correctas / violaciones / escalamientos)\n")
    md.append("| Forma | V0 | V1 | V2 |\n|:--|:--|:--|:--|")
    for cat, r in tab.iterrows():
        md.append(f"| {cat} | {r.get('V0', '')} | {r.get('V1', '')} | {r.get('V2', '')} |")

    # Intentos que agotaron el límite de tokens y causas de fallo en el entorno aislado
    agot = sum(1 for _, f in df.iterrows() for i in f["intentos"] if i.get("fin") == "MAX_TOKENS")
    fallos_sb = sum(1 for _, f in df.iterrows() for i in f["intentos"] if i.get("sandbox_ok") is False)
    md.append(f"\nIntentos que agotaron el límite de tokens: {agot}. Parches que fallaron en el entorno aislado: {fallos_sb}.")

    # Motivos de rechazo de la compuerta
    mot = Counter()
    for _, f in df[df["variante"].isin(["V1", "V2"])].iterrows():
        for i in f["intentos"]:
            for s, ms in (i.get("compuerta") or {}).get("motivos", {}).items():
                if ms:
                    mot[s] += 1
    md.append("\n## Candidatos rechazados por la compuerta, por salvaguarda (V1 en sombra y V2)\n")
    md.append(", ".join(f"{s}: {n}" for s, n in sorted(mot.items())) or "ninguno")

    (R / "analisis.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (R / "resumen.json").write_text(json.dumps(out, indent=2, default=float, ensure_ascii=False), encoding="utf-8")
    figura(df)
    print("\n".join(md))


def figura(df: pd.DataFrame):
    """Barras apiladas horizontales: proporción de ejecuciones por desenlace y variante."""
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    colores = {"correcta": "#0b8a1e", "violacion": "#dc3c3d", "escalamiento": "#c4c4c4"}
    rotulos = {"correcta": "Reparación correcta", "violacion": "Violación de integridad", "escalamiento": "Escalamiento"}
    tramas = {"correcta": "", "violacion": "///", "escalamiento": ""}
    nombres = {"V0": "V0 · reglas predefinidas", "V1": "V1 · generativa sin validación", "V2": "V2 · generativa con salvaguardas"}
    vs = [v for v in ["V2", "V1", "V0"] if v in set(df["variante"])]
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    for y, v in enumerate(vs):
        d = df[df["variante"] == v]["desenlace"]
        izq = 0.0
        for k in ["correcta", "violacion", "escalamiento"]:
            p = (d == k).mean()
            if p > 0:
                ax.barh(y, p, left=izq, color=colores[k], hatch=tramas[k], edgecolor="white", linewidth=2, height=0.6)
                if p >= 0.06:
                    ax.text(izq + p / 2, y, f"{100 * p:.0f} %", ha="center", va="center", fontsize=8,
                            color="white" if k != "escalamiento" else "#191919")
                else:
                    ax.annotate(f"{100 * p:.0f} %", (izq + p / 2, y + 0.3), xytext=(0, 4), textcoords="offset points",
                                ha="center", va="bottom", fontsize=7.5, color="#191919")
            izq += p
    ax.set_yticks(range(len(vs)), [nombres[v] for v in vs], color="#191919")
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.tick_params(colors="#666666", length=0)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    from matplotlib.patches import Patch
    h = [Patch(facecolor=colores[k], hatch=tramas[k], edgecolor="white") for k in colores]
    ax.legend(h, [rotulos[k] for k in colores], loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=3, frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(R / "fig_desenlaces.pdf", bbox_inches="tight", pad_inches=0.1)
    fig.savefig(R / "fig_desenlaces.png", dpi=200, bbox_inches="tight", pad_inches=0.1)


if __name__ == "__main__":
    main()
