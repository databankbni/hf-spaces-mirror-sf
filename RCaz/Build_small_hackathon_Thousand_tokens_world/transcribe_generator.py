import base64
import io
import json

import modal
from starlette.responses import JSONResponse

app = modal.App("cohere-transcriber")

transcribe_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "torch>=2.5.0",
    "transformers>=5.4.0",
    "huggingface_hub",
    "fastapi[standard]",
    "requests",
)

hf_cache_vol = modal.Volume.from_name("huggingface-cache", create_if_missing=True)

MODEL_NAME = "CohereLabs/cohere-transcribe-03-2026"
SAMPLE_RATE = 16000


@app.cls(
    image=transcribe_image,
    gpu="T4",
    timeout=300,
    scaledown_window=300,
    volumes={"/root/.cache/huggingface": hf_cache_vol},
    secrets=[modal.Secret.from_name("huggingface")],
)
class CohereTranscriber:
    def __init__(self):
        from transformers import AutoProcessor, CohereAsrForConditionalGeneration

        self.processor = AutoProcessor.from_pretrained(MODEL_NAME)
        self.model = CohereAsrForConditionalGeneration.from_pretrained(
            MODEL_NAME, device_map="auto"
        )

    @modal.fastapi_endpoint(method="POST")
    def transcribe(self, body: dict) -> JSONResponse:
        from transformers.audio_utils import load_audio
        import requests as _requests

        audio_bytes = None

        if "audio" in body:
            audio_bytes = base64.b64decode(body["audio"])
        elif "audio_url" in body:
            resp = _requests.get(body["audio_url"], timeout=60)
            resp.raise_for_status()
            audio_bytes = resp.content
        else:
            return JSONResponse(
                {"error": "Provide either `audio` (base64 WAV) or `audio_url`"},
                status_code=400,
            )

        audio = load_audio(io.BytesIO(audio_bytes), sampling_rate=SAMPLE_RATE)

        inputs = self.processor(
            audio, sampling_rate=SAMPLE_RATE, return_tensors="pt", language="en"
        )
        inputs.to(self.model.device, dtype=self.model.dtype)

        outputs = self.model.generate(**inputs, max_new_tokens=256)
        transcription = self.processor.decode(outputs, skip_special_tokens=True)

        return JSONResponse({"transcription": transcription})


@app.local_entrypoint()
def main(audio_path: str = None):
    import httpx

    if not audio_path:
        audio_path = input("Path to audio file: ").strip()

    with open(audio_path, "rb") as f:
        audio_b64 = base64.b64encode(f.read()).decode()

    transcriber = CohereTranscriber()
    url = transcriber.transcribe.web_url
    resp = httpx.post(url, json={"audio": audio_b64}, timeout=120)
    print(json.dumps(resp.json(), indent=2))
