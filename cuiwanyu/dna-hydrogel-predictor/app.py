"""
DNA Hydrogel Formation Predictor
Matches the target card-style UI (no logos).
"""

import gradio as gr
import numpy as np
import joblib
import math
import re
import os
import html as html_lib

STACKING_ENERGY = {
    'AA': -1.0, 'AT': -0.88, 'AG': -1.28, 'AC': -1.44,
    'TA': -0.58, 'TT': -1.0, 'TG': -1.45, 'TC': -1.3,
    'GA': -1.3, 'GT': -1.44, 'GG': -1.84, 'GC': -2.17,
    'CA': -1.45, 'CT': -1.28, 'CG': -2.24, 'CC': -1.84,
}

THRESHOLDS = {
    'palindrome_density': {'good': 0.3, 'direction': 'high'},
    'GC_skew': {'good_min': -0.1, 'good_max': 0.1, 'direction': 'balanced'},
    'C_freq': {'good': 0.25, 'direction': 'high'},
    'kmer_GG_freq': {'good': 0.05, 'direction': 'low'},
    'GC_content': {'good_min': 0.4, 'good_max': 0.6, 'direction': 'balanced'},
    'self_complementarity': {'good': 0.3, 'direction': 'high'},
}

FEATURE_LABELS = {
    'palindrome_density': 'Palindrome Density',
    'GC_skew': 'GC Skew',
    'C_freq': 'C Frequency',
    'kmer_GG_freq': 'GG Frequency',
    'GC_content': 'GC Content',
    'self_complementarity': 'Self-Complementarity',
}

# Example sequences for the three category buttons
EXAMPLES = {
    'DNA Hydrogel': (
        'CGCGAATTCGCGCGCGAATTCGCGCGCGAATTCGCG'
        'ATCGATCGATCGATCGATCGATCGATCGATCG'
    ),
    'G-Quadruplex': 'GGGGTTTTGGGGTTTTGGGGTTTTGGGGTTTTGGGG',
    'Other': (
        'AGTCACCCCAACCTGCAAATAAAATATTAAGTTAGTCAATTTTT'
        'GTCAACCCCTCAACCTCCCAATAAAATATTAAGTTAGTCAATTTTT'
        'GTCAACCCCTCAACCTCCCAATAAAATATTAAGTTAGTCAATTTTTGTCAAC'
    ),
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'hydrogel_xgb_model.pkl')
FEATURES_PATH = os.path.join(BASE_DIR, 'feature_names.pkl')

_MODEL = None
_FEATURE_NAMES = None
_MODEL_ERROR = None


def load_model():
    global _MODEL, _FEATURE_NAMES, _MODEL_ERROR
    if _MODEL is not None or _MODEL_ERROR is not None:
        return _MODEL, _FEATURE_NAMES, _MODEL_ERROR
    if not os.path.exists(MODEL_PATH) or not os.path.exists(FEATURES_PATH):
        _MODEL_ERROR = 'Model files not found.'
        return None, None, _MODEL_ERROR
    _MODEL = joblib.load(MODEL_PATH)
    _FEATURE_NAMES = joblib.load(FEATURES_PATH)
    return _MODEL, _FEATURE_NAMES, None


def extract_features(sequence):
    if not isinstance(sequence, str) or len(sequence) < 4:
        return None
    seq = sequence.upper().replace('U', 'T')
    if not all(c in 'ATGC' for c in seq):
        return None

    length = len(seq)
    g, c, a, t = seq.count('G'), seq.count('C'), seq.count('A'), seq.count('T')
    res = {}

    res['length'] = length
    res['GC_content'] = (g + c) / length
    res['AT_content'] = (a + t) / length
    res['G_freq'] = g / length
    res['C_freq'] = c / length
    res['A_freq'] = a / length
    res['T_freq'] = t / length
    res['purine_freq'] = (g + a) / length
    res['pyrimidine_freq'] = (c + t) / length

    stacking = sum(STACKING_ENERGY.get(seq[i:i + 2], 0) for i in range(length - 1))
    res['total_stacking_energy'] = stacking
    res['avg_stacking_energy'] = stacking / (length - 1) if length > 1 else 0
    res['Tm_basic'] = 2 * (a + t) + 4 * (g + c) if length < 14 else 64.9 + 41 * (g + c - 16.4) / length

    for end_len in [4, 6, 8]:
        if length >= end_len * 2:
            head, tail = seq[:end_len], seq[-end_len:]
            tail_rc = tail[::-1].translate(str.maketrans('ATGC', 'TACG'))
            res[f'head_tail_comp_{end_len}bp'] = sum(1 for x, y in zip(head, tail_rc) if x == y) / end_len
        else:
            res[f'head_tail_comp_{end_len}bp'] = 0

    head_6 = seq[:6] if length >= 6 else seq
    tail_6 = seq[-6:] if length >= 6 else seq
    res['head_GC'] = (head_6.count('G') + head_6.count('C')) / len(head_6)
    res['tail_GC'] = (tail_6.count('G') + tail_6.count('C')) / len(tail_6)

    rev_comp = seq[::-1].translate(str.maketrans('ATGC', 'TACG'))
    res['self_complementarity'] = sum(1 for x, y in zip(seq, rev_comp) if x == y) / length

    hairpin = 0
    for stem in range(4, min(8, length // 3)):
        for loop in range(3, 8):
            for i in range(length - 2 * stem - loop + 1):
                s1 = seq[i:i + stem]
                s2 = seq[i + stem + loop:i + 2 * stem + loop]
                if s1 == s2[::-1].translate(str.maketrans('ATGC', 'TACG')):
                    hairpin += 1
    res['hairpin_count'] = min(hairpin, 30)
    res['hairpin_density'] = res['hairpin_count'] / length

    res['G4_strict_count'] = len(re.findall(r'G{3,}[ATGC]{1,7}G{3,}[ATGC]{1,7}G{3,}[ATGC]{1,7}G{3,}', seq))
    res['G4_loose_count'] = len(re.findall(r'G{2,}[ATGC]{1,12}G{2,}[ATGC]{1,12}G{2,}[ATGC]{1,12}G{2,}', seq))

    g_runs = re.findall(r'G+', seq)
    res['G_run_count'] = len(g_runs)
    res['max_G_run'] = max((len(r) for r in g_runs), default=0)
    res['total_G_run_length'] = sum(len(r) for r in g_runs)
    res['G_runs_ge2'] = sum(1 for r in g_runs if len(r) >= 2)
    res['G_runs_ge3'] = sum(1 for r in g_runs if len(r) >= 3)
    res['G_runs_ge4'] = sum(1 for r in g_runs if len(r) >= 4)

    c_runs = re.findall(r'C+', seq)
    res['C_run_count'] = len(c_runs)
    res['max_C_run'] = max((len(r) for r in c_runs), default=0)

    entropy = -sum((seq.count(b) / length) * math.log2(seq.count(b) / length) for b in 'ATGC' if seq.count(b) > 0)
    res['shannon_entropy'] = entropy
    res['normalized_entropy'] = entropy / 2.0

    for k in [2, 3, 4]:
        kmers = [seq[i:i + k] for i in range(length - k + 1)]
        res[f'complexity_{k}mer'] = len(set(kmers)) / min(4 ** k, len(kmers)) if kmers else 0

    for rlen in [2, 3, 4, 5]:
        max_rep = 0
        for i in range(length - rlen):
            unit, cnt, j = seq[i:i + rlen], 1, i + rlen
            while j + rlen <= length and seq[j:j + rlen] == unit:
                cnt, j = cnt + 1, j + rlen
            max_rep = max(max_rep, cnt)
        res[f'tandem_repeat_{rlen}bp'] = max_rep

    pal = sum(
        1
        for plen in [4, 6, 8]
        for i in range(length - plen + 1)
        if seq[i:i + plen] == seq[i:i + plen][::-1].translate(str.maketrans('ATGC', 'TACG'))
    )
    res['palindrome_count'] = pal
    res['palindrome_density'] = pal / length

    res['GC_skew'] = (g - c) / (g + c) if (g + c) > 0 else 0
    res['AT_skew'] = (a - t) / (a + t) if (a + t) > 0 else 0
    res['keto_amino_ratio'] = (g + t) / (a + c) if (a + c) > 0 else 0

    seg_len, gc_segs = length // 4, []
    for i in range(4):
        seg = seq[i * seg_len:(i + 1) * seg_len if i < 3 else length]
        gc_seg = (seg.count('G') + seg.count('C')) / len(seg) if seg else 0
        gc_segs.append(gc_seg)
        res[f'GC_segment_{i + 1}'] = gc_seg
    res['GC_variance'] = np.var(gc_segs)
    res['GC_gradient'] = gc_segs[-1] - gc_segs[0]

    for km in ['GG', 'CC', 'GGG', 'CCC', 'GGGG', 'GC', 'CG', 'AT', 'TA', 'TT', 'AA', 'GT', 'TG', 'AG', 'GA']:
        cnt = seq.count(km)
        res[f'kmer_{km}_count'] = cnt
        res[f'kmer_{km}_freq'] = cnt / (length - len(km) + 1) if length > len(km) else 0

    return res


def evaluate_feature(name, value):
    if name not in THRESHOLDS:
        return 'neutral', 'N/A', 'neutral'
    t = THRESHOLDS[name]
    if t['direction'] == 'high':
        return ('good', 'Good', 'good') if value >= t['good'] else ('warn', 'Low', 'warn')
    if t['direction'] == 'low':
        return ('good', 'Good', 'good') if value <= t['good'] else ('warn', 'High', 'warn')
    return ('good', 'Good', 'good') if t['good_min'] <= value <= t['good_max'] else ('bad', 'Imbalanced', 'bad')


def generate_suggestions(features):
    strengths, suggestions = [], []

    if features.get('palindrome_density', 0) >= 0.3:
        strengths.append('High palindrome density favors crosslinking')
    else:
        suggestions.append('Add palindromic sequences to improve crosslinking')

    gc_skew = features.get('GC_skew', 0)
    if -0.1 <= gc_skew <= 0.1:
        strengths.append('Balanced G/C ratio reduces competing folds')
    else:
        suggestions.append('Balance G/C ratio to reduce G-quadruplex formation')

    if features.get('C_freq', 0) >= 0.25:
        strengths.append('Adequate cytosine content for stable base pairing')
    else:
        suggestions.append('Increase cytosine content for stable base pairing')

    if features.get('kmer_GG_freq', 0) <= 0.05:
        strengths.append('Low GG frequency — reduced G-quadruplex risk')
    else:
        suggestions.append('Reduce consecutive GG motifs to limit G4 competition')

    gc = features.get('GC_content', 0)
    if 0.4 <= gc <= 0.6:
        strengths.append('Optimal GC content (40-60%) for thermal stability')
    else:
        suggestions.append('Adjust GC content to the 40–60% range')

    if features.get('self_complementarity', 0) >= 0.3:
        strengths.append('Good self-complementarity for duplex assembly')
    else:
        suggestions.append('Improve self-complementarity to strengthen duplex assembly')

    return strengths, suggestions


PLACEHOLDER = '''
<div class="results-card placeholder">
  <div class="col col-score">Run prediction to see formation score.</div>
  <div class="col col-feat">Key sequence features will appear here.</div>
  <div class="col col-sug">Design suggestions will appear here.</div>
</div>
'''


def render_dashboard(prob, features):
    if prob >= 70:
        level, badge_cls = 'HIGH', 'badge-high'
        overall = 'Overall — Strong candidate — suitable for hydrogel assembly.'
        overall_cls = 'overall-good'
    elif prob >= 40:
        level, badge_cls = 'MEDIUM', 'badge-mid'
        overall = 'Overall — Moderate candidate — consider the suggestions above.'
        overall_cls = 'overall-mid'
    else:
        level, badge_cls = 'LOW', 'badge-low'
        overall = 'Overall — Poor candidate — significant redesign recommended.'
        overall_cls = 'overall-bad'

    width = min(max(prob, 0), 100)

    rows = []
    for key, label in FEATURE_LABELS.items():
        value = features.get(key, 0)
        icon_cls, status, cls = evaluate_feature(key, value)
        rows.append(
            '<div class="feat-row">'
            f'<div class="feat-cell name"><span class="fi {icon_cls}"></span>'
            f'<span class="feat-label">{html_lib.escape(label)}</span></div>'
            f'<div class="feat-cell val">{value:.4f}</div>'
            f'<div class="feat-cell status"><span class="pill {cls}">{html_lib.escape(status)}</span></div>'
            '</div>'
        )

    strengths, suggestions = generate_suggestions(features)
    s_html = ''.join(
        f'<div class="chip good"><span class="fi good"></span><span>{html_lib.escape(t)}</span></div>'
        for t in strengths[:3]
    ) or '<div class="chip muted">No major strengths identified</div>'
    g_html = ''.join(
        f'<div class="chip tip"><span class="fi tip"></span><span>{html_lib.escape(t)}</span></div>'
        for t in suggestions[:3]
    ) or '<div class="chip muted">No major changes needed</div>'

    return f'''
<div class="results-card">
  <div class="col col-score">
    <div class="sec-title">FORMATION SCORE</div>
    <div class="score-block">
      <div class="score-row">
        <span class="score-big">{prob:.1f}</span>
        <span class="score-small">/ 100</span>
      </div>
      <div class="bar-wrap">
        <div class="bar-bg"><div class="bar-fg" style="width:{width:.1f}%"></div></div>
        <span class="bar-pct">{prob:.1f}%</span>
      </div>
      <div class="badge {badge_cls}"><span class="dot"></span>{level}</div>
      <div class="threshold-guide">
        Threshold guide: Score ≥ 70 → High potential | 40–69 → Medium | &lt; 40 → Low
      </div>
    </div>
  </div>

  <div class="col col-feat">
    <div class="sec-title">KEY SEQUENCE FEATURES</div>
    <div class="feat-list">
      <div class="feat-row head">
        <div class="feat-cell name">Feature</div>
        <div class="feat-cell val">Value</div>
        <div class="feat-cell status">Status</div>
      </div>
      {''.join(rows)}
    </div>
  </div>

  <div class="col col-sug">
    <div class="sec-title">DESIGN SUGGESTIONS</div>
    <div class="sub">Strengths</div>
    {s_html}
    <div class="sub" style="margin-top:12px;">Suggestions</div>
    {g_html}
    <div class="overall {overall_cls}">{html_lib.escape(overall)}</div>
  </div>
</div>
'''

def render_error(msg):
    return f'<div class="results-card error">{html_lib.escape(msg)}</div>'


def predict_hydrogel(sequence):
    model, feature_names, error = load_model()
    if error:
        return render_error(error)

    sequence = (sequence or '').strip().upper().replace(' ', '').replace('\n', '')
    if not sequence:
        return render_error('Please enter a DNA sequence.')
    if len(sequence) < 10:
        return render_error('Sequence too short (minimum 10 bp).')
    if not all(c in 'ATGC' for c in sequence):
        return render_error('Invalid characters. Only A, T, G, C are allowed.')

    features = extract_features(sequence)
    if not features:
        return render_error('Feature extraction failed.')

    X = np.array([[features.get(n, 0) for n in feature_names]])
    prob = float(model.predict_proba(X)[0][0] * 100)
    return render_dashboard(prob, features)


CUSTOM_CSS = """
html, body {
  background: #ffffff !important;
  margin: 0 !important;
}
.gradio-container {
  max-width: 1080px !important;
  width: min(1080px, calc(100% - 48px)) !important;
  margin-left: auto !important;
  margin-right: auto !important;
  font-family: Inter, "Segoe UI", Helvetica, Arial, sans-serif !important;
  background: #ffffff !important;
  padding: 18px 0 28px !important;
  box-sizing: border-box !important;
}
.gradio-container,
.main, .wrap, .fillable, .block, .contain {
  background: #ffffff !important;
}
.gradio-container .block {
  background: #ffffff !important;
  box-shadow: none !important;
  border: none !important;
}
footer, .footer { display: none !important; }

#header-block { margin: 0 0 14px 0 !important; }
#header-block .header-inner {
  display: flex; align-items: center; gap: 12px; max-width: 100%;
}
#header-block .dna-icon { width: 36px; height: 36px; flex: 0 0 auto; }
#header-block h1 {
  margin: 0 !important; font-size: clamp(20px, 3vw, 26px) !important;
  font-weight: 700 !important; color: #0f172a !important; line-height: 1.2 !important;
}
#header-block p {
  margin: 4px 0 0 0 !important; color: #64748b !important;
  font-size: clamp(12px, 2vw, 14px) !important;
}

label[data-testid="block-info"],
.seq-box label span {
  color: #3b82f6 !important; font-weight: 700 !important;
  letter-spacing: .05em !important; font-size: 12px !important;
  text-transform: uppercase !important;
}
.seq-box textarea {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important;
  font-size: 13px !important; line-height: 1.45 !important;
  min-height: 92px !important; border-radius: 12px !important;
  border: 1px solid #dbe3ef !important;
  transition: border-color .2s ease, box-shadow .2s ease !important;
}
.seq-box textarea:focus {
  border-color: #60a5fa !important;
  box-shadow: 0 0 0 3px rgba(59,130,246,.15) !important;
}

#cat-row {
  display: flex !important; flex-wrap: wrap !important;
  gap: 12px !important; margin: 8px 0 4px !important;
}
#cat-row > * { flex: 1 1 0 !important; min-width: 140px !important; }
#cat-row button {
  width: 100% !important; background: #fff !important;
  border: 1.5px solid #93c5fd !important; color: #1e40af !important;
  border-radius: 12px !important; font-weight: 600 !important;
  box-shadow: none !important; min-height: 42px !important;
  transition: all .2s ease !important; cursor: pointer !important;
}
#cat-row button:hover {
  background: #eff6ff !important; border-color: #3b82f6 !important;
  color: #1d4ed8 !important; transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(37,99,235,.12) !important;
}
#cat-row button:active {
  transform: translateY(0) scale(.98); background: #dbeafe !important;
}
#predict-btn { margin-top: 8px !important; }
#predict-btn button {
  background: #2563eb !important; border: none !important; color: #fff !important;
  font-size: 16px !important; font-weight: 700 !important;
  border-radius: 12px !important; min-height: 48px !important;
  transition: all .2s ease !important;
  box-shadow: 0 6px 16px rgba(37,99,235,.22) !important;
  cursor: pointer !important;
}
#predict-btn button:hover {
  background: #1d4ed8 !important; transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(37,99,235,.28) !important;
}
#predict-btn button:active {
  transform: translateY(0) scale(.985);
  box-shadow: 0 3px 10px rgba(37,99,235,.2) !important;
}

.results-card {
  display: grid; grid-template-columns: 1fr 1.2fr 1.1fr; gap: 0;
  background: #fff; border: 1px solid #e8eef5; border-radius: 16px;
  overflow: hidden; margin-top: 14px; width: 100%;
}
.results-card.placeholder .col {
  color: #94a3b8; min-height: 180px; display: flex; align-items: center;
  justify-content: center; text-align: center; padding: 20px;
}
.results-card.error {
  display: block; padding: 24px; color: #b91c1c; background: #fef2f2;
  text-align: center; font-weight: 600;
}
.results-card .col {
  padding: 20px 18px 18px; border-right: 1px solid #eef2f7; min-width: 0;
}
.results-card .col:last-child { border-right: none; }

.sec-title {
  color: #7eb4eb; font-size: 12px; font-weight: 700;
  letter-spacing: .08em; margin-bottom: 16px; text-align: center;
}
.score-block {
  display: flex; flex-direction: column; align-items: center; text-align: center;
}
.score-row {
  display: flex; align-items: baseline; justify-content: center;
  gap: 6px; margin-bottom: 12px;
}
.score-big { font-size: clamp(40px, 5vw, 52px); font-weight: 800; color: #0f172a; line-height: 1; }
.score-small { font-size: 20px; color: #94a3b8; font-weight: 600; }
.bar-wrap {
  display: flex; align-items: center; gap: 10px; margin-bottom: 14px;
  width: 100%; max-width: 220px;
}
.bar-bg { flex: 1; height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
.bar-fg {
  height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, #14b8a6, #3b82f6);
  transition: width .45s ease;
}
.bar-pct { font-size: 12px; color: #64748b; font-weight: 600; min-width: 42px; }
.badge {
  display: inline-flex; align-items: center; gap: 8px;
  border-radius: 999px; padding: 6px 14px; font-size: 12px; font-weight: 800;
}
.badge .dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
.badge-high { background: #dcfce7; color: #166534; }
.badge-mid { background: #fef3c7; color: #92400e; }
.badge-low { background: #fee2e2; color: #991b1b; }
.threshold-guide {
  margin-top: 14px; padding-top: 12px; border-top: 1px dashed #e2e8f0;
  color: #64748b; font-size: 11.5px; line-height: 1.5; font-weight: 500;
  text-align: center; width: 100%;
}

.feat-list { display: flex; flex-direction: column; width: 100%; }
.feat-row {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(72px, 0.7fr) minmax(90px, 0.85fr);
  align-items: center; column-gap: 8px; min-height: 44px;
  padding: 8px 6px; border-radius: 10px;
  transition: background .15s ease;
}
.feat-row:not(.head):hover { background: #f8fafc; }
.feat-row + .feat-row { border-top: 1px solid #f1f5f9; }
.feat-row.head {
  min-height: 28px; padding-bottom: 6px; margin-bottom: 2px;
  border-bottom: 1px solid #e8eef5; border-top: none;
}
.feat-row.head .feat-cell {
  color: #94a3b8; font-size: 11px; font-weight: 700; letter-spacing: .03em;
}
.feat-cell { display: flex; align-items: center; min-width: 0; }
.feat-cell.name { justify-content: flex-start; gap: 8px; }
.feat-cell.val {
  justify-content: center; font-variant-numeric: tabular-nums;
  font-weight: 700; color: #0f172a; font-size: 13px;
}
.feat-cell.status { justify-content: center; }
.feat-label { font-weight: 650; color: #334155; line-height: 1.25; font-size: 13px; }
.feat-row.head .feat-cell.name,
.feat-row.head .feat-cell.val,
.feat-row.head .feat-cell.status { justify-content: center; }

.fi {
  width: 16px; height: 16px; border-radius: 4px; flex: 0 0 auto;
  display: inline-flex; align-items: center; justify-content: center; position: relative;
}
.fi.good { background: #22c55e; }
.fi.good::after {
  content: ""; width: 8px; height: 4px;
  border-left: 2px solid #fff; border-bottom: 2px solid #fff;
  transform: rotate(-45deg); margin-top: -1px;
}
.fi.warn::before, .fi.bad::before {
  content: "!"; width: 16px; height: 16px; border-radius: 50%;
  background: #fbbf24; color: #fff; font-size: 11px; font-weight: 800;
  display: inline-flex; align-items: center; justify-content: center; line-height: 1;
}
.fi.bad::before { background: #fb923c; }
.fi.tip::before { content: "💡"; font-size: 12px; }
.fi.neutral { background: #cbd5e1; }

.pill {
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 999px; padding: 4px 12px; font-size: 12px; font-weight: 700;
  white-space: nowrap; line-height: 1.2; min-width: 78px;
}
.pill.good { background: #e8f8ee; color: #15803d; }
.pill.warn { background: #fff6d8; color: #a16207; }
.pill.bad { background: #ffedd5; color: #c2410c; }
.pill.neutral { background: #e2e8f0; color: #475569; }

.sub { font-size: 13px; font-weight: 700; color: #334155; margin-bottom: 8px; }
.chip {
  display: flex; align-items: flex-start; gap: 8px;
  border-radius: 10px; padding: 10px 12px; margin-bottom: 8px;
  font-size: 13px; line-height: 1.35;
  transition: transform .15s ease, box-shadow .15s ease;
}
.chip:hover { transform: translateY(-1px); box-shadow: 0 4px 10px rgba(15,23,42,.05); }
.chip.good { background: #ecfdf5; color: #065f46; }
.chip.tip { background: #fff7ed; color: #9a3412; }
.chip.muted { background: #f8fafc; color: #64748b; justify-content: center; }
.overall {
  margin-top: 12px; border-radius: 10px; padding: 12px 14px;
  font-size: 13px; font-weight: 700; text-align: center;
}
.overall-good { background: #ecfdf5; color: #065f46; }
.overall-mid { background: #fffbeb; color: #92400e; }
.overall-bad { background: #fef2f2; color: #991b1b; }

@media (max-width: 980px) {
  .gradio-container { width: min(1080px, calc(100% - 32px)) !important; }
  .results-card { grid-template-columns: 1fr 1fr; }
  .results-card .col-sug {
    grid-column: 1 / -1; border-right: none; border-top: 1px solid #eef2f7;
  }
  .results-card .col-score { border-right: 1px solid #eef2f7; }
  .results-card .col-feat { border-right: none; }
}
@media (max-width: 700px) {
  .gradio-container { width: calc(100% - 24px) !important; }
  #cat-row > * { flex: 1 1 100% !important; }
  .results-card { grid-template-columns: 1fr; }
  .results-card .col {
    border-right: none !important; border-bottom: 1px solid #eef2f7; min-height: auto;
  }
  .results-card .col:last-child { border-bottom: none; }
  .results-card .col-sug { grid-column: auto; border-top: none; }
}
"""

HEADER_HTML = '''
<div class="header-inner">
  <svg class="dna-icon" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M16 6c8 8 8 28 16 36" stroke="#7c3aed" stroke-width="3.2" stroke-linecap="round"/>
    <path d="M32 6c-8 8-8 28-16 36" stroke="#2563eb" stroke-width="3.2" stroke-linecap="round"/>
    <path d="M18 14h12M17 24h14M18 34h12" stroke="#93c5fd" stroke-width="2.4" stroke-linecap="round"/>
  </svg>
  <div>
    <h1>DNA Hydrogel Formation Predictor</h1>
    <p>Enter a DNA sequence to predict its hydrogel formation potential using a trained XGBoost model.</p>
  </div>
</div>
'''


with gr.Blocks(
    title="DNA Hydrogel Predictor",
    css=CUSTOM_CSS,
    theme=gr.themes.Soft(
        primary_hue="blue",
        neutral_hue="slate",
    ).set(
        body_background_fill="#ffffff",
        body_background_fill_dark="#ffffff",
        background_fill_primary="#ffffff",
        background_fill_secondary="#ffffff",
        block_background_fill="#ffffff",
        block_border_width="0px",
        block_shadow="none",
    ),
) as demo:
    gr.HTML(HEADER_HTML, elem_id="header-block")

    sequence_input = gr.Textbox(
        label="DNA SEQUENCE",
        placeholder="Paste a DNA sequence (A/T/G/C)...",
        lines=3,
        max_lines=8,
        value=EXAMPLES['Other'],
        elem_classes=["seq-box"],
    )

    with gr.Row(elem_id="cat-row"):
        btn_hydrogel = gr.Button("DNA Hydrogel")
        btn_g4 = gr.Button("G-Quadruplex")
        btn_other = gr.Button("Other")

    predict_btn = gr.Button("🔍 Predict Hydrogel Formation", elem_id="predict-btn")

    result_out = gr.HTML(value=PLACEHOLDER)

    predict_btn.click(predict_hydrogel, inputs=sequence_input, outputs=result_out)
    btn_hydrogel.click(lambda: EXAMPLES['DNA Hydrogel'], outputs=sequence_input)
    btn_g4.click(lambda: EXAMPLES['G-Quadruplex'], outputs=sequence_input)
    btn_other.click(lambda: EXAMPLES['Other'], outputs=sequence_input)


if __name__ == "__main__":
    demo.launch()
