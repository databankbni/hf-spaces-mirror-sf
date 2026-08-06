# Análisis MoSCoW de Requerimientos — AeroSearch

> **Estado: borrador inicial**, construido con base en la encuesta de levantamiento de requerimientos (`docs/ANALISIS_ENCUESTA_REQUERIMIENTOS.md`) y el diseño ya implementado del sistema. Sujeto a ajuste una vez se diligencien las entrevistas (`requerimientos/entrevistas/`), especialmente el Bloque 5 (arquitectura y entorno operativo), que puede introducir o reclasificar requerimientos no funcionales.

Con base en las entrevistas y encuestas, se clasifican los requerimientos identificados usando el método MoSCoW:

| Categoría | Significado | Criterio |
|---|---|---|
| Must have | Imprescindible | Sin esto el sistema no cumple su propósito |
| Should have | Importante | Agrega valor significativo pero no es crítico |
| Could have | Deseable | Mejora la experiencia si hay tiempo y recursos |
| Won't have | Fuera de alcance | No se implementa en esta fase del proyecto |

## 1. Requerimientos Funcionales

| Código | Requerimiento | MoSCoW | Estado de implementación | Fuente |
|---|---|---|---|---|
| RF-001 | Permitir consultas en lenguaje natural en español | Must | ✅ Implementado (RAG + embeddings multilingües) | Encuesta 1 (95,1% valora búsqueda rápida) |
| RF-002 | Mostrar fuente (manual) y página exacta de cada respuesta | Must | ✅ Implementado | Encuesta 1 (72,1% buscó en +1 manual — necesita trazabilidad) |
| RF-003 | Autenticación con email y contraseña | Must | ✅ Implementado (Supabase/JWT) | Decisión de arquitectura — trazabilidad de pruebas, no confidencialidad del contenido |
| RF-004 | Roles diferenciados: controlador y administrador | Must | ✅ Implementado | Preparación para escalabilidad a más torres |
| RF-005 | Historial de las últimas consultas por usuario | Should | Por confirmar alcance exacto | Entrevistas (pendiente) |
| RF-006 | Panel de administrador con historial global | Should | Por confirmar | Entrevistas (pendiente) |
| RF-007 | Biblioteca visual de manuales con filtros por categoría | Should | ✅ Implementado (`Biblioteca.jsx`) | Encuesta 1 (centralización) |
| RF-008 | Búsqueda de texto en la biblioteca de manuales | Should | Por confirmar | — |
| RF-009 | Acceso al PDF completo del manual desde la biblioteca | Could | Pendiente ("ver la carta" — ver `docs/REGISTRO_CAMBIOS.md`) | — |
| RF-010 | Alertas de actualización de normativas | Could → **revisar a Should** | Pendiente | Encuesta 1: **98,4%** lo considera importante — el hallazgo mejor respaldado de todo el instrumento; justifica subirlo de prioridad |
| RF-011 | App móvil nativa | Won't | No planeado | — |
| RF-012 | Modo offline sin conexión a internet | Won't | No planeado | Validar en Bloque 5 de entrevistas si esto sigue siendo correcto según conectividad real en Yopal |

## 2. Requerimientos No Funcionales

| Código | Requerimiento | MoSCoW | Estado de implementación | Fuente |
|---|---|---|---|---|
| RNF-001 | Tiempo de respuesta menor a 10 segundos por consulta | Must | ✅ Cumple (2-4 seg típico vía Groq) | Encuesta 1 (72,1% consulta en turno activo) |
| RNF-002 | Disponibilidad desde cualquier dispositivo con navegador web | Must | ✅ Implementado (React web, JAMstack) | — |
| RNF-003 | Comunicación cifrada HTTPS | Must | ✅ Implementado | Marco legal (Ley 1273 de 2009) |
| RNF-004 | Respuestas basadas exclusivamente en documentos indexados (RAG, sin alucinación) | Must | ✅ Implementado y validado (`evaluar.py`) | Eje central de la tesis |
| RNF-005 | Interfaz intuitiva sin necesidad de capacitación previa | Should | Por validar con encuesta 2 | Encuesta 1: apoyo institucional insuficiente (solo 42,6% lo calificó suficiente) — refuerza la necesidad |
| RNF-006 | Tiempo de carga inicial menor a 5 segundos | Should | Cold start de HuggingFace puede tardar 30-60s tras inactividad — **riesgo real, validar con Bloque 5 de entrevistas si es aceptable** | — |
| RNF-007 | Escalable a otras torres de control sin cambios en arquitectura | Could → **ya validado como Must en la práctica** | ✅ Diseño ya contempla esto (ampliar corpus en Pinecone + nuevos roles en Supabase) | Encuesta 1 (problema de alcance nacional, no solo Yopal) |
| RNF-008 | Soporte para actualización de manuales sin reindexación total | Could | Parcialmente — el pipeline actual reindexa todo el corpus (ver limitación de cuota de Pinecone en `docs/REGISTRO_CAMBIOS.md` sección 15) | — |
| RNF-009 *(nuevo, propuesto)* | El sistema debe operar de forma segura durante consulta en tiempos de baja carga operativa, sin ser una distracción durante control activo de tráfico | Should | Por definir — depende de respuestas del Bloque 5 de entrevistas sobre restricciones de seguridad operacional | Bloque 5 de entrevistas (pendiente) |
| RNF-010 *(nuevo, propuesto)* | Capacidad de manejar consultas concurrentes de varios controladores del mismo turno sin degradar el tiempo de respuesta | Could | No probado bajo carga | Bloque 5 de entrevistas (pendiente — dimensionamiento real) |

---

*Este documento se actualizará cuando `entrevista_01.md`, `entrevista_02.md` y `resultados_encuesta.md` estén diligenciados.*
