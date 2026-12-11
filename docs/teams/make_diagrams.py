"""Generate the team diagrams in docs/teams/*.svg (README).

    python docs/teams/make_diagrams.py

One small, consistent drawing per team: nodes, edges and what flows where.
Style follows the logo: dark tile, mint = control flow, dashed = result back,
blue = A2A (another service), amber = loops, routes and agents created at runtime.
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
        """kind: agent | lead | function | join | external | specialist | board"""
        self.pos[key] = (x, y, r)
        if kind == "lead":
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
        if label and side:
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
    def edge(self, a, b, style="flow", bend=0, label=None, both=False):
        """style: flow (mint) | back (dashed, result back) | a2a (blue dashed) | loop (amber) | faint
        | mesh (thin mint line without arrow: possible both ways)"""
        (x1, y1, r1), (x2, y2, r2) = self.pos[a], self.pos[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** 0.5 or 1
        sx, sy = x1 + dx / n * (r1 + 3), y1 + dy / n * (r1 + 3)
        ex, ey = x2 - dx / n * (r2 + 6), y2 - dy / n * (r2 + 6)
        mx, my = (sx + ex) / 2 - dy / n * bend, (sy + ey) / 2 + dx / n * bend
        color = {"flow": MINT, "back": MUTED, "a2a": SKY, "loop": AMBER, "faint": "#3B5246", "mesh": MINT}[style]
        dash = {"back": ' stroke-dasharray="5 4"', "a2a": ' stroke-dasharray="4 3"', "faint": ""}.get(style, "")
        width = 1.5 if style == "faint" else 1.2 if style == "mesh" else 2.2
        marker = "" if style == "mesh" else f' marker-end="url(#m-{style})"' + (f' marker-start="url(#m-{style})"' if both else "")
        opacity = ' stroke-opacity="0.38"' if style == "mesh" else ""
        self.parts.append(
            f'<path d="M{sx:.1f},{sy:.1f} Q{mx:.1f},{my:.1f} {ex:.1f},{ey:.1f}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round"{dash}{opacity}{marker}/>'
        )
        if label:
            lx, ly = (sx + 2 * mx + ex) / 4, (sy + 2 * my + ey) / 4
            # label on the outer side of the curve: below a curve that bends down
            ly = ly + 13 if my > (sy + ey) / 2 + 1 else ly - 4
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
            f'<text x="{x + 6}" y="70" font-family="{MONO}" font-size="9" fill="{SKY}">outside · A2A</text>'
        ))

    def note(self, text):
        self.parts.append(
            f'<text x="20" y="{H - 14}" font-family="{FONT}" font-size="10" fill="{MUTED}">{text}</text>'
        )

    def svg(self) -> str:
        markers = "".join(
            f'<marker id="m-{k}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            for k, c in (("flow", MINT), ("back", MUTED), ("a2a", SKY), ("loop", AMBER), ("faint", "#3B5246"))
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
    d.box(42, 80, 76, 146, "parallel")
    d.box(150, 104, 158, 92, "loop ×3")
    d.node("web", 80, 108, "web", sub="research")
    d.node("course", 80, 168, "course", sub="research")
    d.node("writer", 190, 142, "writer")
    d.node("critic", 270, 142, "critic", sub="exit_loop")
    d.node("pdf", 360, 142, "publisher", kind="function", sub="PDF")
    d.edge("web", "writer"); d.edge("course", "writer")
    d.edge("writer", "critic")
    d.edge("critic", "writer", style="loop", bend=-26, label="repeat")
    d.edge("critic", "pdf")
    d.note("The code fixes the order. Steps share results through session state.")
    return d


def report_graph():
    d = Diagram("Report Graph", "Workflow · FunctionNode · JoinNode · Event(route=…)")
    d.node("prep", 34, 150, "prepare", kind="function", r=12)
    d.node("web", 90, 108, "web", r=12)
    d.node("course", 90, 192, "course", r=12)
    d.node("join", 144, 150, "join", kind="join", r=11)
    d.node("writer", 198, 150, "writer", r=12)
    d.node("critic", 252, 150, "critic", r=12, sub="schema")
    d.node("gate", 310, 150, "gate", kind="function", r=12)
    d.node("pdf", 384, 150, "pdf", kind="function", r=12)
    d.edge("prep", "web"); d.edge("prep", "course")
    d.edge("web", "join"); d.edge("course", "join")
    d.edge("join", "writer"); d.edge("writer", "critic"); d.edge("critic", "gate")
    d.edge("gate", "pdf", bend=-14, label="approved")
    d.edge("gate", "writer", style="loop", bend=62, label="revise")
    d.note("Explicit nodes and edges. The gate's route picks the next node – or loops back.")
    return d


def summary_evaluate():
    d = Diagram("Summarize + Evaluate", "SequentialAgent · RemoteA2aAgent · own A2A service")
    d.boundary(290)
    d.node("sum", 80, 140, "summarizer")
    d.node("eval", 195, 140, "evaluator", sub="ask_summary_critic")
    d.node("critic", 355, 140, "Summary Critic", kind="external", r=17, sub="agent card")
    d.edge("sum", "eval")
    d.edge("eval", "critic", style="a2a", bend=-18, label="summary + source")
    d.edge("critic", "eval", style="back", bend=-18, label="evaluation")
    d.note("The critic is a separate service. The app only knows its agent card.")
    return d


def study_team():
    d = Diagram("Study Team", "LlmAgent coordinator · sub_agents · transfer_to_agent")
    d.node("lead", 210, 152, "coordinator", kind="lead", r=18)
    names = ["researcher", "course expert", "tutor", "fact checker", "summarizer", "report writer"]
    for i, (x, y) in enumerate(ring(210, 150, 128, 6, start=-60, ry=58)):
        d.node(f"m{i}", x, y, names[i], r=12, above=y < 140)
        d.edge("lead", f"m{i}", style="flow" if i in (0, 3) else "faint", both=i in (0, 3))
    d.note("The model picks who answers. Members only hand back to the coordinator.")
    return d


def deep_research():
    d = Diagram("Deep Research", "dynamic workflow · @node · ctx.run_node · asyncio.gather")
    d.node("orch", 210, 104, "orchestrator", kind="function", r=15, sub="Python decides", above=True)
    d.node("plan", 46, 190, "planner", r=13)
    for i, x in enumerate((116, 131, 146)):
        d.node(f"r{i}", x, 190, "web ×N" if i == 1 else "", r=13)
    d.node("course", 196, 190, "course docs", r=13)
    d.box(96, 170, 132, 54, "⇉ parallel", below=True)
    d.node("gap", 285, 190, "gap check", r=13, sub="↺ may add a round")
    d.node("syn", 372, 190, "synthesizer", r=13)
    for k in ("plan", "r1", "course", "gap", "syn"):
        d.edge("orch", k, bend=8)
        d.edge(k, "orch", style="back", bend=8)
    d.note("Web researchers and the course documents in parallel. Fan-out decided at runtime.")
    return d


def orchestrator():
    d = Diagram("Orchestrator", "AgentTool workers · record_plan · spawn_specialist · A2A")
    d.boundary(338)
    d.node("lead", 168, 150, "orchestrator", kind="lead", r=18, sub="plans", above=True)
    names = ["researcher", "course expert", "summarizer", "writer", "critic", "pipeline"]
    pts = ring(168, 148, 118, 6, start=-60, ry=58)
    for i, (x, y) in enumerate(pts):
        d.node(f"w{i}", x, y, names[i], r=12, above=y < 140)
        if i in (2, 4):
            d.edge("lead", f"w{i}", bend=8)
            d.edge(f"w{i}", "lead", style="back", bend=8)
        else:
            d.edge("lead", f"w{i}", style="faint")
    d.node("spec", 300, 202, "new specialist", kind="specialist", r=11)
    d.node("karp", 384, 150, "KARP", kind="external", r=14)
    d.edge("lead", "spec", style="loop")
    d.edge("lead", "karp", style="a2a", bend=-28)
    d.note("Workers are tools – their results come back. Plus a specialist created at runtime.")
    return d


def peer_team():
    import math
    d = Diagram("Peer Team", "peers · transfer between siblings · shared board in state")
    cx, cy = 256, 152
    d.ellipse(cx, cy, 146, 86)
    d.node("board", cx, cy, "", kind="board")
    names = ["researcher", "course expert", "summarizer", "writer", "critic", "fact checker"]
    pts = ring(cx, cy, 112, 6, start=-60, ry=58)
    for i, (x, y) in enumerate(pts):
        d.node(f"p{i}", round(x), round(y), names[i], r=11, above=y < cy - 10)
    for i in range(6):          # every peer can hand over to every other peer (both ways)
        for j in range(i + 1, 6):
            through_middle = j - i == 3
            d.edge(f"p{i}", f"p{j}", style="mesh", bend=26 if through_middle else 0)
    d.node("entry", 60, 96, "entry", kind="lead", r=11, sub="picks who starts")
    a = math.radians(205)
    d.pos["team"] = (cx + 146 * math.cos(a), cy + 86 * math.sin(a), -4)
    d.edge("entry", "team", style="back")
    d.note("No boss: any peer hands over to any other and all share one board.")
    return d


if __name__ == "__main__":
    teams = {
        "report-writer": report_writer, "report-graph": report_graph, "summary-evaluate": summary_evaluate,
        "study-team": study_team, "deep-research": deep_research, "orchestrator": orchestrator, "peer-team": peer_team,
    }
    for name, build in teams.items():
        (OUT / f"{name}.svg").write_text(build().svg(), encoding="utf-8")
        print("wrote", f"docs/teams/{name}.svg")
