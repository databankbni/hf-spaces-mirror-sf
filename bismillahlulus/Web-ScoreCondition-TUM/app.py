# =====================================================
# TRAFFIC CONDITION SCORER - APP
# Deploy ke Hugging Face Spaces (Compatible Gradio 4.0.0)
# =====================================================

import gradio as gr
import pickle
import re
import networkx as nx
from collections import Counter
from transformers import AutoTokenizer, AutoModelForTokenClassification, pipeline
import os
import pandas as pd
from datetime import datetime

# =====================================================
# KELAS TRAFFIC CONDITION SCORER
# =====================================================

class TrafficConditionScorer:
    def __init__(self, model_path):
        self.model_path = model_path
        self.tokenizer = None
        self.model = None
        self.ner_pipeline = None
        self.condition_scores = {}
        self.details = {}
        self._load_model()
    
    def _load_model(self):
        """Load model NER dari Hugging Face"""
        try:
            print(f"📂 Loading NER model from: {self.model_path}")
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_path)
            self.model = AutoModelForTokenClassification.from_pretrained(self.model_path)
            self.ner_pipeline = pipeline(
                "ner",
                model=self.model,
                tokenizer=self.tokenizer,
                aggregation_strategy="simple",
                device=-1
            )
            print(f"✅ Model NER loaded successfully!")
        except Exception as e:
            print(f"❌ Error loading model: {e}")
            raise
    
    def _is_valid_condition(self, entity):
        """Filter validasi kondisi"""
        entity = entity.strip().lower()
        if len(entity) < 4:
            return False
        words = entity.split()
        if all(len(w) <= 3 for w in words):
            return False
        if re.match(r"^[a-z]{1,3}$", words[0]):
            return False
        if re.search(r"[^\w\s]", entity):
            return False
        return True
    
    def extract_conditions(self, text):
        """Ekstrak kondisi dari teks menggunakan NER"""
        try:
            inputs = self.tokenizer(
                text,
                truncation=True,
                max_length=512,
                return_tensors="pt"
            )
            
            outputs = self.model(**inputs)
            logits = outputs.logits
            predictions = logits.argmax(dim=-1)
            tokens = self.tokenizer.convert_ids_to_tokens(inputs["input_ids"][0])
            
            entities = []
            current_entity = []
            
            for token, pred in zip(tokens, predictions[0]):
                label = self.model.config.id2label[pred.item()]
                
                if label.endswith("COND"):
                    clean_token = token.replace("##", "")
                    current_entity.append(clean_token)
                else:
                    if current_entity:
                        phrase = " ".join(current_entity)
                        if self._is_valid_condition(phrase):
                            entities.append(phrase)
                        current_entity = []
            
            if current_entity:
                phrase = " ".join(current_entity)
                if self._is_valid_condition(phrase):
                    entities.append(phrase)
            
            return list(set(e.lower() for e in entities))
        
        except Exception as e:
            print(f"Error extracting conditions: {e}")
            return []
    
    def _normalize_condition(self, entity):
        """Normalisasi kondisi ke kategori standar"""
        e = entity.lower().strip()
        
        if any(k in e for k in ["macet", "kemacetan", "tersend", "terhambat"]):
            return "macet", None
        if any(k in e for k in ["padat", "kepadatan"]):
            return "padat", None
        if any(k in e for k in ["kecelakaan", "tabrakan", "tumburan"]):
            return "kecelakaan", None
        if any(k in e for k in ["banjir", "genangan", "terendam"]):
            return "banjir", None
        if "longsor" in e:
            return "longsor", None
        if any(k in e for k in ["rusak", "kerusakan", "berlubang", "perbaikan"]):
            return "rusak", None
        if any(k in e for k in ["penutupan", "ditutup", "tutup jalan"]):
            return "penutupan", None
        if "pengalihan" in e or "dialihkan" in e:
            return "pengalihan", e.replace("pengalihan", "").strip()
        if "rekayasa" in e:
            detail = "contraflow" if "contr" in e else None
            return "rekayasa", detail
        if any(k in e for k in ["operasi", "razia"]):
            return "operasi", None
        
        return None, None
    
    def predict(self, text):
        """Prediksi skor kondisi dari teks"""
        conditions = self.extract_conditions(text)
        
        if not conditions:
            conditions = self._extract_keyword_fallback(text)
        
        if not conditions:
            return {
                "message": "Tidak ditemukan kondisi",
                "combined_score": 0.0,
                "found_conditions": []
            }
        
        scores = []
        found_conditions = []
        
        for cond in conditions:
            label, detail = self._normalize_condition(cond)
            if label and label in self.condition_scores:
                scores.append(self.condition_scores[label])
                found_conditions.append({
                    "condition": cond,
                    "normalized": label,
                    "score": self.condition_scores[label],
                    "detail": detail
                })
        
        if not scores:
            return {
                "message": "Tidak ada kondisi yang dikenali",
                "combined_score": 0.0,
                "found_conditions": found_conditions
            }
        
        combined_score = 1
        for s in scores:
            combined_score *= (1 - s)
        combined_score = 1 - combined_score
        
        return {
            "text": text,
            "found_conditions": found_conditions,
            "combined_score": round(combined_score, 4),
            "individual_scores": scores,
            "number_of_conditions": len(scores)
        }
    
    def _extract_keyword_fallback(self, text):
        """Fallback extraction menggunakan keyword matching"""
        text_lower = text.lower()
        conditions = []
        
        keywords = {
            'macet': ['macet', 'kemacetan', 'tersendat', 'terhambat', 'padat', 'kepadatan', 'merayap', 'antre', 'antrian'],
            'kecelakaan': ['kecelakaan', 'tabrakan', 'tumburan', 'rem blong', 'menabrak', 'ditabrak', 'tertabrak', 'korban', 'laka', 'laka lantas', 'tronton'],
            'banjir': ['banjir', 'genangan', 'terendam', 'meluap'],
            'longsor': ['longsor', 'tanah longsor', 'tanah bergerak', 'ambles'],
            'penutupan': ['penutupan', 'ditutup', 'tutup jalan', 'penutupan jalan'],
            'pengalihan': ['pengalihan', 'dialihkan', 'alih', 'arus dialihkan'],
            'rekayasa': ['rekayasa', 'contraflow', 'ganjil genap', 'satu arah'],
            'rusak': ['rusak', 'berlubang', 'kerusakan', 'perbaikan', 'diperbaiki', 'pengerjaan', 'pembangunan', 'pelebaran', 'proyek', 'overpass', 'flyover', 'roboh'],
            'operasi': ['operasi', 'razia', 'tilang', 'sanksi', 'penyitaan']
        }
        
        for category, words in keywords.items():
            if any(word in text_lower for word in words):
                conditions.append(category)
        
        return list(set(conditions))

# =====================================================
# LOAD MODEL
# =====================================================

USERNAME = "bismillahlulus"
NER_MODEL_PATH = f"{USERNAME}/ScoreCondition-TUM"

print("=" * 50)
print("🚦 TRAFFIC CONDITION SCORER")
print("=" * 50)

print("📂 Loading trained model from pickle file...")

try:
    with open('traffic_scorer_model.pkl', 'rb') as f:
        model_data = pickle.load(f)
    print("✅ Model data loaded successfully!")
except FileNotFoundError:
    print("❌ Error: traffic_scorer_model.pkl not found!")
    raise

print(f"📂 Loading NER model from: {NER_MODEL_PATH}")
scorer = TrafficConditionScorer(NER_MODEL_PATH)

scorer.condition_scores = model_data['condition_scores']
scorer.details = model_data['details']
scorer.model_path = model_data['model_path']

# Hapus kondisi yang tidak diinginkan
kondisi_dihapus = ['demonstrasi']
for kondisi in kondisi_dihapus:
    if kondisi in scorer.condition_scores:
        del scorer.condition_scores[kondisi]
    if kondisi in scorer.details:
        del scorer.details[kondisi]

print(f"\n✅ Model loaded successfully!")
print(f"📊 {len(scorer.condition_scores)} conditions available:")
print(f"   {list(scorer.condition_scores.keys())}")

# =====================================================
# LOAD SAMPLE DATA
# =====================================================

def load_sample_data():
    samples = []
    try:
        with open('sample_data.txt', 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and len(line) > 10:
                    samples.append(line)
    except FileNotFoundError:
        samples = [
            "Kecelakaan di tol menyebabkan kemacetan parah",
            "Banjir dan tanah longsor menutup akses jalan",
            "Rekayasa lalu lintas contraflow diberlakukan"
        ]
    return samples

SAMPLE_TEXTS = load_sample_data()
print(f"📋 Loaded {len(SAMPLE_TEXTS)} sample texts")

# =====================================================
# FUNGSI UTILITY
# =====================================================

def get_score_color(score):
    if score >= 0.7:
        return '#ff4444'
    elif score >= 0.4:
        return '#ffbb33'
    else:
        return '#00c851'

def get_score_label(score):
    if score >= 0.7:
        return '🔴 PARAH'
    elif score >= 0.4:
        return '🟡 SEDANG'
    else:
        return '🟢 RINGAN'

def get_score_icon(score):
    if score >= 0.7:
        return '🔴'
    elif score >= 0.4:
        return '🟡'
    else:
        return '🟢'

def get_score_badge(score):
    if score >= 0.7:
        return '<span style="background-color:#ff4444; color:white; padding:4px 10px; border-radius:12px; font-size:12px; font-weight:bold;">PARAH</span>'
    elif score >= 0.4:
        return '<span style="background-color:#ffbb33; color:#333; padding:4px 10px; border-radius:12px; font-size:12px; font-weight:bold;">SEDANG</span>'
    else:
        return '<span style="background-color:#00c851; color:white; padding:4px 10px; border-radius:12px; font-size:12px; font-weight:bold;">RINGAN</span>'

# =====================================================
# FUNGSI PREDIKSI
# =====================================================

def analyze_text(text):
    if not text or text.strip() == "":
        return """
        <div style="text-align:center; padding:40px; background-color:#2a2a2a; border-radius:10px; border:1px solid #444;">
            <h3 style="color:#ffbb33;">⚠️ Silakan masukkan teks terlebih dahulu</h3>
            <p style="color:#888;">Ketik atau tempel teks kondisi lalu lintas di atas</p>
        </div>
        """, None
    
    result = scorer.predict(text)
    
    if result.get('message'):
        return f"""
        <div style="text-align:center; padding:30px; background-color:#2a2a2a; border-radius:10px; border:1px solid #444;">
            <h3 style="color:#ffbb33;">ℹ️ {result['message']}</h3>
        </div>
        """, None
    
    found_conditions = result.get('found_conditions', [])
    combined_score = result.get('combined_score', 0.0)
    
    score_color = get_score_color(combined_score)
    score_badge = get_score_badge(combined_score)
    icon = get_score_icon(combined_score)
    
    output = f"""
    <div style="background: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%); padding:25px; border-radius:12px; border:1px solid #444;">
        
        <!-- Skor Utama -->
        <div style="text-align:center; padding:20px; background-color:#1a1a1a; border-radius:10px; border:1px solid #333; margin-bottom:20px;">
            <h2 style="color:#ccc; margin:0;">Skor Kondisi Gabungan</h2>
            <div style="font-size:48px; font-weight:bold; color:{score_color}; margin:10px 0;">
                {icon} {combined_score:.4f}
            </div>
            <div>{score_badge}</div>
            <div style="margin-top:10px; color:#888; font-size:14px;">
                {len(found_conditions)} kondisi terdeteksi
            </div>
        </div>
        
        <!-- Progress Bar -->
        <div style="background-color:#333; border-radius:10px; height:12px; margin:15px 0; overflow:hidden;">
            <div style="width:{combined_score*100:.0f}%; background: linear-gradient(90deg, #00c851, #ffbb33, #ff4444); height:100%; border-radius:10px;"></div>
        </div>
        <div style="display:flex; justify-content:space-between; color:#888; font-size:12px; margin-bottom:20px;">
            <span>🟢 RINGAN</span>
            <span>🟡 SEDANG</span>
            <span>🔴 PARAH</span>
        </div>
        
        <hr style="border-color:#444; margin:20px 0;">
        
        <!-- Detail Kondisi -->
        <h3 style="color:#fff;">🚦 Kondisi Ditemukan</h3>
    """
    
    if found_conditions:
        for i, cond in enumerate(found_conditions, 1):
            score = cond['score']
            color = get_score_color(score)
            icon_cond = get_score_icon(score)
            label = get_score_label(score)
            
            output += f"""
            <div style="background-color:#1a1a1a; padding:12px 15px; border-radius:8px; border-left:4px solid {color}; margin:8px 0;">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div>
                        <span style="font-weight:bold; color:#fff;">{i}. {cond['normalized'].upper()}</span>
                        <span style="color:#888; font-size:13px; margin-left:10px;">{icon_cond} {label}</span>
                    </div>
                    <span style="color:{color}; font-weight:bold;">{cond['score']:.3f}</span>
                </div>
                <div style="color:#aaa; font-size:13px; margin-top:4px;">
                    "{cond['condition']}"
                    {f"<br>📌 Detail: {cond['detail']}" if cond.get('detail') else ""}
                </div>
            </div>
            """
    else:
        output += '<p style="color:#888;">Tidak ada kondisi yang dikenali.</p>'
    
    output += """
    </div>
    """
    
    return output, result

def analyze_batch():
    """Fungsi untuk menganalisis semua sample data dengan prioritas"""
    results = []
    
    for i, text in enumerate(SAMPLE_TEXTS, 1):
        result = scorer.predict(text)
        combined_score = result.get('combined_score', 0.0)
        found = len(result.get('found_conditions', []))
        conditions_list = [c['normalized'] for c in result.get('found_conditions', [])]
        
        text_display = text[:120] + "..." if len(text) > 120 else text
        
        results.append({
            "no_original": i,
            "text": text_display,
            "text_full": text,
            "score": combined_score,
            "conditions_count": found,
            "conditions_detail": ", ".join(conditions_list) if conditions_list else "-",
            "result": result
        })
    
    sorted_results = sorted(results, key=lambda x: x['score'], reverse=True)
    
    for rank, item in enumerate(sorted_results, 1):
        item['priority'] = rank
    
    # Hitung statistik
    scores = [r['score'] for r in sorted_results]
    total_samples = len(results)
    avg_score = sum(scores) / len(scores) if scores else 0
    max_score = max(scores) if scores else 0
    min_score = min(scores) if scores else 0
    total_detected = sum(1 for r in sorted_results if r['conditions_detail'] != '-')
    
    # Buat HTML
    html_content = f"""
    <div style="font-family: Arial, sans-serif; max-width: 1200px; margin: 0 auto; color: #ffffff;">
        
        <!-- Header -->
        <div style="background: linear-gradient(135deg, #1a1a1a 0%, #2a2a2a 100%); padding:25px; border-radius:12px; border:1px solid #444; margin-bottom:20px;">
            <h2 style="color:#fff; margin:0;">📊 HASIL ANALISIS BATCH</h2>
            <p style="color:#888;">{total_samples} sample dianalisis • {datetime.now().strftime('%d %B %Y, %H:%M')}</p>
        </div>
        
        <!-- Statistik Cards -->
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap:15px; margin-bottom:20px;">
            <div style="background-color:#1a1a1a; padding:20px; border-radius:10px; border:1px solid #333; text-align:center;">
                <div style="font-size:28px; font-weight:bold; color:#00c851;">{avg_score:.4f}</div>
                <div style="color:#888; font-size:13px;">📈 Rata-rata Skor</div>
            </div>
            <div style="background-color:#1a1a1a; padding:20px; border-radius:10px; border:1px solid #333; text-align:center;">
                <div style="font-size:28px; font-weight:bold; color:#ff4444;">{max_score:.4f}</div>
                <div style="color:#888; font-size:13px;">⬆ Skor Tertinggi</div>
            </div>
            <div style="background-color:#1a1a1a; padding:20px; border-radius:10px; border:1px solid #333; text-align:center;">
                <div style="font-size:28px; font-weight:bold; color:#00c851;">{min_score:.4f}</div>
                <div style="color:#888; font-size:13px;">⬇ Skor Terendah</div>
            </div>
            <div style="background-color:#1a1a1a; padding:20px; border-radius:10px; border:1px solid #333; text-align:center;">
                <div style="font-size:28px; font-weight:bold; color:#ffbb33;">{total_detected}</div>
                <div style="color:#888; font-size:13px;">✅ Kondisi Terdeteksi</div>
            </div>
        </div>
        
        <h3 style="color:#fff;">🏆 PRIORITAS KONDISI (1 = TERTINGGI / TERPARAH)</h3>
        
        <!-- Tabel Prioritas -->
        <div style="overflow-x:auto; background-color:#1a1a1a; border-radius:10px; border:1px solid #444; margin-bottom:20px;">
            <table style="width:100%; border-collapse:collapse; font-size:14px; color:#fff;">
                <thead>
                    <tr style="background-color:#333;">
                        <th style="padding:12px; border-bottom:2px solid #555; text-align:center; width:8%;">#</th>
                        <th style="padding:12px; border-bottom:2px solid #555; text-align:center; width:12%;">Skor</th>
                        <th style="padding:12px; border-bottom:2px solid #555; text-align:center; width:20%;">Kondisi</th>
                        <th style="padding:12px; border-bottom:2px solid #555; text-align:left; width:60%;">Teks</th>
                    </tr>
                </thead>
                <tbody>
    """
    
    for item in sorted_results:
        score = item['score']
        color = get_score_color(score)
        icon = get_score_icon(score)
        
        status = '✅' if item['conditions_detail'] != '-' else '❌'
        text_safe = item['text'].replace('<', '&lt;').replace('>', '&gt;')
        kondisi_safe = item['conditions_detail'].replace('<', '&lt;').replace('>', '&gt;')
        
        row_bg = '#1a1a1a' if item['priority'] % 2 == 1 else '#222222'
        
        html_content += f"""
            <tr style="background-color:{row_bg}; border-bottom:1px solid #333;">
                <td style="padding:10px; border:1px solid #333; text-align:center; font-weight:bold;">{item['priority']}</td>
                <td style="padding:10px; border:1px solid #333; text-align:center; font-weight:bold; color:{color};">{icon} {item['score']:.4f}</td>
                <td style="padding:10px; border:1px solid #333; text-align:center;">{status} {kondisi_safe}</td>
                <td style="padding:10px; border:1px solid #333; text-align:left;">{text_safe}</td>
            </tr>
        """
    
    html_content += """
                </tbody>
            </table>
        </div>
        
        <hr style="border-color:#444; margin:20px 0;">
        <h3 style="color:#fff;">📋 DETAIL LENGKAP PER SAMPLE</h3>
    """
    
    # Detail per sample
    for item in sorted_results:
        result = item['result']
        found_conditions = result.get('found_conditions', [])
        score = item['score']
        color = get_score_color(score)
        icon = get_score_icon(score)
        
        text_full_safe = item['text_full'].replace('<', '&lt;').replace('>', '&gt;')
        
        status_badge = '✅ <span style="color:#00c851;">Terdeteksi</span>' if item['conditions_detail'] != '-' else '❌ <span style="color:#ff4444;">Tidak Ada</span>'
        
        html_content += f"""
        <div style="background-color:#1a1a1a; padding:20px; margin:15px 0; border-radius:10px; border:1px solid #444; border-left:4px solid {color};">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
                <div>
                    <span style="font-weight:bold; color:#fff; font-size:16px;">🏅 PRIORITAS #{item['priority']}</span>
                    <span style="color:#888; margin-left:10px;">| Sample #{item['no_original']}</span>
                    <span style="margin-left:15px;">{status_badge}</span>
                </div>
                <span style="color:{color}; font-weight:bold; font-size:18px;">{icon} {item['score']:.4f}</span>
            </div>
            <div style="margin-top:10px; color:#aaa; font-size:14px;">
                <b style="color:#fff;">📝 Teks:</b> {text_full_safe}
            </div>
            <div style="margin-top:8px; color:#888; font-size:13px;">
                <b style="color:#fff;">📌 Jumlah Kondisi:</b> {item['conditions_count']}
            </div>
        """
        
        if found_conditions:
            html_content += '<div style="margin-top:10px;"><b style="color:#fff;">🚦 Kondisi Ditemukan:</b></div><ul style="color:#fff; margin:5px 0;">'
            for cond in found_conditions:
                cond_score = cond['score']
                cond_color = get_score_color(cond_score)
                cond_icon = get_score_icon(cond_score)
                
                html_content += f"<li style='color:#ddd;'>{cond_icon} <b>{cond['normalized'].upper()}</b> <span style='color:{cond_color};'>({cond['score']:.3f})</span>"
                if cond.get('detail'):
                    html_content += f" - Detail: {cond['detail']}"
                html_content += "</li>"
            html_content += "</ul>"
        else:
            html_content += """
            <div style="margin-top:10px; color:#888;">
                <b style="color:#ffbb33;">⚠️ Tidak ada kondisi yang terdeteksi.</b>
                <div style="font-size:12px; margin-top:5px;">💡 Teks tidak mengandung kata kunci kondisi lalu lintas</div>
            </div>
            """
        
        html_content += "</div>"
    
    html_content += "</div>"
    
    return html_content, [r['result'] for r in sorted_results]

# =====================================================
# APLIKASI GRADIO
# =====================================================

examples = [
    "Kecelakaan di tol menyebabkan kemacetan parah dan padat merayap",
    "Banjir dan tanah longsor menyebabkan penutupan akses jalan",
    "Rekayasa lalu lintas contraflow diberlakukan",
    "Jalan normal lancar tidak ada gangguan",
    "Macet total di pintu tol karena banjir"
]

# CSS untuk tampilan dark
custom_css = """
.gradio-container {
    max-width: 1200px !important;
    margin: auto !important;
    background-color: #1a1a1a !important;
    padding: 20px !important;
}
body {
    background-color: #1a1a1a !important;
}
h1, h2, h3, h4, h5 {
    color: #ffffff !important;
}
p, label, span, div {
    color: #ffffff !important;
}
.gr-box {
    background-color: #2a2a2a !important;
    border: 1px solid #444444 !important;
    border-radius: 12px !important;
    padding: 20px !important;
}
.gr-tabs {
    background-color: #2a2a2a !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}
.tab-nav {
    background-color: #333333 !important;
    border-bottom: 2px solid #444444 !important;
    padding: 8px !important;
}
.tab-nav button {
    background-color: transparent !important;
    color: #888 !important;
    border: none !important;
    padding: 10px 20px !important;
    font-size: 15px !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
}
.tab-nav button:hover {
    background-color: #444 !important;
    color: #fff !important;
}
.tab-nav button.selected {
    background-color: #007bff !important;
    color: white !important;
}
button {
    background-color: #444444 !important;
    color: #ffffff !important;
    border: 1px solid #555555 !important;
    border-radius: 8px !important;
    padding: 10px 20px !important;
    font-weight: 600 !important;
    cursor: pointer !important;
}
button.primary {
    background: linear-gradient(135deg, #007bff 0%, #0056b3 100%) !important;
    color: white !important;
    border: none !important;
}
button.primary:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 4px 15px rgba(0,123,255,0.4) !important;
}
button.secondary {
    background-color: #333 !important;
    border: 1px solid #555 !important;
}
button.secondary:hover {
    background-color: #444 !important;
}
input, textarea {
    background-color: #2a2a2a !important;
    border: 1px solid #555555 !important;
    color: #ffffff !important;
    border-radius: 8px !important;
    padding: 12px !important;
    font-size: 14px !important;
}
input:focus, textarea:focus {
    border-color: #007bff !important;
    outline: none !important;
    box-shadow: 0 0 0 3px rgba(0,123,255,0.2) !important;
}
label {
    color: #ffffff !important;
    font-weight: 600 !important;
}
.gr-markdown {
    color: #ffffff !important;
}
.gr-markdown h1, .gr-markdown h2, .gr-markdown h3 {
    color: #ffffff !important;
}
.gr-markdown p {
    color: #cccccc !important;
}
::-webkit-scrollbar {
    width: 8px;
    background: #2a2a2a;
}
::-webkit-scrollbar-thumb {
    background: #555555;
    border-radius: 4px;
}
::-webkit-scrollbar-thumb:hover {
    background: #666666;
}
@media (max-width: 768px) {
    .gradio-container {
        padding: 10px !important;
    }
    .tab-nav button {
        padding: 8px 12px !important;
        font-size: 13px !important;
    }
}
"""

# Create interface (tanpa theme agar kompatibel)
with gr.Blocks(css=custom_css) as demo:
    gr.Markdown("""
    # 🚦 Traffic Condition Scorer
    
    ### 📋 Analisis Skor Kondisi Lalu Lintas dengan AI
    
    Aplikasi ini menggunakan **NER** (Named Entity Recognition) dan **TextRank** 
    untuk menganalisis dan memberikan skor kondisi lalu lintas dari teks berita atau laporan.
    
    ---
    """)
    
    with gr.Tab("📝 Single Analysis"):
        with gr.Row():
            with gr.Column(scale=3):
                text_input = gr.Textbox(
                    label="✏️ Masukkan Teks Kondisi Lalu Lintas",
                    placeholder="Contoh: 'Kecelakaan di tol menyebabkan kemacetan parah'",
                    lines=4
                )
                with gr.Row():
                    submit_btn = gr.Button("🔍 Analisis", variant="primary")
                    clear_btn = gr.Button("🗑️ Clear", variant="secondary")
            
            with gr.Column(scale=2):
                gr.Markdown("""
                ### 💡 Contoh Cepat
                Klik salah satu contoh di bawah untuk mencoba:
                """)
                for ex in examples:
                    gr.Button(ex, size="sm", variant="secondary").click(
                        fn=lambda x=ex: x,
                        outputs=text_input
                    )
        
        with gr.Row():
            output_text = gr.HTML(label="")
            output_json = gr.JSON(label="📄 Data Mentah", visible=False)
        
        submit_btn.click(
            fn=analyze_text,
            inputs=text_input,
            outputs=[output_text, output_json]
        )
        
        clear_btn.click(
            fn=lambda: ("", None),
            outputs=[text_input, output_text]
        )
    
    with gr.Tab("📊 Batch Analysis"):
        gr.Markdown("""
        ### 📊 Analisis Semua Sample Data dengan Prioritas
        
        Klik tombol di bawah untuk menganalisis semua sample data validasi.
        **Hasil akan diurutkan berdasarkan skor tertinggi (prioritas 1 = terparah)**
        """)
        
        with gr.Row():
            batch_btn = gr.Button("🚀 Analisis Semua Sample", variant="primary")
        
        with gr.Row():
            batch_output = gr.HTML(label="")
            batch_json = gr.JSON(label="📄 Data Mentah", visible=False)
        
        batch_btn.click(
            fn=analyze_batch,
            inputs=[],
            outputs=[batch_output, batch_json]
        )
    
    with gr.Tab("ℹ️ About"):
        gr.Markdown("""
        ### Tentang Aplikasi Ini
        
        **Traffic Condition Scorer** adalah aplikasi berbasis AI untuk menganalisis kondisi lalu lintas dari teks.
        
        #### 🚀 Teknologi yang Digunakan:
        - **NER (Named Entity Recognition)**: Mengekstrak entitas kondisi dari teks
        - **TextRank**: Menentukan prioritas kondisi berdasarkan graph algorithm
        - **Gradio**: Framework untuk antarmuka web interaktif
        - **Transformers**: Library Hugging Face untuk model NLP
        
        #### 🎯 Skor dan Interpretasi:
        | Skor | Kategori | Interpretasi |
        |------|----------|--------------|
        | 0.7 - 1.0 | 🔴 PARAH | Kondisi lalu lintas sangat buruk |
        | 0.4 - 0.7 | 🟡 SEDANG | Kondisi lalu lintas cukup padat |
        | 0.0 - 0.4 | 🟢 RINGAN | Kondisi lalu lintas relatif lancar |
        
        #### 👤 Author:
        Dibuat dengan ❤️ untuk analisis kondisi lalu lintas di Indonesia.
        
        ---
        **🔗 Link Model NER:** [bismillahlulus/ScoreCondition-TUM](https://huggingface.co/bismillahlulus/ScoreCondition-TUM)
        """)

# =====================================================
# JALANKAN APLIKASI
# =====================================================

if __name__ == "__main__":
    demo.launch(share=True)