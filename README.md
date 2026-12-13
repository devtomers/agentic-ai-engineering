<p align="center">
  <img src="docs/logo.svg" width="96" alt="Agentic AI Engineering logo">
</p>

<h1 align="center">Agentic AI Engineering</h1>

<p align="center">
  A multi-agent study assistant that makes agent collaboration patterns visible as they run.<br>
  <sub>Google ADK 2 · A2A · MCP · Gemini · FastAPI · Cloud Run</sub>
</p>

A study assistant for the FHNW course *Agentic AI Engineering* that solves the same tasks – summaries, research, quizzes and reports – with every multi-agent pattern of the course, from fixed pipelines to self-organizing teams and external agents over A2A. A live view built from the ADK event stream shows which agent acts and how control moves, while approval controls decide how much each team may do on its own.

> [!IMPORTANT]
> **No course content included.** For copyright reasons this repository contains no course material – no slides, no knowledge, no course eval questions. The app runs right away, but the course-specific parts only work fully once you add your own material:
>
> | What | State after cloning | What to do |
> |---|---|---|
> | **Course documents (RAG)** | empty corpus | Upload the lecture slides in **🗂️ RAG Docs** (or copy them to `gs://<bucket>/rag/`) – [6.3](#63-add-course-documents-rag). Until then the Course Expert, Welcome agent, Tutor and the course-research steps of the teams answer that the course documents do not cover the question. |
> | **Knowledge base (OKF)** | empty | Nothing – it grows by itself while you use the app (knowledge curator, [6.4](#64-knowledge-base-okf)), best once the course documents are in. |
> | **Eval sets** | not included | The 🧪 Evals page lists no sets until you add `*.evalset.json` files to `evals/<agent>/` (and the test knowledge base `evals/okf_usage/okf/`) – format in [6.8](#68-evaluate-an-agent-adk-eval--evals-page). |
>
> Everything else – web research, summaries, reports, quizzes and all team patterns – works without it.

---

### Quickstart

You need Python 3.15, the [Google Cloud CLI](https://docs.cloud.google.com/sdk/docs/install-sdk) and a Google Cloud project with billing ([details](#getting-started)).

```bash
# 1. Get the code
git clone https://github.com/devtomers/agentic-ai-engineering.git && cd agentic-ai-engineering

# 2. Log in to Google Cloud and enable the APIs
gcloud init
gcloud auth application-default login
gcloud services enable aiplatform.googleapis.com cloudresourcemanager.googleapis.com

# 3. Create a bucket (name must be globally unique)
gcloud storage buckets create gs://agentic-ai-eng-<PROJECT_ID> --location=europe-west3 --uniform-bucket-level-access

# 4. Configure: set GOOGLE_APPLICATION_CREDENTIALS, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_STORAGE_BUCKET
cp .env.example .env

# 5. Install and run
pip install uv && uv sync
uv run uvicorn agentic_ai_main:app --port 8000
```

Open **http://localhost:8000** – the Welcome agent answers. Next: pick an agent or team in the sidebar, **❓ Manual** explains the UI, **🧪 Evals** runs the evaluation. Docker: [6.6](#66-run-with-docker), Cloud Run: [7](#7-deploy-to-cloud-run).

### Contents

- [The teams](#the-teams)
- [What you see and control](#what-you-see-and-control)
- [Getting started](#getting-started)
  - [1. Prerequisites](#1-prerequisites)
  - [2. Google Cloud Setup](#2-google-cloud-setup)
  - [3. Python environment](#3-python-environment)
  - [4. Project Setup](#4-project-setup)
  - [5. Configure `.env`](#5-configure-env)
  - [6. Run the Application locally](#6-run-the-application-locally)
    - [6.1 Conversations and sessions](#61-conversations-and-sessions)
    - [6.2 Inspector](#62-inspector)
    - [6.3 Add course documents (RAG)](#63-add-course-documents-rag)
    - [6.4 Knowledge base (OKF)](#64-knowledge-base-okf)
    - [6.5 Memory](#65-memory)
    - [6.6 Run with Docker](#66-run-with-docker)
    - [6.7 Tracing (OpenTelemetry)](#67-tracing-opentelemetry)
    - [6.8 Evaluate an agent (ADK eval, 🧪 Evals page)](#68-evaluate-an-agent-adk-eval--evals-page)
    - [6.9 Security of the web app](#69-security-of-the-web-app)
  - [7. Deploy to Cloud Run](#7-deploy-to-cloud-run)
  - [8. MCP Server](#8-mcp-server)
  - [9. Agents and Agent Teams](#9-agents-and-agent-teams)
    - [9.1 Report Writer (Level 1 – fixed workflow)](#91-report-writer-level-1--fixed-workflow)
    - [9.2 Study Team (Level 2 – dynamic routing)](#92-study-team-level-2--dynamic-routing)
    - [9.3 Orchestrator (Level 3 – dynamic planning, Level 4 – dynamic team building)](#93-orchestrator-level-3--dynamic-planning-level-4--dynamic-team-building)
    - [9.4 Peer Team (Level 5 – self-organizing team)](#94-peer-team-level-5--self-organizing-team)
    - [9.5 External agent via A2A: KARP Fact-Checker](#95-external-agent-via-a2a-karp-fact-checker)
    - [9.6 Report Graph (graph-based workflow)](#96-report-graph-graph-based-workflow)
    - [9.7 Summarize + Evaluate: our own A2A agent](#97-summarize--evaluate-our-own-a2a-agent)
    - [9.8 Deep Research (dynamic workflow)](#98-deep-research-dynamic-workflow)
    - [9.9 Team structures of the lecture](#99-team-structures-of-the-lecture)
- [Project structure](#project-structure)
- [Tools used](#tools-used)

### The teams

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/teams/report-writer.svg" width="420" height="270" alt="Report Writer diagram"><br><sub>Fixed pipeline: web and course research run in parallel, writer and critic loop up to three times, then the publisher (plain code) saves the PDF.</sub></td>
    <td width="50%" valign="top"><img src="docs/teams/report-graph.svg" width="420" height="270" alt="Report Graph diagram"><br><sub>The same job as an explicit graph: the research is joined and collected, and a review gate routes the draft back to the writer or on to the PDF.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/teams/summary-evaluate.svg" width="420" height="270" alt="Summarize + Evaluate diagram"><br><sub>Summarizes your text; then an independent agent outside the app grades the summary over A2A.</sub></td>
    <td width="50%" valign="top"><img src="docs/teams/study-team.svg" width="420" height="270" alt="Study Team diagram"><br><sub>A coordinator transfers your request to one member, who hands back when done. The fact checker can also ask KARP, another company's agent, over A2A.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/teams/deep-research.svg" width="420" height="270" alt="Deep Research diagram"><br><sub>Python decides at runtime: plan the question, research the parts on the web and in the course documents in parallel, ask follow-up questions for gaps (max. 2×), answer.</sub></td>
    <td width="50%" valign="top"><img src="docs/teams/orchestrator.svg" width="420" height="270" alt="Orchestrator diagram"><br><sub>Plans, calls workers like functions and collects their results. It adds a new specialist when none fits and can ask KARP over A2A.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/teams/peer-team.svg" width="420" height="270" alt="Peer Team diagram"><br><sub>No coordinator: an entry agent picks who starts, then any peer can hand over to any other. They share a board; the fact checker can ask KARP over A2A.</sub></td>
    <td width="50%" valign="middle"><sub><b>How to read them</b><br>▶ – your request<br>Solid arrow – control or work moves on (arrowheads at both ends: transfer and back)<br>Dashed grey – a result comes back<br>Dotted grey – Python runs a step (<code>ctx.run_node</code>)<br>Blue – leaves the app over A2A<br>Amber – a loop, a route or an agent created at runtime<br>ƒ – plain Python code, no LLM<br><br>The diagrams show the structure only. In the app, the team panel draws the live version while a request runs.</sub></td>
  </tr>
</table>

Plus single agents for everyday tasks – **Welcome** (also answers questions about the lecture), **Summarizer, Researcher, Course Expert** (knowledge base + course documents) and **Tutor** (remembers your weak topics) – and **🌐 KARP Fact-Checker**, a public agent of another company that lets four models from different vendors check a claim.

### What you see and control

- **Team panel** – the team as a live graph: who works, every handoff and call as a numbered arrow, results flowing back, plus a log of what each agent did.
- **🗺 Topology** – the full ADK agent tree of a team: types, models, tools, guards, graph edges.
- **🔍 Inspector** – every raw ADK event, the session state and a timeline.
- **🎛️ Settings** – how far the teams may go: *Off*, *Ask me* or *Auto*, each with a limit per request (worker calls, new specialists, peer handoffs, calls to external agents, new knowledge-base concepts). With *Ask me* the run pauses for your approval. The limits hold across approvals and inside nested agent calls (counters in session state, `team_count:*`, tagged with the request), and an unknown `TEAM_*_MODE` value counts as *Ask me*, never as *Auto*.
- **📖 Knowledge** – the knowledge base grows by itself: a background **knowledge curator** watches every agent's answers, suggests or adds new concepts and notifies you (chat line, pop-up, badge on 📖); you accept, check or remove them.
- **🧪 Evals** – run the ADK eval sets and see scores, tool calls, judge verdicts and the history as charts (`/evals`).
- **❓ Manual** – every function of the web app on one page (`/manual`, source `app/ui/manual.html`).

It runs locally (`uvicorn` or Docker, sessions in SQLite) and on Google Cloud Run (Agent Runtime sessions, Memory Bank, RAG Engine). All agents are also reachable as an **MCP server** at `/mcp`; our own A2A agent runs as a second Cloud Run service.

---

## Getting started

Follow the steps in order. At the end the app runs locally and the Welcome agent answers.

## 1. Prerequisites

- [Python 3.15.2](https://www.python.org/downloads/release/python-3152/) (Windows: tick "Add Python to PATH")
- A [Google Cloud](https://console.cloud.google.com) account and the [Google Cloud CLI](https://docs.cloud.google.com/sdk/docs/install-sdk)
- Optional: Docker, an IDE such as [VS Code](https://code.visualstudio.com/)

## 2. Google Cloud Setup

### 2.1 Create a GCP project

[Create a project](https://console.cloud.google.com/projectcreate) with a billing account and note its **Project ID** (it can differ from the name).

### 2.2 Set a GCP billing limit

[Billing](https://console.cloud.google.com/billing) → your billing account → **Budgets & Alerts** → **Create Budget**, e.g. $50/month with alerts at 50 %, 90 % and 100 %.

### 2.3 Google Login & Authentication

```bash
gcloud init                                              # log in, pick the project
gcloud config set project <PROJECT_ID>
gcloud auth application-default login                    # Application Default Credentials (ADC)
gcloud auth application-default set-quota-project <PROJECT_ID>   # only if an error asks for it
```

The ADC file is at `~/.config/gcloud/application_default_credentials.json` (Windows: `%APPDATA%\gcloud\…`); put this path into `.env` as `GOOGLE_APPLICATION_CREDENTIALS`.

### 2.4 Create a Cloud Storage bucket

The bucket holds artifacts, uploaded course documents and evaluation results:

```bash
gcloud storage buckets create gs://<BUCKET_NAME> --project=<PROJECT_ID> \
  --location=europe-west3 --uniform-bucket-level-access
```

Bucket names are globally unique, e.g. `agentic-ai-eng-<PROJECT_ID>`. Set it in `.env` as `GOOGLE_CLOUD_STORAGE_BUCKET`.

### 2.5 Enable the Gemini Enterprise Agent Platform API

```bash
gcloud services enable aiplatform.googleapis.com cloudresourcemanager.googleapis.com --project=<PROJECT_ID>
```

`aiplatform` is the Gemini Enterprise Agent Platform (formerly Vertex AI). The Resource Manager API is needed by the RAG import: without it, importing from your own bucket fails with a misleading *"Bucket … does not belong to project …"*.

## 3. Python environment

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
```

In VS Code, **Python: Create Environment → Venv** does the same and selects the interpreter.

## 4. Project Setup

```bash
pip install uv
uv lock
uv sync
uv pip install -e .
```

`uv sync` also installs the `dev` group (pytest). The ADK evaluation tools (`google-adk[eval]`) are a regular dependency, see [6.8](#68-evaluate-an-agent-adk-eval--evals-page).

## 5. Configure `.env`

```bash
cp .env.example .env
```

Required: `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_STORAGE_BUCKET`. Everything else is optional and documented in [.env.example](.env.example) (models, session backend, team defaults `TEAM_*`, RAG, memory, MCP, tracing).

## 6. Run the Application locally

```bash
uvicorn agentic_ai_main:app --reload --port 8000
```

Open **http://localhost:8000**. The **Welcome agent** greets you: it helps with the setup and answers questions about the lecture from the knowledge base and the course documents. **❓ Manual** in the header explains every function of the UI.

### 6.1 Conversations and sessions

Every conversation is its own ADK session and is kept when you switch: one tab per conversation, **+** next to an agent starts a new one, **🕘** lists open and closed conversations to reopen or delete. Reopening replays messages, status lines, approvals and the team overview. Each conversation starts with a fixed introduction of the agent (`app/agent_repo/intros.py` – shown by the browser, no LLM call, not part of the model's context).

| `SESSION_BACKEND` | Storage | Default |
|---|---|---|
| `SQLITE` | `data/sessions.db` (`SESSION_DB_PATH`) | locally |
| `VERTEX` | Agent Runtime (`VertexAiSessionService`) | on Cloud Run |
| `IN_MEMORY` | process memory, lost on restart | – |

On Agent Runtime all agents share one reasoning engine, so each session is tagged with its app (`session_app` in the state, `app/handlers/session_handler.py`) to list it under the right agent.

**📎 Artifacts** – PDFs the agents create and files you upload are stored per conversation in the bucket (`GcsArtifactService`). The panel shows the current chat or all artifacts of all conversations; local and Cloud Run share the bucket.

### 6.2 Inspector

The **🔍 Inspector** at the bottom (**Ctrl+`** or **Alt+I**) shows what ADK really stored for the open conversation, live: **Events** (every ADK event, filter, JSONL export), **State** (`session.state` with the changes of the last request), **Session** (IDs, storage, tokens) and **Timeline** (when each agent and tool call ran). Source: `GET /api/v1/inspect`, `app/handlers/inspector.py`.

### 6.3 Add course documents (RAG)

All agents share one **Vertex AI RAG Engine** corpus (created empty on the first start – the repository ships no documents, add the lecture slides yourself). Agents whose job is the lecture search it (Course Expert, Welcome, Tutor and the course-research steps of the teams).

- **In the app:** **🗂️ RAG Docs** → drop PDF, Word, PowerPoint, text, Markdown or HTML (≤ 25 MB). The file goes to `gs://<bucket>/rag/` and straight into the corpus.
- **Search budget:** `search_course_documents` allows `RAG_MAX_SEARCHES` (default 3) searches per agent and request and tells the agent how many are left; after that it returns `limit_reached`, so an agent says "the documents don't cover this" instead of rephrasing the same query again and again. A server error of RAG Engine (it happens now and then, especially right after it was switched on) is retried twice before the agent is told the search failed. Web searches have the same kind of hard limit: `WEB_MAX_SEARCHES` (default 3) `google_search` calls per agent and request (`team_controls.limit_web_searches` on the Researcher, the Summarizer and spawned specialists) – each one is a separate model call of 5–60 s, and without the limit a researcher sometimes searched ten times for one question.
- **Via the bucket:** copy files to `gs://<bucket>/rag/`; the app adds missing ones at start (`RAG_AUTO_SYNC`) and on **↻ Sync from bucket**. ✕ removes a document from corpus and bucket.

**Cost:** the corpus lives in a *RagManagedDb* (Basic tier), billed around the clock – about **2.5 CHF per day** in `europe-west3`, even when idle. Switch it off when you don't need RAG:

```bash
P=<project-id>; L=europe-west3; URL="https://$L-aiplatform.googleapis.com/v1beta1/projects/$P/locations/$L/ragEngineConfig"
# off – deletes the RAG database and corpus (the files stay in gs://<bucket>/rag/)
curl -X PATCH -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" \
     -d '{"ragManagedDbConfig": {"unprovisioned": {}}}' "$URL"
# on again – the running app notices it within a minute and creates a new, empty corpus
curl -X PATCH -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" \
     -d '{"ragManagedDbConfig": {"basic": {}}}' "$URL"
```

While RAG is off, agents say that the course documents are not available. The app needs no restart when it comes back: it looks the corpus up again after 60 s (a corpus that has disappeared is looked up anew), creates a new one if needed and, with `RAG_AUTO_SYNC`, fills it from `gs://<bucket>/rag/` by itself (files in subfolders keep their path as name). **🗂️ RAG Docs → ↻ Sync from bucket** does the same by hand. If two instances create a corpus at the same moment, both keep the oldest and the duplicate is deleted.

### 6.4 Knowledge base (OKF)

A second, free knowledge source in the [Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) (OKF v0.3) – linked Markdown concepts with YAML frontmatter, sources and trust levels. **It starts empty and only holds what the app learns while running.**

| | RAG (6.3) | OKF |
|---|---|---|
| Content | the full course PDFs in chunks | short, linked concepts learned at runtime (lecture concepts, workflow patterns, course, this project) |
| Finding things | semantic search (embeddings) | search titles/tags, open a concept, follow its links (*progressive context loading*) |
| Where | RAG Engine (~2.5 CHF/day) | Markdown files in `gs://<bucket>/okf/` – free |
| Provenance | document name | `sources` with footnotes, who wrote it, trust level (`generated` / `verified`) |

**How a concept is organised** – one Markdown file with YAML frontmatter; its id is its path (`concepts/a2a`). The curator or the agent picks a directory and a type:

| Directory | Holds |
|---|---|
| `concepts/` | lecture concepts – agents, tools, MCP, A2A, memory, RAG, … |
| `workflows/` | workflow patterns of agent teams (sequential, parallel, graph, loop, …) |
| `course/` | course organisation, hands-on tasks, the exam |
| `project/` | how this app works |
| `learned/` | anything else (default) |

| Type (`type:`) | For | Usual directory |
|---|---|---|
| `Concept` | what something is and how it works (default) | `concepts/` |
| `Workflow Pattern` | how agents are wired together – sequence, parallel, loop, graph, routing, teams | `workflows/` |
| `Comparison` | two or more things side by side – differences, when to use which | any |
| `Playbook` | steps to do something – set up, run, deploy, fix | `project/` |
| `Reference` | facts to look up – lists, settings, limits, versions | any |
| `Course Info` | course organisation – dates, tasks, exam | `course/` |

Every concept also carries `title`, `description`, `tags`, `sources` (shown as footnotes), `generated` (who wrote it, when, from what – e.g. `curator:researcher_agent`, course documents) and, once you have reviewed it, `verified`. Until then it is marked *unverified*. Types are free in OKF v0.3; this list is the app's own and lives in one place (`CONCEPT_TYPES` in `app/context/okf/okf_handler.py`): the curator must pick one of them (JSON schema), `okf_propose` maps synonyms (`How-to` → `Playbook`), the agents get the list with its meanings in the `okf_search` tool description and can filter with `concept_type`, `okf_read` returns `type_meaning`, and **📖 Knowledge** shows the meaning as a tooltip on each type.

The agents use three function tools (`app/agent_repo/tools/okf_tools.py`): `okf_search`, `okf_read` (a concept with its links and backlinks) and `okf_browse` (a directory index). Welcome, Course Expert and Tutor check the knowledge base first and the course documents for the rest. **📖 Knowledge** in the sidebar lets you browse, read and review the concepts (`GET /api/v1/okf`).

**Nothing of it is in git:** `app/knowledge/okf/` holds only the empty bundle (`index.md`, `log.md`); every concept lives in the bucket.

**The knowledge base grows by itself – the knowledge curator** (`app/context/okf/okf_curator.py`):

```text
any agent or team answers ──▶ used outside knowledge?  (course documents, web search,
        (all 13 apps)          external agent KARP / Summary Critic, uploaded file)
                                   │ no → nothing to do
                                   ▼ yes – in the background, the answer is not delayed
                     curator LLM: question + answer + material + existing concepts
                        ├─ none   – small talk, personal facts (→ Memory), one-off work, already known
                        ├─ new    – a short concept with sources
                        └─ update – a complete better version of an existing concept
                                   ▼
          Suggest: 💡 suggestion in 📖 Knowledge ── you ✓ Accept / ✕ Reject
          Auto:    added right away as ⚪ unverified ── you ✓ Mark as checked / 🗑 Remove
                                   ▼
          notification: line in the chat, pop-up (Review / Open), red badge on 📖
```

- `OkfCuratorPlugin` is an ADK plugin on every app (`after_run_callback`, like the memory writer). It reads the events of the request: tool responses of `search_course_documents`, `google_search_agent`, `ask_karp`, `ask_summary_critic`, Google Search grounding and uploaded files. Without such material it costs nothing; otherwise one Gemini call with a JSON schema decides.
- **🎛️ Settings › 🤖 Knowledge curator (all agents)** – *Off*, *Suggest* (default) or *Auto* (`OKF_CURATOR_MODE`), at most `OKF_CURATOR_MAX_PER_DAY` (10) per day – counted in `_curator/<date>.count` of the learned layer, so the limit holds across restarts and instances; the 📖 panel shows the mode and today's count. One curator decision runs at a time per instance.
- Suggestions wait in `_proposals/` of the learned layer – agents don't see them until you accept. The server pushes `{"type": "okf_curator", …}` over the WebSocket to every open tab (`app/handlers/notifier.py`).
- API: `GET /api/v1/okf` (with `proposals`), `POST /okf/proposals/accept?id=`, `DELETE /okf/proposals?id=`, `POST /okf/verify?id=`, `DELETE /okf/concept?id=`.

**On request:** the Course Expert and the Researcher can also add a concept themselves with `okf_propose` – e.g. when you say "save this to the knowledge base":

- **🎛️ Settings › Knowledge base – on request** – *Off*, *Ask me* (default: the run pauses for your approval) or *Auto*, max. concepts per request (`TEAM_OKF_MODE`, `TEAM_MAX_OKF`).
- The input is checked (title, description, body, sources, an existing concept with the same title) **before** you are asked, so you never approve a write that then fails. A storage error comes back to the agent as `error` instead of ending the run. During an eval with a test knowledge base (`okf_fixture`) `okf_propose` writes nothing.
- Writes read the current state of the store first (no lost update when two instances write); a new concept whose title gives the same file name as a different one gets its own id (`-2`, `-3`).
- New concepts need sources and start as `unverified` with `generated.by: agent:<name>` (or `curator:<agent>`, with `from:` where the knowledge came from). An update of an existing concept drops its `verified` entries. Every change is noted in `log.md`.
- **📖 Knowledge** shows the 💡 suggestions on top and marks concepts 🆕 (added) or ✏️ (changed); **⚪ To review** lists the unchecked ones; the badge on 📖 counts suggestions + unchecked concepts. **✓ Mark as checked** sets `human-reviewed`, **🗑 Remove** deletes an added concept, **↺ Revert** restores the original.
- Storage: a *learned layer* on top of the bundle in the image, in `gs://<bucket>/okf/` (`OKF_LEARNED_STORE=gcs`, shared by local and Cloud Run, survives deploys) or `data/okf_learned/` (`local`). Never in git. Other instances pick up changes within `OKF_REFRESH_SECONDS`.

**Adding knowledge by hand:** upload a `.md` file with frontmatter to `gs://<bucket>/okf/<directory>/<name>.md` – every instance picks it up within `OKF_REFRESH_SECONDS`, no deploy. Or add it to `app/knowledge/okf/` (link it from the directory's `index.md`, note it in `log.md`) and restart/redeploy. `OKF_PATH` points to another bundle.

### 6.5 Memory

The agents remember facts about you across conversations (level, preferences, weak topics) in **Vertex AI Memory Bank**. There is **one shared memory** for all agents (scope `MEMORY_SCOPE`, `SharedMemoryBankService` in `app/context/memory/memory_bank_handler.py`):

- **Read:** the agents and teams you talk to, via `preload_memory` before each model call.
- **Write:** the apps you talk to directly (`memory_write` in `agent_registry.py`); `MemoryWriterPlugin` sends each request to Memory Bank, which extracts facts in the background.
- **Neither:** workflow steps (except the Deep Research synthesizer, which reads it) and every agent that calls an external service (KARP, Summary Critic) – your memory never leaves the app.

**🧠 Memory** in the sidebar lists the facts.

### 6.6 Run with Docker

The app and its own A2A agent (the Summary Critic, see 9.7) run as two containers:

```bash
# 1. The Summary Critic (A2A service) on port 8001
docker build -t summary-critic external_agents/summary_critic
docker run -d --name summary-critic -p 8001:7860 --env-file .env \
  -e PUBLIC_URL=http://localhost:8001 \
  -e GOOGLE_APPLICATION_CREDENTIALS=/creds.json \
  -v $HOME/.config/gcloud/application_default_credentials.json:/creds.json:ro \
  summary-critic

# 2. The study assistant on port 8080
docker build -t agentic-ai-engineering -f deploy/Dockerfile .
docker run -d --name agentic-ai --network host --env-file .env \
  -e GOOGLE_APPLICATION_CREDENTIALS=$HOME/.config/gcloud/application_default_credentials.json \
  -v $HOME/.config/gcloud/application_default_credentials.json:$HOME/.config/gcloud/application_default_credentials.json:ro \
  -v "$(pwd)/data:/app/data" \
  agentic-ai-engineering
```

The app runs on **http://localhost:8080**; the `data` volume keeps the SQLite sessions. `--network host` is needed because ADK's `RemoteA2aAgent` only accepts agent cards over https or http on localhost.

### 6.7 Tracing (OpenTelemetry)

ADK emits OpenTelemetry spans for every agent run, model call and tool call; `app/telemetry.py` exports them with the HTTP spans to **Google Cloud Trace**. Always on in Cloud Run, locally with `OTEL_ENABLED=true`. Each chat request is one trace (`chat <agent>` → `invoke_agent` → `generate_content` / `execute_tool …`). View it in Cloud Console → **Trace explorer**. IAM setup: [deploy/README.md](deploy/README.md), 1.3 step 3.

### 6.8 Evaluate an agent (ADK eval, 🧪 Evals page)

`evals/` holds three ADK evaluations – one folder per agent under test, each with `agent.py` (`root_agent`, the real agent – nothing copied), an **eval set** ([`EvalSet`](https://github.com/google/adk-python/blob/main/src/google/adk/evaluation/eval_set.py) with [`EvalCase`](https://github.com/google/adk-python/blob/main/src/google/adk/evaluation/eval_case.py)s) and `test_config.json` (default metrics and thresholds):

| Folder · eval set | What it checks | Cases | Default metrics |
|---|---|---|---|
| `course_expert` · `course_expert_course` | Does the **Course Expert** answer course questions correctly from the course documents? | `graph_workflow` (a lecture pattern this app demonstrates), `exam` | answer correct, answer rubrics, tool-use rubrics |
| `okf_curator` · `okf_curator_decisions` | Does the **knowledge curator** decide right what goes into the knowledge base? Same rules, input and JSON schema as in the app (`CURATOR_RULES`, `build_input`, `CuratorDecision`), run as an `LlmAgent` with `output_schema`. | `small_talk`, `personal_facts`, `own_notes_summary`, `already_known` → **none**; `new_concept` → **new** (with sources); `update_concept` → **update** of `concepts/a2a`; `type_comparison`, `type_playbook`, `type_workflow_pattern` → **new** with the right type | answer correct (the decision vs. the reference), answer rubrics |
| `okf_usage` · `okf_usage` | Does the agent **use what the knowledge base knows**? The Course Expert with a fixed test knowledge base (`evals/okf_usage/okf/`, two concepts), pinned by the session state `okf_fixture` – the live knowledge base stays untouched. | `covered_graph_workflow`, `covered_a2a` → `okf_read` of the concept; `not_covered_gke` → falls back to the course documents | tool trajectory (`IN_ORDER`), tool-use rubrics, answer rubrics |

**Not in git:** the eval sets and the test knowledge base contain course content (`*.evalset.json`, `evals/*/okf/` are git-ignored); `.gcloudignore` uploads them to Cloud Build, so the deployed app has them. In the course eval the search queries vary, so an exact tool trajectory is not a fair measure – tick it on the page to see it anyway. All eval sets turn off knowledge-base writes (`team_okf_mode: off`), and evals run without the curator plugin, so an eval never changes the knowledge base.

**🧪 Evals page (in the app, also on Cloud Run):** header → **🧪 Evals** (`/evals`).

1. Pick the eval set – its cases show the question, expected tool calls, reference answer and rubrics.
2. Tick the metrics and set thresholds: tool trajectory (`IN_ORDER`), tool parameters, response match (ROUGE-1), answer correct, answer rubrics and tool-use rubrics (LLM judge `EVAL_JUDGE_MODEL`). Runs per case 1–3.
3. **▶ Run eval** – ADK's `LocalEvalService` lets the agent answer, then scores it (~50 s per run).

**Result:** pass/fail, a bar per metric against its threshold, effort (duration, tokens, LLM and tool calls), expected vs. actual tool calls, answer vs. reference and the judge's rationale per rubric. **History:** one small chart per metric over all runs (threshold dashed, click a point to open that run) or a table. Runs are stored in `gs://<bucket>/evals/history/` (`EVAL_RESULTS_PREFIX`; locally `data/eval_history/` with `OKF_LEARNED_STORE=local`). Code: `app/evaluation/eval_runner.py`, `app/ui/evals.html`.

**Latest result** (11 Dec 2026, both cases, 1 run each, default metrics, judge `gemini-3.5-flash`, empty knowledge base) – **✓ 2 of 2 passed**:

<p align="center"><img src="docs/evals-result.png" width="720" alt="Eval result: both cases passed all three LLM-judge metrics"></p>

| Metric | Threshold | `graph_workflow` | `exam` |
|---|---|---|---|
| Answer correct (LLM judge) | 0.8 | 1.00 ✓ | 1.00 ✓ |
| Answer rubrics (LLM judge) | 0.8 | 1.00 ✓ | 1.00 ✓ |
| Tool-use rubrics (LLM judge) | 0.8 | 1.00 ✓ | 1.00 ✓ |
| Effort | – | 8.3 s · 8,677 tokens · 2 tool calls | 8.0 s · 12,466 tokens · 3 tool calls |

The knowledge base was empty, so in both cases the agent first searched it (`okf_search`, no hit) and then the course documents (`search_course_documents`), and cited them. The judge metrics can take a few minutes when the judge model is rate-limited (429 retries).

**Knowledge-base evals** (11 Dec 2026, 1 run each, default metrics, judge `gemini-3.5-flash`):

| Eval set | Result | Details |
|---|---|---|
| `okf_curator_decisions` | **✓ 9 of 9 passed** | every decision right (none / new / update) **and every type right** (Concept, Comparison, Playbook, Workflow Pattern), all rubrics 1.00; 2–8 s and 1.3k–2.7k tokens per decision (one LLM call) |
| `okf_usage` | **✓ 3 of 3 passed** | tool trajectory, tool-use and answer rubrics all 1.00. Covered questions: `okf_read` of the concept, 3–5 tool calls, 12–16 s. The uncovered question falls back to the course documents: 4 tool calls, 16 s, ~39k tokens – before the search budget it searched 9 times (11 tool calls, 32 s, ~250k tokens). |

The course eval passed again with the search budget (2 of 2, 2–3 tool calls per case). The first curator run found a real weakness: when the question was personal but the material contained a course snippet, the curator proposed a concept from the material (`personal_facts` → `new`). `CURATOR_RULES` now says: judge the answer, not the material – and for an update keep every correct statement of the old concept.

**ADK web UI:**

```bash
adk web evals          # http://localhost:8000
```

1. Pick **course_expert**, open the **Evals** tab and the eval set **course_expert_course**.
2. Select the cases (or **Run All**).
3. Metrics: untick **Tool Trajectory**, tick **Tool Parameter Match** (1.0), set **Response Match** to about **0.35**.
4. **Run** – PASS/FAIL per metric, expected vs. actual tool calls and the answer; **history** and **Compare** show earlier runs.

New cases: chat with the agent, then **From Current Session**.

Why these settings: the dialog sends only a threshold. **Tool Trajectory** compares exactly, but the agent also searches with varying wording; **Tool Parameter Match** allows extra calls. **Response Match** is ROUGE-1 word overlap (real answers score 0.38–0.65). The LLM-judge metrics need judge settings the dialog doesn't send, and **Safety** / **Response Evaluation** don't run in europe-west3.

**Command line (all metrics,** `IN_ORDER` trajectory, rubrics judged by `gemini-3.5-flash` – the default judge isn't available in europe-west3**):**

```bash
adk eval evals/course_expert evals/course_expert/course_expert_course.evalset.json \
  --config_file_path evals/course_expert/test_config.json --print_detailed_results
```

Same for the other folders (`adk eval evals/okf_curator evals/okf_curator/okf_curator_decisions.evalset.json --config_file_path evals/okf_curator/test_config.json`). `adk web` and `adk eval` write their results to `evals/<folder>/.adk/eval_history/` (git-ignored).

### 6.9 Security of the web app

- **Same origin only:** the WebSocket and every changing REST call (`POST`, `PUT`, `PATCH`, `DELETE`) are refused when the browser sends an `Origin` of another website (`app/handlers/origin.py`) – another page open in your browser cannot drive the agents or delete data.
- **No HTML from agents:** answers, activity lines and knowledge-base text are rendered with marked.js and cleaned with **DOMPurify** (no scripts, no event handlers); all other text is escaped, quotes included.
- **MCP:** without `MCP_API_KEY` only localhost may connect (section 8).
- **Not included: a login.** The app has one user. Anyone who can reach the URL can use it – keep the Cloud Run service private or put a login in front of it if the URL is shared (see [deploy/README.md](deploy/README.md)).

## 7. Deploy to Cloud Run

Cloud Build builds the image and deploys the app and the Summary Critic as two Cloud Run services in `europe-west3`:

```bash
gcloud builds submit --region=europe-west3 --config deploy/cloudbuild.yaml --project <PROJECT_ID> .
```

One-time setup (APIs, service account, IAM roles, public access), environment variables and costs: [deploy/README.md](deploy/README.md).

## 8. MCP Server

The app runs an [MCP](https://modelcontextprotocol.io) server at `/mcp` on the same port, so other AI clients and agents can call its agents as tools:

| Tool | What it does |
|---|---|
| `list_agents` | lists the agents |
| `ask_agent` | sends a message to an agent; pass `conversation_id` to continue |
| `summarize_text` / `summarize_file` | summarizes a text or a base64 file (≤ 10 MB) |
| `list_artifacts` / `get_artifact` | lists / returns the files of a conversation |

Connect any MCP client with transport **Streamable HTTP** to `http://localhost:8000/mcp` (try it with `npx @modelcontextprotocol/inspector`). Set `MCP_API_KEY` to require `Authorization: Bearer <key>`; without a key the endpoint is reachable only via localhost, and on Cloud Run it is disabled. Over MCP nobody can approve, so *Ask me* counts as *Off*.

## 9. Agents and Agent Teams

Each team shows a different level of how dynamic the collaboration is:

| Level | Agent | Pattern (ADK) | Who decides what happens? |
|---|---|---|---|
| 1 | 📄 **Report Writer** | `SequentialAgent` → `ParallelAgent` → `LoopAgent` (writer ⇄ critic) → PDF | the code: always the same steps |
| 1 | 🕸️ **Report Graph** | graph `Workflow`: nodes, edges, `JoinNode`, route `revise` / `approved` | the graph: predefined paths, the route picks one |
| 1 | 🧪 **Summarize + Evaluate** | `SequentialAgent`: Summarizer → evaluator calling our **own A2A agent** | the code; the evaluation runs outside the app |
| 2 | 🎓 **Study Team** | coordinator `LlmAgent` with `sub_agents` (transfer) | the model picks *which* expert answers |
| 3 | 🧬 **Deep Research** | dynamic workflow: `ctx.run_node()` – plan, parallel fan-out, gap loop | Python at runtime |
| 3 | 🧠 **Orchestrator** | workers as `AgentTool`s, `record_plan`, parallel calls | the model plans, delegates, checks, re-plans |
| 4 | 🧠 **Orchestrator** | `spawn_specialist` builds a new `LlmAgent` at runtime | the model *creates* specialists |
| 5 | 🤝 **Peer Team** | peers transfer to each other, shared board in state | the peers – no boss |

**Team at work panel:** while a request runs it draws the team as a live graph – hubs for teams with a lead, a circle around the shared board for the Peer Team, the real graph from START for workflows. Nodes light up when their agent starts (`ProgressPlugin`, `before_agent_callback`), pulse while working, turn amber while waiting for you; every handoff, call and result is a numbered arrow; only the newest arrow moves while the request runs. When it is done, all arrows stand still and a green **✓ Workflow finished** bar shows the number of steps and the duration. Below: activity log, members, your decisions, the plan (Level 3) or the board (Level 5), and counters. Members and edges come from the agent tree (`app/agent_repo/team_structure.py`), live states from `app/handlers/event_presenter.py`.

**🗺 Topology** (button in the Team at work panel) shows the complete ADK agent tree (`GET /api/v1/topology`): types, models, tools, guards (callbacks) and which agents each may transfer to.

**🎛️ Settings** controls levels 3–5 and external calls: max. worker calls (L3), new specialists *Off / Ask me / Auto* with limit and allowed tools (L4), peer handoffs (L5), external A2A calls (default *Ask me*). Settings are stored in the browser and sent with each message; defaults come from `TEAM_*` in `.env`. Code: `app/agent_repo/team_controls.py`.

### 9.1 Report Writer (Level 1 – fixed workflow)

<img src="docs/teams/report-writer.svg" width="420" height="270" alt="Report Writer diagram">

<sub>Fixed pipeline: web and course research run in parallel, writer and critic loop up to three times, then the publisher (plain code) saves the PDF.</sub>

```text
SequentialAgent "report_writer"
 ├─ 1. ParallelAgent  "report_research"     web research  ‖  course-document research
 ├─ 2. LoopAgent      "report_write_review" writer → critic → writer → critic …  (max. 3 rounds)
 └─ 3. PdfPublisherAgent                    saves the draft as a PDF (no LLM)
```

A `before_agent_callback` clears the previous report. Both researchers store their results via `output_key`; the writer reads them through `{research_web?}` / `{research_docs?}` and writes `draft`; the critic either lists improvements or calls `exit_loop`. `PdfPublisherAgent` is a plain `BaseAgent` that saves the PDF as an artifact (fpdf2 with the DejaVu font, so Greek letters, Cyrillic and math symbols print; the Docker image installs `fonts-dejavu-core`, without it the PDF falls back to Latin-1).

**Key idea:** the agents never talk to each other – they exchange data only through **session state**. *Try:* "Retrieval-Augmented Generation". Code: `app/agent_repo/report_agent/`.

### 9.2 Study Team (Level 2 – dynamic routing)

<img src="docs/teams/study-team.svg" width="420" height="270" alt="Study Team diagram">

<sub>A coordinator transfers your request to one member, who hands back when done. The fact checker can also ask KARP, another company's agent, over A2A.</sub>

```text
                    study_team (coordinator)
   ┌────────┬──────────┼─────────┬──────┬────────────┬──────────────┐
summarizer researcher course_expert tutor fact_checker report_writer (the Level 1 pipeline)
                                            └─ ask_karp → 🌐 KARP (external, A2A)
```

The coordinator answers greetings itself and calls `transfer_to_agent` for everything else; the member then answers you directly and keeps the conversation. Outside its expertise it transfers back to the coordinator – members cannot transfer to each other (`disallow_transfer_to_peers=True`).

**Key idea:** the model picks the path, but only one agent works on a request. *Try:* "Quiz me on agents". Code: `app/agent_repo/study_team/`.

### 9.3 Orchestrator (Level 3 – dynamic planning, Level 4 – dynamic team building)

<img src="docs/teams/orchestrator.svg" width="420" height="270" alt="Orchestrator diagram">

<sub>Plans, calls workers like functions and collects their results. It adds a new specialist when none fits and can ask KARP over A2A.</sub>

```text
orchestrator
 ├─ record_plan                       writes the plan to session state
 ├─ researcher · course_expert · summarizer · writer · critic · report_pipeline   (AgentTools)
 ├─ spawn_specialist                  creates a new agent at runtime (Level 4)
 └─ ask_karp                          asks 🌐 KARP, an external agent (A2A, see 9.5)
```

**Level 3:** it records a plan of 2–6 steps, calls workers as tools with self-contained tasks (several calls in one turn run in parallel), checks the results, re-plans and answers. `limit_worker_calls` (`before_tool_callback`) stops further calls after the limit (default 8).

**Level 4:** if no worker fits (e.g. a devil's advocate), `spawn_specialist(role, instruction, task, tools)` builds a new `LlmAgent` – only with the tools allowed in 🎛️ Settings, after `check_spawn_allowed` (*Ask me* shows an approval card; *Off*, *Reject* or the limit block it) – and runs it once as an `AgentTool`.

**Key idea:** the model designs the path (L3) and even the team (L4), while you keep limits and approvals. *Try:* "Create 5 exam questions on RAG with a grading scheme". Code: `app/agent_repo/orchestrator_agent/`.

### 9.4 Peer Team (Level 5 – self-organizing team)

<img src="docs/teams/peer-team.svg" width="420" height="270" alt="Peer Team diagram">

<sub>No coordinator: an entry agent picks who starts, then any peer can hand over to any other. They share a board; the fact checker can ask KARP over A2A.</sub>

Six equal peers (`researcher`, `course_expert`, `summarizer`, `writer`, `critic`, `fact_checker`) may hand over to each other but not back to the entry agent. The entry agent only picks who starts. Each peer follows the same protocol: `read_board` → do its part → `post_note` with its complete result → hand over or write the final answer. The protocol also says **when the fact checker comes in**: if a result rests on concrete facts from the web (numbers, dates, names, records) and nobody has checked them yet, a peer hands over to `fact_checker` once before the final answer; the entry agent starts with it when you ask for a claim to be checked. Without this rule the peers never picked it.

Every `transfer_to_agent` passes `gate_peer_handoff`: *Auto* (default) lets it through, *Ask me* pauses for approval, *Off*, *Reject* or the limit (default 6) block it – and a blocked peer must finish the task itself, so the team always ends.

```text
↪ Peer Team hands over to Writer
📌 Writer posted to the board: # Draft: What is an AI Agent? …
↪ Writer hands over to Critic        → ✋ Approval needed: writer wants to hand over to critic. Allow?
📌 Critic posted to the board: ### Review of the draft …
🧐 Critic writes the final answer: the draft plus its review
```

Code: `app/agent_repo/peer_team/`, `app/agent_repo/tools/blackboard.py`.

### 9.5 External agent via A2A: KARP Fact-Checker

**A2A (Agent2Agent)** lets agents of different organisations work together: an agent publishes an **agent card** (`/.well-known/agent-card.json`: endpoint, skills, auth), a client sends A2A messages to it and never sees its prompts or code.

The app uses a real public A2A agent, **KARP Research by SoulDriver** ([A2A Registry](https://a2aregistry.org)): four models from different vendors search the web and judge a claim – a second opinion for teams that otherwise run only on Gemini. Skills: `fact_check` (5 a day free), `research_cards`, `research_coverage`.

It is used by the 🌐 **KARP Fact-Checker** agent, the `fact_checker` of Study Team and Peer Team, and the Orchestrator's `ask_karp`. Each call passes `check_external_allowed` (default *Ask me*, because the text leaves the app), then ADK's `RemoteA2aAgent` sends `message/send` with the skill in the metadata; the structured result is turned into short text. `RemoteA2aAgent` reports its own failures (timeout, HTTP error, unreachable agent card) only as an error text, so `external/a2a_call.py` recognises them and the tool returns `unreachable` – an agent never presents an error message as KARP's verdict or the critic's evaluation. Click 🌐 KARP in the panel for its live agent card.

Config: `TEAM_EXTERNAL_MODE`, `TEAM_MAX_EXTERNAL`, `KARP_AGENT_CARD_URL`, `A2A_TIMEOUT`. Code: `app/agent_repo/external/karp.py`.

### 9.6 Report Graph (graph-based workflow)

<img src="docs/teams/report-graph.svg" width="420" height="270" alt="Report Graph diagram">

<sub>The same job as an explicit graph: the research is joined and collected, and a review gate routes the draft back to the writer or on to the PDF.</sub>

```text
START → prepare_topic ─┬→ web_research ───┐
                       └→ course_research ┴→ research_join (JoinNode) → collect_research
→ draft_writer → keep_draft → critic → review_gate ─ "revise"   → draft_writer   (cycle, max. 3 rounds)
                                                   └ "approved" → publish_pdf
```

Nodes are LLM agents, plain Python **function nodes** and a **`JoinNode`** that waits for both branches. Data flows as node outputs; the `critic` has an `output_schema` (`approved`, `issues`); `review_gate` returns `Event(route="revise" | "approved")` and the edge map picks the next node. Code: `app/agent_repo/report_graph/`.

### 9.7 Summarize + Evaluate: our own A2A agent

<img src="docs/teams/summary-evaluate.svg" width="420" height="270" alt="Summarize + Evaluate diagram">

<sub>Summarizes your text; then an independent agent outside the app grades the summary over A2A.</sub>

- **The external agent** `external_agents/summary_critic/`: an ADK `LlmAgent` with an `output_schema` (verdict, scores, issues), published with **`to_a2a()`** and its own agent card (skill `evaluate_summary`). A separate service with its own Dockerfile; it can also run on Hugging Face Spaces (see its README).
- **The team** `app/agent_repo/summary_team/`: the Summarizer writes the summary, then the evaluator calls `ask_summary_critic` via `RemoteA2aAgent` (`SUMMARY_CRITIC_CARD_URL`), gated by the same external-agents setting.

### 9.8 Deep Research (dynamic workflow)

<img src="docs/teams/deep-research.svg" width="420" height="270" alt="Deep Research diagram">

<sub>Python decides at runtime: plan the question, research the parts on the web and in the course documents in parallel, ask follow-up questions for gaps (max. 2×), answer.</sub>

One orchestrator node (`@node(rerun_on_resume=True)`) runs child nodes in plain Python:

```text
plan    = run_node(planner)                         # 2-4 sub-questions (output_schema), decided by the LLM
answers = gather(run_node(researcher, q) for q …,    # one parallel web run per question (use_sub_branch=True)
                 run_node(course_researcher, request)) # + the course documents (RAG), in the same parallel step
loop max. 2×: gaps = run_node(gap_checker, answers)  # complete? follow-up questions?
              if not complete: answers += gather(…)  # more parallel research
return run_node(synthesizer, answers)                # the final answer
```

How many researchers run and whether there is a follow-up round is decided at runtime; `ctx.run_node()` returns outputs directly; finished children are skipped on resume. Code: `app/agent_repo/deep_research/`.

### 9.9 Team structures of the lecture

| Structure (lecture, chapter 3) | In this app |
|---|---|
| Collaborative workflow (coordinator + sub-agents) | 🧠 Orchestrator (`AgentTool`s); 🎓 Study Team (transfer) |
| Graph-based workflow | 🕸️ Report Graph |
| Dynamic workflow (`ctx.run_node`) | 🧬 Deep Research |
| External agents via A2A | 🌐 KARP and 🧪 Summary Critic |
| `RoutedAgent` | not yet – exists only in ADK TypeScript |

Template workflow agents (📄 Report Writer) and the self-organizing 🤝 Peer Team go beyond the lecture's list.

## Project structure

```text
agentic_ai_main.py        FastAPI entry point
app/
  agent_repo/             one package per agent/team, tools/, team_controls.py, intros.py, agent_registry.py
  api/                    REST API (/api/v1), /manual, /evals
  context/                sessions, artifacts, memory, RAG, OKF (+ learned layer, okf_editor.py)
  evaluation/             eval runner for the 🧪 Evals page (ADK LocalEvalService, history)
  handlers/               WebSocket chat, event presenter, inspector, progress plugin
  knowledge/okf/          empty OKF bundle (index.md, log.md) – concepts are learned at runtime (bucket)
  mcp_server/             MCP server at /mcp
  ui/                     chat UI (HTML/CSS/JS), manual.html, evals.html
deploy/                   Dockerfile, Cloud Build, Cloud Run service, deploy/README.md
docs/                     logo and team diagrams (make_diagrams.py)
evals/                    ADK eval sets: Course Expert, knowledge curator, knowledge-base use (adk web / adk eval / 🧪 Evals)
external_agents/          Summary Critic (own A2A service)
```

## Tools used

This project was built with the help of Claude Code (Anthropic). It helped write and test the code, analyse the test and evaluation results, and word this README.

The decisions were mine: which agent patterns and teams to build, how the agents, tools and approval controls work, and how the app is tested and evaluated. I tested the app myself in the browser, locally and on Cloud Run.
