import gradio as gr

# Listado de tus aplicaciones organizadas por categoría
apps = [
    # BANCOS
    {"name": "Asistente Santander", "desc": "Análisis de movimientos mediante extracción de datos del PDF.", "url": "https://edchbarra111-Conciliacion-Santander.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Galicia", "desc": "Asistente para conciliación bancaria  del Banco Galicia.", "url": "https://edchbarra111-conciliaciones-galicia.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente BBVA", "desc": "Limpia, ordena, y clasifica movimientos bancarios del PDF.", "url": "https://edchbarra111-conciliacion-bancos.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Bco Patagonia", "desc": "Limpia, ordena, y clasifica movimientos bancarios del PDF.", "url": "https://edchbarra111-asistente-patagonia-2.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Credicoop", "desc": "Asistente para conciliación bancaria  del banco Credicoop.", "url": "https://edchbarra111-asistente-credicoop.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Provincia", "desc": "Asistente para conciliación bancaria  del Banco Provincia.", "url": "https://edchbarra111-extractos-provincia.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente ICBC", "desc": "Limpia, ordena, y clasifica movimientos bancarios del PDF.", "url": "https://edchbarra111-asistente-icbc.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente BNA", "desc": "Asistente para conciliación bancaria del Banco Nación.", "url": "https://edchbarra111-asistente-bna.hf.space", "cat": "Conciliaciones Bancos"},  
    {"name": "Asistente Macro", "desc": "Limpia, ordena, y clasifica movimientos bancarios del PDF", "url": "https://edchbarra111-asistente-Macro.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Supervielle", "desc": "Procesamiento de extractos Banco Supervielle.", "url": "https://edchbarra111-asistente-supervielle.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Supervielle | Version excel", "desc": "Procesa el excel del Banco Supervielle.", "url": "https://edchbarra111-movimientos-supervielle-v2.hf.space", "cat": "Conciliaciones Bancos"},
    {"name": "Asistente Ciudad", "desc": "Análisis de movimientos mediante extracción de datos del PDF.", "url": "https://edchbarra111-asistente-ciudad.hf.space", "cat": "Conciliaciones Bancos"},
    
    # IMPUESTOS / LABORAL
    {"name": "Mis Comprobantes ARCA", "desc": "Papel de trabajo para conciliar Mis comprobantes ARCA y SOS contador.", "url": "https://edchbarra111-MisCo-ventas.hf.space", "cat": "Impuestos"},
    {"name": "Compensaciones SCT", "desc": "Convierte en papel de trabajo archivo XLS de ARCA.", "url": "https://edchbarra111-compensaciones-sct.hf.space", "cat": "Impuestos"},
    {"name": "Auditoría F931", "desc": "Herramienta de auditoría para F.931.", "url": "https://edchbarra111-f931.hf.space", "cat": "Impuestos"},
    {"name": "Mis Facilidades ARCA", "desc": "Arma papel de trabajo con 3 PDF por plan de facilidades ARCA.", "url": "https://edchbarra111-PFP-borrador1.hf.space", "cat": "Impuestos"},
    {"name": "TC Amex", "desc": "Extrae impuestos y consumos del mes de la tarjeta.", "url": "https://edchbarra111-TC-amex.hf.space", "cat": "Impuestos"},
    {"name": "Prorrateo de sueldos", "desc": "Extrae impuestos y consumos del mes de la tarjeta.", "url": "https://edchbarra111-libro-ley.hf.space", "cat": "Impuestos"},
    
    # OTROS
    {"name": "Proficio Boletos", "desc": "Ordena la información de los boletos en tablas.", "url": "https://edchbarra111-proficiob.hf.space", "cat": "Otros"},
    {"name": "Control Liquidaciones", "desc": "Compara el resumen de liquidación con el borrador de 931.", "url": "https://edchbarra111-control_liquidaciones.hf.space", "cat": "Impuestos"},
    {"name": "Caja y Bancos ECO", "desc": "Extrae información del reporte contable de ECO.", "url": "https://edchbarra111-cajaybancos.hf.space", "cat": "Otros"},
    {"name": "PDF Clave", "desc": "Quita la contraseña y descarga el PDF limpio.", "url": "https://edchbarra111-pdf-clave.hf.space", "cat": "Otros"},
]

custom_css = """
/* ── Forzar fondo oscuro en toda la app, sin importar el tema del navegador ── */
body,
.gradio-container,
.gradio-container > .main,
footer,
gradio-app {
    background-color: #13131f !important;
    color: #f0f0f0 !important;
}

/* Eliminar fondo blanco de contenedores internos de Gradio */
.block, .prose, .gap, .wrap, .padding {
    background-color: transparent !important;
}

/* Títulos y párrafos en modo oscuro */
h1, h2, h3, p, span, label {
    color: #f0f0f0 !important;
}

/* ── Layout ── */
.container { max-width: 1200px; margin: auto; padding-top: 20px; }

.category-title { 
    margin-top: 30px; 
    padding-bottom: 10px; 
    border-bottom: 2px solid #ff9d00; 
    color: #f0f0f0 !important;
    font-size: 1.5em;
    font-weight: bold;
}

.gallery { 
    display: grid; 
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); 
    gap: 20px; 
    padding: 20px 0;
}

/* ── Tarjetas ── */
.card {
    border: 1px solid #333;
    border-radius: 12px;
    padding: 20px;
    background: #1e1e2e !important;
    transition: all 0.3s ease;
    box-shadow: 0 2px 4px rgba(0,0,0,0.3);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
.card:hover { 
    transform: translateY(-5px); 
    box-shadow: 0 10px 15px rgba(0,0,0,0.4);
    border-color: #ff9d00; 
}
.card h3 { margin: 0 0 10px 0; color: #f0f0f0 !important; font-size: 1.2em; }
.card p  { color: #a0a8b8 !important; font-size: 0.9em; margin-bottom: 20px; line-height: 1.4; flex-grow: 1; }

/* ── Botón ── */
.btn-link {
    display: block;
    text-align: center;
    background-color: #ff9d00 !important;
    color: #ffffff !important;
    padding: 10px;
    border-radius: 6px;
    text-decoration: none !important;
    font-weight: 600;
    transition: background 0.2s;
}
.btn-link:hover { background-color: #e68a00 !important; color: #ffffff !important; }
.btn-link:visited { color: #ffffff !important; }
"""

def get_html_content(category):
    html = '<div class="gallery">'
    for app in [a for a in apps if a['cat'] == category]:
        html += f"""
        <div class="card">
            <div>
                <h3>{app['name']}</h3>
                <p>{app['desc']}</p>
            </div>
            <a href="{app['url']}" target="_blank" class="btn-link">Acceder 🚀</a>
        </div>
        """
    html += '</div>'
    return html

with gr.Blocks(css=custom_css, title="Hub Contable - EB", theme=gr.themes.Base()) as demo:
    gr.Markdown("# 🏢 Panel de Herramientas - Conciliaciones y papeles de trabajo")
    gr.Markdown("Acceso a todas las aplicaciones de automatización impositiva/contable del estudio.")
    
    with gr.Column(elem_classes="container"):
        for category in ["Conciliaciones Bancos", "Impuestos", "Otros"]:
            gr.HTML(f'<div class="category-title">{category}</div>')
            gr.HTML(get_html_content(category))
    
    gr.Markdown("---")
    gr.Markdown("Automatización de procesos impositivos/contables.")

if __name__ == "__main__":
    demo.launch()