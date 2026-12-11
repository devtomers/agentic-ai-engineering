"""Fixed introductions, shown when a new conversation opens.

The browser shows them directly – no LLM call, no tokens. Each text says what the
agent or team can do and how it is organized. They are not stored in the session,
so they never become part of the model's context.

Keep them in sync with the agents (tools, members, limits) when those change.
"""

INTROS: dict[str, str] = {
    # ── Single agents ────────────────────────────────────────────────────
    "greeting_agent": """\
Hi! 👋 I'm the **teaching assistant** of the Agentic AI Engineering lecture.

**What I can do**
- Help you set up and run this project (the README has all the steps).
- Answer questions about the lecture's content and organisation (deadlines, exam) from the **course knowledge base** and the **course documents**, and name the source.
- Point you to resources to prepare for the next sessions.

**How I'm organized:** one agent (`LlmAgent`) with the knowledge base tools `okf_search` / `okf_read` / `okf_browse` (OKF, see **📖 Knowledge**) and `search_course_documents` (RAG on the slides).

🧠 **Memory:** I read your shared memory (what the agents know about you) and add what I learn.

*Try:* "What does the lecture say about graph-based workflows?\"""",

    "summarizer_agent": """\
📝 I'm the **Summarizer**.

**What I can do**
- Summarize a text you paste, or a file you upload (PDF, Word, text, …).
- Look up missing background on the web if needed.

**How I'm organized:** one agent with two tools: `load_artifacts` (reads your uploads) and `google_search`.

🧠 **Memory:** I read your shared memory and add what I learn about you.

*Try:* upload a document and write "Summarize it in 5 bullet points".""",

    "researcher_agent": """\
🔎 I'm the **Researcher**.

**What I can do:** research current information on the web and answer with sources.

**How I'm organized:** one agent with the built-in `google_search` tool (Gemini grounding) and the knowledge base tools `okf_search` / `okf_read` / `okf_propose` (it can save what it found when you ask).

🧠 **Memory:** I read your shared memory and add what I learn about you.

📖 **Knowledge base:** ask me to save a result and I add it as a concept (unverified until you check it in **📖 Knowledge**; **🎛️ Settings** decides whether I ask first).

*Try:* "What's new in Google ADK 2?\"""",

    "course_expert_agent": """\
📚 I'm the **Course Expert**.

**What I can do:** answer questions **only** from the course material, and cite the source. If it doesn't cover a question, I say so instead of guessing.

**How I'm organized:** one agent with two knowledge sources:
- the **knowledge base** (OKF, **📖 Knowledge**): linked concepts I search with `okf_search`, open with `okf_read` and explore along their links,
- the **course documents** (RAG, **🗂️ RAG Docs**): `search_course_documents` for details from the slides.

🧠 **Memory:** I read your shared memory and add what I learn about you.

📖 **The knowledge base grows:** it starts empty – the knowledge curator learns from my answers (**🎛️ Settings › 🤖 Knowledge curator**). Say "save this to the knowledge base" and I add a concept myself. You check, keep or remove them in **📖 Knowledge**.

*Try:* "Which workflow types does the lecture distinguish?\"""",

    "tutor_agent": """\
🧑‍🏫 I'm your **Tutor**.

**What I can do**
- Quiz you on a topic, the course documents or a file you upload.
- Explain what you got wrong.
- **Remember your progress** across conversations (Memory Bank), so I can repeat your weak topics.

**How I'm organized:** one agent with `preload_memory` (loads what I remember about you), the knowledge base tools (`okf_search`, `okf_read`, `okf_browse`), `search_course_documents` and `load_artifacts`. After each answer, the app saves new facts to memory.

🧠 **Memory:** the memory is shared – the other agents also know your weak topics.

*Try:* "Quiz me on multi-agent workflows – 3 questions.\"""",

    # ── External agents (A2A) ────────────────────────────────────────────
    "fact_checker_agent": """\
🌐 I'm the **KARP Fact-Checker**, our bridge to an **external agent**.

**What I can do:** have a claim checked by KARP, an agent run by SoulDriver (Australia). KARP asks GPT, Gemini, Grok and Claude and returns their verdicts.

**How I'm organized:** a local agent with the tool `ask_karp`, which talks to KARP over the **A2A protocol**. Your claim leaves this app, so **🎛️ Settings** decides whether I may call it (off / ask me / auto).

🧠 **Memory:** none – nothing the agents know about you is sent to KARP.

*Try:* "Check: The Eiffel Tower is 330 m tall.\"""",

    # ── Multi-agent systems ──────────────────────────────────────────────
    "report_agent": """\
📄 **Report Writer** – Level 1 · fixed workflow.

**What it can do:** turn a topic into a short report, delivered as a **PDF** in 📎 Artifacts.

**How it's organized** (the order never changes – no LLM decides it):
1. **Research in parallel** (`ParallelAgent`): web research + course documents.
2. **Write ⇄ review** (`LoopAgent`, max. 3 rounds): the writer drafts, the critic reviews and ends the loop when the draft is good.
3. **Publish:** a code step (no LLM) renders the PDF.

🧠 **Memory:** not used – a fixed workflow works on the topic only.

*Send a topic*, e.g. "Multi-agent systems in Google ADK".""",

    "report_graph": """\
🕸️ **Report Graph** – Level 1 · graph-based workflow.

**What it can do:** the same as the Report Writer (topic → reviewed report → **PDF**), but built as an explicit graph.

**How it's organized** (nodes and edges of a `Workflow`):
`prepare_topic` → **web research** ∥ **course research** → `JoinNode` → writer → critic → **review gate**.
The review gate is a conditional route: *approved* → `publish_pdf`, *revise* → back to the writer (max. 3 rounds).

🧠 **Memory:** not used – the graph works on the topic only.

*Send a topic*, e.g. "A2A protocol – what it is and when to use it".""",

    "summary_team": """\
🧪 **Summarize + Evaluate** – Level 1 · fixed workflow + our own A2A agent.

**What it can do:** summarize a text or an uploaded document, then have the summary **evaluated** by an independent critic.

**How it's organized** (`SequentialAgent`):
1. **Summarizer** writes the summary.
2. **Summary Evaluator** sends summary + source over **A2A** to the **Summary Critic**, a separate service. The critic returns a score and its feedback.

The call leaves the app, so **🎛️ Settings › External agents** decides whether it may happen.

🧠 **Memory:** not used – nothing about you goes to the Summary Critic.

*Paste a text or upload a document.*""",

    "deep_research": """\
🧬 **Deep Research** – Level 3 · dynamic workflow.

**What it can do:** answer a research question thoroughly, from the web **and** the course documents, with sources.

**How it's organized:** Python code decides at runtime (`ctx.run_node`):
1. **Planner** splits the question into 2–4 sub-questions.
2. **In parallel:** one web researcher per sub-question, plus a course researcher on the course documents.
3. **Gap check** (max. 2 extra rounds): if something is missing, more researchers run.
4. **Synthesizer** writes the final answer.

🧠 **Memory:** the synthesizer reads your shared memory to fit the answer to you; nothing is saved.

*Send a research question*, e.g. "Graph-based vs. dynamic workflows – when to use which?\"""",

    "study_team": """\
🎓 **Study Team** – Level 2 · dynamic routing.

**What it can do:** whatever you need for studying: summaries, web research, answers from the course documents, quizzes, fact checks and PDF reports.

**How it's organized:** a **coordinator** reads your request and hands you (`transfer_to_agent`) to the right member:
📝 Summarizer · 🔎 Researcher · 📚 Course Expert · 🧑‍🏫 Tutor · 🌐 Fact Checker (asks KARP via A2A) · 📄 Report Writer.
A member hands you back to the coordinator when your question is outside its expertise. Members cannot hand over to each other.

🧠 **Memory:** the coordinator and the members read your shared memory (not the fact checker); the team adds what it learns about you.

*Try:* "Quiz me on A2A" or "Write a report on RAG".""",

    "orchestrator_agent": """\
🧠 **Orchestrator** – Level 3 + 4 · dynamic planning and team building.

**What it can do:** split a bigger task into steps, run workers (in parallel where possible) and put the results together. It can even **create a new specialist** at runtime.

**How it's organized:** the orchestrator stays in control. It writes a **plan**, then calls workers as tools (`AgentTool`) and gets their results back:
🔎 Researcher · 📚 Course Expert · 📝 Summarizer · ✍️ Writer · 🧐 Critic · 📄 Report pipeline · 🌐 KARP (A2A).
`spawn_specialist` creates a new agent with its own instructions and tools.

**🎛️ Settings** limit worker calls and new specialists (and may ask you first).

🧠 **Memory:** the orchestrator reads your shared memory (and never passes it to KARP); the team adds what it learns about you.

*Try:* "Compare what the lecture and the web say about agent memory, then have it reviewed.\"""",

    "peer_team": """\
🤝 **Peer Team** – Level 5 · self-organizing team.

**What it can do:** work on a task as a team of equals: research, course documents, summaries, writing, reviewing and fact checks.

**How it's organized:** there is no boss. Six peers (🔎 researcher · 📚 course expert · 📝 summarizer · ✍️ writer · 🧐 critic · 🌐 fact checker) can **hand over to any other peer**. They share their results on a common **board** (post_note / read_board).
An entry agent only picks who starts. After that, each peer decides who continues or gives the final answer.

**🎛️ Settings** limit the handoffs (and can ask you before each one).

🧠 **Memory:** the entry agent and the peers read your shared memory (not the fact checker); the team adds what it learns about you.

*Try:* "Course expert: what does the lecture say about A2A? Then the writer makes 3 sentences of it.\"""",
}
