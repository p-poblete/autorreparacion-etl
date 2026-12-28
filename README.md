# Autorreparación de tuberías ETL con LLM y salvaguardas deterministas

Código, datos y registros de la tesis «Autorreparación de tuberías de datos en procesos ETL basada en modelos de lenguaje, control agéntico y salvaguardas deterministas» (Universidad La Salle Arequipa, 2026), para quien quiera revisar o repetir sus experimentos sobre cuándo un parche generado por un LLM puede desplegarse en un ETL.

Pregunta: ¿cuándo mejoran la fiabilidad las salvaguardas que revisan un parche generado por un LLM, y cuándo no?

## Resultados

Estudio principal, contexto M1, 90 incidentes. V1 despliega sin salvaguardas, V2 aplica S1–S4 y V3 añade S5. Cifras de [`estudio2/resultados/resumen.json`](estudio2/resultados/resumen.json), redondeadas a un decimal (TRC: resolución correcta, sobre incidentes reparables; VI: violación; TE: escalamiento):

| Modelo (repeticiones) | Variante | TRC | VI | TE |
|:--|:--|--:|--:|--:|
| gemini-3.1-flash-lite (5) | V1 | 78,3 % | 15,8 % | 13,8 % |
| | V2 | 80,7 % | 4,9 % | 22,4 % |
| | V3 | 81,7 % | 1,1 % | 25,3 % |
| gemma-4-26b-a4b-it (4) | V1 | 64,8 % | 8,6 % | 33,1 % |
| | V2 | 64,8 % | 1,9 % | 39,7 % |
| | V3 | 64,8 % | 0,0 % | 41,7 % |

Del mismo archivo:

- Reglas predefinidas (V0): 22 incidentes resueltos correctamente. V2, por desenlace mayoritario: 65 con Flash-Lite y 53 con Gemma.
- Falsas alarmas sobre 22 lotes posteriores correctos: V1 0, V2 1 y V3 2.
- p con corrección de Holm: H1 (V1 frente a V2) 0,0005 con Flash-Lite y 0,016 con Gemma; H2 (V2 frente a V3) 0,016 y 0,25.

El estudio exploratorio (25 incidentes) está en [`resultados/analisis.md`](resultados/analisis.md); sus variantes no son las del estudio principal. Allí, V0, V1 y V2 tienen TRC de 40,9 %, 81,8 % y 86,4 %, y VI de 0,0 %, 4,0 % y 0,0 %.

## Tecnologías

Python, DuckDB, pandas, NumPy, SciPy y Matplotlib ([`requirements.txt`](requirements.txt)). Modelos consultados mediante la API de Gemini.

## Estudios

- **Raíz**: estudio exploratorio (2 de diciembre de 2026). 25 incidentes, 3 variantes, 175 ejecuciones.
- **`estudio2/`**: estudio principal. 90 incidentes, 3 tuberías (TPC-H, taxis de Nueva York y Online Retail), 4 variantes y 2 modelos.

## Estudio principal

| Archivo | Contenido |
|:--|:--|
| `tuberias.py` | Contratos, transformaciones, esquemas y reglas S3 de las tres tuberías |
| `incidentes.py` | Los 90 incidentes y los 6 del piloto |
| `compuerta.py` | Salvaguardas S1–S5 |
| `entorno.py`, `evaluacion.py` | Entorno aislado y evaluador independiente |
| `experimento.py` | Instrucciones del agente y ejecución pareada de V1, V2 y V3 |
| `linea_base.py` | V0, reglas predefinidas |
| `lotes_posteriores.py` | Falsas alarmas sobre 22 lotes correctos |
| `analisis.py`, `consecuencias.py`, `figuras.py` | Indicadores, pruebas, sensibilidad, costo y figuras |
| `resultados/` | Registro completo: instrucciones, respuestas, parches y decisión de cada salvaguarda |

### Repetir el análisis (sin consultar al modelo)

Probado con Python 3.12 en Linux. Desde la raíz del repositorio:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd estudio2
../.venv/bin/python validar.py            # incidentes detectados y evaluador comprobado
../.venv/bin/python prueba_variantes.py   # separación de variantes con respuestas simuladas
../.venv/bin/python linea_base.py
../.venv/bin/python lotes_posteriores.py
../.venv/bin/python analisis.py --rehacer
../.venv/bin/python consecuencias.py
```

Los scripts reescriben archivos de `estudio2/resultados/`, incluidos tiempos de ejecución que cambian en cada máquina. Desde `estudio2/`, `git restore resultados` recupera los registrados.

### Pruebas

`validar.py` y `prueba_variantes.py` se ejecutan además en [GitHub Actions](.github/workflows/pruebas.yml).

### Repetir la ejecución

Requiere `GEMINI_API_KEY`. Las respuestas pueden variar: la API no garantiza una versión fija del modelo.

```bash
CORTE="2099-01-01" ./lanzar.sh
```

Los lotes están en `estudio2/datos/`. Para regenerarlos, descarga los archivos originales y ejecuta `datos.py CARPETA`.

## Repeticiones

Se analizan solo las repeticiones completas al cierre, el 14 de diciembre de 2026 a las 10:00: 5 con Flash-Lite y 4 con Gemma. La quinta de Gemma quedó en 79 de 90 incidentes; sus registros se conservan y `analisis.py` los omite.

## Datos

- TPC-H, generado con DuckDB.
- [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), Yellow Taxi, 2024. Muestras de 2000 viajes por mes.
- [Online Retail](https://doi.org/10.24432/C5BW33), D. Chen, UCI Machine Learning Repository, CC BY 4.0. Muestras de 2000 líneas por mes.

Las rutas locales de los registros se sustituyeron por `<proyecto>`, por lo que las huellas de `manifiesto.sha256` corresponden al código y los datos, no a los registros.

## Estructura

| Ruta | Contenido |
|:--|:--|
| raíz (`*.py`) | Código del estudio exploratorio; `estudio2/` reutiliza `agente.py` |
| `datos/`, `resultados/` | Lote y resultados del estudio exploratorio |
| `estudio2/` | Código del estudio principal |
| `estudio2/datos/`, `estudio2/resultados/` | Lotes y registros del estudio principal |

## Autoría, cita y licencia

Piero Fabricio Poblete Andía. Para citar este repositorio usa [`CITATION.cff`](CITATION.cff).

El código se distribuye con licencia [MIT](LICENSE). La licencia no cubre los datos, que conservan las condiciones de su origen: Online Retail (CC BY 4.0), NYC TLC Trip Record Data y TPC-H.
