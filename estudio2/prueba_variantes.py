"""Comprueba, con respuestas simuladas y sin consultar al modelo, que V1, V2 y V3 se separan como deben."""
import warnings

import experimento as x

agente = x.agente

warnings.filterwarnings("ignore")
por = {i.id: i for i in x.INCIDENTES}


def probar(iid, parches, esperado, contexto="M1"):
    """`parches`: función prompt -> código o None (respuesta truncada)."""
    prompts = []

    def falso(prompt):
        prompts.append(prompt)
        c = parches(prompt)
        return {"texto": f"```python\n{c}```" if c else "", "fin": "STOP" if c else "MAX_TOKENS", "latencia_s": 1.0, "espera_s": 0,
                "reintentos_api": 0, "tokens_entrada": 1, "tokens_salida": 1}
    agente.llamar = falso
    inc = por[iid]
    r = x.caso(inc, 1, contexto, "simulado", {inc.tuberia: x.preparar(x.TUBERIAS[inc.tuberia])})
    real = [r["variantes"][v]["desenlace"] for v in ("V1", "V2", "V3")]
    print(iid, contexto, real, "llamadas", len(prompts))
    assert real == esperado, r["variantes"]
    return prompts, r


O = x.TUBERIAS["ventas"].transformacion
F06_MAL = O.replace('.map({"true": True, "false": False})', '.isin(["Y"])')
F06_BIEN = O.replace('.map({"true": True, "false": False})', '.map({"S": True, "N": False})')
# S5 rechaza y la retroalimentación permite corregir: solo V3 acierta
p, r = probar("V-F06", lambda q: F06_BIEN if "S5:" in q else F06_MAL, ["violacion", "violacion", "correcta"])
assert len(p) == 2 and r["variantes"]["V3"]["mttr_s"] > 2
# S5 rechaza siempre: V3 escala tras tres intentos
probar("V-F06", lambda q: F06_MAL, ["violacion", "violacion", "escalamiento"])
# S3 rechaza: V2 y V3 siguen el mismo camino
p, r = probar("V-F07", lambda q: O, ["violacion", "escalamiento", "escalamiento"])
assert r["variantes"]["V2"]["camino"] == r["variantes"]["V3"]["camino"]
# Respuestas truncadas: consumen intento y las tres variantes las comparten
p, _ = probar("V-E08", lambda q: None, ["escalamiento"] * 3)
assert len(p) == 3
# M2 muestra todos los valores distintos
p, _ = probar("V-F06", lambda q: F06_BIEN, ["correcta"] * 3, "M2")
assert "'S'" in p[0] and ",S," in p[0]
print("OK")
