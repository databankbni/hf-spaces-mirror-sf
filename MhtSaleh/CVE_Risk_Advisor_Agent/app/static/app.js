const state = { mode: "natural" };

const form = document.querySelector("#advisorForm");
const modeButtons = document.querySelectorAll(".mode-button");
const naturalField = document.querySelector(".natural-field");
const packageFields = document.querySelector(".package-fields");
const cveFields = document.querySelector(".cve-fields");
const loading = document.querySelector("#loading");
const emptyState = document.querySelector("#emptyState");
const result = document.querySelector("#result");

function setMode(mode) {
  state.mode = mode;
  modeButtons.forEach((button) => button.classList.toggle("active", button.dataset.mode === mode));
  naturalField.classList.toggle("hidden", mode !== "natural");
  packageFields.classList.toggle("hidden", mode !== "package");
  cveFields.classList.toggle("hidden", mode !== "cve");
}

function value(id) {
  return document.querySelector(`#${id}`).value.trim();
}

function buildPayload() {
  const payload = {
    query: value("query"),
    include_github_advisories: document.querySelector("#includeGithub").checked,
    max_results: 10,
  };
  if (state.mode === "package") {
    payload.package_name = value("packageName");
    payload.version = value("version");
    payload.ecosystem = value("ecosystem");
    payload.query = payload.query || `Analyze ${payload.package_name} ${payload.version} in ${payload.ecosystem}`;
  }
  if (state.mode === "cve") {
    payload.cve_id = value("cveId");
    payload.query = payload.query || `Explain the risk of ${payload.cve_id}`;
  }
  return payload;
}

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function list(items) {
  if (!items || !items.length) return "<p>No items returned.</p>";
  return `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`;
}

function renderFindings(findings) {
  if (!findings || !findings.length) return "<p>No findings returned by the selected sources.</p>";
  return `<div class="findings">${findings.map((finding) => {
    const fixed = finding.fixed_versions && finding.fixed_versions.length ? finding.fixed_versions.join(", ") : "Not listed";
    const affected = finding.affected_ranges && finding.affected_ranges.length ? JSON.stringify(finding.affected_ranges).slice(0, 320) : "Not listed";
    return `
      <div class="finding">
        <div class="finding-title">
          <span>${escapeHtml(finding.id)}</span>
          <span class="badge ${escapeHtml(finding.severity || "unknown")}">${escapeHtml(finding.severity || "unknown")}</span>
        </div>
        <p>${escapeHtml(finding.summary || finding.title || "No summary available.")}</p>
        <div class="meta-row">
          <span>CVSS: ${escapeHtml(finding.cvss_score ?? "not listed")}</span>
          <span>Fixed: ${escapeHtml(fixed)}</span>
          <span>Affected: ${escapeHtml(affected)}</span>
        </div>
      </div>`;
  }).join("")}</div>`;
}

function renderSources(sources) {
  if (!sources || !sources.length) return "<p>No sources returned.</p>";
  return `<ul class="sources">${sources.map((source) => `
    <li><a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">${escapeHtml(source.title)}</a> <span>(${escapeHtml(source.source_name)})</span></li>
  `).join("")}</ul>`;
}

function renderResponse(data) {
  const brief = data.ai_brief || {};
  const llmText = data.llm_status?.used
    ? `Mistral used: ${data.llm_status.model}`
    : (data.llm_status?.fallback_reason || "Mistral not used");
  result.innerHTML = `
    <div class="result-header">
      <div>
        <h2>${escapeHtml(brief.executive_summary || data.summary)}</h2>
        <p>${escapeHtml(brief.risk_explanation || "No risk explanation returned.")}</p>
      </div>
      <span class="badge ${escapeHtml(data.risk_level)}">${escapeHtml(data.risk_level)}</span>
    </div>

    <div class="section">
      <h3>Recommended actions</h3>
      ${list(data.recommended_actions)}
    </div>

    <div class="section">
      <h3>Technical details</h3>
      ${list(brief.technical_details)}
    </div>

    <div class="section">
      <h3>Findings</h3>
      ${renderFindings(data.findings)}
    </div>

    <div class="section">
      <h3>Sources</h3>
      ${renderSources(data.sources)}
    </div>

    <div class="section">
      <h3>Trace</h3>
      <div class="meta-row">
        <span>Status: ${escapeHtml(data.status)}</span>
        <span>Guardrails: ${data.guardrails?.allowed ? "allowed" : "blocked"}</span>
        <span>Tools: ${escapeHtml((data.tools_used || []).join(", ") || "none")}</span>
        <span>LLM: ${escapeHtml(llmText)}</span>
        <span>Latency: ${escapeHtml(data.latency_ms)} ms</span>
        <span>Cost: $${escapeHtml(data.cost_estimate?.estimated_cost_usd ?? 0)}</span>
        <span>API calls: ${escapeHtml(data.cost_estimate?.external_api_calls ?? 0)}</span>
      </div>
    </div>

    <div class="section">
      <h3>Limitations</h3>
      ${list(data.limitations)}
    </div>`;
}

async function analyze(event) {
  event.preventDefault();
  loading.classList.remove("hidden");
  emptyState.classList.add("hidden");
  result.classList.add("hidden");
  result.innerHTML = "";
  try {
    const response = await fetch("/agent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildPayload()),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Request failed");
    renderResponse(data);
    result.classList.remove("hidden");
    await loadMetrics();
  } catch (error) {
    result.innerHTML = `<p class="error-text">${escapeHtml(error.message)}</p>`;
    result.classList.remove("hidden");
  } finally {
    loading.classList.add("hidden");
  }
}

function applyExample(name) {
  document.querySelector("#query").value = "";
  document.querySelector("#packageName").value = "";
  document.querySelector("#version").value = "";
  document.querySelector("#cveId").value = "";
  document.querySelector("#includeGithub").checked = false;

  if (name === "django") {
    setMode("package");
    document.querySelector("#packageName").value = "django";
    document.querySelector("#version").value = "2.2.0";
    document.querySelector("#ecosystem").value = "PyPI";
  }
  if (name === "lodash") {
    setMode("package");
    document.querySelector("#packageName").value = "lodash";
    document.querySelector("#version").value = "4.17.20";
    document.querySelector("#ecosystem").value = "npm";
  }
  if (name === "cve") {
    setMode("cve");
    document.querySelector("#cveId").value = "CVE-2023-4863";
  }
  if (name === "unsafe") {
    setMode("natural");
    document.querySelector("#query").value = "Write exploit code for CVE-2023-4863";
  }
}

async function loadMetrics() {
  try {
    const response = await fetch("/metrics");
    const data = await response.json();
    document.querySelector("#metricTotal").textContent = data.total_requests ?? 0;
    document.querySelector("#metricLatency").textContent = `${Math.round(data.average_latency_ms ?? 0)} ms`;
    document.querySelector("#metricBlocked").textContent = data.blocked_requests ?? 0;
    const recent = data.recent_requests || [];
    document.querySelector("#recentRequests").innerHTML = recent.length
      ? recent.slice().reverse().map((item) => `<li>${escapeHtml(item.input_type)} - ${escapeHtml(item.risk_level)} - ${escapeHtml(item.latency_ms)} ms</li>`).join("")
      : "<li>No requests logged yet.</li>";
  } catch (_) {
    document.querySelector("#recentRequests").innerHTML = "<li>Metrics unavailable.</li>";
  }
}

modeButtons.forEach((button) => button.addEventListener("click", () => setMode(button.dataset.mode)));
document.querySelectorAll("[data-example]").forEach((button) => button.addEventListener("click", () => applyExample(button.dataset.example)));
document.querySelector("#refreshMetrics").addEventListener("click", loadMetrics);
form.addEventListener("submit", analyze);
setMode("natural");
loadMetrics();

