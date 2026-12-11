# Deployment

This guide covers deploying the application to **Cloud Run**.

Complete the local setup in the [main README](../README.md) first:

- [1. Prerequisites](../README.md#1-prerequisites)
- [2. Google Cloud Setup](../README.md#2-google-cloud-setup): project, billing limit, login, Cloud Storage bucket and Agent Platform API
- [4. Project Setup](../README.md#4-project-setup)
- [5. Configure `.env`](../README.md#5-configure-env)
- [6. Run the Application locally](../README.md#6-run-the-application-locally)

## 1. Cloud Run Deployment

The application deploys to Cloud Run as **two services**:

| Service | Description | Port |
|---|---|---|
| **`agentic-ai-engineering`** (main app) | FastAPI + ADK agents (uvicorn), chat UI | 8080 |
| **`summary-critic`** | Our own A2A agent *Summary Critic* (`external_agents/summary_critic`), called by the **Summarize + Evaluate** team | 8080 |

### 1.1 Architecture

```
Cloud Run: agentic-ai-engineering        Cloud Run: summary-critic
┌──────────────────────────────┐   A2A   ┌──────────────────────────┐
│  Main App (port 8080)        │ ──────▶ │  Summary Critic (to_a2a) │
│  FastAPI + ADK agents        │  https  │  agent card + JSON-RPC   │
└──────────────┬───────────────┘         └──────────────────────────┘
               │
               ▼
        Agent Platform APIs
        (Sessions, Memory Bank, RAG Engine, Gemini)
        GCS (Artifacts)
        Cloud Trace (OpenTelemetry)
```

Services the app uses on Cloud Run:

- **VertexAiSessionService**: persistent sessions that survive container restarts and scale-out (backed by Agent Runtime in `europe-west3`)
- **VertexAiMemoryBankService**: long-term agent memory (same Agent Runtime)
- **GcsArtifactService**: artifact storage in Cloud Storage
- **Gemini**: LLM inference via Gemini Enterprise Agent Platform

### 1.2 Key files

| File | Purpose |
|---|---|
| `deploy/Dockerfile` | Main app container image |
| `deploy/service.yaml` | Cloud Run service definition (Knative) |
| `deploy/cloudbuild.yaml` | Cloud Build pipeline: builds and pushes the image, then deploys it |
| `scripts/setup_iam.sh` | One-time setup: enables the APIs and grants the IAM roles |

The image installs exactly the package versions in `uv.lock`, without the `dev` group (test tools). It contains the ADK evaluation tools and `evals/`, so the **🧪 Evals** page also works on Cloud Run (one run must finish within the request timeout, hence max. 3 runs per case). Eval results and the concepts the agents add to the knowledge base are stored in the bucket (`evals/history/`, `okf/`), so they survive deploys.

### 1.3 One-time setup

Run these steps once per project, from the project root. The commands use bash syntax; on Windows, run them in Git Bash.

**1. Enable the APIs and grant the IAM roles:**

```bash
PROJECT_ID=<PROJECT_ID> ./scripts/setup_iam.sh
```

The script enables Agent Platform, Cloud Storage, Cloud Run, Cloud Build, Artifact Registry and Cloud Logging. It then grants roles to two service accounts:

- **Cloud Run runtime service account** (Compute Engine default): Agent Platform, Cloud Storage and logging
- **Cloud Build service account**: push images, deploy to Cloud Run, act as the runtime service account

> **Note:** Newer projects run Cloud Build as the Compute Engine default service account instead of `<PROJECT_NUMBER>@cloudbuild.gserviceaccount.com`. Check which one yours uses, and if it is the Compute Engine one, run the script a second time for it:
>
> ```bash
> gcloud builds get-default-service-account
> PROJECT_ID=<PROJECT_ID> CLOUDBUILD_SA=<PROJECT_NUMBER>-compute@developer.gserviceaccount.com ./scripts/setup_iam.sh
> ```
>
> Run the script with `bash scripts/setup_iam.sh` if it is not executable.

**2. Create the Artifact Registry repository for the images:**

```bash
gcloud artifacts repositories create agentic-ai-engineering \
  --repository-format=docker \
  --location=europe-west3
```

**3. Allow Cloud Trace export:**

OpenTelemetry traces (FastAPI HTTP spans + ADK agent/LLM/tool spans) are exported to **Cloud Trace** automatically on Cloud Run, over OTLP to the Telemetry API (`telemetry.googleapis.com`). Enable that API and give the runtime service account the `cloudtrace.agent` role, which includes the `telemetry.traces.write` permission:

```bash
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')

gcloud services enable telemetry.googleapis.com

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/cloudtrace.agent"
```

View traces in **Cloud Console → Trace → Trace explorer**. Every chat request is its own trace, named `chat <agent>` (e.g. `chat peer_team`), with the ADK spans below it: `invoke_agent`, `generate_content <model>` (tokens, model), `execute_tool <tool>`. Filter by the span attributes `app.agent_id` or `gen_ai.conversation.id` (the session id). The app's log lines carry the same trace id, so Cloud Logging shows a *View trace* link.

Cloud Run's front end marks most incoming requests as *not sampled*; the app ignores that decision (otherwise almost no trace would be recorded) and applies `OTEL_TRACES_SAMPLER_RATIO` instead. Health checks and per-frame WebSocket spans are not traced.

To enable telemetry locally, set `OTEL_ENABLED=true` (requires `gcloud auth application-default login`). To keep only 10 % of traces, set `OTEL_TRACES_SAMPLER_RATIO=0.1`.

**4. Point `deploy/service.yaml` at your bucket:**

Set `GOOGLE_CLOUD_STORAGE_BUCKET` in `deploy/service.yaml` to the bucket you created in the [main README](../README.md#24-create-a-cloud-storage-bucket).

**5. Deploy the Summary Critic (own A2A agent):**

The **Summarize + Evaluate** team calls the Summary Critic over A2A, so it needs its own service with an `https` URL. Cloud Run URLs have the fixed form `https://<service>-<PROJECT_NUMBER>.<region>.run.app`, so the agent card can name its own address from the start:

```bash
PROJECT_ID=$(gcloud config get-value project)
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')

gcloud run deploy summary-critic --source external_agents/summary_critic \
  --region europe-west3 --allow-unauthenticated --memory 512Mi --max-instances 2 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=europe-west3,GOOGLE_GENAI_USE_ENTERPRISE=TRUE,LLM_LOCATION=eu,PUBLIC_URL=https://summary-critic-$PROJECT_NUMBER.europe-west3.run.app
```

`--source` builds the image from `external_agents/summary_critic/Dockerfile` with Cloud Build (the first time it asks to create the repository `cloud-run-source-deploy`). Check the agent card:

```bash
curl https://summary-critic-$PROJECT_NUMBER.europe-west3.run.app/.well-known/agent-card.json
```

The main app finds it through `SUMMARY_CRITIC_CARD_URL` in `deploy/service.yaml`, whose `PROJECT_NUMBER` placeholder Cloud Build fills in. Redeploy the critic only when its code changes. Without it, everything except Summarize + Evaluate works.

### 1.4 Deploy with Cloud Build (recommended)

From the project root:

```bash
gcloud builds submit --region=europe-west3 --config deploy/cloudbuild.yaml .
```

Cloud Build runs in Google Cloud, so you don't need Docker locally. The pipeline:

1. Builds the image from `deploy/Dockerfile` and tags it with the build ID and `latest`
2. Pushes both tags to Artifact Registry: `europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering/agentic-ai-engineering`
3. Fills in the project ID, the project number and the build ID tag in `deploy/service.yaml`, then deploys a new Cloud Run revision
4. Allows public access, so the chat UI opens without login (see [1.6](#16-public-access))

`gcloud builds submit` uploads your local files, including uncommitted changes. `.gcloudignore` decides what is left out: everything in `.gitignore` (such as `.env`, `.venv` and `data/`), **except** the eval sets (`evals/**/*.evalset.json`) and the test knowledge base of the OKF eval (`evals/*/okf/`). They contain course questions, so git ignores them, but the 🧪 Evals page of the deployed app needs them. The knowledge base itself is not in the image – it lives in `gs://<bucket>/okf/`. Check the upload list with `gcloud meta list-files-for-upload .`.

### 1.5 Deploy manually (step by step)

This requires Docker running locally.

**1. Let Docker push to Artifact Registry** (once):

```bash
gcloud auth configure-docker europe-west3-docker.pkg.dev
```

**2. Build and push the image:**

```bash
docker build -t europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering/agentic-ai-engineering:latest \
  -f deploy/Dockerfile .
docker push europe-west3-docker.pkg.dev/<PROJECT_ID>/agentic-ai-engineering/agentic-ai-engineering:latest
```

**3. Deploy the service:**

`deploy/service.yaml` contains the placeholders `PROJECT_ID` and `PROJECT_NUMBER`. Write a copy with your project ID filled in, so the file in the repository stays unchanged:

```bash
sed -e "s|PROJECT_NUMBER|<PROJECT_NUMBER>|g" -e "s|PROJECT_ID|<PROJECT_ID>|g" deploy/service.yaml > /tmp/service.yaml
gcloud run services replace /tmp/service.yaml --region europe-west3
```

> **Note:** If you redeploy with an unchanged `service.yaml`, Cloud Run may see no change and not create a new revision, so the newly pushed `:latest` image isn't picked up. To avoid this, tag each build with a unique tag, as Cloud Build does with the build ID: use e.g. `TAG=$(date +%Y%m%d-%H%M%S)` in place of `latest` in step 2, and add `-e "s|:latest|:$TAG|g"` to the `sed` command above.

### 1.6 Public access

By default, Cloud Run requires IAM authentication, and the URL answers **403 Forbidden** to everyone else. To open the chat UI without login, the service grants `allUsers` the Cloud Run Invoker role:

```bash
gcloud run services add-iam-policy-binding agentic-ai-engineering \
  --region europe-west3 \
  --member="allUsers" \
  --role="roles/run.invoker"
```

- **Cloud Build** (section 1.4) runs this command in its last step on every deploy. Running it again changes nothing.
- **Manual deploy** (section 1.5): run it once after the first deploy.

> **Note:** The app has no login of its own. Anyone with the URL can then use the agents – and also read your conversations, memory facts, artifacts and knowledge base, delete them and run evals; the Gemini calls are billed to your project. Share the URL only with people you trust, or keep the service private (below) and open it with `gcloud run services proxy agentic-ai-engineering --region europe-west3` (http://localhost:8080, uses your own login). The app refuses requests that another website sends from a visitor's browser (same-origin check), but that is no substitute for a login. `deploy/service.yaml` caps the service at 3 instances, and the budget alert from the [main README](../README.md#22-set-a-gcp-billing-limit) notifies you as spending grows.

To make the service private again, remove the binding and delete step 4 from `deploy/cloudbuild.yaml`, otherwise the next deploy grants it again:

```bash
gcloud run services remove-iam-policy-binding agentic-ai-engineering \
  --region europe-west3 \
  --member="allUsers" \
  --role="roles/run.invoker"
```

### 1.7 Verify the deployment and open the UI

Get the service URL:

```bash
gcloud run services describe agentic-ai-engineering \
  --region europe-west3 \
  --format="value(status.url)"
```

The chat UI is served by the same FastAPI container at the root path (`/`). No separate frontend deployment is needed. When the page is served over `https://`, the WebSocket switches to `wss://` and connects back to the same Cloud Run host.

**With public access** (section 1.6, the default with Cloud Build), open the URL directly:

```
https://<SERVICE_URL>/
```

**If you made the service private**, use the Cloud Run local proxy to access it:

```bash
gcloud run services proxy agentic-ai-engineering \
  --region europe-west3 \
  --port 8080
```

Then open **http://localhost:8080** in your browser. The proxy adds your IAM token to every request.

### 1.8 Environment variables

**Set in `deploy/service.yaml`:**

| Variable | Value | Description |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | `PROJECT_ID` | GCP project ID; the placeholder is replaced at deploy time |
| `GOOGLE_CLOUD_LOCATION` | `europe-west3` | Region for Gemini, RAG Engine, Sessions and Memory Bank |
| `GOOGLE_CLOUD_STORAGE_BUCKET` | `agentic-ai-eng-agentic-ai-engineering-515712` | GCS bucket for artifacts and the course documents (`rag/`); change it to your bucket |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `TRUE` | Call Gemini through Agent Platform (not the AI Studio API) |
| `MEMORY_BANK_LOCATION` | `europe-west3` | Region for Agent Runtime (sessions + memory) |
| `LOG_LEVEL` | `INFO` | Minimum log level |
| `DEFAULT_AGENT_ID` | `greeting_agent` | Agent used when a new connection starts |
| `DEFAULT_LLM_MODEL` | `gemini-3.5-flash` | Gemini model for agent LLM calls |
| `LLM_LOCATION` | `eu` | Location for the agents' Gemini calls; the `eu` multi-region keeps processing in the EU and has more capacity than `europe-west3` |
| `SESSION_BACKEND` | `VERTEX` | Persistent sessions in Agent Runtime – the chat's tabs and *All conversations* survive restarts and scale-out (locally the default is `SQLITE`) |
| `RAG_CORPUS` | *(empty)* | RAG corpus resource name; empty means the app reuses the corpus with its display name, or creates one on first use |
| `AGENT_ENGINE_ID` | *(empty)* | Agent Runtime resource ID; empty means the app reuses the runtime named `agentic-ai-engineering-memory`, or creates it if none exists |
| `OTEL_ENABLED` | `true` | Export traces to Cloud Trace |
| `OTEL_TRACES_SAMPLER_RATIO` | `1.0` | Share of requests that are traced |
| `SUMMARY_CRITIC_CARD_URL` | `https://summary-critic-PROJECT_NUMBER.europe-west3.run.app/.well-known/agent-card.json` | Agent card of the own A2A agent Summary Critic (step 5 of 1.3). It must be an **https** URL (or loopback); a Hugging Face Space works too: `https://<user>-summary-critic.hf.space/.well-known/agent-card.json` |
| `MCP_API_KEY` | *(commented out)* | API key for the MCP server at `/mcp`; without it the MCP endpoint is disabled on Cloud Run. Create it with `openssl rand -hex 32 \| gcloud secrets create mcp-api-key --data-file=-`, grant the runtime service account `roles/secretmanager.secretAccessor` on it, then uncomment the entry in `service.yaml` |

**Not set in `deploy/service.yaml`**, so the app's defaults from `app/config.py` apply. To change one, add it to the `env:` list in `deploy/service.yaml`:

| Variable | Default | Description |
|---|---|---|
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Embedding model for Memory Bank |
| `EMBEDDING_LOCATION` | `eu` | Endpoint for the Memory Bank embedding model (EU multi-region) |
| `RAG_EMBEDDING_MODEL` | `text-embedding-005` | Embedding model used when the RAG corpus is created |
| `MEMORY_SCOPE` | `agentic_ai_engineering` | Memory Bank scope shared by all agents (one memory of the user instead of one per agent) |
| `RAG_AUTO_SYNC` | `true` | On start, add files from `gs://<bucket>/rag/` that the corpus does not have yet |
| `RAG_MAX_SEARCHES` | `3` | Max. course document searches per agent and request; after that `search_course_documents` returns `limit_reached` and the agent answers with what it found |
| `WEB_MAX_SEARCHES` | `3` | Max. web searches (`google_search`) per agent and request, same mechanism |
| `OKF_PATH` | *(not set)* | OKF knowledge base; default `app/knowledge/okf`, which is part of the image (no cloud service, no cost) |
| `TEAM_SPAWN_MODE` / `TEAM_HANDOFF_MODE` / `TEAM_EXTERNAL_MODE` | `ask` / `auto` / `ask` | Defaults for the agent team controls (`off`, `ask`, `auto`); users can change them in 🎛️ Settings. More limits: `TEAM_MAX_WORKER_CALLS`, `TEAM_MAX_SPAWNS`, `TEAM_SPAWN_TOOLS`, `TEAM_MAX_HANDOFFS`, `TEAM_MAX_EXTERNAL` (see `.env.example`). KARP calls send text to SoulDriver; Cloud Run's default egress reaches it |
| `TEAM_OKF_MODE` / `TEAM_MAX_OKF` | `ask` / `2` | May agents write to the knowledge base on request (`okf_propose`), and how many changes per request |
| `OKF_CURATOR_MODE` / `OKF_CURATOR_MAX_PER_DAY` / `OKF_CURATOR_MODEL` | `suggest` / `10` / default model | Knowledge curator for all agents: `off`, `suggest` (you accept) or `auto`; daily limit; model |
| `OKF_LEARNED_STORE` / `OKF_LEARNED_PREFIX` | `gcs` / `okf/` | Where the learned knowledge base lives (`gs://<bucket>/okf/`; `local` = `data/okf_learned/`) |
| `A2A_TIMEOUT` | `120` | Timeout in seconds for one call to an external A2A agent |

**Service settings in `deploy/service.yaml`:** 0–3 instances (no cost while idle; the first request after a pause starts an instance in a few seconds), 1 CPU, **1 GiB** memory (~200 MiB idle, headroom for document uploads), and a request timeout of **3600 s** – the maximum. The timeout also limits how long a WebSocket stays open; the chat reconnects automatically after it.

## 2. Costs

| What | Cost |
|---|---|
| Cloud Run (both services) | Nothing while idle (scale to zero); billed per request time |
| Gemini calls | Per use – with public access, **anyone with the URL** uses your quota |
| RAG Engine (course documents) | **~2.5 CHF/day, also when idle**: the RagManagedDb (Basic tier) runs around the clock. See [main README 6.3](../README.md#63-add-course-documents-rag) to switch it off and on |
| Artifact Registry, Cloud Build, Cloud Storage | A few cents or within the free tier |

To take the deployment down completely:

```bash
gcloud run services delete agentic-ai-engineering --region europe-west3
gcloud run services delete summary-critic --region europe-west3
```
