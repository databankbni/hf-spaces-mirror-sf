# SRS — AeroSearch
## Software Requirements Specification

**Versión:** 1.0 (borrador — pendiente de ajustar con entrevistas y segunda encuesta)
**Fecha:** 2026
**Autor:** Daniel Viafara
**Institución:** Universidad Manuela Beltrán

---

## 1. Introducción

### 1.1 Propósito

Este documento especifica los requerimientos funcionales y no funcionales del sistema AeroSearch, un motor de búsqueda semántica basado en inteligencia artificial (RAG — Generación Aumentada por Recuperación) para consultar manuales operativos aeronáuticos en lenguaje natural. Sirve como referencia técnica para el desarrollo, y como evidencia de trazabilidad entre las necesidades identificadas en campo (encuestas y entrevistas) y las funcionalidades implementadas.

### 1.2 Alcance del sistema

AeroSearch es una aplicación web que permite a controladores de tránsito aéreo — con foco en el caso de estudio de la Torre de Control de Yopal, Casanare — consultar en lenguaje natural el contenido de manuales operativos de la Aeronáutica Civil de Colombia y de la OACI, obteniendo respuestas contextualizadas con fuente y página exacta. El sistema no gestiona información en tiempo real del tránsito aéreo ni toma decisiones operativas; es una herramienta de consulta y apoyo a la formación, no un sistema de control. La arquitectura está diseñada para escalar a otras torres de control del país en una fase posterior (ver `docs/PROPUESTA_TESIS.md`, sección 2.2, "Arquitecturas de Aplicaciones Web").

### 1.3 Definiciones y acrónimos

| Término | Definición |
|---|---|
| RAG | Retrieval-Augmented Generation — arquitectura que combina recuperación semántica de documentos con generación de texto por un LLM |
| LLM | Large Language Model — modelo de lenguaje de gran escala (Llama 3.3 70B, vía Groq) |
| Embedding | Representación vectorial numérica de un fragmento de texto, usada para búsqueda por similitud semántica |
| ATC | Air Traffic Control — control de tránsito aéreo |
| AIP | Aeronautical Information Publication — publicación de información aeronáutica de Colombia |
| RAC | Reglamentos Aeronáuticos de Colombia |
| OACI | Organización de Aviación Civil Internacional |
| SUS | System Usability Scale — escala estándar de 10 preguntas para medir usabilidad percibida |
| MoSCoW | Método de priorización de requerimientos (Must/Should/Could/Won't) |
| JWT | JSON Web Token — mecanismo de autenticación por token usado con Supabase |

### 1.4 Referencias

- `docs/PROPUESTA_TESIS.md` — propuesta formal de tesis (planteamiento, objetivos, marco teórico y legal, metodología)
- `docs/ANALISIS_ENCUESTA_REQUERIMIENTOS.md` — análisis verificado de la primera encuesta de levantamiento de requerimientos (N=61)
- `docs/DOCUMENTACION_PROYECTO.md` — documentación técnica del pipeline RAG y componentes del sistema
- `docs/REGISTRO_CAMBIOS.md` — bitácora técnica de decisiones y cambios de la implementación
- `requerimientos/analisis/moscow.md` — clasificación de requerimientos por prioridad

---

## 2. Descripción General

### 2.1 Perspectiva del producto

AeroSearch es un producto independiente (no una extensión de un sistema existente de la Aeronáutica Civil), desplegado con arquitectura desacoplada cliente-servidor (patrón JAMstack): backend FastAPI en Hugging Face Spaces, frontend React en Vercel, base vectorial Pinecone, motor generativo Llama 3.3 vía API de Groq, autenticación con Supabase. El pipeline de ingesta (extracción, fragmentación, indexación de manuales) corre de forma offline/manual (`reindexar.py`), no en tiempo real.

### 2.2 Funciones del producto

- Búsqueda semántica en lenguaje natural sobre el corpus de manuales indexados, con respuesta generada y cita de fuente/página.
- Biblioteca visual de manuales con navegación/filtrado.
- Autenticación de usuarios con roles diferenciados (controlador / administrador).
- Historial de consultas por usuario.

### 2.3 Usuarios del sistema

| Rol | Descripción | Necesidades principales |
|---|---|---|
| Controlador | Usuario final — controlador de tránsito aéreo, en inducción o en ejercicio | Consulta rápida, confiable y trazable de procedimientos operativos |
| Administrador | Gestiona el corpus documental y usuarios del sistema | Visibilidad del historial global, gestión de manuales indexados |

### 2.4 Restricciones

- Plan gratuito de Pinecone: 2GB de almacenamiento, 2.000.000 unidades de escritura/mes — limita la frecuencia de reindexados completos (ver `docs/REGISTRO_CAMBIOS.md` sección 15).
- Plan gratuito de Hugging Face Spaces: cold start de 30-60 segundos tras inactividad — pendiente de validar si es aceptable en el entorno operativo real (Bloque 5 de entrevistas).
- El sistema no puede modificar ni redistribuir los manuales fuente — solo indexarlos con fines de consulta académica (Ley 23 de 1982).
- Presupuesto del proyecto: ver `docs/PROPUESTA_TESIS.md` sección 3.4 (~$36.016.818 COP total, mayormente en especie).

### 2.5 Suposiciones y dependencias

- Se asume que los manuales indexados (AIP Colombia, RAC 91, Manual de Fraseología, documentos OACI, etc.) permanecen de acceso público durante el desarrollo del proyecto.
- El sistema depende de la disponibilidad de tres servicios en la nube de terceros (Pinecone, Groq, Hugging Face) y dos de despliegue/autenticación (Vercel, Supabase) — una caída de cualquiera de ellos afecta la disponibilidad del sistema.
- Se asume que la Aeronáutica Civil de Colombia otorgará el permiso institucional necesario para la fase de pruebas de usabilidad con controladores reales de la Torre de Yopal.

---

## 3. Requerimientos Específicos

> La tabla completa de requerimientos con su clasificación MoSCoW y estado de implementación está en `requerimientos/analisis/moscow.md`. Aquí se detallan los requerimientos **Must have** (imprescindibles).

### 3.1 Requerimientos Funcionales

#### RF-001: Consulta en lenguaje natural
- **Descripción:** el sistema debe permitir al usuario escribir una consulta en español, en lenguaje natural (sin necesidad de términos técnicos exactos), y recuperar los fragmentos de manuales semánticamente más relevantes para generar una respuesta.
- **Prioridad:** Must
- **Fuente:** Encuesta 1 (95,1% valora un sistema de búsqueda rápida centralizado, `docs/ANALISIS_ENCUESTA_REQUERIMIENTOS.md`)

#### RF-002: Fuente y página exacta en cada respuesta
- **Descripción:** toda respuesta generada debe indicar el documento fuente y el número de página exacto de donde se extrajo la información, permitiendo al usuario verificarla en el manual original.
- **Prioridad:** Must
- **Fuente:** Encuesta 1 (72,1% buscó en más de un manual para resolver una duda — necesita trazabilidad); Marco teórico de la tesis (mitigación de alucinaciones vía RAG)

#### RF-003: Autenticación de usuarios
- **Descripción:** acceso mediante cuenta (email/contraseña) gestionada con Supabase (JWT).
- **Prioridad:** Must
- **Fuente:** Decisión de arquitectura — trazabilidad de pruebas de usabilidad y control de acceso en fase piloto, no por confidencialidad del contenido normativo (ver `docs/PROPUESTA_TESIS.md`, respuesta a observaciones del jurado)

#### RF-004: Roles diferenciados
- **Descripción:** el sistema debe distinguir entre rol "controlador" y rol "administrador", con permisos distintos.
- **Prioridad:** Must
- **Fuente:** Preparación para escalabilidad a múltiples torres de control

### 3.2 Requerimientos No Funcionales

#### RNF-001: Tiempo de respuesta
- **Descripción:** el sistema debe entregar una respuesta en menos de 10 segundos en condiciones normales de operación (sin contar el cold start inicial de infraestructura).
- **Criterio de aceptación:** tiempo de inferencia medido en producción entre 2-4 segundos (Groq/Llama 3.3), verificado en `evaluar.py`.

#### RNF-004: Respuestas basadas exclusivamente en documentos indexados
- **Descripción:** el LLM debe restringirse a responder únicamente con base en los fragmentos recuperados del corpus indexado, evitando alucinaciones o información inventada; si no hay información suficiente, el sistema debe indicarlo explícitamente en vez de forzar una respuesta.
- **Criterio de aceptación:** tasa de alucinación medida y documentada mediante `evaluar.py` sobre un set de casos de evaluación curados (ver `docs/REGISTRO_CAMBIOS.md`).

---

## 4. Casos de Uso

### CU-001: Realizar búsqueda semántica

- **Actor principal:** Controlador
- **Precondiciones:** el usuario tiene una cuenta activa y ha iniciado sesión.
- **Flujo principal:**
  1. El usuario escribe una consulta en lenguaje natural.
  2. El sistema genera un embedding de la consulta.
  3. El sistema recupera los fragmentos más relevantes del corpus (Pinecone + BM25, fusión híbrida).
  4. El sistema reordena los candidatos con un cross-encoder.
  5. El sistema construye un contexto con los fragmentos mejor puntuados y llama al LLM (Groq/Llama 3.3).
  6. El sistema muestra la respuesta generada junto con la fuente y página de cada fragmento usado.
- **Flujo alternativo:** si ningún fragmento supera el umbral de calidad (similitud/reranking), el sistema responde que no encontró información suficiente, sin inventar una respuesta.
- **Postcondiciones:** la consulta queda registrada en el historial del usuario.

### CU-002: Consultar la biblioteca de manuales

- **Actor principal:** Controlador
- **Precondiciones:** el usuario ha iniciado sesión.
- **Flujo principal:**
  1. El usuario navega a la sección Biblioteca.
  2. El sistema muestra el catálogo de manuales disponibles, con filtros por categoría.
  3. El usuario selecciona un manual para ver su información o (si RF-009 está implementado) acceder al PDF completo.
- **Postcondiciones:** ninguna.

### CU-003: Iniciar sesión

- **Actor principal:** Controlador o Administrador
- **Precondiciones:** el usuario cuenta con credenciales registradas.
- **Flujo principal:**
  1. El usuario ingresa email y contraseña.
  2. Supabase valida las credenciales y emite un JWT.
  3. El sistema redirige al usuario según su rol (controlador → búsqueda; administrador → panel de administración, si RF-006 está implementado).
- **Flujo alternativo:** credenciales inválidas → mensaje de error, sin revelar si el email existe o no.
- **Postcondiciones:** sesión activa con token JWT.

---

## 5. Diagrama de Actores

*Los actores del sistema (Controlador, Administrador) y su interacción con los componentes principales (interfaz de búsqueda, biblioteca, panel admin) ya están representados en el "Diagrama 1: Diagrama de flujo RAG en el sistema" de `docs/PROPUESTA_TESIS.md` (sección 2.2). Pendiente: diagrama de actores independiente si se requiere para el SRS formal — se puede derivar directamente de los tres casos de uso de la sección 4.*

## 6. Matriz de Trazabilidad

| Requerimiento | Objetivo específico de la tesis | Caso de uso |
|---|---|---|
| RF-001, RF-002 | Objetivo 3 — Implementar el sistema con embeddings multilingües, base vectorial y modelo generativo | CU-001 |
| RF-003, RF-004 | Objetivo 3 — aplicación web con roles de autenticación | CU-003 |
| RF-007, RF-008, RF-009 | Objetivo 3 — aplicación web desplegada en infraestructura cloud | CU-002 |
| RF-010 | Objetivo 1 — requerimientos identificados mediante encuesta (98,4% lo considera importante) | — (pendiente de implementar) |
| RNF-001, RNF-004 | Objetivo 4 — pruebas de usabilidad, métricas de satisfacción y precisión de respuesta | CU-001 |
| RNF-007 | Objetivo 3 y planteamiento del problema (sección 1.1 — escalabilidad nacional) | — |
| Todos (RF/RNF) | Objetivo 1 — identificar requerimientos funcionales y no funcionales mediante encuestas y entrevistas | — |

---

*Documento vivo — actualizar la sección 3 (requerimientos Should/Could) y la matriz de trazabilidad una vez estén diligenciadas las entrevistas y la segunda encuesta.*
