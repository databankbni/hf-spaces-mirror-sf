---
title: XmovAvatar Bank Card Loss Reporting
emoji: 🏦
colorFrom: red
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---

# XmovAvatar Bank Card Loss Reporting Demo

An intelligent bank card loss reporting agent powered by XmovAvatar SDK, with multi-step form workflow and voice interaction.

## Try It

https://huggingface.co/spaces/MF625/bank-loss-report

## Features

- Voice Interaction: Press-to-talk, ASR + LLM agent
- Multi-Step Form: Card number → ID number → Loss reason
- Widget System: Picker, input, confirm widgets
- State Machine: Form workflow management
- Digital Human: Real-time lip-sync with custom background

## Local Development

```bash
pnpm install
pnpm dev
```

## Get Credentials

1. Register at [Xmov Avatar Console](https://xingyun3d.com/?utm_campaign=daily&utm_source=Huggingface&utm_medium=&utm_term=&utm_content=)
2. Use invite code **JMYA4QRYZU** (1000 credits)
3. Create a landscape app → Copy APP ID / SECRET

## Tech Stack

Vue 3 + TypeScript + Vite + XmovAvatar SDK + OpenAI SDK

## Technical Manual

See [TECH.md](TECH.md)
