# Sistema de Gestión y Consulta de Manuales Operativos mediante un Motor de Búsqueda para Controladores de Tránsito Aéreo en la Torre de Control de Yopal – Casanare

Viafara Guacaneme, Daniel Eduardo
Universidad Manuela Beltrán — Ingeniería de Software — Facultad de Ingenierías
Bogotá, Colombia, 2026

> **Nota de este archivo:** transcripción de referencia del documento formal de propuesta de tesis (`AEROSEARCH VERSION 2 FINAL.pdf`), guardada en el repositorio para tener el material de requerimientos/objetivos accesible en futuras sesiones de trabajo técnico. Esta versión **ya incorpora** las correcciones del jurado de sustentación (ver sección "Observaciones del jurado y respuestas" al final).

---

## 1. Descripción del Proyecto

### 1.1 Planteamiento del problema

En el ámbito del control de tráfico aéreo, los controladores se enfrentan a muchas situaciones diarias implícitas en sus tareas operativas y procedimentales. El campo de la aviación requiere tener muchos conceptos y protocolos a aplicar en determinadas situaciones. Para un controlador de tráfico aéreo, es indispensable saber y tener presente cómo actuar y bajo qué normativa ejecutar y dar una orden que afecte el espacio aéreo. En la torre de control de la ciudad de Yopal y en general en la normativa de introducción para nuevos controladores aéreos, esta tarea se vuelve compleja teniendo en cuenta la densidad de los manuales operativos.

**Encuesta de levantamiento de requerimientos** (60 controladores de tránsito aéreo de diferentes partes del territorio nacional, en su mayoría de Yopal-Casanare; 83,3% con 6 o más años de experiencia):

- 43,3% calificó su proceso de adaptación con dificultad de 4 o 5 (sobre 5).
- 86,7% tuvo tiempos de adaptación al cargo de más de 4 semanas; 25% tomó más de 16 semanas.
- 71,7% tuvo que buscar en más de un manual para atender una sola duda, de forma frecuente o siempre.
- 81,7% recurrió frecuentemente o siempre a controladores experimentados para resolver dudas (transferencia informal de conocimiento, no institucional).
- Solo 26,7% consideró positivo el acceso a información operativa actualizada en la torre de control hoy en día — indica que el problema es estructural y vigente, no solo de inducción.

**Pregunta de investigación:** ¿Cómo puede una aplicación web basada en inteligencia artificial y búsqueda semántica optimizar el acceso a la información contenida en los manuales operativos aeronáuticos para los controladores de tránsito aéreo de la Torre de Control de Yopal?

### 1.2 Justificación en términos de necesidades y pertinencia

- 80% de la muestra calificó como media/baja la facilidad de acceder a información operativa.
- 91,7% considera que una herramienta digital centralizada hubiera hecho su adaptación más práctica y efectiva.
- 95% manifestó como "muy útil" un sistema de búsqueda rápida de protocolos en una misma plataforma.
- 98% considera "muy importante" que el sistema garantice actualización y alerte nuevas normativas.

Fundamento técnico: procesamiento de lenguaje natural + recuperación semántica de información (embeddings, espacio vectorial) + metodología RAG (Retrieval-Augmented Generation), que permite recuperar fragmentos relevantes y generar respuestas contextualizadas en lenguaje natural. Metodología de desarrollo: prototipado iterativo. Stack técnico: pdfplumber (extracción de texto), sentence-transformers (embeddings), Pinecone (base vectorial en la nube), Groq con Llama 3.3 (motor generativo), FastAPI (backend), React (frontend).

### 1.3 Objetivos

**Objetivo general:** Desarrollar una aplicación web que mediante inteligencia artificial y búsqueda semántica basada en RAG permita consultar manuales operativos aeronáuticos en lenguaje natural, obteniendo respuestas contextualizadas desde infraestructura cloud, con el fin de reducir el tiempo de búsqueda de información operativa y procedimental como apoyo al proceso de inducción y formación continua.

**Objetivos específicos:**

1. Identificar los requerimientos funcionales y no funcionales del sistema mediante encuestas y entrevistas a controladores de tránsito aéreo, estableciendo las bases para el diseño de la solución.
2. Diseñar la arquitectura del sistema de búsqueda semántica basada en RAG, definiendo los componentes tecnológicos, flujos de datos y criterios de integración entre el motor de búsqueda y la interfaz web.
3. Implementar el sistema diseñado, integrando embeddings multilingües, base vectorial en la nube y modelo generativo, dentro de una aplicación web con roles de autenticación desplegada en infraestructura cloud.
4. Gestionar ante la Aeronáutica Civil de Colombia el permiso institucional y ejecutar pruebas de usabilidad con controladores de tránsito aéreo de la Torre de Control de Yopal, recopilando métricas de satisfacción y precisión de respuesta para evaluar el impacto del prototipo.

---

## 2. Bases Teóricas

### 2.1 Estado del arte (resumen)

- **Lewis et al. (2021), "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks"** — propone RAG como arquitectura de dos etapas (recuperación + generación) que reduce alucinaciones frente a LLMs puros. Limitación: trazabilidad de respuestas y dependencia de un índice fijo.
- **Gupta et al. (2024), survey de RAG** — evolución hacia sistemas modulares con recuperación híbrida, reduciendo alucinaciones 40-60%. Limitación: fundamentación cualitativa, sin experimentos propios.
- **R. Yang et al. (2025), RAGVA (Transurban)** — caso real de reemplazo de asistente basado en reglas por RAG. Limitación: caso único, generalización limitada.
- **Karakurt & Akbulut (2025), RAG/LLM en gestión empresarial** — 77 estudios revisados; brecha entre prototipos académicos y producción real.
- **C. Yang & Huang (2023), NLP en seguridad aérea** — NLP mejora análisis de reportes/comunicaciones ATC; limitación: ambigüedad de lenguaje informal/jerga técnica.
- **Wang et al. (2023), AviationGPT** — LLM especializado en aviación, entrenado mayormente en inglés (no incluye normativa latinoamericana/Colombia); sin verificación formal de respuestas.
- **Andriuškevičius & Sun (2024)** — LLM como agente ATC en simulador; limitado a entorno simulado.
- **Sobhan & Haque (2025), RAG para documentos técnicos** — pipeline RAG especializado en tablas/imágenes de manuales técnicos; limitación: no procesa diagramas complejos (ER, bloques).
- **Mikolov et al. (2013), Word2Vec** — representaciones vectoriales de palabras; limitación: un vector fijo por palabra (no resuelve polisemia).
- **Reimers & Gurevych (2020)** — expansión de sentence embeddings monolingües a modelos multilingües vía knowledge distillation; base del modelo `paraphrase-multilingual-mpnet-base-v2` usado en el sistema.

### 2.2 Marco conceptual y teórico (conceptos clave)

- **NLP**: permite al controlador escribir consultas en sus propias palabras.
- **Embeddings**: representaciones vectoriales (768 dimensiones, modelo `paraphrase-multilingual-mpnet-base-v2`, entrenado en +1 billón de pares de oraciones en +50 idiomas).
- **Recuperación de información**: de TF-IDF (coincidencia exacta) a recuperación densa por similitud semántica (Karpukhin, 2020).
- **RAG**: dos etapas (recuperación + generación), variantes RAG-Sequence (mayor consistencia, usado en el sistema) vs. RAG-Token.
- **LLM**: Llama 3.3 (70B parámetros) vía API de Groq, 2-4 seg por consulta. RAG restringe al LLM a responder solo con base en manuales indexados. A Groq solo se transmite el texto de la consulta y los fragmentos públicos recuperados — no datos en tiempo real del tránsito aéreo ni decisiones operativas.
- **Bases de datos vectoriales**: Pinecone (cloud-native, algoritmo HNSW para ANN), plan gratuito soporta hasta 100.000 vectores. Solo recibe el vector numérico de cada fragmento de manual público ya indexado, sin datos operativos sensibles.
- **Arquitectura web**: patrón cliente-servidor, FastAPI (backend) en HuggingFace Spaces, React (frontend) en Vercel, JAMstack, autenticación con Supabase (JWT). La autenticación se mantiene no por confidencialidad de los manuales (públicos), sino por trazabilidad de las pruebas de usabilidad, control de acceso en la fase piloto, y preparación para roles diferenciados por torre en la escalabilidad nacional.
- **ATC**: OACI regula estándares internacionales (Doc 4444); Colombia regula vía RAC y publica el AIP Colombia. Torre de Yopal maneja tráfico doméstico en El Alcaraván (SKYP), con relevancia por actividad petrolera.
- **Infraestructura cloud**: IaaS/PaaS/SaaS, Docker, HuggingFace Spaces (16GB RAM, cold start 30-60s), Vercel (deploys automáticos vía GitHub).
- **Prototipado iterativo**: metodología de desarrollo elegida sobre Scrum/Kanban por mayor flexibilidad para proyecto individual de investigación.

### 2.3 Marco legal

- **Leyes y normativas aeronáuticas**: Ley 105 de 1993 (transporte), RAC 91 (reglas generales), OACI/Doc 4444 (indexado con fines académicos).
- **Propiedad intelectual**: Ley 23 de 1982 (derechos de autor), Decisión Andina 351 de 1993 — uso académico sin fines comerciales; tecnologías de código abierto (FastAPI, React, sentence-transformers, Pinecone). Los manuales indexados (AIP Colombia, RAC 91, Manual de Fraseología, Doc 4444, etc.) son documentos públicos de acceso gratuito en aerocivil.gov.co y OACI — su indexación con fines académicos no requiere autorización especial.
- **Protección de datos**: Ley 1581 de 2012 + decreto 1377 de 2013 — el sistema almacena únicamente correo y rol de usuario. El registro de usuarios existe por trazabilidad/control de acceso, no porque el contenido normativo sea sensible.
- **Ética en la investigación**: consentimiento informado para pruebas de usabilidad (Fase 3), permiso institucional ante la Aeronáutica Civil antes de cualquier prueba con personal operativo — este permiso aplica a la fase de pruebas con controladores reales, no al uso/indexación de los manuales públicos.
- **Seguridad informática**: Ley 1273 de 2009 (delitos informáticos) — JWT, HTTPS, variables de entorno secretas. Se distingue explícitamente entre manuales (públicos), consultas/fragmentos procesados en la nube (sin datos sensibles de tránsito aéreo en tiempo real) y cuentas de usuario (protegidas bajo Ley 1581).

---

## 3. Diseño Metodológico

### 3.1 Metodología

- **Hipótesis:** una aplicación web de búsqueda semántica basada en RAG optimiza el acceso a la información de los manuales operativos, mejorando la experiencia de controladores en ejercicio y el proceso de inducción.
- **Enfoque:** mixto (cuantitativo en encuestas, cualitativo en pruebas de usabilidad).
- **Alcance:** aplicado (herramienta funcional real) y exploratorio (no existe proyecto similar en Colombia).
- **Fases:** 1) Levantamiento de requerimientos; 2) Diseño de arquitectura; 3) Implementación del prototipo funcional; 4) Gestión de permiso institucional + pruebas de usabilidad.
- **Población:** controladores de tránsito aéreo en Colombia, énfasis en Torre de Control de Yopal.
- **Muestreo:** encuesta ya aplicada a 60 controladores nacionales (83,3% con +6 años de experiencia); pruebas de usabilidad con grupo selecto en Yopal (tamaño sujeto a permiso de Aerocivil).
- **Instrumentos:** cuestionario (encuesta ya aplicada, escala 1-5), entrevista semiestructurada, Escala de Usabilidad del Sistema (SUS, 10 preguntas, puntaje 0-100).

### 3.2 Procedimientos (por objetivo)

1. **Requerimientos:** diseño/aplicación de encuesta nacional + entrevistas semiestructuradas en Yopal + análisis → documento de requerimientos.
2. **Arquitectura:** selección/justificación de tecnologías + diagrama de componentes y flujo de datos + diseño de interfaz y autenticación por roles → documento de arquitectura.
3. **Implementación:** extracción/fragmentación/indexación en Pinecone + backend RAG (FastAPI) + frontend (React/Supabase) + despliegue (HuggingFace Spaces/Vercel) → prototipo funcional accesible.
4. **Validación:** solicitud de permiso + consentimientos informados + pruebas de usabilidad (SUS) + análisis de métricas → informe de evaluación.

### 3.3 Cronograma (por curso/fase)

| Curso | Fase | Actividad principal |
|---|---|---|
| Proyecto I | 1.1-1.6 | Planteamiento, marco teórico/legal, metodología, presupuesto, diseño preliminar de arquitectura, identificación de requerimientos, sustentación de anteproyecto |
| Proyecto II | 2.1-2.6 | Diseño detallado de arquitectura, extracción/preprocesamiento de manuales, indexación en Pinecone, backend RAG, frontend React+Vite, autenticación |
| Proyecto III | 3.1-3.5 | Integración backend-frontend, despliegue (HuggingFace/Vercel), radicación de solicitud ante Aerocivil, pruebas de usabilidad en Yopal, recolección de métricas |
| Proyecto IV | 4.1-4.6 | Análisis de hallazgos, mejoras al servicio, optimización de rendimiento/precisión del RAG, validación final, documentación, sustentación de trabajo de grado |

### 3.4 Presupuesto

| Rubro | UMB (Especie) | Estudiante (Efectivo) | Estudiante (Especie) | Total |
|---|---|---|---|---|
| Personal | $8.727.273 | $0 | $17.454.545 | $26.181.818 |
| Equipos | $3.000.000 | $0 | $2.500.000 | $5.500.000 |
| Materiales e insumos | $0 | $35.000 | $0 | $35.000 |
| Servicios tecnológicos | $960.000 | $1.500.000 | $0 | $2.460.000 |
| Salidas de campo | $0 | $690.000 | $0 | $690.000 |
| Software | $300.000 | $0 | $200.000 | $500.000 |
| Bibliografía | $500.000 | $150.000 | $0 | $650.000 |
| **TOTAL** | **$13.487.273** | **$2.375.000** | **$20.154.545** | **$36.016.818** |

---

## 4. Referencias

Ver el documento original (`AEROSEARCH FINAL.pdf`) para el listado completo de referencias en formato APA (Lewis et al. 2021, Gupta et al. 2024, Karakurt & Akbulut 2025, Karpukhin et al. 2020, Mikolov et al. 2013, Reimers & Gurevych 2019/2020, Vaswani et al. 2023, Touvron et al. 2023, Wang et al. 2023, Yang & Huang 2023, Yang et al. 2025, Sobhan & Haque 2025, Pennington et al. 2014, Manning et al. 2009, Fowler 2003, Armbrust et al. 2010, Pressman 2010, Aeronáutica Civil de Colombia 2020, OACI 2016, y las leyes colombianas citadas en el Marco Legal).

---

## Observaciones del jurado (sustentación) y respuestas incorporadas

Durante la sustentación (versión anterior, `AEROSEARCH FINAL.pdf`), el jurado planteó dos observaciones principales:

1. **Permisos y autorizaciones**: preocupación sobre la viabilidad del proyecto dado el acceso, tratamiento y gestión de información de carácter privado/confidencial, exigiendo cumplimiento de requisitos legales, éticos e institucionales y autorizaciones formales.
2. **Escalabilidad y seguridad**: "Se debe pensar en una solución para más torres de control no solo una, adicional el sistema debe tener todos los requerimientos de seguridad, debido a que es información sensible de tráfico aéreo. ¿La IA que vas a utilizar está en la nube? ¿o es local?"

**Estado: las cuatro respuestas ya están incorporadas** en `AEROSEARCH VERSION 2 FINAL.pdf` (secciones 2.2 Marco conceptual y 2.3 Marco legal):

- **Punto 1 — Acceso a los manuales** (párrafo "Derechos de Propiedad Intelectual", 2.3): los manuales indexados (AIP Colombia, RAC 91, Manual de Fraseología, Doc 4444, etc.) son documentos públicos, disponibles gratuitamente en aerocivil.gov.co y en los canales de la OACI. Su indexación con fines académicos no requiere autorización especial (Ley 23 de 1982, uso educativo/investigativo). El permiso institucional ante la Aeronáutica Civil aplica específicamente a la fase de pruebas de usabilidad con controladores reales, no al uso de los manuales.
- **Punto 2 — IA en la nube / datos sensibles** (párrafos "Modelos de Lenguaje de Gran Escala (LLM)" y "Bases de Datos Vectoriales" en 2.2, más "Normativas de Seguridad Informática" en 2.3): ni Pinecone ni Groq reciben información operativa en tiempo real ni datos sensibles del tránsito aéreo — solo el texto de la consulta del usuario y los fragmentos de manuales públicos ya indexados. El sistema no toma decisiones operativas; la decisión siempre recae en el controlador certificado.
- **Punto 3 — Escalabilidad** (párrafo "Arquitecturas de Aplicaciones Web", 2.2): la arquitectura cloud desacoplada permite escalar a otras torres de control ampliando el corpus en Pinecone y creando nuevos roles en Supabase, sin cambios en la infraestructura base. Yopal es el piloto que valida esta arquitectura antes de una expansión nacional — coherente con la encuesta de la sección 1.1, que muestra que el problema de acceso a información operativa es de alcance nacional, no solo regional.
- **Punto 4 — Motivo de mantener el login** (mismo párrafo "Arquitecturas de Aplicaciones Web", más "Normativas de Protección de Datos" en 2.3; decisión propia, no observación directa del jurado): se evaluó eliminar la autenticación dado el carácter público de los manuales, pero se decidió **mantenerla** — no por confidencialidad del contenido, sino por trazabilidad de las pruebas de usabilidad (vincular evaluaciones SUS a participantes), control de acceso durante la fase piloto autorizada por Aerocivil, y preparación para diferenciar roles por torre de control en la fase de escalabilidad.
