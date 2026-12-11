---
title: Summary Critic
emoji: 🧪
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: A2A agent that evaluates summaries against their source.
---

# Summary Critic – an external agent over A2A

An evaluation agent (LLM-as-a-judge) built with Google ADK and published with the
**A2A protocol** (`to_a2a`). Other agents only need its agent card:

- Agent card: `<PUBLIC_URL>/.well-known/agent-card.json`
- A2A JSON-RPC endpoint: `<PUBLIC_URL>/`
- Health: `<PUBLIC_URL>/health`
- Browser (GET `/`): a short info page with the agent card link; A2A calls are POST on `/`

Send a message `SUMMARY:\n…\n\nSOURCE:\n…` and get back a JSON evaluation (verdict,
overall score, coverage / faithfulness / conciseness / clarity, strengths, issues,
unsupported claims).

## Run locally

```bash
docker build -t summary-critic .
docker run --rm -p 8001:7860 --env-file ../../.env \
  -e PUBLIC_URL=http://localhost:8001 \
  -e GOOGLE_APPLICATION_CREDENTIALS=/creds.json \
  -v $HOME/.config/gcloud/application_default_credentials.json:/creds.json:ro \
  summary-critic
```

Locally it uses Gemini on Vertex AI (the project's `.env`). Without Vertex, set
`GOOGLE_API_KEY` (a Gemini API key) instead.

## Deploy to Hugging Face Spaces

1. Create a Space with SDK **Docker** (e.g. `<user>/summary-critic`).
2. In the Space settings add the **secret** `GOOGLE_API_KEY` and the **variable**
   `PUBLIC_URL=https://<user>-summary-critic.hf.space`.
3. Push this folder (Dockerfile, README.md, requirements.txt, agent.py, main.py) to the
   Space repository. The Space builds the image and serves the agent card.
