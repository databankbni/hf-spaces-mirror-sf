---
title: Automated Copywriting & Tone Transformer
emoji: ✍️
colorFrom: indigo
colorTo: pink
sdk: gradio
python_version: 3.11
app_file: app.py
pinned: false
license: mit
---

# ✍️ Automated Copywriting & Tone Transformer

An enterprise-grade Generative AI copywriting and message tone transformation engine. It is designed to run completely serverless on Hugging Face, locally with free open-source models, or at scale via OpenAI's Batch API.

Exposing a dual-mode workflow, the engine serves both marketing teams generating structured social media copy and individuals looking to rewrite personal/business messages into different target tones.

---

## 🌟 Key Features

* **Dual-Mode Web Application**:
  * **Social Copywriting Generator**: Translates raw product features into platform-compliant posts (Instagram, LinkedIn, Twitter, Email) with headlines, emojis, hashtags, and CTAs.
  * **Message Tone Transformer**: Rewrites business or personal messages into professional, friendly, casual, witty, bold, or creative tones with comparative side-by-side cards.
* **Multi-Provider API Routing**:
  * **OpenAI API**: Standard low-latency completion.
  * **Google Gemini API**: Configured for Google's OpenAI compatibility endpoint, enabling **100% free live generation** via Gemini's free tier.
  * **Ollama (Local AI)**: Automatically detects if Ollama is running on your machine and routes calls to your offline local model (e.g., `llama3.2:1b`), requiring no API keys.
  * **Simulation Mode**: Fallback mockup generator that runs entirely offline.
* **Self-Healing Validation**: Integrates Pydantic pre-validators that automatically truncate copy to fit strict platform limits and clean up formatting issues rather than crashing.
* **Dual Execution Pipelines**:
  * **Real-time Pipeline**: Uses asynchronous concurrent workers bounded by an `asyncio.Semaphore` gate and protected by `tenacity` exponential backoff retry shields.
  * **Bulk Processing Pipeline**: Integrates `openbatch`'s `BatchCollector` to compile queries into validated `.jsonl` files for OpenAI's Batch API (reducing token costs by 50%).

---

## 💻 Local Quickstart

### 1. Installation
Ensure Python 3.10+ is installed, then run:
```bash
pip install -r requirements.txt
```

### 2. Set Up API Keys (Optional)
Export your keys depending on which provider you want to use:
```bash
# For Google Gemini (Recommended Free Tier)
export GEMINI_API_KEY="your_gemini_key_here"

# For OpenAI
export OPENAI_API_KEY="your_openai_key_here"
```
*(If no keys are found, it will check for a local Ollama server, or default to Simulation Mode).*

### 3. Launch the Web UI
Run the Gradio dashboard locally:
```bash
python app.py
```
Open the local URL displayed (usually `http://127.0.0.1:7860`) in your web browser.

### 4. Run via CLI
* **Real-time run**:
  ```bash
  python run.py --product "Smart Coffee Mug" --tone witty +a instagram +a twitter
  ```
* **Bulk batch run (CSV)**:
  ```bash
  python run.py --csv sample_inputs.csv --mode batch
  ```

---

## 🚀 Deploying to Hugging Face Spaces

1. Create a new Gradio Space on [Hugging Face](https://huggingface.co/spaces).
2. Upload the project files:
   * `app.py`
   * `models.py`
   * `cli.py`
   * `prompt_compiler.py`
   * `realtime_pipeline.py`
   * `requirements.txt`
   * `README.md` (This file includes the metadata card defining Gradio config)
3. Go to Space **Settings** -> **Variables and secrets**.
4. Create a secret named **`GEMINI_API_KEY`** (or `OPENAI_API_KEY`) and paste your API key. 
5. The Space will build and run live for anyone to use for free!
