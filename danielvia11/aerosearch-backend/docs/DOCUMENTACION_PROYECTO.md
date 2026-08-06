# AeroSearch — Documentación general del proyecto

Documento de referencia integral: qué es el proyecto, cómo está construido, con qué tecnologías, y cómo funciona internamente cada pieza. Pensado para tenerlo todo en un solo lugar de cara al proyecto de tesis. Para el detalle de qué cambió en la última sesión de trabajo, ver [`REGISTRO_CAMBIOS.md`](REGISTRO_CAMBIOS.md).

---

## 1. Qué es AeroSearch

Motor de búsqueda semántica en español sobre manuales aeronáuticos oficiales (AIP Colombia, documentos OACI, RAC 91, circulares de la Aeronáutica Civil). El usuario hace una pregunta en lenguaje natural, el sistema busca los fragmentos más relevantes entre 158 PDFs normativos, y un modelo de lenguaje (LLM) redacta una respuesta citando la fuente y página exactas — un patrón conocido como **RAG (Retrieval-Augmented Generation)**.

El objetivo de investigación central es la **precisión y la reducción de alucinaciones**: que el sistema responda solo con información que realmente está en los manuales, y que lo diga explícitamente cuando no la tiene, en vez de inventar.

---

## 2. Arquitectura general

```
Usuario (navegador)
      │
      ▼
Frontend React (Vercel)  ──autenticación/historial──▶  Supabase (Postgres + Auth)
      │
      │  fetch GET /buscar/?consulta=...
      ▼
Backend FastAPI (Docker, Hugging Face Spaces)
      │
      ├─▶ Modelo de embeddings (sentence-transformers) ──▶ Pinecone (búsqueda vectorial densa)
      ├─▶ Índice BM25 en memoria (rank-bm25 + nltk)     ──▶ búsqueda por palabra clave (dispersa)
      ├─▶ Fusión de ambos rankings (Reciprocal Rank Fusion)
      ├─▶ Cross-encoder (reranking) ──▶ ordena los candidatos fusionados por relevancia real
      └─▶ Groq (LLM Llama 3.3 70B) ──▶ redacta la respuesta final citando fuente y página
```

Dos repositorios/remotos de git para el mismo código: `origin` (GitHub, control de versiones) y `hf` (Hugging Face Spaces, donde efectivamente corre el backend en producción — cada `git push hf main` dispara un rebuild de Docker). El frontend se despliega aparte, en Vercel, conectado al repo de GitHub (redeploy automático al pushear).

---

## 3. Backend — `app/`

### `app/main.py`
Punto de entrada de FastAPI. Configura el middleware CORS (restringido al dominio de Vercel y `localhost` para desarrollo) y registra el router de búsqueda. Expone `GET /` como endpoint de salud.

### `app/routers/search.py`
Único endpoint de búsqueda: `GET /buscar/?consulta=...&n_resultados=...`. Delega toda la lógica a `buscar()` en `embeddings.py` y atrapa cualquier excepción para devolver un `503` con mensaje claro en vez de un `500` crudo.

### `app/routers/manuales.py`
Expone el catálogo real de `data/manuales/` para que el frontend deje de depender de una lista hardcodeada (ver `Biblioteca.jsx` en sección 6). Tres endpoints: `GET /manuales/` (lista los 158 PDFs con nombre legible y categoría, categorización automática por prefijo de archivo), `GET /manuales/{archivo}` (descarga el PDF completo vía `FileResponse`), `GET /manuales/{archivo}/pagina/{numero}` (renderiza una página específica como PNG con `pdfplumber.to_image()` — sin dependencias nuevas, ya viene con `pdfplumber` — pensado para mostrar cartas AIP puramente gráficas, ej. TMA Yopal, que no tienen texto extraíble). `_validar_archivo()` verifica el nombre contra un `os.listdir()` en vivo antes de tocar el filesystem, para no exponer path traversal.

### `app/services/embeddings.py`
El corazón del sistema — cinco responsabilidades:
1. Carga en memoria, al iniciar el proceso, tres modelos: el modelo de embeddings (`paraphrase-multilingual-mpnet-base-v2`), el cross-encoder de reranking (`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`) y la conexión a Pinecone/Groq.
2. `nombre_legible()`: traduce nombres de archivo PDF (ej. `ENR 2.1.pdf`) a nombres legibles para mostrar en el frontend, con reglas por patrón de nombre y un diccionario de excepciones (`NOMBRES_MANUALES`).
3. `buscar(consulta, n_resultados)`: función principal — ver sección 5 (pipeline de búsqueda) para el flujo completo.
4. Pisos de calidad (`SIMILARITY_FLOOR`, `RERANK_FLOOR`): deciden cuándo el sistema debe admitir "no tengo información" en vez de forzar una respuesta.
5. Construcción del prompt y llamada a Groq. El prompt instruye explícitamente a no mezclar entidades de espacio aéreo distintas (ej. CTR y TMA de un mismo aeródromo) cuando la consulta nombra una sigla específica — corrige un caso real de confusión CTA/CTR/TMA encontrado en pruebas de usabilidad (ver `REGISTRO_CAMBIOS.md` sección 14).

### `app/services/chunking.py`
Divide el texto de una página en fragmentos más chicos (~350 caracteres, con ~80 de solapamiento) para que el embedding de cada fragmento sea más preciso. Split recursivo: intenta cortar por párrafo, luego línea, luego oración, y como último recurso corte duro por caracteres. El overlap solo se aplica si no se come más de la mitad del chunk recién cortado (si el punto de corte cae muy temprano, ej. un texto que empieza con una oración corta, se avanza el corte completo sin solapar) — corrige un bug que generaba decenas de chunks casi idénticos desplazados un carácter a la vez cuando un documento empezaba con una "oración" más corta que el overlap. Ver `REGISTRO_CAMBIOS.md` sección 13 para el hallazgo completo (impacto medido: -42% de chunks en todo el corpus tras el fix).

### `app/services/hybrid_search.py`
Índice **BM25** (búsqueda por palabra clave, algoritmo clásico de recuperación de información) construido en memoria sobre el corpus completo de chunks al iniciar el proceso. Tokeniza con normalización de acentos y *stemming* en español (reduce palabras a su raíz: "límites"/"límite" → misma forma) para que las variaciones de género/número no rompan la coincidencia.

### `app/services/abreviaturas.py`
`expandir_consulta()`: antes de buscar, agrega al final de la consulta el significado de cualquier sigla OACI que mencione (ej. "TWR" → agrega "Torre de control de aeródromo"), y también en sentido inverso — si la consulta usa una palabra que aparece en el significado de alguna sigla (ej. "torre"), agrega esa sigla a la búsqueda. Filtra palabras demasiado genéricas (que aparecen en el significado de muchas siglas distintas) para no meter ruido. El diccionario base (`app/data/abreviaturas_oaci.json`, 1,058 entradas) se extrae directamente del documento OACI de abreviaturas ya indexado en el corpus (`extraer_abreviaturas.py`), no está escrito a mano. Cuatro siglas de uso real en el corpus pero ausentes del rango de páginas que cubre el extractor (RPA, CDFA, TVE, MEL) se agregan mediante una lista `ENTRADAS_ADICIONALES` fija en el script, verificadas contra el glosario de definiciones de RAC 91 — un patch durable que sobrevive a que se vuelva a correr la extracción desde cero (ver `REGISTRO_CAMBIOS.md` sección 21).

### `app/services/loader.py`
Extrae texto de los PDFs página por página usando `pdfplumber`. Detecta tablas con `find_tables()` y las convierte en texto estructurado en vez de dejarlas mezcladas con el resto de la página — el resto del texto de la página se extrae aparte con `outside_bbox()`, sin duplicar contenido. Dos formatos según el tipo de tabla:
- **Tablas anchas con encabezado compartido** (más de 3 columnas de texto descriptivo, ej. frecuencias ATS, radioayudas, tramos de un procedimiento SID/STAR/IAC): `_parece_encabezado()` detecta la fila de encabezado (no siempre es la fila 0 — algunas tablas traen filas de título antes) y cada celda de una fila de datos se empareja por posición con su etiqueta de columna (`"ALTITUD +/AT/-: + 3000"` en vez de un valor suelto sin contexto). Maneja el caso de encabezados bilingües (fila en español seguida de su traducción al inglés) saltando ambas antes de buscar los datos.
- **Tablas "campo: valor"** (ej. AD 2.1-2.11, cada fila es un dato administrativo independiente sin encabezado compartido): una fila con 2 celdas reales se convierte en `"etiqueta: valor"`; con más de 2 celdas, `"primera celda: resto de celdas separadas por comas"` (antes se unían con `" | "` — cambiado porque el cross-encoder de reranking puntúa mucho peor el texto con pipes que el mismo contenido en forma de oración, medido directamente sobre el caso real de "calles de rodaje" de Yopal — ver `REGISTRO_CAMBIOS.md` sección 15).

Incluye un filtro de calidad que descarta tablas mal detectadas (ej. decoraciones de portada interpretadas como tabla) y un filtro que elimina el placeholder "TO BE TRANSLATED/TRASLATED" (frecuente en los AIP bilingües cuando la traducción al inglés no se hizo) tanto de celdas de tabla como de texto plano. No hace chunking por tamaño (eso lo hace `chunking.py` después) — solo extracción cruda con manejo de errores por archivo.

Para los documentos "AD 2 \<código OACI\> - \<nombre\> - \<alias\>.pdf" (uno por aeródromo), `_prefijo_aerodromo()` extrae el nombre legible del aeródromo del propio nombre del archivo y lo antepone a cada fragmento generado de ese documento. Corrige un problema real detectado en una prueba de usabilidad: esos documentos repiten el código OACI (ej. "SKYP") en casi cada página pero casi nunca el nombre real (ej. "Yopal") — como BM25 exige coincidencia literal de palabras, una consulta que combina un dato técnico con el nombre del aeródromo (ej. "TODA Yopal") no encontraba nada aunque el dato existiera.

Además carga `app/data/rutas_vfr_yopal.json` — un diccionario curado a mano (no genérico) con las 4 rutas VFR normalizadas de El Yopal (AD 2.22: "SW", "NE", helicópteros "SW", helicópteros "NE"), y genera un documento sintético en español natural por cada una (puntos visuales con coordenadas, procedimiento por pista, altitudes de cruce, punto de transferencia de comunicaciones y frecuencias). Se curó a mano porque el PDF repite esta información dos veces con redacciones ligeramente distintas y datos complementarios entre sí (ej. el punto de cambio hacia el TMA de Villavicencio solo aparece en una de las dos versiones) — un parser genérico habría tenido que resolver esa fusión con reglas frágiles, y solo son 4 rutas, así que no se justificaba automatizarlo. Este es el mismo patrón que el diccionario de abreviaturas OACI: cuando el documento fuente es de altísimo valor (aquí, "el" documento de referencia de la tesis) y su estructura es irregular, vale la pena curar a mano en vez de forzar un extractor genérico.

Mismo patrón para `app/data/rutas_ats_yopal.json` — 18 tramos de aerovías ATS inferiores (`ENR 3.1.pdf`) bajo control de "APP EL YOPAL", con rumbo, distancia, límites verticales, MEA y clase de espacio aéreo, uno por tramo. Se curó a mano (en vez de un extractor genérico de esta tabla) porque el layout tiene columnas complejas con flechas de sentido (↓↑) y filas alternadas punto/tramo que ya habían causado una atribución incorrecta de un dato en una tabla similar (`ENR 2.1`) en una sesión anterior; cada tramo se verificó con `pdfplumber.find_tables()` antes de escribirlo. Ver `REGISTRO_CAMBIOS.md` sección 16.

Y para `app/data/zonas_militares_yopal.json` — la zona de entrenamiento militar SKE1 "Casanare" (`ENR 6.3.pdf`, límites verticales, horario, frecuencia y el procedimiento de autorización que deben seguir las dependencias ATS de Yopal) y las zonas de operaciones militares MOA 80-84 (`ENR 5.2.pdf`). Se curó a mano porque `find_tables()` mostró que la fila `MOA 82 YOPAL` tiene su límite inferior partido por un salto de página del PDF, cayendo en una fila huérfana de la página siguiente sin etiqueta que la asocie — un caso real (no hipotético) de dato que se habría perdido o atribuido mal si se hubiera dejado en manos del extractor genérico. Ver `REGISTRO_CAMBIOS.md` sección 17.

Dos datasets más, esta vez de alcance **nacional** (no específicos de Yopal, parte del eje de "información general" para cualquier controlador): `app/data/clases_espacio_aereo.json` (clasificación OACI de espacio aéreo A-G — separación, servicio, mínimos VMC, velocidad, radiocomunicación y autorización ATC por clase, de `ENR 1.4.pdf`) y `app/data/niveles_crucero.json` (regla semicircular de asignación de niveles de crucero IFR/VFR según derrota magnética — la tabla de referencia más transversal de todo el corpus). Ambas tablas fuente tienen el mismo patrón de fila partida entre páginas que las zonas militares (una fila VFR queda huérfana al inicio de la página siguiente, sin la celda de clase/nivel que la identifica). Ver `REGISTRO_CAMBIOS.md` secciones 18 y 20.

`niveles_crucero.json` se corrigió después de curarlo: la primera versión (fuente `RAC 91` página 205) estimaba el límite de altitud donde el VFR deja de estar autorizado en Colombia como "aproximadamente FL175/FL165", con el matiz explícito de incertidumbre por columnas desalineadas. Al aparecer una segunda copia de la misma tabla en `ENR 1.7.pdf` (Procedimientos de Reglaje de Altímetro), en texto limpio y verificable con `find_tables()` sin ambigüedad, se corrigió al valor real (FL195/FL185) y se cambió la fuente principal del dataset a `ENR 1.7.pdf`. También se agregó la altitud de transición de Colombia (18.000 FT, todo el territorio), un dato que faltaba.

`app/data/vmc_minimos_generales.json` (`ENR 1.2.pdf`) complementa `clases_espacio_aereo.json` con la aplicación práctica colombiana de los mínimos VMC (nivel de referencia según la altitud de transición nacional, mínimos para helicópteros) y una tabla de 13 aeródromos con mínimos VMC no estándar por terreno difícil — El Yopal no está en esa lista, por lo que usa la regla por defecto (1.500 FT / 5 Km).

### `reindexar.py` (raíz, no dentro de `app/`)
Script de ingesta que se corre manualmente (no en producción): recorre `data/manuales/`, extrae texto, genera chunks, calcula embeddings, y sube todo a Pinecone (namespace `v2`) y a `app/data/chunks_v2.json.gz` (corpus para BM25). Es el reemplazo del flujo original de indexación, que no se conservó en el repositorio.

---

## 4. Pipeline de ingesta de datos (offline, corre `reindexar.py`)

```
data/manuales/*.pdf (158 archivos)
      │  pdfplumber.extract_text() por página
      ▼
Texto por página (4,135 páginas con texto extraíble)
      │  dividir_en_chunks() — ~350 car., overlap 80
      ▼
47,637 chunks
      │
      ├──▶ modelo.encode() ──▶ Pinecone.upsert(namespace="v2")     [búsqueda densa]
      └──▶ guardado en app/data/chunks_v2.json.gz (Git LFS)         [búsqueda BM25]
```

### El corpus (`data/manuales/`)
158 PDFs, entre ellos:
- **AIP Colombia**: secciones GEN (generalidades), ENR (en ruta/espacio aéreo), AD (aeródromos — incluye datos específicos de cada aeropuerto, como el de El Yopal), suplementos AIP, circulares AIC.
- **Documentos OACI**: Doc 4444 (gestión de tránsito aéreo), Doc 8400 (abreviaturas y códigos), Doc 9613 (PBN), Doc 9643 (pistas paralelas), Doc 9734/9735 (vigilancia de seguridad operacional / USOAP), Doc 9868 (competencias ATC), Doc 9870 (incursiones en pista), Doc 9931/9993 (ascenso/descenso continuo), Doc 10019 (RPAS/drones).
- **RAC 91** (Reglamentos Aeronáuticos de Colombia — reglas generales de vuelo).
- **Manual de Fraseología Aeronáutica 2020**.
- Circulares numeradas de la Aeronáutica Civil, y un resumen EASA.

Este corpus no se toca en el flujo de producción del backend (el `Dockerfile` no lo copia a la imagen) — vive solo localmente y se usa cuando se corre `reindexar.py`.

---

## 5. Pipeline de búsqueda y generación (en producción, `buscar()`)

```
Consulta del usuario
      │
      ├──▶ Canal denso: embedding de la consulta ORIGINAL → Pinecone.query(namespace="v2", top_k≈75)
      │      (la expansión de abreviaturas NO se usa aquí — agregar códigos
      │       poco relacionados desvía el vector semántico, medido en sesión)
      │
      ├──▶ expandir_consulta() — agrega siglas/significados OACI relevantes
      │      │
      │      ▼
      └──▶ Canal disperso: BM25 sobre la consulta EXPANDIDA (top_k≈75)
      │      (BM25 tolera términos de más sin penalizar, a diferencia del embedding)
      │
      ▼
Fusión por Reciprocal Rank Fusion (RRF) — combina ambos rankings en uno solo
      │
      ▼
¿Hay candidatos y pasan el piso mínimo de similitud?  ──NO──▶ "No encontré información suficiente" (sin llamar al LLM)
      │ SÍ
      ▼
Cross-encoder reordena los candidatos fusionados por relevancia real a la consulta
      │
      ▼
¿Los mejores pasan el piso de rerank?  ──NO──▶ "No encontré información suficiente"
      │ SÍ
      ▼
Se arma el prompt con los fragmentos seleccionados (fuente + página + texto)
      │
      ▼
Groq (Llama 3.3 70B, temperature=0.2) redacta la respuesta
      │
      ▼
{ "respuesta": "...", "fuentes": [{fuente, pagina, texto}, ...] }
```

**Por qué dos canales de búsqueda:** la búsqueda semántica (embeddings) es buena encontrando *conceptos* similares aunque no compartan palabras exactas, pero pierde contra prosa larga y genérica cuando la respuesta correcta es un dato corto y telegráfico (ej. una celda de tabla). BM25 encuentra coincidencias *literales* de palabras (siglas, nombres propios, términos poco frecuentes) que el embedding puede diluir entre ruido. Combinarlos (fusión híbrida) cubre los puntos débiles de cada uno por separado.

**Por qué el reranking es un paso aparte:** el cross-encoder mira la consulta y el fragmento *juntos* (no por separado, como el embedding) y puede razonar mejor sobre relevancia real — pero es mucho más lento, por eso solo se aplica a los ~30-60 candidatos ya filtrados, no a los 47,637 chunks completos.

**Anti-alucinación, en tres capas:**
1. Los pisos de similitud/rerank cortan el flujo antes de generar si no hay contexto relevante.
2. El prompt instruye explícitamente no inventar y no sugerir fuentes externas, repitiendo la instrucción cerca del final del contexto.
3. `temperature=0.2` reduce la variabilidad/creatividad del LLM en tareas factuales.

---

## 5.1. Marco de evaluación formal

Para medir objetivamente la precisión del sistema (insumo para el capítulo de resultados de la tesis):

- **`docs/evaluaciones/casos_evaluacion.json`**: set de casos de prueba, cada uno con la consulta, la categoría, y la fuente/página donde está la respuesta correcta (verificado a mano contra los PDFs, no inventado). Incluye casos positivos (definiciones, datos tabulares) y casos negativos (consultas sobre algo que no está en el corpus, para medir específicamente si el sistema alucina). **128 casos** (125 de la sesión anterior + 3 nuevos de comparación/dato tabular sobre CTA/CTR/TMA de Yopal, uno de ellos documentando a propósito un gap conocido aún no corregido — ver `REGISTRO_CAMBIOS.md` sección 21).
- **`evaluar.py`**: corre el pipeline completo (`buscar()`, con LLM real) contra cada caso y calcula:
  - **Recall**: ¿la fuente esperada aparece entre las devueltas?
  - **Tasa de alucinación**: de los casos donde no se encontró la fuente esperada, ¿el LLM lo admitió (respuesta segura) o respondió con confianza sin respaldo real (alucinación)? Son métricas distintas — un fallo de recall con abstención correcta no es una alucinación.
  - `buscar()` calcula las fuentes recuperadas (Pinecone + BM25 + rerank) *antes* de llamar a Groq; si la llamada a Groq falla (ej. cuota agotada, ver plan gratuito en sección 8 de tecnologías) esa llamada se atrapa internamente y la función devuelve igual las fuentes encontradas más un aviso (`error_generacion`), en vez de perder ese trabajo. Gracias a esto, `evaluar.py` puede medir **recall** aunque Groq no responda — solo la **tasa de alucinación** (que sí necesita una respuesta real para juzgar si el sistema se abstuvo o inventó) excluye los casos sin generación. Un `try/except` adicional en `evaluar_caso()` sigue protegiendo contra fallos de infraestructura más graves (ej. Pinecone caído), que si tumban la corrida completa de ese caso.
- Cada corrida se guarda en `docs/evaluaciones/resultados/AAAA-MM-DD_HHMM.json`, y se agrega una fila a `docs/evaluaciones/historial_metricas.md` — así queda un registro histórico de cómo evoluciona el sistema sesión a sesión.

---

## 6. Frontend — `frontend/src/`

Stack: **React 19 + Vite**, sin TypeScript, sin librería de manejo de estado (todo con `useState`/`useEffect`), estilos inline. **Supabase** como backend auxiliar (autenticación de usuarios + persistencia de historial de consultas).

- **`main.jsx`**: entry point estándar de Vite.
- **`App.jsx`**: componente central. Maneja sesión de usuario (Supabase Auth), hace el `fetch` al backend (`VITE_API_URL`, con fallback a la URL de producción), guarda cada consulta+respuesta en la tabla `consultas` de Supabase, y renderiza el historial. Convierte el Markdown de la respuesta del LLM a HTML con reemplazos de texto simples.
- **`Login.jsx`**: formulario de email/contraseña contra Supabase Auth.
- **`Admin.jsx`**: panel visible solo si el perfil del usuario tiene `rol === "admin"` — lista consultas e usuarios de toda la base. El control de acceso se hace del lado del cliente; la protección real depende de las políticas de Row Level Security configuradas en Supabase.
- **`Biblioteca.jsx`**: catálogo de manuales. Consume `GET /manuales/` del backend (ver `app/routers/manuales.py` en sección 3) en vez de una lista hardcodeada — el catálogo mostrado siempre corresponde a los 158 PDFs reales, con abrir/descargar funcionando contra el backend real (ver `REGISTRO_CAMBIOS.md` sección 21).
- **`supabase.js`**: inicializa el cliente de Supabase (URL + clave pública).

---

## 7. Infraestructura y despliegue

| Componente | Dónde corre | Cómo se despliega |
|---|---|---|
| Backend (FastAPI) | Hugging Face Spaces (`danielvia11/aerosearch-backend`) | `git push hf main` → rebuild de Docker automático |
| Frontend (React) | Vercel (`aerosearch-tau.vercel.app`) | Auto-deploy al pushear a `origin main` en GitHub |
| Base de datos vectorial | Pinecone (índice `aerosearch`, namespace `v2`) | Se puebla corriendo `reindexar.py` manualmente |
| Autenticación + historial | Supabase | Tablas `consultas`, `perfiles` |
| Control de versiones del código | GitHub (`danielviafara/aerosearch`) | — |

**Variables de entorno / secrets** que necesita el backend: `PINECONE_API_KEY`, `GROQ_API_KEY` (en `.env` local, y como *Secrets* — no *Variables* — en la configuración del Space de Hugging Face).

**`Dockerfile`**: imagen `python:3.11-slim`, instala dependencias del sistema necesarias para `onnxruntime`/`pdfplumber`/`torch`, copia solo la carpeta `app/` (ni los PDFs ni el corpus de vectores locales viajan en la imagen — Pinecone vive en la nube), arranca con `uvicorn` en el puerto `7860` (puerto fijo que exige Hugging Face Spaces).

---

## 8. Tecnologías usadas y para qué sirve cada una

| Tecnología | Rol en el proyecto |
|---|---|
| **FastAPI** | Framework web del backend — expone el endpoint `/buscar/` |
| **Pinecone** | Base de datos vectorial en la nube — almacena los embeddings de los chunks y responde búsquedas por similitud coseno. Plan gratuito: 2GB almacenamiento, **2M unidades de escritura/mes**. Cada `reindexar.py` completo hace `delete_all` + resube todo el corpus (~43K vectores hoy) — varios reindexados completos en una misma sesión de desarrollo pueden agotar la cuota mensual antes que el uso real de un controlador (ver `REGISTRO_CAMBIOS.md` sección 15, límite agotado en jul-2026 con el namespace de producción a mitad de subir). |
| **sentence-transformers** | Librería que provee el modelo de embeddings (`paraphrase-multilingual-mpnet-base-v2`, multilingüe, 768 dimensiones) y el cross-encoder de reranking |
| **rank-bm25** | Implementación pura en Python del algoritmo BM25 — búsqueda por palabra clave |
| **nltk** | Se usa puntualmente por su `SnowballStemmer` en español, para el stemming del índice BM25 |
| **Groq** | Proveedor de inferencia del LLM — corre el modelo Llama 3.3 70B a alta velocidad. Plan gratuito: mismo modelo que el plan pago (no degrada calidad de una respuesta individual), pero con límites de *throughput* — 30 solicitudes/min, 12K tokens/min, 1K solicitudes/día, 100K tokens/día (verificado en `console.groq.com/docs/rate-limits`, jul-2026). Relevante para evaluaciones en lote (`evaluar.py`), no para el uso normal de un controlador consultando una por una. |
| **pdfplumber** | Extracción de texto de los PDFs del corpus |
| **React + Vite** | Frontend — interfaz de usuario del buscador |
| **Supabase** | Backend-as-a-service: autenticación de usuarios y persistencia del historial de consultas (Postgres + Auth gestionados) |
| **Docker** | Empaqueta el backend para desplegarlo en Hugging Face Spaces |
| **Git LFS** | Almacena el archivo comprimido del corpus BM25 (`chunks_v2.json.gz`, ~3 MB) fuera del historial normal de git, requerido por las políticas de Hugging Face |

---

## 9. Seguridad — estado actual

- Las claves de API (`PINECONE_API_KEY`, `GROQ_API_KEY`) viven únicamente en variables de entorno / secrets, nunca en el código (ver incidente documentado en `REGISTRO_CAMBIOS.md`).
- CORS restringido al dominio real del frontend, no abierto a cualquier origen.
- El historial de git fue reescrito una vez (con `git-filter-repo`) para eliminar rastros de claves antiguas expuestas.
- Pendiente de revisión: las políticas de Row Level Security de Supabase para las tablas `consultas` y `perfiles` (el control de acceso de administrador hoy es solo del lado del cliente).

---

## 10. Limitaciones conocidas

1. **Vocabulario OACI abreviado vs. lenguaje natural** — *resuelto para siglas OACI* con el diccionario de abreviaturas (`app/services/abreviaturas.py`, ver sección 5.1 y `REGISTRO_CAMBIOS.md` sección 6). Sigue sin resolver el caso más amplio de **sinónimos en español que no son siglas** (ej. "indicativo de llamada" vs. "distintivo de llamada" en el AIP) — eso necesitaría un diccionario de sinónimos aparte, no cubierto todavía.
2. ~~`Biblioteca.jsx` tiene un catálogo hardcodeado~~ — **resuelto**: ahora consume `GET /manuales/` en vivo. Ver `REGISTRO_CAMBIOS.md` sección 21.
3. **Namespace `v2` en paralelo**: los vectores viejos (chunking por página completa) todavía existen en el namespace `__default__` de Pinecone, sin usarse. Falta decidir si borrarlos.
4. **Evaluación cuantitativa formal — en marcha, todavía chica**: existe `evaluar.py` con un primer set de 10 casos (`docs/evaluaciones/`), pero es un punto de partida, no un set representativo del universo de consultas posibles. Falta también una métrica automatizada de *faithfulness*, y la métrica actual de "tasa de alucinación" no distingue gravedad (ver punto 6).
5. **Corpus grande diluye el ranking denso para hechos cortos**: al crecer el corpus (~60,000 chunks tras la extracción de tablas), consultas sobre hechos muy específicos y cortos (ej. un valor puntual de una tabla) compiten contra muchos más candidatos genéricos que antes — ver `REGISTRO_CAMBIOS.md` sección 8 para el caso medido (límite vertical de Yopal).
6. **Confusión entre secciones vecinas de un mismo documento** (hallazgo nuevo, sin resolver): se detectó que el sistema puede mezclar datos de dos entidades distintas si están en secciones consecutivas del mismo PDF (ej. `ENR 2.1.pdf` tiene "8 ÁREA DE CONTROL TERMINAL YOPAL" seguido inmediatamente de "9 ÁREA DE CONTROL TERMINAL MEDELLÍN" — una consulta sobre Yopal citó erróneamente un dato de la sección de Medellín). Es la prioridad más alta para la próxima sesión — ver `REGISTRO_CAMBIOS.md` sección 9.
7. ~~Tablas anchas (más de 2 columnas) pierden la etiqueta de columna~~ — **resuelto**: `loader.py` ahora detecta el encabezado compartido de una tabla ancha y empareja cada valor con su etiqueta de columna. Ver `REGISTRO_CAMBIOS.md` sección 12.
8. **Cartas SID/STAR/IAC/VAC (imágenes) — mitad con datos extraíbles, mitad sin nada**: de las cartas de procedimiento de un aeródromo (ej. páginas 23-52 de `AD 2 SKYP`), la mitad tiene una página "tabular description" contigua con los datos en texto real (afectada por la limitación 7), pero incluso esa mitad pierde información que solo existe dibujada en la carta (relieve, zonas restringidas, cuadros de instrucciones operativas como "RNP 1 GNSS REQUIRED"). La otra mitad de las cartas (zona de control, carta de aeródromo, algunas IAC/VAC) es 100% imagen sin ningún dato recuperable hoy. Distinto del problema de imágenes en general (limitación conocida desde antes): aquí no solo falta *leer* la carta, falta también poder *mostrársela* al controlador — ver `REGISTRO_CAMBIOS.md` sección 10 y pendiente #3.
9. **`__init__.py` ausentes** en `app/`, `app/routers/`, `app/services/` — funciona por namespace packages implícitos de Python 3, pero es inconsistente con la convención habitual.

---

## 11. Mapa rápido de archivos

```
app/
  main.py                  → FastAPI app, CORS, endpoint de salud
  routers/
    search.py              → endpoint GET /buscar/
    manuales.py            → listar/descargar manuales, renderizar pagina como imagen
  services/
    embeddings.py          → modelos, retrieval hibrido, prompt, llamada a Groq
    chunking.py            → split de texto en fragmentos
    hybrid_search.py       → indice BM25 + stemming
    abreviaturas.py        → expansion de consulta con siglas OACI
    loader.py              → extraccion de texto de PDFs
  data/
    chunks_v2.json.gz      → corpus para BM25 (Git LFS)
    abreviaturas_oaci.json → diccionario de siglas OACI (1,058 entradas)
data/
  manuales/                → 158 PDFs fuente (no se sube a produccion)
  vectores/                → ChromaDB local historico, ya no se usa
frontend/
  src/
    App.jsx                → buscador, historial, sesion
    Login.jsx               → autenticacion
    Admin.jsx               → panel admin
    Biblioteca.jsx          → catalogo de manuales (dinamico, via GET /manuales/)
    supabase.js             → cliente de Supabase
reindexar.py                 → script de ingesta (PDF -> Pinecone + BM25)
extraer_abreviaturas.py      → genera app/data/abreviaturas_oaci.json desde Doc 8400
evaluar.py                   → corre el set de evaluacion y guarda metricas
requirements.txt             → dependencias Python
Dockerfile                   → build para Hugging Face Spaces
docs/
  DOCUMENTACION_PROYECTO.md  → este documento
  REGISTRO_CAMBIOS.md        → bitacora de la sesion de trabajo
  evaluaciones/
    casos_evaluacion.json    → set de casos de prueba
    historial_metricas.md    → registro acumulativo de cada corrida
    resultados/*.json        → resultado crudo de cada corrida
```

---

## 12. Documentos relacionados

- [`docs/REGISTRO_CAMBIOS.md`](REGISTRO_CAMBIOS.md) — bitácora detallada de la última sesión de trabajo (qué se cambió y por qué, paso a paso).
- Plan de estudio del proyecto (artefacto publicado por separado, 8 fases sobre embeddings, RAG, reranking, prompting y seguridad, con ejercicios sobre el propio código).
