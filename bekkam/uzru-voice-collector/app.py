"""Web voice collector for the uz+ru fine-tuning dataset.

A Gradio app (deploy on Hugging Face Spaces, free tier). Anyone opens the URL,
enters a name, reads the shown sentence into the mic, and submits. Each clip is
uploaded to a PRIVATE Hugging Face dataset repo as an (audio, meta) pair, so
recordings never become public and multiple people can contribute from anywhere.

Environment (set as Space secrets/variables, NOT in code):
    HF_TOKEN     — a Hugging Face WRITE token
    DATASET_REPO — target dataset repo, e.g. "yourname/uzru-voices"
"""
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import gradio as gr
from huggingface_hub import CommitOperationAdd, HfApi

DATASET_REPO = os.environ["DATASET_REPO"]
HF_TOKEN = os.environ["HF_TOKEN"]
api = HfApi(token=HF_TOKEN)

SENTENCES = [
    ln.strip()
    for ln in Path("sentences.txt").read_text(encoding="utf-8").splitlines()
    if ln.strip() and not ln.startswith("#")
]
TOTAL = len(SENTENCES)
UPLOAD_RETRIES = 4


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", name.strip())[:40] or "anon"


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "too many requests" in msg or "rate limit" in msg


def _save_recording(audio_path: str, meta_bytes: bytes, base: str) -> str:
    """Save audio + meta as a SINGLE commit to halve the repo commit rate
    (Hugging Face caps commits per hour). Returns "" on success, "rate_limit"
    if the hourly commit limit is hit, or raises on other errors."""
    last_exc = None
    for attempt in range(UPLOAD_RETRIES):
        try:
            api.create_commit(
                repo_id=DATASET_REPO,
                repo_type="dataset",
                operations=[
                    CommitOperationAdd(path_in_repo=f"audio/{base}.wav", path_or_fileobj=audio_path),
                    CommitOperationAdd(path_in_repo=f"meta/{base}.json", path_or_fileobj=meta_bytes),
                ],
                commit_message=f"add {base}",
            )
            return ""
        except Exception as exc:
            last_exc = exc
            if _is_rate_limit(exc):
                return "rate_limit"  # retrying soon won't help; the window is hourly
            time.sleep(1.5 * (attempt + 1))
    raise last_exc


def submit(audio_live, audio_saved, speaker, idx):
    idx = int(idx)
    # Prefer the path captured on stop_recording (reliable on mobile); fall back
    # to the component's live value for desktop where it's ready immediately.
    audio_path = audio_saved or audio_live
    if not speaker or not speaker.strip():
        return "⚠️ Сначала введите имя вверху.", idx, SENTENCES[idx], None, _progress(idx), None
    if not audio_path:
        return "⚠️ Сначала запишите аудио (кнопка микрофона).", idx, SENTENCES[idx], None, _progress(idx), None

    sentence = SENTENCES[idx]
    uid = uuid.uuid4().hex[:10]
    base = f"{_safe(speaker)}_{idx:03d}_{uid}"
    meta = {
        "text": sentence,
        "speaker": speaker.strip(),
        "sentence_id": idx,
        "audio": f"audio/{base}.wav",
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    meta_bytes = json.dumps(meta, ensure_ascii=False).encode("utf-8")
    try:
        result = _save_recording(audio_path, meta_bytes, base)
    except Exception as exc:  # surface unexpected upload failures; keep the take
        return f"❌ Не удалось сохранить: {exc}", idx, sentence, None, _progress(idx), audio_path

    if result == "rate_limit":
        # Keep the recording (audio_saved) so the contributor can retry later.
        return (
            "⏳ Сервис временно перегружен (лимит Hugging Face). Подождите ~30 минут "
            "и нажмите «Отправить» снова. Ранее записанное не потеряно.",
            idx, sentence, None, _progress(idx), audio_path,
        )

    nxt = (idx + 1) % TOTAL
    return f"✅ Сохранено! ({idx + 1} из {TOTAL})", nxt, SENTENCES[nxt], None, _progress(nxt), None


def skip(idx):
    idx = int(idx)
    nxt = (idx + 1) % TOTAL
    return "⏭ Пропущено.", nxt, SENTENCES[nxt], None, _progress(nxt), None


def _progress(idx: int) -> str:
    return f"Фраза {int(idx) + 1} из {TOTAL}"


def _random_start():
    """Pick a random starting sentence for each new page load, so many
    contributors spread their recordings evenly across all sentences instead
    of everyone piling onto the first ones."""
    idx = random.randrange(TOTAL)
    return idx, SENTENCES[idx], _progress(idx)


with gr.Blocks(title="Сбор голосов (uz+ru)") as demo:
    gr.Markdown(
        "# 🎙️ Запись фраз для распознавания речи\n"
        "Введите имя, затем читайте каждую фразу вслух и нажимайте **Отправить**. "
        "Читайте естественно, как говорите в жизни. Спасибо за помощь!"
    )
    idx_state = gr.State(0)
    audio_saved = gr.State(None)  # filepath captured the moment recording stops
    speaker = gr.Textbox(label="Ваше имя (латиницей)", placeholder="masalan: Bekzod")
    progress = gr.Markdown(_progress(0))
    sentence_box = gr.Textbox(value=SENTENCES[0], label="Прочитайте вслух", interactive=False)
    audio = gr.Audio(sources=["microphone"], type="filepath", label="Запись")
    with gr.Row():
        submit_btn = gr.Button("Отправить и дальше", variant="primary")
        skip_btn = gr.Button("Пропустить")
    status = gr.Markdown()

    # Capture the recording as soon as it stops — this reliably carries the file
    # to the server on mobile, before the user taps "Отправить".
    audio.stop_recording(lambda p: p, inputs=[audio], outputs=[audio_saved])
    audio.clear(lambda: None, inputs=None, outputs=[audio_saved])

    submit_btn.click(
        submit,
        inputs=[audio, audio_saved, speaker, idx_state],
        outputs=[status, idx_state, sentence_box, audio, progress, audio_saved],
    )
    skip_btn.click(
        skip,
        inputs=[idx_state],
        outputs=[status, idx_state, sentence_box, audio, progress, audio_saved],
    )

    # Each visitor (and each reload) starts on a random sentence for even coverage.
    demo.load(_random_start, inputs=None, outputs=[idx_state, sentence_box, progress])


if __name__ == "__main__":
    demo.launch()
