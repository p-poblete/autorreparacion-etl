# Autorreparación de tuberías ETL con LLM y salvaguardas deterministas

Código, datos y registros de la tesis «Autorreparación de tuberías de datos en procesos ETL basada en modelos de lenguaje, control agéntico y salvaguardas deterministas» (Universidad La Salle Arequipa, 2026).

Pregunta: ¿cuándo mejoran la fiabilidad las salvaguardas que revisan un parche generado por un LLM, y cuándo no?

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

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cd estudio2
../.venv/bin/python validar.py            # incidentes detectados y evaluador comprobado
../.venv/bin/python prueba_variantes.py   # separación de variantes con respuestas simuladas
../.venv/bin/python linea_base.py
../.venv/bin/python lotes_posteriores.py
../.venv/bin/python analisis.py --rehacer
../.venv/bin/python consecuencias.py
```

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
