import os
import re
import threading
import gradio as gr
from data_collector import (
    scrape_creepcast_wiki,
    fetch_subreddit_posts,
    enrich_episodes_with_story_text,
    load_or_fetch,
    has_cached_posts,
)
from rag_engine import CreepcastRAG

# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------
rag = CreepcastRAG()
episodes: list = []
all_posts: list = []

# ---------------------------------------------------------------------------
# Sibling-space link (recent <-> archive) — detected via HF's SPACE_ID env var
# ---------------------------------------------------------------------------
_SIBLING_SPACES = {
    "DrCreepyData/creepcast-story-finder": (
        "Browsing the 5,000 most recent stories",
        "Switch to the full archive",
        "https://huggingface.co/spaces/DrCreepyData/creepcast-archive",
    ),
    "DrCreepyData/creepcast-archive": (
        "Browsing the full historical archive",
        "Switch to recent stories",
        "https://huggingface.co/spaces/DrCreepyData/creepcast-story-finder",
    ),
}
_sibling = _SIBLING_SPACES.get(os.environ.get("SPACE_ID", ""))


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------
def _load_episodes():
    global episodes
    try:
        episodes = load_or_fetch("episodes.json", scrape_creepcast_wiki)
    except Exception as e:
        print(f"Episode load failed: {e}")
        episodes = []


def _load_posts():
    global all_posts
    try:
        all_posts = load_or_fetch("tftc_posts.json", fetch_subreddit_posts)
    except Exception as e:
        print(f"Posts load failed: {e}")
        all_posts = []


def _enrich_episodes():
    global episodes
    enriched_path = os.path.join("cache", "episodes_enriched.json")
    if os.path.exists(enriched_path):
        import json
        with open(enriched_path, "r", encoding="utf-8") as f:
            episodes = json.load(f)
        print(f"Loaded enriched episodes from cache ({len(episodes)} eps)")
        return
    if all_posts:
        episodes = enrich_episodes_with_story_text(episodes, all_posts)
        import json
        with open(enriched_path, "w", encoding="utf-8") as f:
            json.dump(episodes, f, ensure_ascii=False)


def _build_or_load_index():
    if not all_posts:
        return
    story_loaded = rag._load_story_index()
    episode_loaded = rag._load_episode_index()

    if not story_loaded:
        rag.build_index(all_posts)

    if not episode_loaded and episodes:
        rag.build_episode_index(episodes)

    if not story_loaded:
        rag.save_index()
    elif not episode_loaded and episodes:
        rag.save_index()

    # BM25 always rebuilt from posts (fast, no cache needed)
    rag.build_bm25_index()


def initialize():
    _load_episodes()
    _load_posts()
    _enrich_episodes()
    _build_or_load_index()
    return get_status_html(), gr.update(choices=_episode_choices(), value=None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _load_last_updated():
    path = os.path.join("cache", "last_updated.json")
    if not os.path.exists(path):
        return None
    try:
        import json
        with open(path) as f:
            return json.load(f).get("updated_at")
    except Exception:
        return None


def get_status_html():
    n_stories = len(rag.posts)
    ep_count = len(episodes)
    if not n_stories:
        text = f"⏳ Loading… {ep_count} episodes | {len(all_posts)} stories fetched"
        colour = "#92400e"; bg = "#1c1008"
    else:
        updated_at = _load_last_updated()
        updated_suffix = f" · updated {updated_at}" if updated_at else ""
        text = f"✅ Ready — {ep_count} episodes | {n_stories:,} stories indexed{updated_suffix}"
        colour = "#16a34a"; bg = "#052e16"
    return (
        f'<p style="margin:0 0 10px;padding:7px 14px;border-radius:8px;'
        f'background:{bg};border:1px solid {colour}33;'
        f'color:{colour};font-size:12px;font-weight:600;display:inline-block;">'
        f'{text}</p>'
    )

def get_status_text():
    return get_status_html()


def _episode_choices():
    if not episodes:
        return ["(No episodes loaded — check connection)"]
    return [f"Ep {ep.get('number','?')}: {ep.get('title','Unknown')}" for ep in episodes]


def _build_query(episode_label: str) -> str:
    if not episode_label or not episodes:
        return episode_label or ""
    m = re.match(r"Ep\s+(\S+):", episode_label)
    ep_num = m.group(1) if m else None
    for ep in episodes:
        if str(ep.get("number", "")).strip() == (ep_num or "").strip():
            parts = []
            if ep.get("title"):
                parts.append(ep["title"])
            if ep.get("description"):
                parts.append(ep["description"][:300])
            if ep.get("stories"):
                parts.append(ep["stories"])
            if ep.get("story_texts"):
                parts.append(ep["story_texts"][:1500])
            return " ".join(parts) if parts else episode_label
    return episode_label


# Flair → pill colour (background, text)
FLAIR_COLOURS: dict[str, tuple[str, str]] = {
    "Psychological Horror":    ("#7c3aed", "#fff"),
    "Supernatural ":           ("#1d4ed8", "#fff"),
    "Supernatural":            ("#1d4ed8", "#fff"),
    "Cosmic Horror/Lovecraftian": ("#0f172a", "#e2e8f0"),
    "Body Horror":             ("#b91c1c", "#fff"),
    "Creature Feature":        ("#15803d", "#fff"),
    "Journal/Data Entry":      ("#92400e", "#fef3c7"),
    "Existential Horror":      ("#475569", "#fff"),
    "Comedy-Horror":           ("#d97706", "#fff"),
    "Surreal Horror":          ("#6d28d9", "#fff"),
    "Sci-Fi Horror":           ("#0e7490", "#fff"),
    "Gothic Horror":           ("#3f3f46", "#fff"),
    "Fantasy Horror":          ("#065f46", "#fff"),
    "Haunting/Possession":     ("#4c1d95", "#fff"),
    "Poetry Horror":           ("#9d174d", "#fff"),
    "ARG":                     ("#1e3a5f", "#bfdbfe"),
}

def _flair_pill(flair: str) -> str:
    flair = (flair or "").strip()
    if not flair:
        return ""
    bg, fg = FLAIR_COLOURS.get(flair, ("#374151", "#fff"))
    return (
        f'<span style="display:inline-block;padding:2px 9px;border-radius:12px;'
        f'font-size:11px;font-weight:600;background:{bg};color:{fg};'
        f'letter-spacing:.3px;margin-bottom:4px;">{flair}</span>'
    )

def _sim_bar(sim: float) -> str:
    pct = int(sim * 100)
    colour = "#16a34a" if pct >= 70 else "#d97706" if pct >= 45 else "#6b7280"
    bar_w = max(4, pct)
    return (
        f'<span style="display:inline-flex;align-items:center;gap:6px;">'
        f'<span style="display:inline-block;width:{bar_w}px;height:7px;'
        f'border-radius:4px;background:{colour};"></span>'
        f'<span style="font-size:12px;color:{colour};font-weight:700;">{pct}% match</span>'
        f'</span>'
    )

def _story_card(rank: int, title: str, url: str, sim: float,
                flair: str = "", author: str = "", preview: str = "",
                score: int = 0, num_comments: int = 0) -> str:
    preview = (preview or "").strip()[:280]
    preview_html = (
        f'<p style="margin:8px 0 0;font-size:13px;color:#94a3b8;line-height:1.5;">'
        f'{preview}{"…" if len(preview) == 280 else ""}</p>'
        if preview else ""
    )
    meta_parts = []
    if author:
        meta_parts.append(f'u/{author}')
    if score:
        meta_parts.append(f'▲ {score:,}')
    if num_comments:
        meta_parts.append(f'💬 {num_comments}')
    meta_html = (
        f'<span style="font-size:11px;color:#64748b;">{" · ".join(meta_parts)}</span>'
        if meta_parts else ""
    )
    return f"""
<div style="border:1px solid #1e293b;border-radius:10px;padding:14px 16px;
            margin-bottom:10px;background:#0f172a;">
  <div class="cc-row" style="display:flex;justify-content:space-between;align-items:flex-start;
              flex-wrap:wrap;gap:4px;">
    <a href="{url}" target="_blank"
       style="font-size:15px;font-weight:600;color:#e2e8f0;text-decoration:none;
              flex:1;min-width:0;padding-right:8px;">
      {rank}. {title}
    </a>
    {_sim_bar(sim)}
  </div>
  <div style="margin-top:6px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
    {_flair_pill(flair)}
    {meta_html}
  </div>
  {preview_html}
</div>"""

# ---------------------------------------------------------------------------
# Find Stories
# ---------------------------------------------------------------------------
def _render_results(results, episode_label, refined=True):
    ep_display = episode_label.split("—")[0].strip() if "—" in episode_label else episode_label
    badge = (
        '<span style="font-size:11px;color:#16a34a;font-weight:600;">✓ Refined</span>'
        if refined else
        '<span style="font-size:11px;color:#d97706;font-weight:600;">⏳ Refining…</span>'
    )
    header = (
        f'<h3 style="margin-bottom:4px;">Stories similar to <em>{ep_display}</em> {badge}</h3>'
        f'<p style="color:#64748b;font-size:13px;margin-top:0;margin-bottom:14px;">'
        f'Showing <strong>{len(results)}</strong> results</p>'
    )
    cards = "".join(
        _story_card(
            rank=i,
            title=p.get("title", "Unknown"),
            url=p.get("url", "#"),
            sim=p.get("similarity_score", 0),
            flair=p.get("flair", ""),
            author=p.get("author", ""),
            preview=(p.get("selftext") or ""),
            score=p.get("score", 0),
            num_comments=p.get("num_comments", 0),
        )
        for i, p in enumerate(results, 1)
    )
    return header + f'<div class="results-grid">{cards}</div>'


def search_stories(episode_label, n_results, popularity_weight=0.0):
    if not episode_label or episode_label.startswith("("):
        yield "<p style='color:#64748b;font-style:italic;'>Select an episode above to find similar stories.</p>"
        return
    if not all_posts or rag.story_index is None:
        yield "<p style='color:#64748b;font-style:italic;'>Index is still loading — please wait a moment and try again.</p>"
        return

    yield "<p style='color:#64748b;font-style:italic;'>🔍 Searching…</p>"

    query = _build_query(episode_label)
    k = int(n_results)
    pop_w = popularity_weight / 100

    # Pass 1: fast retrieval (no cross-encoder) — show immediately
    fast = rag.search(query, k=k, popularity_weight=pop_w, skip_rerank=True)
    if fast:
        yield _render_results(fast, episode_label, refined=False)

    # Pass 2: rerank with cross-encoder and update
    refined = rag.search(query, k=k, popularity_weight=pop_w, skip_rerank=False)
    if not refined:
        yield f"<p style='color:#64748b;font-style:italic;'>No stories found for <strong>{episode_label}</strong>.</p>"
        return
    yield _render_results(refined, episode_label, refined=True)


def refresh_data():
    """Re-read cache files from disk (picks up the daily data update without
    re-embedding anything already indexed) and report the current status."""
    global rag
    rag = CreepcastRAG()

    _, ep_update = initialize()
    return get_status_html(), ep_update, "<p style='color:#64748b;font-style:italic;'>Data refreshed. Select an episode to search.</p>"


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Background init
# ---------------------------------------------------------------------------
print("Starting CreepCast Story Finder…")
_init_status = "⏳ Loading index — click <strong>Refresh</strong> in a minute to check if ready…"
_init_episodes = []
_init_done = threading.Event()

def _background_init():
    global _init_status, _init_episodes
    _, ep_update = initialize()
    _init_status = get_status_html()
    _init_episodes = ep_update["choices"] if isinstance(ep_update, dict) else _episode_choices()
    _init_done.set()
    print("Background init complete.")

threading.Thread(target=_background_init, daemon=True).start()


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
CSS = """
/* ── base ── */
*, *::before, *::after { box-sizing:border-box; }
body, .gradio-container { background:#0a0f1a !important; }
.gradio-container {
  max-width:100% !important; width:100% !important; margin:0 !important;
  padding-left:32px !important; padding-right:32px !important; }
/* kill white wrapper backgrounds */
.gradio-container .gap, .gradio-container .form,
.gradio-container .block, .svelte-1gfkn6j,
div.gradio-textbox, div.gradio-dropdown, div.gradio-slider {
  background:transparent !important; border:none !important; }

/* ── header ── */
.cc-header { text-align:center; padding:28px 16px 14px; }
.cc-header h1 { font-size:2rem; font-weight:800; color:#f1f5f9;
                margin:0 0 6px; letter-spacing:-0.5px; }
.cc-header p  { color:#94a3b8; font-size:14px; margin:0; line-height:1.6; }
.cc-header a  { color:#818cf8; text-decoration:none; }
.cc-header a:hover { text-decoration:underline; }

/* ── footer ── */
.cc-footer { text-align:center; padding:18px 0 10px;
             border-top:1px solid #1e293b; margin-top:28px; }
.cc-footer a.coffee {
  display:inline-block; background:#FFDD00; color:#000;
  font-size:13px; font-weight:700; padding:7px 18px;
  border-radius:8px; text-decoration:none; }
.cc-footer a.coffee:hover { background:#fbbf24; }

/* ── status chip ── */
.status-chip { margin-bottom:10px; }
.status-chip > div { background:transparent !important; }

/* ── dropdown: cap list height + style ── */
.options, ul.options, [data-testid="dropdown-options"],
.gradio-dropdown ul, .gradio-dropdown .options {
  max-height:260px !important; overflow-y:auto !important;
  background:#0f172a !important; border:1px solid #1e293b !important;
  border-radius:8px !important; }
.gradio-dropdown li, .options li, .gradio-dropdown .item {
  color:#e2e8f0 !important; padding:10px 14px !important;
  font-size:14px !important; background:#0f172a !important; }
.gradio-dropdown li:hover, .options li:hover,
.gradio-dropdown .item:hover { background:#1e293b !important; }
/* selected / active item — prevent white flash */
.gradio-dropdown li[aria-selected="true"],
.gradio-dropdown li.selected,
.gradio-dropdown .item.selected,
.options li[aria-selected="true"],
.options li.selected {
  background:#1e3a5f !important; color:#e2e8f0 !important; }
/* Gradio wraps dropdown list in a plain div — force it dark too */
.gradio-dropdown > div > div,
.gradio-dropdown .dropdown-arrow + div,
[data-testid="dropdown"] > div {
  background:#0f172a !important; }

/* ── dropdown white border — .wrap is the confirmed input container ── */
.gradio-dropdown .wrap {
  border:2px solid #ffffff !important; border-radius:8px !important; }
/* selected value text */
.gradio-dropdown input {
  color:#ffffff !important; font-size:15px !important; font-weight:600 !important;
  -webkit-text-fill-color:#ffffff !important; }
.gradio-dropdown input::placeholder {
  color:#64748b !important; -webkit-text-fill-color:#64748b !important; }

/* ── labels ── */
label { color:#cbd5e1 !important; font-size:13px !important; }

/* ── inputs ── */
textarea, input[type=text], .wrap, select {
  background:#2d3748 !important; border:1px solid #4b5563 !important;
  color:#f1f5f9 !important; border-radius:8px !important; font-size:14px !important; }
textarea::placeholder, input::placeholder { color:#475569 !important; }

/* ── buttons ── */
.primary-btn button {
  background:linear-gradient(135deg,#4f46e5,#7c3aed) !important;
  border:none !important; color:#fff !important; font-weight:700 !important;
  border-radius:10px !important; padding:12px 20px !important;
  width:100% !important; font-size:15px !important; }
.primary-btn button:hover { opacity:.9 !important; }
.secondary-btn button {
  background:#1e293b !important; border:1px solid #334155 !important;
  color:#cbd5e1 !important; border-radius:10px !important;
  padding:12px 16px !important; width:100% !important; font-size:14px !important; }

/* ── tabs ── */
.tab-nav button { color:#94a3b8 !important; background:transparent !important;
                  border-bottom:2px solid transparent !important; font-weight:500 !important; }
.tab-nav button.selected { color:#818cf8 !important;
                            border-bottom-color:#818cf8 !important; }

/* ── results ── */
.results-panel, .results-panel > div { background:transparent !important; }
@media (min-width:800px) {
  .results-grid { display:grid; grid-template-columns:1fr 1fr; gap:0 16px; }
}

/* ── mobile (≤640px) ── */
@media (max-width:640px) {
  .gradio-container { padding-left:12px !important; padding-right:12px !important; }
  .cc-header h1 { font-size:1.5rem !important; }
  .cc-header p  { font-size:13px !important; }

  /* Force every direct child of any gr.Row to be full-width and stacked */
  .mobile-stack { flex-direction:column !important; }
  .mobile-stack > * {
    flex:0 0 100% !important; max-width:100% !important;
    min-width:100% !important; width:100% !important; }

  /* Bigger episode dropdown text */
  .gradio-dropdown input,
  .gradio-dropdown .single-select {
    font-size:16px !important; padding:14px !important; }

  /* Bigger tap targets on buttons */
  .primary-btn button { padding:15px !important; font-size:16px !important;
                         border-radius:12px !important; }
  .secondary-btn button { padding:15px !important; font-size:15px !important; }

  /* Single column results on mobile */
  .results-grid { display:block !important; }

  /* Tighter card padding */
  .cc-card { padding:10px 12px !important; }

  /* Stack title + match bar vertically in result cards */
  .cc-row { flex-direction:column !important; align-items:flex-start !important; }
  .cc-row a { padding-right:0 !important; margin-bottom:6px !important; }
}
"""


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.indigo,
    neutral_hue=gr.themes.colors.slate,
).set(
    body_background_fill="#0a0f1a",
    body_background_fill_dark="#0a0f1a",
    body_text_color="#f1f5f9",
    body_text_color_dark="#f1f5f9",
    input_background_fill="#2d3748",
    input_background_fill_dark="#2d3748",
    input_background_fill_hover="#374151",
    input_background_fill_hover_dark="#374151",
    input_background_fill_focus="#374151",
    input_background_fill_focus_dark="#374151",
    input_border_color="#4b5563",
    input_border_color_dark="#4b5563",
    input_border_color_hover="#6b7280",
    input_border_color_hover_dark="#6b7280",
    input_border_color_focus="#818cf8",
    input_border_color_focus_dark="#818cf8",
    input_border_width="1px",
    input_placeholder_color="#64748b",
    input_placeholder_color_dark="#64748b",
    block_background_fill="#0a0f1a",
    block_background_fill_dark="#0a0f1a",
    block_border_color="#1e293b",
    block_border_color_dark="#1e293b",
    block_label_text_color="#cbd5e1",
    block_label_text_color_dark="#cbd5e1",
)

with gr.Blocks(title="CreepCast Story Finder", css=CSS, theme=THEME) as demo:

    _sibling_html = (
        f'<p style="margin-top:10px;font-size:13px;color:#94a3b8;">'
        f'{_sibling[0]} — <a href="{_sibling[2]}" target="_blank">{_sibling[1]} →</a></p>'
        if _sibling else ""
    )
    gr.HTML(f"""
    <div class="cc-header">
      <h1>👻 CreepCast Story Finder</h1>
      <p>
        Find <a href="https://reddit.com/r/TalesFromTheCreeps" target="_blank">r/TalesFromTheCreeps</a>
        stories that match your favourite
        <a href="https://creepcast.fandom.com" target="_blank">CreepCast</a> episodes —
        or see which episodes best match <em>your</em> writing.
      </p>
      {_sibling_html}
    </div>
    """)

    status_box = gr.HTML(
        value=_init_status,
        elem_classes="status-chip",
    )

    episode_dd = gr.Dropdown(
        choices=_init_episodes,
        label="🎧 Pick a CreepCast episode",
        info="Choose an episode to find r/TalesFromTheCreeps stories with a similar vibe",
        interactive=True,
        elem_id="ep_dd",
    )

    with gr.Row(elem_classes="mobile-stack"):
        n_slider = gr.Dropdown(
            choices=[5, 10, 15, 20],
            value=10,
            label="Results",
            interactive=True,
        )
        pop_slider = gr.Dropdown(
            choices=[0, 20, 40, 60, 80, 100],
            value=20,
            label="⭐ Popularity weight (0 = pure relevance, 100 = top upvoted)",
            interactive=True,
        )

    with gr.Row(elem_classes="mobile-stack"):
        search_btn = gr.Button("🔍 Find Similar Stories", variant="primary",
                               elem_classes="primary-btn", scale=4)
        refresh_btn = gr.Button("🔄 Refresh", variant="secondary",
                                elem_classes="secondary-btn", scale=1)

    results_html = gr.HTML(
        "<p style='color:#64748b;font-style:italic;'>Select an episode above to find similar stories.</p>",
        elem_classes="results-panel",
    )

    _search_inputs = [episode_dd, n_slider, pop_slider]
    search_btn.click(fn=search_stories, inputs=_search_inputs, outputs=results_html)
    episode_dd.change(fn=search_stories, inputs=_search_inputs, outputs=results_html)

    def _poll_init():
        if _init_done.is_set():
            return _init_status, gr.update(choices=_init_episodes, value=None)
        return _init_status, gr.update(choices=[], value=None)

    demo.load(fn=_poll_init, outputs=[status_box, episode_dd])
    refresh_btn.click(fn=refresh_data, outputs=[status_box, episode_dd, results_html])

    gr.HTML("""
    <div class="cc-footer">
      <a class="coffee" href="https://buymeacoffee.com/drcreepydata" target="_blank">
        ☕ Buy me a coffee
      </a>
      <p style="color:#475569;font-size:12px;margin:10px 0 0;">
        Data from <a href="https://reddit.com/r/TalesFromTheCreeps" target="_blank"
        style="color:#64748b;">r/TalesFromTheCreeps</a> via Arctic Shift ·
        <a href="https://feeds.megaphone.fm/creepcast" target="_blank"
        style="color:#64748b;">CreepCast RSS</a>
      </p>
    </div>
    """)


demo.queue()

if __name__ == "__main__":
    demo.launch()
