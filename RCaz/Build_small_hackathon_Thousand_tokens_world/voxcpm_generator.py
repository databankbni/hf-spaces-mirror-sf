import io
import os

import modal
from starlette.responses import Response

app = modal.App("voxcpm-generator")

voxcpm_image = (
    modal.Image.debian_slim(python_version="3.12")
    .run_commands("echo cache-bust-2026-06-12-voxcpm")
    .pip_install(
        "voxcpm",
        "fastapi[standard]",
        "soundfile",
        "requests",
        "huggingface_hub",
        "datasets",
        "librosa",
    )
)

hf_cache_vol = modal.Volume.from_name("huggingface-cache", create_if_missing=True)

REFERENCE_AUDIO_PATH = "/root/reference_audio.wav"


@app.cls(
    image=voxcpm_image,
    gpu="T4",
    timeout=600,
    scaledown_window=300,
    volumes={"/root/.cache/huggingface": hf_cache_vol},
    secrets=[modal.Secret.from_name("huggingface")],
)
class VoxCPMGenerator:
    def __init__(self):
        os.environ["TORCHDYNAMO_DISABLE"] = "1"

        from datasets import load_dataset
        import soundfile as sf

        if not os.path.exists(REFERENCE_AUDIO_PATH):
            ds = load_dataset(
                "facebook/voxpopuli",
                "en",
                split="train",
                streaming=True,
                trust_remote_code=True,
            )
            sample = next(iter(ds))
            audio_array = sample["audio"]["array"]
            sr = sample["audio"]["sampling_rate"]
            sf.write(REFERENCE_AUDIO_PATH, audio_array, sr)

        from voxcpm import VoxCPM

        self.model = VoxCPM.from_pretrained("openbmb/VoxCPM2")

    def _synthesize_impl(
        self, text: str, voice_style: str = "", reference_audio: str | None = None
    ) -> bytes:
        if voice_style:
            text = f"({voice_style}){text}"
        ref = reference_audio or REFERENCE_AUDIO_PATH
        print(f"Synthesizing: text=[{text[:80]}...] ref=[{ref}]", flush=True)
        audio = self.model.generate(
            text=text, reference_wav_path=ref, cfg_value=2.0, inference_timesteps=10
        )

        import soundfile as sf

        buf = io.BytesIO()
        sf.write(buf, audio, samplerate=self.model.tts_model.sample_rate, format="WAV")
        buf.seek(0)
        return buf.read()

    @modal.method()
    def _synthesize(
        self, text: str, voice_style: str = "", reference_audio: str | None = None
    ) -> bytes:
        return self._synthesize_impl(text, voice_style, reference_audio)

    @modal.fastapi_endpoint(method="POST")
    def synthesize(self, body: dict) -> Response:
        text = body["text"]
        voice_style = body.get("voice_style", "")
        reference_audio = body.get("reference_audio") or REFERENCE_AUDIO_PATH
        return Response(
            content=self._synthesize_impl(text, voice_style, reference_audio),
            media_type="audio/wav",
        )


@app.local_entrypoint()
def main(
    text: str = "This is a test of the VoxCPM voice synthesis system.",
    voice_style: str = "girl",
):
    gen = VoxCPMGenerator()
    voice_style_str = (voice_style or "girl").lower().strip()
    ref_map = {"girl": REFERENCE_AUDIO_PATH, "surfer": REFERENCE_AUDIO_PATH}
    ref = ref_map.get(voice_style_str, REFERENCE_AUDIO_PATH)
    data = gen._synthesize.remote(text, voice_style_str, ref)
    filename = "voxcpm_output.wav"
    with open(filename, "wb") as f:
        f.write(data)
    print(f"Audio saved to {filename}")
