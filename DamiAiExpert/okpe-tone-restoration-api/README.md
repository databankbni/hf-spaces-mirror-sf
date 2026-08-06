---
title: Okpe Tone Restoration API
emoji: 🔤
colorFrom: blue
colorTo: green
sdk: docker
pinned: false
license: mit
---

# Okpe Tone Restoration API

FastAPI deployment for an Okpe BiLSTM tone-mark restoration model. The service accepts plain Okpe text and returns a version with predicted tone marks and diacritics restored.

This repository is structured so it can run locally, serve a small browser frontend, expose Swagger/OpenAPI documentation, and deploy directly to Hugging Face Spaces as a Docker Space.

## Features

- REST API for Okpe tone-mark restoration.
- Built-in Swagger UI at `/docs`.
- Browser frontend at `/`.
- CORS enabled for frontend integration.
- Docker-ready Hugging Face Space configuration.
- Packaged trained model artifacts included in `model_artifacts/`.

## Project Structure

```text
.
|-- app.py
|-- model_service.py
|-- requirements.txt
|-- Dockerfile
|-- README.md
|-- deploy_to_huggingface.ps1
|-- model_artifacts/
|   |-- okpe_bilstm_crf.weights.h5
|   |-- okpe_grapheme_char2idx.pkl
|   |-- okpe_grapheme_idx2char.pkl
|   `-- okpe_model_metadata.json
`-- static/
    |-- index.html
    |-- script.js
    `-- styles.css
```

## Model Summary

The deployed model is a grapheme-level Okpe tone restoration model trained from paired plain and diacritic text.

Model metadata:

- `vocab_size`: 89
- `maxlen`: 227
- `embed_dim`: 128
- `hidden_units`: 256
- `dropout_rate`: 0.3
- `use_crf`: false
- Architecture reconstructed at startup:
  `Embedding -> BiLSTM -> Dropout -> BiLSTM -> Dropout -> TimeDistributed Dense(128) -> TimeDistributed Dense(vocab_size)`

Although the weights file is named `okpe_bilstm_crf.weights.h5`, the saved metadata sets `use_crf` to `false`, so this deployment uses the TimeDistributed Softmax output path.

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the browser frontend. |
| `GET` | `/docs` | Swagger UI for API testing and OpenAPI documentation. |
| `GET` | `/openapi.json` | Raw OpenAPI schema. |
| `GET` | `/health` | Health check endpoint. |
| `GET` | `/model-info` | Returns model metadata and available artifact names. |
| `POST` | `/restore` | Restores Okpe tone marks for submitted text. |

## Restore Request

`POST /restore`

```json
{
  "text": "Ne otore akpo na o havwo reghe reghe feefe."
}
```

## Restore Response

```json
{
  "input": "Ne otore akpo na o havwo reghe reghe feefe.",
  "normalized_input": "Ne otore akpo na o havwo reghe reghe feefe.",
  "restored": "...",
  "grapheme_count": 43,
  "processed_grapheme_count": 43,
  "truncated": false
}
```

`truncated` becomes `true` when the submitted text exceeds the model maximum length of 227 graphemes. In that case, only the first 227 graphemes are processed.

## Example API Calls

Using `curl`:

```bash
curl -X POST "http://localhost:7860/restore" \
  -H "Content-Type: application/json" \
  -d "{\"text\":\"Ne otore akpo na o havwo reghe reghe feefe.\"}"
```

Using JavaScript:

```javascript
const response = await fetch("https://<space-subdomain>.hf.space/restore", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    text: "Ne otore akpo na o havwo reghe reghe feefe.",
  }),
});

const result = await response.json();
console.log(result.restored);
```

## Local Development

Create and activate a Python environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the API:

```bash
uvicorn app:app --host 0.0.0.0 --port 7860 --reload
```

Open:

- Frontend: `http://localhost:7860/`
- Swagger UI: `http://localhost:7860/docs`
- Health check: `http://localhost:7860/health`

## Docker

Build the container:

```bash
docker build -t okpe-tone-restoration-api .
```

Run the container:

```bash
docker run --rm -p 7860:7860 okpe-tone-restoration-api
```

Then open `http://localhost:7860/`.

## Deploying to Hugging Face Spaces

This repository is configured as a Hugging Face Docker Space through the README front matter:

```yaml
sdk: docker
```

To deploy manually:

1. Create a new Space on Hugging Face.
2. Choose `Docker` as the Space SDK.
3. Push this repository to the Space repository.

Hugging Face Space repos use git. A typical remote looks like:

```bash
git remote add hf https://huggingface.co/spaces/<username>/<space-name>
git push hf main
```

You can also use the provided PowerShell helper:

```powershell
$env:HF_TOKEN = "your_huggingface_write_token"
.\deploy_to_huggingface.ps1 -SpaceId "your-username/okpe-tone-restoration-api"
```

The deployed app will be available at:

```text
https://<username>-<space-name>.hf.space/
```

Swagger will be available at:

```text
https://<username>-<space-name>.hf.space/docs
```

## Frontend Integration

Any frontend can call the API through `POST /restore`.

Recommended integration flow:

1. Capture plain Okpe text from a text area or editor.
2. Send the text as JSON to `/restore`.
3. Display the `restored` field returned by the API.
4. Check `truncated` and notify users when input exceeds the model limit.

Minimal request payload:

```json
{
  "text": "Plain Okpe text"
}
```

Minimal response field to display:

```json
{
  "restored": "Tone-marked Okpe text"
}
```

## Implementation Notes

- `model_service.py` loads model metadata, vocabularies, and weights from `model_artifacts/`.
- Text is normalized with Unicode NFC before inference.
- Input is split into grapheme-like units so combining marks stay attached to their base characters.
- The API removes existing diacritics from input graphemes before prediction.
- Inference is case-insensitive, and capitalization from the input is restored in the result.
- Decoding is restricted to tone-marked variants of each input base grapheme, so the model cannot replace one letter with another.
- Unknown graphemes are mapped to `<UNK>` if present in the model vocabulary.
- Sequences are padded or truncated to the model `maxlen`.

## Limitations

- The model only processes up to 227 graphemes per request.
- Predictions depend on the training corpus and may be unreliable for out-of-domain text.
- The first inference after startup can be slower because TensorFlow loads the model into memory.
- The deployment uses CPU TensorFlow by default through `tensorflow-cpu`.

## Troubleshooting

If the app fails during startup:

- Confirm all files in `model_artifacts/` are present.
- Confirm the Docker build installs `tensorflow-cpu`.
- Check Hugging Face Space logs for import errors or memory limits.

If `/restore` returns a 500 error:

- Check that `okpe_bilstm_crf.weights.h5` matches the architecture in `model_service.py`.
- Check that the pickle vocabulary files are readable.
- Try a shorter input sentence to rule out oversized input issues.

## License

MIT
