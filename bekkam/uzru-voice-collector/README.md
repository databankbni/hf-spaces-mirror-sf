---
title: UZ-RU Voice Collector
emoji: 🎙️
colorFrom: indigo
colorTo: purple
sdk: gradio
sdk_version: 4.44.1
python_version: "3.10"
app_file: app.py
pinned: false
---

# Сбор голосов (uz+ru) — веб-запись фраз

Бесплатный сайт: разные люди открывают ссылку, читают фразы вслух, записи
складываются в приватный датасет для обучения модели распознавания речи.

## Как это развернуть (один раз, ~15 минут)

Всё делается на сайте huggingface.co, бесплатно, без установки программ.

### 1. Аккаунт
Зарегистрируйтесь на https://huggingface.co (бесплатно).

### 2. Приватный датасет (куда падают записи)
- Кнопка **New** → **Dataset**.
- Имя, например `uzru-voices`. Поставьте **Private**.
- Полное имя будет вида `ВАШ_ЛОГИН/uzru-voices` — запомните его.

### 3. Токен (ключ на запись)
- Настройки профиля → **Access Tokens** → **Create new token**.
- Тип **Write**. Скопируйте значение (показывается один раз).

### 4. Space (сам сайт)
- Кнопка **New** → **Space**.
- Имя, например `uzru-voice-collector`. SDK: **Gradio**. Можно **Public**
  (публична сама страница-сайт, но записи всё равно уходят в приватный датасет).
- Загрузите в Space три файла из этой папки: `app.py`, `requirements.txt`,
  `sentences.txt` (вкладка **Files** → **Add file** → **Upload files**).

### 5. Секреты Space (связать сайт с датасетом)
В Space: **Settings** → **Variables and secrets** → добавьте:
- Secret **HF_TOKEN** = токен из шага 3.
- Variable **DATASET_REPO** = `ВАШ_ЛОГИН/uzru-voices` из шага 2.

Space пересоберётся сам. Готово — раздавайте ссылку людям.

## Как собрать записи для обучения
На Mac, в папке проекта:

```
HF_TOKEN=ваш_токен ./.venv/bin/python scripts/pull_web_dataset.py ВАШ_ЛОГИН/uzru-voices
```

Скрипт скачает новые голоса, приведёт к нужному формату и добавит в
`dataset/manifest.jsonl` рядом с уже собранными фразами.
