# ============================================================
# SmartLog AI
# Sistema Inteligente de Clasificación de Trozos
# Diplomado en Inteligencia Artificial - Universidad del Bío-Bío
# ============================================================

# Comentario JL:
# Importamos las librerías necesarias.
# gradio: crea la interfaz web.
# pandas: arma la tabla de datos para el modelo.
# joblib: carga el modelo Random Forest guardado en .pkl.
# datetime: permite registrar fecha y hora en el historial.

import gradio as gr
import pandas as pd
import joblib
from datetime import datetime


# ============================================================
# 1. CARGA DEL MODELO
# ============================================================

# Comentario JL:
# El modelo .pkl debe estar en la misma carpeta que app.py.
# Hugging Face lo cargará al iniciar la aplicación.

modelo = joblib.load("modelo_rf_diametro_largo_curvatura.pkl")


# ============================================================
# 2. FUNCIONES DE APOYO
# ============================================================

def obtener_resumen(prediccion, largo):
    """
    Comentario JL:
    Esta función extrae información simple desde la clase predicha.
    Ejemplo:
    Clase = 304000RN G1
    JAS = 30
    Grado = G1
    Largo comercial = 4,0 m
    """

    jas = str(prediccion)[:2]

    if " " in str(prediccion):
        grado = str(prediccion).split()[-1]
    else:
        grado = "-"

    if largo >= 4000:
        largo_comercial = "4,0 m"
    else:
        largo_comercial = "3,35 m"

    return jas, grado, largo_comercial


# ============================================================
# 3. FUNCIÓN PRINCIPAL DE CLASIFICACIÓN
# ============================================================

def clasificar_trozo(diametro, curvatura, largo):
    """
    Comentario JL:
    Esta es la función principal.
    Recibe los valores ingresados por el usuario,
    los transforma en una tabla pandas y los envía al modelo.
    """

    nuevo_trozo = pd.DataFrame({
        "Input Diametro min (mm)": [diametro],
        "Input Curvatura (%)": [curvatura],
        "Input Largo (mm)": [largo]
    })

    prediccion = modelo.predict(nuevo_trozo)[0]
    probabilidades = modelo.predict_proba(nuevo_trozo)[0]
    confianza = max(probabilidades) * 100

    jas, grado, largo_comercial = obtener_resumen(prediccion, largo)

    resultado_html = f"""
    <div class="card">
        <h2>RESULTADO DE LA CLASIFICACIÓN</h2>

        <div class="result-grid">

            <div class="mini-card">
                <h4>CLASE PREDICHA</h4>
                <div class="big-text">{prediccion}</div>
                <div class="ok">Clasificación válida</div>
            </div>

            <div class="mini-card">
                <h4>CONFIANZA DEL MODELO</h4>
                <div class="circle">{confianza:.2f}%</div>
                <p>Confianza del modelo</p>
            </div>

            <div class="mini-card">
                <h4>ESTADO</h4>
                <div class="check">✓</div>
                <p>Clasificación realizada correctamente</p>
            </div>

        </div>
    </div>

    <div class="card">
        <h2>RESUMEN DE LA CLASIFICACIÓN</h2>

        <table class="tabla-resumen">
            <tr><td>JAS estimado</td><td><b>{jas}</b></td></tr>
            <tr><td>Grado por curvatura</td><td><b>{grado}</b></td></tr>
            <tr><td>Largo comercial</td><td><b>{largo_comercial}</b></td></tr>
            <tr><td>Diámetro ingresado</td><td><b>{diametro} mm</b></td></tr>
            <tr><td>Curvatura ingresada</td><td><b>{curvatura} %</b></td></tr>
            <tr><td>Largo ingresado</td><td><b>{largo} mm</b></td></tr>
        </table>
    </div>

    <div class="card">
        <h2>INTERPRETACIÓN DEL RESULTADO</h2>

        <p>El diámetro de <b>{diametro} mm</b> corresponde a un JAS estimado de <b>{jas}</b>.</p>
        <p>La curvatura de <b>{curvatura} %</b> corresponde al grado <b>{grado}</b>.</p>
        <p>El largo de <b>{largo} mm</b> corresponde a la categoría <b>{largo_comercial}</b>.</p>

        <div class="final-box">
            Por lo tanto, la clase estimada es:<br>
            <b>{prediccion}</b>
        </div>
    </div>
    """

    prob_dict = {
        clase: float(prob)
        for clase, prob in zip(modelo.classes_, probabilidades)
    }

    historial = pd.DataFrame([{
        "Hora": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "Diámetro (mm)": diametro,
        "Curvatura (%)": curvatura,
        "Largo (mm)": largo,
        "Clase predicha": prediccion,
        "Confianza": f"{confianza:.2f}%"
    }])

    return resultado_html, prob_dict, historial


# ============================================================
# 4. DISEÑO VISUAL CSS
# ============================================================

css = """
body {
    background: #f3f7fc;
    color: #002b5c;
}

h1, h2, h3, h4 {
    color: #003B7A;
}

.card {
    background: white;
    border: 1px solid #bfd4ee;
    border-radius: 16px;
    padding: 18px;
    margin-bottom: 16px;
    box-shadow: 0 4px 14px rgba(0, 45, 110, 0.08);
}

.header {
    text-align: center;
}

.title {
    font-size: 46px;
    font-weight: 900;
    color: #003B7A;
}

.title span {
    color: #ff6b00;
}

.subtitle {
    font-size: 21px;
    color: #003B7A;
    font-weight: 600;
}

.status-bar {
    background: #003B7A;
    color: white;
    padding: 12px 18px;
    border-radius: 10px;
    margin: 12px 0 22px 0;
    font-weight: 600;
}

.result-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
}

.mini-card {
    border: 1px solid #c9d9ee;
    border-radius: 14px;
    padding: 18px;
    text-align: center;
    background: white;
}

.big-text {
    font-size: 36px;
    font-weight: 900;
    color: #003B7A;
    margin: 22px 0;
}

.circle {
    width: 130px;
    height: 130px;
    border: 14px solid #003B7A;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: auto;
    font-size: 24px;
    font-weight: 900;
    color: #003B7A;
}

.check {
    width: 90px;
    height: 90px;
    border: 8px solid #003B7A;
    border-radius: 50%;
    margin: 15px auto;
    font-size: 58px;
    color: #003B7A;
    line-height: 80px;
}

.ok {
    background: #e8f4ee;
    color: #087b3a;
    padding: 8px;
    border-radius: 8px;
    font-weight: 600;
}

.final-box {
    background: #e8f4ee;
    color: #087b3a;
    text-align: center;
    padding: 16px;
    border-radius: 12px;
    font-size: 20px;
}

.tabla-resumen {
    width: 100%;
    border-collapse: collapse;
    border-radius: 10px;
    overflow: hidden;
}

.tabla-resumen td {
    padding: 11px;
    border-bottom: 1px solid #d7e6f7;
}

.tabla-resumen tr:nth-child(odd) {
    background: #eaf4ff;
}

.tabla-resumen tr:nth-child(even) {
    background: #f7fbff;
}

.tabla-resumen td:nth-child(2) {
    color: #003B7A;
    font-weight: 700;
}

.footer {
    background: #003B7A;
    color: white;
    padding: 16px;
    text-align: center;
    border-radius: 12px;
    margin-top: 20px;
    font-weight: 600;
}
"""


# ============================================================
# 5. INTERFAZ GRÁFICA CON GRADIO
# ============================================================

with gr.Blocks(css=css, title="SmartLog AI") as demo:

    # Comentario JL:
    # Encabezado superior con logo UBB, nombre del sistema y tarjeta del modelo.

    with gr.Row():

        with gr.Column(scale=1):
            gr.Image(
                value="logo_ubb.png",
                show_label=False,
                height=150,
                interactive=False
            )

        with gr.Column(scale=4):
            gr.HTML("""
            <div class="header">
                <div class="title">🌲 Smart<span>Log</span> AI</div>
                <div class="subtitle">Sistema Inteligente de Clasificación de Trozos</div>
                <p>Proyecto desarrollado en el Diplomado en Inteligencia Artificial<br>
                Universidad del Bío-Bío</p>
            </div>
            """)

        with gr.Column(scale=1):
            gr.HTML("""
            <div class="card" style="text-align:center;">
                <h3>MODELO</h3>
                <p><b>Random Forest</b></p>
                <p>v1.0</p>
                <div class="ok">Operativo</div>
            </div>
            """)

    gr.HTML("""
    <div class="status-bar">
        Estado del sistema: Modelo Random Forest v1.0 operativo y listo para clasificar trozos.
    </div>
    """)

    # Comentario JL:
    # Zona principal dividida en dos columnas:
    # izquierda = ingreso de datos
    # derecha = resultados del modelo.

    with gr.Row():

        with gr.Column(scale=1):

            gr.HTML("""
            <div class="card">
                <h2>INGRESO DE DATOS</h2>
                <p>Ingrese las características del trozo a clasificar.</p>
            </div>
            """)

            diametro = gr.Number(label="Diámetro mínimo (mm)", value=260)
            curvatura = gr.Number(label="Curvatura (%)", value=10)
            largo = gr.Number(label="Largo (mm)", value=4100)

            with gr.Row():
                limpiar = gr.Button("Limpiar")
                boton = gr.Button("Clasificar", variant="primary")

            gr.HTML("""
            <div class="card">
                <h3>RANGOS PERMITIDOS</h3>
                <p>Diámetro mínimo: <b>160 - 380 mm</b></p>
                <p>Curvatura: <b>0 - 37 %</b></p>
                <p>Largo: <b>3350 - 4180 mm</b></p>
            </div>
            """)

        with gr.Column(scale=2):

            salida_html = gr.HTML()

            salida_probabilidades = gr.Label(
                label="Probabilidad por clase",
                num_top_classes=10
            )

    # Comentario JL:
    # Parte inferior con historial y datos del modelo.

    with gr.Row():

        with gr.Column(scale=1):
            gr.Markdown("## Historial de clasificaciones")
            historial = gr.Dataframe(interactive=False)

        with gr.Column(scale=1):
            gr.HTML("""
            <div class="card">
                <h2>INFORMACIÓN DEL MODELO</h2>
                <p><b>Algoritmo:</b> Random Forest</p>
                <p><b>Versión:</b> 1.0</p>
                <p><b>Variables utilizadas:</b></p>
                <p>Diámetro mínimo (mm)</p>
                <p>Curvatura (%)</p>
                <p>Largo (mm)</p>
                <p><b>Datos de entrenamiento:</b> ~680.000 registros</p>
                <p><b>Fecha:</b> Junio 2026</p>
            </div>
            """)

    gr.HTML("""
    <div class="footer">
        Aplicación desarrollada por José Agurto Zamora |
        Diplomado en Inteligencia Artificial |
        Universidad del Bío-Bío
    </div>
    """)

    # Comentario JL:
    # Aquí conectamos el botón "Clasificar" con la función del modelo.

    boton.click(
        fn=clasificar_trozo,
        inputs=[diametro, curvatura, largo],
        outputs=[salida_html, salida_probabilidades, historial]
    )

    # Comentario JL:
    # Aquí conectamos el botón "Limpiar".
    # Vuelve los campos a valores iniciales.

    limpiar.click(
        fn=lambda: (260, 10, 4100, "", {}, pd.DataFrame()),
        inputs=[],
        outputs=[diametro, curvatura, largo, salida_html, salida_probabilidades, historial]
    )


# ============================================================
# 6. EJECUCIÓN DE LA APLICACIÓN
# ============================================================

# Comentario JL:
# Hugging Face ejecuta automáticamente este archivo.
# demo.launch() inicia la aplicación Gradio.

demo.launch()emo.launch()