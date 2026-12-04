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
  ["karp", "\uD83C\uDF10"], ["fact_checker", "\uD83C\uDF10"], ["specialist_", "\u2728"], ["publisher", "\uD83D\uDCC4"], ["report_writer", "\uD83D\uDCC4"],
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
      "</div>";
    li.onclick = function () { selectAgent(agent.id); };
    listEl.appendChild(li);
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

  // Show / hide Memory tab based on agent capabilities
  if (agentMeta && agentMeta.has_memory) {
    memoryTabBtn.style.display = "";
  } else {
    memoryTabBtn.style.display = "none";
  }

  // Show / hide RAG Documents tab based on agent capabilities
  if (agentMeta && agentMeta.has_rag) {
    ragTabBtn.style.display = "";
  } else {
    ragTabBtn.style.display = "none";
  }

  // Show / hide Team controls tab and its sections based on agent capabilities
  // Settings: every control is shown; the ones the selected agent uses are highlighted.
  var controls = (agentMeta && agentMeta.team_controls) || [];
  teamTabBtn.style.display = "";
  document.getElementById("team-none").hidden = controls.length > 0;
  document.querySelectorAll(".team-section").forEach(function (sec) {
    var applies = controls.indexOf(sec.dataset.control) >= 0;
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
    usedBy.textContent = (applies ? "\u2714 Used by this agent \u00B7 " : "Used by: ") + users.join(", ");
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
  panelTeam.style.display      = (tab === "team")      ? "" : "none";

  if (tab === "artifacts") loadArtifacts();
  if (tab === "memory")    loadMemories();
  if (tab === "rag")       loadRagFiles();
}

// ── Artifact listing ────────────────────────────────────────

async function loadArtifacts() {
  if (!selectedAgentId) return;
  try {
    if (!currentSessionId) return renderArtifactList([]);
    var resp = await fetch("/api/v1/artifacts?agent_id=" + encodeURIComponent(selectedAgentId) +
      "&session_id=" + encodeURIComponent(currentSessionId));
    var data = await resp.json();
    renderArtifactList(data.artifacts || []);
  } catch (e) {
    console.error("Failed to load artifacts:", e);
    renderArtifactList([]);
  }
}

function renderArtifactList(artifacts) {
  artifactListEl.innerHTML = "";
  if (artifacts.length === 0) {
    artifactListEl.innerHTML = '<p class="artifact-empty">No artifacts yet.</p>';
    return;
  }
  artifacts.forEach(function (name) {
    var item = document.createElement("a");
    item.className = "artifact-item";
    item.href = "/api/v1/artifacts/download?agent_id=" + encodeURIComponent(selectedAgentId) +
      "&session_id=" + encodeURIComponent(currentSessionId) + "&filename=" + encodeURIComponent(name);
    item.download = name;
    item.innerHTML =
      '<span class="artifact-icon">' + artifactIcon(name) + '</span>' +
      '<span class="artifact-name" title="' + escapeHtml(name) + '">' + escapeHtml(name) + '</span>' +
      '<span class="artifact-download">⬇</span>';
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

async function importRagFile() {
  var uri = ragGcsInput.value.trim();
  if (!uri) return;
  try {
    var resp = await fetch("/api/v1/rag/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ gcs_uris: [uri] }),
    });
    var data = await resp.json();
    if (data.status === "ok") {
      ragGcsInput.value = "";
      loadRagFiles();
    } else {
      alert("Import failed: " + (data.message || "Unknown error"));
    }
  } catch (e) {
    console.error("Failed to import RAG file:", e);
    alert("Import failed: " + e.message);
  }
}

async function deleteRagFile(fileName) {
  if (!confirm("Remove this document from the RAG corpus?")) return;
  try {
    var resp = await fetch("/api/v1/rag/files?file_name=" + encodeURIComponent(fileName), { method: "DELETE" });
    var data = await resp.json();
    if (data.status === "ok") {
      loadRagFiles();
    } else {
      alert("Delete failed: " + (data.message || "Unknown error"));
    }
  } catch (e) {
    console.error("Failed to delete RAG file:", e);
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
  pendingOpenId = null;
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

  if (data.type === "team")  { handleTeamUpdate(data); return; }
  if (data.type === "plan")  { handleTeamPlan(data.steps || []); return; }
  if (data.type === "board") { handleTeamBoard(data); return; }

  if (data.type === "done") {
    isRunning = false;
    teamRunEnded();
    typingEl.classList.remove("visible");
    currentAgentBubble = null;
    sendBtn.disabled = false;
    userInput.disabled = false;
    userInput.focus();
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
  teamRunStarted(true);  // a new request: specialists of the last one go away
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
 * Render markdown text to safe HTML via marked.js.
 * Falls back to escaped plain text if marked is unavailable.
 */
function renderMarkdown(text) {
  if (typeof marked !== "undefined" && marked.parse) {
    return marked.parse(text, { breaks: true });
  }
  return escapeHtml(text);
}

function escapeHtml(str) {
  var d = document.createElement("div");
  d.textContent = str;
  return d.innerHTML;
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

// ── Team overview: who is doing what (live) ─────────────────
//
// Built from the team's "members" (from /api/v1/agents, derived from the ADK agent tree)
// and updated by "team" / "plan" / "board" messages from the server. Specialists created
// at runtime appear as new cards and go away when the next request starts.

var teamPanel = document.getElementById("team-panel");
var tpMembersEl = document.getElementById("tp-members");
var tpSpecialistsEl = document.getElementById("tp-specialists");
var tpSpecialistsSection = document.getElementById("tp-specialists-section");
var tpStatusEl = document.getElementById("tp-status");
var tpStatsEl = document.getElementById("tp-stats");
var tpPlanSection = document.getElementById("tp-plan-section");
var tpPlanEl = document.getElementById("tp-plan");
var tpBoardSection = document.getElementById("tp-board-section");
var tpBoardEl = document.getElementById("tp-board");
var tpBoardCountEl = document.getElementById("tp-board-count");

var TP_STATE_LABELS = { idle: "idle", working: "working", waiting: "needs you", done: "done", blocked: "blocked" };
var TP_ROLE_LABELS = { lead: "lead", member: "sub-agent", tool: "AgentTool", step: "step", specialist: "new", remote: "A2A remote" };
var TP_ROLE_HINTS = {
  lead: "Receives the request and decides what happens",
  member: "Sub-agent: gets the conversation via transfer_to_agent",
  tool: "Worker called as a tool (AgentTool); returns its result to the lead",
  step: "Step of a workflow agent: runs in a fixed order",
  specialist: "Created at runtime by spawn_specialist",
  remote: "External agent of another organisation, reached over A2A \u2013 click for its agent card",
};

var team = null;  // live state of the selected team, or null for single agents

function setupTeamPanel(agentMeta) {
  if (!agentMeta || !agentMeta.members) {
    team = null;
    teamPanel.style.display = "none";
    return;
  }
  team = {
    id: agentMeta.id,
    members: [],
    calls: {},       // tool call id -> member (workers as AgentTool, specialists)
    stats: { handoff: 0, delegate: 0, spawn: 0, external: 0 },
    plan: [],
    board: [],
    running: false,
  };
  document.getElementById("tp-team-icon").textContent = agentMeta.icon;
  document.getElementById("tp-team-name").textContent =
    agentMeta.label + (agentMeta.level ? " · Level " + agentMeta.level : "");
  tpMembersEl.innerHTML = "";
  tpSpecialistsEl.innerHTML = "";

  // Workflow steps are drawn inside a box per workflow agent (parallel / loop / sequential);
  // external A2A agents in a box "outside this app".
  var groupBoxes = {};
  var remoteBox = null;
  agentMeta.members.forEach(function (m) {
    var member = Object.assign({}, m, { state: "idle", detail: m.role === "remote" ? (m.provider || "") : "" });
    member.el = createMemberCard(member);
    var parent = tpMembersEl;
    if (m.role === "remote") {
      if (!remoteBox) remoteBox = createGroupBox({ name: "remote", kind: "remote" });
      parent = remoteBox;
    } else if (m.group) {
      if (!groupBoxes[m.group.name]) groupBoxes[m.group.name] = createGroupBox(m.group);
      parent = groupBoxes[m.group.name];
    }
    parent.appendChild(member.el);
    team.members.push(member);
  });
  teamPanel.style.display = "";
  renderTeamPanel();
}

function createGroupBox(group) {
  var box = document.createElement("div");
  box.className = "tp-group tp-group-" + group.kind;
  var label = {
    parallel: "⇉ ParallelAgent · at the same time",
    loop: "🔁 LoopAgent · max. " + (group.max_iterations || "?") + " rounds",
    sequential: "\u2192 SequentialAgent \u00B7 then",
    remote: "\uD83C\uDF10 Outside this app \u00B7 via A2A",
  }[group.kind] || group.kind;
  box.innerHTML = '<div class="tp-group-label">' + escapeHtml(label) + "</div>";
  tpMembersEl.appendChild(box);
  return box;
}

function memberLabel(m) {
  if (m.label) return m.label;
  var name = m.role === "step" ? m.name.replace(/^(report_|pipeline_)/, "") : m.name;
  if (m.role === "lead") return friendlyAgentName(m.name).replace(/ Agent$/, "");
  return name.replace(/_/g, " ").replace(/\b\w/g, function (c) { return c.toUpperCase(); });
}

function createMemberCard(m) {
  var el = document.createElement("div");
  el.className = "tp-card role-" + m.role;
  el.title = (m.description || "") + "\n" + (TP_ROLE_HINTS[m.role] || "");
  var tools = (m.tools && m.tools.length)
    ? '<div class="tp-tools">' + m.tools.map(function (t) {
        return '<span class="tp-tool">' + escapeHtml(t) + "</span>";
      }).join("") + "</div>"
    : "";
  el.innerHTML =
    '<span class="tp-icon">' + iconFor(m.name) + "</span>" +
    '<div class="tp-info">' +
      '<div class="tp-name">' + escapeHtml(memberLabel(m)) +
        ' <span class="tp-role">' + escapeHtml(TP_ROLE_LABELS[m.role] || m.role) + "</span></div>" +
      '<div class="tp-detail"></div>' + tools +
    "</div>" +
    '<span class="tp-state"></span>';
  if (m.role === "remote") {
    el.classList.add("tp-clickable");
    el.onclick = function () { showAgentCard(m.name); };
  }
  return el;
}

function findTeamMember(name) {
  if (!team || !name) return null;
  var exact = team.members.find(function (m) { return m.name === name; });
  if (exact) return exact;
  return team.members.find(function (m) { return (m.aliases || []).indexOf(name) >= 0; }) || null;
}

function addSpecialist(data) {
  var member = {
    name: data.agent, label: data.label, role: "specialist", spawned: true,
    tools: data.tools || [], aliases: [], state: "idle", detail: "",
    description: "Specialist created at runtime by " + friendlyAgentName(data.via || ""),
  };
  member.el = createMemberCard(member);
  member.el.classList.add("tp-enter");
  tpSpecialistsEl.appendChild(member.el);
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
  if (data.call_id) team.calls[data.call_id] = member;
  if (data.kind && data.state === "working") team.stats[data.kind] += 1;

  member.state = data.state;
  member.detail = data.detail || (data.state === "done" ? "finished" : member.detail);
  renderTeamPanel();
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

/** A request starts (newRequest) or a paused one continues after an approval. */
function teamRunStarted(newRequest) {
  if (!team) return;
  if (newRequest) {
    // Specialists of the last request leave; everyone else is idle again.
    team.members = team.members.filter(function (m) {
      if (!m.spawned) return true;
      m.el.classList.add("tp-leave");
      setTimeout(function () { m.el.remove(); renderTeamPanel(); }, 350);
      return false;
    });
    team.members.forEach(function (m) { m.state = "idle"; m.detail = m.role === "remote" ? (m.provider || "") : ""; });
    team.calls = {};
    team.stats = { handoff: 0, delegate: 0, spawn: 0, external: 0 };
    team.plan = [];
    team.board = [];
  }
  team.running = true;
  renderTeamPanel();
}

function teamRunEnded() {
  if (!team) return;
  team.running = false;
  var waiting = team.members.some(function (m) { return m.state === "waiting"; });
  if (!waiting) {
    team.members.forEach(function (m) {
      if (m.state === "working") { m.state = "done"; m.detail = "finished"; }
    });
  }
  renderTeamPanel();
}

function renderTeamPanel() {
  if (!team) return;

  team.members.forEach(function (m) {
    m.el.classList.remove("state-idle", "state-working", "state-waiting", "state-done", "state-blocked");
    m.el.classList.add("state-" + m.state);
    m.el.querySelector(".tp-detail").textContent = m.detail;
    m.el.querySelector(".tp-state").textContent = TP_STATE_LABELS[m.state] || m.state;
  });
  tpSpecialistsSection.hidden = !tpSpecialistsEl.children.length;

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
  if (s.spawn) parts.push("\u2728 " + s.spawn + (s.spawn === 1 ? " specialist" : " specialists"));
  if (s.external) parts.push("\uD83C\uDF10 " + s.external + (s.external === 1 ? " external call" : " external calls"));
  tpStatsEl.textContent = parts.join("  ·  ");
  tpStatsEl.hidden = !parts.length;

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

/** Settings to send with a message – only for agents that have team controls. */
function teamSettingsPayload() {
  var meta = agents.find(function (a) { return a.id === selectedAgentId; });
  return (meta && meta.team_controls && meta.team_controls.length) ? teamSettings : null;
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
var pendingOpenId = null;        // session id we asked the server to open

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
  pendingOpenId = sessionId || null;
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
  if (pendingOpenId && pendingOpenId !== data.session_id) {
    tabState.tabs = tabState.tabs.filter(function (t) { return t.session_id !== pendingOpenId; });
  }
  pendingOpenId = null;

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
  replayHistory(data.history || []);
  if (panelArtifacts.style.display !== "none") loadArtifacts();

  if (data.new) startConversation(data.agent_id);
}

/** A new conversation: let the agent introduce itself (not the report pipeline – too slow). */
function startConversation(agentId) {
  var meta = agents.find(function (a) { return a.id === agentId; });
  if (meta && meta.level === 1) {
    appendMessage("system", "System", (meta.icon || "") + " " + meta.label +
      ": send a topic – the team researches, writes, reviews and saves a PDF.");
    return;
  }
  typingEl.classList.add("visible");
  sendBtn.disabled = true;
  userInput.disabled = true;
  teamRunStarted(true);
  isRunning = true;
  var payload = { action: "message", intro: true };
  var settings = teamSettingsPayload();
  if (settings) payload.team_settings = settings;
  ws.send(JSON.stringify(payload));
}

/** Rebuild the chat (and the team overview) from a stored session. */
function replayHistory(messages) {
  chatContainer.innerHTML = "";
  currentAgentBubble = null;
  messages.forEach(function (m) {
    if (m.type === "user") {
      appendMessage("user", "You", m.content);
      teamRunStarted(true);
      currentAgentBubble = null;
      return;
    }
    if (m.type === "confirm") {
      var el = appendConfirmation(m);
      if (m.answered !== null && m.answered !== undefined) markConfirmation(el, m.answered);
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

async function deleteClosedSessions(list) {
  if (!confirm("Delete " + list.length + " closed conversations for good?")) return;
  await Promise.all(list.map(function (s) {
    return fetch("/api/v1/sessions?agent_id=" + encodeURIComponent(s.agent_id) +
      "&session_id=" + encodeURIComponent(s.session_id), { method: "DELETE" }).catch(function () {});
  }));
  sessionHistoryEl.hidden = true;
  toggleSessionHistory();
}

async function deleteSession(s) {
  if (isRunning && s.session_id === tabState.active) { flashTabs(); return; }
  if (!confirm("Delete this conversation for good?")) return;
  try {
    await fetch("/api/v1/sessions?agent_id=" + encodeURIComponent(s.agent_id) +
      "&session_id=" + encodeURIComponent(s.session_id), { method: "DELETE" });
  } catch (e) {
    console.error("Failed to delete session:", e);
  }
  if (tabState.tabs.some(function (t) { return t.session_id === s.session_id; })) closeTab(s.session_id);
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

var TOPO_EDGES = {
  transfer:   ["↪", "Sub-agents", "transfer_to_agent – the sub-agent takes over the conversation"],
  sequential: ["→", "SequentialAgent steps", "run one after the other, in this order"],
  parallel:   ["⇉", "ParallelAgent branches", "run at the same time"],
  loop:       ["🔁", "LoopAgent steps", "repeat until exit_loop or the max. rounds"],
  tool:       ["🛠", "AgentTools", "called like a function – the result returns to the caller"],
  a2a:        ["🌐", "External agent (A2A)", "another organisation, outside this app"],
};

var TOPO_TYPE_ICONS = {
  SequentialAgent: "→", ParallelAgent: "⇉", LoopAgent: "🔁",
  RemoteA2aAgent: "🌐",
};

async function showTopology() {
  var agentId = selectedAgentId || defaultAgentId;
  topoModal.classList.add("visible");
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
  topoModal.classList.remove("visible");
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
  var icon = TOPO_TYPE_ICONS[node.type] || (node.model ? iconFor(node.name) : "⚙️");
  var chips = '<span class="topo-type">' + escapeHtml(node.type) + "</span>";
  if (node.model) chips += '<span class="topo-model">' + escapeHtml(node.model) + "</span>";
  if (node.max_iterations) chips += '<span class="topo-model">max. ' + node.max_iterations + " rounds</span>";
  if (node.output_key) chips += '<span class="topo-model">output_key: ' + escapeHtml(node.output_key) + "</span>";

  var tools = node.tools.map(function (t) {
    return '<span class="topo-tool" title="' + escapeHtml(t.note || "") + '">🔧 ' + escapeHtml(t.name) + "</span>";
  }).join("");
  var guards = node.callbacks.map(function (c) {
    return '<span class="topo-guard" title="' + escapeHtml(c.hook) + '">🛡 ' + escapeHtml(c.name) + "</span>";
  }).join("");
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
      transfers +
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

// ── Keyboard shortcut ───────────────────────────────────────

userInput.addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey) {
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

loadAgents().then(connect);
