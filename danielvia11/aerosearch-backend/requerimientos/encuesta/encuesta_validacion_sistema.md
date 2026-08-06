# Segunda Encuesta — Validación del Sistema AeroSearch

## Nota de diseño (por qué esta encuesta se apoya en un video, no en uso real obligatorio)

Esta encuesta se distribuye a nivel nacional. A diferencia de la primera —que confirmó la existencia del problema—, esta valida si la solución construida responde a las necesidades reales de los controladores. Como el sistema mantiene autenticación (por trazabilidad, no por confidencialidad del contenido — ver `docs/PROPUESTA_TESIS.md`), no es realista esperar que decenas de controladores a nivel nacional consigan una cuenta y prueben el sistema en vivo antes de responder.

**Recomendación:** en vez de capturas de pantalla estáticas, grabar un **video corto (60-90 segundos)** mostrando una consulta real escrita en lenguaje natural y la respuesta generada, incluyendo la fuente y página exacta citada. Es más persuasivo que una imagen fija y no le cuesta nada extra al encuestado.

**Importante — bifurcación demo/uso real:** se agregó una pregunta al inicio (1.3) para distinguir quién solo vio la demostración de quién efectivamente usó el sistema con una cuenta de prueba. Esto permite, en el análisis, separar percepción-por-demo de percepción-por-uso-real, y ser honesto en la tesis sobre qué mide cada grupo — en vez de presentar todo como si fuera validación de uso real cuando en su mayoría es validación de una demostración. Si se consigue un subgrupo pequeño dispuesto a probarlo con cuenta de prueba, ese grupo responde además las preguntas marcadas **[Solo si probó en vivo]**.

Esta encuesta **no reemplaza** la prueba de usabilidad formal de la Torre de Yopal (Fase 4 de la tesis, con Escala SUS y uso real de la mano) — son instrumentos distintos, con objetivos distintos: esta mide percepción/aceptación de la propuesta a nivel nacional; la de Yopal mide usabilidad real en el caso de estudio central.

---

## 1. Introducción de la Encuesta

> "Estimado controlador, esta encuesta hace parte del proyecto de investigación AeroSearch de la Universidad Manuela Beltrán. AeroSearch es un sistema de búsqueda semántica con inteligencia artificial que permite consultar manuales operativos aeronáuticos en lenguaje natural. A continuación encontrará un video corto mostrando el sistema en uso y una serie de preguntas sobre su percepción. Su participación es voluntaria y anónima. Gracias por su tiempo."

*(Insertar aquí el video corto de 60-90 segundos antes de la primera pregunta)*

## 2. Sección 1 — Datos del Encuestado

- Torre de control donde trabaja actualmente
- Años de experiencia como controlador
- ¿Participó en la encuesta anterior de este proyecto? (Sí / No)
- **¿Usted mismo probó el sistema en vivo con una cuenta de prueba, o solo vio el video/demostración?** (Probé el sistema en vivo / Solo vi el video o demostración)

## 3. Sección 2 — Sobre la Interfaz

- Del 1 al 5, ¿qué tan intuitiva le parece la interfaz del sistema? (1=Nada intuitiva, 5=Muy intuitiva)
- ¿La función de búsqueda por lenguaje natural le resulta útil para su trabajo? (Sí / No / Tal vez)
- ¿La biblioteca visual de manuales le agregaría valor a su trabajo diario? (Sí / No / Tal vez)
- ¿El historial de consultas le parece una funcionalidad relevante? (Sí / No / Indiferente)
- ¿Qué funcionalidad adicional le gustaría ver en el sistema? (Respuesta abierta)

## 4. Sección 3 — Sobre la Confianza

- ¿Confiaría en las respuestas del sistema para consultas de formación e inducción? (Escala 1-5)
- ¿El hecho de que muestre la fuente y página exacta le genera más confianza en la respuesta? (Sí / No / Indiferente)
- ¿Qué tan importante es para usted que el sistema indique cuando no tiene información suficiente? (Escala 1-5)
- ¿Usaría el sistema como complemento a los manuales físicos o como reemplazo? (Complemento / Reemplazo / Solo para inducción)
- ¿Le preocupa que el procesamiento de las consultas ocurra en servidores en la nube? (Sí, me preocupa / No, no me preocupa / No lo había pensado)

## 5. Sección 4 — Sobre el Uso

- ¿Con qué frecuencia estima que usaría el sistema? (Varias veces al día / Una vez al día / Semanalmente / Solo en inducción)
- ¿Lo usaría principalmente para inducción, para consultas diarias o para ambas? (Inducción / Consultas diarias / Ambas)
- ¿Desde qué dispositivo lo usaría principalmente? (Computador / Tablet / Celular / Cualquiera)
- ¿Recomendaría esta herramienta a otros controladores de su torre? (Definitivamente sí / Probablemente sí / Probablemente no / No)
- ¿Considera importante que el sistema alerte sobre actualizaciones de normativas? (Muy importante / Importante / Poco importante / No importante)
- Comentarios adicionales o sugerencias para el sistema: (Respuesta abierta)

## 6. Sección 5 — Solo si probó el sistema en vivo

*(Mostrar únicamente a quienes respondieron "Probé el sistema en vivo" en la pregunta 1.3 — usar lógica de bifurcación de Google Forms)*

- ¿Cuánto tiempo tardó en obtener la primera respuesta a su consulta? (Menos de 5 seg / 5-10 seg / Más de 10 seg / No recuerdo)
- ¿La respuesta obtenida fue correcta según su conocimiento del tema? (Sí / No / No estoy seguro)
- ¿Tuvo alguna dificultad técnica al usar el sistema (login, carga, errores)? (Sí, ¿cuál? / No)
- En una escala de 1 a 5, ¿qué tan fácil fue formular su consulta y obtener lo que buscaba? (1=Muy difícil, 5=Muy fácil)
