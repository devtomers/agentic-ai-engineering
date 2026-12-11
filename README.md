<p align="center">
  <img src="docs/logo.svg" width="96" alt="Agentic AI Engineering logo">
</p>

<h1 align="center">Agentic AI Engineering</h1>

<p align="center">
  A study assistant that shows you how agent teams work – while they work.<br>
  <sub>Google ADK 2 · A2A · MCP · Gemini · FastAPI · Cloud Run</sub>
</p>

---

Ask it to summarize a document, research a topic, quiz you or write a report. Behind the chat, the same handful of agents is wired into the collaboration patterns of the FHNW course *Agentic AI Engineering* – pipelines, graphs, code-driven workflows, a coordinator, a self-organizing team and agents from other organisations over A2A. Pick a team, send a request and watch how it gets done.

**Why:** on a slide every architecture looks clean. Here they solve real tasks side by side, so you can see who decides what happens next, what it costs, how predictable it is – and where you stay in control. Every view is built from the live ADK agent tree and event stream, nothing is mocked.

### Contents

- [The teams](#the-teams)
- [What you see](#what-you-see)
- [What you control](#what-you-control)
- [Where it runs](#where-it-runs)
- [Getting started](#getting-started)
  - [1. Prerequisites](#1-prerequisites)
  - [2. Google Cloud Setup](#2-google-cloud-setup)
    - [2.1 Create a GCP project](#21-create-a-gcp-project)
    - [2.2 Set a GCP billing limit](#22-set-a-gcp-billing-limit)
    - [2.3 Google Login & Authentication](#23-google-login--authentication)
    - [2.4 Create a Cloud Storage bucket](#24-create-a-cloud-storage-bucket)
    - [2.5 Enable the Gemini Enterprise Agent Platform API](#25-enable-the-gemini-enterprise-agent-platform-api)
  - [3. IDE Setup — VS Code (Recommended)](#3-ide-setup--vs-code-recommended)
    - [3.1 Create the virtual environment and select the interpreter](#31-create-the-virtual-environment-and-select-the-interpreter)
    - [3.2 AI Coding Assistant — Claude Code in VS Code](#32-ai-coding-assistant--claude-code-in-vs-code)
  - [4. Project Setup](#4-project-setup)
  - [5. Configure `.env`](#5-configure-env)
  - [6. Run the Application locally](#6-run-the-application-locally)
    - [6.1 Conversations: tabs and persistent sessions](#61-conversations-tabs-and-persistent-sessions)
    - [6.2 Inspector: events, state and session](#62-inspector-events-state-and-session)
    - [6.3 Add course documents (RAG)](#63-add-course-documents-rag)
    - [6.4 Knowledge base (OKF)](#64-knowledge-base-okf)
    - [6.5 Memory: one shared memory of you](#65-memory-one-shared-memory-of-you)
    - [6.6 Run with Docker](#66-run-with-docker)
    - [6.7 Tracing (OpenTelemetry)](#67-tracing-opentelemetry)
    - [6.8 Evaluate an agent (ADK eval)](#68-evaluate-an-agent-adk-eval)
  - [7. Working with Claude Code](#7-working-with-claude-code)
    - [7.1 Chat with Claude Code](#71-chat-with-claude-code)
    - [7.2 Using Claude Code in this project](#72-using-claude-code-in-this-project)
  - [8. MCP Server](#8-mcp-server)
  - [9. Agents and Agent Teams](#9-agents-and-agent-teams)
    - [9.1 How the Report Writer works (Level 1 – fixed workflow)](#91-how-the-report-writer-works-level-1--fixed-workflow)
    - [9.2 How the Study Team works (Level 2 – dynamic routing)](#92-how-the-study-team-works-level-2--dynamic-routing)
    - [9.3 How the Orchestrator works (Level 3 – dynamic planning, Level 4 – dynamic team building)](#93-how-the-orchestrator-works-level-3--dynamic-planning-level-4--dynamic-team-building)
    - [9.4 How the Peer Team works (Level 5 – self-organizing team)](#94-how-the-peer-team-works-level-5--self-organizing-team)
    - [9.5 External agent via A2A: KARP Fact-Checker](#95-external-agent-via-a2a-karp-fact-checker)
    - [9.6 How the Report Graph works (graph-based workflow)](#96-how-the-report-graph-works-graph-based-workflow)
    - [9.7 Summarize + Evaluate: our own external agent via A2A](#97-summarize--evaluate-our-own-external-agent-via-a2a)
    - [9.8 How Deep Research works (dynamic workflow)](#98-how-deep-research-works-dynamic-workflow)
    - [9.9 Team structures of the lecture and where to find them](#99-team-structures-of-the-lecture-and-where-to-find-them)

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

Plus single agents for everyday tasks – **Welcome** (also answers questions about the lecture from the knowledge base and the course documents), **Summarizer, Researcher, Course Expert** (OKF knowledge base + RAG on the course documents) and **Tutor** (remembers your weak topics) – and **🌐 KARP Fact-Checker**, a public agent of another company that lets GPT, Gemini, Grok and Claude check a claim.

### What you see

- **Team panel** – the team as a live graph: who works, every handoff and call as a numbered arrow, results flowing back, plus a log of what each agent did.
- **🗺 Topology** – the full agent tree of a team: types, models, tools, guards, graph edges.
- **🔍 Inspector** – the raw view at the bottom: every ADK event, the session state and what changed, a timeline.
- **Tabs** – every conversation is a persistent session you can come back to.
- **❓ Manual** – every function of the app on one page (`/manual`).

### What you control

In **🎛️ Settings** you decide how far the teams may go – *Off*, *Ask me* or *Auto*, each with a limit per request: worker calls of the Orchestrator, new specialists (and their tools), handoffs between peers, and calls to external agents. With *Ask me*, the run pauses for your approval.

### Where it runs

Locally (`uvicorn` or Docker, sessions in SQLite) and on Google Cloud Run (Agent Runtime sessions, Memory Bank, RAG Engine). All agents are also reachable as an **MCP server** at `/mcp`, and our own A2A agent runs as a second Cloud Run service (or on Hugging Face).

The guide below covers setup and configuration; section 9 explains every team in detail.

---

## Getting started

This guide walks you through setting up a GCP account, the Google Cloud CLI, and the agentic AI application that we will extend throughout the lecture. Follow all steps in order. By the end you will have the application running locally — a greeting agent will be ready to answer your questions and help you prepare for the upcoming sessions.

## 1. Prerequisites

Install
- [Python 3.15.2](https://www.python.org/downloads/release/python-3152/)
  - **Windows:** check "Add Python to PATH" during installation, or set manually:
    - `PATH` — add `C:\Users\<YOU>\AppData\Local\Programs\Python\Python315\` and `...\Scripts\`
    - `PYTHONPATH` — (optional) path to your project root so imports resolve correctly
  - **macOS / Linux:** Python is typically available on `PATH` automatically after install
- Create a [Google Cloud Platform](https://console.cloud.google.com) account if you don't already have one
- Install [Google Cloud CLI](https://docs.cloud.google.com/sdk/docs/install-sdk) following the instructions in the link.

## 2. Google Cloud Setup

### 2.1 Create a GCP project

1. Go to [Google Cloud Console — New Project](https://console.cloud.google.com/projectcreate)
2. Enter a **Project name** (e.g. `agentic-ai-engineering`)
3. Select a **Billing account** (required for Gemini Enterprise Agent Platform and Cloud Run)
4. Click **Create** and wait for the project to be provisioned
5. Note your **Project ID** (shown below the project name) — you will need it in later steps

> **Tip:** The project ID is immutable and globally unique. It may differ from the project name.

### 2.2 Set a GCP billing limit

1. Open the [Google Cloud Console - Billing](https://console.cloud.google.com/billing)
2. Select the **billing account** linked to your project
3. In the left menu, click **Budgets & Alerts**
4. Click **Create Budget**
5. Choose:
   - **Scope:** Billing account or project
   - **Budget amount:** e.g. $50/month
6. Set **alert thresholds:** 50%, 90%, 100%

This will notify you by email when spending reaches each threshold.


### 2.3 Google Login & Authentication

Initialize gcloud and log in:

```bash
gcloud init
```

List authenticated accounts:

```bash
gcloud auth list
```

If necessary, switch to the correct account:

```bash
gcloud config set account <YOUR_ACCOUNT_EMAIL>
```

Verify the active project:

```bash
gcloud config get-value project
```

Set the active project, if necessary:

```bash
gcloud config set project <PROJECT_ID>
```

Log in and create Application Default Credentials (ADC):

```bash
gcloud auth application-default login
```

Set the ADC quota project, if a corresponding error message appears:

```bash
gcloud auth application-default set-quota-project <PROJECT_ID>
```

> **Note:** The ADC credentials file is saved at:
> - **Windows:** `%APPDATA%\gcloud\application_default_credentials.json`
> - **macOS / Linux:** `~/.config/gcloud/application_default_credentials.json`
>
> Add this path to your `.env` as `GOOGLE_APPLICATION_CREDENTIALS`.

More help: [gcloud CLI cheat sheet](https://docs.cloud.google.com/sdk/docs/cheatsheet)

### 2.4 Create a Cloud Storage bucket

Create a bucket to store agent artifacts:

```bash
gcloud storage buckets create gs://<BUCKET_NAME> \
  --project=<PROJECT_ID> \
  --location=europe-west3 \
  --uniform-bucket-level-access
```

Replace `<BUCKET_NAME>` with a globally unique name (e.g. `agentic-ai-eng-<PROJECT_ID>`), then set it in `.env`:

```env
GOOGLE_CLOUD_STORAGE_BUCKET=<BUCKET_NAME>
```

> **Note:** Bucket names are globally unique across all GCP projects. A common convention is to include your project ID in the name to avoid conflicts.

### 2.5 Enable the Gemini Enterprise Agent Platform API

Enable the [Gemini Enterprise Agent Platform API](https://console.cloud.google.com/apis/enableflow?apiid=aiplatform.googleapis.com) (formerly Vertex AI, service ID `aiplatform.googleapis.com`), or run:

```bash
gcloud services enable aiplatform.googleapis.com --project=<PROJECT_ID>
```

Also enable the **Cloud Resource Manager API** – the RAG import needs it:

```bash
gcloud services enable cloudresourcemanager.googleapis.com --project=<PROJECT_ID>
```

Before every import into the RAG corpus, the `agentplatform` library checks that the Cloud Storage bucket belongs to your project (protection against bucket squatting). It looks up your project number with the Resource Manager API. If that API is disabled, the check fails silently and the import reports a misleading *"Bucket gs://… does not belong to project …"* – even for your own bucket.


## 3. IDE Setup — VS Code (Recommended)

Install [Visual Studio Code](https://code.visualstudio.com/) and open the project folder.

### 3.1 Create the virtual environment and select the interpreter

VS Code can create the `.venv` and register the Python interpreter in one step — no terminal required:

1. Open the Command Palette: `Ctrl+Shift+P`
2. Type **Python: Create Environment** and press Enter
3. Select **Venv**
4. Select **Python 3.15.2** as the base interpreter
5. When asked which dependencies to install, tick **`pyproject.toml`** — VS Code will install all packages automatically

VS Code sets the new environment as the active interpreter immediately. You will see **('.venv': venv)** in the status bar at the bottom-left. New terminals opened inside VS Code will have the environment activated automatically.

> **Tip:** If the `.venv` already exists (e.g. created with `python -m venv .venv` in the terminal), skip the steps above. Use **Python: Select Interpreter** instead and choose the **('.venv': venv)** entry.

Activate the virtual environment:

**Windows (PowerShell):**
```powershell
& .\.venv\Scripts\Activate.ps1
```

**macOS / Linux (bash / zsh):**
```bash
source .venv/bin/activate
```

### 3.2 AI Coding Assistant — Claude Code in VS Code

[Claude Code](https://code.claude.com/docs/en/vs-code) is the agentic coding assistant we use throughout the lecture. It runs inside VS Code, reads the project, explains code, proposes changes as diffs, and runs commands. It is included with a Claude Pro subscription. You don't need an API key.

> **Note:** This guide covers VS Code only. If you use a different IDE, you are responsible for setting up Claude Code there yourself. The [Claude Code documentation](https://code.claude.com/docs) is a good starting point.

#### Subscribe to Claude Pro with monthly billing

1. Go to [claude.ai](https://claude.ai) and sign up or log in
2. Click your initials or name in the lower-left corner, then **Settings → Billing**
3. Click **Upgrade plan**, then **Get Pro plan**
4. Select the **monthly** billing period
5. Enter your payment details and click **Subscribe**

#### Install the VS Code extension

Requires **VS Code 1.94.0 or later** (check under **Help → About**).

1. Open the Extensions view: `Ctrl+Shift+X` (macOS: `Cmd+Shift+X`)
2. Search for **Claude Code** (publisher: Anthropic, ID `anthropic.claude-code`) and click **Install**
3. If the extension doesn't appear afterwards, run **Developer: Reload Window** from the Command Palette

#### Sign in with your Pro account

1. Open Claude Code: click the **Spark icon** in the editor toolbar (top-right, visible when a file is open) or in the Activity Bar (left). You can also click **✻ Claude Code** in the status bar (bottom-right).
2. Click **Sign in** and complete authorization in the browser using your Claude Pro account
3. Return to VS Code. The **Learn Claude Code** walkthrough appears, and you can reopen it later via **Claude Code: Open Walkthrough**.

See [section 7](#7-working-with-claude-code) for how to use Claude Code.

## 4. Project Setup

With the `.venv` activated (section 3.1), install [uv](https://docs.astral.sh/uv/) into it. You don't need a global uv installation:

```bash
pip install uv
```

Install dependencies and set up the project:

```bash
uv lock
uv sync
uv pip install -e .
```

`uv sync` also installs the `dev` dependency group: pytest and the ADK evaluation tools (see [6.8](#68-evaluate-an-agent-adk-eval)). The Cloud Run image doesn't include them.

## 5. Configure `.env`

Copy the example and fill in your values:

```bash
cp .env.example .env
```

Required variables:

- `GOOGLE_APPLICATION_CREDENTIALS` — path to your ADC credentials file
- `GOOGLE_CLOUD_PROJECT` — your GCP project ID
- `GOOGLE_CLOUD_STORAGE_BUCKET` — your Cloud Storage bucket name

## 6. Run the Application locally

```bash
uvicorn agentic_ai_main:app --reload --port 8000
```

The application will be available at **http://localhost:8000**. The chat interface is served at the root path `/`. **❓ Manual** in the header opens `/manual` – a compact user manual of every function of the web app (`app/ui/manual.html`); keep it in step with the UI.

When you open the chat, the **greeting agent** welcomes you. It is the default agent: a teaching assistant for this lecture. Ask it for help with setting up and running the project, for resources to prepare for the upcoming sessions, or about the lecture's content – it answers those from the knowledge base (OKF, see 6.4) and the course documents (RAG, see 6.3) and names the source.

### 6.1 Conversations: tabs and persistent sessions

Every conversation is its own ADK session, and **nothing is deleted when you switch**:

- **Tabs** above the chat: one tab per conversation. **New Session** starts a new conversation with the current agent.
- **Every agent and team in the sidebar** has a **+** (new conversation with exactly this agent) and, as soon as it has open tabs, a counter such as **2 ▾**. Click the counter for a dropdown with its open conversations – title, *open now* / *5 min ago*, × to close – and **+ New conversation**; click a conversation to switch to it. A click elsewhere closes the dropdown.
- **Clicking an agent or team** in the sidebar (🤖 Agents / 👥 Teams) goes to its open tab – or, if it has none, **resumes its last conversation** (only an agent you never used starts a new one).
- **Closing:** **×** closes a tab, **Close others** closes all tabs except the active one. Closing only *hides* the conversation – it stays on the server and can be reopened. A conversation in which you never wrote anything is deleted when you close it.
- **🕘 All conversations** has two lists: **Open tabs** and **Closed – kept on the server**. Click a conversation to reopen it, 🗑 deletes one for good, **Delete all closed conversations** cleans up in one go.
- Reopening a tab replays the stored conversation: messages, status lines, approval cards and the team overview. An approval that is still open can be answered then; one you skipped by sending a new message shows as *not answered*.
- A tab is named after your first message. Every conversation starts with a **fixed introduction** of the agent or team: what it can do, how it is organized (members, tools, flow, limits) and an example request. The texts are in `app/agent_repo/intros.py`; the browser shows them directly – **no LLM call, no tokens** – and they are not stored in the session, so they never become part of the model's context. Update them when an agent's tools or members change.

Where sessions are stored is set by `SESSION_BACKEND`:

| Value | Storage | Survives a restart? | Default |
|---|---|---|---|
| `SQLITE` | Local file `data/sessions.db` (`SESSION_DB_PATH`) | yes | locally |
| `VERTEX` | Agent Runtime (`VertexAiSessionService`) | yes | on Cloud Run |
| `IN_MEMORY` | Process memory | no | – |

The open tabs are remembered in the browser (`localStorage`); the conversations themselves are on the server. The REST API offers `GET /api/v1/sessions` (all conversations, each once) and `DELETE /api/v1/sessions?agent_id=…&session_id=…` (answers `{"status": "error", …}` if it fails – the UI then shows a message instead of silently keeping the conversation).

**Which agent a session belongs to:** every new session gets its app in the state key `session_app` (`app/handlers/session_handler.py`). On Agent Runtime all agents share one reasoning engine, and `VertexAiSessionService.list_sessions` ignores `app_name` – without the tag every conversation would be listed once per agent (and could be resumed by the wrong agent). So the handler lists the engine once and sorts the sessions by their tag; `get_session` refuses another agent's session. Sessions from before the tag are assigned by the authors of their events (and tagged with your next message); empty ones are not listed.

**📎 Artifacts** – files the agents create (PDF reports) and files you upload are stored per conversation in the bucket (`GcsArtifactService`: `<app>/<user>/<session>/<file>/<version>`). The panel has two views:

- **Current chat** – the files of the open conversation.
- **All artifacts** – every file of every agent and conversation, newest first (`GET /api/v1/artifacts/all`, read straight from the bucket, no LLM). Each entry shows the agent, the conversation (its tab name, or *chat in the cloud app* / *chat in the local app* / *deleted chat* / *via MCP*), date and size; click to download, 💬 opens the conversation. Local and Cloud Run use the same bucket, so both apps see all files – but only their own conversations.

The choice is remembered in the browser.

**One run per conversation:** if the same conversation is open in two windows and both send at the same time, the second one waits (*"This conversation is busy in another window…"*) instead of writing conflicting events. Should it still happen (e.g. on several Cloud Run instances), the chat asks you to reopen the tab.

### 6.2 Inspector: events, state and session

The **🔍 Inspector** bar at the bottom of the window opens a drawer (click it, **Ctrl+`** or **Alt+I**; drag its top edge to resize). It shows the raw view of the open conversation – what ADK really stored – and updates live while a request runs:

| Tab | What you see |
|---|---|
| **📜 Events** | Every ADK event, grouped by request: time since the request started, author, kinds (`text`, `call`, `result`, `transfer`, `state`, `approval`, `artifact`, `file`, `thought`, `error`), a summary and the tokens. Click a row for its JSON. Search, filter by agent and kind, **⬇ JSONL** exports the log. |
| **🧠 State** | `session.state` as a tree. Keys changed in the last request are highlighted, each key is tagged (`settings`, `session`, `temp`, `user`, `app`). On the right: every `state_delta`, newest first – e.g. `output_key` results, the board, the plan, the session title. |
| **🗂 Session** | Session ID, agent, app name, user, storage (SQLite / Agent Runtime / in memory), last update, number of requests and events, total tokens, artifacts, a link to the raw JSON. |
| **⏱ Timeline** | One request as bars: when each agent worked (from the event timestamps) and how long each tool call took – striped bars for AgentTools and A2A calls, so parallel calls and slow steps are visible. |

Long texts, tool arguments and results are shortened and file contents are never sent back. The data comes from `GET /api/v1/inspect?agent_id=…&session_id=…` (`app/handlers/inspector.py`) and from `inspect` messages during a run.

### 6.3 Add course documents (RAG)

All agents share **one** **Vertex AI RAG Engine** corpus (`agentic-ai-engineering-rag`, created automatically on the first start). It is searched by the agents whose job is the lecture: the 📚 Course Expert, the 👋 Welcome agent (questions about the lecture), the 🧑‍🏫 Tutor, the course-research steps of 📄 Report Writer and 🕸️ Report Graph, the `course_expert` of the Study Team, Orchestrator and Peer Team, and the course researcher of 🧬 Deep Research. Agents with another job (Summarizer, web Researcher, Fact-Checker) do not search it. Adding documents needs no extra step:

- **In the app:** open **🗂️ RAG Docs** (available for every agent – it is the same corpus) and drop files on *Add course documents* (or click *Choose files*). PDF, Word, PowerPoint, text, Markdown and HTML up to 25 MB. Each file is stored in `gs://<GOOGLE_CLOUD_STORAGE_BUCKET>/rag/` and uploaded straight into the corpus – searchable after a few seconds.
- **Via the bucket:** put files into `gs://<GOOGLE_CLOUD_STORAGE_BUCKET>/rag/` (e.g. `gcloud storage cp <file>.pdf gs://<bucket>/rag/`). The app adds every file the corpus does not have yet **when it starts** (`RAG_AUTO_SYNC`, default on) and whenever you click **↻ Sync from bucket**.
- **Removing:** ✕ in the list removes the document from the corpus *and* from the bucket folder, so it does not come back.

**Cost:** the corpus lives in a *RagManagedDb* on the **Basic** tier – a small Spanner instance that is billed around the clock, even when nobody uses the app (about 2.5 CHF per day in `europe-west3`). Turn it off when you do not need RAG, and back on before the next session:

```bash
P=<project-id>; L=europe-west3; URL="https://$L-aiplatform.googleapis.com/v1beta1/projects/$P/locations/$L/ragEngineConfig"
# off – free; deletes the RAG database and corpus (the files stay in gs://<bucket>/rag/)
curl -X PATCH -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" \
     -d '{"ragManagedDbConfig": {"unprovisioned": {}}}' "$URL"
# on again – then restart the app: it creates the corpus and adds the files from the bucket
curl -X PATCH -H "Authorization: Bearer $(gcloud auth print-access-token)" -H "Content-Type: application/json" \
     -d '{"ragManagedDbConfig": {"basic": {}}}' "$URL"
```

While it is off, the course document search does not work.

The app uploads files directly into the corpus (`rag.upload_file`). *Import from another gs:// path* (under the upload area) uses a GCS import instead; that one needs the **Cloud Resource Manager API** (see 2.5), otherwise it reports a misleading *"Bucket … does not belong to project …"*.

### 6.4 Knowledge base (OKF)

Besides RAG, the agents have a second, free knowledge source: a small **knowledge base in the [Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) (OKF v0.3)** in `app/knowledge/okf/`. The lecture's hands-on task is "Add RAG *or* OKF" (Day 1, lecture 4) – this app has both, so you can compare them.

| | RAG (6.3) | OKF |
|---|---|---|
| Content | the full course PDFs, split into chunks | 26 curated, linked concepts: the lecture's concepts, the workflow patterns, course organisation and exam, how this project runs |
| Finding things | semantic search (embeddings, vector index) | the agent searches titles, tags and descriptions, opens a concept and follows its links – *progressive context loading* |
| Where it lives | Vertex AI RAG Engine (~2.5 CHF/day) | Markdown files in the app and in the image – no cloud service, no cost, works offline and when RAG is switched off |
| Provenance | the document name | `sources` with footnotes per claim, trust level (`generated` / `verified`), `stale_after` |

**The bundle:** one Markdown file per concept with YAML frontmatter (`type` required; `title`, `description`, `tags`, `sources`, `generated` …) and normal Markdown links between concepts (`/workflows/dynamic-workflow.md`). Directories: `concepts/`, `workflows/`, `course/`, `project/`; each has an `index.md`, the root `index.md` holds the bundle metadata (`okf_version: "0.3"`), `log.md` the change history. The concepts were written from the Day 1 slides, the course script and this README and are marked *unverified* – after you have checked one, add `verified: { by: "human:<you>", at: "<ISO time>" }` and it shows as *human-reviewed*.

**Not in the public repository:** `concepts/`, `workflows/` and `course/` are written from the course material (slides, course script), so they are in `.gitignore` and stay local. `.gcloudignore` still uploads them to Cloud Build, so the deployed app has the whole bundle. A fresh clone only has `project/` (how this app works); the app runs with it, links to the missing concepts simply don't resolve. Add your own concepts to `concepts/` etc. to fill it.

**The tools** (`app/agent_repo/tools/okf_tools.py`, reading `app/context/okf/okf_handler.py`) – ADK has no OKF support, so these are plain function tools:

- `okf_search(query)` – titles, types and one-line descriptions of matching concepts (no full text yet),
- `okf_read(concept)` – one concept: text, sources, trust level, `links_to` and `linked_from`,
- `okf_browse(directory)` – the `index.md` of a directory with its concepts.

**Who uses it:** 👋 Welcome, 📚 Course Expert (also the `course_expert` in Study Team, Orchestrator and Peer Team and the course researcher of Deep Research) and 🧑‍🏫 Tutor. They check the knowledge base first and the course documents for details; the chat shows each step (📖 *searches the knowledge base*, 📖 *reads project/costs*).

**📖 Knowledge (OKF)** in the sidebar lists the concepts by directory with a search; click one to read it with its trust level, tags, sources, footnotes and the concepts it links to and is linked from (links inside the text open the target concept). API: `GET /api/v1/okf` (all concepts and links), `GET /api/v1/okf/concept?id=concepts/rag`.

**Adding knowledge:** add a `.md` file with frontmatter to a directory of `app/knowledge/okf/`, link it from related concepts and from the directory's `index.md`, note it in `log.md` and restart the app (the bundle is read once). `OKF_PATH` points to another bundle. `.dockerignore` excludes `*.md` except `app/knowledge/**`.

### 6.5 Memory: one shared memory of you

The agents remember facts about you across conversations – your level, preferences, weak topics, plans – in **Vertex AI Memory Bank** (the Agent Runtime `agentic-ai-engineering-memory`). There is **one shared memory** for all agents: what you tell the Researcher, the Course Expert also knows.

| | Agents | How |
|---|---|---|
| **Read** | Welcome, Summarizer, Researcher, Course Expert, Tutor · Study Team coordinator + summarizer, researcher, course expert, tutor · Orchestrator (lead) · Peer Team entry + all peers except the fact checker · Deep Research synthesizer | `preload_memory` – before each model call, the memories that match your message are added to the request |
| **Write** | the apps you talk to directly: the five single agents, Study Team, Orchestrator, Peer Team (`memory_write` in `agent_registry.py`) | `MemoryWriterPlugin` (`app/context/memory/memory_plugin.py`) sends the messages of each request to Memory Bank, which extracts the facts in the background – the answer is not delayed |
| **Neither** | Report Writer, Report Graph, Summarize + Evaluate, Deep Research planner / researchers / gap check, workers and pipeline steps, 🌐 KARP Fact-Checker | workflow steps work on the task only; agents that call **external** services (KARP, Summary Critic) never see your memory. The Orchestrator reads it but is told never to pass personal facts to KARP |

**How it is shared:** ADK files memories per app (`tutor_agent_app`, `study_team_app` …). `SharedMemoryBankService` (`app/context/memory/memory_bank_handler.py`) replaces that with one scope, `MEMORY_SCOPE` (default `agentic_ai_engineering`), for reading and writing. **🧠 Memory** in the sidebar (available for every agent) lists the facts. Each agent's introduction says how it uses memory.

**Cost:** reading is a similarity search per model call (a few lines of extra context); writing is one Memory Bank extraction per request of the apps above.

### 6.6 Run with Docker

The app and its own A2A agent (the **Summary Critic**, see 9.7) run as two containers:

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

The app then runs on **http://localhost:8080**. The `data` volume keeps the SQLite sessions when the container is rebuilt; `data/` is in `.gitignore`.

**Why `--network host`:** ADK's `RemoteA2aAgent` only accepts agent cards over **https** or plain http on **localhost** (a security rule). With host networking the app reaches the critic at `http://localhost:8001`. Without Docker (`uvicorn`), that works directly. On Cloud Run the critic runs as its own service `summary-critic` with an https URL, which `deploy/service.yaml` already sets as `SUMMARY_CRITIC_CARD_URL` (see [deploy/README.md](deploy/README.md), 1.3 step 5); on Hugging Face set `SUMMARY_CRITIC_CARD_URL` to the Space's URL.

### 6.7 Tracing (OpenTelemetry)

ADK emits OpenTelemetry spans for every agent run, model call and tool call. `app/telemetry.py` exports them – together with the HTTP spans of FastAPI and outgoing calls – to **Google Cloud Trace** (OTLP to `telemetry.googleapis.com`).

- **On:** always on Cloud Run; locally with `OTEL_ENABLED=true` in `.env` (needs `gcloud auth application-default login`). `OTEL_TRACES_SAMPLER_RATIO` (default `1.0`) sets the share of traced requests.
- **One trace per chat request:** the root span `chat <agent>` (attributes `app.agent_id`, `app.adk_app`, `gen_ai.conversation.id` = session id), below it `invoke_agent`, `generate_content <model>` with token counts and `execute_tool <tool>` (e.g. `execute_tool okf_search`, `execute_tool search_course_documents`). An approval answer gets its own trace (`chat <agent> (approval)`). The WebSocket connection is a separate, short trace linked from each request.
- **Where:** Cloud Console → **Trace → Trace explorer**; filter by span name or attribute. Log lines carry the trace id (*View trace* in Cloud Logging).
- Cloud Run's front end marks most requests as *not sampled* – the app ignores that, otherwise nothing would be recorded in the cloud. Health checks and per-frame WebSocket spans are left out.

Setup of the API and IAM role: [deploy/README.md](deploy/README.md), section 1.3 step 3.

### 6.8 Evaluate an agent (ADK eval)

`evals/` holds an ADK evaluation for the **Course Expert**. `adk web` treats each folder in it as one agent:

| File | What it is |
|---|---|
| `evals/course_expert/agent.py` | `root_agent` = the real Course Expert from `app/agent_repo/course_expert_agent` (nothing is copied) |
| `evals/course_expert/course_expert_project.evalset.json` | **Eval set** ([`EvalSet`](https://github.com/google/adk-python/blob/main/src/google/adk/evaluation/eval_set.py)) with one **eval case** ([`EvalCase`](https://github.com/google/adk-python/blob/main/src/google/adk/evaluation/eval_case.py)) |
| `evals/course_expert/test_config.json` | Metrics and thresholds for `adk eval` on the command line |

**The eval case `rag_cost`:** the user asks *"How much does the RAG Engine of this project cost per day?"*. The answer is in the public part of the knowledge base (`project/costs`), so the case runs in every clone of the repo. The case stores:
- **Expected tool call** (`intermediate_data.tool_uses`): `okf_read(concept="project/costs")`, so the agent must look the answer up in the knowledge base (OKF). Only this call is listed: the wording of the `okf_search` before it varies from run to run.
- **Reference answer** (`final_response`): about 2.5 CHF per day, even when idle, why, and that it can be switched off, with a citation.
- **Rubrics** for the LLM-judge metrics: the response states the amount, says it also costs when idle and cites its source (`FINAL_RESPONSE_QUALITY`); the agent reads `project/costs` and uses only the course tools (`TOOL_USE_QUALITY`).

**Run it in the web UI (`adk web`):**

```bash
adk web evals          # http://localhost:8000 – needs the dev dependencies (uv sync)
```

1. Pick the agent **course_expert** at the top and open the **Evals** tab. Then open the eval set **course_expert_project**.
2. Select the case `rag_cost` (or use **Run All**). The **Run evaluation** dialog opens.
3. Select the metrics:
   - Untick **Tool Trajectory**.
   - Tick **Tool Parameter Match** (threshold 1.0).
   - Set **Response Match** to about **0.35**.
4. Click **Run**. The result shows PASS/FAIL per metric, the expected next to the actual tool calls, and the answer. The **history** icon lists earlier runs, and **Compare** puts two runs side by side.

New cases can be recorded in the same tab. Chat with the agent, then use **From Current Session**. The current session becomes a case, with its tool calls and answer as the expected values; edit them with the ✏️ icon.

**Why these metrics in the UI:** the run dialog sends only a threshold per metric, so:
- **Tool Trajectory** compares *exactly* (name and arguments, nothing extra). Course Expert also searches the knowledge base and usually the course documents, with wording that changes from run to run, so this metric fails although the agent works correctly. **Tool Parameter Match** pairs the expected calls *in order* and allows extra calls.
- **Response Match** is ROUGE-1 (word overlap with the reference). Free-text answers vary in length, so a threshold of 0.7 is too strict; real answers to this question scored 0.38–0.65.
- The **LLM-judge metrics** (Final Response Match V2, Rubric Based …, Hallucinations) need a criterion with judge settings, which the dialog doesn't send. In ADK 2.15.1 they end as *not evaluated*. **Safety** and **Response Evaluation** use the Vertex evaluation service, which doesn't run in europe-west3.

**Run it on the command line (all metrics):** `test_config.json` sets the tool trajectory to `IN_ORDER` and lets `gemini-3.5-flash` judge the rubrics. ADK's default judge, `gemini-2.5-flash`, isn't available in europe-west3.

```bash
adk eval evals/course_expert evals/course_expert/course_expert_project.evalset.json \
  --config_file_path evals/course_expert/test_config.json --print_detailed_results
```

Both ways run the agent for real (Gemini, OKF, RAG) and write the results to `evals/course_expert/.adk/eval_history/` (ignored by git). `evals/` is not part of the Cloud Run image: evaluation is a development step.

## 7. Working with Claude Code

### 7.1 Chat with Claude Code

You work with Claude Code through its chat panel:

1. Open the panel (Spark icon or **✻ Claude Code** in the status bar) and type your request in the prompt box at the bottom, e.g. *"Explain how the greeting agent is wired into the FastAPI app"*
2. Press `Enter` to send and `Shift+Enter` for a new line
3. Claude answers in the chat. When it wants to edit a file or run a command, it shows the change in the chat and asks for your approval, depending on the permission mode.

Useful chat features:

- **Context:** Claude automatically sees the open file and any code you have selected in the editor. You can paste images from the clipboard into the prompt box and drag in files while holding `Shift`.
- **Several chats:** each conversation keeps its own history. Use **Open in New Tab** from the Command Palette to work on several tasks in parallel.
- **Session history:** click the **Session history** button at the top of the panel to search, resume, rename or archive earlier chats
- **Slash commands:** type `/` in the prompt box for the command menu, e.g. `/model` to switch the model, `/plan` to plan before editing, `/compact` to free up context in long chats, and `/usage` to check how much of your Pro limit you have used

### 7.2 Using Claude Code in this project

- **Reference files** with `@`, e.g. `@app/agent_repo/greeting_agent/agent.py` or `@app/` for a folder. Press `Alt+K` (macOS: `Option+K`) to insert the current selection with line numbers.
- **Permission modes** (bottom of the prompt box): **Manual** asks before every edit and command. This is a good starting point because you review each change as a side-by-side diff. **Plan** proposes a plan first and waits for your approval.
- **Shortcuts:** `Ctrl+Esc` (macOS: `Cmd+Esc`) toggles focus between the editor and Claude. `Ctrl+Shift+Esc` (macOS: `Cmd+Shift+Esc`) opens Claude in a new tab.
- **Troubleshooting:** run **Claude Code: Show Logs** from the Command Palette.

> **Note:** The extension doesn't add the `claude` command to your terminal. To use Claude Code in the integrated terminal as well, install the [standalone CLI](https://code.claude.com/docs/en/setup).

## 8. MCP Server

The app also runs an [MCP](https://modelcontextprotocol.io) server at `/mcp`, on the same port as the chat. Other AI clients (Claude Code, Cursor, other ADK agents, ...) can use it to call the app's agents as tools.

| Tool | What it does |
|---|---|
| `list_agents` | Lists the agents and what they can do |
| `ask_agent` | Sends a message to any agent; pass the returned `conversation_id` to continue the conversation |
| `summarize_text` | Summarizes a text with the summarizer agent (optional `instructions`, e.g. "3 bullet points") |
| `summarize_file` | Summarizes a base64-encoded file (PDF, Word, text, Markdown, images; max 10 MB) |
| `list_artifacts` | Lists the files saved in a conversation |
| `get_artifact` | Returns one of those files (text or base64) |

MCP conversations are separate from the browser chat (own user scope `MCP_USER_ID`).

**Connect Claude Code** (app running locally on port 8000):

```bash
claude mcp add --transport http agentic-ai http://localhost:8000/mcp
```

**Security:** set `MCP_API_KEY` in `.env` to require a key (`Authorization: Bearer <key>` or `X-API-Key: <key>`). Without a key the endpoint is only reachable via `localhost`; on Cloud Run it is disabled unless a key is set (see [deploy/README.md](deploy/README.md)). With a key:

```bash
claude mcp add --transport http agentic-ai https://<your-service-url>/mcp \
  --header "Authorization: Bearer <MCP_API_KEY>"
```

To try the tools interactively, run `npx @modelcontextprotocol/inspector` and connect to `http://localhost:8000/mcp` (transport: Streamable HTTP).

## 9. Agents and Agent Teams

Besides single agents (Welcome, Summarizer, Researcher, Course Expert, Tutor) and an **external agent reached over A2A** (🌐 KARP Fact-Checker, see 9.5), the app contains several multi-agent systems. Each one shows a different level of how dynamic the collaboration is:

| Level | Agent | Pattern (ADK) | Who decides what happens? |
|---|---|---|---|
| 1 | 📄 **Report Writer** | Template workflow agents: `SequentialAgent` → `ParallelAgent` (web + course research) → `LoopAgent` (writer ⇄ critic) → PDF | The code: always the same steps |
| 1 | 🕸️ **Report Graph** | Graph-based `Workflow`: nodes + edges, `JoinNode`, conditional route `revise` / `approved` (cycle) → PDF | The graph: predefined paths, the route picks one |
| 1 | 🧪 **Summarize + Evaluate** | `SequentialAgent`: Summarizer → evaluator that calls the **own A2A agent** Summary Critic | The code; the evaluation runs outside the app |
| 3 | 🧬 **Deep Research** | Dynamic workflow: orchestrator node with `ctx.run_node()` – plan, parallel fan-out, gap-check loop, synthesis | The code at runtime: loops, branches and parallelism in Python |
| 2 | 🎓 **Study Team** | Coordinator `LlmAgent` with `sub_agents` (transfer) | The model picks *which* expert answers |
| 3 | 🧠 **Orchestrator** | Workers as `AgentTool`s, `record_plan`, parallel calls | The model plans the steps, delegates, checks and re-plans |
| 4 | 🧠 **Orchestrator** | `spawn_specialist` builds a new `LlmAgent` at runtime | The model *creates* new specialists |
| 5 | 🤝 **Peer Team** | Peers transfer to each other, shared board in session state | The peers decide among themselves – no boss |

The sidebar buttons stay at the top while the list scrolls: **🤖 Agents** (single agents in the section **Assistants** and the external agent in **External agents · A2A**, chip `A2A`), **👥 Teams** right below it (the **Agent teams**, with a level chip `L1`–`L5`), **📎 Artifacts**, **🗂️ RAG Docs** (the shared course documents), **📖 Knowledge (OKF)** (the knowledge base, see 6.4), **🧠 Memory** (what the agents remember about you – shared) and **🎛️ Settings** (the controls of the selected team or agent).

| Agent | Sidebar | Team at work panel | 🎛️ Settings |
|---|---|---|---|
| Welcome, Summarizer, Researcher, Course Expert, Tutor | 🤖 Agents · Assistants | – | – |
| 🌐 KARP Fact-Checker | 🤖 Agents · External agents | `fact_checker_agent` (lead) + 🌐 KARP (`A2A remote`) | External agents |
| 📄 Report Writer | 👥 Teams · L1 | its graph from START: the two research steps in a *parallel* box, writer → critic in a *loop* box with the `repeat (max. 3)` back edge, then the publisher | – |
| 🕸️ Report Graph | 👥 Teams · L1 | the real graph: START, agent ○ / function □ / JoinNode ◇ nodes, edges with routes, the `revise` cycle | – |
| 🧪 Summarize + Evaluate | 👥 Teams · L1 | START → Summarizer → Summary Evaluator, and 🧪 Summary Critic (`A2A remote`) below, outside the app | External agents |
| 🧬 Deep Research | 👥 Teams · L3 | orchestrator node → its `ctx.run_node` children (dashed): planner, researcher, course_researcher, gap_checker, synthesizer | – |
| 🎓 Study Team | 👥 Teams · L2 | coordinator + 6 sub-agents (incl. `fact_checker`) + 🌐 KARP | External agents |
| 🧠 Orchestrator | 👥 Teams · L3+4 | orchestrator + 6 AgentTools + ✨ specialists + 🌐 KARP | Level 3, Level 4, External agents |
| 🤝 Peer Team | 👥 Teams · L5 | entry outside + 6 peers around the shared board, every pair linked (incl. `fact_checker`) + 🌐 KARP | Level 5, External agents |

**Seeing what the team does:** the chat shows each step (handoffs, plan, worker calls, new specialists, external calls) as a small status line. When a team (or the KARP Fact-Checker) is selected, the **Team at work** panel on the right shows it live as a **topology graph**. Drag the panel's left edge to make it wider or narrower – the graph grows with it, the width is remembered, and a double-click on the edge resets it:

- **Layout:** teams with a lead (Study Team, Orchestrator, KARP Fact-Checker) are drawn as a hub – the lead in the middle, sub-agents / AgentTools on a ring, external A2A agents (🌐 KARP) outside the ring. The **Peer Team** has no boss, so it is drawn differently: the peers sit in a circle around the 📋 shared board (with its number of notes), a thin line joins every two peers that may hand over to each other (both ways, taken from their `transfers_to`), and the entry agent stays outside with one arrow into the circle – it only picks who starts, nobody hands back to it. **Workflows** (Report Writer, Report Graph, Summarize + Evaluate, Deep Research) are drawn as their real graph from **START**, top-down: for graph-based workflows the edges come from the `Workflow`, for `SequentialAgent` / `ParallelAgent` / `LoopAgent` pipelines from their structure (order, parallel branches, the loop's back edge). Parallel and loop steps sit in dashed boxes, back edges of loops and routes are amber arcs with their label (`repeat (max. 3)`, `revise`).
- **Live states:** a node lights up the moment its agent **starts** – reported by `ProgressPlugin` (`app/handlers/progress_plugin.py`, ADK `before_agent_callback`), merged into the live stream. Without it, an agent that only uses Gemini's built-in `google_search` (e.g. the Report Writer's web research) would look idle until its answer, because that search runs inside the model call and produces no event; now both research steps of the Report Writer show as working from the first second, and the chat shows *🔎 … searches the web (Google Search)*. A node pulses green while it works, amber while it waits for your approval, gets a ✓ when done and turns red when blocked; idle nodes are faded. Hover a node for its role and what it is doing, click 🌐 KARP for its agent card.
- **What happened:** every handoff (green), call / run of a worker or child node (violet), new specialist (orange), external A2A call (blue) and graph edge (teal) of the current request is drawn as a numbered arrow; the newest one is animated. When a **called** agent finishes – an AgentTool worker, a `ctx.run_node` child, an external A2A agent or a specialist – a dashed grey arrow **↩ result back** goes to its caller (red dotted if it was blocked). A **handoff** has no automatic way back, because control moves to the other agent; you only see an arrow back when that agent hands over again. Repeated arrows between the same two agents are drawn once with a counter (e.g. `5×`); a legend under the graph explains the arrow types. A specialist created at runtime appears as a new ✨ node and goes away when you send the next request.
- **🕘 Activity:** under the graph, everything the agents did in this conversation – newest on top, grouped by request (*Request 1 · “…”*, …), with time, agent and what it did (took over, delegated, asked KARP, posted to the board, finished, needs you, your decision). Past requests stay in the list and it is rebuilt when you reopen the tab; the agent that is working right now is highlighted.
- **Members:** small chips with their state (the static structure is in 🗺 Topology).
- **✋ Your decisions:** every approval card of the request with your answer – ⏳ waiting, ✅ approved, ⛔ rejected or ⏭ not answered; the waiting member shows *needs you* and then *approved by you* or *rejected by you*.
- **Level 3:** the orchestrator's plan; the step that is running is highlighted and finished steps get a ✓. **Level 5:** the shared board with the notes the peers posted.
- **Counters** at the top: handoffs, worker calls, new specialists and external calls in this request.

The members come from the agent tree itself (`app/agent_repo/team_structure.py`, sent as `members` by `/api/v1/agents`), so the panel stays correct when a team changes. The live states are `team` / `plan` / `board` messages from `app/handlers/event_presenter.py`. Workers called as `AgentTool` run inside a tool call, so the panel shows when they start and finish, but not their inner steps. The panel is hidden on narrow screens (below 820 px).

**🗺 Topology – the real agent tree:** the **🗺 Topology** button in the header shows the complete ADK agent tree of the selected agent or team, read from the live agent objects (`GET /api/v1/topology?agent_id=…`, built by `topology()` in `app/agent_repo/team_structure.py`), so it always matches the code:

- every agent with its **type** (`LlmAgent`, `SequentialAgent`, `ParallelAgent`, `LoopAgent`, `RemoteA2aAgent`, custom agents), **model**, `output_key` and max. rounds,
- the **edges**: ↪ sub-agents (`transfer_to_agent`), → / ⇉ / 🔁 workflow steps (in order, at the same time, repeated), 🛠 AgentTools (result returns to the caller), 🌐 external A2A agent,
- per agent its **🔧 tools**, its **🛡 guards** (callbacks such as `gate_peer_handoff`, `limit_worker_calls`, `reset_board_on_new_request`) and **⇄ transfers to** – the agents it may hand the conversation to (e.g. Study Team members only back to the coordinator, Peer Team peers to each other but not back to the entry agent).

**Controlling levels 3–5 and external agents:** select a team in 👥 Teams (or the KARP Fact-Checker in 🤖 Agents) and open **🎛️ Settings** in the sidebar. It always lists every control; each box says which agents use it, and the boxes of the selected agent come first and are highlighted (the others are dimmed but can still be changed):

- **Level 3:** maximum number of worker calls per request.
- **Level 4 – new specialists:** `Off` / `Ask me` / `Auto`, max. specialists per request, and which tools a specialist may get.
- **Level 5 – peer handoffs:** `Off` / `Ask me` / `Auto` and max. handoffs per request.
- **🌐 External agents (A2A):** `Off` / `Ask me` (default) / `Auto` and max. external calls per request – every call sends text to another organisation.

With `Ask me`, the team stops and shows an approval card (**Approve** / **Reject**) in the chat. The settings are stored in your browser and sent with each message; the defaults come from the `TEAM_*` variables in `.env`. Over MCP nobody can approve, so `Ask me` is treated as `Off` there.

The code lives in `app/agent_repo/` (one package per agent) and `app/agent_repo/team_controls.py` (all limits and approvals).

### 9.1 How the Report Writer works (Level 1 – fixed workflow)

<img src="docs/teams/report-writer.svg" width="420" height="270" alt="Report Writer diagram">

<sub>Fixed pipeline: web and course research run in parallel, writer and critic loop up to three times, then the publisher (plain code) saves the PDF.</sub>

The Report Writer is a pipeline: the **code** decides the order of the steps, and the model only fills in the content. It runs the same steps every time:

```text
SequentialAgent "report_writer"
 ├─ 1. ParallelAgent  "report_research"     web research  ‖  course-document research
 ├─ 2. LoopAgent      "report_write_review" writer → critic → writer → critic …  (max. 3 rounds)
 └─ 3. PdfPublisherAgent                    saves the draft as a PDF (no LLM)
```

**What happens during a request:**

1. **Reset:** a `before_agent_callback` clears the results of the previous report (`research_web`, `research_docs`, `draft`, `review`), so a new topic does not "revise" an old draft.
2. **Research in parallel:** the researcher (Google Search) and the course expert (RAG) run *at the same time*. Each stores its result in session state via `output_key`.
3. **Write ⇄ review loop:** the writer reads both results through the `{research_web?}` / `{research_docs?}` placeholders in its prompt and writes `draft`. The critic reads `{draft?}` and either lists improvements (→ next round, the writer revises) or calls `exit_loop` and replies "APPROVED". After at most 3 rounds the loop ends anyway.
4. **PDF:** `PdfPublisherAgent` is a plain `BaseAgent` without a model. It turns the Markdown draft into a PDF artifact (Artifacts panel) and shows the report in the chat.

**Key idea:** the agents never talk to each other. They only exchange data through **session state** (`output_key` → `{placeholder}`). There is nothing to control in 🎛️ Settings, because nothing is decided at runtime except when the critic is satisfied.

**Try it:** select 📄 **Report Writer** and send a topic, e.g. *"Retrieval-Augmented Generation"*.

The code: `app/agent_repo/report_agent/` (`create_report_pipeline`, `PdfPublisherAgent`, the writer and critic factories) and `app/agent_repo/tools/report_pdf.py`.

### 9.2 How the Study Team works (Level 2 – dynamic routing)

<img src="docs/teams/study-team.svg" width="420" height="270" alt="Study Team diagram">

<sub>A coordinator transfers your request to one member, who hands back when done. The fact checker can also ask KARP, another company's agent, over A2A.</sub>

The Study Team is a **coordinator with members** (hub and spoke). The model decides *which* expert answers, but each expert works alone.

```text
                    study_team (coordinator)
   ┌────────┬──────────┼─────────┬──────┬────────────┬──────────────┐
summarizer researcher course_expert tutor fact_checker report_writer (the Level 1 pipeline)
                                            └─ ask_karp → 🌐 KARP (external, A2A)
```

**What happens during a request:**

1. **The coordinator reads the request.** It answers greetings and "what can you do?" itself. If the request is unclear, it asks one short question.
2. **Routing:** for everything else it calls `transfer_to_agent` with the best member. ADK then hands the whole conversation to that member, and the member answers the user directly.
3. **The member stays in charge:** the next message goes to the same member, so you can keep talking to the tutor or the summarizer.
4. **Back to the hub:** if you ask something outside its expertise, the member transfers back to `study_team`, which routes again. Members **cannot** transfer to each other (`disallow_transfer_to_peers=True`) – that is the difference to the Peer Team.

**Key idea:** routing with `sub_agents` and `transfer_to_agent`. The model picks the path, but only one agent works on a request. A whole workflow (the Report Writer) can be a member too.

**Try it:** select 🎓 **Study Team** and try *"Summarize the uploaded PDF"*, then *"Quiz me on agents"*, then *"What is new in Gemini this month?"*. The chat shows a status line for each handoff.

The code: `app/agent_repo/study_team/`.

### 9.3 How the Orchestrator works (Level 3 – dynamic planning, Level 4 – dynamic team building)

<img src="docs/teams/orchestrator.svg" width="420" height="270" alt="Orchestrator diagram">

<sub>Plans, calls workers like functions and collects their results. It adds a new specialist when none fits and can ask KARP over A2A.</sub>

The Orchestrator is a **manager that keeps control**. Workers are not sub-agents it hands over to, but **tools** it calls (`AgentTool`). It gets each result back, so it can check it and plan again.

```text
orchestrator
 ├─ record_plan                       writes the plan to session state
 ├─ researcher · course_expert · summarizer · writer · critic · report_pipeline   (AgentTools)
 ├─ spawn_specialist                  creates a new agent at runtime (Level 4)
 └─ ask_karp                          asks 🌐 KARP, an external agent (A2A, see 9.5)
```

**What happens during a request (Level 3):**

1. **Plan:** the orchestrator calls `record_plan` with 2–6 steps, each naming a worker. The chat shows the plan.
2. **Delegate:** it calls workers as tools, each with a complete, self-contained task (workers do not see the conversation). Several calls in the same turn **run in parallel**.
3. **Check:** it reads the results. If something is missing or contradictory, it updates the plan and delegates again.
4. **Answer:** it combines the results into one answer, with sources.

**Guardrail:** every worker call passes `limit_worker_calls` (a `before_tool_callback`). After **max. worker calls per request** (default 8, range 1–20) further calls return `limit_reached` and the orchestrator must answer with what it has.

**What happens when it creates a new specialist (Level 4):**

If no worker fits a step (e.g. a devil's advocate, an exam question generator, a Socratic tutor), the orchestrator calls
`spawn_specialist(role, instruction, task, tools)`:

1. **Tools are filtered:** the specialist only gets tools that are ticked in 🎛️ Settings (`web_search`, `course_docs`, `files`). Others are dropped and reported as `denied_tools`.
2. **The policy check** (`check_spawn_allowed`) applies the Team settings:

   | Setting | What happens |
   |---|---|
   | **Ask me** (default) | The run pauses with an approval card: *"Create a new specialist '…' (tools: …)?"* |
   | **Auto** | The specialist is created right away. |
   | **Off** or **Reject** | Blocked (`disabled` / `rejected_by_user`); the orchestrator re-plans with the existing workers. |
   | **Limit reached** | Blocked (`limit_reached`). Default max. 2 specialists per request (0–5). |

3. **Build and run:** a new `LlmAgent` is created with the generated instruction and the allowed tools, and runs once through `AgentTool` inside the same session (so it can see uploaded files). Its result goes back to the orchestrator like any worker result. Spawning also counts as a worker call.

**Key idea:** the model does not just choose a path (Level 2) – it designs the path (Level 3) and even the team (Level 4), while the user keeps limits and approvals.

**Try it:** select 🧠 **Orchestrator** and ask *"Compare what the course documents and the web say about multi-agent systems, then let the critic check it"* (Level 3, parallel calls). For Level 4, ask for a role the team does not have, e.g. *"Create 5 exam questions on RAG with a grading scheme"* or *"Play devil's advocate against multi-agent systems"*.

The code: `app/agent_repo/orchestrator_agent/` (`record_plan`, `spawn_specialist`) and `make_worker_call_limiter` / `check_spawn_allowed` in `app/agent_repo/team_controls.py`.

### 9.4 How the Peer Team works (Level 5 – self-organizing team)

<img src="docs/teams/peer-team.svg" width="420" height="270" alt="Peer Team diagram">

<sub>No coordinator: an entry agent picks who starts, then any peer can hand over to any other. They share a board; the fact checker can ask KARP over A2A.</sub>

The Peer Team has no boss. Six equal peers – `researcher`, `course_expert`, `summarizer`, `writer`, `critic` and `fact_checker` (asks 🌐 KARP over A2A, see 9.5) – decide among themselves who continues, and they share their work on a **board** in the session state.

**Who can talk to whom:** every peer may hand over to each of the five others (`disallow_transfer_to_peers=False`), but not back to the entry agent (`disallow_transfer_to_parent=True`) – 15 possible pairs, each usable in both directions. "Talking" means two things: a **handoff** (`transfer_to_agent` – the conversation moves to the other peer; only one peer works at a time, there is no direct chat between two peers) and **notes on the shared board**, which every peer reads before it starts. Which of the possible handoffs actually happen is decided by the peers at runtime; the Team at work panel numbers them on top of the peer circle.

**What happens during a request:**

1. **New request:** a new text message clears the board (`reset_board_on_new_request`).
2. **Entry agent:** `peer_team` does no work itself. It only hands the request to the peer best suited to start (for a plain greeting it introduces the team itself).
3. **The peer works.** Every peer follows the same protocol (`PEER_PROTOCOL` in `peer_team/prompt.py`):
   1. `read_board` – read the complete results of the other peers.
   2. Do only its own part.
   3. `post_note` – post its *complete* result (the full draft, all findings with sources, the full review). The board is the only way the others see it.
   4. Either hand over to the best next peer with `transfer_to_agent`, or write the final answer for the user.
4. **The handoff gate:** every `transfer_to_agent` call first goes through `gate_peer_handoff` (a `before_tool_callback` on every peer in `team_controls.py`). It applies the settings from **🎛️ Settings**:

   | Setting | What happens |
   |---|---|
   | **Auto** (default) | The handoff goes through, and the handoff counter goes up by one. |
   | **Ask me** | The run pauses and the chat shows an approval card. After **Approve**, the run resumes. The board is kept, because the resumed message is a confirmation, not new text. |
   | **Off** or **Reject** | The handoff is blocked (`handoffs_disabled` / `handoff_rejected_by_user`), and the current peer must write the final answer itself. |
   | **Limit reached** | The handoff is blocked the same way (`handoff_limit_reached`). By default each request allows 6 handoffs (`TEAM_MAX_HANDOFFS`, 0–15). |

5. **Next peer or final answer:** the next peer starts again at step 3, until one peer decides that the request is answered.

**Why it always ends:** a blocked handoff always comes with the message "do not hand over again, finish the task yourself", so the team cannot loop forever. Peers also cannot hand back to the entry agent (`disallow_transfer_to_parent=True`), and the prompt tells them to avoid ping-pong.

**Example** ("Write 3 sentences on what an AI agent is, then let the critic review it", in **Ask me** mode):

```text
↪ Peer Team hands over to Writer
📌 Writer posted to the board: # Draft: What is an AI Agent? …
↪ Writer hands over to Critic        → ✋ Approval needed: writer wants to hand over to critic. Allow?
📌 Critic posted to the board: ### Review of the draft …
🧐 Critic writes the final answer: the draft plus its review
```

The code: `app/agent_repo/peer_team/` (the team and its prompts), `app/agent_repo/tools/blackboard.py` (`post_note`, `read_board`, board reset) and `gate_peer_handoff` in `app/agent_repo/team_controls.py`.

### 9.5 External agent via A2A: KARP Fact-Checker

**A2A (Agent2Agent)** is an open protocol for agents of *different organisations* to work together. An agent publishes an **agent card** (`/.well-known/agent-card.json`: name, provider, endpoint, skills, input/output formats, authentication); a client reads the card and sends A2A messages to the endpoint. The client never sees the remote agent's prompts, models or code.

This app uses a real public A2A agent: **KARP Research by SoulDriver** (Australia), listed in the public [A2A Registry](https://a2aregistry.org). KARP lets **GPT, Gemini, Grok and Claude** each search the web and judge – an independent second opinion for teams that otherwise run only on Gemini.

| KARP skill | What it does | Free beta |
|---|---|---|
| `fact_check` | Verdict on one claim (confirmed / disputed / unverifiable / contested), agreement (e.g. 4/4), confidence, each model's reasoning and sources. 10–45 s | 5 a day |
| `research_cards` | Multi-model research cards on a question | 25 a day |
| `research_coverage` | Does KARP's library cover a question? | unlimited |

**Where it is used:**

- 🌐 **KARP Fact-Checker** in the sidebar (🤖 Agents → External agents · A2A): a local Gemini agent (`fact_checker_agent`) that phrases the claim, asks KARP and explains the result.
- **Study Team** and **Peer Team:** a `fact_checker` member / peer.
- **Orchestrator:** the tool `ask_karp` directly, e.g. *"Write three sentences on RAG and have the key fact checked externally."*

**What happens during a call:**

1. An agent calls `ask_karp(request, skill)`.
2. **Policy check** (`check_external_allowed`): with **Ask me** (default) the run pauses with *"Send to the external agent KARP (SoulDriver) (fact_check): “…”? This leaves the app."* – **Off** blocks it (`external_disabled`), the per-request limit (default 2) returns `limit_reached`.
3. **A2A call:** ADK's `RemoteA2aAgent` reads the agent card, sends a JSON-RPC `message/send` with the skill in the request metadata (`{"skill": "fact_check"}`) and waits for the A2A task.
4. KARP's structured result (an A2A data part) is turned into short text (verdict, agreement, one line per model, sources); the agent answers with it. If KARP does not answer, the tool returns `unreachable` and the agent continues without it.

**Seeing it:** the chat shows *🌐 … asks the external agent KARP Research via A2A*; the Team at work panel has a 🌐 **KARP Research** card (`A2A remote`) in the box *Outside this app · via A2A*. Click it – or *Show KARP's agent card* in 🎛️ Settings – to see the **live agent card** (endpoint, protocol version, skills, authentication). `GET /api/v1/external-agents` returns it as JSON.

**Things to know:** the request text leaves the app (to SoulDriver and from there to OpenAI, xAI, Anthropic and Google) – that is why `Ask me` is the default. The free quota counts per client address and resets at 00:00 UTC. KARP is a third-party beta service and may change or be offline. Over MCP nobody can approve, so external calls are switched off there.

**Configuration** (`.env`): `TEAM_EXTERNAL_MODE` (`off` / `ask` / `auto`), `TEAM_MAX_EXTERNAL` (0–5), `KARP_AGENT_CARD_URL`, `A2A_TIMEOUT` (seconds, default 120).

The code: `app/agent_repo/external/karp.py` (`ask_karp`, the `RemoteA2aAgent` per skill, result conversion), `app/agent_repo/fact_checker_agent/` and `check_external_allowed` in `app/agent_repo/team_controls.py`.

### 9.6 How the Report Graph works (graph-based workflow)

<img src="docs/teams/report-graph.svg" width="420" height="270" alt="Report Graph diagram">

<sub>The same job as an explicit graph: the research is joined and collected, and a review gate routes the draft back to the writer or on to the PDF.</sub>

The same task as the Report Writer, but defined as an explicit **directed graph** with the ADK 2 `Workflow` class (`app/agent_repo/report_graph/`):

```text
START → prepare_topic ─┬→ web_research ───┐
                       └→ course_research ┴→ research_join (JoinNode) → collect_research
→ draft_writer → keep_draft → critic → review_gate ─ "revise"   → draft_writer   (cycle, max. 3 rounds)
                                                   └ "approved" → publish_pdf
```

- **Nodes** are LLM agents (`web_research`, `course_research`, `draft_writer`, `critic`), plain Python **function nodes** (`prepare_topic`, `collect_research`, `keep_draft`, `review_gate`, `publish_pdf`) and a **`JoinNode`** that waits for both parallel branches and passes `{node_name: output}` on.
- **Data flows as node outputs** (`Event(output=…)`): each node's output is the next node's input. Function nodes keep the research and the draft in `ctx.state`.
- **Data contract:** `critic` has an `output_schema` (`approved`, `issues`).
- **Conditional routing:** `review_gate` returns `Event(route="revise")` or `Event(route="approved")`; the edge map `{ "revise": draft_writer, "approved": publish_pdf }` picks the next node. `revise` goes back to an earlier node – a cycle – and stops after 3 rounds.

In the chat, function nodes and structured outputs appear as status lines (*🧐 Critic: ✗ not approved – 3 issues*, *⚙️ Review Gate → route revise*); the panel draws the graph from `GET /api/v1/agents` (`graph` = the real edges) and numbers the path the request took.

### 9.7 Summarize + Evaluate: our own external agent via A2A

<img src="docs/teams/summary-evaluate.svg" width="420" height="270" alt="Summarize + Evaluate diagram">

<sub>Summarizes your text; then an independent agent outside the app grades the summary over A2A.</sub>

The lecture exercise *"implement an evaluation/critique agent for your summarizer agent as external agent … add it as evaluation after the summarizer"*:

- **The external agent:** `external_agents/summary_critic/` – an ADK `LlmAgent` with an `output_schema` (verdict, overall score, coverage / faithfulness / conciseness / clarity, strengths, issues, unsupported claims), published with **`to_a2a()`** and its own **agent card** (`/.well-known/agent-card.json`, skill `evaluate_summary`). It has its own `Dockerfile`, `requirements.txt` and a Hugging Face Spaces `README.md` – it is a separate service that knows nothing about this app.
- **The team:** 🧪 **Summarize + Evaluate** (`app/agent_repo/summary_team/`) is a `SequentialAgent`: the Summarizer writes the summary (`output_key="summary"`), then the Summary Evaluator calls `ask_summary_critic(summary, source)`, which uses ADK's `RemoteA2aAgent` with the critic's agent card URL (`SUMMARY_CRITIC_CARD_URL`). The call passes the same **🌐 External agents** setting as KARP (default *Ask me*), because the summary and its source leave the app.
- **Seeing it:** the panel shows 🧪 Summary Critic outside the app; click it for its live agent card. `GET /api/v1/external-agents` lists it next to KARP.

**Deploy the critic to Hugging Face Spaces:** create a Space with SDK **Docker**, add the secret `GOOGLE_API_KEY` (a Gemini API key) and the variable `PUBLIC_URL=https://<user>-summary-critic.hf.space`, and push the files of `external_agents/summary_critic/`. Then set `SUMMARY_CRITIC_CARD_URL=https://<user>-summary-critic.hf.space/.well-known/agent-card.json` for the app. Details: `external_agents/summary_critic/README.md`.

### 9.8 How Deep Research works (dynamic workflow)

<img src="docs/teams/deep-research.svg" width="420" height="270" alt="Deep Research diagram">

<sub>Python decides at runtime: plan the question, research the parts on the web and in the course documents in parallel, ask follow-up questions for gaps (max. 2×), answer.</sub>

The control flow is **plain Python** instead of graph edges (`app/agent_repo/deep_research/`). One orchestrator node (`@node(rerun_on_resume=True)`) runs child nodes with `await ctx.run_node(...)`:

```text
plan    = run_node(planner)                         # 2-4 sub-questions (output_schema), decided by the LLM
answers = gather(run_node(researcher, q) for q …,    # one parallel web run per question (use_sub_branch=True)
                 run_node(course_researcher, request)) # + the course documents (RAG), in the same parallel step
loop max. 2×: gaps = run_node(gap_checker, answers)  # complete? follow-up questions?
              if not complete: answers += gather(…)  # more parallel research
return run_node(synthesizer, answers)                # the final answer
```

- **Runtime routing:** how many researchers run, and whether there is a follow-up round, is decided while the workflow runs.
- **Web and course:** the `course_researcher` (a Course Expert) answers from the course documents in parallel with the web researchers; the synthesizer says what the lecture says and what the web adds.
- **Direct data passing:** `ctx.run_node()` returns the child's output to the orchestrator – no state needed.
- **Checkpointing:** with `rerun_on_resume=True`, a resumed workflow skips children that already finished.

The children are not graph edges, so the module registers them (`register_dynamic_children`) for the panel and 🗺 Topology, where they appear as dashed `run_node` edges; the panel numbers every child run (e.g. three parallel researcher runs).

### 9.9 Team structures of the lecture and where to find them

The lecture *Agentic AI Ops – Engineering Agentic AI Systems Across the Full Operational Lifecycle* (chapter 3) presents these structures:

| Structure (lecture) | In this app |
|---|---|
| Collaborative workflow (coordinator + sub-agents, results return to the coordinator) | 🧠 Orchestrator (sub-agents as `AgentTool`s); 🎓 Study Team (coordinator with transfer) |
| Graph-based workflow (`Workflow`, edges, routes, `JoinNode`, cycles) | 🕸️ Report Graph |
| Dynamic workflow (`ctx.run_node`, runtime routing, checkpointing) | 🧬 Deep Research |
| Communication with external agents via A2A | 🌐 KARP (another organisation) and 🧪 Summary Critic (own A2A service) |
| `RoutedAgent` | not yet – Python ADK (2.15 / 2.16) has no `RoutedAgent`, it exists only in ADK TypeScript |

Template workflow agents (📄 Report Writer) and the self-organizing 🤝 Peer Team go beyond the lecture's list.
