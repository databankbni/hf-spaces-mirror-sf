import gradio as gr


def vki_hesapla(boy_cm, kilo_kg):
    if boy_cm <= 0 or kilo_kg <= 0:
        return "Lütfen boy ve kilo için geçerli (pozitif) değerler girin."

    boy_m = boy_cm / 100
    vki = kilo_kg / (boy_m ** 2)

    if vki < 18.5:
        kategori = "Zayıf"
    elif vki < 25:
        kategori = "Normal"
    elif vki < 30:
        kategori = "Fazla Kilolu"
    elif vki < 35:
        kategori = "Obez (1. Derece)"
    elif vki < 40:
        kategori = "Obez (2. Derece)"
    else:
        kategori = "Aşırı Obez (3. Derece)"

    return f"Vücut Kitle İndeksiniz: {vki:.1f}\nDurum: {kategori}"


with gr.Blocks(title="VKİ Hesaplayıcı") as demo:
    gr.Markdown("# 🧮 Vücut Kitle İndeksi (VKİ) Hesaplayıcı")
    gr.Markdown("Boyunuzu ve kilonuzu girin, VKİ değerinizi ve durumunuzu öğrenin.")

    with gr.Row():
        boy = gr.Number(label="Boy (cm)", value=170)
        kilo = gr.Number(label="Kilo (kg)", value=70)

    hesapla_btn = gr.Button("Hesapla", variant="primary")
    sonuc = gr.Textbox(label="Sonuç", lines=2)

    hesapla_btn.click(fn=vki_hesapla, inputs=[boy, kilo], outputs=sonuc)

    gr.Markdown(
        "**Kategoriler:** Zayıf (<18.5) · Normal (18.5–24.9) · "
        "Fazla Kilolu (25–29.9) · Obez (≥30)"
    )

    demo.launch()
