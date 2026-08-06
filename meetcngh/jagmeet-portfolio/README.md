---
title: Jagmeet Singh Portfolio
emoji: 👨‍💻
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
---

# Portfolio - Jagmeet Singh

Personal portfolio website showcasing experience, skills, and contact form.

## Deployment

This app runs on Hugging Face Spaces with Docker.

### Required Secrets (set in HF Space Settings → Variables and secrets)

| Variable | Description |
|----------|-------------|
| `CONTACT_EMAIL` | Your Gmail address for receiving messages |
| `SMTP_PASSWORD` | Gmail App Password (16-char code from Google) |
| `SPACE_URL` | Your Space URL (e.g., https://username-portfolio.hf.space) |

### Local Development

```bash
pip install -r requirements.txt
CONTACT_EMAIL=you@gmail.com SMTP_PASSWORD=yourapppassword python app.py
```

Visit http://localhost:7860
