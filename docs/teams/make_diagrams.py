"""Generate the team diagrams in docs/teams/*.svg (README).

    python docs/teams/make_diagrams.py

One small, consistent drawing per team: its structure only (no example run).
Style follows the logo: dark tile, ▶ = your request, mint = control flow
(arrowheads at both ends = transfer and back), dashed grey = result back,
dotted grey = ctx.run_node, blue = A2A (another service), amber = loops, routes
and agents created at runtime, ƒ = plain Python code.
"""

from pathlib import Path

W, H = 420, 270
BG, INK, MUTED, MINT, SKY, AMBER, NODE = "#0E1A14", "#F4F7F2", "#8FA89A", "#3DDC97", "#38BDF8", "#F5B547", "#16291F"
FONT = "Inter, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', 'SF Mono', Menlo, Consolas, monospace"
OUT = Path(__file__).resolve().parent


class Diagram:
    def __init__(self, title: str, subtitle: str):
        self.parts: list[str] = []
        self.pos: dict[str, tuple[float, float, float]] = {}
        self.title, self.subtitle = title, subtitle

    # ── nodes ────────────────────────────────────────────────
    def node(self, key, x, y, label, kind="agent", r=15, sub=None, side=False, above=False):
        """kind: start (your request) | agent | lead | function | join | external | specialist | board"""
        self.pos[key] = (x, y, r)
        if kind == "start":
            shape = (f'<circle cx="{x}" cy="{y}" r="{r * 0.62:.1f}" fill="{INK}"/>'
                     f'<path d="M{x - 3},{y - 5} L{x + 5},{y} L{x - 3},{y + 5} z" fill="{BG}"/>')
            self.pos[key] = (x, y, r * 0.62)
        elif kind == "lead":
            shape = f'<circle cx="{x}" cy="{y}" r="{r}" fill="{MINT}"/><circle cx="{x}" cy="{y}" r="{r * 0.32:.1f}" fill="{BG}"/>'
        elif kind == "function":
            s = r * 1.7
            shape = (f'<rect x="{x - s / 2}" y="{y - s / 2}" width="{s}" height="{s}" rx="6" fill="{NODE}" stroke="{INK}" stroke-width="2"/>'
                     f'<text x="{x}" y="{y + 5}" text-anchor="middle" font-family="{MONO}" font-size="14" font-weight="700" fill="{INK}">ƒ</text>')
        elif kind == "join":
            d = r + 2
            shape = (f'<polygon points="{x},{y - d} {x + d},{y} {x},{y + d} {x - d},{y}" fill="{NODE}" stroke="{AMBER}" stroke-width="2"/>'
                     f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-family="{FONT}" font-size="11" font-weight="700" fill="{AMBER}">⋈</text>')
        elif kind == "external":
            shape = (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{BG}" stroke="{SKY}" stroke-width="2.5" stroke-dasharray="4 3"/>'
                     f'<circle cx="{x}" cy="{y}" r="{r * 0.3:.1f}" fill="{SKY}"/>')
        elif kind == "specialist":
            shape = (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{BG}" stroke="{AMBER}" stroke-width="2.5" stroke-dasharray="4 3"/>'
                     f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-family="{FONT}" font-size="12" fill="{AMBER}">✦</text>')
        elif kind == "board":
            shape = (f'<rect x="{x - 30}" y="{y - 13}" width="60" height="26" rx="6" fill="#2A2412" stroke="{AMBER}" stroke-width="1.5"/>'
                     f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-family="{MONO}" font-size="10" fill="{AMBER}">board</text>')
            self.pos[key] = (x, y, 24)
        else:
            shape = f'<circle cx="{x}" cy="{y}" r="{r}" fill="{NODE}" stroke="{MINT}" stroke-width="2.5"/>'
        text = ""
        if label and side == "left":
            text = f'<text x="{x - r - 8}" y="{y + 1}" text-anchor="end" font-family="{FONT}" font-size="10.5" font-weight="600" fill="{INK}">{label}</text>'
            if sub:
                text += f'<text x="{x - r - 8}" y="{y + 13}" text-anchor="end" font-family="{MONO}" font-size="8.5" fill="{MUTED}">{sub}</text>'
        elif label and side:
            text = f'<text x="{x + r + 8}" y="{y + 1}" font-family="{FONT}" font-size="10.5" font-weight="600" fill="{INK}">{label}</text>'
            if sub:
                text += f'<text x="{x + r + 8}" y="{y + 13}" font-family="{MONO}" font-size="8.5" fill="{MUTED}">{sub}</text>'
        elif label and above:
            ly = y - r - (20 if sub else 8)
            text = f'<text x="{x}" y="{ly}" text-anchor="middle" font-family="{FONT}" font-size="10.5" font-weight="600" fill="{INK}">{label}</text>'
            if sub:
                text += f'<text x="{x}" y="{ly + 12}" text-anchor="middle" font-family="{MONO}" font-size="8.5" fill="{MUTED}">{sub}</text>'
        elif label:
            ly = y + (r if kind != "board" else 13) + 13
            text = f'<text x="{x}" y="{ly}" text-anchor="middle" font-family="{FONT}" font-size="10.5" font-weight="600" fill="{INK}">{label}</text>'
            if sub:
                text += f'<text x="{x}" y="{ly + 12}" text-anchor="middle" font-family="{MONO}" font-size="8.5" fill="{MUTED}">{sub}</text>'
        self.parts.append(f"<g>{shape}{text}</g>")

    # ── edges ────────────────────────────────────────────────
    def edge(self, a, b, style="flow", bend=0, label=None, both=False, label_at=None):
        if style == "tool":  # called like a function: task out (solid), result back (dashed)
            self.edge(a, b, "flow", bend=9)
            self.edge(b, a, "back", bend=9)
            return
        """style: flow (mint) | back (dashed, result back) | a2a (blue dashed) | loop (amber) | faint
        | mesh (thin mint line without arrow: possible both ways) | tool (flow out + back) | run (dotted: ctx.run_node)"""
        (x1, y1, r1), (x2, y2, r2) = self.pos[a], self.pos[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1
        sx, sy = x1 + dx / n * (r1 + 3), y1 + dy / n * (r1 + 3)
        ex, ey = x2 - dx / n * (r2 + 6), y2 - dy / n * (r2 + 6)
        mx, my = (sx + ex) / 2 - dy / n * bend, (sy + ey) / 2 + dx / n * bend
        color = {"flow": MINT, "back": MUTED, "a2a": SKY, "loop": AMBER, "faint": "#3B5246", "mesh": MINT, "run": MUTED}[style]
        dash = {"back": ' stroke-dasharray="5 4"', "a2a": ' stroke-dasharray="4 3"', "run": ' stroke-dasharray="2 4"'}.get(style, "")
        width = 1.5 if style in ("faint", "run") else 1.2 if style == "mesh" else 2.2
        marker = "" if style == "mesh" else f' marker-end="url(#m-{style})"' + (f' marker-start="url(#m-{style})"' if both else "")
        opacity = ' stroke-opacity="0.45"' if style == "mesh" else ' stroke-opacity="0.8"' if style == "run" else ""
        self.parts.append(
            f'<path d="M{sx:.1f},{sy:.1f} Q{mx:.1f},{my:.1f} {ex:.1f},{ey:.1f}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{dash}{opacity}{marker}/>'
        )
        if label:
            lx, ly = (sx + 2 * mx + ex) / 4, (sy + 2 * my + ey) / 4
            # label on the outer side of the curve: below a curve that bends down
            ly = ly + 13 if my > (sy + ey) / 2 + 1 else ly - 4
            if label_at:
                lx, ly = label_at
            self.parts.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-family="{MONO}" font-size="9" '
                f'font-weight="700" fill="{color}">{label}</text>'
            )

    def box(self, x, y, w, h, label, color=MUTED, below=False):
        ly = y + h + 11 if below else y - 5
        self.parts.insert(0, (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="none" stroke="{color}" '
            f'stroke-opacity="0.6" stroke-dasharray="4 4"/>'
            f'<text x="{x + 8}" y="{ly}" font-family="{MONO}" font-size="9" fill="{color}">{label}</text>'
        ))

    def ellipse(self, cx, cy, rx, ry):
        """Dashed area of a team (drawn behind everything)."""
        self.parts.insert(0, (
            f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{MINT}" fill-opacity="0.05" '
            f'stroke="{MINT}" stroke-opacity="0.45" stroke-dasharray="4 4"/>'
        ))

    def boundary(self, x):
        """Vertical line: everything to the right runs outside this app."""
        self.parts.insert(0, (
            f'<line x1="{x}" y1="58" x2="{x}" y2="{H - 34}" stroke="{SKY}" stroke-opacity="0.45" stroke-dasharray="3 5"/>'
            f'<text x="{x + 6}" y="70" font-family="{MONO}" font-size="9" fill="{SKY}">outside</text>'
            f'<text x="{x + 6}" y="81" font-family="{MONO}" font-size="9" fill="{SKY}">via A2A</text>'
        ))

    def note(self, text):
        self.parts.append(
            f'<text x="20" y="{H - 14}" font-family="{FONT}" font-size="10" fill="{MUTED}">{text}</text>'
        )

    def svg(self) -> str:
        markers = "".join(
            f'<marker id="m-{k}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            for k, c in (("flow", MINT), ("back", MUTED), ("a2a", SKY), ("loop", AMBER), ("faint", "#3B5246"), ("run", MUTED))
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="{self.title}: {self.subtitle}">'
            f"<defs>{markers}</defs>"
            f'<rect width="{W}" height="{H}" rx="18" fill="{BG}"/>'
            f'<text x="20" y="30" font-family="{FONT}" font-size="15" font-weight="700" fill="{INK}">{self.title}</text>'
            f'<text x="20" y="47" font-family="{MONO}" font-size="9.5" fill="{MINT}">{self.subtitle}</text>'
            + "".join(self.parts) + "</svg>\n"
        )


def ring(cx, cy, rx, n, start=-90, ry=None):
    import math
    ry = ry or rx
    return [(cx + rx * math.cos(math.radians(start + i * 360 / n)), cy + ry * math.sin(math.radians(start + i * 360 / n))) for i in range(n)]


def report_writer():
    d = Diagram("Report Writer", "SequentialAgent → ParallelAgent → LoopAgent → PDF")
    d.box(46, 74, 94, 154, "ParallelAgent", below=True)
    d.box(160, 100, 152, 96, "LoopAgent · max. 3")
    d.node("you", 22, 150, "you", kind="start")
    d.node("web", 93, 124, "web research", sub="Google Search", above=True)
    d.node("course", 93, 180, "course research", sub="OKF + RAG")
    d.node("writer", 196, 148, "writer")
    d.node("critic", 276, 148, "critic", sub="exit_loop")
    d.node("pdf", 382, 148, "publisher", kind="function", sub="→ PDF")
    d.edge("you", "web"); d.edge("you", "course")
    d.edge("web", "writer"); d.edge("course", "writer")
    d.edge("writer", "critic", bend=-14)
    d.edge("critic", "writer", style="loop", bend=-14, label="revise")
    d.edge("critic", "pdf", label="approved")
    d.note("Always the same steps, fixed in code. Results pass through session state.")
    return d


def report_graph():
    d = Diagram("Report Graph", "Workflow · FunctionNode ƒ · JoinNode ◇ · Event(route=…)")
    y1, y2 = 120, 210
    d.node("you", 22, y1, "you", kind="start", above=True)
    d.node("prep", 64, y1, "prepare", kind="function", r=11, above=True)
    d.node("web", 112, y1 - 26, "web", r=11, above=True)
    d.node("course", 112, y1 + 26, "course", r=11)
    d.node("join", 160, y1, "join", kind="join", r=10, above=True)
    d.node("collect", 210, y1, "collect", kind="function", r=11, above=True)
    d.node("writer", 262, y1, "writer", r=12, above=True)
    d.node("keep", 316, y1, "keep draft", kind="function", r=11, above=True)
    d.node("critic", 376, y1, "critic", r=12, sub="schema", above=True)
    d.node("gate", 300, y2, "review gate", kind="function", r=12)
    d.node("pdf", 180, y2, "publish PDF", kind="function", r=12)
    d.edge("you", "prep")
    d.edge("prep", "web"); d.edge("prep", "course")
    d.edge("web", "join"); d.edge("course", "join")
    d.edge("join", "collect"); d.edge("collect", "writer"); d.edge("writer", "keep"); d.edge("keep", "critic")
    d.edge("critic", "gate", bend=-16)
    d.edge("gate", "writer", style="loop", bend=-14, label="revise", label_at=(256, 172))
    d.edge("gate", "pdf", label="approved")
    d.note("Nodes and edges are fixed in advance; the gate's route picks one of them.")
    return d


def summary_evaluate():
    d = Diagram("Summarize + Evaluate", "SequentialAgent · RemoteA2aAgent · own A2A service")
    d.boundary(286)
    d.node("you", 26, 150, "you", kind="start", above=True)
    d.node("sum", 104, 150, "summarizer", sub="files · web", above=True)
    d.node("eval", 210, 150, "evaluator", sub="ask_summary_critic", above=True)
    d.node("critic", 356, 150, "Summary Critic", kind="external", r=17, sub="own service", above=True)
    d.edge("you", "sum")
    d.edge("sum", "eval")
    d.edge("eval", "critic", style="a2a", bend=-24)
    d.edge("critic", "eval", style="back", bend=-24, label="grade + feedback")
    d.note("The critic runs as a separate service; the app only knows its agent card.")
    return d


def _fan(d, lead_key, names, x, y0, dy, style, ext=None):
    """Members in a column to the right of the lead, labels on their right."""
    for i, (key, label, sub) in enumerate(names):
        y = y0 + i * dy
        kind = {"spec": "specialist", "karp": "external"}.get(key, "agent")
        d.node(key, x, y, label, kind=kind, r=9, sub=sub, side=True)
        if key == "spec":
            d.edge(lead_key, key, style="loop")
        elif key == "karp":
            d.edge(lead_key, key, style="a2a")
        elif style == "transfer":
            d.edge(lead_key, key, both=True)
        else:
            d.edge(lead_key, key, style="tool")


def study_team():
    d = Diagram("Study Team", "LlmAgent coordinator · sub_agents · transfer_to_agent")
    d.boundary(344)
    d.node("you", 24, 154, "you", kind="start", above=True)
    d.node("lead", 112, 154, "coordinator", kind="lead", r=17, sub="picks a member")
    members = [("researcher", "researcher", None), ("course", "course expert", None), ("tutor", "tutor", None),
               ("summarizer", "summarizer", None), ("fact", "fact checker", None),
               ("report", "report writer", "a whole workflow")]
    _fan(d, "lead", members, 222, 78, 30, "transfer")
    fx, fy, _ = d.pos["fact"]
    d.pos["fact_label_end"] = (fx + 82, fy - 3, 0)
    d.node("karp", 380, fy - 3, "KARP", kind="external", r=12, sub="other company")
    d.edge("fact_label_end", "karp", style="a2a")
    d.edge("you", "lead")
    d.note("Control moves to one member (transfer) and back when it is done.")
    return d


def deep_research():
    d = Diagram("Deep Research", "dynamic workflow · @node · ctx.run_node · asyncio.gather")
    d.node("you", 30, 102, "you", kind="start")
    d.node("orch", 200, 102, "orchestrator", kind="function", r=14, sub="Python decides what runs next", above=True)
    y = 156
    d.box(112, y - 22, 134, 56, "parallel", below=True)
    d.node("plan", 50, y, "planner", r=12)
    for i, x in enumerate((140, 152, 164)):
        d.node(f"w{i}", x, y, "web ×N" if i == 1 else "", r=12)
    d.node("course", 218, y, "course", r=12)
    d.node("gap", 302, y, "gap check", r=12)
    d.node("syn", 378, y, "synthesizer", r=12)
    d.edge("you", "orch")
    for k in ("plan", "w1", "course", "gap", "syn"):
        d.edge("orch", k, style="run")
    d.edge("plan", "w0"); d.edge("course", "gap"); d.edge("gap", "syn")
    d.pos["gap_below"] = (302, y + 30, 0)   # start the loop under the "gap check" label
    d.edge("gap_below", "w2", style="loop", bend=-70, label="follow-up questions · max. 2×", label_at=(233, 226))
    d.note("The orchestrator runs each step (ctx.run_node) and gets its result back.")
    return d


def orchestrator():
    d = Diagram("Orchestrator", "AgentTool workers · record_plan · spawn_specialist · A2A")
    d.node("you", 24, 154, "you", kind="start", above=True)
    d.node("lead", 112, 154, "orchestrator", kind="lead", r=17, sub="plans · record_plan")
    workers = [("researcher", "researcher", None), ("course", "course expert", None), ("summarizer", "summarizer", None),
               ("writer", "writer", None), ("critic", "critic", None), ("pipeline", "report pipeline", None),
               ("spec", "new specialist (created at runtime)", None),
               ("karp", "KARP · other company, via A2A", None)]
    _fan(d, "lead", workers, 222, 68, 22, "tool")
    d.edge("you", "lead")
    d.note("Workers are tools: each gets a task, its result returns to the orchestrator.")
    return d


def peer_team():
    import math
    d = Diagram("Peer Team", "peers · transfer between siblings · shared board in state")
    d.boundary(356)
    cx, cy = 182, 160
    d.ellipse(cx, cy, 124, 78)
    d.node("board", cx, cy, "", kind="board")
    peers = [(-90, "researcher", "above"), (-30, "course expert", True), (30, "fact checker", "below"),
             (90, "writer", "below"), (150, "critic", "left"), (210, "summarizer", "left")]
    for i, (a, label, pos) in enumerate(peers):
        x = cx + 90 * math.cos(math.radians(a)); y = cy + 54 * math.sin(math.radians(a))
        d.node(f"p{i}", round(x), round(y), label, r=10, above=pos == "above",
               side="left" if pos == "left" else pos is True)
    for i in range(6):          # every peer can hand over to every other peer (both ways)
        for j in range(i + 1, 6):
            d.edge(f"p{i}", f"p{j}", style="mesh", bend=20 if j - i == 3 else 0)
    d.node("entry", 62, 96, "entry", kind="lead", r=10, sub="picks who starts", above=True)
    a = math.radians(225)
    d.pos["team"] = (cx + 124 * math.cos(a), cy + 78 * math.sin(a), -4)
    d.edge("entry", "team")
    d.node("karp", 380, 200, "KARP", kind="external", r=12, sub="other company")
    d.edge("p2", "karp", style="a2a")
    d.note("No boss: every line is a possible handoff, both ways. All share one board.")
    return d


if __name__ == "__main__":
    teams = {
        "report-writer": report_writer, "report-graph": report_graph, "summary-evaluate": summary_evaluate,
        "study-team": study_team, "deep-research": deep_research, "orchestrator": orchestrator, "peer-team": peer_team,
    }
    for name, build in teams.items():
        (OUT / f"{name}.svg").write_text(build().svg(), encoding="utf-8")
        print("wrote", f"docs/teams/{name}.svg")
