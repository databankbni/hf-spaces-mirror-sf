# Hugging Face Spaces deploy commands

This directory is ready to deploy as a free Docker Space.

Required once:

```bash
hf auth login
```

Then:

```bash
cd /Users/matteolamponi/shopper-workspace/rapidapi/local-business-intelligence-api/deploy/huggingface-space
hf repo create local-business-intelligence-api --type space --space_sdk docker --yes
hf upload rickyalvarez185/local-business-intelligence-api . . --repo-type space
```

Expected stable URL:

```text
https://rickyalvarez185-local-business-intelligence-api.hf.space
```

Verify:

```bash
curl https://rickyalvarez185-local-business-intelligence-api.hf.space/health
curl https://rickyalvarez185-local-business-intelligence-api.hf.space/openapi.json
```
