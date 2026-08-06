import gradio as gr
from transformers import AutoProcessor, MusicgenForConditionalGeneration
import torch

# Chargement du modèle MusicGen
model_id = "facebook/musicgen-small"
processor = AutoProcessor.from_pretrained(model_id)
model = MusicgenForConditionalGeneration.from_pretrained(model_id)

# Presets BlackGold
presets = {
    "Rituel Astral": "cosmic ritual with deep drums and celestial choirs",
    "Accordéon Transdimensionnel": "mutant accordion with glitch effects and medieval harmonics",
    "Tambours du Néant": "dark void drums echoing in infinite space",
    "Foxtrot Cosmique": "cosmic foxtrot with luminous synths and stellar rhythm",
    "Auvergnat Mutant": "auvergne folk mutated with futuristic bass and ritual chants"
}

history = []

def generate_music(prompt, duration):
    inputs = processor(
        text=[prompt],
        padding=True,
        return_tensors="pt"
    )

    audio_values = model.generate(
        **inputs,
        max_new_tokens=int(duration * 50)
    )

    audio = audio_values[0, 0].detach().cpu().numpy()
    return (16000, audio)

def generate_music_with_preset(preset, prompt, duration):
    if preset:
        base = presets.get(preset, "")
        if prompt:
            prompt = base + " — " + prompt
        else:
            prompt = base
    audio = generate_music(prompt, duration)
    history.append({"preset": preset, "prompt": prompt, "duration": duration})
    return audio, history

def rituel_mode():
    return "sacred cosmic ritual with drums, choirs, and astral resonance"

with gr.Blocks(theme=gr.themes.Monochrome()) as demo:
    gr.Markdown("# 🎵 **BlackGold MusicGen Studio**")
    gr.Markdown("Transforme un texte en musique rituelle, cosmique ou médiévale.")

    gr.Markdown("""
<style>
body {
    background: radial-gradient(circle at top, #2b2b2b 0, #050505 45%, #000000 100%);
}
</style>
""")

    with gr.Row():
        preset_choice = gr.Dropdown(
            choices=list(presets.keys()),
            label="Preset BlackGold",
            value=None
        )
        duration = gr.Slider(1, 30, value=10, label="Durée (secondes)")

    prompt = gr.Textbox(
        label="Description musicale",
        placeholder="Ex: rituel astral auvergnat dans un volcan cosmique…"
    )

    with gr.Row():
        generate_btn = gr.Button("✨ Générer la musique")
        rituel_btn = gr.Button("🔥 Mode Rituel BlackGold")

    output_audio = gr.Audio(label="Résultat")
    history_box = gr.JSON(label="Historique des générations")

    rituel_btn.click(fn=rituel_mode, inputs=None, outputs=prompt)
    generate_btn.click(
        fn=generate_music_with_preset,
        inputs=[preset_choice, prompt, duration],
        outputs=[output_audio, history_box]
    )

demo.launch()



