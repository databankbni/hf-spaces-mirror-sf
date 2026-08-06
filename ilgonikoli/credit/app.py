import gradio as gr
import pandas as pd
import numpy as np
from tensorflow.keras.models import load_model
import joblib
import shap
from groq import Groq
import os
import tempfile

# Modeli ve eğitimde kullanılan Scaler'ı yüklüyoruz
model = load_model("kredi_risk_modeli.keras")
scaler = joblib.load("scaler.joblib")

def predict(rev_util, age, num_30_59, debt_ratio, num_open_credit, num_90_late, num_real_estate, num_60_89):
    feature_names = [
        'RevolvingUtilizationOfUnsecuredLines', 'age', 
        'NumberOfTime30-59DaysPastDueNotWorse', 'DebtRatio',
        'NumberOfOpenCreditLinesAndLoans', 'NumberOfTimes90DaysLate', 
        'NumberRealEstateLoansOrLines', 'NumberOfTime60-89DaysPastDueNotWorse'
    ]
    
    input_data = pd.DataFrame([[
        rev_util, age, num_30_59, debt_ratio, num_open_credit, num_90_late, num_real_estate, num_60_89
    ]], columns=feature_names)
    
    input_scaled = scaler.transform(input_data)
    prob = float(model.predict(input_scaled, verbose=0)[0][0])
    risk_label = {"Riskli (Kredi Temerrüt)": prob, "Risksiz": 1.0 - prob}
    
    if prob > 0.5:
        # Groq API Key'i ayarlardan (Secrets) çekiyoruz
        groq_api_key = os.environ.get("GROQ_API_KEY")
        
        if not groq_api_key:
            return (
                risk_label, 
                "Sistem hatası: GROQ_API_KEY bulunamadı. Lütfen Space ayarlarına Secret ekleyin.", 
                "Sistem hatası: GROQ_API_KEY bulunamadı.",
                gr.update(visible=False),
                gr.update(visible=False)
            )
            
        try:
            background = np.zeros((1, 8))
            explainer = shap.KernelExplainer(model.predict, background)
            shap_values = explainer.shap_values(input_scaled)
            
            # Numpy format hatasını önlemek için array'i tamamen düzleştiriyoruz (flatten)
            shap_vals = np.array(shap_values).flatten()
            
            shap_text = f"Müşteri Risk Skoru: %{prob*100:.2f}\nKararı Etkileyen Faktörler (SHAP Değerleri):\n"
            for i, val in enumerate(shap_vals):
                shap_text += f"- {feature_names[i]}: {float(val):+.4f}\n"
                
            system_prompt = """Sen uzman bir banka kredi risk analisti ve müşteri ilişkileri uzmanısın.
Sana bir müşterinin kredi algoritması tarafından reddedilmesine sebep olan matematiksel SHAP değerlerini vereceğim.

Senden iki farklı metin üretmeni istiyorum:
1. İÇ DENETİM RAPORU: Banka içi denetçiler için, kararı en çok hangi faktörlerin (pozitif/negatif etki) etkilediğini anlatan kısa ve teknik bir risk analizi.
2. MÜŞTERİ BİLGİLENDİRME METNİ: Müşteriye gönderilmek üzere; başvurunun reddedildiğini belirten, son derece kibar, yasal olarak güvenli (kesin yargı barındırmayan) ve red sebeplerini SHAP skorlarından çıkarım yaparak çok nazikçe anlatan bir mektup.

Lütfen çıktını tam olarak şu formatta ver:
[İÇ DENETİM RAPORU]
(Rapor içeriği)
[MÜŞTERİ BİLGİLENDİRME METNİ]
(Müşteri içeriği)
"""
            user_message = f"Müşteriye ait model kararı açıklaması (SHAP değerleri):\n\n{shap_text}"
            
            # Groq Inference API Kullanımı
            client = Groq(api_key=groq_api_key)
            
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ]
            
            response = client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=messages,
                max_tokens=800,
                temperature=0.7
            )
            
            llm_output = response.choices[0].message.content
            
            clean_output = llm_output.replace("**", "").replace("[", "").replace("]", "")
            
            if "MÜŞTERİ BİLGİLENDİRME METNİ" in clean_output:
                parts = clean_output.split("MÜŞTERİ BİLGİLENDİRME METNİ")
                ic_denetim = parts[0].replace("İÇ DENETİM RAPORU", "").strip()
                musteri = parts[1].strip()
            else:
                ic_denetim = llm_output
                musteri = "LLM formatı beklenenden farklı döndü. Lütfen 'İç Denetim Raporu' kısmını inceleyin."
            
            # İndirilebilir dosyalar oluşturuyoruz (geçici dosya olarak kaydedilir)
            with tempfile.NamedTemporaryFile(delete=False, mode='w', suffix='.txt', encoding='utf-8') as f1:
                f1.write("--- İÇ DENETİM RAPORU ---\n\n" + ic_denetim)
                f1_path = f1.name
                
            with tempfile.NamedTemporaryFile(delete=False, mode='w', suffix='.txt', encoding='utf-8') as f2:
                f2.write("--- MÜŞTERİ BİLGİLENDİRME METNİ ---\n\n" + musteri)
                f2_path = f2.name
                
            return (
                risk_label, 
                ic_denetim, 
                musteri, 
                gr.update(value=f1_path, visible=True), 
                gr.update(value=f2_path, visible=True)
            )
            
        except Exception as e:
            return (
                risk_label, 
                f"Hata oluştu:\n{str(e)}", 
                "Rapor oluşturulamadı. (Ayarlara eklenen GROQ_API_KEY'in geçerli olduğundan emin olun)",
                gr.update(visible=False),
                gr.update(visible=False)
            )
            
    else:
        return (
            risk_label, 
            "Müşteri düşük riskli bulunduğu için iç denetim raporu üretilmedi.", 
            "Müşteri düşük riskli bulunduğu için red mektubu üretilmedi.",
            gr.update(visible=False),
            gr.update(visible=False)
        )


# Monochrome teması ile özel tasarım
with gr.Blocks(title="Yapay Zeka Destekli Kredi Risk ve Karar Açıklama Sistemi", theme=gr.themes.Monochrome()) as demo:
    gr.Markdown("# Kredi Risk Tahmin Modeli (Keras & Groq LLaMA-3)")
    gr.Markdown("Müşteri özelliklerini girerek kredi temerrüt riskini tahmin edebilirsiniz. Müşteri riskli bulunursa SHAP ve Groq API (LLaMA-3) devreye girerek çok hızlı bir şekilde otomatik karar raporları üretir.")
    
    with gr.Row():
        # Sol Taraf: Girdiler
        with gr.Column(scale=1):
            rev_util = gr.Number(label="Revolving Utilization Of Unsecured Lines", value=0.5)
            age = gr.Number(label="Age", precision=0, value=40)
            num_30_59 = gr.Number(label="Number Of Time 30-59 Days Past Due", precision=0, value=0)
            debt_ratio = gr.Number(label="Debt Ratio", value=0.3)
            num_open_credit = gr.Number(label="Number Of Open Credit Lines And Loans", precision=0, value=5)
            num_90_late = gr.Number(label="Number Of Times 90 Days Late", precision=0, value=0)
            num_real_estate = gr.Number(label="Number Real Estate Loans Or Lines", precision=0, value=1)
            num_60_89 = gr.Number(label="Number Of Time 60-89 Days Past Due", precision=0, value=0)
            
            predict_btn = gr.Button("Tahmin Et ve Raporla", variant="primary")
            
        # Sağ Taraf: Çıktılar ve İndirme Butonları
        with gr.Column(scale=1):
            risk_label = gr.Label(label="Tahmin Sonucu (Risk Olasılığı)")
            
            ic_denetim_out = gr.Textbox(label="İç Denetim Raporu (LLaMA-3)", lines=8)
            ic_denetim_btn = gr.DownloadButton("📥 İç Denetim Raporunu İndir", visible=False)
            
            musteri_out = gr.Textbox(label="Müşteri Bilgilendirme Metni (LLaMA-3)", lines=8)
            musteri_btn = gr.DownloadButton("📥 Müşteri Raporunu İndir", visible=False)

    # Butona tıklandığında predict fonksiyonu çalışacak
    predict_btn.click(
        fn=predict,
        inputs=[rev_util, age, num_30_59, debt_ratio, num_open_credit, num_90_late, num_real_estate, num_60_89],
        outputs=[risk_label, ic_denetim_out, musteri_out, ic_denetim_btn, musteri_btn]
    )

if __name__ == "__main__":
    demo.launch()
