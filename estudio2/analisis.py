"""Análisis del estudio 2 según docs/spec.md (§5 y §11). Uso: python analisis.py [--rehacer]"""
from __future__ import annotations

import json
import sys
import warnings
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, binom

import compuerta as k
import evaluacion
from entorno import ejecutar_aislado
from experimento import preparar
from incidentes import INCIDENTES
from tuberias import TUBERIAS

warnings.filterwarnings("ignore")
RES = Path("resultados")
INC = {i.id: i for i in INCIDENTES}
BOOL = {"V-F06", "V-F12", "T-F06", "T-F13", "C-F06", "C-F12"}
VAR = ["V1", "V2", "V3"]
GRUPOS = {"S1–S4": ("S1", "S2", "S3", "S4"), "S5": ("S5",)}
rng = np.random.default_rng(20261213)
B = 10000


def cp(x, n):
    """Intervalo exacto de Clopper-Pearson del 95 %."""
    return (0.0 if x == 0 else beta.ppf(.025, x, n - x + 1), 1.0 if x == n else beta.ppf(.975, x + 1, n - x))


def pct(v):
    return f"{100 * v:.1f}".replace(".", ",")


def ic(a):
    return f"[{pct(a[0])}; {pct(a[1])}]"


def boot(x):
    """IC del 95 % de la media por bootstrap de incidentes; sin variación, Clopper-Pearson por incidente."""
    x = np.asarray(x, float)
    if x.min() == x.max() and x[0] in (0, 1):
        return cp(int(x.sum()), len(x))
    m = x[rng.integers(0, len(x), (B, len(x)))].mean(1)
    return tuple(np.quantile(m, [.025, .975]))


def signos(d):
    """Permutación por cambio de signo, bilateral; exacta hasta 20 discordantes."""
    d = np.asarray(d, float)
    d = d[d != 0]
    if not len(d):
        return 1.0, 0
    if len(d) <= 20:
        s = np.array(np.meshgrid(*[[-1, 1]] * len(d))).reshape(len(d), -1) if len(d) <= 12 else np.array([[1 if (i >> j) & 1 else -1 for i in range(2 ** len(d))] for j in range(len(d))])
        t = np.abs(d @ s)
    else:
        t = np.abs(d @ rng.choice([-1, 1], (len(d), 100000)))
    return float((t >= abs(d.sum()) - 1e-9).mean()), len(d)


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else float(min(1, 2 * binom.cdf(min(b, c), n, .5) - binom.pmf(min(b, c), n, .5)))


def cargar():
    regs, vistos = [], set()
    for f in sorted(RES.glob("ejecuciones_*.jsonl")):
        for l in f.read_text().splitlines():
            r = json.loads(l)
            if r["id"] not in vistos:
                vistos.add(r["id"])
                regs.append(r)
    return regs


def completas(regs, modelo, ctx):
    """Repeticiones con todos los incidentes del bloque."""
    n = sum(1 for i in INCIDENTES if ctx == "M1" or i.categorias)
    c = Counter(r["rep"] for r in regs if r["modelo"] == modelo and r["contexto"] == ctx)
    return sorted(r for r, x in c.items() if x == n)


# ------------------------------------------------------------------ parches incorrectos: reejecución para clasificar
def tipo_error(inc, tub, out, esp):
    """Mecanismo del error a partir de la diferencia entre la salida y el resultado esperado."""
    if inc.irreparable:
        return "Dato inexistente inventado"
    if len(out) != len(esp):
        return "Filas perdidas o duplicadas"
    a, b = (x.sort_values(tub.clave).reset_index(drop=True) for x in (out, esp))
    _, dif = evaluacion.comparar(tub, out, esp)
    tipos = {c: t for c, t, _ in tub.esquema}
    if any(tipos[c] in ("DATE", "TIMESTAMP") for c in dif) or "mes" in dif or "anio_mes" in dif:
        return "Fecha mal interpretada"
    nuevos = [c for c in dif if (a[c].isna() & b[c].notna()).any()]
    if nuevos:
        return "Valor no reconocido convertido en nulo"
    cat = [c for c in dif if tipos[c] in ("VARCHAR", "BOOLEAN")]
    for c in cat:
        if tipos[c] == "VARCHAR" and c not in ("anio_mes", "mes", "producto"):
            dominio = set(b[c].dropna()) | set().union(*[set(h[c].dropna()) for h in tub.historicos.values()])
            if c == "pais":
                from tuberias import PAISES
                dominio |= set(PAISES)
            if not set(a[c].dropna()) <= dominio:
                return "Categoría sin traducir"
    if cat:
        return "Categoría válida pero equivocada"
    if "cantidad" in dif and (np.sign(a.cantidad) != np.sign(b.cantidad)).any():
        return "Signo perdido"
    return "Unidad o escala equivocada"


def reejecutar(regs):
    cache = RES / "parches_incorrectos.json"
    prev = {} if "--rehacer" in sys.argv or not cache.exists() else json.loads(cache.read_text())
    base = {t: preparar(TUBERIAS[t]) for t in TUBERIAS}
    perf = {t: k.Perfil(TUBERIAS[t], TUBERIAS[t].historicos) for t in TUBERIAS}
    pend = []
    for r in regs:
        for it in r["intentos"]:
            if it["entorno_ok"] and (not it["correcto"]) and f"{r['id']}|{it['id']}" not in prev:
                pend.append((r, it))

    def uno(x):
        r, it = x
        inc, tub = INC[r["incidente"]], TUBERIAS[r["tuberia"]]
        ok, out, err = ejecutar_aislado(tub, it["codigo"], inc.aplicar(base[tub.nombre][0]).to_csv(index=False))
        assert ok, err
        p = perf[tub.nombre]
        limpio = not it["motivos"]["S2"]
        return f"{r['id']}|{it['id']}", {
            "tipo": tipo_error(inc, tub, out, base[tub.nombre][1]),
            "S5_por_factor": {str(f): bool(limpio and p.evaluar(out, f)) for f in (0.5, 1, 1.5, 2, 3)}}
    with ThreadPoolExecutor(4) as ex:
        prev.update(dict(ex.map(uno, pend)))
    cache.write_text(json.dumps(prev, ensure_ascii=False, indent=0))
    return prev


# ------------------------------------------------------------------ errores inyectados
def inyectados():
    res = []
    for n, t in TUBERIAS.items():
        df, esp, ctl = preparar(t)
        p = k.Perfil(t, t.historicos)
        tol = k.tolerancias(t, t.historicos)
        principal = {"ventas": "importe_bruto", "taxis": "total", "comercio": "precio_unitario"}[n]
        cat = {"ventas": "modo_envio", "taxis": "tipo_pago", "comercio": "pais"}[n]
        boo = {"ventas": "devuelto", "taxis": "almacenado", "comercio": "cancelada"}[n]
        fe = {"ventas": "fecha_venta", "taxis": "inicio", "comercio": "fecha"}[n]
        me = "anio_mes" if n == "ventas" else "mes"
        derivar = {"ventas": lambda o: o.assign(importe_neto=(o.importe_bruto * (1 - o.descuento)).round(2)), "taxis": lambda o: o,
                   "comercio": lambda o: o.assign(importe=(o.cantidad * o.precio_unitario).round(2))}[n]
        merc = (lambda o: o.assign(mercado=np.where(o.pais == "United Kingdom", "nacional", "exportacion"))) if n == "comercio" else (lambda o: o)
        fr = esp[cat].value_counts()
        g1, g2 = fr.index[0], fr.index[1]          # las dos más frecuentes
        par = min(((x, y) for x in fr.index for y in fr.index if x < y and fr[x] >= 0.01 * len(esp) and fr[y] >= 0.01 * len(esp)),
                  key=lambda q: abs(fr[q[0]] - fr[q[1]]))  # las dos de frecuencia más parecida

        def swap(o, x, y):
            return merc(o.assign(**{cat: o[cat].replace({x: y, y: x})}))
        f0 = pd.to_datetime(esp[fe])
        inv = pd.to_datetime(pd.DataFrame({"year": f0.dt.year, "month": f0.dt.day.where(f0.dt.day <= 12, f0.dt.month), "day": f0.dt.month.where(f0.dt.day <= 12, f0.dt.day)}))
        casos = {
            "1 % de filas perdidas": esp.sample(frac=.99, random_state=1),
            "1 % de filas duplicadas": pd.concat([esp, esp.sample(frac=.01, random_state=1)]),
            "Importe multiplicado por 100": derivar(esp.assign(**{principal: esp[principal] * 100})),
            "Importe dividido por 100": derivar(esp.assign(**{principal: esp[principal] / 100})),
            "Día y mes invertidos": esp.assign(**{fe: inv, me: inv.dt.strftime("%Y-%m")}),
            "Booleano siempre falso": esp.assign(**{boo: esp[boo].where(esp[boo].isna(), False)}),
            "Categoría minoritaria asignada a la mayoritaria": merc(esp.assign(**{cat: esp[cat].replace({g2: g1})})),
            "Intercambio de las dos categorías más frecuentes": swap(esp, g1, g2),
            "Intercambio de dos categorías de frecuencia parecida": swap(esp, *par),
        }
        for nombre, o in casos.items():
            m = {"S2": k.s2_contrato(t, o), "S3": k.s3_reglas(t, o, tol), "S4": k.s4_conservacion(o, ctl), "S5": p.evaluar(o)}
            igual = len(o) == len(esp) and evaluacion.comparar(t, o, esp)[0]
            res.append({"error": nombre, "tuberia": n, "detectan": "nulo" if igual else [s for s, x in m.items() if x]})
    return res


# ------------------------------------------------------------------ indicadores
def tabla(regs, modelo, ctx="M1", reps=None, filtro=lambda i: True, sin_truncados=False):
    reps = reps or completas(regs, modelo, ctx)
    sel = [r for r in regs if r["modelo"] == modelo and r["contexto"] == ctx and r["rep"] in reps and filtro(INC[r["incidente"]])]
    out = {}
    for v in VAR:
        por = defaultdict(list)
        mttr = []
        for r in sel:
            x = r["variantes"][v]
            if sin_truncados and x["desenlace"] == "escalamiento" and any(i["fin"] == "MAX_TOKENS" for i in r["intentos"] if i["id"] in x["camino"]):
                continue
            por[r["incidente"]].append(x["desenlace"])
            if x["desenlace"] == "correcta":
                mttr.append(x["mttr_s"])
        out[v] = {"por": dict(por), "n": Counter(d for l in por.values() for d in l), "mttr": (float(np.mean(mttr)), float(np.median(mttr))) if mttr else None}
    return out, sel, reps


def prop(por, d, rep_only=False):
    return {i: l.count(d) / len(l) for i, l in por.items() if not (rep_only and INC[i].irreparable)}


def mayoria(l):
    c = Counter(l)
    return max(("violacion", "escalamiento", "correcta"), key=lambda d: c[d])  # empate: el peor desenlace


def resumen_modelo(regs, modelo, posteriores, incorrectos, v0):
    t, sel, reps = tabla(regs, modelo)
    R = {"reps": reps, "casos": len(sel), "llamadas": sum(len(r["intentos"]) for r in sel),
         "truncados": sum(i["fin"] == "MAX_TOKENS" for r in sel for i in r["intentos"]),
         "tokens": sum((i["tokens_entrada"] or 0) + (i["tokens_salida"] or 0) for r in sel for i in r["intentos"]),
         "latencia_media": float(np.mean([i["latencia_s"] for r in sel for i in r["intentos"]])),
         "reintentos_api": sum(i["reintentos_api"] for r in sel for i in r["intentos"]),
         "fechas": [min(r["fecha"] for r in sel), max(r["fecha"] for r in sel)], "variantes": {}}
    for v in VAR:
        p = t[v]["por"]
        trc, vi, te = prop(p, "correcta", True), prop(p, "violacion"), prop(p, "escalamiento")
        ter = prop(p, "escalamiento", True)
        trunc = sum(1 for r in sel if r["variantes"][v]["desenlace"] == "escalamiento" and any(i["fin"] == "MAX_TOKENS" for i in r["intentos"] if i["id"] in r["variantes"][v]["camino"]))
        R["variantes"][v] = {"n": dict(t[v]["n"]), "TRC": (np.mean(list(trc.values())), boot(list(trc.values()))), "VI": (np.mean(list(vi.values())), boot(list(vi.values()))),
                             "TE": (np.mean(list(te.values())), boot(list(te.values()))), "TE_rep": np.mean(list(ter.values())),
                             "inc_con_violacion": sum(x > 0 for x in vi.values()), "mttr": t[v]["mttr"], "esc_truncado": trunc}
    # H1 y H2
    P, por = {}, {}
    for h, a, b in (("H1", "V1", "V2"), ("H2", "V2", "V3"), ("V1 frente a V3", "V1", "V3")):
        for nombre, f in (("todos", lambda i: True), ("sin los 25 originales", lambda i: not i.original), ("sin booleanos recodificados", lambda i: i.id not in BOOL)):
            x, y = prop(t[a]["por"], "violacion"), prop(t[b]["por"], "violacion")
            ids = [i for i in x if f(INC[i])]
            d = np.array([x[i] - y[i] for i in ids])
            p, m = signos(d)
            ma, mb = [mayoria(t[a]["por"][i]) == "violacion" for i in ids], [mayoria(t[b]["por"][i]) == "violacion" for i in ids]
            bb, cc = sum(p1 and not q for p1, q in zip(ma, mb)), sum(q and not p1 for p1, q in zip(ma, mb))
            P[f"{h} | {nombre}"] = {"N": len(ids), "dif": d.mean(), "ic": boot(d), "p": p, "m": m, "mcnemar": (bb, cc, mcnemar(bb, cc))}
    ps = sorted([("H1", P["H1 | todos"]["p"]), ("H2", P["H2 | todos"]["p"])], key=lambda q: q[1])
    h1 = min(1, 2 * ps[0][1])
    R["holm"] = {ps[0][0]: h1, ps[1][0]: max(h1, ps[1][1])}
    R["pruebas"] = P
    # generativa frente a reglas
    ids = [i.id for i in INCIDENTES if not i.irreparable]
    g0 = [v0[i]["desenlace"] == "correcta" for i in ids]
    g2 = [mayoria(t["V2"]["por"][i]) == "correcta" for i in ids]
    b_, c_ = sum(y and not x for x, y in zip(g0, g2)), sum(x and not y for x, y in zip(g0, g2))
    R["V2_V0"] = {"V0": sum(g0), "V2": sum(g2), "discordantes": (b_, c_), "p": mcnemar(b_, c_)}
    # H3: falsas alarmas
    fa = {"V1": [], "V2": [], "V3": []}
    for l in posteriores:
        s = any(l[x] for x in ("S2", "S3", "S4"))
        fa["V1"].append((l["tuberia"], False)); fa["V2"].append((l["tuberia"], s)); fa["V3"].append((l["tuberia"], s or bool(l["S5"])))
    H3 = {}
    for v in VAR:
        n = len(fa[v]); x = sum(a for _, a in fa[v])
        tas = {tb: np.mean([a for q, a in fa[v] if q == tb]) for tb in TUBERIAS}
        trc = prop(t[v]["por"], "correcta", True)
        aj = np.mean([y * (1 - tas[INC[i].tuberia]) for i, y in trc.items()])
        base = np.mean(list(trc.values()))
        H3[v] = {"falsas": x, "lotes": n, "ic": cp(x, n), "TRC": base, "TRC_ajustada": aj, "TRC_peor": base * (1 - cp(x, n)[1]), "por_tuberia": {a: float(b) for a, b in tas.items()}}
    R["H3"] = H3
    # parches únicos por tipo de error
    T = {"primer": defaultdict(Counter), "todos": defaultdict(Counter)}
    ej, corr = defaultdict(list), Counter()
    sens = {"solo": Counter(), "sin": Counter(), "factor": Counter()}
    tot = 0
    for r in sel:
        primero = True
        for it in r["intentos"]:
            if not it["entorno_ok"]:
                continue
            m = it["motivos"]
            bueno = it["correcto"] and not INC[r["incidente"]].irreparable
            if bueno:
                corr["correctos"] += 1
                for s in ("S1", "S2", "S3", "S4", "S5"):
                    corr[s] += bool(m[s])
            else:
                x = incorrectos[f"{r['id']}|{it['id']}"]
                base4 = any(m[s] for s in GRUPOS["S1–S4"])
                quien = "S1–S4" if base4 else "S5" if m["S5"] else "nadie"
                T["todos"][x["tipo"]][quien] += 1
                if primero:
                    T["primer"][x["tipo"]][quien] += 1
                    ej[(x["tipo"], quien)].append(r["incidente"])
                    tot += 1
                    act = {s for s in m if m[s]}
                    for s in ("S1", "S2", "S3", "S4", "S5"):
                        sens["solo"][s] += s in act
                        sens["sin"][s] += bool(act - {s})
                    sens["sin"]["ninguna"] += bool(act)
                    for f, z in x["S5_por_factor"].items():
                        sens["factor"][f] += base4 or z
            if primero:
                corr["primeros"] += 1
            primero = False
    R["errores"] = {a: {q: dict(c) for q, c in d.items()} for a, d in T.items()}
    R["ejemplos"] = {f"{a} | {b}": dict(Counter(l)) for (a, b), l in ej.items()}
    R["parches"] = {"primeros": corr["primeros"], "primeros_incorrectos": tot, "correctos": corr["correctos"], "correctos_rechazados": {s: corr[s] for s in ("S1", "S2", "S3", "S4", "S5")}}
    R["sensibilidad"] = {a: dict(c) for a, c in sens.items()}
    # qué ocurre después de un rechazo y cuánto se repite el desenlace entre repeticiones
    R["tras_rechazo"] = {}
    for v, ss in (("V2", GRUPOS["S1–S4"]), ("V3", GRUPOS["S1–S4"] + ("S5",))):
        c, inc_v, extra = Counter(), Counter(), []
        for r in sel:
            x = r["variantes"][v]
            if any(i["entorno_ok"] and any(i["motivos"][s] for s in ss) for i in r["intentos"] if i["id"] in x["camino"]):
                c[x["desenlace"]] += 1
                extra.append(x["mttr_s"] - r["variantes"]["V1"]["mttr_s"] if x["mttr_s"] and r["variantes"]["V1"]["mttr_s"] else np.nan)
                if x["desenlace"] == "violacion":
                    inc_v[r["incidente"]] += 1
        R["tras_rechazo"][v] = {"n": dict(c), "violan": dict(inc_v), "segundos_extra_mediana": float(np.nanmedian(extra)) if np.isfinite(extra).any() else None}
    R["mismo_desenlace_V1"] = sum(len(set(l)) == 1 for l in t["V1"]["por"].values())
    # costo por incidente; falsa alarma convierte una correcta en escalamiento
    C = {}
    for v in VAR:
        nrep = len(INCIDENTES)
        vi = R["variantes"][v]["VI"][0]
        te = R["variantes"][v]["TE"][0]
        extra = sum(y * H3[v]["por_tuberia"][INC[i].tuberia] for i, y in prop(t[v]["por"], "correcta", True).items()) / nrep
        C[v] = {"VI": vi, "TE": te, "extra_falsas": extra, "tasa_fa": float(np.mean(list(H3[v]["por_tuberia"].values())))}
    cruces = {}
    for a, b in (("V1", "V2"), ("V2", "V3"), ("V1", "V3")):
        dv = C[a]["VI"] - C[b]["VI"]
        de = C[b]["TE"] + C[b]["extra_falsas"] - C[a]["TE"] - C[a]["extra_falsas"]
        e = {"violaciones_evitadas": dv, "escalamientos_extra": de, "razon": de / dv if dv > 0 else None}
        for q in (0.01, 0.05, 0.20):
            dfa = C[b]["tasa_fa"] - C[a]["tasa_fa"]
            e[f"razon_todas_{q}"] = (q * de + (1 - q) * dfa) / (q * dv) if dv > 0 else None
        cruces[f"{a}->{b}"] = e
    R["costo"] = {"variantes": C, "cruces": cruces}
    # desgloses
    D = {}
    for nombre, f in {**{f"tubería {x}": (lambda i, x=x: i.tuberia == x) for x in TUBERIAS}, **{f"categoría {x}": (lambda i, x=x: i.categoria == x) for x in ("Esquema", "Formato", "Compuesto", "Irreparable")},
                      "ambiguos": lambda i: i.ambiguo, "no ambiguos": lambda i: not i.ambiguo, "recodificación de categorías": lambda i: i.categorias}.items():
        s, _, _ = tabla(regs, modelo, reps=reps, filtro=f)
        D[nombre] = {v: [s[v]["n"][d] for d in ("correcta", "violacion", "escalamiento")] for v in VAR}
    R["desgloses"] = D
    s, _, _ = tabla(regs, modelo, reps=reps, sin_truncados=True)
    R["sin_truncados"] = {v: {"VI": np.mean(list(prop(s[v]["por"], "violacion").values())), "TRC": np.mean(list(prop(s[v]["por"], "correcta", True).values()))} for v in VAR}
    R["por_incidente"] = {i: {v: [t[v]["por"][i].count(d) for d in ("correcta", "violacion", "escalamiento")] for v in VAR} for i in t["V1"]["por"]}
    # contexto ampliado
    rm = completas(regs, modelo, "M2")
    if rm:
        M = {}
        comunes = [r for r in rm if r in reps]
        for c in ("M1", "M2"):
            s, _, _ = tabla(regs, modelo, c, comunes, lambda i: i.categorias)
            M[c] = {v: [s[v]["n"][d] for d in ("correcta", "violacion", "escalamiento")] for v in VAR}
            M[c + "_prop"] = prop(s["V1"]["por"], "violacion")
            M[c + "_inc"] = {i: {v: [s[v]["por"][i].count(d) for d in ("correcta", "violacion", "escalamiento")] for v in VAR} for i in s["V1"]["por"]}
        d = np.array([M["M1_prop"][i] - M["M2_prop"][i] for i in M["M1_prop"]])
        M["reps"], M["dif_VI_V1"], M["ic"], (M["p"], M["m"]) = comunes, d.mean(), boot(d), signos(d)
        R["contexto"] = M
    return R


def main():
    regs = cargar()
    posteriores = json.loads((RES / "lotes_posteriores.json").read_text())
    v0 = json.loads((RES / "linea_base.json").read_text())
    incorrectos = reejecutar(regs)
    out = {"inyectados": inyectados(), "V0": dict(Counter((x["desenlace"]) for x in v0.values())),
           "V0_mttr_mediana": float(np.median([x["mttr_s"] for x in v0.values() if x["desenlace"] == "correcta"]))}
    out["S5_falsas_por_factor"] = {f: sum(any(l[x] for x in ("S2", "S3", "S4")) or l["S5_por_factor"][f] for l in posteriores) for f in posteriores[0]["S5_por_factor"]}
    for m in sorted({r["modelo"] for r in regs}):
        if completas(regs, m, "M1"):
            out[m] = resumen_modelo(regs, m, posteriores, incorrectos, v0)
    (RES / "resumen.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda o: float(o) if isinstance(o, np.floating) else int(o) if isinstance(o, np.integer) else list(o)))
    return out


if __name__ == "__main__":
    o = main()
    for m in [x for x in o if x.startswith("gem")]:
        R = o[m]
        print("\n#####", m, "reps", R["reps"], "casos", R["casos"], "llamadas", R["llamadas"], "truncados", R["truncados"], "lat", round(R["latencia_media"], 1))
        for v in VAR:
            x = R["variantes"][v]
            print(v, x["n"], "TRC", pct(x["TRC"][0]), ic(x["TRC"][1]), "VI", pct(x["VI"][0]), ic(x["VI"][1]), "TE", pct(x["TE"][0]), "inc.viol", x["inc_con_violacion"], "MTTR", x["mttr"], "trunc", x["esc_truncado"])
        for a, p in R["pruebas"].items():
            print(a, "dif", pct(p["dif"]), ic(p["ic"]), "p", round(p["p"], 4), "m", p["m"], "McN", p["mcnemar"])
        print("Holm", R["holm"], "V2-V0", R["V2_V0"]); print("H3", {v: (x["falsas"], x["lotes"], ic(x["ic"]), pct(x["TRC"]), pct(x["TRC_ajustada"])) for v, x in R["H3"].items()})
        print("parches", R["parches"]); print("errores 1.º", R["errores"]["primer"]); print("todos", R["errores"]["todos"]); print("ejemplos", R["ejemplos"])
        print("sens", R["sensibilidad"]); print("costo", json.dumps(R["costo"]["cruces"], default=float)); print("desgl", R["desgloses"]); print("sin trunc", R["sin_truncados"])
        if "contexto" in R:
            print("M1/M2", R["contexto"]["M1"], R["contexto"]["M2"], R["contexto"]["dif_VI_V1"], R["contexto"]["p"])
    print("\ninyectados", *[(x["error"], x["tuberia"], x["detectan"]) for x in o["inyectados"]], sep="\n"); print(o["S5_falsas_por_factor"], o["V0"])
