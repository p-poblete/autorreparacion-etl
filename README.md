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

Se analizan solo las repeticiones completas al cierre, el 14 de diciembre de 2026 a las 10:00: 5 con Flash-Lite y 4 con Gemma.

## Cómo está hecho

Python, DuckDB, pandas, NumPy, SciPy y Matplotlib; los modelos se consultan mediante la API de Gemini, que no garantiza una versión fija, así que repetir la ejecución puede dar respuestas distintas. El estudio exploratorio (raíz, 2 de diciembre de 2026) usa 25 incidentes, 3 variantes y 175 ejecuciones; el principal (`estudio2/`), 90 incidentes, 3 tuberías, 4 variantes y 2 modelos.

## Probarlo en local

Repite el análisis sin consultar al modelo. Probado con Python 3.12 en Linux.

```bash
git clone https://github.com/p-poblete/autorreparacion-etl.git
cd autorreparacion-etl
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd estudio2
../.venv/bin/python validar.py            # incidentes detectados y evaluador comprobado
../.venv/bin/python prueba_variantes.py   # separación de variantes con respuestas simuladas
../.venv/bin/python linea_base.py
../.venv/bin/python lotes_posteriores.py
../.venv/bin/python analisis.py --rehacer
../.venv/bin/python consecuencias.py
```

Los scripts reescriben archivos de `estudio2/resultados/`; desde `estudio2/`, `git restore resultados` recupera los registrados.

Más detalle: [archivos, pruebas y repetición de la ejecución](docs/OPERACION.md).

## Datos

- TPC-H, generado con DuckDB.
- [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), Yellow Taxi, 2024. Muestras de 2000 viajes por mes.
- [Online Retail](https://doi.org/10.24432/C5BW33), D. Chen, UCI Machine Learning Repository, CC BY 4.0. Muestras de 2000 líneas por mes.

## Autoría, cita y licencia

Piero Fabricio Poblete Andía. Para citar este repositorio usa [`CITATION.cff`](CITATION.cff).

El código se distribuye con licencia [MIT](LICENSE). La licencia no cubre los datos, que conservan las condiciones de su origen: Online Retail (CC BY 4.0), NYC TLC Trip Record Data y TPC-H.
