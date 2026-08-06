# Guion de Entrevista Semiestructurada — AeroSearch

## 1. Datos Generales de la Entrevista

- **Duración estimada:** 45 minutos (40 + 5 min extra por el nuevo Bloque 5)
- **Formato:** presencial o videollamada
- **Grabación:** con consentimiento del entrevistado
- **Entrevistador:** Daniel Viafara — Investigador principal
- **Objetivo:** levantar requerimientos funcionales, no funcionales **y arquitectónicos** del sistema AeroSearch desde la perspectiva del usuario final

## 2. Consentimiento Informado (leer en voz alta)

> "Esta entrevista hace parte del proyecto de investigación AeroSearch de la Universidad Manuela Beltrán. Su participación es voluntaria y la información recopilada será usada únicamente con fines académicos. ¿Autoriza que esta conversación sea grabada para facilitar el análisis posterior?"

## 3. Bloque 1 — Contexto del Entrevistado (5 min)

- ¿Cuántos años lleva como controlador de tránsito aéreo?
- ¿En qué torre de control trabaja actualmente?
- ¿Cómo fue su proceso de inducción cuando empezó?
- ¿Qué manuales o documentos usa con más frecuencia en su trabajo diario?

## 4. Bloque 2 — Flujo Actual de Consulta (10 min)

- ¿Cómo busca información cuando tiene una duda operativa o procedimental hoy en día?
- ¿Cuánto tiempo le toma aproximadamente encontrar lo que necesita?
- ¿Ha tenido situaciones en las que no encontró la información a tiempo? ¿Cómo lo resolvió?
- ¿Consulta los manuales en formato físico, digital o ambos?
- ¿Recurre a otros colegas para resolver dudas? ¿Con qué frecuencia?

## 5. Bloque 3 — Opinión sobre AeroSearch (15 min)

> *En este punto mostrar el sistema en vivo o capturas de pantalla*

- Si pudiera preguntarle al sistema cualquier cosa ahora mismo, ¿qué sería lo primero que consultaría?
- ¿Confiaría en una respuesta generada por inteligencia artificial para resolver una duda operativa?
- ¿Qué información consideraría indispensable que el sistema muestre junto a cada respuesta?
- ¿Preferiría una respuesta corta y directa o una respuesta larga y detallada con todo el contexto?
- ¿Le importaría que el sistema guardara su historial de consultas? ¿Por qué?
- ¿Qué le generaría desconfianza del sistema? ¿Qué tendría que pasar para que dejara de usarlo?
- ¿Usaría más el sistema durante la inducción, durante el trabajo diario, o en ambos momentos?

## 6. Bloque 4 — Requerimientos Específicos de Producto (10 min)

- ¿Desde qué dispositivo lo usaría principalmente — computador de escritorio, portátil, tablet o celular?
- ¿En qué momento de su jornada estima que lo usaría más?
- ¿Qué haría si el sistema tarda más de 10 segundos en responder?
- ¿Qué funcionalidades considera absolutamente necesarias vs. cuáles serían un plus?
- ¿Le gustaría recibir alertas cuando se actualice una normativa relacionada con consultas previas?
- ¿Preferiría que el sistema solo cubra manuales OACI o también normativa colombiana específica?
- ¿Qué tan importante es para usted que el sistema funcione sin conexión a internet?

## 7. Bloque 5 — Arquitectura y Entorno Operativo (10 min)

> **Nuevo.** Este bloque no pregunta qué le gustaría al controlador — pregunta cómo es su entorno real de trabajo, para que las decisiones de arquitectura (infraestructura, seguridad, dimensionamiento, prioridad de contenido) se basen en condiciones reales y no en supuestos.

**Conectividad y entorno físico**
- ¿Tiene acceso a internet estable en su posición de control o en la torre en general?
- ¿Hay un computador o tablet disponible en el puesto de trabajo, o tendría que usar un dispositivo personal?
- Si el sistema tardara 30-60 segundos en la primera respuesta después de un rato sin usarse, ¿eso sería un problema para su forma de trabajar?

**Seguridad operacional y momentos de uso**
- ¿En qué momentos de su turno sería seguro o estaría permitido consultar un sistema como este — solo en cambios de turno o brief previo, en tiempos muertos, o también con tráfico activo?
- ¿Existe alguna norma o práctica interna de la torre que restrinja el uso de dispositivos digitales durante el control activo?

**Dimensionamiento y concurrencia**
- ¿Cuántos controladores suelen estar de turno simultáneamente en su posición (Radar / TWR / APP)?
- ¿Hay franjas horarias de mayor actividad donde varios controladores consultarían información al mismo tiempo?

**Vigencia y actualización normativa**
- ¿Con qué frecuencia cambian los procedimientos o manuales que usa regularmente?
- Hoy en día, ¿quién es responsable de que usted se entere cuando cambia una normativa? ¿Cómo se entera actualmente?

**Cobertura documental**
- De los manuales que mencionó en el Bloque 1, ¿hay alguno que sospeche que podría no estar bien cubierto por un sistema como este?
- ¿Hay algún documento, procedimiento local o guía interna de su torre (no necesariamente un manual OACI o RAC) que considere igual de importante?

**Verificación y confianza operativa**
- Cuando reciba una respuesta del sistema, ¿qué haría antes de confiar en ella para una decisión operativa real?
- ¿Le preocupa que el procesamiento de las consultas ocurra en servidores en la nube (fuera del país)? ¿Por qué sí o por qué no?

## 8. Cierre

- ¿Hay algo que no le pregunté y que considere importante para el diseño del sistema?
- ¿Recomendaría esta herramienta a otros controladores de su torre?
- ¿Estaría dispuesto a participar en las pruebas de usabilidad formales más adelante?

## 9. Prueba de Usabilidad Informal (aprovechar la entrevista)

Antes o después del Bloque 3, mostrar el sistema en vivo en `aerosearch-tau.vercel.app` y pedir al controlador que realice estas tareas:

| Tarea | Descripción |
|---|---|
| Tarea 1 | Busca cuál es el procedimiento de emergencia para una aeronave sin comunicaciones |
| Tarea 2 | Encuentra qué dice el RAC 91 sobre vuelos visuales nocturnos |
| Tarea 3 | Consulta la fraseología para autorizar un despegue |
| Tarea 4 | Busca la separación mínima entre aeronaves en aproximación |
| Tarea 5 | Navega a la Biblioteca de Manuales y encuentra el Doc 4444 |

**Instrucción para el entrevistador:** pedir al controlador que piense en voz alta mientras realiza cada tarea. Anotar dónde se confunde, qué le sorprende positivamente y qué le genera fricción. No ayudar durante la tarea — dejar que intente resolverla solo.

## 10. Formato de Registro de la Entrevista

Cada entrevista se registra en un archivo separado (`entrevista_0X.md`) con esta estructura:

```markdown
# Entrevista 0X — [Nombre o código del entrevistado]

**Fecha:**
**Torre de control:**
**Años de experiencia:**
**Duración:**
**Grabación:** Sí / No

## Respuestas por bloque

### Bloque 1 — Contexto

### Bloque 2 — Flujo actual

### Bloque 3 — Opinión sobre AeroSearch

### Bloque 4 — Requerimientos específicos de producto

### Bloque 5 — Arquitectura y entorno operativo

## Prueba de usabilidad informal

| Tarea | ¿La completó? | Tiempo aprox. | Observaciones (dudas, fricción, comentarios en voz alta) |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |

## Requerimientos identificados

- RF-XXX: [descripción]
- RNF-XXX: [descripción]

## Hallazgos de arquitectura (del Bloque 5)

- [ej. conectividad, restricciones de uso, concurrencia, vigencia normativa, cobertura documental, confianza]

## Observaciones adicionales
```
