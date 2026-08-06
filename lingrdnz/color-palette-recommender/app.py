"""
Sistem Rekomendasi Palet Warna - GUI Demo
lingrdnz | DistilBERT + CVAE + Harmoni Warna
"""

import os
import re
import colorsys
import numpy as np
import torch
import torch.nn as nn
import gradio as gr
from huggingface_hub import hf_hub_download
from transformers import DistilBertTokenizer, DistilBertModel, pipeline as hf_pipeline

# ============================================================
# KONFIGURASI
# ============================================================

HF_MODEL_REPO = os.environ.get("HF_MODEL_REPO", "lingrdnz/color-palette-model")
SEED = None

# CATATAN PENTING (konsistensi evaluasi vs demo):
# Evaluasi di NB4 dijalankan pada temperature = 0.8 (dari cvae_config.json).
# GUI ini sengaja memakai 1.0 supaya variasi warna sedikit lebih kaya untuk
# dicoba pengguna. Konsekuensinya: palet di demo bisa sedikit berbeda dari
# angka yang dilaporkan di Bab 4. Perbedaan ini disebut eksplisit di skripsi.
TEMPERATURE = 1.0

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# Hyperparameter CVAE (sesuai NB3)
RGB_DIM = 3
COND_DIM = 768
HIDDEN_DIM = 128
LATENT_DIM = 128

HARMONIES = ["analogous", "complementary", "tetradic", "monochromatic"]

# BATAS JUMLAH KATA INPUT
MIN_WORDS = 1
MAX_WORDS = 40

# ============================================================
# MODEL CLASSES (sesuai NB2 dan NB3)
# ============================================================

class DistilBertColorEmbedder(nn.Module):
    def __init__(self, pretrained="distilbert-base-uncased"):
        super().__init__()
        self.distilbert = DistilBertModel.from_pretrained(pretrained)
        self.regressor = nn.Sequential(
            nn.Linear(768, 512), nn.LayerNorm(512), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(512, 256), nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(256, 3), nn.Sigmoid(),
        )

    @torch.no_grad()
    def get_embedding(self, input_ids, attention_mask):
        out = self.distilbert(input_ids=input_ids, attention_mask=attention_mask)
        return out.last_hidden_state[:, 0, :]


class CVAEEncoder(nn.Module):
    def __init__(self, rgb_dim=3, cond_dim=768, hidden_dim=128, latent_dim=128):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(rgb_dim + cond_dim, hidden_dim), nn.LayerNorm(hidden_dim),
            nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim // 2), nn.ReLU(),
        )
        self.fc_mu = nn.Linear(hidden_dim // 2, latent_dim)
        self.fc_log_var = nn.Linear(hidden_dim // 2, latent_dim)
    # Encoder hanya dipakai saat training (NB3). Di GUI tidak dipanggil,
    # tapi tetap didefinisikan supaya kunci bobot di cvae_final.pt cocok
    # saat load_state_dict.


class CVAEDecoder(nn.Module):
    def __init__(self, latent_dim=128, cond_dim=768, hidden_dim=128, rgb_dim=3):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(latent_dim + cond_dim, hidden_dim // 2), nn.ReLU(),
            nn.Linear(hidden_dim // 2, hidden_dim), nn.LayerNorm(hidden_dim),
            nn.ReLU(), nn.Dropout(0.1),
            nn.Linear(hidden_dim, rgb_dim), nn.Sigmoid(),
        )

    def forward(self, z, cond):
        return self.net(torch.cat([z, cond], dim=-1))


class CVAE(nn.Module):
    def __init__(self, rgb_dim=3, cond_dim=768, hidden_dim=128, latent_dim=128):
        super().__init__()
        self.encoder = CVAEEncoder(rgb_dim, cond_dim, hidden_dim, latent_dim)
        self.decoder = CVAEDecoder(latent_dim, cond_dim, hidden_dim, rgb_dim)
        self.latent_dim = latent_dim

    @torch.no_grad()
    def generate_single(self, cond, temperature=TEMPERATURE):
        # Ambil titik acak z dari sebaran normal (dikali temperature untuk
        # mengatur seberapa beragam), lalu decoder mengubahnya jadi 1 warna.
        # Encoder tidak dipakai di sini karena tujuannya membuat warna baru.
        self.eval()
        z = torch.randn(cond.shape[0], self.latent_dim).to(cond.device) * temperature
        return self.decoder(z, cond).clamp(0, 1)


# ============================================================
# LOAD MODELS
# ============================================================

print("Loading translator (Helsinki-NLP/opus-mt-id-en)...")
translator = hf_pipeline(
    "translation",
    model="Helsinki-NLP/opus-mt-id-en",
    device=0 if torch.cuda.is_available() else -1,
)

print(f"Downloading model weights from {HF_MODEL_REPO}...")
try:
    distilbert_weights = hf_hub_download(HF_MODEL_REPO, "distilbert_finetuned.pt")
    cvae_weights = hf_hub_download(HF_MODEL_REPO, "cvae_final.pt")
except Exception as e:
    print(f"HF Hub download failed: {e}. Trying local fallback...")
    distilbert_weights = "models/distilbert_finetuned.pt"
    cvae_weights = "models/cvae_final.pt"

print("Loading tokenizer (distilbert-base-uncased, public)...")
# Tokenizer vocab DistilBERT base tidak berubah saat fine-tuning, jadi
# load langsung dari HF public model -- tidak perlu upload tokenizer custom
tokenizer = DistilBertTokenizer.from_pretrained("distilbert-base-uncased")

print("Loading DistilBERT...")
distilbert_model = DistilBertColorEmbedder().to(DEVICE)
distilbert_model.load_state_dict(torch.load(distilbert_weights, map_location=DEVICE))
distilbert_model.eval()

print("Loading CVAE...")
cvae_model = CVAE(RGB_DIM, COND_DIM, HIDDEN_DIM, LATENT_DIM).to(DEVICE)
cvae_model.load_state_dict(torch.load(cvae_weights, map_location=DEVICE))
cvae_model.eval()

print("Semua model berhasil di-load!")


# ============================================================
# PIPELINE INFERENSI
# ============================================================

def preprocessing_teks(teks):
    # Sama persis dengan preprocessing di NB1/NB4: huruf kecil + buang
    # selain huruf + rapikan spasi. Harus identik supaya teks yang masuk
    # ke DistilBERT diperlakukan sama seperti saat training.
    teks = teks.casefold()
    teks = re.sub(r"[^a-z\s]", " ", teks)
    return re.sub(r"\s+", " ", teks).strip()


def validate_word_count(text):
    """Cek jumlah kata pada teks mentah (sebelum translasi/preprocessing).
    Mengembalikan (valid, jumlah_kata, pesan_error)."""
    jumlah_kata = len(text.strip().split())
    if jumlah_kata < MIN_WORDS:
        return False, jumlah_kata, (
            f"Deskripsi terlalu pendek ({jumlah_kata} kata). "
            f"Minimum {MIN_WORDS} kata agar makna teks dapat dipahami sistem."
        )
    if jumlah_kata > MAX_WORDS:
        return False, jumlah_kata, (
            f"Deskripsi terlalu panjang ({jumlah_kata} kata). "
            f"Maksimum {MAX_WORDS} kata, karena sistem dilatih pada deskripsi singkat "
            f"(rata-rata 24 kata)."
        )
    return True, jumlah_kata, ""


def is_indonesian(text):
    # Deteksi bahasa sederhana berbasis kata penanda. Ini heuristik demo,
    # bukan pendeteksi bahasa sungguhan.
    # Catatan keterbatasan: kata seperti "modern" muncul di Indonesia DAN
    # Inggris, jadi input Inggris yang memuatnya bisa salah terdeteksi
    # sebagai Indonesia. Untuk input campuran/ambigu, hasil terjemahan
    # mungkin tidak ideal.
    text_lower = text.lower()

    id_markers = [
        " yang ", " dan ", " untuk ", " dengan ", " atau ", " adalah ",
        " tidak ", "aplikasi", "desain", "warna", "merek", "modern",
        "tenang", "hangat", "lembut", "ceria", "mewah", "elegan",
        "minimalis", "tradisional", "profesional", "terpercaya", "segar",
    ]

    return any(m in text_lower for m in id_markers)


def translate_id_to_en(text_id):
    try:
        return translator(text_id, max_length=128)[0]["translation_text"]
    except Exception as e:
        print(f"Translation error: {e}")
        return text_id


def teks_to_embedding(text_en):
    enc = tokenizer(
        preprocessing_teks(text_en),
        max_length=128, padding="max_length", truncation=True, return_tensors="pt",
    )
    return distilbert_model.get_embedding(
        enc["input_ids"].to(DEVICE), enc["attention_mask"].to(DEVICE)
    )


def rgb_to_hsl(rgb):
    h, l, s = colorsys.rgb_to_hls(float(rgb[0]), float(rgb[1]), float(rgb[2]))
    return h * 360, s, l


def hsl_to_rgb(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360, l, s)
    return np.array([r, g, b]).clip(0, 1)


def derive_palette(rgb_main, harmony="analogous"):
    """Ubah 1 warna utama jadi 5 warna palet (teori harmoni Itten).
    PENTING: fungsi ini HARUS identik dengan derive_palette di NB4 & NB5,
    karena angka evaluasi (Delta E) di NB4 dihitung dengan aturan ini. Kalau
    GUI memakai aturan berbeda, palet yang dilihat pengguna bukan palet yang
    dievaluasi di skripsi.
    Cara berpikir:
    - Hue (h)        = posisi di roda warna (0-360 derajat)
    - Saturation (s) = sepekat apa warnanya
    - Lightness (l)  = seterang apa warnanya
    Skema harmoni hanya memutar hue; saturasi & lightness dijaga di rentang
    nyaman supaya tidak terlalu pucat/gelap.
    """
    h, s, l = rgb_to_hsl(rgb_main)
    s_use = max(s, 0.35)                    # lantai saturasi 0.35 (SAMA dgn NB4/NB5)
    l_use = float(np.clip(l, 0.25, 0.75))   # lightness dijaga: tidak nyaris hitam/putih
    up = lambda d=0.18: min(l_use + d, 0.88)      # tint  = versi lebih terang
    down = lambda d=0.18: max(l_use - d, 0.18)    # shade = versi lebih gelap

    if harmony == "analogous":
        # Hue bertetangga (-30, 0, +30) + tint & shade dari hue utama.
        palette_hsl = [
            ((h - 30) % 360, s_use, l_use),
            (h, s_use, l_use),
            ((h + 30) % 360, s_use, l_use),
            (h, s_use, up()),
            (h, s_use, down()),
        ]
    elif harmony == "complementary":
        # Hue utama + lawannya (180 derajat). SAMA DGN NB4/NB5:
        # utama dapat 3 slot (base + tint + shade), komplemen 2 slot (base + tint).
        hc = (h + 180) % 360
        palette_hsl = [
            (h, s_use, l_use),
            (h, s_use, up()),
            (h, s_use, down()),
            (hc, s_use, l_use),
            (hc, s_use, up()),
        ]
    elif harmony == "tetradic":
        # Empat hue inti (dua pasang komplemen) + 1 tint utama.
        h2, h3, h4 = (h + 60) % 360, (h + 180) % 360, (h + 240) % 360
        palette_hsl = [
            (h, s_use, l_use),
            (h2, s_use, l_use),
            (h3, s_use, l_use),
            (h4, s_use, l_use),
            (h, s_use, up()),
        ]
    elif harmony == "monochromatic":
        # Satu hue; variasi dari lightness + saturasi yang diturunkan
        # SUBTRAKTIF (-0.15 / -0.30, lantai 0.20 / 0.10). SAMA DGN NB4/NB5.
        palette_hsl = [
            (h, s_use, max(l_use - 0.20, 0.15)),
            (h, s_use, max(l_use - 0.10, 0.25)),
            (h, s_use, l_use),
            (h, max(s_use - 0.15, 0.20), min(l_use + 0.12, 0.82)),
            (h, max(s_use - 0.30, 0.10), min(l_use + 0.24, 0.92)),
        ]
    else:
        raise ValueError(f"Skema tidak dikenali: {harmony}")

    return [hsl_to_rgb(hh, ss, ll) for hh, ss, ll in palette_hsl]


def rgb_to_hex(rgb):
    r = int(np.clip(rgb[0] * 255, 0, 255))
    g = int(np.clip(rgb[1] * 255, 0, 255))
    b = int(np.clip(rgb[2] * 255, 0, 255))
    return f"#{r:02X}{g:02X}{b:02X}"


def render_error(msg):
    return (
        f"<p style='color:#c0392b;background:#fdecea;border-radius:8px;"
        f"text-align:center;padding:16px;margin-top:8px;'>{msg}</p>"
    )


# ============================================================
# GRADIO HANDLER
# ============================================================

def generate_palette(input_text, harmony):
    if not input_text or not input_text.strip():
        return "", "<p style='color:#888;text-align:center;padding:20px;'>Masukkan deskripsi teks terlebih dahulu.</p>"

    # Validasi jumlah kata SEBELUM translasi/inferensi, supaya input yang
    # sudah pasti ditolak tidak membuang komputasi translator/model.
    valid, jumlah_kata, pesan_error = validate_word_count(input_text)
    if not valid:
        return "", render_error(pesan_error)

    # Translate kalau Indonesia
    if is_indonesian(input_text):
        text_en = translate_id_to_en(input_text)
        translation_info = f"**Indonesia:** {input_text}\n\n**English (input model):** {text_en}"
    else:
        text_en = input_text
        translation_info = f"**English:** {text_en}"

    # Generate palet
    emb = teks_to_embedding(text_en)
    rgb_main = cvae_model.generate_single(emb, temperature=TEMPERATURE)
    rgb_main = rgb_main.squeeze(0).cpu().numpy()
    palette = derive_palette(rgb_main, harmony=harmony)
    hex_list = [rgb_to_hex(c) for c in palette]

    # Render swatch HTML
    cells = []
    for hx in hex_list:
        r = int(hx[1:3], 16)
        g = int(hx[3:5], 16)
        b = int(hx[5:7], 16)
        brightness = 0.299 * r + 0.587 * g + 0.114 * b
        text_color = "#FFFFFF" if brightness < 140 else "#000000"
        cells.append(
            f'<div style="flex:1;background:{hx};height:140px;'
            f'display:flex;align-items:flex-end;justify-content:center;padding-bottom:12px;'
            f'color:{text_color};font-family:Menlo,Monaco,monospace;font-weight:600;'
            f'font-size:13px;letter-spacing:0.5px;">{hx}</div>'
        )
    swatch = (
        f'<div style="display:flex;width:100%;border-radius:10px;overflow:hidden;'
        f'box-shadow:0 4px 16px rgba(0,0,0,0.08);margin-top:8px;">'
        + "".join(cells) + "</div>"
        f'<p style="text-align:center;color:#666;font-size:13px;margin-top:10px;">'
        f'Skema: <strong>{harmony}</strong></p>'
    )
    return translation_info, swatch


# ============================================================
# UI
# ============================================================

CSS = """
.gradio-container {max-width: 900px !important;}
footer {visibility: hidden}
"""

EXAMPLES = [
    ["branding profesional dan terpercaya", "analogous"],
    ["hangat dan lembut untuk perawatan bayi", "analogous"],
    ["suasana toko yang segar dan bersih", "monochromatic"],
    ["luxury jewelry brand identity", "complementary"],
    ["cheerful learning for children", "tetradic"],
]

with gr.Blocks(title="Color Palette Recommender", css=CSS, theme=gr.themes.Soft()) as demo:
    gr.Markdown(
        f"""
        # Sistem Rekomendasi Palet Warna
        Deskripsikan suasana, emosi, perasaan, atau konteks desain Anda (Bahasa **Indonesia** atau **Inggris**),
        pilih skema harmoni, dan sistem akan menghasilkan **palet 5 warna**
        Sistem ini menggunakan **DistilBERT** untuk memahami semantik teks, **CVAE** untuk menghasilkan warna utama,
        dan **teori harmoni warna Itten** untuk menurunkan 4 warna pendukung.

        *Panjang deskripsi: minimum {MIN_WORDS} kata, maksimum {MAX_WORDS} kata.*
        """
    )

    with gr.Row():
        input_text = gr.Textbox(
            label=f"Input Description ({MIN_WORDS}-{MAX_WORDS} kata)",
            placeholder="Exp: ketenangan dan kelembutan, or: calm and relax vibes",
            lines=2, scale=3,
        )
        harmony_dropdown = gr.Dropdown(
            label="Skema Harmoni",
            choices=HARMONIES, value="analogous", scale=1,
        )

    generate_btn = gr.Button("Generate Color", variant="primary", size="lg")

    translation_md = gr.Markdown(value="")
    swatch_html = gr.HTML(value="")

    gr.Examples(
        examples=EXAMPLES,
        inputs=[input_text, harmony_dropdown],
        label="Contoh input (klik untuk mencoba)",
    )

    generate_btn.click(
        fn=generate_palette,
        inputs=[input_text, harmony_dropdown],
        outputs=[translation_md, swatch_html],
    )

    gr.Markdown(f"""
    ---
    <small>
    Informatika | Lingrdnz
    Sistem Rekomendasi Palet Warna berbasis DistilBERT dan CVAE
    Dataset: [boltuix/color-pedia](https://huggingface.co/datasets/boltuix/color-pedia)
    Panjang deskripsi: {MIN_WORDS}-{MAX_WORDS} kata.
    Sistem ini masih dalam tahap pengembangan dan uji coba (BETA).
    </small>
    """)

if __name__ == "__main__":
    demo.queue().launch(share=False)