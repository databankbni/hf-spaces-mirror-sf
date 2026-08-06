"""
Vento AI — Prototipe Sistem Rekomendasi Venue MICE (Konfigurasi C4)
Penelitian Tesis S2 — Nuryani Mawar Putri (14240017) — Ilmu Komputer UNM

Pipeline: MQR + Metadata Filtering + HyDE + RRF -> Gemini (generation)
Deployed on Hugging Face Spaces (persistent, always-on).
"""

import os, re, pickle, csv, datetime, json
import gradio as gr
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

# ============================================================
# LOAD DATA & PRE-COMPUTED EMBEDDINGS
# ============================================================
print("Loading dataset & pre-computed embeddings...")
with open("dataset_bundle.pkl", "rb") as f:
    bundle = pickle.load(f)

df = bundle["df"]
embeddings = bundle["embeddings"]  # numpy array (1540, 384)
metas = bundle["metas"]             # list of dict
ids = bundle["ids"]                 # list of venue_id
allmeta = {m: meta for m, meta in zip(ids, metas)}
KOTA_DAFTAR = bundle["kota_daftar"]

print(f"Dataset loaded: {len(ids)} venues.")

# Sentence-transformer model (small, ~471MB, loaded once)
print("Loading sentence-transformer model...")
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
print("Model ready.")

# Gemini client (only used if API key provided)
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
gemini_enabled = bool(GEMINI_KEY)
if gemini_enabled:
    try:
        from google import genai
        gemini_client = genai.Client(api_key=GEMINI_KEY)
        print("Gemini client initialized.")
    except Exception as e:
        print(f"Gemini init failed: {e}. Falling back to non-generative mode.")
        gemini_enabled = False

# ============================================================
# PIPELINE C4 COMPONENTS
# ============================================================

def urai_kebutuhan(teks):
    """Parse user query into structured constraints (Metadata Filtering input)."""
    t = teks.lower()
    kota = None
    for k in KOTA_DAFTAR:
        if re.search(r'\b' + re.escape(k.lower()) + r'\b', t):
            kota = k; break
    m_kap = re.search(r'(\d+)\s*(orang|pax|peserta)', t)
    kap = int(m_kap.group(1)) if m_kap else 0
    m_hrg = re.search(r'(\d+[.,]?\d*)\s*(juta|jt)', t)
    m_rb = re.search(r'(\d{3})\s*(ribu|rb)', t)
    if m_hrg:
        harga = int(float(m_hrg.group(1).replace(',', '.')) * 1_000_000)
    elif m_rb:
        harga = int(m_rb.group(1)) * 1000
    else:
        harga = None
    bintang = 5 if ('bintang 5' in t or 'bintang lima' in t) else (4 if 'bintang 4' in t else None)
    return {"kota": kota, "kap_min": kap, "harga_max": harga, "bintang_min": bintang}

sinonim = {
    "gathering": ["acara kumpul", "outing"],
    "meeting": ["rapat", "pertemuan"],
    "rapat": ["meeting", "pertemuan"],
    "konferensi": ["conference", "seminar besar"],
    "gala dinner": ["jamuan makan malam", "malam penghargaan"],
    "workshop": ["pelatihan", "lokakarya"],
    "outbound": ["team building", "kegiatan luar ruang"],
    "incentive": ["insentif", "reward trip"],
}

def mqr_varian(teks):
    """Multi-Query Rewriting: generate deterministic query variants."""
    v = [teks]
    for k, a in sinonim.items():
        if k in teks.lower():
            v.append(re.sub(k, a[0], teks, flags=re.I))
            if len(a) > 1:
                v.append(re.sub(k, a[1], teks, flags=re.I))
            break
    while len(v) < 3:
        v.append(teks)
    return v[:3]

def hyde_dokumen(q):
    """HyDE: generate a hypothetical document that describes the ideal venue."""
    b = f"bintang {int(q['bintang_min'])}" if q['bintang_min'] else "hotel"
    kota = q['kota'] or "Indonesia"
    return (f"{b} di {kota} kapasitas minimal {q['kap_min']} orang "
            f"untuk acara MICE harga terjangkau.")

def cari_ids(teks, n=15):
    """Vector similarity search against pre-computed embeddings."""
    q_emb = model.encode([teks])[0]
    # cosine similarity
    sims = embeddings @ q_emb / (np.linalg.norm(embeddings, axis=1) * np.linalg.norm(q_emb) + 1e-9)
    top_idx = np.argsort(-sims)[:n]
    return [ids[i] for i in top_idx]

def rrf(daftar_daftar, k=60):
    """Reciprocal Rank Fusion: combine multiple ranked lists into one."""
    s = {}
    for d in daftar_daftar:
        for r, v in enumerate(d):
            s[v] = s.get(v, 0) + 1.0 / (k + r + 1)
    return sorted(s, key=s.get, reverse=True)

def melanggar(m, q):
    """Metadata Filtering: check if a venue violates any hard constraint."""
    if q['kota'] and q['kota'].lower() not in str(m['kota']).lower():
        return True
    if m['kapasitas'] < q['kap_min']:
        return True
    if q['harga_max'] and m['fullday'] > 0 and m['fullday'] > q['harga_max']:
        return True
    if q['bintang_min'] and m['bintang'] < q['bintang_min']:
        return True
    return False

def rekomendasi_c4(teks, topk=5):
    """Full C4 pipeline: MQR + MF + HyDE (parallel) -> RRF fusion -> filter."""
    q = urai_kebutuhan(teks)
    daftar = [cari_ids(v) for v in mqr_varian(teks)]  # MQR paths
    daftar.append(cari_ids(hyde_dokumen(q)))           # HyDE path
    gabung = rrf(daftar)                                # RRF fusion
    lolos = [h for h in gabung if not melanggar(allmeta[h], q)]
    return q, (lolos[:topk] if lolos else gabung[:topk]), bool(lolos)

# ============================================================
# GEMINI GENERATION (tahap generation dari RAG)
# ============================================================

def rangkai_dengan_gemini(teks, q, hasil):
    """Use Gemini 2.5 Flash to compose a natural-language answer from retrieved venues."""
    if not gemini_enabled or not hasil:
        return None
    venue_texts = []
    for i, vid in enumerate(hasil, 1):
        m = allmeta[vid]
        harga = f"fullday Rp {m['fullday']:,}/pax".replace(",", ".") if m['fullday'] else "harga menyesuaikan"
        venue_texts.append(
            f"{i}. {m['nama']} — {m['kota']}, {m['provinsi']} | "
            f"{int(m['bintang'])}★ | kapasitas {m['kapasitas']} pax | {harga} | "
            f"konsep {m['konsep']} | fasilitas: {m['fasilitas']}"
        )
    prompt = (
        "Anda adalah asisten cerdas untuk perencana event MICE di Indonesia.\n"
        f"Permintaan pengguna: \"{teks}\"\n\n"
        f"Berikut lima venue teratas dari hasil pencarian sistem:\n"
        + "\n".join(venue_texts) +
        "\n\nTugas: rangkum dalam bahasa Indonesia yang ramah dan profesional, "
        "sebutkan mengapa venue-venue ini cocok berdasarkan kriteria pengguna. "
        "Maksimal 3 kalimat, langsung ke inti."
    )
    try:
        resp = gemini_client.models.generate_content(
            model="gemini-flash-latest", contents=prompt
        )
        return resp.text.strip()
    except Exception as e:
        print(f"Gemini generation error: {e}")
        return None

# ============================================================
# HISTORY LOGGING
# ============================================================

HISTORY_FILE = "history_pencarian_vento.csv"
if not os.path.exists(HISTORY_FILE):
    with open(HISTORY_FILE, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(
            ["waktu", "kueri", "kota_terbaca", "kapasitas", "budget", "hasil_teratas"]
        )

def catat_history(teks, q, hasil):
    top = allmeta[hasil[0]]["nama"] if hasil else "(kosong)"
    try:
        with open(HISTORY_FILE, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                teks, q['kota'], q['kap_min'], q['harga_max'], top
            ])
    except Exception as e:
        print(f"History log error: {e}")

# ============================================================
# GRADIO UI
# ============================================================

def rupiah(x):
    return f"Rp {x:,.0f}".replace(",", ".") if x else "-"

def cari_venue(teks):
    if not teks or not teks.strip():
        return "<p style='color:#888'>Silakan ketik kebutuhan acara Anda terlebih dahulu.</p>"
    q, hasil, ada = rekomendasi_c4(teks)
    catat_history(teks, q, hasil)

    crit = []
    if q['kota']: crit.append(f"Kota <b>{q['kota']}</b>")
    if q['kap_min']: crit.append(f"Kapasitas ≥ <b>{q['kap_min']} pax</b>")
    if q['harga_max']: crit.append(f"Budget ≤ <b>{rupiah(q['harga_max'])}/pax</b>")
    if q['bintang_min']: crit.append(f"Bintang <b>{q['bintang_min']}</b>")
    info = " &nbsp;·&nbsp; ".join(crit) if crit else "tanpa batasan spesifik"

    html = "<div style='font-family:Inter,sans-serif'>"
    html += (f"<div style='background:#FFF7E0;border-left:4px solid #F5B301;"
             f"padding:10px 14px;border-radius:6px;margin-bottom:16px;color:#333'>"
             f"Kriteria terbaca: {info}</div>")

    # Gemini narrative (generation stage)
    narrative = rangkai_dengan_gemini(teks, q, hasil)
    if narrative:
        html += (f"<div style='background:#EEF4FF;border-left:4px solid #1B4DB1;"
                 f"padding:12px 14px;border-radius:6px;margin-bottom:16px;color:#14213D'>"
                 f"<b>💡 Ringkasan Vento AI:</b><br>{narrative}</div>")

    if not ada:
        html += ("<p style='color:#B00020'><i>Tidak ada venue yang memenuhi seluruh "
                 "batasan; berikut alternatif terdekat.</i></p>")

    for i, vid in enumerate(hasil, 1):
        m = allmeta[vid]
        harga_rows = ""
        for label, key in [("Half day", "halfday"), ("Full day", "fullday"), ("Full board", "fullboard")]:
            if m[key] > 0:
                harga_rows += (f"<span style='display:inline-block;margin-right:14px'>"
                               f"<span style='color:#888'>{label}:</span> "
                               f"<b>{rupiah(m[key])}</b>/pax</span>")
        url_html = (f"<a href='{m['url']}' target='_blank' "
                    f"style='color:#1B4DB1;text-decoration:none'>🌐 Website hotel</a>"
                    if m.get('url') else "")
        html += f"""
        <div style='border:1px solid #E5E7EB;border-radius:12px;padding:16px 18px;
                    margin-bottom:14px;box-shadow:0 1px 3px rgba(0,0,0,0.04)'>
          <div style='display:flex;justify-content:space-between;align-items:baseline'>
            <div style='font-size:1.1em;font-weight:700;color:#14213D'>{i}. {m['nama']}</div>
            <div style='color:#F5B301;font-weight:700'>{'★' * int(m['bintang'])} <span style='color:#888;font-weight:400'>{m['bintang']:.0f}.0</span></div>
          </div>
          <div style='color:#555;margin:4px 0 8px'>📍 {m['kota']}, {m['provinsi']} &nbsp;·&nbsp; kapasitas <b>{m['kapasitas']} pax</b> &nbsp;·&nbsp; {m['konsep']}</div>
          <div style='margin-bottom:8px'>{harga_rows}</div>
          <div style='color:#666;font-size:0.9em;margin-bottom:6px'>🏢 {m['fasilitas']}</div>
          <div style='display:flex;justify-content:space-between;font-size:0.85em;color:#888'>
            <span>{m['grup']}</span>{url_html}
          </div>
        </div>"""
    html += "</div>"
    return html

CSS = """
.gradio-container {background: #FAFAF8 !important;}
#judul {text-align:center; padding:8px 0 2px}
#judul h1 {color:#14213D; font-weight:800; margin-bottom:2px}
#judul p {color:#666; margin-top:0}
footer {display:none !important}
"""

with gr.Blocks(title="Vento AI", theme=gr.themes.Soft(primary_hue="yellow", secondary_hue="blue"), css=CSS) as app:
    gr.HTML("<div id='judul'><h1>Vento AI</h1><p>Rekomendasi Venue Cerdas untuk Perencanaan Event MICE</p></div>")
    with gr.Row():
        inp = gr.Textbox(
            label="",
            placeholder="Ketik kebutuhan acara Anda… cth: venue di Bandung untuk gathering 300 orang budget 600 ribu",
            scale=5, container=False,
        )
        btn = gr.Button("🔍  Cari Venue", variant="primary", scale=1)
    gr.Examples(
        examples=[
            "venue di Bandung untuk gathering 300 orang budget 600 ribu",
            "hotel bintang 5 di Bali untuk gala dinner 400 orang",
            "tempat meeting di Surabaya untuk 150 orang budget 700 ribu",
            "hotel di Yogyakarta untuk konferensi 500 orang",
            "venue di Jakarta untuk workshop 80 orang budget 500 ribu",
        ],
        inputs=inp, label="Contoh pencarian (klik untuk mencoba)",
    )
    out = gr.HTML()
    btn.click(cari_venue, inputs=inp, outputs=out)
    inp.submit(cari_venue, inputs=inp, outputs=out)
    gr.HTML(
        "<div style='text-align:center;color:#aaa;font-size:0.8em;margin-top:20px'>"
        "Prototipe sistem penelitian tesis — Program Studi Ilmu Komputer (S2) Universitas Nusa Mandiri.<br>"
        "Setelah mencoba minimal 3 pencarian, mohon isi kuesioner yang diberikan. Terima kasih."
        "</div>"
    )

if __name__ == "__main__":
    app.launch()
