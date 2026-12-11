/**
 * Chat application – client-side logic.
 *
 * Manages WebSocket communication, agent selection sidebar,
 * and the chat message stream.
 */

// ── DOM references ──────────────────────────────────────────
const chatContainer = document.getElementById("chat-container");
const userInput     = document.getElementById("user-input");
const sendBtn       = document.getElementById("send-btn");
const typingEl      = document.getElementById("typing");
const statusDot     = document.getElementById("status-dot");
const statusText    = document.getElementById("status-text");
const agentListEl   = document.getElementById("agent-list");   // Agents tab
const teamListEl    = document.getElementById("team-list");    // Teams tab
const sidebar       = document.getElementById("sidebar");
const overlay       = document.getElementById("sidebar-overlay");
const fileInput     = document.getElementById("file-input");
const filePreviewBar = document.getElementById("file-preview-bar");
const uploadBtn      = document.getElementById("upload-btn");
const sessionIdEl    = document.getElementById("session-id");
const newSessionBtn  = document.getElementById("new-session-btn");
const artifactsTabBtn = document.getElementById("artifacts-tab-btn");
const memoryTabBtn    = document.getElementById("memory-tab-btn");
const panelAgents     = document.getElementById("panel-agents");
const panelArtifacts  = document.getElementById("panel-artifacts");
const panelMemory     = document.getElementById("panel-memory");
const panelRag        = document.getElementById("panel-rag");
const ragTabBtn       = document.getElementById("rag-tab-btn");
const artifactListEl  = document.getElementById("artifact-list");
const memoryListEl    = document.getElementById("memory-list");
const ragFileListEl   = document.getElementById("rag-file-list");
const ragGcsInput     = document.getElementById("rag-gcs-input");
const teamTabBtn      = document.getElementById("team-tab-btn");
const panelTeam       = document.getElementById("panel-team");

// ── State ───────────────────────────────────────────────────
let ws = null;
let currentAgentBubble = null;
let selectedAgentId = null;
let agents = [];
let pendingFiles = [];  // { name, size, base64, mime }
let reconnectAttempts = 0;
let currentSessionId = null;
let defaultAgentId = null;
let isRunning = false;   // a request is streaming – tabs cannot be switched meanwhile
let teamDefaults = {};   // team control defaults from the server
let teamSettings = {};   // current team controls (saved in localStorage)
const TEAM_SETTINGS_KEY = "teamSettings";

// Icons for team members that are not registered agents (e.g. "researcher", "report_critic").
const MEMBER_ICONS = [
  ["summary_critic", "\uD83E\uDDEA"], ["karp", "\uD83C\uDF10"], ["fact_checker", "\uD83C\uDF10"], ["specialist_", "\u2728"], ["publisher", "\uD83D\uDCC4"], ["report_writer", "\uD83D\uDCC4"],
  ["report_pipeline", "\uD83D\uDCC4"], ["critic", "\uD83E\uDDD0"],
  ["writer", "\u270D\uFE0F"], ["course", "\uD83D\uDCDA"], ["research", "\uD83D\uDD0E"],
  ["summarizer", "\uD83D\uDCDD"], ["tutor", "\uD83E\uDDD1\u200D\uD83C\uDFEB"],
  ["study_team", "\uD83C\uDF93"], ["orchestrator", "\uD83E\uDDE0"], ["peer_team", "\uD83E\uDD1D"],
];
const MAX_RECONNECT_ATTEMPTS = 10;
const BASE_RECONNECT_DELAY = 1000;  // ms

// ── Sidebar toggle (mobile) ─────────────────────────────────

function toggleSidebar() {
  sidebar.classList.toggle("open");
  overlay.classList.toggle("visible");
}

// ── Agent list ──────────────────────────────────────────────

async function loadAgents() {
  try {
    const resp = await fetch("/api/v1/agents");
    const data = await resp.json();
    agents = data.agents || [];
    loadTeamSettings(data.team_defaults || {});
    defaultAgentId = data.default || (agents.length ? agents[0].id : null);
    renderAgentList();
  } catch (e) {
    console.error("Failed to load agents:", e);
  }
}

function renderAgentList() {
  agentListEl.innerHTML = "";
  teamListEl.innerHTML = "";
  var singles = agents.filter(function (a) { return !a.level && !a.external; });
  var external = agents.filter(function (a) { return a.external; });
  var teams = agents.filter(function (a) { return a.level; })
    .sort(function (a, b) { return a.level - b.level; });
  renderAgentSection(agentListEl, "Assistants", "One agent, one job", singles);
  renderAgentSection(agentListEl, "External agents \u00B7 A2A", "Run by other organisations", external);
  renderAgentSection(teamListEl, "Agent teams", "Levels 1\u20135: who decides what happens next?", teams);
}

function renderAgentSection(listEl, title, subtitle, list) {
  if (!list.length) return;
  var header = document.createElement("li");
  header.className = "agent-section";
  header.innerHTML =
    '<span class="agent-section-title">' + escapeHtml(title) + "</span>" +
    '<span class="agent-section-sub">' + escapeHtml(subtitle) + "</span>";
  listEl.appendChild(header);

  list.forEach(function (agent) {
    // Team descriptions start with "Level 2 · ..." – show that as a chip instead.
    var match = /^Level ([\d+]+) · (.*)$/.exec(agent.description);
    var levelChip = agent.level
      ? '<span class="level-chip">L' + escapeHtml(match ? match[1] : String(agent.level)) + "</span>"
      : agent.external ? '<span class="level-chip chip-a2a">A2A</span>' : "";
    var label = (agent.level || agent.external) ? agent.label : agent.label + " Agent";
    var li = document.createElement("li");
    li.dataset.agentId = agent.id;
    li.innerHTML =
      '<span class="agent-icon">' + agent.icon + "</span>" +
      '<div class="agent-info">' +
        '<div class="agent-label">' + escapeHtml(label) + levelChip + "</div>" +
        '<div class="agent-desc">' + escapeHtml(match ? match[2] : agent.description) + "</div>" +
      "</div>" +
      '<div class="agent-actions">' +
        '<button class="agent-new" title="New conversation with ' + escapeHtml(label) + '">+</button>' +
        '<button class="agent-sessions" title="Open conversations" hidden></button>' +
      "</div>" +
      '<div class="agent-dropdown" hidden></div>';
    li.onclick = function () { selectAgent(agent.id); };
    li.querySelector(".agent-new").onclick = function (e) {
      e.stopPropagation();
      sidebar.classList.remove("open");
      overlay.classList.remove("visible");
      openTab(agent.id, null);
    };
    li.querySelector(".agent-sessions").onclick = function (e) {
      e.stopPropagation();
      openDropdownAgent = openDropdownAgent === agent.id ? null : agent.id;
      updateAgentSessions();
    };
    li.querySelector(".agent-dropdown").onclick = function (e) { e.stopPropagation(); };
    listEl.appendChild(li);
  });
  updateAgentSessions();
}

// ── Per agent: its open conversations (tabs) in a dropdown ──────────────
var openDropdownAgent = null;  // agent whose dropdown is open
// A click anywhere else closes it (clicks inside the dropdown / on its button stop propagation).
document.addEventListener("click", function () {
  if (openDropdownAgent) { openDropdownAgent = null; updateAgentSessions(); }
});

function ago(ts) {
  if (!ts) return "";
  var s = Math.max(0, Math.round((Date.now() - ts) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  if (s < 86400) return Math.round(s / 3600) + " h ago";
  return new Date(ts).toLocaleDateString([], { day: "numeric", month: "short" });
}

/** Counter + dropdown on every agent / team in the sidebar, from the open tabs. */
function updateAgentSessions() {
  document.querySelectorAll(".agent-list li[data-agent-id]").forEach(function (li) {
    var agentId = li.dataset.agentId;
    var tabs = (typeof tabState !== "undefined" ? tabState.tabs : []).filter(function (t) { return t.agent_id === agentId; })
      .sort(function (a, b) { return (b.used || 0) - (a.used || 0); });
    var btn = li.querySelector(".agent-sessions"), dd = li.querySelector(".agent-dropdown");
    var open = openDropdownAgent === agentId && tabs.length > 0;
    btn.hidden = !tabs.length;
    btn.textContent = tabs.length + (open ? " \u25B4" : " \u25BE");
    btn.title = tabs.length + (tabs.length === 1 ? " open conversation" : " open conversations") + " \u2013 click to switch";
    btn.classList.toggle("open", open);
    li.classList.toggle("dropdown-open", open);
    dd.hidden = !open;
    if (!open) { dd.innerHTML = ""; return; }
    dd.innerHTML = "";
    tabs.forEach(function (tab) {
      var row = document.createElement("div");
      row.className = "agent-dd-item" + (tab.session_id === tabState.active ? " active" : "");
      row.title = tab.title || "New conversation";
      row.innerHTML =
        '<span class="agent-dd-title">' + escapeHtml(tab.title || "New conversation") + "</span>" +
        '<span class="agent-dd-time">' + (tab.session_id === tabState.active ? "open now" : ago(tab.used)) + "</span>" +
        '<button class="agent-dd-close" title="Close (the conversation is kept, see \uD83D\uDD52)">&times;</button>';
      row.onclick = function () {
        openDropdownAgent = null;
        sidebar.classList.remove("open");
        overlay.classList.remove("visible");
        if (tab.session_id !== tabState.active) openTab(tab.agent_id, tab.session_id);
      };
      row.querySelector(".agent-dd-close").onclick = function (e) {
        e.stopPropagation();
        closeTab(tab.session_id);
      };
      dd.appendChild(row);
    });
    var add = document.createElement("div");
    add.className = "agent-dd-item agent-dd-new";
    add.textContent = "+ New conversation";
    add.onclick = function () { openDropdownAgent = null; openTab(agentId, null); };
    dd.appendChild(add);
  });
}

function highlightAgent(agentId) {
  selectedAgentId = agentId;
  document.querySelectorAll(".agent-list li").forEach(function (li) {
    li.classList.toggle("active", li.dataset.agentId === agentId);
  });
  var agentMeta = agents.find(function (a) { return a.id === agentId; });

  // Show file upload only for agents that declare has_upload
  var canUpload = !!(agentMeta && agentMeta.has_upload);
  uploadBtn.style.display = canUpload ? "" : "none";
  userInput.placeholder = canUpload
    ? "Paste text or upload documents to summarize..."
    : "Type your message...";
  if (!canUpload) clearPendingFiles();

  // Artifacts and Team are always available (they may just be empty for this agent).
  artifactsTabBtn.style.display = "";

  // Memory: one shared memory of the user – available for every agent.
  memoryTabBtn.style.display = "";

  // RAG Documents: one shared corpus – available for every agent.
  ragTabBtn.style.display = "";

  // Show / hide Team controls tab and its sections based on agent capabilities
  // Settings: every control is shown; the ones the selected agent uses are highlighted.
  var controls = (agentMeta && agentMeta.team_controls) || [];
  teamTabBtn.style.display = "";
  document.getElementById("team-none").hidden = controls.length > 0;
  document.querySelectorAll(".team-section").forEach(function (sec) {
    var forAll = sec.dataset.control === "curator";  // the knowledge curator runs for every agent
    var applies = forAll || controls.indexOf(sec.dataset.control) >= 0;
    sec.classList.toggle("applies", applies);
    sec.classList.toggle("inactive", !applies);
    var users = agents.filter(function (a) { return (a.team_controls || []).indexOf(sec.dataset.control) >= 0; })
      .map(function (a) { return a.icon + " " + a.label; });
    var usedBy = sec.querySelector(".team-usedby");
    if (!usedBy) {
      usedBy = document.createElement("p");
      usedBy.className = "team-usedby";
      sec.insertBefore(usedBy, sec.children[1] || null);
    }
    usedBy.textContent = forAll ? "\u2714 Used by all agents and teams"
      : (applies ? "\u2714 Used by this agent \u00B7 " : "Used by: ") + users.join(", ");
  });
  // Selected agent's settings first.
  var controlsBox = document.querySelector(".team-controls");
  var resetBtn = controlsBox.querySelector(".team-reset");
  Array.from(controlsBox.querySelectorAll(".team-section"))
    .sort(function (a, b) { return (b.classList.contains("applies") ? 1 : 0) - (a.classList.contains("applies") ? 1 : 0); })
    .forEach(function (sec) { controlsBox.insertBefore(sec, resetBtn); });

  // Update current-agent badges in Artifacts / Memory / RAG panels
  var badgeHtml = agentMeta
    ? '<span class="badge-icon">' + agentMeta.icon + '</span>' +
      '<span class="badge-label">' + escapeHtml(agentMeta.label) + ' Agent</span>'
    : '';
  document.getElementById('artifact-agent-badge').innerHTML = badgeHtml;
  document.getElementById('memory-agent-badge').innerHTML   = badgeHtml;
  document.getElementById('rag-agent-badge').innerHTML      = badgeHtml;
  document.getElementById('team-agent-badge').innerHTML     = badgeHtml;

  setupTeamPanel(agentMeta);

  // If current panel's tab is now hidden, fall back to agents
  var activeTab = document.querySelector(".sidebar-nav-btn.active");
  if (activeTab && activeTab.style.display === "none") {
    switchSidebarTab("agents");
  }
}

// ── Sidebar tab switching ───────────────────────────────────

function switchSidebarTab(tab) {
  var btns = document.querySelectorAll(".sidebar-nav-btn");
  btns.forEach(function (b) { b.classList.toggle("active", b.dataset.tab === tab); });

  panelAgents.style.display    = (tab === "agents")    ? "" : "none";
  document.getElementById("panel-teams").style.display = (tab === "teams") ? "" : "none";
  panelArtifacts.style.display = (tab === "artifacts") ? "" : "none";
  panelMemory.style.display    = (tab === "memory")    ? "" : "none";
  panelRag.style.display       = (tab === "rag")       ? "" : "none";
  document.getElementById("panel-okf").style.display = (tab === "okf") ? "" : "none";
  panelTeam.style.display      = (tab === "team")      ? "" : "none";

  if (tab === "artifacts") loadArtifacts();
  if (tab === "memory")    loadMemories();
  if (tab === "rag")       loadRagFiles();
  if (tab === "okf")       loadOkf();
}

// ── Knowledge base (OKF) ────────────────────────────────────
// The bundle in app/knowledge/okf: concepts grouped by directory, a search, and a
// detail view with the rendered text, sources, trust level, links and backlinks.

var okfData = null;
/** What a concept type means (from GET /api/v1/okf → "types"), shown as a tooltip. */
function okfTypeMeaning(type) {
  var meaning = okfData && okfData.types ? okfData.types[type] : "";
  return meaning ? type + ": " + meaning : "";
}
var okfReviewOnly = false;  // filter: only concepts that agents added or changed and you haven't checked
var OKF_DIR_LABELS = { learned: "Learned (added by agents)", concepts: "Concepts", workflows: "Workflow patterns", course: "Course", project: "This project", "": "Top level" };
var OKF_TRUST = {
  "unverified": ["\u26AA", "unverified – nobody has confirmed it yet"],
  "machine-confirmed": ["\uD83D\uDD35", "machine-confirmed"],
  "human-reviewed": ["\uD83D\uDFE2", "human-reviewed"],
};

/** keepView: refresh the data but stay in the concept the user is reading (background updates). */
async function loadOkf(keepView) {
  if (!okfData) {
    try {
      okfData = await (await fetch("/api/v1/okf")).json();
    } catch (e) {
      document.getElementById("okf-list").innerHTML = '<p class="okf-empty">Could not load the knowledge base.</p>';
      return;
    }
  }
  var head = document.getElementById("okf-head");
  head.innerHTML = '<div class="okf-title">' + escapeHtml(okfData.title) + "</div>" +
    '<div class="okf-sub">' + okfData.concepts.length + " concepts \u00B7 OKF " + escapeHtml(okfData.okf_version || "?") +
    " \u00B7 " + okfData.concepts.reduce(function (n, c) { return n + c.links.length; }, 0) + " links</div>" +
    '<div class="okf-desc">' + escapeHtml(okfData.description) + "</div>";
  var toReview = okfData.concepts.filter(okfNeedsReview).length;
  var learned = okfData.concepts.filter(function (c) { return c.origin !== "seed"; }).length;
  var cur = okfData.curator || {};
  var mode = teamSettings.team_okf_curator || cur.default_mode || "off";
  var curLine = document.createElement("div");
  curLine.className = "okf-curator-line";
  curLine.innerHTML = "\uD83E\uDD16 Knowledge curator: <b>" + escapeHtml({ off: "Off", suggest: "Suggest", auto: "Auto" }[mode] || mode) + "</b>" +
    " \u00B7 " + (cur.today || 0) + "/" + (cur.max_per_day || "?") + " today" +
    ' \u00B7 <a href="#" id="curator-settings-link">change</a>';
  head.appendChild(curLine);
  curLine.querySelector("#curator-settings-link").onclick = function (e) { e.preventDefault(); switchSidebarTab("team"); };
  var bar = document.createElement("div");
  bar.className = "okf-growth";
  bar.innerHTML = '<span title="Stored in ' + escapeHtml(okfData.learned_store || "") + '">\uD83C\uDF31 ' + learned + " added or changed by agents" +
    ((okfData.proposals || []).length ? " \u00B7 \uD83D\uDCA1 " + okfData.proposals.length + " suggested" : "") + "</span>" +
    '<button class="okf-review-btn' + (okfReviewOnly ? " active" : "") + '"' + (toReview || okfReviewOnly ? "" : " disabled") + ">" +
    (okfReviewOnly ? "Show all" : "\u26AA To review (" + toReview + ")") + "</button>";
  bar.querySelector("button").onclick = function () { okfReviewOnly = !okfReviewOnly; loadOkf(); };
  head.appendChild(bar);
  refreshOkfBadge();
  if (keepView && !document.getElementById("okf-detail").hidden) return;
  renderOkfList(document.getElementById("okf-search").value);
}

// ── Knowledge curator: notifications, badge, suggestions ────────────

var CURATOR_MODE_HELP = {
  off: "Off – nothing is checked or added.",
  suggest: "Suggest – proposals wait in 📖 Knowledge (💡 Suggestions) until you accept or reject them. Agents don't see them before.",
  auto: "Auto – lasting knowledge is added right away, marked as unverified (⚪) until you check it.",
};

function updateCuratorHelp() {
  var el = document.getElementById("curator-mode-help");
  if (el) el.textContent = CURATOR_MODE_HELP[teamSettings.team_okf_curator] || "";
}

/** A notice from the knowledge curator (pushed by the server after a request). */
function onCuratorNotice(d) {
  var what = d.action === "suggested"
    ? (d.update ? "suggests an update of" : "suggests a new concept:")
    : (d.action === "updated" ? "updated" : "added");
  var text = "\uD83E\uDD16 Knowledge curator " + what + " **" + d.title + "**" +
    (d.action === "suggested" ? "" : " in the knowledge base (unverified)") +
    " \u2013 from the " + (d.from || "answer") + " of " + (d.agent || "an agent") + ".";
  if (typeof tabState !== "undefined" && tabState.active === d.session_id) {
    var el = document.createElement("div");
    el.className = "message activity curator-note";
    el.innerHTML = renderMarkdown(text) + '<button class="curator-open">' +
      (d.action === "suggested" ? "\uD83D\uDCA1 Review the suggestion" : "\uD83D\uDCD6 Open and check it") + "</button>";
    el.querySelector(".curator-open").onclick = function () { openFromCurator(d); };
    chatContainer.appendChild(el);
    chatContainer.scrollTop = chatContainer.scrollHeight;
  }
  showCuratorToast(d, text);
  okfData = null;
  if (document.getElementById("panel-okf").style.display !== "none") loadOkf(true);
  else refreshOkfBadge();
}

function showCuratorToast(d, text) {
  var wrap = document.getElementById("toast-wrap");
  if (!wrap) {
    wrap = document.createElement("div");
    wrap.id = "toast-wrap";
    document.body.appendChild(wrap);
  }
  var t = document.createElement("div");
  t.className = "toast";
  t.innerHTML = '<div class="toast-title">\uD83D\uDCD6 Knowledge base</div><div>' + renderMarkdown(text) + "</div>" +
    '<div class="toast-actions"><button class="toast-open">' + (d.action === "suggested" ? "Review" : "Open") +
    '</button><button class="toast-close" title="Close">\u2715</button></div>';
  t.querySelector(".toast-open").onclick = function () { openFromCurator(d); t.remove(); };
  t.querySelector(".toast-close").onclick = function () { t.remove(); };
  wrap.appendChild(t);
  setTimeout(function () { t.classList.add("fade"); setTimeout(function () { t.remove(); }, 600); }, 12000);
}

async function openFromCurator(d) {
  if (window.innerWidth < 900 && !sidebar.classList.contains("open")) toggleSidebar();
  switchSidebarTab("okf");
  okfData = null;
  await loadOkf();
  if (d.action === "suggested") {
    document.getElementById("okf-search").value = "";
    renderOkfList("");
    var card = document.querySelector('.okf-proposal[data-id="' + d.id + '"]');
    if (card) { card.classList.add("open", "flash"); card.scrollIntoView({ block: "center" }); }
  } else {
    openOkfConcept(d.id);
  }
}

/** Badge on 📖: suggestions + concepts agents added or changed that you haven't checked. */
function okfPendingCount(data) {
  if (!data) return 0;
  return (data.proposals || []).length + data.concepts.filter(okfNeedsReview).length;
}

async function refreshOkfBadge() {
  try {
    if (!okfData) okfData = await (await fetch("/api/v1/okf")).json();
  } catch (e) { return; }
  var n = okfPendingCount(okfData), badge = document.getElementById("okf-badge");
  if (!badge) return;
  badge.hidden = !n;
  badge.textContent = n > 99 ? "99+" : String(n);
}

function renderOkfProposals(container) {
  var items = (okfData && okfData.proposals) || [];
  if (!items.length) return;
  var h = document.createElement("div");
  h.className = "okf-section okf-proposals-head";
  h.textContent = "\uD83D\uDCA1 Suggestions of the knowledge curator (" + items.length + ")";
  container.appendChild(h);
  items.forEach(function (p) {
    var card = document.createElement("div");
    card.className = "okf-proposal";
    card.dataset.id = p.id;
    var who = String(p.by || "").replace(/^curator:/, "");
    var sources = (p.sources || []).map(function (s) {
      var label = escapeHtml(s.title || s.resource);
      return "<li>" + (/^https?:/.test(s.resource || "") ? '<a href="' + escapeHtml(s.resource) + '" target="_blank" rel="noopener">' + label + "</a>" : label) + "</li>";
    }).join("");
    card.innerHTML =
      '<div class="okf-name">' + escapeHtml(p.title) + ' <span class="okf-type">' + (p.update ? "update" : "new") + "</span></div>" +
      '<div class="okf-row-desc">' + escapeHtml(p.description) + "</div>" +
      '<div class="okf-prop-meta">from the ' + escapeHtml(p.from || "answer") + " of " + escapeHtml(who) + " \u00B7 <code>" + escapeHtml(p.id) + "</code></div>" +
      '<div class="okf-prop-body markdown-body">' + renderMarkdown(okfFootnotes(p.body)) +
        (sources ? '<div class="okf-section">Sources</div><ul class="okf-sources">' + sources + "</ul>" : "") + "</div>" +
      '<div class="okf-review-actions">' +
        '<button class="okf-act" data-act="toggle">Preview</button>' +
        '<button class="okf-act ok" data-act="accept">\u2713 Accept</button>' +
        '<button class="okf-act" data-act="reject">\u2715 Reject</button></div>';
    card.querySelector('[data-act="toggle"]').onclick = function () {
      card.classList.toggle("open");
      this.textContent = card.classList.contains("open") ? "Hide" : "Preview";
    };
    card.querySelector('[data-act="accept"]').onclick = function () { okfProposalAction("accept", p.id, this); };
    card.querySelector('[data-act="reject"]').onclick = function () { okfProposalAction("reject", p.id, this); };
    if (card.classList.contains("open")) card.querySelector('[data-act="toggle"]').textContent = "Hide";
    container.appendChild(card);
  });
}

async function okfProposalAction(action, id, btn) {
  btn.disabled = true;
  var res;
  try {
    res = await (await fetch(action === "accept" ? "/api/v1/okf/proposals/accept?id=" + encodeURIComponent(id)
                                                  : "/api/v1/okf/proposals?id=" + encodeURIComponent(id),
                             { method: action === "accept" ? "POST" : "DELETE" })).json();
  } catch (e) { res = { status: "error", message: String(e) }; }
  if (res.status !== "ok") { alert(res.message || "Failed: " + res.status); btn.disabled = false; return; }
  okfData = null;
  await loadOkf();
  if (action === "accept") openOkfConcept(id);
}

/** Added or changed by an agent and not yet checked by you. */
function okfNeedsReview(c) {
  return c.origin !== "seed" && c.trust !== "human-reviewed";
}

var OKF_ORIGIN = {
  learned: ["\uD83C\uDD95", "added by an agent"],
  changed: ["\u270F\uFE0F", "changed by an agent (the original ships with the app)"],
};

function renderOkfList(query) {
  var list = document.getElementById("okf-list");
  document.getElementById("okf-detail").hidden = true;
  list.hidden = false;
  var q = (query || "").trim().toLowerCase();
  var concepts = okfData.concepts.filter(function (c) {
    if (okfReviewOnly && !okfNeedsReview(c)) return false;
    return !q || (c.title + " " + c.description + " " + c.tags.join(" ") + " " + c.id).toLowerCase().indexOf(q) >= 0;
  });
  list.innerHTML = "";
  if (!q) renderOkfProposals(list);
  if (!concepts.length) {
    list.insertAdjacentHTML("beforeend", '<p class="okf-empty">' + (okfData.concepts.length || q
      ? "No matching concept."
      : "The knowledge base is empty. It grows while you use the agents: the \uD83E\uDD16 knowledge curator suggests what is worth keeping.") + "</p>");
    return;
  }
  var order = Object.keys(OKF_DIR_LABELS);
  okfData.directories.slice().sort(function (a, b) {
    var ia = order.indexOf(a), ib = order.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
  }).forEach(function (dir) {
    var inDir = concepts.filter(function (c) { return c.directory === dir; });
    if (!inDir.length) return;
    var h = document.createElement("div");
    h.className = "okf-section";
    h.textContent = (OKF_DIR_LABELS[dir] || dir) + " (" + inDir.length + ")";
    list.appendChild(h);
    inDir.forEach(function (c) {
      var row = document.createElement("div");
      row.className = "okf-row";
      row.title = c.id;
      var origin = OKF_ORIGIN[c.origin];
      var badge = (origin ? ' <span class="okf-origin" title="' + origin[1] + '">' + origin[0] + "</span>" : "") +
        (okfNeedsReview(c) ? ' <span class="okf-origin" title="unverified – check it">\u26AA</span>' : "");
      row.innerHTML = '<div class="okf-name">' + escapeHtml(c.title) + ' <span class="okf-type" title="' + escapeHtml(okfTypeMeaning(c.type)) + '">' + escapeHtml(c.type) + "</span>" + badge + "</div>" +
        '<div class="okf-row-desc">' + escapeHtml(c.description) + "</div>";
      row.onclick = function () { openOkfConcept(c.id); };
      list.appendChild(row);
    });
  });
}

async function openOkfConcept(id) {
  var detail = document.getElementById("okf-detail");
  var c;
  try {
    c = await (await fetch("/api/v1/okf/concept?id=" + encodeURIComponent(id))).json();
  } catch (e) { return; }
  if (c.error) return;
  var trust = OKF_TRUST[c.trust] || ["", c.trust];
  var chips = function (items) {
    return items.map(function (x) {
      return '<button class="okf-chip" data-okf="' + escapeHtml(x.id) + '" title="' + escapeHtml(x.description) + '">' + escapeHtml(x.title) + "</button>";
    }).join("");
  };
  var sources = (c.sources || []).map(function (s) {
    var label = escapeHtml(s.title || s.resource);
    var link = /^https?:/.test(s.resource || "") ? '<a href="' + escapeHtml(s.resource) + '" target="_blank" rel="noopener">' + label + "</a>" : label + ' <code>' + escapeHtml(s.resource || "") + "</code>";
    return "<li>" + (s.id ? "<b>[" + escapeHtml(s.id) + "]</b> " : "") + link + "</li>";
  }).join("");
  detail.innerHTML =
    '<button class="okf-back" onclick="renderOkfList(document.getElementById(\'okf-search\').value)">\u2190 All concepts</button>' +
    '<div class="okf-d-title">' + escapeHtml(c.title) + "</div>" +
    '<div class="okf-d-meta"><span class="okf-type" title="' + escapeHtml(okfTypeMeaning(c.type)) + '">' + escapeHtml(c.type) + '</span> <code>' + escapeHtml(c.id) + "</code></div>" +
    '<div class="okf-d-meta" title="' + escapeHtml(trust[1]) + '">' + trust[0] + " " + escapeHtml(c.trust) +
      (c.status !== "stable" ? " \u00B7 " + escapeHtml(c.status) : "") +
      (c.freshness !== "fresh" ? " \u00B7 \u26A0 " + escapeHtml(c.freshness) : "") +
      (c.generated && c.generated.at ? " \u00B7 " + escapeHtml(String(c.generated.at).slice(0, 10)) : "") + "</div>" +
    okfReviewBox(c) +
    (c.tags.length ? '<div class="okf-tags">' + c.tags.map(function (t) { return "<span>#" + escapeHtml(t) + "</span>"; }).join("") + "</div>" : "") +
    '<div class="okf-body markdown-body">' + renderMarkdown(okfFootnotes(c.body)) + "</div>" +
    (c.links_to.length ? '<div class="okf-section">Links to (' + c.links_to.length + ")</div>" + chips(c.links_to) : "") +
    (c.linked_from.length ? '<div class="okf-section">Linked from (' + c.linked_from.length + ")</div>" + chips(c.linked_from) : "") +
    (sources ? '<div class="okf-section">Sources</div><ul class="okf-sources">' + sources + "</ul>" : "");
  // Links inside the text that point to other concepts open them here.
  detail.querySelectorAll(".okf-body a[href]").forEach(function (a) {
    var href = a.getAttribute("href");
    if (/^[a-z][a-z0-9+.-]*:/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; return; }
    var target = okfResolve(href, c.id);
    a.onclick = function (e) {
      e.preventDefault();
      if (target) openOkfConcept(target);
      else if (/\/$|index\.md$/.test(href)) { document.getElementById("okf-search").value = ""; renderOkfList(""); }
    };
  });
  detail.querySelectorAll(".okf-chip").forEach(function (b) { b.onclick = function () { openOkfConcept(b.dataset.okf); }; });
  detail.querySelectorAll("[data-okf-action]").forEach(function (b) {
    b.onclick = function () { okfReviewAction(b.dataset.okfAction, c.id, b); };
  });
  document.getElementById("okf-list").hidden = true;
  detail.hidden = false;
  detail.scrollTop = 0;
  document.getElementById("panel-okf").scrollTop = 0;
}

/** Origin, who wrote it, and the review buttons (check / remove / revert / withdraw review). */
function okfReviewBox(c) {
  var origin = OKF_ORIGIN[c.origin];
  var by = c.generated && c.generated.by ? String(c.generated.by).replace(/^agent:/, "") : "";
  var lines = [];
  if (origin) lines.push(origin[0] + " " + escapeHtml(origin[1]) + (by ? " (" + escapeHtml(by) + ")" : ""));
  var checked = (c.verified || []).filter(function (v) { return /^human/.test(v.by || ""); });
  if (checked.length) lines.push("\uD83D\uDFE2 checked " + escapeHtml(String(checked[checked.length - 1].at || "").slice(0, 10)));
  var buttons = [];
  if (c.trust !== "human-reviewed") buttons.push('<button class="okf-act ok" data-okf-action="verify">\u2713 Mark as checked</button>');
  if (c.origin === "learned") buttons.push('<button class="okf-act" data-okf-action="remove">\uD83D\uDDD1 Remove</button>');
  else if (c.origin === "changed") buttons.push('<button class="okf-act" data-okf-action="remove">\u21BA Revert to original</button>');
  else if (c.learned_copy) buttons.push('<button class="okf-act" data-okf-action="remove">Withdraw my check</button>');
  if (!lines.length && !buttons.length) return "";
  return '<div class="okf-review">' + (lines.length ? "<div>" + lines.join("<br>") + "</div>" : "") +
    (buttons.length ? '<div class="okf-review-actions">' + buttons.join("") + "</div>" : "") + "</div>";
}

async function okfReviewAction(action, id, btn) {
  if (action === "remove" && !confirm(btn.textContent.trim() + " – " + id + "?")) return;
  btn.disabled = true;
  var res;
  try {
    res = await (await fetch(action === "verify" ? "/api/v1/okf/verify?id=" + encodeURIComponent(id)
                                                : "/api/v1/okf/concept?id=" + encodeURIComponent(id),
                             { method: action === "verify" ? "POST" : "DELETE" })).json();
  } catch (e) { res = { status: "error", message: String(e) }; }
  if (res.status !== "ok") { alert(res.message || "Failed: " + res.status); btn.disabled = false; return; }
  okfData = null;
  await loadOkf();
  if (res.action === "removed") renderOkfList(document.getElementById("okf-search").value);
  else openOkfConcept(id);
}

/** OKF cites sources with Markdown footnotes ([^id] → sources[].id); marked.js has none, so render them here. */
function okfFootnotes(body) {
  return body
    .replace(/^\[\^([^\]]+)\]:\s*(.*)$/gm, function (m, id, text) {
      return '<div class="okf-fn"><sup>' + escapeHtml(id) + "</sup> " + escapeHtml(text) + "</div>";
    })
    .replace(/\[\^([^\]]+)\]/g, function (m, id) { return '<sup class="okf-fnref" title="Source: ' + escapeHtml(id) + '">' + escapeHtml(id) + "</sup>"; });
}

/** Link target → concept id, with the OKF rules: "/x.md" from the root, else from the file's directory. */
function okfResolve(href, fromId) {
  var path = decodeURIComponent(href.split("#")[0]);
  if (!/\.md$/.test(path)) return null;
  var parts = (path.charAt(0) === "/" ? [] : fromId.split("/").slice(0, -1));
  path.replace(/^\//, "").split("/").forEach(function (p) {
    if (p === "..") parts.pop(); else if (p && p !== ".") parts.push(p);
  });
  var id = parts.join("/").replace(/\.md$/, "");
  return okfData && okfData.concepts.some(function (c) { return c.id === id; }) ? id : null;
}

document.addEventListener("DOMContentLoaded", function () {
  var input = document.getElementById("okf-search");
  if (input) input.addEventListener("input", function () { if (okfData) renderOkfList(input.value); });
});

// ── Artifact listing ────────────────────────────────────────

// Which artifacts the panel shows: "chat" (current conversation) or "all" (every
// conversation and agent, read from the bucket). Remembered in the browser.
var artifactScope = localStorage.getItem("artifactScope") === "all" ? "all" : "chat";

function setArtifactScope(scope) {
  artifactScope = scope;
  localStorage.setItem("artifactScope", scope);
  document.querySelectorAll(".artifact-scope-btn").forEach(function (b) {
    b.classList.toggle("active", b.dataset.scope === scope);
  });
  loadArtifacts();
}

async function loadArtifacts() {
  setArtifactScopeButtons();
  if (artifactScope === "all") return loadAllArtifacts();
  if (!selectedAgentId) return;
  try {
    if (!currentSessionId) return renderArtifactList([]);
    var agentId = selectedAgentId, sessionId = currentSessionId;
    var resp = await fetch("/api/v1/artifacts?agent_id=" + encodeURIComponent(agentId) +
      "&session_id=" + encodeURIComponent(sessionId));
    var data = await resp.json();
    if (sessionId !== currentSessionId || artifactScope !== "chat") return;  // another tab meanwhile
    renderArtifactList(data.artifacts || [], agentId, sessionId);
  } catch (e) {
    console.error("Failed to load artifacts:", e);
    renderArtifactList([]);
  }
}

function setArtifactScopeButtons() {
  document.querySelectorAll(".artifact-scope-btn").forEach(function (b) {
    b.classList.toggle("active", b.dataset.scope === artifactScope);
  });
}

function artifactUrl(agentId, sessionId, name, user) {
  return "/api/v1/artifacts/download?agent_id=" + encodeURIComponent(agentId) +
    "&session_id=" + encodeURIComponent(sessionId) + "&filename=" + encodeURIComponent(name) +
    (user === "mcp" ? "&user=mcp" : "");
}

function renderArtifactList(artifacts, agentId, sessionId) {
  artifactListEl.innerHTML = "";
  if (artifacts.length === 0) {
    artifactListEl.innerHTML = '<p class="artifact-empty">No artifacts in this chat yet.</p>';
    return;
  }
  artifacts.forEach(function (name) {
    var item = document.createElement("a");
    item.className = "artifact-item";
    item.href = artifactUrl(agentId || selectedAgentId, sessionId || currentSessionId, name);
    item.download = name;
    item.innerHTML =
      '<span class="artifact-icon">' + artifactIcon(name) + '</span>' +
      '<span class="artifact-name" title="' + escapeHtml(name) + '">' + escapeHtml(name) + '</span>' +
      '<span class="artifact-download">⬇</span>';
    artifactListEl.appendChild(item);
  });
}

/** Every artifact of every conversation and agent, newest first. */
async function loadAllArtifacts() {
  artifactListEl.innerHTML = '<p class="artifact-empty">Loading all artifacts\u2026</p>';
  try {
    var resp = await fetch("/api/v1/artifacts/all");
    var data = await resp.json();
    if (artifactScope === "all") renderAllArtifacts(data.artifacts || []);
  } catch (e) {
    console.error("Failed to load all artifacts:", e);
    artifactListEl.innerHTML = '<p class="artifact-empty">Could not load the artifacts.</p>';
  }
}

function formatSize(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

function formatDay(ts) {
  if (!ts) return "";
  var d = new Date(ts * 1000), today = new Date();
  var sameDay = d.toDateString() === today.toDateString();
  return sameDay ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
                 : d.toLocaleDateString([], { day: "numeric", month: "short", year: d.getFullYear() === today.getFullYear() ? undefined : "numeric" });
}

function renderAllArtifacts(files) {
  artifactListEl.innerHTML = "";
  if (!files.length) {
    artifactListEl.innerHTML = '<p class="artifact-empty">No artifacts yet.</p>';
    return;
  }
  var count = document.createElement("p");
  count.className = "artifact-count";
  count.textContent = files.length + (files.length === 1 ? " file" : " files") + " in all conversations";
  artifactListEl.appendChild(count);
  files.forEach(function (f) {
    var meta = agents.find(function (a) { return a.id === f.agent_id; }) || { icon: "\uD83E\uDD16", label: f.agent_id };
    var here = f.agent_id === selectedAgentId && f.session_id === currentSessionId && f.user !== "mcp";
    var tab = tabState.tabs.find(function (t) { return t.session_id === f.session_id; });
    var chat = f.user === "mcp" ? "via MCP"
      : here ? "this chat"
      : (f.title || (tab && tab.title)) ? "\u201C" + (f.title || tab.title) + "\u201D"
      : f.exists ? "untitled chat"
      : { cloud: "chat in the cloud app", local: "chat in the local app", deleted: "deleted chat" }[f.chat] || "other chat";
    var item = document.createElement("div");
    item.className = "artifact-item artifact-rich" + (here ? " is-here" : "");
    item.innerHTML =
      '<a class="artifact-main" href="' + artifactUrl(f.agent_id, f.session_id, f.filename, f.user) + '" download="' + escapeHtml(f.filename) + '" title="' +
        escapeHtml("Download " + f.filename + "\n" + meta.label + " \u00B7 " + chat + " \u00B7 " + (f.updated ? new Date(f.updated * 1000).toLocaleString() : "")) + '">' +
        '<span class="artifact-icon">' + artifactIcon(f.filename) + "</span>" +
        '<span class="artifact-text">' +
          '<span class="artifact-name">' + escapeHtml(f.filename) +
            (f.versions > 1 ? ' <span class="artifact-ver">v' + (f.version + 1) + "</span>" : "") + "</span>" +
          '<span class="artifact-meta">' + meta.icon + " " + escapeHtml(meta.label) + " \u00B7 " + escapeHtml(chat) +
            " \u00B7 " + formatDay(f.updated) + (f.size ? " \u00B7 " + formatSize(f.size) : "") + "</span>" +
        "</span>" +
        '<span class="artifact-download">\u2B07</span>' +
      "</a>" +
      (f.exists && !here ? '<button class="artifact-open" title="Open this conversation">\uD83D\uDCAC</button>' : "");
    var open = item.querySelector(".artifact-open");
    if (open) open.onclick = function () { openTab(f.agent_id, f.session_id); };
    artifactListEl.appendChild(item);
  });
}

function artifactIcon(filename) {
  if (filename.endsWith(".pdf")) return "\uD83D\uDCC4";
  if (filename.endsWith(".md"))  return "\uD83D\uDCDD";
  if (filename.endsWith(".txt")) return "\uD83D\uDCC3";
  return "\uD83D\uDCCE";
}

// ── Memory listing ──────────────────────────────────────────────────

async function loadMemories() {
  if (!selectedAgentId) return;
  try {
    var resp = await fetch("/api/v1/memories?agent_id=" + encodeURIComponent(selectedAgentId));
    var data = await resp.json();
    if (data.error && !(data.memories || []).length) {
      memoryListEl.innerHTML = '<p class="memory-empty">\u26A0 ' + escapeHtml(data.error) + "</p>";
      return;
    }
    renderMemoryList(data.memories || []);
  } catch (e) {
    console.error("Failed to load memories:", e);
    renderMemoryList([]);
  }
}

function renderMemoryList(memories) {
  memoryListEl.innerHTML = "";
  if (memories.length === 0) {
    memoryListEl.innerHTML = '<p class="memory-empty">No memory facts yet.</p>';
    return;
  }
  memories.forEach(function (m) {
    var item = document.createElement("div");
    item.className = "memory-item";
    var timeHtml = m.timestamp ? '<div class="memory-time">' + escapeHtml(formatTimestamp(m.timestamp)) + '</div>' : '';
    item.innerHTML =
      '<span class="memory-icon">\uD83D\uDCA1</span>' +
      '<div class="memory-content">' +
        '<div class="memory-fact">' + escapeHtml(m.text) + '</div>' +
        timeHtml +
      '</div>';
    memoryListEl.appendChild(item);
  });
}

function formatTimestamp(iso) {
  try {
    var d = new Date(iso);
    if (isNaN(d)) return iso;
    return d.toLocaleDateString() + ' ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch (e) {
    return iso;
  }
}

// ── RAG file management ──────────────────────────────────────────────

async function loadRagFiles() {
  try {
    var resp = await fetch("/api/v1/rag/files");
    var data = await resp.json();
    if (data.folder) {
      document.getElementById("rag-drop-hint").innerHTML =
        "PDF, Word, PowerPoint, text, Markdown, HTML \u2013 searchable right away. Stored in " +
        '<span class="rag-path">' + escapeHtml(data.folder) + "</span>";
    }
    if (data.error && !(data.files || []).length) {
      ragFileListEl.innerHTML = '<p class="rag-empty">\u26A0 ' + escapeHtml(data.error) + "</p>";
      return;
    }
    renderRagFileList(data.files || []);
  } catch (e) {
    console.error("Failed to load RAG files:", e);
    renderRagFileList([]);
  }
}

function formatBytes(bytes) {
  if (!bytes || bytes === 0) return "0 B";
  var k = 1024;
  var sizes = ["B", "KB", "MB", "GB"];
  var i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
}

function renderRagFileList(files) {
  ragFileListEl.innerHTML = "";
  if (files.length === 0) {
    ragFileListEl.innerHTML = '<p class="rag-empty">No documents yet.</p>';
    return;
  }
  files.forEach(function (f) {
    var item = document.createElement("div");
    item.className = "rag-file-item";
    var sizeHtml = f.size_bytes ? '<div class="rag-file-size">' + formatBytes(f.size_bytes) + '</div>' : '';
    item.innerHTML =
      '<span class="rag-file-icon">\uD83D\uDCC4</span>' +
      '<div class="rag-file-info">' +
        '<div class="rag-file-name" title="' + escapeHtml(f.display_name || f.name) + '">' + escapeHtml(f.display_name || f.name) + '</div>' +
        sizeHtml +
      '</div>' +
      '<button class="rag-file-delete" title="Remove from corpus" onclick="deleteRagFile(\'' + escapeHtml(f.name) + '\')">&#10005;</button>';
    ragFileListEl.appendChild(item);
  });
}

// Add course documents: upload in the panel (stored in gs://<bucket>/rag/ and indexed
// right away) or sync files that were put into that folder directly.
var RAG_MAX_BYTES = 25 * 1024 * 1024;

function setRagStatus(text, isError) {
  var status = document.getElementById("rag-import-status");
  status.className = "rag-import-status" + (isError ? " error" : "");
  status.textContent = text;
}

function readAsBase64(file) {
  return new Promise(function (resolve, reject) {
    var reader = new FileReader();
    reader.onload = function () { resolve(String(reader.result).split(",")[1]); };
    reader.onerror = function () { reject(reader.error); };
    reader.readAsDataURL(file);
  });
}

async function uploadRagFiles(fileList) {
  var files = Array.from(fileList || []);
  if (!files.length) return;
  var tooBig = files.filter(function (f) { return f.size > RAG_MAX_BYTES; });
  files = files.filter(function (f) { return f.size <= RAG_MAX_BYTES; });
  if (!files.length) { setRagStatus("Files must be smaller than 25 MB.", true); return; }
  var drop = document.getElementById("rag-drop");
  drop.classList.add("busy");
  setRagStatus("Adding " + files.length + " file(s) \u2013 uploading, chunking and embedding\u2026");
  try {
    var payload = { files: [] };
    for (var i = 0; i < files.length; i++) {
      payload.files.push({ name: files[i].name, data: await readAsBase64(files[i]) });
    }
    var data = await (await fetch("/api/v1/rag/upload", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    })).json();
    var parts = (data.results || []).map(function (r) {
      return (r.status === "added" ? "\u2705 " : r.status === "exists" ? "\u2022 " : "\u26A0\uFE0F ") + r.name +
        (r.status === "added" ? " added" : r.message ? " \u2013 " + r.message : "");
    });
    if (tooBig.length) parts.push("\u26A0\uFE0F " + tooBig.map(function (f) { return f.name; }).join(", ") + " \u2013 larger than 25 MB");
    setRagStatus(parts.join("\n"), (data.results || []).some(function (r) { return r.status === "error"; }));
    loadRagFiles();
  } catch (e) {
    setRagStatus("Upload failed: " + e.message, true);
  } finally {
    drop.classList.remove("busy");
    document.getElementById("rag-file-input").value = "";
  }
}

async function syncRagBucket() {
  var btn = document.getElementById("rag-sync-btn");
  btn.disabled = true;
  setRagStatus("Checking the bucket folder for new files\u2026");
  try {
    var data = await (await fetch("/api/v1/rag/sync", { method: "POST" })).json();
    if (data.status !== "ok") { setRagStatus("Sync failed: " + (data.message || "unknown error"), true); return; }
    var text = data.added.length ? "\u2705 Added: " + data.added.join(", ") : "\u2713 Up to date \u2013 no new files.";
    if (data.failed && data.failed.length) text += "\n\u26A0\uFE0F Failed: " + data.failed.map(function (f) { return f.name; }).join(", ");
    setRagStatus(text, data.failed && data.failed.length);
    loadRagFiles();
  } catch (e) {
    setRagStatus("Sync failed: " + e.message, true);
  } finally {
    btn.disabled = false;
  }
}

(function initRagUpload() {
  var drop = document.getElementById("rag-drop");
  var input = document.getElementById("rag-file-input");
  if (!drop || !input) return;
  input.addEventListener("change", function () { uploadRagFiles(input.files); });
  ["dragenter", "dragover"].forEach(function (evt) {
    drop.addEventListener(evt, function (e) { e.preventDefault(); drop.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (evt) {
    drop.addEventListener(evt, function (e) { e.preventDefault(); drop.classList.remove("over"); });
  });
  drop.addEventListener("drop", function (e) { uploadRagFiles(e.dataTransfer.files); });
})();

async function importRagFile() {
  var uri = ragGcsInput.value.trim();
  if (!uri) return;
  var btn = document.getElementById("rag-import-btn");
  var status = document.getElementById("rag-import-status");
  btn.disabled = true;
  btn.textContent = "Importing\u2026";
  status.className = "rag-import-status";
  status.textContent = "Reading, chunking and embedding the documents \u2013 this can take a minute or two.";
  try {
    var resp = await fetch("/api/v1/rag/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gcs_uris: [uri] }),
    });
    var data = await resp.json();
    if (data.status === "ok") {
      ragGcsInput.value = "";
      status.textContent = "\u2705 Imported " + (data.imported_count || 0) + " file(s).";
      loadRagFiles();
    } else {
      status.className = "rag-import-status error";
      status.textContent = "Import failed: " + (data.message || "Unknown error");
    }
  } catch (e) {
    console.error("Failed to import RAG file:", e);
    status.className = "rag-import-status error";
    status.textContent = "Import failed: " + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "Import";
  }
}

async function deleteRagFile(fileName) {
  if (!confirm("Remove this document from the course documents (and from the bucket folder)?")) return;
  setRagStatus("Removing\u2026 (this takes a few seconds)");
  try {
    var resp = await fetch("/api/v1/rag/files?file_name=" + encodeURIComponent(fileName), { method: "DELETE" });
    var data = await resp.json();
    if (data.status === "ok") setRagStatus("\u2713 Removed.");
    else setRagStatus("Remove failed: " + (data.message || "Unknown error"), true);
    loadRagFiles();
  } catch (e) {
    console.error("Failed to delete RAG file:", e);
    setRagStatus("Remove failed: " + e.message, true);
  }
}

/** Sidebar click: go to this agent's most recent tab, or open a new conversation. */
function selectAgent(agentId) {
  sidebar.classList.remove("open");
  overlay.classList.remove("visible");
  var tab = latestTabFor(agentId);
  if (tab) { openTab(agentId, tab.session_id); return; }
  // No open tab: the server resumes this agent's last conversation (or starts one).
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  if (isRunning) { flashTabs(); return; }
  closeSessionHistory();
  pendingOpens.push(null);
  ws.send(JSON.stringify({ action: "select_agent", agent_id: agentId }));
}

// ── WebSocket connection ────────────────────────────────────

function connect() {
  // Guard: don't open a new socket if one is already connecting or open
  if (ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN)) {
    return;
  }

  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(proto + "//" + location.host + "/api/v1/ws/chat");

  ws.onopen = function () {
    reconnectAttempts = 0;
    statusDot.classList.add("connected");
    statusText.textContent = "Connected";
    sendBtn.disabled = false;
    isRunning = false;
    pendingOpens = [];  // requests of the old connection get no answer
    // (Re)open the active tab – or a new conversation with the default agent.
    var tab = activeTab();
    openTab(tab ? tab.agent_id : defaultAgentId, tab ? tab.session_id : null);
  };

  ws.onclose = function () {
    statusDot.classList.remove("connected");
    sendBtn.disabled = true;

    if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      statusText.textContent = "Disconnected \u2013 please reload the page";
      return;
    }

    var delay = Math.min(BASE_RECONNECT_DELAY * Math.pow(2, reconnectAttempts), 30000);
    reconnectAttempts++;
    statusText.textContent = "Disconnected \u2013 reconnecting in " + Math.round(delay / 1000) + "s\u2026";
    setTimeout(connect, delay);
  };

  ws.onerror = function () {
    ws.close();
  };

  ws.onmessage = function (event) {
    var data = JSON.parse(event.data);
    handleServerMessage(data);
  };
}

// ── Handle messages from server ─────────────────────────────

function handleServerMessage(data) {
  // A session (tab) was opened: show its conversation
  if (data.type === "agent_ready") {
    onSessionOpened(data);
    return;
  }

  if (data.type === "inspect") { onInspectEvent(data.event); return; }
  if (data.type === "okf_curator") { onCuratorNotice(data); return; }
  if (data.type === "team")  { handleTeamUpdate(data); return; }
  if (data.type === "plan")  { handleTeamPlan(data.steps || []); return; }
  if (data.type === "board") { handleTeamBoard(data); return; }

  if (data.type === "done") {
    isRunning = false;
    teamRunEnded();
    refreshInspector();  // the stored session is complete now (incl. your message, final state)
    typingEl.classList.remove("visible");
    currentAgentBubble = null;
    sendBtn.disabled = false;
    userInput.disabled = false;
    // Don't steal focus from another input (OKF search, settings, inspector filter …).
    var active = document.activeElement;
    if (!active || active === document.body || active === userInput) userInput.focus();
    // Refresh artifact list if currently viewing the artifacts panel
    if (panelArtifacts.style.display !== "none") {
      loadArtifacts();
    }
    // Refresh memory list if currently viewing the memory panel
    if (panelMemory.style.display !== "none") {
      loadMemories();
    }
    return;
  }

  if (data.type === "error") {
    isRunning = false;
    teamRunEnded();
    appendMessage("error", "System", data.content);
    typingEl.classList.remove("visible");
    currentAgentBubble = null;
    sendBtn.disabled = false;
    userInput.disabled = false;
    return;
  }

  if (data.type === "activity") {
    appendActivity(data.content);
    currentAgentBubble = null;  // next text starts a new bubble below the activity line
    return;
  }

  if (data.type === "confirm") {
    typingEl.classList.remove("visible");
    appendConfirmation(data);
    recordApproval(data.id, data.content, null);
    currentAgentBubble = null;
    return;
  }

  // partial or final – stream into the agent bubble (one bubble per author)
  typingEl.classList.remove("visible");

  if (!currentAgentBubble || currentAgentBubble.dataset.author !== data.author) {
    currentAgentBubble = appendMessage("agent", friendlyAgentName(data.author), data.content, data.author);
    currentAgentBubble.dataset.author = data.author;
  } else {
    var contentNode = currentAgentBubble.querySelector(".content");
    contentNode.innerHTML = renderMarkdown(data.content);
  }

  chatContainer.scrollTop = chatContainer.scrollHeight;
}

// ── Send user message ───────────────────────────────────────

function sendMessage() {
  var text = userInput.value.trim();
  var hasFiles = pendingFiles.length > 0;
  if ((!text && !hasFiles) || !ws || ws.readyState !== WebSocket.OPEN) return;

  // Build display text
  var displayText = text;
  if (hasFiles) {
    var names = pendingFiles.map(function (f) { return "\uD83D\uDCCE " + f.name; }).join("\n");
    displayText = hasFiles && text ? names + "\n\n" + text : names;
  }
  // Open approval cards are answered by this new message (the server treats them as skipped).
  chatContainer.querySelectorAll(".confirm-approve").forEach(function (b) {
    var card = b.closest(".message");
    if (card) markConfirmation(card, "skipped");
  });
  appendMessage("user", "You", displayText);

  // Build payload
  var payload = { action: "message", message: text || "" };
  var settings = teamSettingsPayload();
  if (settings) payload.team_settings = settings;
  if (hasFiles) {
    payload.files = pendingFiles.map(function (f) {
      return { name: f.name, mime: f.mime, data: f.base64 };
    });
  }
  teamRunStarted(true, text || (hasFiles ? pendingFiles.map(function (f) { return f.name; }).join(", ") : ""));  // a new request
  isRunning = true;
  setTabTitleIfEmpty(text || (hasFiles ? pendingFiles[0].name : ""));
  ws.send(JSON.stringify(payload));

  userInput.value = "";
  clearPendingFiles();
  sendBtn.disabled = true;
  userInput.disabled = true;
  typingEl.classList.add("visible");
  chatContainer.scrollTop = chatContainer.scrollHeight;
}

// ── DOM helpers ─────────────────────────────────────────────

function appendMessage(role, author, text, agentId) {
  var el = document.createElement("div");
  el.className = "message " + role;

  // Agent messages get markdown rendering; others stay escaped
  var bodyHtml = (role === "agent")
    ? renderMarkdown(text)
    : escapeHtml(text);

  // Look up icon for agent and user messages
  var iconHtml = "";
  if (role === "agent") {
    var icon = iconFor(agentId || selectedAgentId);
    iconHtml = '<span class="message-icon">' + icon + '</span>';
  } else if (role === "user") {
    iconHtml = '<span class="message-icon">😊</span>';
  }

  el.innerHTML =
    iconHtml +
    '<div class="message-body">' +
      '<div class="author">' + escapeHtml(author) + "</div>" +
      '<div class="content">' + bodyHtml + "</div>" +
    '</div>';
  chatContainer.appendChild(el);
  chatContainer.scrollTop = chatContainer.scrollHeight;
  return el;
}

/**
 * Render markdown text to safe HTML: marked.js, then DOMPurify (agent answers,
 * web content and knowledge-base text may contain HTML – no scripts, no handlers).
 * Falls back to escaped plain text if either library is unavailable.
 */
function renderMarkdown(text) {
  text = text == null ? "" : String(text);
  if (typeof marked !== "undefined" && marked.parse && typeof DOMPurify !== "undefined") {
    return DOMPurify.sanitize(marked.parse(text, { breaks: true }));
  }
  return escapeHtml(text).replace(/\n/g, "<br>");
}

/** Escape text for HTML content AND attribute values (quotes included). */
function escapeHtml(str) {
  return String(str == null ? "" : str)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

/**
 * Map a raw agent author id (e.g. "summarizer_agent") to its
 * friendly label from the loaded agents list. Falls back to "Agent".
 */
function friendlyAgentName(author) {
  if (!author) return "Agent";
  var meta = agents.find(function (a) { return a.id === author; });
  return meta ? meta.label + " Agent" : author.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); });
}

function iconFor(agentId) {
  var meta = agents.find(function (a) { return a.id === agentId; });
  if (meta) return meta.icon;
  for (var i = 0; i < MEMBER_ICONS.length; i++) {
    if (agentId && agentId.indexOf(MEMBER_ICONS[i][0]) >= 0) return MEMBER_ICONS[i][1];
  }
  return "\uD83E\uDD16";
}

// ── Team activity and approvals ─────────────────────────────

function appendActivity(text) {
  var el = document.createElement("div");
  el.className = "message activity";
  el.innerHTML = renderMarkdown(text);
  chatContainer.appendChild(el);
  chatContainer.scrollTop = chatContainer.scrollHeight;
}

function appendConfirmation(data) {
  var el = document.createElement("div");
  el.className = "message confirm";
  el.innerHTML =
    '<div class="confirm-title">\u270B Approval needed</div>' +
    '<div class="confirm-hint">' + escapeHtml(data.content) + '</div>' +
    '<div class="confirm-actions">' +
      '<button class="confirm-approve">Approve</button>' +
      '<button class="confirm-reject">Reject</button>' +
    '</div>';
  el.querySelector(".confirm-approve").onclick = function () { answerConfirmation(el, data.id, true); };
  el.querySelector(".confirm-reject").onclick  = function () { answerConfirmation(el, data.id, false); };
  chatContainer.appendChild(el);
  chatContainer.scrollTop = chatContainer.scrollHeight;
  return el;
}

/** confirmed: true / false, or "skipped" (a new message was sent instead of answering). */
function markConfirmation(el, confirmed) {
  var text = confirmed === "skipped" ? "\u23ED Not answered \u2013 a new message followed"
    : confirmed ? "\u2705 Approved" : "\u26D4 Rejected";
  el.querySelector(".confirm-actions").innerHTML = '<span class="confirm-result">' + text + "</span>";
}

function answerConfirmation(el, id, confirmed) {
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  markConfirmation(el, confirmed);
  recordApproval(id, null, confirmed);
  var payload = { action: "confirm", id: id, confirmed: confirmed };
  var settings = teamSettingsPayload();
  if (settings) payload.team_settings = settings;
  teamRunStarted(false);  // the same request continues
  isRunning = true;
  ws.send(JSON.stringify(payload));
  sendBtn.disabled = true;
  userInput.disabled = true;
  typingEl.classList.add("visible");
}

// ── Team overview: live topology graph (who is doing what) ──
//
// Built from the team's "members" (from /api/v1/agents, derived from the ADK agent tree)
// and updated by "team" / "plan" / "board" messages from the server.
//   - Graph: hub layout (lead in the middle, members on a ring, external A2A agents
//     outside) or, for workflow agents, a top-down pipeline. Nodes light up with their
//     state; every handoff / delegation / A2A call is drawn as a numbered arrow, the
//     newest one animated. Specialists created at runtime appear as new ✨ nodes and
//     go away when the next request starts.
//   - Below: small member chips, what is happening now, your decisions, plan, board.

var teamPanel = document.getElementById("team-panel");
var tpGraphEl = document.getElementById("tp-graph");
var tpChipsEl = document.getElementById("tp-chips");
var tpFeedEl = document.getElementById("tp-feed");
var TP_FEED_MAX = 300;
var tpStatusEl = document.getElementById("tp-status");
var tpStatsEl = document.getElementById("tp-stats");
var tpPlanSection = document.getElementById("tp-plan-section");
var tpPlanEl = document.getElementById("tp-plan");
var tpBoardSection = document.getElementById("tp-board-section");
var tpBoardEl = document.getElementById("tp-board");
var tpBoardCountEl = document.getElementById("tp-board-count");

var TP_STATE_LABELS = { idle: "idle", working: "working", waiting: "needs you", done: "done", blocked: "blocked" };
var TP_ROLE_LABELS = { lead: "lead", member: "sub-agent", tool: "AgentTool", step: "step", specialist: "new", remote: "A2A remote", node: "graph node" };
var TP_ROLE_HINTS = {
  lead: "Receives the request and decides what happens",
  member: "Sub-agent: gets the conversation via transfer_to_agent",
  tool: "Worker called as a tool (AgentTool); returns its result to the lead",
  step: "Step of a workflow agent: runs in a fixed order",
  specialist: "Created at runtime by spawn_specialist",
  remote: "External agent of another organisation, reached over A2A \u2013 click for its agent card",
  node: "Node of a graph-based Workflow: runs when an edge into it fires",
};
var TP_FLOW_KINDS = { handoff: "handoff", delegate: "delegate", spawn: "spawn", external: "external", graph: "graph" };
var TP_FLOW_LEGEND = {
  handoff: ["\u2192", "handoff \u2013 control moves to the other agent"],
  delegate: ["\u2192", "call / run \u2013 the caller waits for the result"],
  external: ["\u2192", "A2A call to an external agent"],
  spawn: ["\u2192", "creates and runs a new specialist"],
  graph: ["\u2192", "graph edge \u2013 output becomes the next node\u2019s input"],
  "return": ["\u21A9", "result back to the caller"],
  "return-blocked": ["\u21A9", "back to the caller without a result (blocked)"],
};
var TP_W = 320, TP_H = 300;

var team = null;  // live state of the selected team, or null for single agents

// ── Resizable team panel: drag its left edge; the width is remembered ──
(function () {
  var handle = document.getElementById("tp-resizer");
  var KEY = "tpWidth", MIN = 260;
  function maxWidth() { return Math.max(MIN, Math.round(window.innerWidth * 0.65)); }
  function apply(w) {
    if (!w) { teamPanel.style.width = ""; return; }
    teamPanel.style.width = Math.min(maxWidth(), Math.max(MIN, w)) + "px";
  }
  apply(parseInt(localStorage.getItem(KEY), 10) || 0);
  handle.addEventListener("pointerdown", function (e) {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    document.body.classList.add("tp-resizing");
    var startX = e.clientX, startW = teamPanel.getBoundingClientRect().width;
    function move(ev) { apply(startW + (startX - ev.clientX)); }
    function up() {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.classList.remove("dragging");
      document.body.classList.remove("tp-resizing");
      localStorage.setItem(KEY, Math.round(teamPanel.getBoundingClientRect().width));
    }
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
  });
  handle.addEventListener("dblclick", function () { localStorage.removeItem(KEY); apply(0); });
  window.addEventListener("resize", function () {
    var w = parseInt(localStorage.getItem(KEY), 10);
    if (w) apply(w);
  });
})();

function setupTeamPanel(agentMeta) {
  if (!agentMeta || !agentMeta.members) {
    team = null;
    teamPanel.style.display = "none";
    return;
  }
  team = {
    id: agentMeta.id,
    members: agentMeta.members.map(function (m) {
      return Object.assign({}, m, { state: "idle", detail: m.role === "remote" ? (m.provider || "") : "" });
    }),
    calls: {},       // tool call id -> member (workers as AgentTool, specialists, external)
    flows: [],       // {from, to, kind} in order: handoffs, delegations, A2A calls
    stats: { handoff: 0, delegate: 0, spawn: 0, external: 0 },
    approvals: [],   // {id, hint, decision: null | true | false | "skipped"}
    plan: [],
    board: [],
    feed: [],        // activity list of the whole conversation (kept across requests)
    graph: agentMeta.graph || null,  // edges of a graph-based Workflow [{from, to, route}]
    requestNo: 0,
    running: false,
  };
  document.getElementById("tp-team-icon").textContent = agentMeta.icon;
  document.getElementById("tp-team-name").textContent =
    agentMeta.label + (agentMeta.level ? " · Level " + agentMeta.level : " · external agent");
  teamPanel.style.display = "";
  renderTeamPanel();
}

function memberLabel(m) {
  if (m.label) return m.label;
  var name = m.role === "step" ? m.name.replace(/^(report_|pipeline_)/, "") : m.name;
  if (m.role === "lead") return friendlyAgentName(m.name).replace(/ Agent$/, "");
  return name.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); });
}

function findTeamMember(name) {
  if (!team || !name) return null;
  var exact = team.members.find(function (m) { return m.name === name; });
  if (exact) return exact;
  return team.members.find(function (m) { return (m.aliases || []).indexOf(name) >= 0; }) || null;
}

function addSpecialist(data) {
  var member = {
    name: data.agent, label: data.label, role: "specialist", spawned: true, isNew: true,
    tools: data.tools || [], aliases: [], state: "idle", detail: "",
    description: "Specialist created at runtime by " + friendlyAgentName(data.via || ""),
  };
  team.members.push(member);
  return member;
}

function handleTeamUpdate(data) {
  if (!team) return;
  var member = data.call_id ? team.calls[data.call_id] : null;
  if (!member && data.kind === "external") member = findTeamMember(data.agent);
  if (!member && data.spawned) member = findTeamMember(data.agent) || addSpecialist(data);
  if (!member) member = findTeamMember(data.agent);
  if (!member) return;  // e.g. an internal tool of a worker
  // "starts" (ProgressPlugin) only matters for an agent nothing else has woken up yet –
  // after a handoff or a worker call the member is already working.
  if (data.detail === "starts" && (member.state === "working" || member.state === "waiting")) return;
  if (data.call_id) team.calls[data.call_id] = member;
  // A new run of a graph node (not the next event of a run that is still going):
  var newRun = member.state !== "working" && member.state !== "waiting";
  if (team.graph && newRun && (data.state === "working" || data.state === "done")) {
    // A graph node starts. Its input comes from every predecessor that finished since this
    // node's last run (e.g. both parallel branches into a join / the writer) – in a loop
    // that is only the step that looped back. ctx.run_node children come from their orchestrator.
    var preds = team.graph.filter(function (e) { return e.to === member.name; });
    var dyn = null, fresh = [], latest = null;
    preds.forEach(function (e) {
      var from = e.from === "START" ? null : findTeamMember(e.from);
      if (!from) return;
      if (e.dynamic) {
        dyn = { m: from, e: e };
        if (from.state !== "working") { from.state = "working"; from.detail = "orchestrates (ctx.run_node)"; }
        return;
      }
      if (!from.updatedAt || from.state === "idle") return;
      if (from.updatedAt > (member.lastRunAt || 0)) fresh.push({ m: from, e: e });
      if (!latest || from.updatedAt > latest.m.updatedAt) latest = { m: from, e: e };
    });
    if (dyn) {
      team.flows.push({ from: dyn.m.name, to: member.name, kind: "delegate" });
      member.calledBy = dyn.m.name;  // the child returns its output to the orchestrator
    } else {
      (fresh.length ? fresh : latest ? [latest] : []).forEach(function (p) {
        team.flows.push({ from: p.m.name, to: member.name, kind: "graph", route: p.e.route });
      });
    }
    member.lastRunAt = Date.now() + Math.random();
  }
  member.updatedAt = Date.now() + Math.random();
  if (data.kind && data.state === "working") {
    team.stats[data.kind] += 1;
    var from = findTeamMember(data.via);
    if (from && TP_FLOW_KINDS[data.kind]) team.flows.push({ from: from.name, to: member.name, kind: data.kind });
    // Called agents (AgentTool, A2A, specialists) return their result to the caller;
    // a handoff moves control for good, so it gets no automatic way back.
    if (from && data.kind !== "handoff") member.calledBy = from.name;
  }

  member.state = data.state;
  member.detail = data.detail || (data.state === "done" ? "finished" : member.detail);
  addFeed(member, data.state, data.state === "done" && !data.detail ? "finished" : data.detail, data.ts, data.kind);
  if ((data.state === "done" || data.state === "blocked") && member.calledBy) {
    var caller = findTeamMember(member.calledBy);
    team.flows.push({ from: member.name, to: member.calledBy, kind: data.state === "done" ? "return" : "return-blocked" });
    addFeed(member, data.state, (data.state === "done" ? "\u21A9 returned its result to " : "\u21A9 returned nothing (blocked) to ") +
      (caller ? memberLabel(caller) : member.calledBy), data.ts);
    member.calledBy = null;
  }
  if (data.state === "waiting") {
    member.approvalId = (team.approvals[team.approvals.length - 1] || {}).id;
    var known = team.approvals.find(function (a) { return a.id === member.approvalId; });
    if (known && known.decision !== null) applyDecision(member, known.decision);
  }
  renderTeamPanel();
}

/** An approval card appeared (decision null) or you answered it (true / false / "skipped"). */
function recordApproval(id, hint, decision) {
  if (!team) return;
  var entry = team.approvals.find(function (a) { return a.id === id; });
  if (!entry) {
    entry = { id: id, hint: hint || "", decision: null };
    team.approvals.push(entry);
  }
  if (hint) entry.hint = hint;
  if (entry.decision === null && (decision === null || decision === undefined) && !entry.logged) {
    entry.logged = true;
    addFeed(null, "waiting", "\u270B approval needed: " + entry.hint);
  }
  if (decision !== null && decision !== undefined && entry.decision !== decision) {
    addFeed(null, decision === true ? "done" : "blocked",
      (decision === true ? "\u2705 You approved: " : decision === false ? "\u26D4 You rejected: " : "\u23ED Not answered: ") + entry.hint);
  }
  if (decision !== null && decision !== undefined) {
    entry.decision = decision;
    team.members.forEach(function (m) {
      if (m.state === "waiting" && (!m.approvalId || m.approvalId === id)) applyDecision(m, decision);
    });
  }
  renderTeamPanel();
}

function applyDecision(member, decision) {
  if (decision === true) { member.state = "working"; member.detail = "✅ approved by you – continues"; }
  else if (decision === false) { member.state = "blocked"; member.detail = "⛔ rejected by you"; }
  else { member.state = "blocked"; member.detail = "⏭ not answered"; }
}

function handleTeamPlan(steps) {
  if (!team) return;
  team.plan = steps;
  renderTeamPanel();
}

function handleTeamBoard(data) {
  if (!team) return;
  team.board.push({ author: data.author, note: data.note });
  renderTeamPanel();
}

/**
 * One line in the activity list. member null = you / the system.
 * Repeats (same agent, state and text) and streaming chatter are skipped.
 */
function addFeed(member, state, text, ts, kind) {
  if (!team || text === "writes") return;
  var who = member ? member.name : "";
  var last = team.feed.filter(function (f) { return !f.sep && f.who === who; }).pop();
  if (last && last.state === state && last.text === (text || "")) return;
  if (member && state === "idle") return;
  team.feed.push({ who: who, label: member ? memberLabel(member) : "You", state: state, text: text || "",
                   ts: ts || Date.now() / 1000, kind: kind || "", role: member ? member.role : "" });
  if (team.feed.length > TP_FEED_MAX) team.feed.splice(0, team.feed.length - TP_FEED_MAX);
}

/** A request starts (newRequest, with your text) or a paused one continues after an approval. */
function teamRunStarted(newRequest, text) {
  if (!team) return;
  if (newRequest) {
    // text null = the agent's introduction (not counted as a request)
    if (text !== null) team.requestNo += 1;
    team.feed.push({ sep: true, intro: text === null, text: text || "", n: team.requestNo, ts: Date.now() / 1000 });
    // Specialists of the last request leave; everyone else is idle again.
    team.members = team.members.filter(function (m) { return !m.spawned; });
    team.members.forEach(function (m) { m.state = "idle"; m.detail = m.role === "remote" ? (m.provider || "") : ""; });
    team.calls = {};
    team.flows = [];
    team.stats = { handoff: 0, delegate: 0, spawn: 0, external: 0 };
    team.approvals = [];
    team.plan = [];
    team.board = [];
  }
  team.running = true;
  team.finishedAt = null;
  renderTeamPanel();
}

function teamRunEnded() {
  if (!team) return;
  var lastSep = team.feed.map(function (f) { return !!f.sep; }).lastIndexOf(true);
  if (team.running && lastSep >= 0 && lastSep < team.feed.length - 1 &&
      !team.members.some(function (m) { return m.state === "waiting"; })) {
    var lastItem = team.feed[team.feed.length - 1];
    var sepItem = team.feed[lastSep];
    team.feed.push({ end: true, text: "\u2713 " + (sepItem.intro ? "Introduction" : "Request " + team.requestNo) + " finished",
                     ts: lastItem.ts || Date.now() / 1000 });
  }
  var wasRunning = team.running;
  team.running = false;
  var waiting = team.members.some(function (m) { return m.state === "waiting"; });
  if (!waiting) {
    team.members.forEach(function (m) {
      if (m.state === "working") { m.state = "done"; m.detail = "finished"; }
    });
    if (wasRunning && team.flows.length) {
      team.finishedAt = Date.now();
      var lastTs = (team.feed[team.feed.length - 1] || {}).ts;
      team.finishedTs = lastTs || Date.now() / 1000;
    }
  }
  renderTeamPanel();
}

// ── Graph layout ────────────────────────────────────────────

function clampPos(p) {
  return { x: Math.max(26, Math.min(TP_W - 26, p.x)), y: Math.max(22, Math.min(TP_H - 30, p.y)) };
}

/** Positions {name: {x, y, r}}, static edges and layer labels for the current members. */
function layoutTeam() {
  var pos = {}, edges = [], labels = [];
  var lead = team.members.find(function (m) { return m.role === "lead"; });
  var remotes = team.members.filter(function (m) { return m.role === "remote"; });

  if (team.graph) return withRemotes(layoutGraph());

  if (lead) {
    var ring = team.members.filter(function (m) { return ["member", "tool", "specialist"].indexOf(m.role) >= 0; });
    // Peers that may hand over to each other (not only back to the lead): peer layout.
    var names = ring.map(function (m) { return m.name; });
    var peers = ring.filter(function (m) {
      return (m.transfers_to || []).some(function (t) { return names.indexOf(t) >= 0; });
    });
    if (peers.length > 1) return layoutPeers(lead, peers, remotes);
    // Hub: lead in the middle, members on a ring, external agents outside.
    var cx = TP_W / 2, cy = TP_H / 2 - 6, R = remotes.length ? 92 : 108;
    pos[lead.name] = { x: cx, y: cy, r: 21 };
    ring.forEach(function (m, i) {
      var a = -Math.PI / 2 + i * 2 * Math.PI / Math.max(ring.length, 1);
      pos[m.name] = Object.assign(clampPos({ x: cx + R * Math.cos(a), y: cy + R * Math.sin(a) }), { r: 15, angle: a });
      edges.push({ from: lead.name, to: m.name, kind: m.role === "tool" ? "tool" : m.role === "specialist" ? "spawn" : "transfer" });
    });
    remotes.forEach(function (m, i) {
      var caller = (m.called_by || []).map(function (n) { return pos[n] ? n : null; }).filter(Boolean)[0];
      var p = caller && pos[caller].angle !== undefined
        ? { x: cx + 136 * Math.cos(pos[caller].angle), y: cy + 136 * Math.sin(pos[caller].angle) }
        : { x: TP_W - 28 - i * 50, y: TP_H - 34 };
      pos[m.name] = Object.assign(clampPos(p), { r: 15 });
      edges.push({ from: caller || lead.name, to: m.name, kind: "a2a" });
    });
    return { pos: pos, edges: edges, labels: labels };
  }

  return withRemotes(layoutWorkflow(labels));
}

/**
 * Self-organizing team: the peers sit around the shared board; a line joins every two peers
 * that may hand over to each other (both ways). The entry agent stays outside – it only picks
 * who starts, nobody hands back to it.
 */
function layoutPeers(lead, peers, remotes) {
  var pos = {}, edges = [];
  var cx = TP_W / 2 + 4, cy = 184, R = 86, C = 120;   // ring of peers, team circle
  pos[lead.name] = { x: cx, y: 24, r: 14, labelSide: "Entry \u00B7 picks who starts" };
  var a0 = -Math.PI / 2 + Math.PI / peers.length;     // flat top: room for the entry arrow
  peers.forEach(function (m, i) {
    var a = a0 + i * 2 * Math.PI / peers.length;
    pos[m.name] = { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a), r: 15, angle: a };
  });
  var seen = {};
  peers.forEach(function (m) {
    (m.transfers_to || []).forEach(function (t) {
      var key = [m.name, t].sort().join("|");
      if (!pos[t] || t === lead.name || seen[key]) return;
      seen[key] = true;
      // Lines through the middle bend around the board.
      var a = pos[m.name], b = pos[t];
      var dist = Math.abs((b.x - a.x) * (a.y - cy) - (a.x - cx) * (b.y - a.y)) / Math.hypot(b.x - a.x, b.y - a.y);
      edges.push({ from: m.name, to: t, kind: "peer", bend: dist < 28 ? 34 : 0 });
    });
  });
  edges.push({ kind: "entry", a: pos[lead.name], b: { x: cx, y: cy - C, r: -4 } });
  remotes.forEach(function (m, i) {
    var caller = (m.called_by || []).filter(function (n) { return pos[n] && pos[n].angle !== undefined; })[0];
    var p = caller ? { x: cx + (C + 26) * Math.cos(pos[caller].angle), y: cy + (C + 26) * Math.sin(pos[caller].angle) }
                   : { x: TP_W - 28 - i * 50, y: 40 };
    pos[m.name] = Object.assign(clampPos(p), { r: 15 });
    edges.push({ from: caller || lead.name, to: m.name, kind: "a2a" });
  });
  var usesBoard = peers.some(function (m) { return m.board; });
  var notes = team.board.length;
  var under = '<circle cx="' + cx + '" cy="' + cy + '" r="' + C + '" class="tp-peer-circle"/>';
  var mid = usesBoard
    ? '<g class="tp-board-node' + (notes ? " has-notes" : "") + '"><title>Shared board in session state: every peer reads it and posts notes (post_note / read_board)</title>' +
      '<rect x="' + (cx - 30) + '" y="' + (cy - 15) + '" width="60" height="30" rx="7"/>' +
      '<text x="' + cx + '" y="' + (cy - 1) + '" class="tp-board-title">\uD83D\uDCCB board</text>' +
      '<text x="' + cx + '" y="' + (cy + 9) + '" class="tp-board-count">' + (notes ? notes + (notes === 1 ? " note" : " notes") : "shared") + "</text></g>"
    : "";
  var caption = "\u2014 every peer can hand over to every other (both ways) \u00B7 " +
    "\u21E3 the entry agent only picks who starts" + (usesBoard ? " \u00B7 \uD83D\uDCCB all peers share one board" : "");
  return { pos: pos, edges: edges, labels: [], under: under, mid: mid, caption: caption, height: cy + C + 8,
           center: { x: cx, y: cy }, entry: lead.name };
}

/** External A2A agents of pipelines / graphs: to the right of the agent that calls them. */
function withRemotes(L) {
  team.members.filter(function (m) { return m.role === "remote"; }).forEach(function (m, i) {
    var caller = (m.called_by || []).filter(function (n) { return L.pos[n]; })[0];
    var c = caller ? L.pos[caller] : { x: TP_W - 60, y: 40 + i * 50 };
    // One row lower and to the right, so the A2A arrow does not cross the caller's label.
    L.pos[m.name] = { x: TP_W - 50, y: c.y + 52, r: 15, labelBelow: true, slot: 96 };
    L.height = Math.max(L.height || TP_H, c.y + 52 + 46);
    if (caller) L.edges.push({ from: caller, to: m.name, kind: "a2a" });
  });
  return L;
}

function layoutWorkflow(labels) {
  var pos = {}, edges = [];
  // Workflow: one layer per step; parallel / loop steps side by side.
  var layers = [];
  team.members.filter(function (m) { return m.role === "step"; }).forEach(function (m) {
    var last = layers[layers.length - 1];
    var groupKind = m.group ? m.group.kind : "sequential";
    if (last && groupKind !== "sequential" && last.group === m.group.name) last.nodes.push(m);
    else layers.push({ group: m.group ? m.group.name : null, kind: groupKind, max: m.group && m.group.max_iterations, nodes: [m] });
  });
  var top = 34, gap = layers.length > 1 ? (TP_H - 76) / (layers.length - 1) : 0;
  layers.forEach(function (layer, li) {
    var y = top + li * gap;
    layer.nodes.forEach(function (m, i) {
      var x = 70 + (i + 1) * (TP_W - 90) / (layer.nodes.length + 1);
      pos[m.name] = { x: x, y: y, r: 16 };
    });
    labels.push({ x: 6, y: y + 4, text: { parallel: "⇉ parallel", loop: "🔁 loop ×" + (layer.max || "?") }[layer.kind] || "→ step" });
    if (layer.kind === "loop" && layer.nodes.length === 2) {
      edges.push({ from: layer.nodes[0].name, to: layer.nodes[1].name, kind: "loop" });
    }
    if (li > 0) {
      layers[li - 1].nodes.forEach(function (a) {
        layer.nodes.forEach(function (b) { edges.push({ from: a.name, to: b.name, kind: "step" }); });
      });
    }
  });
  return { pos: pos, edges: edges, labels: labels };
}

/** Graph workflow: layers by depth from START (back edges of cycles ignored), top-down. */
function layoutGraph() {
  var pos = {}, edges = [], labels = [], depth = { START: 0 }, order = ["START"];
  var out = {};
  team.graph.forEach(function (e) { (out[e.from] = out[e.from] || []).push(e); });
  // Longest-path depth over the DAG part: DFS that skips edges back onto the current path.
  var onPath = {};
  function visit(n, d) {
    if (onPath[n]) return;
    if (depth[n] !== undefined && depth[n] >= d && n !== "START") return;
    depth[n] = Math.max(depth[n] || 0, d);
    onPath[n] = true;
    (out[n] || []).forEach(function (e) { if (!onPath[e.to]) visit(e.to, d + 1); });
    onPath[n] = false;
  }
  visit("START", 0);
  var layers = {};
  Object.keys(depth).forEach(function (n) { (layers[depth[n]] = layers[depth[n]] || []).push(n); });
  var maxD = Math.max.apply(null, Object.keys(layers).map(Number));
  var hasDynamic = team.graph.some(function (e) { return e.dynamic; });
  var wideRow = Object.keys(layers).some(function (d) { return layers[d].length > 1; });
  var hasBoxes = team.members.some(function (m) { return m.group && ["parallel", "loop"].indexOf(m.group.kind) >= 0; });
  var gap = hasDynamic ? 86 : hasBoxes ? 74 : wideRow ? 58 : 48;
  Object.keys(layers).forEach(function (d) {
    var row = layers[d];
    row.forEach(function (n, i) {
      // A single node keeps its label at the side; rows with several nodes spread out
      // with labels below (staggered when there are many, so they do not collide).
      var multi = row.length > 1;
      pos[n] = {
        x: multi ? 34 + (i + 0.5) * (TP_W - 68) / row.length : 128,
        y: 30 + Number(d) * gap,
        r: n === "START" ? 9 : 14,
        labelBelow: multi,
        labelDrop: multi && row.length > 3 && i % 2 ? 11 : 0,
        slot: multi ? (TP_W - 68) / row.length * (row.length > 3 ? 2 : 1) : 0,
      };
    });
  });
  team.graph.forEach(function (e) {
    var back = e.loop || depth[e.to] <= depth[e.from];
    edges.push({ from: e.from, to: e.to, kind: e.dynamic ? "dynamic" : back ? "graph-back" : "graph", route: e.route });
  });
  // Steps of a ParallelAgent / LoopAgent get a dashed box (prebuilt workflow agents).
  var boxes = {};
  team.members.forEach(function (m) {
    if (!m.group || !pos[m.name] || ["parallel", "loop"].indexOf(m.group.kind) < 0) return;
    var b = boxes[m.group.name] = boxes[m.group.name] || { kind: m.group.kind, max: m.group.max_iterations, x1: 1e9, y1: 1e9, x2: -1e9, y2: -1e9 };
    var p = pos[m.name];
    b.x1 = Math.min(b.x1, p.x - 26); b.x2 = Math.max(b.x2, p.x + (p.labelBelow ? 26 : 92));
    b.y1 = Math.min(b.y1, p.y - 31); b.y2 = Math.max(b.y2, p.y + (p.labelBelow ? 30 : 18));
  });
  var maxY = Math.max.apply(null, Object.keys(pos).map(function (n) { return pos[n].y; }));
  return { pos: pos, edges: edges, labels: labels, boxes: Object.keys(boxes).map(function (k) { return boxes[k]; }),
           height: maxY + 46 };
}

function svgPath(a, b, bend) {
  var dx = b.x - a.x, dy = b.y - a.y, len = Math.sqrt(dx * dx + dy * dy) || 1;
  var sx = a.x + dx / len * (a.r + 2), sy = a.y + dy / len * (a.r + 2);
  var ex = b.x - dx / len * (b.r + 5), ey = b.y - dy / len * (b.r + 5);
  var mx = (sx + ex) / 2 - dy / len * bend, my = (sy + ey) / 2 + dx / len * bend;
  var t = 0.64, u = 1 - t;  // a point past the middle, towards the target (badge position)
  return { d: "M" + sx.toFixed(1) + "," + sy.toFixed(1) + " Q" + mx.toFixed(1) + "," + my.toFixed(1) + " " + ex.toFixed(1) + "," + ey.toFixed(1),
           mx: (sx + 2 * mx + ex) / 4, my: (sy + 2 * my + ey) / 4,
           bx: u * u * sx + 2 * u * t * mx + t * t * ex, by: u * u * sy + 2 * u * t * my + t * t * ey };
}

function renderTeamGraph() {
  var L = layoutTeam(), pos = L.pos, H = L.height || TP_H;
  var waiting = team.members.some(function (m) { return m.state === "waiting"; });
  var svg = '<svg viewBox="0 0 ' + TP_W + " " + H + '" class="tp-svg" role="img" aria-label="Live topology of the team">' +
    "<defs>" + ["base", "handoff", "delegate", "spawn", "external", "graph", "return", "return-blocked"].map(function (k) {
      return '<marker id="arr-' + k + '" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">' +
        '<path d="M0,0 L10,5 L0,10 z" class="arrow-' + k + '"/></marker>';
    }).join("") + "</defs>";

  L.labels.forEach(function (l) {
    svg += '<text x="' + l.x + '" y="' + l.y + '" class="tp-layer">' + escapeHtml(l.text) + "</text>";
  });
  (L.boxes || []).forEach(function (b) {
    svg += '<rect x="' + b.x1 + '" y="' + b.y1 + '" width="' + (b.x2 - b.x1) + '" height="' + (b.y2 - b.y1) +
      '" rx="10" class="tp-box tp-box-' + b.kind + '"/>' +
      // parallel: bottom centre, loop: bottom right – where no edge runs through the label
      (b.kind === "parallel" ? '<text x="' + ((b.x1 + b.x2) / 2) + '" y="' + (b.y2 - 5) + '" text-anchor="middle" class="tp-box-label">'
                             : '<text x="' + (b.x2 - 6) + '" y="' + (b.y2 - 5) + '" text-anchor="end" class="tp-box-label">') +
      (b.kind === "parallel" ? "\u21C9 parallel" : "\uD83D\uDD01 loop" + (b.max ? " \u00D7" + b.max : "")) + "</text>";
  });
  svg += L.under || "";
  // Static structure (thin)
  L.edges.forEach(function (e) {
    var from = e.a || pos[e.from], to = e.b || pos[e.to];
    if (!from || !to) return;
    var bend = e.bend !== undefined ? e.bend : e.kind === "loop" ? 14 : e.kind === "graph-back" ? -46 : 0;
    var p = svgPath(from, to, bend);
    svg += '<path d="' + p.d + '" class="tp-edge edge-' + e.kind + '"' +
      (["step", "loop", "graph", "graph-back", "dynamic", "entry"].indexOf(e.kind) >= 0 ? ' marker-end="url(#arr-base)"' : "") +
      (e.kind === "loop" ? ' marker-start="url(#arr-base)"' : "") + "/>";
    if (e.route) {
      var back = e.kind === "graph-back";
      svg += '<text x="' + (p.mx + (back ? -5 : 6)).toFixed(1) + '" y="' + (p.my + 3).toFixed(1) + '" class="tp-route"' +
        (back ? ' text-anchor="end"' : "") + ">" + escapeHtml(e.route) + "</text>";
    }
  });
  svg += L.mid || "";
  if (pos.START) {
    svg += '<circle cx="' + pos.START.x + '" cy="' + pos.START.y + '" r="9" class="tp-start"/><text x="' + pos.START.x + '" y="' + (pos.START.y + 3) + '" class="tp-start-text">START</text>';
  }
  // What actually happened in this request (numbered, newest animated)
  // Repeated arrows between the same two agents are drawn once with a counter ("3×");
  // single arrows keep their sequence number. The full order is in the activity list.
  var groups = [], byKey = {};
  team.flows.forEach(function (f, i) {
    var key = f.from + ">" + f.to + ">" + f.kind;
    if (!byKey[key]) { byKey[key] = { f: f, first: i, count: 0, last: i }; groups.push(byKey[key]); }
    byKey[key].count += 1;
    byKey[key].last = i;
  });
  groups.forEach(function (g, gi) {
    var f = g.f;
    if (!pos[f.from] || !pos[f.to]) return;
    // Only the newest arrow of a RUNNING request moves; once it has finished all arrows stand still.
    var isLast = g.last === team.flows.length - 1;
    var latest = isLast && (team.running || waiting);
    // Graph paths curve to the right, back edges of loops / routes run on the left.
    var bend = (12 + (gi % 3) * 5) * (f.kind === "graph" ? -1 : 1);
    if (L.center) bend = bendOutward(pos[f.from], pos[f.to], L.center, f.from === L.entry ? 60 : Math.abs(bend));
    var p = svgPath(pos[f.from], pos[f.to], bend);
    var label = g.count > 1 ? g.count + "\u00D7" : String(g.first + 1);
    svg += '<path d="' + p.d + '" class="tp-flow flow-' + f.kind + (latest ? " latest" : isLast && team.finishedAt ? " final" : "") + '" marker-end="url(#arr-' + f.kind + ')"/>' +
      '<circle cx="' + p.bx.toFixed(1) + '" cy="' + p.by.toFixed(1) + '" r="' + (label.length > 2 ? 8 : 6.5) + '" class="tp-flow-badge flow-' + f.kind + '"/>' +
      '<text x="' + p.bx.toFixed(1) + '" y="' + (p.by + 3).toFixed(1) + '" class="tp-flow-num">' + label + "</text>";
  });
  // Nodes
  team.members.forEach(function (m) {
    var p = pos[m.name];
    if (!p) return;
    var label = memberLabel(m);
    var side = (team.graph && !p.labelBelow) || p.labelSide;
    if (p.labelSide) label = p.labelSide;
    var maxLen = side ? 26 : p.slot ? Math.max(9, Math.floor(p.slot / 5.4)) : 13;
    if (label.length > maxLen) label = label.slice(0, maxLen - 1) + "\u2026";
    svg += '<g class="tp-node state-' + m.state + " role-" + m.role + (m.isNew ? " is-new" : "") + '" data-name="' + escapeHtml(m.name) + '">' +
      "<title>" + escapeHtml(memberLabel(m) + " · " + (TP_ROLE_LABELS[m.role] || m.role) + " · " + (TP_STATE_LABELS[m.state] || m.state) +
        (m.detail ? "\n" + m.detail : "") + "\n" + (TP_ROLE_HINTS[m.role] || "")) + "</title>" +
      (m.state === "working" || m.state === "waiting" ? '<circle cx="' + p.x + '" cy="' + p.y + '" r="' + (p.r + 4) + '" class="tp-pulse"/>' : "") +
      nodeShape(m, p) +
      '<text x="' + p.x + '" y="' + (p.y + 5) + '" class="tp-emoji" style="font-size:' + (p.r > 18 ? 17 : 13) + 'px">' + nodeIcon(m) + "</text>" +
      (m.state === "done" ? '<text x="' + (p.x + p.r - 2) + '" y="' + (p.y - p.r + 6) + '" class="tp-badge">✓</text>' : "") +
      (side ? '<text x="' + (p.x + p.r + 5) + '" y="' + (p.y + 3) + '" class="tp-label tp-label-side">' + escapeHtml(label) + "</text></g>"
                  : '<text x="' + p.x + '" y="' + (p.y + p.r + 11 + (p.labelDrop || 0)) + '" class="tp-label">' + escapeHtml(label) + "</text></g>");
    m.isNew = false;
  });
  svg += "</svg>";
  var kinds = team.flows.map(function (f) { return f.kind; }).filter(function (k, i, a) { return a.indexOf(k) === i; });
  var legend = kinds.length ? '<div class="tp-legend">' + kinds.map(function (k) {
    var l = TP_FLOW_LEGEND[k] || ["\u2192", k];
    return '<span class="tp-legend-item"><i class="tp-legend-line flow-' + k + '"></i>' + escapeHtml(l[1]) + "</span>";
  }).join("") + "</div>" : "";
  var caption = L.caption ? '<div class="tp-caption">' + escapeHtml(L.caption) + "</div>" : "";
  tpGraphEl.innerHTML = finishedBanner() + svg + caption + legend;
  tpGraphEl.querySelectorAll(".tp-node.role-remote").forEach(function (g) {
    g.addEventListener("click", function () { showAgentCard(g.dataset.name); });
  });
}

/** "✓ Finished" bar above the graph once a request is done (fades in once, then stays). */
function finishedBanner() {
  if (!team.finishedAt || team.running) return "";
  var lastSep = team.feed.map(function (f) { return !!f.sep; }).lastIndexOf(true);
  var start = lastSep >= 0 ? team.feed[lastSep].ts : null;
  // A reopened conversation: the separator has "now", its steps their real (older)
  // server times – then the first step is the start.
  var first = lastSep >= 0 ? team.feed[lastSep + 1] : null;
  if (start && first && first.ts && first.ts < start) start = first.ts;
  var secs = start ? Math.max(0, team.finishedTs - start) : null;
  var steps = team.flows.filter(function (f) { return f.kind.indexOf("return") !== 0; }).length;
  var parts = [];
  if (steps) parts.push(steps + (steps === 1 ? " step" : " steps"));
  if (secs !== null && isFinite(secs)) parts.push(secs < 60 ? secs.toFixed(1) + " s" : Math.floor(secs / 60) + " min " + Math.round(secs % 60) + " s");
  var fresh = Date.now() - team.finishedAt < 1500 ? " fresh" : "";
  return '<div class="tp-finished' + fresh + '" role="status">\u2713 ' +
    (team.graph || team.members.some(function (m) { return m.role === "step" || m.role === "node"; }) ? "Workflow finished" : "Request finished") +
    (parts.length ? '<span class="tp-finished-meta">' + parts.join(" \u00B7 ") + "</span>" : "") + "</div>";
}

/** Bend of size *mag* whose curve runs on the side away from *c* (around a ring, not through it). */
function bendOutward(a, b, c, mag) {
  var dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
  var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
  var plus = Math.hypot(mx - dy / len * mag - c.x, my + dx / len * mag - c.y);
  var minus = Math.hypot(mx + dy / len * mag - c.x, my - dx / len * mag - c.y);
  return plus >= minus ? mag : -mag;
}

/** Circle for agents, rounded square for function nodes, diamond for JoinNodes. */
function nodeShape(m, p) {
  if (m.node_type === "FunctionNode") {
    var s = p.r * 1.7;
    return '<rect x="' + (p.x - s / 2) + '" y="' + (p.y - s / 2) + '" width="' + s + '" height="' + s + '" rx="5" class="tp-dot"/>';
  }
  if (m.node_type === "JoinNode") {
    var d = p.r + 2;
    return '<polygon points="' + p.x + "," + (p.y - d) + " " + (p.x + d) + "," + p.y + " " + p.x + "," + (p.y + d) + " " + (p.x - d) + "," + p.y + '" class="tp-dot"/>';
  }
  return '<circle cx="' + p.x + '" cy="' + p.y + '" r="' + p.r + '" class="tp-dot"/>';
}

function nodeIcon(m) {
  if (m.node_type === "FunctionNode") return "\u0192";
  if (m.node_type === "JoinNode") return "\u22C8";
  return iconFor(m.name);
}

// ── Panel rendering ─────────────────────────────────────────

function feedTime(ts) {
  return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}

function renderTeamFeed() {
  if (!team.feed.length) {
    tpFeedEl.innerHTML = '<p class="tp-feed-empty">Nothing yet \u2013 send a message.</p>';
    return;
  }
  var html = "";
  // Which entry is the current one of each agent that is still active?
  var liveIdx = {};
  team.feed.forEach(function (f, i) { if (!f.sep && !f.end) liveIdx[f.who] = i; });
  for (var i = team.feed.length - 1; i >= 0; i--) {
    var f = team.feed[i];
    if (f.sep) {
      html += '<div class="tp-feed-sep">' + (f.intro ? "Introduction" : "Request " + f.n +
        (f.text ? " \u00B7 \u201C" + escapeHtml(f.text.replace(/\s+/g, " ").slice(0, 60)) + "\u201D" : "")) + "</div>";
      continue;
    }
    if (f.end) {
      html += '<div class="tp-feed-end">' + escapeHtml(f.text) + '<span class="tp-feed-time">' + feedTime(f.ts) + "</span></div>";
      continue;
    }
    var m = f.who ? findTeamMember(f.who) : null;
    var live = m && liveIdx[f.who] === i && (m.state === "working" || m.state === "waiting");
    html += '<div class="tp-feed-item state-' + f.state + (live ? " live" : "") + (f.who ? "" : " from-you") + '">' +
      '<span class="tp-feed-time">' + feedTime(f.ts) + "</span>" +
      '<span class="tp-feed-icon">' + (m ? nodeIcon(m) : f.who ? iconFor(f.who) : "\uD83D\uDE0A") + "</span>" +
      '<span class="tp-feed-text"><b>' + escapeHtml(f.label) + "</b> " + escapeHtml(f.text || TP_STATE_LABELS[f.state] || f.state) + "</span></div>";
  }
  tpFeedEl.innerHTML = html;
}

function renderTeamPanel() {
  if (!team) return;
  renderTeamGraph();

  // Small member chips
  tpChipsEl.innerHTML = "";
  team.members.forEach(function (m) {
    var chip = document.createElement("span");
    chip.className = "tp-chip state-" + m.state + " role-" + m.role;
    chip.title = memberLabel(m) + " · " + (TP_ROLE_LABELS[m.role] || m.role) + " · " + (TP_STATE_LABELS[m.state] || m.state) +
      (m.detail ? " – " + m.detail : "");
    chip.textContent = nodeIcon(m) + " " + memberLabel(m);
    if (m.role === "remote") chip.onclick = function () { showAgentCard(m.name); };
    tpChipsEl.appendChild(chip);
  });

  // Activity list: everything that happened in this conversation, newest first
  renderTeamFeed();

  // Overall status
  var waiting = team.members.some(function (m) { return m.state === "waiting"; });
  var anyDone = team.members.some(function (m) { return m.state === "done" || m.state === "blocked"; });
  var status = waiting ? ["waiting", "✋ Needs you"]
    : team.running ? ["running", "● Running"]
    : anyDone ? ["finished", "✓ Finished"] : ["idle", "Idle"];
  tpStatusEl.className = "tp-status tp-status-" + status[0];
  tpStatusEl.textContent = status[1];

  // Counters
  var s = team.stats, parts = [];
  if (s.handoff) parts.push("↪ " + s.handoff + (s.handoff === 1 ? " handoff" : " handoffs"));
  if (s.delegate) parts.push("🛠 " + s.delegate + (s.delegate === 1 ? " worker call" : " worker calls"));
  if (s.spawn) parts.push("✨ " + s.spawn + (s.spawn === 1 ? " specialist" : " specialists"));
  if (s.external) parts.push("🌐 " + s.external + (s.external === 1 ? " external call" : " external calls"));
  tpStatsEl.textContent = parts.join("  ·  ");
  tpStatsEl.hidden = !parts.length;

  // Your decisions on approval cards in this request
  var apSection = document.getElementById("tp-approvals-section");
  var apList = document.getElementById("tp-approvals");
  apSection.hidden = !team.approvals.length;
  apList.innerHTML = "";
  team.approvals.forEach(function (a) {
    var d = a.decision === true ? ["approved", "✅ Approved"]
      : a.decision === false ? ["rejected", "⛔ Rejected"]
      : a.decision === "skipped" ? ["skipped", "⏭ Not answered"]
      : ["pending", "⏳ Waiting for you"];
    var li = document.createElement("li");
    li.className = "tp-approval " + d[0];
    li.innerHTML = '<span class="tp-approval-state">' + d[1] + "</span>" +
      '<span class="tp-approval-hint">' + escapeHtml(a.hint) + "</span>";
    apList.appendChild(li);
  });

  // Plan: a step is marked with the state of the worker it names.
  tpPlanSection.hidden = !team.plan.length;
  tpPlanEl.innerHTML = "";
  team.plan.forEach(function (step) {
    var li = document.createElement("li");
    var lower = step.toLowerCase();
    var worker = team.members.find(function (m) {
      return m.role !== "lead" && (lower.indexOf(m.name) >= 0 || lower.indexOf(m.name.replace(/_/g, " ")) >= 0);
    });
    if (worker) li.className = "plan-" + worker.state;
    li.textContent = step;
    tpPlanEl.appendChild(li);
  });

  // Shared board (Peer Team): newest note first.
  tpBoardSection.hidden = !team.board.length;
  tpBoardCountEl.textContent = team.board.length ? "(" + team.board.length + ")" : "";
  tpBoardEl.innerHTML = "";
  team.board.slice().reverse().forEach(function (n) {
    var li = document.createElement("li");
    li.innerHTML =
      '<span class="tp-board-author">' + iconFor(n.author) + " " + escapeHtml(memberLabel({ name: n.author })) + "</span>" +
      '<span class="tp-board-note">' + escapeHtml(n.note) + "</span>";
    tpBoardEl.appendChild(li);
  });
}

// ── Team controls (Level 3-5) ───────────────────────────────

function loadTeamSettings(defaults) {
  teamDefaults = defaults;
  var saved = {};
  try { saved = JSON.parse(localStorage.getItem(TEAM_SETTINGS_KEY) || "{}"); } catch (e) {}
  teamSettings = Object.assign({}, teamDefaults, saved);
  renderTeamControls();
}

function saveTeamSettings() {
  localStorage.setItem(TEAM_SETTINGS_KEY, JSON.stringify(teamSettings));
}

function resetTeamSettings() {
  teamSettings = Object.assign({}, teamDefaults);
  saveTeamSettings();
  renderTeamControls();
}

/** Settings to send with a message (session-state delta, validated by the server). */
function teamSettingsPayload() {
  // Always sent: the knowledge curator setting applies to every agent.
  return teamSettings;
}

function renderTeamControls() {
  document.querySelectorAll(".mode-switch").forEach(function (sw) {
    sw.querySelectorAll("button").forEach(function (b) {
      b.classList.toggle("active", teamSettings[sw.dataset.setting] === b.dataset.mode);
    });
  });
  document.querySelectorAll('.team-controls input[type="number"]').forEach(function (inp) {
    if (teamSettings[inp.dataset.setting] !== undefined) inp.value = teamSettings[inp.dataset.setting];
  });
  var tools = teamSettings.team_spawn_tools || [];
  document.querySelectorAll(".team-controls input[data-tool]").forEach(function (cb) {
    cb.checked = tools.indexOf(cb.dataset.tool) >= 0;
  });
  updateCuratorHelp();
}

(function initTeamControls() {
  document.querySelectorAll(".mode-switch button").forEach(function (b) {
    b.addEventListener("click", function () {
      teamSettings[b.parentElement.dataset.setting] = b.dataset.mode;
      saveTeamSettings();
      renderTeamControls();
    });
  });
  document.querySelectorAll('.team-controls input[type="number"]').forEach(function (inp) {
    inp.addEventListener("change", function () {
      var v = parseInt(inp.value, 10);
      var min = parseInt(inp.min, 10), max = parseInt(inp.max, 10);
      if (isNaN(v)) v = teamDefaults[inp.dataset.setting];
      teamSettings[inp.dataset.setting] = Math.max(min, Math.min(max, v));
      saveTeamSettings();
      renderTeamControls();
    });
  });
  document.querySelectorAll(".team-controls input[data-tool]").forEach(function (cb) {
    cb.addEventListener("change", function () {
      teamSettings.team_spawn_tools = Array.from(
        document.querySelectorAll(".team-controls input[data-tool]:checked")
      ).map(function (c) { return c.dataset.tool; });
      saveTeamSettings();
    });
  });
})();

// ── Session tabs ────────────────────────────────────────────
//
// Every conversation is its own ADK session on the server (SQLite locally, Agent
// Runtime on Cloud Run). The tabs remember which ones are open (localStorage);
// switching the agent or opening a new conversation never deletes anything.
// 🕘 lists all conversations, including closed tabs.

var TABS_KEY = "chatTabs";
var tabsBarEl = document.getElementById("session-tabs");
var tabsScrollEl = document.getElementById("tabs-scroll");
var sessionHistoryEl = document.getElementById("session-history");
var tabState = loadTabState();   // { tabs: [{agent_id, session_id, title, used}], active }
// Session ids we asked the server to open, in order (null = new / latest). The server
// answers in the same order, so each "agent_ready" belongs to the first entry.
var pendingOpens = [];

function loadTabState() {
  try {
    var st = JSON.parse(localStorage.getItem(TABS_KEY) || "{}");
    return { tabs: Array.isArray(st.tabs) ? st.tabs : [], active: st.active || null };
  } catch (e) {
    return { tabs: [], active: null };
  }
}

function saveTabState() {
  localStorage.setItem(TABS_KEY, JSON.stringify(tabState));
}

function activeTab() {
  return tabState.tabs.find(function (t) { return t.session_id === tabState.active; }) || null;
}

function latestTabFor(agentId) {
  return tabState.tabs
    .filter(function (t) { return t.agent_id === agentId; })
    .sort(function (a, b) { return (b.used || 0) - (a.used || 0); })[0] || null;
}

/** Open a conversation: an existing session id, or null for a new one. */
function openTab(agentId, sessionId) {
  if (!ws || ws.readyState !== WebSocket.OPEN || !agentId) return;
  if (isRunning) { flashTabs(); return; }
  closeSessionHistory();
  pendingOpens.push(sessionId || null);
  ws.send(JSON.stringify({ action: "open_session", agent_id: agentId, session_id: sessionId || null }));
}

function newSessionTab() {
  openTab(selectedAgentId || defaultAgentId, null);
}

function closeTab(sessionId) {
  if (isRunning && sessionId === tabState.active) { flashTabs(); return; }
  var idx = tabState.tabs.findIndex(function (t) { return t.session_id === sessionId; });
  if (idx < 0) return;
  deleteIfEmpty(tabState.tabs[idx]);
  tabState.tabs.splice(idx, 1);
  saveTabState();
  if (sessionId === tabState.active) {
    var next = tabState.tabs[idx] || tabState.tabs[idx - 1];
    if (next) openTab(next.agent_id, next.session_id);
    else openTab(defaultAgentId, null);
  }
  renderTabs();
}

/** Close every tab except the active one (the sessions stay on the server, see 🕘). */
function closeOtherTabs() {
  tabState.tabs.forEach(function (t) { if (t.session_id !== tabState.active) deleteIfEmpty(t); });
  tabState.tabs = tabState.tabs.filter(function (t) { return t.session_id === tabState.active; });
  saveTabState();
  renderTabs();
}

/** A conversation without a single message of yours is not worth keeping: delete it. */
function deleteIfEmpty(tab) {
  if (tab.title) return;
  fetch("/api/v1/sessions?agent_id=" + encodeURIComponent(tab.agent_id) +
    "&session_id=" + encodeURIComponent(tab.session_id), { method: "DELETE" })
    .catch(function (e) { console.error("Failed to delete empty session:", e); });
}

function flashTabs() {
  tabsBarEl.classList.add("busy");
  tabsBarEl.title = "Wait until the agent has answered";
  setTimeout(function () { tabsBarEl.classList.remove("busy"); tabsBarEl.title = ""; }, 700);
}

function setTabTitleIfEmpty(text) {
  var tab = activeTab();
  if (!tab || tab.title || !text) return;
  tab.title = text.trim().slice(0, 60);
  saveTabState();
  renderTabs();
}

function tabLabel(tab) {
  var meta = agents.find(function (a) { return a.id === tab.agent_id; });
  return tab.title || ((meta ? meta.label : tab.agent_id) + " · new");
}

function renderTabs() {
  updateAgentSessions();
  tabsScrollEl.innerHTML = "";
  document.getElementById("tab-close-others").hidden = tabState.tabs.length < 2;
  tabState.tabs.forEach(function (tab) {
    var meta = agents.find(function (a) { return a.id === tab.agent_id; });
    var el = document.createElement("div");
    el.className = "session-tab" + (tab.session_id === tabState.active ? " active" : "");
    el.title = (meta ? meta.label : tab.agent_id) + (tab.title ? " – " + tab.title : "");
    el.innerHTML =
      '<span class="tab-icon">' + (meta ? meta.icon : "🤖") + "</span>" +
      '<span class="tab-label">' + escapeHtml(tabLabel(tab)) + "</span>" +
      '<button class="tab-close" title="Close tab (the conversation is kept, see 🕒)">&times;</button>';
    el.onclick = function () {
      if (tab.session_id !== tabState.active) openTab(tab.agent_id, tab.session_id);
    };
    el.querySelector(".tab-close").onclick = function (e) {
      e.stopPropagation();
      closeTab(tab.session_id);
    };
    tabsScrollEl.appendChild(el);
    if (tab.session_id === tabState.active) {
      setTimeout(function () { el.scrollIntoView({ block: "nearest", inline: "nearest" }); }, 0);
    }
  });
}

/** The server opened a session: update the tabs and show its conversation. */
function onSessionOpened(data) {
  // An id that no longer exists (deleted, or IN_MEMORY after a restart) came back as a new session.
  var requested = pendingOpens.length ? pendingOpens.shift() : null;
  if (requested && requested !== data.session_id) {
    tabState.tabs = tabState.tabs.filter(function (t) { return t.session_id !== requested; });
  }

  currentSessionId = data.session_id;
  sessionIdEl.textContent = "Session: " + data.session_id.slice(0, 8);
  sessionIdEl.title = data.session_id;

  var tab = tabState.tabs.find(function (t) { return t.session_id === data.session_id; });
  if (!tab) {
    tab = { agent_id: data.agent_id, session_id: data.session_id, title: "" };
    tabState.tabs.push(tab);
  }
  if (data.title) tab.title = data.title;
  tab.used = Date.now();
  tabState.active = data.session_id;
  saveTabState();
  renderTabs();

  highlightAgent(data.agent_id);
  replayHistory(data.history || [], data.agent_id);
  loadInspector(data.agent_id, data.session_id);
  if (panelArtifacts.style.display !== "none") loadArtifacts();
}

/**
 * The agent's fixed introduction (agent_repo/intros.py): what it can do and how it is
 * organized. Shown by the browser at the top of every conversation – no LLM call, no
 * tokens, and not part of the session (so not part of the model's context either).
 */
function showIntro(agentId) {
  var meta = agents.find(function (a) { return a.id === agentId; });
  if (!meta || !meta.intro) return;
  var name = (meta.level || meta.external) ? meta.label : meta.label + " Agent";
  var el = appendMessage("agent", name, meta.intro, agentId);
  el.classList.add("intro");
  el.title = "Fixed introduction \u2013 shown without an LLM call";
}

/** Rebuild the chat (and the team overview) from a stored session. */
function replayHistory(messages, agentId) {
  chatContainer.innerHTML = "";
  currentAgentBubble = null;
  // Older sessions start with an introduction written by the LLM (its prompt is hidden);
  // all others get the fixed one.
  var llmIntro = messages.length && messages[0].type !== "user";
  if (llmIntro) teamRunStarted(true, null);
  else showIntro(agentId || selectedAgentId);
  messages.forEach(function (m) {
    if (m.type === "user") {
      appendMessage("user", "You", m.content);
      teamRunEnded();
      teamRunStarted(true, m.content);
      currentAgentBubble = null;
      return;
    }
    if (m.type === "confirm") {
      var el = appendConfirmation(m);
      var answered = (m.answered !== null && m.answered !== undefined) ? m.answered : null;
      if (answered !== null) markConfirmation(el, answered);
      recordApproval(m.id, m.content, answered);
      currentAgentBubble = null;
      return;
    }
    handleServerMessage(m);
  });
  teamRunEnded();
  currentAgentBubble = null;
  typingEl.classList.remove("visible");
  sendBtn.disabled = false;
  userInput.disabled = false;
  chatContainer.scrollTop = chatContainer.scrollHeight;
}

// ── All conversations (🕘) ──────────────────────────────────

async function toggleSessionHistory() {
  if (!sessionHistoryEl.hidden) { closeSessionHistory(); return; }
  sessionHistoryEl.hidden = false;
  sessionHistoryEl.innerHTML = '<p class="sh-empty">Loading…</p>';
  var sessions = [];
  try {
    sessions = (await (await fetch("/api/v1/sessions")).json()).sessions || [];
  } catch (e) {
    console.error("Failed to load sessions:", e);
  }
  renderSessionHistory(sessions);
}

function closeSessionHistory() {
  sessionHistoryEl.hidden = true;
}

function renderSessionHistory(sessions) {
  var seen = {};
  sessions = sessions.filter(function (x) { return !seen[x.session_id] && (seen[x.session_id] = true); });
  var openIds = tabState.tabs.map(function (t) { return t.session_id; });
  var open = sessions.filter(function (x) { return openIds.indexOf(x.session_id) >= 0; });
  // Closed conversations without any message of yours are not listed.
  var closed = sessions.filter(function (x) { return openIds.indexOf(x.session_id) < 0 && x.title; });
  sessionHistoryEl.innerHTML = '<div class="sh-title">All conversations</div>';
  addHistorySection("Open tabs", null, open);
  addHistorySection("Closed \u2013 kept on the server",
    "Closing a tab only hides it. Click to reopen, \uD83D\uDDD1 deletes for good.", closed);
  if (closed.length) {
    var bulk = document.createElement("button");
    bulk.className = "sh-bulk";
    bulk.textContent = "\uD83D\uDDD1 Delete all " + closed.length + " closed conversations";
    bulk.onclick = function (e) { e.stopPropagation(); deleteClosedSessions(closed); };
    sessionHistoryEl.appendChild(bulk);
  }
}

function addHistorySection(title, hint, list) {
  var head = document.createElement("div");
  head.className = "sh-section";
  head.textContent = title + " (" + list.length + ")";
  sessionHistoryEl.appendChild(head);
  if (hint) {
    var p = document.createElement("div");
    p.className = "sh-hint";
    p.textContent = hint;
    sessionHistoryEl.appendChild(p);
  }
  list.forEach(function (s) {
    var meta = agents.find(function (a) { return a.id === s.agent_id; });
    var when = s.last_update_time ? formatTimestamp(new Date(s.last_update_time * 1000).toISOString()) : "";
    var row = document.createElement("div");
    row.className = "sh-row" + (s.session_id === tabState.active ? " active" : "");
    row.innerHTML =
      '<span class="sh-icon">' + (meta ? meta.icon : "\uD83E\uDD16") + "</span>" +
      '<div class="sh-info">' +
        '<div class="sh-name">' + escapeHtml(s.title || "(no messages yet)") + "</div>" +
        '<div class="sh-meta">' + escapeHtml((meta ? meta.label : s.agent_id) + " \u00B7 " + when) + "</div>" +
      "</div>" +
      '<button class="sh-delete" title="Delete this conversation for good">\uD83D\uDDD1</button>';
    row.onclick = function () { openTab(s.agent_id, s.session_id); };
    row.querySelector(".sh-delete").onclick = function (e) {
      e.stopPropagation();
      deleteSession(s);
    };
    sessionHistoryEl.appendChild(row);
  });
}

/** DELETE one conversation; resolves to an error message, or null if it is gone. */
async function deleteSessionOnServer(s) {
  try {
    var res = await fetch("/api/v1/sessions?agent_id=" + encodeURIComponent(s.agent_id) +
      "&session_id=" + encodeURIComponent(s.session_id), { method: "DELETE" });
    var body = await res.json().catch(function () { return {}; });
    return res.ok && body.status !== "error" ? null : (body.message || "HTTP " + res.status);
  } catch (e) {
    return String(e);
  }
}

async function deleteClosedSessions(list) {
  if (!confirm("Delete " + list.length + " closed conversations for good?")) return;
  var errors = (await Promise.all(list.map(deleteSessionOnServer))).filter(Boolean);
  if (errors.length) alert(errors.length + " of " + list.length + " conversations could not be deleted:\n" + errors[0]);
  sessionHistoryEl.hidden = true;
  toggleSessionHistory();
}

async function deleteSession(s) {
  if (isRunning && s.session_id === tabState.active) { flashTabs(); return; }
  if (!confirm("Delete this conversation for good?")) return;
  var error = await deleteSessionOnServer(s);
  if (error) alert("Could not delete the conversation:\n" + error);
  else if (tabState.tabs.some(function (t) { return t.session_id === s.session_id; })) closeTab(s.session_id);
  sessionHistoryEl.hidden = true;
  toggleSessionHistory();
}

document.addEventListener("click", function (e) {
  if (!sessionHistoryEl.hidden && !e.target.closest(".tab-history-wrap")) closeSessionHistory();
});

// ── Agent card of an external A2A agent ─────────────────────

var cardModal = document.getElementById("card-modal");
var cardContentEl = document.getElementById("card-content");

function safeUrl(url) {
  return /^https?:\/\//i.test(url || "") ? url : null;
}

async function showAgentCard(agentId) {
  cardModal.classList.add("visible");
  cardContentEl.innerHTML = '<p class="card-loading">Loading the agent card…</p>';
  var entry = null;
  try {
    var data = await (await fetch("/api/v1/external-agents")).json();
    entry = (data.agents || []).find(function (a) { return a.id === agentId; });
  } catch (e) {
    console.error("Failed to load agent card:", e);
  }
  if (!entry) {
    cardContentEl.innerHTML = '<p class="card-loading">Unknown external agent.</p>';
    return;
  }
  renderAgentCard(entry);
}

function closeAgentCard() {
  cardModal.classList.remove("visible");
}

function renderAgentCard(entry) {
  var card = entry.card || {};
  var provider = card.provider || {};
  var caps = card.capabilities || {};
  var status = entry.online
    ? '<span class="card-status online">● online</span>'
    : '<span class="card-status offline">● offline</span>';
  var rows = [
    ["Endpoint", card.url],
    ["Transport", card.preferredTransport],
    ["A2A protocol", card.protocolVersion],
    ["Agent version", card.version],
    ["Streaming", caps.streaming === undefined ? null : (caps.streaming ? "yes" : "no")],
    ["Input", (card.defaultInputModes || []).join(", ")],
    ["Output", (card.defaultOutputModes || []).join(", ")],
    ["Authentication", entry.online ? ((card.security && card.security.length) ? "required" : "none (public)") : null],
  ].filter(function (r) { return r[1]; });
  var skills = (card.skills || []).map(function (sk) {
    var tags = (sk.tags || []).map(function (t) { return '<span class="tp-tool">' + escapeHtml(t) + "</span>"; }).join("");
    return '<div class="card-skill">' +
      '<div class="card-skill-name">' + escapeHtml(sk.name || sk.id) + " <code>" + escapeHtml(sk.id || "") + "</code></div>" +
      '<div class="card-skill-desc">' + escapeHtml(sk.description || "") + "</div>" +
      (tags ? '<div class="tp-tools">' + tags + "</div>" : "") +
      "</div>";
  }).join("");
  var links = [];
  if (safeUrl(entry.card_url)) links.push('<a href="' + escapeHtml(entry.card_url) + '" target="_blank" rel="noopener">Raw agent card (JSON) ↗</a>');
  if (safeUrl(card.documentationUrl)) links.push('<a href="' + escapeHtml(card.documentationUrl) + '" target="_blank" rel="noopener">Documentation ↗</a>');
  if (safeUrl(provider.url)) links.push('<a href="' + escapeHtml(provider.url) + '" target="_blank" rel="noopener">' + escapeHtml(provider.organization || "Provider") + " ↗</a>");

  cardContentEl.innerHTML =
    '<div class="card-eyebrow">🌐 External agent · A2A agent card</div>' +
    '<div class="card-head"><h2>' + escapeHtml(card.name || entry.label) + "</h2>" + status + "</div>" +
    '<div class="card-provider">by ' + escapeHtml(provider.organization || entry.provider) + "</div>" +
    (entry.online ? "" : '<p class="card-note">Could not load the card: ' + escapeHtml(entry.error || "") + "</p>") +
    (card.description ? '<p class="card-desc">' + escapeHtml(card.description) + "</p>" : "") +
    '<p class="card-note">⚠️ ' + escapeHtml(entry.note) + "</p>" +
    (rows.length ? '<table class="card-facts">' + rows.map(function (r) {
      return "<tr><th>" + escapeHtml(r[0]) + "</th><td>" + escapeHtml(String(r[1])) + "</td></tr>";
    }).join("") + "</table>" : "") +
    (skills ? '<h3 class="card-h3">Skills</h3>' + skills : "") +
    '<div class="card-links">' + links.join(" · ") + "</div>";
}

document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") { closeAgentCard(); closeSessionHistory(); }
});

// ── Topology: the real ADK agent tree ───────────────────────
//
// Read from the live agent objects (GET /api/v1/topology), so it always matches the code:
// sub-agents (transfer), workflow steps, AgentTools, tools, guards and external A2A agents.

var topoModal = document.getElementById("topo-modal");
var topoContentEl = document.getElementById("topo-content");
var topoBox = topoModal.querySelector(".topo-box");
// The wheel scrolls the dialog also when the pointer is on the dark backdrop around it.
topoModal.addEventListener("wheel", function (e) {
  if (topoBox.contains(e.target)) return;
  e.preventDefault();
  topoBox.scrollTop += e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
}, { passive: false });

var TOPO_EDGES = {
  transfer:   ["↪", "Sub-agents", "transfer_to_agent – the sub-agent takes over the conversation"],
  sequential: ["→", "SequentialAgent steps", "run one after the other, in this order"],
  parallel:   ["⇉", "ParallelAgent branches", "run at the same time"],
  loop:       ["🔁", "LoopAgent steps", "repeat until exit_loop or the max. rounds"],
  tool:       ["🛠", "AgentTools", "called like a function – the result returns to the caller"],
  a2a:        ["\uD83C\uDF10", "External agent (A2A)", "another organisation, outside this app"],
  graph:      ["\uD83D\uDD78", "Graph nodes", "nodes of the Workflow \u2013 they run when an edge into them fires (edges listed above)"],
  run_node:   ["\u2699\uFE0F", "Child nodes (ctx.run_node)", "run by the orchestrator\u2019s code \u2013 order, loops and parallelism decided at runtime"],
  route:      ["\uD83D\uDD00", "Routed agents", "the routing function picks ONE of them per request (failover on error)"],
};

var TOPO_TYPE_ICONS = {
  SequentialAgent: "→", ParallelAgent: "⇉", LoopAgent: "🔁",
  RemoteA2aAgent: "🌐",
};

async function showTopology() {
  var agentId = selectedAgentId || defaultAgentId;
  topoModal.classList.add("visible");
  topoBox.scrollTop = 0;
  topoBox.focus({ preventScroll: true });  // arrow keys / PageDown / Space scroll the dialog
  topoContentEl.innerHTML = '<p class="card-loading">Reading the agent tree…</p>';
  try {
    var data = await (await fetch("/api/v1/topology?agent_id=" + encodeURIComponent(agentId))).json();
    if (data.error) throw new Error(data.error);
    renderTopology(agentId, data.root);
  } catch (e) {
    topoContentEl.innerHTML = '<p class="card-loading">Could not load the topology: ' + escapeHtml(String(e.message || e)) + "</p>";
  }
}

function closeTopology() {
  if (!topoModal.classList.contains("visible")) return;
  topoModal.classList.remove("visible");
  if (document.activeElement && topoModal.contains(document.activeElement)) document.activeElement.blur();
}

function topoCount(node, acc) {
  acc.agents += 1;
  if (node.model) acc.llm += 1;
  if (node.external) acc.external += 1;
  acc.tools += node.tools.length;
  node.children.forEach(function (c) { topoCount(c.node, acc); });
  return acc;
}

function renderTopology(agentId, root) {
  var meta = agents.find(function (a) { return a.id === agentId; }) || {};
  var n = topoCount(root, { agents: 0, llm: 0, external: 0, tools: 0 });
  var legend = Object.keys(TOPO_EDGES).map(function (k) {
    var e = TOPO_EDGES[k];
    return '<span class="topo-legend-item edge-' + k + '"><b>' + e[0] + " " + escapeHtml(e[1]) + "</b> " + escapeHtml(e[2]) + "</span>";
  }).join("");
  topoContentEl.innerHTML =
    '<div class="card-eyebrow">🗺 Topology · read from the live ADK agent objects</div>' +
    '<div class="card-head"><h2>' + escapeHtml((meta.icon || "") + " " + (meta.label || agentId)) + "</h2></div>" +
    '<div class="card-provider">' + n.agents + " agents · " + n.llm + " with an LLM · " + n.tools + " tools" +
      (n.external ? " · " + n.external + " external (A2A)" : "") + "</div>" +
    '<details class="topo-legend"><summary>Legend</summary>' + legend +
      '<span class="topo-legend-item"><b>🛡 guard</b> callback that runs before/after the agent or its tools (limits, approvals, resets)</span>' +
      '<span class="topo-legend-item"><b>⇄ transfers to</b> agents this one may hand the conversation to</span></details>' +
    '<div class="topo-tree">' + topoNodeHtml(root, true) + "</div>";
}

function topoNodeHtml(node, isRoot) {
  var icon = TOPO_TYPE_ICONS[node.type] || (node.model ? iconFor(node.name)
    : node.type === "FunctionNode" ? "\u0192" : node.type === "JoinNode" ? "\u22C8" : node.type === "Workflow" ? "\uD83D\uDD78" : "\u2699\uFE0F");
  var chips = '<span class="topo-type">' + escapeHtml(node.type) + "</span>";
  if (node.model) chips += '<span class="topo-model">' + escapeHtml(node.model) + "</span>";
  if (node.max_iterations) chips += '<span class="topo-model">max. ' + node.max_iterations + " rounds</span>";
  if (node.output_key) chips += '<span class="topo-model">output_key: ' + escapeHtml(node.output_key) + "</span>";
  if (node.output_schema) chips += '<span class="topo-model">output_schema: ' + escapeHtml(node.output_schema) + "</span>";

  var tools = node.tools.map(function (t) {
    return '<span class="topo-tool" title="' + escapeHtml(t.note || "") + '">🔧 ' + escapeHtml(t.name) + "</span>";
  }).join("");
  var guards = node.callbacks.map(function (c) {
    return '<span class="topo-guard" title="' + escapeHtml(c.hook) + '">🛡 ' + escapeHtml(c.name) + "</span>";
  }).join("");
  var graphEdges = (node.graph_edges && node.graph_edges.length)
    ? '<div class="topo-graph-edges"><b>Edges</b>' + node.graph_edges.map(function (e) {
        return '<div class="topo-graph-edge"><code>' + escapeHtml(e.from) + "</code> " +
          (e.dynamic ? '\u2014<span class="topo-route">run_node</span>\u2192 ' : e.route ? '\u2014<span class="topo-route">' + escapeHtml(e.route) + "</span>\u2192 " : "\u2192 ") +
          "<code>" + escapeHtml(e.to) + "</code></div>";
      }).join("") + "</div>"
    : "";
  var transfers = (node.transfers_to && node.transfers_to.length)
    ? '<div class="topo-transfers">⇄ transfers to: ' + node.transfers_to.map(escapeHtml).join(", ") + "</div>"
    : "";
  var external = node.external
    ? '<div class="topo-desc">' + escapeHtml(node.provider || "") +
      ' · <a href="#" onclick="closeTopology(); showAgentCard(\'' + escapeHtml(node.name) + '\'); return false;">agent card</a></div>'
    : "";

  var html =
    '<div class="topo-node' + (isRoot ? " root" : "") + (node.external ? " external" : "") + '">' +
      '<div class="topo-title"><span class="topo-icon">' + icon + "</span>" +
        "<b>" + escapeHtml(node.label || node.name) + "</b>" + chips + "</div>" +
      (node.description && !node.external ? '<div class="topo-desc">' + escapeHtml(node.description) + "</div>" : "") +
      external +
      (tools || guards ? '<div class="topo-chips">' + tools + guards + "</div>" : "") +
      transfers + graphEdges +
    "</div>";

  // Children grouped by edge type (sub-agents, steps, AgentTools, A2A).
  var groups = [];
  node.children.forEach(function (c) {
    var last = groups[groups.length - 1];
    if (last && last.edge === c.edge) last.items.push(c);
    else groups.push({ edge: c.edge, items: [c] });
  });
  groups.forEach(function (g) {
    var e = TOPO_EDGES[g.edge] || ["", g.edge, ""];
    html += '<div class="topo-group edge-' + g.edge + '">' +
      '<div class="topo-edge"><b>' + e[0] + " " + escapeHtml(e[1]) + "</b> " + escapeHtml(e[2]) + "</div>" +
      '<ul class="topo-children">' + g.items.map(function (c) {
        var order = (g.edge === "sequential" || g.edge === "loop") ? '<span class="topo-order">' + c.order + "</span>" : "";
        return "<li>" + order + topoNodeHtml(c.node, false) + "</li>";
      }).join("") + "</ul></div>";
  });
  return html;
}

document.addEventListener("keydown", function (e) {
  if (e.key === "Escape") closeTopology();
});

// ── Inspector (bottom drawer): events, state, session, timeline ──
//
// The raw view of the open session. It loads the stored session from
// GET /api/v1/inspect (events, state, metadata), receives every new event live
// ("inspect" messages) and reloads the full session when a run is done.

var INSP_KEY = "inspector";
var INSP_KINDS = ["text", "call", "result", "transfer", "state", "approval", "artifact", "file", "thought", "error"];
var inspEl = document.getElementById("inspector");
var inspListEl = document.getElementById("insp-event-list");
var insp = {
  open: false, height: 300, tab: "events",
  agentId: null, sessionId: null,
  events: [], state: {}, session: {}, changedKeys: [],
  expanded: {}, kinds: {}, author: "", q: "", stateQ: "", request: "",
};

(function initInspector() {
  try { Object.assign(insp, JSON.parse(localStorage.getItem(INSP_KEY) || "{}")); } catch (e) {}
  insp.expanded = {};
  INSP_KINDS.forEach(function (k) { if (insp.kinds[k] === undefined) insp.kinds[k] = true; });

  document.getElementById("insp-kinds").innerHTML = INSP_KINDS.map(function (k) {
    return '<button class="insp-kind kind-' + k + '" data-kind="' + k + '">' + k + "</button>";
  }).join("");
  document.querySelectorAll(".insp-kind").forEach(function (b) {
    b.onclick = function () { insp.kinds[b.dataset.kind] = !insp.kinds[b.dataset.kind]; saveInspector(); renderInspector(); };
  });
  document.querySelectorAll("#insp-tabs button").forEach(function (b) {
    b.onclick = function () { insp.tab = b.dataset.itab; if (!insp.open) insp.open = true; saveInspector(); applyInspectorLayout(); renderInspector(); };
  });
  document.getElementById("insp-search").oninput = function (e) { insp.q = e.target.value.toLowerCase(); renderInspectorEvents(); };
  document.getElementById("insp-author").onchange = function (e) { insp.author = e.target.value; renderInspectorEvents(); };
  document.getElementById("insp-state-search").oninput = function (e) { insp.stateQ = e.target.value.toLowerCase(); renderInspectorState(); };
  document.getElementById("insp-request").onchange = function (e) { insp.request = e.target.value; renderInspectorTimeline(); };

  // Drag the top edge to resize
  var handle = document.getElementById("insp-resize"), dragging = false;
  handle.addEventListener("mousedown", function (e) { e.preventDefault(); dragging = true; document.body.style.cursor = "row-resize"; });
  document.addEventListener("mousemove", function (e) {
    if (!dragging) return;
    insp.height = Math.max(140, Math.min(window.innerHeight - 160, window.innerHeight - e.clientY));
    insp.open = true;
    applyInspectorLayout();
  });
  document.addEventListener("mouseup", function () {
    if (!dragging) return;
    dragging = false; document.body.style.cursor = ""; saveInspector();
  });
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey && (e.key === "`" || e.code === "Backquote")) || (e.altKey && (e.key === "i" || e.key === "I"))) {
      e.preventDefault();
      toggleInspector();
    }
  });
  applyInspectorLayout();
})();

function saveInspector() {
  localStorage.setItem(INSP_KEY, JSON.stringify({ open: insp.open, height: insp.height, tab: insp.tab, kinds: insp.kinds }));
}

function toggleInspector() {
  insp.open = !insp.open;
  saveInspector();
  applyInspectorLayout();
  if (insp.open) renderInspector();
}

function applyInspectorLayout() {
  inspEl.classList.toggle("open", insp.open);
  document.getElementById("insp-body").style.height = insp.open ? insp.height + "px" : "0px";
  document.getElementById("insp-caret").innerHTML = insp.open ? "&#9660;" : "&#9650;";
  document.querySelectorAll("#insp-tabs button").forEach(function (b) {
    b.classList.toggle("active", b.dataset.itab === insp.tab);
  });
  document.querySelectorAll(".insp-pane").forEach(function (p) { p.hidden = p.dataset.pane !== insp.tab; });
}

/** Load the stored session (called when a tab opens and when a run is done). */
async function loadInspector(agentId, sessionId) {
  if (insp.sessionId !== sessionId) {  // another session: never show the old one's data
    insp.events = []; insp.state = {}; insp.session = {}; insp.changedKeys = [];
  }
  insp.agentId = agentId;
  insp.sessionId = sessionId;
  try {
    var data = await (await fetch("/api/v1/inspect?agent_id=" + encodeURIComponent(agentId) +
      "&session_id=" + encodeURIComponent(sessionId))).json();
    if (insp.sessionId !== sessionId) return;  // another tab was opened meanwhile
    if (!data.error) {
      insp.events = data.events || [];
      insp.state = data.state || {};
      insp.session = data.session || {};
      insp.changedKeys = changedInLastRequest();
    }
  } catch (e) {
    console.error("Inspector load failed:", e);
  }
  renderInspector();
}

function refreshInspector() {
  if (insp.agentId && insp.sessionId) loadInspector(insp.agentId, insp.sessionId);
}

/** A live event from the running request. */
function onInspectEvent(ev) {
  if (!ev || insp.events.some(function (e) { return e.id === ev.id; })) return;
  insp.events.push(ev);
  if (ev.state_delta) {
    Object.keys(ev.state_delta).forEach(function (k) { insp.state[k] = ev.state_delta[k]; });
    insp.changedKeys = changedInLastRequest();
  }
  renderInspector();
}

function requestIds() {
  return insp.events.map(function (e) { return e.invocation_id; })
    .filter(function (id, i, arr) { return id && arr.indexOf(id) === i; });
}

function changedInLastRequest() {
  var ids = requestIds(), last = ids[ids.length - 1], keys = [];
  insp.events.forEach(function (e) {
    if (e.invocation_id === last && e.state_delta) {
      Object.keys(e.state_delta).forEach(function (k) { if (keys.indexOf(k) < 0) keys.push(k); });
    }
  });
  return keys;
}

function fmtTime(ts) {
  var d = new Date(ts * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }) +
    "." + String(d.getMilliseconds()).padStart(3, "0");
}

function eventSummary(e) {
  var bits = [];
  if (e.text) bits.push(e.text.replace(/\s+/g, " ").slice(0, 140));
  (e.function_calls || []).forEach(function (c) {
    var args = c.args && Object.keys(c.args).length ? JSON.stringify(c.args).slice(0, 90) : "";
    bits.push("→ " + c.name + "(" + args + ")");
  });
  (e.function_responses || []).forEach(function (r) {
    bits.push("← " + r.name + ": " + JSON.stringify(r.response || {}).slice(0, 90));
  });
  if (e.transfer_to_agent) bits.push("↪ transfer to " + e.transfer_to_agent);
  if (e.state_delta) bits.push("state: " + Object.keys(e.state_delta).join(", "));
  if (e.artifact_delta) bits.push("artifact: " + Object.keys(e.artifact_delta).join(", "));
  if (e.files) bits.push("📎 " + e.files.join(", "));
  if (e.error) bits.push("⚠ " + e.error);
  return bits.join("  ·  ") || "(no content)";
}

function eventVisible(e) {
  if (insp.author && e.author !== insp.author) return false;
  if (!e.kinds.some(function (k) { return insp.kinds[k] !== false; })) return false;
  if (insp.q && JSON.stringify(e).toLowerCase().indexOf(insp.q) < 0) return false;
  return true;
}

function renderInspector() {
  var tokens = insp.events.reduce(function (n, e) { return n + ((e.usage && e.usage.total) || 0); }, 0);
  document.getElementById("insp-summary").textContent = insp.sessionId
    ? insp.events.length + " events · " + Object.keys(insp.state).length + " state keys · " + tokens.toLocaleString() + " tokens"
    : "";
  document.getElementById("insp-count-events").textContent = insp.events.length || "";
  document.getElementById("insp-count-state").textContent = Object.keys(insp.state).length || "";
  document.querySelectorAll(".insp-kind").forEach(function (b) { b.classList.toggle("off", insp.kinds[b.dataset.kind] === false); });
  if (!insp.open) return;
  if (insp.tab === "events") renderInspectorEvents();
  if (insp.tab === "state") renderInspectorState();
  if (insp.tab === "session") renderInspectorSession();
  if (insp.tab === "timeline") renderInspectorTimeline();
}

// ── Events ──────────────────────────────────────────────────

function renderInspectorEvents() {
  var authorSel = document.getElementById("insp-author");
  var authors = insp.events.map(function (e) { return e.author; })
    .filter(function (a, i, arr) { return arr.indexOf(a) === i; });
  if (insp.author && authors.indexOf(insp.author) < 0) insp.author = "";  // filter of another session
  authorSel.innerHTML = '<option value="">All agents</option>' + authors.map(function (a) {
    return '<option value="' + escapeHtml(a) + '"' + (a === insp.author ? " selected" : "") + ">" + escapeHtml(a) + "</option>";
  }).join("");

  var ids = requestIds(), html = "", lastInv = null, start = {};
  insp.events.forEach(function (e) { if (start[e.invocation_id] === undefined) start[e.invocation_id] = e.timestamp; });
  var shown = 0;
  insp.events.forEach(function (e) {
    if (!eventVisible(e)) return;
    shown += 1;
    if (e.invocation_id !== lastInv) {
      lastInv = e.invocation_id;
      var inv = insp.events.filter(function (x) { return x.invocation_id === e.invocation_id; });
      var tok = inv.reduce(function (n, x) { return n + ((x.usage && x.usage.total) || 0); }, 0);
      var dur = inv.length ? inv[inv.length - 1].timestamp - inv[0].timestamp : 0;
      html += '<div class="insp-inv">Request ' + (ids.indexOf(e.invocation_id) + 1) + " · " +
        escapeHtml(String(e.invocation_id || "").slice(0, 14)) + " · " + fmtTime(start[e.invocation_id]) +
        " · " + dur.toFixed(1) + " s · " + inv.length + " events · " + tok.toLocaleString() + " tokens</div>";
    }
    var open = !!insp.expanded[e.id];
    var badges = e.kinds.map(function (k) { return '<span class="insp-kind-badge kind-' + k + '">' + k + "</span>"; }).join("");
    var tok = e.usage && e.usage.total ? '<span class="insp-tok">' + e.usage.total + " tok</span>" : "";
    html += '<div class="insp-row' + (open ? " open" : "") + (e.author === "user" ? " from-user" : "") + '" data-id="' + escapeHtml(e.id) + '">' +
      '<span class="insp-time" title="' + escapeHtml(fmtTime(e.timestamp)) + '">+' + (e.timestamp - start[e.invocation_id]).toFixed(2) + "s</span>" +
      '<span class="insp-author">' + (e.author === "user" ? "😊" : iconFor(e.author)) + " " + escapeHtml(e.author) + "</span>" +
      '<span class="insp-badges">' + badges + "</span>" +
      '<span class="insp-sum">' + escapeHtml(eventSummary(e)) + "</span>" + tok +
      "</div>" +
      (open ? '<pre class="insp-json">' + escapeHtml(JSON.stringify(e, null, 2)) + "</pre>" : "");
  });
  if (!insp.events.length) html = '<p class="insp-empty">No events yet. Send a message – every ADK event of this session appears here.</p>';
  else if (!shown) html = '<p class="insp-empty">No event matches the filters.</p>';

  var atBottom = inspListEl.scrollHeight - inspListEl.scrollTop - inspListEl.clientHeight < 40;
  inspListEl.innerHTML = html;
  inspListEl.querySelectorAll(".insp-row").forEach(function (row) {
    row.onclick = function () { insp.expanded[row.dataset.id] = !insp.expanded[row.dataset.id]; renderInspectorEvents(); };
  });
  if (document.getElementById("insp-autoscroll").checked && atBottom) inspListEl.scrollTop = inspListEl.scrollHeight;
}

function exportInspectorEvents() {
  var lines = insp.events.map(function (e) { return JSON.stringify(e); }).join("\n");
  var a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines], { type: "application/x-ndjson" }));
  a.download = "session-" + (insp.sessionId || "events").slice(0, 8) + ".jsonl";
  a.click();
  setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
}

// ── State ───────────────────────────────────────────────────

function stateCategory(key) {
  if (key.indexOf("temp:") === 0) return ["temp", "temp: – this request only"];
  if (key.indexOf("user:") === 0) return ["user", "user: – all sessions of the user"];
  if (key.indexOf("app:") === 0) return ["app", "app: – all users of the app"];
  if (/^team_(max_|spawn_|handoff_mode|external_mode|okf_mode|okf_curator)/.test(key)) return ["settings", "your settings (sent with each message)"];
  return ["session", "session"];
}

function jsonTreeHtml(value, depth) {
  if (value === null || typeof value !== "object") {
    var cls = typeof value === "string" ? "str" : typeof value === "number" ? "num" : "lit";
    return '<span class="j-' + cls + '">' + escapeHtml(JSON.stringify(value)) + "</span>";
  }
  var isArr = Array.isArray(value), keys = Object.keys(value);
  if (!keys.length) return '<span class="j-lit">' + (isArr ? "[]" : "{}") + "</span>";
  var inner = keys.map(function (k) {
    return '<div class="j-item">' + (isArr ? "" : '<span class="j-key">' + escapeHtml(k) + ":</span> ") + jsonTreeHtml(value[k], depth + 1) + "</div>";
  }).join("");
  return "<details" + (depth < 1 ? " open" : "") + '><summary class="j-sum">' + (isArr ? "[" + keys.length + "]" : "{" + keys.length + "}") + "</summary>" + inner + "</details>";
}

function renderInspectorState() {
  var keys = Object.keys(insp.state).sort(function (a, b) {
    var ca = insp.changedKeys.indexOf(a) >= 0 ? 0 : 1, cb = insp.changedKeys.indexOf(b) >= 0 ? 0 : 1;
    return ca - cb || a.localeCompare(b);
  }).filter(function (k) { return !insp.stateQ || k.toLowerCase().indexOf(insp.stateQ) >= 0; });
  document.getElementById("insp-state-tree").innerHTML = keys.length ? keys.map(function (k) {
    var cat = stateCategory(k), changed = insp.changedKeys.indexOf(k) >= 0;
    return '<div class="insp-skey' + (changed ? " changed" : "") + '">' +
      '<div class="insp-skey-head"><span class="j-key">' + escapeHtml(k) + "</span>" +
      '<span class="insp-scat cat-' + cat[0] + '" title="' + escapeHtml(cat[1]) + '">' + cat[0] + "</span>" +
      (changed ? '<span class="insp-changed">changed</span>' : "") + "</div>" +
      '<div class="insp-sval">' + jsonTreeHtml(insp.state[k], 0) + "</div></div>";
  }).join("") : '<p class="insp-empty">The session state is empty.</p>';

  var changes = insp.events.filter(function (e) { return e.state_delta; }).slice(-60).reverse();
  document.getElementById("insp-state-changes").innerHTML = '<div class="insp-subtitle">State changes (state_delta), newest first</div>' +
    (changes.length ? changes.map(function (e) {
      return '<div class="insp-change"><span class="insp-time">' + fmtTime(e.timestamp) + "</span> <b>" + escapeHtml(e.author) + "</b>" +
        Object.keys(e.state_delta).map(function (k) {
          return '<div class="insp-change-kv"><span class="j-key">' + escapeHtml(k) + "</span> = " +
            escapeHtml(JSON.stringify(e.state_delta[k]).slice(0, 160)) + "</div>";
        }).join("") + "</div>";
    }).join("") : '<p class="insp-empty">No state changes yet.</p>');
}

function copyInspectorState() {
  navigator.clipboard.writeText(JSON.stringify(insp.state, null, 2));
}

// ── Session ─────────────────────────────────────────────────

function renderInspectorSession() {
  var s = insp.session || {};
  var meta = agents.find(function (a) { return a.id === s.agent_id; }) || {};
  var backend = { SQLITE: "SQLite file (data/sessions.db) – survives restarts", VERTEX: "Agent Runtime (VertexAiSessionService)", IN_MEMORY: "In memory – lost on restart" }[s.backend] || s.backend;
  var rows = [
    ["Session ID", s.id],
    ["Agent", (meta.icon || "") + " " + (meta.label || s.agent_id || "")],
    ["App name", s.app_name],
    ["User ID", s.user_id],
    ["Storage", backend],
    ["Last update", s.last_update_time ? new Date(s.last_update_time * 1000).toLocaleString() : ""],
    ["Requests (invocations)", s.invocation_count],
    ["Events", s.event_count + (s.events_shown < s.event_count ? " (last " + s.events_shown + " shown)" : "")],
    ["Tokens (all LLM calls)", (s.total_tokens || 0).toLocaleString()],
    ["State keys", Object.keys(insp.state).length],
  ];
  var arts = (s.artifacts || []).map(function (name) {
    return '<a href="/api/v1/artifacts/download?agent_id=' + encodeURIComponent(s.agent_id) + "&session_id=" +
      encodeURIComponent(s.id) + "&filename=" + encodeURIComponent(name) + '">' + escapeHtml(name) + "</a>";
  }).join(", ");
  document.getElementById("insp-session").innerHTML = s.id ? (
    '<table class="insp-kv">' + rows.map(function (r) {
      return "<tr><th>" + escapeHtml(r[0]) + "</th><td>" + escapeHtml(String(r[1] === undefined ? "" : r[1])) + "</td></tr>";
    }).join("") +
    "<tr><th>Artifacts</th><td>" + (arts || "none") + "</td></tr></table>" +
    '<div class="insp-links"><a href="/api/v1/inspect?agent_id=' + encodeURIComponent(s.agent_id) + "&session_id=" +
      encodeURIComponent(s.id) + '" target="_blank" rel="noopener">Raw JSON ↗</a></div>'
  ) : '<p class="insp-empty">No session open.</p>';
}

// ── Timeline ────────────────────────────────────────────────

function renderInspectorTimeline() {
  var ids = requestIds(), sel = document.getElementById("insp-request");
  if (!ids.length) {
    sel.innerHTML = "";
    document.getElementById("insp-timeline").innerHTML = '<p class="insp-empty">No requests yet.</p>';
    return;
  }
  if (ids.indexOf(insp.request) < 0) insp.request = ids[ids.length - 1];
  sel.innerHTML = ids.map(function (id, i) {
    var first = insp.events.find(function (e) { return e.invocation_id === id && e.author === "user" && e.text; });
    var label = first ? first.text.replace(/\s+/g, " ").slice(0, 60) : "(continued after approval)";
    return '<option value="' + escapeHtml(id) + '"' + (id === insp.request ? " selected" : "") + ">Request " + (i + 1) + ": " + escapeHtml(label) + "</option>";
  }).join("");

  var evs = insp.events.filter(function (e) { return e.invocation_id === insp.request; })
    .sort(function (a, b) { return a.timestamp - b.timestamp; });
  var t0 = evs[0].timestamp, t1 = evs[evs.length - 1].timestamp, T = Math.max(t1 - t0, 0.5);
  var rows = {}, order = [];
  function bar(row, s, e, cls, title) {
    if (!rows[row]) { rows[row] = []; order.push(row); }
    rows[row].push({ s: s, e: Math.max(e, s + T * 0.006), cls: cls, title: title });
  }
  // Agents: busy from the previous event until they emit theirs
  for (var i = 1; i < evs.length; i++) {
    var ev = evs[i];
    if (ev.author === "user") continue;
    var tok = ev.usage && ev.usage.total ? " · " + ev.usage.total + " tokens" : "";
    bar(ev.author, evs[i - 1].timestamp, ev.timestamp, "agent", ev.author + ": " + (ev.timestamp - evs[i - 1].timestamp).toFixed(2) + " s" + tok + "\n" + eventSummary(ev).slice(0, 160));
  }
  // Tool calls: from the call to its result (AgentTools and A2A calls run inside them)
  var calls = {};
  evs.forEach(function (e) {
    (e.function_calls || []).forEach(function (c) { calls[c.id] = { name: c.name, t: e.timestamp, by: e.author }; });
    (e.function_responses || []).forEach(function (r) {
      var c = calls[r.id];
      if (c && e.timestamp > c.t) {
        var isExt = c.name === "ask_karp" || c.name === "ask_summary_critic";  // A2A calls
        bar("🛠 " + c.name, c.t, e.timestamp, isExt ? "tool external" : "tool", c.by + " → " + c.name + ": " + (e.timestamp - c.t).toFixed(2) + " s");
      }
    });
  });

  var ticks = [0, 0.25, 0.5, 0.75, 1].map(function (f) {
    return '<span class="insp-tick" style="left:' + (f * 100) + '%">' + (f * T).toFixed(1) + "s</span>";
  }).join("");
  var total = evs.reduce(function (n, e) { return n + ((e.usage && e.usage.total) || 0); }, 0);
  document.getElementById("insp-timeline").innerHTML =
    '<div class="insp-tl-head">' + T.toFixed(1) + " s · " + evs.length + " events · " + total.toLocaleString() + " tokens</div>" +
    '<div class="insp-tl-row axis"><span class="insp-tl-label"></span><div class="insp-tl-track">' + ticks + "</div></div>" +
    order.map(function (row) {
      return '<div class="insp-tl-row"><span class="insp-tl-label" title="' + escapeHtml(row) + '">' +
        (row.indexOf("🛠") === 0 ? "" : iconFor(row) + " ") + escapeHtml(row) + "</span>" +
        '<div class="insp-tl-track">' + rows[row].map(function (b) {
          return '<span class="insp-tl-bar ' + b.cls + '" style="left:' + ((b.s - t0) / T * 100).toFixed(2) + "%;width:" +
            ((b.e - b.s) / T * 100).toFixed(2) + '%" title="' + escapeHtml(b.title) + '"></span>';
        }).join("") + "</div></div>";
    }).join("");
}

// ── Keyboard shortcut ───────────────────────────────────────

userInput.addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    sendMessage();
  }
});
// ── File upload handling ───────────────────────────────────────

// Total upload limit per message. Base64 inflates data by ~4/3, so 10 MB stays
// below the 16 MB default WebSocket message limit of uvicorn / websockets.
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

fileInput.addEventListener("change", function () {
  addFiles(Array.from(fileInput.files));
  fileInput.value = "";  // reset so same file can be re-selected
});

function currentAgentCanUpload() {
  var meta = agents.find(function (a) { return a.id === selectedAgentId; });
  return !!(meta && meta.has_upload);
}

function addFiles(files) {
  if (!currentAgentCanUpload()) return;
  var total = pendingFiles.reduce(function (sum, f) { return sum + f.size; }, 0);
  files.forEach(function (file) {
    if (total + file.size > MAX_UPLOAD_BYTES) {
      appendMessage("error", "System",
        "\"" + file.name + "\" was not added: uploads are limited to " +
        formatFileSize(MAX_UPLOAD_BYTES) + " per message.");
      return;
    }
    total += file.size;
    var reader = new FileReader();
    reader.onload = function () {
      var base64 = reader.result.split(",")[1]; // strip data:...;base64,
      pendingFiles.push({
        name: file.name,
        size: file.size,
        mime: file.type || "application/octet-stream",
        base64: base64
      });
      renderFilePreview();
    };
    reader.readAsDataURL(file);
  });
}

// Drag & drop files onto the chat area
(function initDragAndDrop() {
  var dropZone = document.querySelector(".chat-main");
  ["dragenter", "dragover"].forEach(function (evt) {
    dropZone.addEventListener(evt, function (e) {
      if (!currentAgentCanUpload() || !e.dataTransfer.types.includes("Files")) return;
      e.preventDefault();
      dropZone.classList.add("drag-over");
    });
  });
  ["dragleave", "drop"].forEach(function (evt) {
    dropZone.addEventListener(evt, function (e) {
      if (evt === "dragleave" && dropZone.contains(e.relatedTarget)) return;
      dropZone.classList.remove("drag-over");
    });
  });
  dropZone.addEventListener("drop", function (e) {
    if (!currentAgentCanUpload()) return;
    e.preventDefault();
    addFiles(Array.from(e.dataTransfer.files));
  });
})();

function renderFilePreview() {
  filePreviewBar.innerHTML = "";
  if (pendingFiles.length === 0) {
    filePreviewBar.classList.remove("has-files");
    return;
  }
  filePreviewBar.classList.add("has-files");
  pendingFiles.forEach(function (f, idx) {
    var chip = document.createElement("div");
    chip.className = "file-chip";
    chip.innerHTML =
      '<span class="file-name">' + escapeHtml(f.name) + "</span>" +
      '<span class="file-size">' + formatFileSize(f.size) + "</span>" +
      '<button class="file-remove" title="Remove">&times;</button>';
    chip.querySelector(".file-remove").onclick = function () {
      pendingFiles.splice(idx, 1);
      renderFilePreview();
    };
    filePreviewBar.appendChild(chip);
  });
}

function clearPendingFiles() {
  pendingFiles = [];
  renderFilePreview();
}

function formatFileSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}
// ── Sidebar resize ──────────────────────────────────────────

(function initSidebarResize() {
  var handle = document.getElementById("sidebar-resize-handle");
  if (!handle) return;

  var dragging = false;

  handle.addEventListener("mousedown", function (e) {
    e.preventDefault();
    dragging = true;
    handle.classList.add("dragging");
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
  });

  document.addEventListener("mousemove", function (e) {
    if (!dragging) return;
    var newWidth = e.clientX;
    if (newWidth < 180) newWidth = 180;
    if (newWidth > 500) newWidth = 500;
    sidebar.style.width = newWidth + "px";
  });

  document.addEventListener("mouseup", function () {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove("dragging");
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
  });
})();

// ── Boot ────────────────────────────────────────────────────

loadAgents().then(connect).then(refreshOkfBadge);
setInterval(function () { okfData = document.getElementById("panel-okf").style.display !== "none" ? okfData : null; refreshOkfBadge(); }, 120000);
