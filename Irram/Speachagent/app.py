import gradio as gr
import torch
from transformers import pipeline
import numpy as np
from scipy.signal import resample
import scipy.io.wavfile as wavfile
import io

# ---------------------------------------------------------------------------
# Model loading
# ---------------------------------------------------------------------------
# 1) MusicGen -> generates the instrumental backing track from a text prompt
# 2) Bark      -> generates the actual spoken/sung vocal track from your lyrics
#
# Bark supports musical/expressive delivery: wrapping text in "♪ ... ♪"
# nudges it toward a sung, melodic delivery instead of flat speech.
try:
    print("Loading MusicGen model...")
    music_syn = pipeline("text-to-audio", model="facebook/musicgen-small", device="cpu")
except Exception as e:
    print(f"Error loading MusicGen: {e}")
    music_syn = None

try:
    print("Loading Bark TTS model (for singing the lyrics)...")
    vocal_syn = pipeline("text-to-speech", model="suno/bark-small", device="cpu")
except Exception as e:
    print(f"Error loading Bark: {e}")
    vocal_syn = None


def _resample_audio(audio, orig_sr, target_sr):
    """Resample a 1D float32 array from orig_sr to target_sr."""
    if orig_sr == target_sr:
        return audio
    n_target = int(round(len(audio) * target_sr / orig_sr))
    return resample(audio, n_target).astype(np.float32)


def _fit_length(audio, target_len):
    """Pad with silence or loop audio so it matches target_len samples."""
    if len(audio) == target_len:
        return audio
    if len(audio) > target_len:
        return audio[:target_len]
    # Loop the audio to fill the remaining length (works for both
    # short vocal clips and short instrumental clips)
    reps = int(np.ceil(target_len / len(audio)))
    return np.tile(audio, reps)[:target_len]


def generate_song(lyrics, genre, voice_preset, delivery_mode):
    if not lyrics.strip():
        return None, "Please write some lyrics first!"

    if music_syn is None or vocal_syn is None:
        return None, "Models failed to load. Check the server logs."

    try:
        # ------------------------------------------------------------
        # 1. Generate the sung/spoken vocal track from the actual lyrics
        # ------------------------------------------------------------
        # IMPORTANT: wrapping EVERY line in ♪ (the old approach) pushes Bark
        # toward wordless melodic humming instead of pronouncing your words —
        # that's why it can sound like "just more music". A single ♪ marker
        # at the very start/end nudges a musical tone while still speaking
        # the actual words clearly.
        clean_lyrics = lyrics.strip()
        if delivery_mode == "Sung (melodic)":
            sung_text = f"♪ {clean_lyrics} ♪"
        else:  # "Spoken (clear words)"
            sung_text = clean_lyrics

        vocal_kwargs = {}
        if voice_preset and voice_preset != "Default":
            # Bark's actual generate() kwarg for speaker identity is
            # "history_prompt", not "voice_preset".
            vocal_kwargs["forward_params"] = {"history_prompt": voice_preset}

        vocal_output = vocal_syn(sung_text, **vocal_kwargs)
        vocal_audio = np.squeeze(np.asarray(vocal_output["audio"])).astype(np.float32)
        sr_vocal = vocal_output["sampling_rate"]
        vocal_peak = float(np.max(np.abs(vocal_audio))) if vocal_audio.size else 0.0

        # ------------------------------------------------------------
        # 2. Generate the instrumental backing track
        # ------------------------------------------------------------
        prompt = f"{genre} track, catchy arrangement, studio production, rhythmic beat"

        # Roughly scale instrumental length to the vocal length so the
        # music doesn't cut off (or trail on) far past the singing.
        vocal_duration_sec = len(vocal_audio) / sr_vocal
        # MusicGen (small) produces ~50 tokens/sec of audio at 32kHz.
        target_tokens = int(np.clip(vocal_duration_sec * 50, 128, 1024))

        music_output = music_syn(prompt, forward_params={"max_new_tokens": target_tokens})
        music_audio = np.squeeze(np.asarray(music_output["audio"])).astype(np.float32)
        sr_music = music_output["sampling_rate"]

        # ------------------------------------------------------------
        # 3. Align sample rates and lengths, then mix
        # ------------------------------------------------------------
        target_sr = sr_music  # mix everything at the music's sample rate
        vocal_audio = _resample_audio(vocal_audio, sr_vocal, target_sr)

        target_len = max(len(music_audio), len(vocal_audio))
        music_audio = _fit_length(music_audio, target_len)
        vocal_audio = _fit_length(vocal_audio, target_len)

        # Keep the vocal clearly up front and let the instrumental sit underneath
        mixed_audio = (vocal_audio * 1.1) + (music_audio * 0.45)

        # Normalize to prevent clipping
        max_val = np.max(np.abs(mixed_audio))
        if max_val > 0:
            mixed_audio = mixed_audio / max_val

        # ------------------------------------------------------------
        # 4. Encode to WAV bytes
        # ------------------------------------------------------------
        byte_io = io.BytesIO()
        wavfile.write(byte_io, target_sr, (mixed_audio * 32767).astype(np.int16))

        # Diagnostic info so it's obvious if the vocal track came out silent
        if vocal_peak < 1e-4:
            vocal_note = "⚠️ Vocal track came out silent/near-silent — try 'Spoken' mode or a different voice preset."
        else:
            vocal_note = f"Vocal track OK (peak level {vocal_peak:.3f}, {vocal_duration_sec:.1f}s)."

        return byte_io.getvalue(), f"Composed your {genre} track — {delivery_mode}. {vocal_note}"

    except Exception as build_error:
        return None, f"Audio arrangement failed: {str(build_error)}"


# ---------------------------------------------------------------------------
# Gradio UI
# ---------------------------------------------------------------------------
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 🎤 AI Singing Agent Sandbox")
    gr.Markdown(
        "Type out your custom verses or chorus hooks, choose a backing "
        "instrumentation style, and hear the agent actually sing your words "
        "over the generated music."
    )

    with gr.Row():
        with gr.Column():
            lyrics_input = gr.Textbox(
                label="Write your Lyrics here",
                placeholder="Type your verse lines or complete song blocks...",
                lines=5,
            )
            genre_input = gr.Dropdown(
                choices=[
                    "Lo-Fi Chill Beats",
                    "80s Synthwave Pop",
                    "Acoustic Folk Guitar",
                    "Modern Cyberpunk Techno",
                    "Heavy Rock Anthem",
                    "Deep House Electronic",
                ],
                value="Lo-Fi Chill Beats",
                label="Select Background Music Style",
            )
            voice_input = gr.Dropdown(
                choices=[
                    "Default",
                    "v2/en_speaker_0",
                    "v2/en_speaker_1",
                    "v2/en_speaker_6",
                    "v2/en_speaker_9",
                ],
                value="Default",
                label="Voice Preset (Bark speaker)",
            )
            delivery_input = gr.Radio(
                choices=["Spoken (clear words)", "Sung (melodic)"],
                value="Spoken (clear words)",
                label="Vocal Delivery",
                info="Start with 'Spoken' to confirm your lyrics are audible, then try 'Sung' for a more melodic take.",
            )
            submit_btn = gr.Button("🎵 Compose & Sing Song", variant="primary")

        with gr.Column():
            audio_output = gr.Audio(label="Your Generated Song", type="filepath")
            status_output = gr.Textbox(label="Status Log", interactive=False)

    submit_btn.click(
        fn=generate_song,
        inputs=[lyrics_input, genre_input, voice_input, delivery_input],
        outputs=[audio_output, status_output],
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)