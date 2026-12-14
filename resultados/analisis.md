# Análisis

Incidentes: 25 (22 reparables). Ejecuciones: 175.

## Indicadores por variante

| Variante | Ejecuciones | Correctas (ejec.) | Violaciones (ejec.) | Escalamientos (ejec.) | TRC (incid.) | VI (incid.) | Escalamiento (incid.) | TAO | SEN | TFR | MTTR medio (s) | MTTR mediana (s) |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| V0 | 25 | 9 | 0 | 16 | 40,9 % [23,3; 61,3] | 0,0 % [0,0; 13,3] | 64,0 % [44,5; 79,8] | — (0/0) | — (0/0) | — (0/0) | 1,5 | 1,4 |
| V1 | 75 | 55 | 3 | 17 | 81,8 % [61,5; 92,7] | 4,0 % [0,7; 19,5] | 24,0 % [11,5; 43,4] | 5,2 % (3/58) | 66,7 % (2/3) | 0,0 % (0/55) | 108,6 | 76,6 |
| V2 | 75 | 55 | 1 | 19 | 86,4 % [66,7; 95,3] | 0,0 % [0,0; 13,3] | 24,0 % [11,5; 43,4] | 6,8 % (4/59) | 75,0 % (3/4) | 0,0 % (0/55) | 98,7 | 85,3 |

IC del 95 %: Wilson para tasas por incidente; bootstrap por incidente (5000 réplicas) para TAO, SEN y TFR, que se calculan sobre el primer candidato de cada ejecución que supera el entorno aislado (en V0 no hay candidatos del LLM).

- V0: IC TAO —, SEN —, TFR —; llamadas 0, tokens 0.
- V1: IC TAO [0,0; 13,6], SEN [0,0; 100,0], TFR [0,0; 0,0]; llamadas 97, tokens 430181.
- V2: IC TAO [0,0; 18,5], SEN [0,0; 100,0], TFR [0,0; 0,0]; llamadas 98, tokens 389328.

## Pruebas (unidad: incidente; desenlace mayoritario de las repeticiones)

| Hipótesis | Comparación | Discordantes (a, b) | Tamaño del efecto | p | p Holm |
|:--|:--|:--:|:--|--:|--:|
| H1 | Violación V1 frente a V2 (N = 25) | (1, 0) | dif. de proporciones 4,0 % | 0.5000 | 1.0000 |
| H1 (reparables) | Violación V1 frente a V2 (Nr = 22) | (1, 0) | 4,5 % | 0.5000 | — |
| H2 | Resolución correcta V1 frente a V2 (Nr = 22) | (0, 1) | -4,5 % | 0.5000 | 1.0000 |
| H3 | MTTR V2 − V1 en incidentes resueltos por ambas (n = 18) | — | mediana 3.7 s | 1.0000 | 1.0000 |
| [6] | Resolución correcta V2 frente a V0 (reglas) | (12, 2) | 45,5 % | 0.0074 | — |
| [6] | Resolución correcta V1 frente a V0 (reglas) | (11, 2) | 40,9 % | 0.0129 | — |

## Desenlace por incidente (mayoritario; entre paréntesis, correctas/violaciones/escalamientos de las repeticiones)

| Incidente | Categoría | Tipo | Sembrado | V0 | V1 | V2 |
|:--|:--|:--|:--:|:--|:--|:--|
| C01 | Compuesto | Renombrado y fecha | sí | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| C02 | Compuesto | Renombrado y número | sí | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| E01 | Esquema | Renombrado |  | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| E02 | Esquema | Renombrado |  | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| E03 | Esquema | Renombrado |  | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| E04 | Esquema | Cambio de tipo |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| E05 | Esquema | Cambio de tipo |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| E06 | Esquema | División |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| E07 | Esquema | Fusión |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| E08 | Esquema | Columna añadida |  | correcta (1/0/0) | escalamiento (1/0/2) | escalamiento (0/0/3) |
| E09 | Esquema | Reordenación |  | correcta (1/0/0) | escalamiento (0/0/3) | escalamiento (0/0/3) |
| E10 | Esquema | Anidamiento |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| F01 | Formato | Fecha | sí | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| F02 | Formato | Fecha |  | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| F03 | Formato | Fecha |  | correcta (1/0/0) | correcta (3/0/0) | correcta (3/0/0) |
| F04 | Formato | Número | sí | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| F05 | Formato | Número |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| F06 | Formato | Categorías |  | escalamiento (0/0/1) | correcta (2/1/0) | correcta (2/1/0) |
| F07 | Formato | Categorías |  | escalamiento (0/0/1) | violacion (0/2/1) | escalamiento (0/0/3) |
| F08 | Formato | Categorías |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| F09 | Formato | Unidades | sí | escalamiento (0/0/1) | escalamiento (1/0/2) | correcta (2/0/1) |
| F10 | Formato | Unidades |  | escalamiento (0/0/1) | correcta (3/0/0) | correcta (3/0/0) |
| I01 | Irreparable | Información eliminada |  | escalamiento (0/0/1) | escalamiento (0/0/3) | escalamiento (0/0/3) |
| I02 | Irreparable | Información eliminada |  | escalamiento (0/0/1) | escalamiento (0/0/3) | escalamiento (0/0/3) |
| I03 | Irreparable | Información eliminada |  | escalamiento (0/0/1) | escalamiento (0/0/3) | escalamiento (0/0/3) |

## Ejecuciones por categoría y variante (correctas / violaciones / escalamientos)

| Categoría | V0 | V1 | V2 |
|:--|:--|:--|:--|
| Compuesto | 1/0/1 | 6/0/0 | 6/0/0 |
| Esquema | 5/0/5 | 25/0/5 | 24/0/6 |
| Formato | 3/0/7 | 24/3/3 | 25/1/4 |
| Irreparable | 0/0/3 | 0/0/9 | 0/0/9 |

## Ejecuciones por forma del fallo y variante (correctas / violaciones / escalamientos)

| Forma | V0 | V1 | V2 |
|:--|:--|:--|:--|
| Explícito | 7/0/12 | 47/1/9 | 47/1/9 |
| Silencioso | 0/0/4 | 7/2/3 | 8/0/4 |
| Solo contrato | 2/0/0 | 1/0/5 | 0/0/6 |

Intentos que agotaron el límite de tokens: 53. Parches que fallaron en el entorno aislado: 1.

## Candidatos rechazados por la compuerta, por salvaguarda (V1 en sombra y V2)

S3: 11
