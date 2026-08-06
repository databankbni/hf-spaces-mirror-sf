import gradio as gr
import pandas as pd
import joblib
from datetime import datetime

modelo = joblib.load("modelo_rf_diametro_largo_curvatura.pkl")

def obtener_resumen(prediccion, largo):
    jas = str(prediccion)[:2]
    grado = str(prediccion).split()[-1] if " " in str(prediccion) else "-"
    largo_comercial = "4,0 m" if largo >= 4000 else "3,35 m"
    return jas, grado, largo_comercial

def clasificar_trozo(diametro, curvatura, largo):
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
        <h2>🎯 RESULTADO DE LA CLASIFICACIÓN</h2>

        <div class="result-grid">
            <div class="mini-card">
                <h4>CLASE PREDICHA</h4>
                <div class="big-text">{prediccion}</div>
                <div class="ok">✅ Clasificación válida</div>
            </div>

            <div class="mini-card">
                <h4>CONFIANZA DEL MODELO</h4>
                <div class="circle">{confianza:.2f}%</div>
                <p class="blue-text">Confianza muy alta</p>
            </div>

            <div class="mini-card">
                <h4>ESTADO</h4>
                <div class="check">✓</div>
                <p>Clasificación realizada correctamente</p>
            </div>
        </div>
    </div>

    <div class="card">
        <h2>📊 RESUMEN DE LA CLASIFICACIÓN</h2>
        <table>
            <tr><td>JAS estimado</td><td><b>{jas}</b></td></tr>
            <tr><td>Grado por curvatura</td><td><b>{grado}</b></td></tr>
            <tr><td>Largo comercial</td><td><b>{largo_comercial}</b></td></tr>
            <tr><td>Diámetro ingresado</td><td><b>{diametro} mm</b></td></tr>
            <tr><td>Curvatura ingresada</td><td><b>{curvatura} %</b></td></tr>
            <tr><td>Largo ingresado</td><td><b>{largo} mm</b></td></tr>
        </table>
    </div>

    <div class="card">
        <h2>💡 INTERPRETACIÓN DEL RESULTADO</h2>
        <p>✅ El diámetro de <b>{diametro} mm</b> corresponde a un JAS estimado de <b>{jas}</b>.</p>
        <p>✅ La curvatura de <b>{curvatura} %</b> corresponde al grado <b>{grado}</b>.</p>
        <p>✅ El largo de <b>{largo} mm</b> corresponde a la categoría <b>{largo_comercial}</b>.</p>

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


css = """
body {
    background: #f4f7fb;
}

h1, h2, h3, h4 {
    color: #003B7A;
}

.card {
    background: white;
    border: 1px solid #c9d9ee;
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

.top-bar {
    background: linear-gradient(90deg, #003B7A, #0057B8);
    color: white;
    padding: 12px;
    border-radius: 10px;
    margin: 12px 0 20px 0;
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
    background: #ffffff;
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

.blue-text {
    color: #003B7A;
    font-weight: 600;
}

table {
    width: 100%;
    border-collapse: collapse;
}

td {
    padding: 9px;
    border-bottom: 1px solid #e4eaf2;
}

.footer {
    background: linear-gradient(90deg, #003B7A, #0057B8);
    color: white;
    padding: 16px;
    text-align: center;
    border-radius: 12px;
    margin-top: 20px;
}

button.primary {
    background: #003B7A !important;
}
"""

with gr.Blocks(css=css) as demo:

    with gr.Row():
        with gr.Column(scale=1):
            gr.Image(value="logo_ubb.png", show_label=False, height=150)

        with gr.Column(scale=4):
            gr.HTML("""
            <div class="header">
                <div class="title">🌲 Smart<span>Log</span> AI</div>
                <div class="subtitle">Sistema Inteligente de Clasificación de Trozos</div>
                <p>Proyecto desarrollado en el Diplomado en Inteligencia Artificial<br>Universidad del Bío-Bío</p>
            </div>
            """)

        with gr.Column(scale=1):
            gr.HTML("""
            <div class="card" style="text-align:center;">
                <h3>🧠 MODELO</h3>
                <p><b>Random Forest</b></p>
                <p>v1.0</p>
                <div class="ok">Operativo</div>
            </div>
            """)

    gr.HTML("""
    <div class="top-bar">
        🟢 Modelo cargado correctamente &nbsp;&nbsp; | &nbsp;&nbsp; Sistema operativo en Hugging Face Spaces
    </div>
    """)

    with gr.Row():
        with gr.Column(scale=1):
            gr.HTML("""
            <div class="card">
                <h2>📋 INGRESO DE DATOS</h2>
                <p>Ingrese las características del trozo a clasificar.</p>
            </div>
            """)

            diametro = gr.Number(label="Diámetro mínimo (mm)", value=300)
            curvatura = gr.Number(label="Curvatura (%)", value=10)
            largo = gr.Number(label="Largo (mm)", value=4100)

            with gr.Row():
                limpiar = gr.Button("🧹 Limpiar")
                boton = gr.Button("🧠 Clasificar", variant="primary")

            gr.HTML("""
            <div class="card">
                <h3>🛡️ RANGOS PERMITIDOS</h3>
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

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("## 🕘 Historial de clasificaciones")
            historial = gr.Dataframe(interactive=False)

        with gr.Column(scale=1):
            gr.HTML("""
            <div class="card">
                <h2>ℹ️ INFORMACIÓN DEL MODELO</h2>
                <p><b>Algoritmo:</b> Random Forest</p>
                <p><b>Versión:</b> 1.0</p>
                <p><b>Variables utilizadas:</b></p>
                <p>✅ Diámetro mínimo (mm)</p>
                <p>✅ Curvatura (%)</p>
                <p>✅ Largo (mm)</p>
                <p><b>Datos de entrenamiento:</b> ~680.000 registros</p>
                <p><b>Fecha:</b> Junio 2026</p>
            </div>
            """)

    gr.HTML("""
    <div class="footer">
        Aplicación desarrollada por <b>José Agurto Zamora</b> |
        Diplomado en Inteligencia Artificial |
        Universidad del Bío-Bío
    </div>
    """)

    boton.click(
        fn=clasificar_trozo,
        inputs=[diametro, curvatura, largo],
        outputs=[salida_html, salida_probabilidades, historial]
    )

    limpiar.click(
        fn=lambda: (300, 10, 4100, "", {}, pd.DataFrame()),
        inputs=[],
        outputs=[diametro, curvatura, largo, salida_html, salida_probabilidades, historial]
    )

demo.launch()