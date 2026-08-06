import gradio as gr
from collections import OrderedDict
from agents.data_agent import COTDataAgent
from agents.cot_agent import cot_extremes, debug_find_commodity_codes

# Globales Mapping (wird beim Start initialisiert)
COMMODITY_MAPPING = OrderedDict()

def build_commodity_dropdown_choices(df):
    cols = ["Market_and_Exchange_Names", "CFTC_Commodity_Code"]
    if not all(c in df.columns for c in cols):
        return [], OrderedDict()

    tmp = df[cols].drop_duplicates().dropna()
    tmp = tmp.sort_values("Market_and_Exchange_Names")
    mapping = OrderedDict()
    for _, row in tmp.iterrows():
        label = f"{row['Market_and_Exchange_Names']} | {row['CFTC_Commodity_Code']}"
        code = row["CFTC_Commodity_Code"]
        try:
            code_val = int(code)
        except Exception:
            code_val = str(code)
        mapping[label] = code_val
    return list(mapping.keys()), mapping

def init_dropdown():
    """
    Lädt die Daten einmal und baut das Dropdown-Mapping.
    Diese Funktion wird beim Start der UI aufgerufen, nicht beim Import.
    """
    global COMMODITY_MAPPING
    df = COTDataAgent().fetch()
    keys, mapping = build_commodity_dropdown_choices(df)
    COMMODITY_MAPPING = mapping
    return keys

def run_analysis(selected_label):
    """
    Führt die COT-Analyse für die ausgewählte Dropdown-Label aus.
    Erwartet als Input das Label 'Name | Code'.
    """
    if not COMMODITY_MAPPING:
        # Falls Mapping noch nicht initialisiert ist (sicherer Fallback)
        init_dropdown()
    if not selected_label:
        return "Keine Auswahl getroffen."
    code = COMMODITY_MAPPING.get(selected_label)
    if code is None:
        return "Ungültige Auswahl oder Mapping fehlt."
    df = COTDataAgent().fetch()
    return cot_extremes(df, code)

def run_debug(keyword):
    """
    Debug-Suche: findet Commodity-Codes anhand eines Keywords im Market-Namen.
    Wird nur auf Knopfdruck ausgeführt.
    """
    df = COTDataAgent().fetch()
    return debug_find_commodity_codes(df, keyword)

def create_ui():
    """
    Erzeugt die Gradio-UI. init_dropdown wird hier aufgerufen, also
    keine Ausgabe beim Modulimport.
    """
    with gr.Blocks() as demo:
        gr.Markdown("## COT Extrempositionen Analyse")

        # initial choices laden (erst beim UI-Aufbau)
        initial_choices = init_dropdown()

        dropdown = gr.Dropdown(
            choices=initial_choices,
            label="Commodity auswählen",
            value=initial_choices[0] if initial_choices else None
        )

        keyword_input = gr.Textbox(label="Debug Keyword (z.B. WHEAT)", value="WHEAT")
        debug_btn = gr.Button("Debug Suche")
        output = gr.Markdown()
        btn = gr.Button("Analyse starten")

        btn.click(run_analysis, inputs=dropdown, outputs=output)
        debug_btn.click(run_debug, inputs=keyword_input, outputs=output)

    return demo

if __name__ == "__main__":
    demo = create_ui()
    demo.launch(server_name="0.0.0.0", server_port=7860, share=False)
