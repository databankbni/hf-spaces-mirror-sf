# Historial de métricas de evaluación

Registro acumulativo de cada corrida de `evaluar.py`. **Recall** = porcentaje de casos con fuente esperada donde esa fuente aparece entre las devueltas por `buscar()`. **Tasa de alucinación** = porcentaje de casos donde la fuente esperada NO aparece Y el LLM tampoco admitió falta de información (respuesta confiada pero sin respaldo) -- una falla de recall con abstención correcta NO cuenta como alucinación.

| Fecha | N casos | Recall | Tasa de alucinación | Archivo de resultados |
|---|---|---|---|---|
| 2026-07-06 15:34 | 10 | 67% (6/9) | 0% (0/9) | resultados/2026-07-06_1534.json |
| 2026-07-07 20:45 | 10 | 67% (6/9) | 0% (0/9) | resultados/2026-07-07_2045.json |
| 2026-07-07 22:40 | 10 | 67% (6/9) | 0% (0/9) | resultados/2026-07-07_2240.json |
| 2026-07-08 13:24 | 10 | 67% (6/9) | 22% (2/9) | resultados/2026-07-08_1324.json |
| 2026-07-11 21:36 | 10 | 78% (7/9) | 0% (0/9) | resultados/2026-07-11_2136.json |
| 2026-07-12 06:45 | 10 | 78% (7/9) | 11% (1/9) | resultados/2026-07-12_0645.json |
| 2026-07-12 07:52 | 125 | 83% (39/47) | 4% (2/47) | 75 | resultados/2026-07-12_0752.json |
| 2026-07-12 08:46 | 125 | 85% (103/121) | 0% (0/6) | 0 | resultados/2026-07-12_0846.json |
| 2026-07-12 12:10 | 125 | 83% (100/121) | 11% (1/9) | 0 | resultados/2026-07-12_1210.json |
| 2026-07-13 00:39 | 125 | 85% (103/121) | 20% (1/5) | 0 | resultados/2026-07-13_0039.json |
| 2026-07-20 09:48 | 125 | 88% (107/121) | 4% (2/51) | 0 | resultados/2026-07-20_0948.json |
| 2026-08-01 13:14 | 128 | 86% (108/125) | 3% (2/61) | 0 | resultados/2026-08-01_1314.json |
