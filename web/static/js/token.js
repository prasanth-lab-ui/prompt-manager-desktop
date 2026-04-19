// ── Token counter module ──────────────────────────────────────────────────────

const CLAUDE_MODELS = {
    "claude-sonnet-4-6": { display_name: "Claude Sonnet 4.6", input_price_per_mtok: 3.00, max_input_tokens: 200000 },
    "claude-opus-4-6":   { display_name: "Claude Opus 4.6",   input_price_per_mtok: 15.00, max_input_tokens: 200000 },
    "claude-haiku-4-5":  { display_name: "Claude Haiku 4.5",  input_price_per_mtok: 0.80, max_input_tokens: 200000 },
};
const USD_TO_INR = 84.0;

let TOKEN_STATE = {
    slug: null,
    phaseId: null,
    contextTokens: 0,
    depsTokens: 0,
    currentModel: "claude-sonnet-4-6",
};

// ── Initialization ────────────────────────────────────────────────────────────

async function initTokenCounter(slug, phaseId) {
    TOKEN_STATE.slug = slug;
    TOKEN_STATE.phaseId = phaseId;

    // Load saved model preference
    try {
        const res = await fetch(`/api/tokens/models`);
        const models = await res.json();
        // Models list confirms available models — preference is per project
    } catch (_) {}

    // Try to get project model preference
    try {
        const res = await fetch(`/api/projects/${slug}/tokens/summary?model=claude-sonnet-4-6`);
        if (res.ok) {
            const data = await res.json();
            // model comes back in summary
        }
    } catch (_) {}

    // Set selector to saved value in localStorage
    const saved = localStorage.getItem(`pm_model_${slug}`) || "claude-sonnet-4-6";
    TOKEN_STATE.currentModel = saved;
    const sel = document.getElementById("model-selector");
    if (sel) sel.value = saved;
}

async function loadFullTokenCount() {
    const { slug, phaseId, currentModel } = TOKEN_STATE;
    if (!slug || !phaseId) return;

    try {
        const res = await fetch(`/api/projects/${slug}/phases/${phaseId}/tokens?model=${currentModel}`);
        if (!res.ok) return;
        const data = await res.json();

        TOKEN_STATE.contextTokens = data.breakdown.project_context.tokens;
        TOKEN_STATE.depsTokens    = data.breakdown.dependency_context.tokens;

        const el = document.getElementById("token-context-count");
        const el2 = document.getElementById("token-deps-count");
        if (el)  el.textContent  = formatNumber(TOKEN_STATE.contextTokens) + " tk";
        if (el2) el2.textContent = formatNumber(TOKEN_STATE.depsTokens) + " tk";

        updateFullDisplay(data.total);
        checkBudget(slug, phaseId, currentModel);
    } catch (_) {}
}

// ── Live counter (called from editor on every keyup) ──────────────────────────

const _debouncedCount = debounce(async (content) => {
    const { currentModel } = TOKEN_STATE;
    try {
        const res = await fetch("/api/tokens/count", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ content, model: currentModel }),
        });
        if (!res.ok) return;
        const data = await res.json();
        updatePromptDisplay(data);
    } catch (_) {}
}, 500);

function onEditorInput(content) {
    _debouncedCount(content);
}

// ── Display helpers ───────────────────────────────────────────────────────────

function updatePromptDisplay(tokenResult) {
    const pCount = document.getElementById("token-prompt-count");
    if (pCount) pCount.textContent = formatNumber(tokenResult.token_count) + " tk";

    const totalTokens = tokenResult.token_count + TOKEN_STATE.contextTokens + TOKEN_STATE.depsTokens;
    const model = CLAUDE_MODELS[TOKEN_STATE.currentModel] || CLAUDE_MODELS["claude-sonnet-4-6"];
    const maxInput = model.max_input_tokens;
    const pct = (totalTokens / maxInput) * 100;

    updateProgressBar(pct);
    updateTotalDisplay(totalTokens, maxInput);
    updateCostDisplay(totalTokens);
}

function updateFullDisplay(totalObj) {
    const totalTokens = totalObj.token_count;
    const maxInput = totalObj.max_input_tokens;
    const pct = totalObj.percentage_of_limit;

    const pCount = document.getElementById("token-prompt-count");
    if (pCount) {
        const promptTk = totalTokens - TOKEN_STATE.contextTokens - TOKEN_STATE.depsTokens;
        pCount.textContent = formatNumber(Math.max(0, promptTk)) + " tk";
    }

    updateProgressBar(pct);
    updateTotalDisplay(totalTokens, maxInput);
    updateCostDisplay(totalTokens);
}

function updateProgressBar(pct) {
    const bar = document.getElementById("token-progress-fill");
    if (!bar) return;
    bar.style.width = Math.min(pct, 100) + "%";
    bar.className = "token-progress-fill " + getProgressClass(pct);
}

function updateTotalDisplay(total, max) {
    const tDisp = document.getElementById("token-total-display");
    const lDisp = document.getElementById("token-limit-display");
    const tCount = document.getElementById("token-total-count");
    if (tDisp) tDisp.textContent = formatNumber(total);
    if (lDisp) lDisp.textContent = formatNumber(max);
    if (tCount) tCount.textContent = formatNumber(total) + " tk";
}

function updateCostDisplay(totalTokens) {
    const model = CLAUDE_MODELS[TOKEN_STATE.currentModel] || CLAUDE_MODELS["claude-sonnet-4-6"];
    const costUSD = (totalTokens / 1_000_000) * model.input_price_per_mtok;
    const costINR = costUSD * USD_TO_INR;
    const el = document.getElementById("token-cost");
    if (el) el.textContent = `$${costUSD.toFixed(6)} (₹${costINR.toFixed(4)})`;
}

function getProgressClass(pct) {
    if (pct >= 95) return "exceeded";
    if (pct >= 80) return "danger";
    if (pct >= 60) return "warning";
    return "ok";
}

function formatNumber(n) {
    return (n || 0).toLocaleString("en-IN");
}

// ── Model selector ────────────────────────────────────────────────────────────

async function onTokenModelChange(model) {
    TOKEN_STATE.currentModel = model;
    localStorage.setItem(`pm_model_${TOKEN_STATE.slug}`, model);

    try {
        await fetch(`/api/projects/${TOKEN_STATE.slug}/settings/model`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model }),
        });
    } catch (_) {}

    await loadFullTokenCount();
}

// ── Section breakdown ─────────────────────────────────────────────────────────

let _sectionBreakdownOpen = false;

async function toggleSectionBreakdown() {
    const wrap = document.getElementById("section-breakdown-wrap");
    if (!wrap) return;

    _sectionBreakdownOpen = !_sectionBreakdownOpen;
    wrap.style.display = _sectionBreakdownOpen ? "block" : "none";

    if (!_sectionBreakdownOpen) return;

    const textarea = document.getElementById("editor-textarea");
    const content = textarea ? textarea.value : "";

    try {
        const res = await fetch("/api/tokens/count/sections", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ content, model: TOKEN_STATE.currentModel }),
        });
        if (!res.ok) return;
        const data = await res.json();
        renderSectionBars(data.heaviest_sections);
        renderSectionTip(data.heaviest_sections, data.total_tokens);
    } catch (_) {}
}

function renderSectionBars(sections) {
    const container = document.getElementById("section-breakdown");
    if (!container) return;

    if (!sections || sections.length === 0) {
        container.innerHTML = '<p style="font-size:12px;color:var(--text-secondary)">No sections found. Add ## headings to your prompt.</p>';
        return;
    }

    const maxTk = Math.max(...sections.map(s => s.token_count), 1);
    const html = `
        <div class="section-breakdown-container">
            <div class="section-breakdown-title">Tokens per section (heaviest first)</div>
            ${sections.map(s => `
                <div class="section-token-bar">
                    <span class="section-token-label" title="${escHtml(s.title)}">${escHtml(s.title)}</span>
                    <div class="section-bar-track">
                        <div class="section-token-fill" style="width:${Math.max((s.token_count / maxTk) * 100, 2)}%"></div>
                    </div>
                    <span class="section-token-value">${formatNumber(s.token_count)} tk (${s.percentage}%)</span>
                </div>
            `).join("")}
        </div>`;
    container.innerHTML = html;
}

function renderSectionTip(sections, total) {
    const tipEl = document.getElementById("section-tip");
    if (!tipEl || !sections || sections.length === 0) return;

    const top2 = sections.slice(0, 2);
    const top2pct = top2.reduce((a, s) => a + s.percentage, 0);

    if (top2pct > 50 && sections.length > 2) {
        tipEl.style.display = "flex";
        tipEl.innerHTML = `
            <span class="tip-icon">💡</span>
            <span>"${escHtml(top2[0].title)}"${top2[1] ? ` and "${escHtml(top2[1].title)}"` : ''} use ${top2pct}% of tokens. Consider condensing these sections.</span>`;
    } else {
        tipEl.style.display = "none";
    }
}

// ── Model comparison modal ────────────────────────────────────────────────────

async function showModelCompareModal() {
    const modal = document.getElementById("model-compare-modal");
    if (!modal) return;
    modal.style.display = "flex";

    const textarea = document.getElementById("editor-textarea");
    const content = textarea ? textarea.value : "";

    const countEl = document.getElementById("compare-token-count");
    const tableWrap = document.getElementById("model-compare-table-wrap");
    const tipEl = document.getElementById("model-compare-tip");

    try {
        const res = await fetch("/api/tokens/compare", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ content }),
        });
        if (!res.ok) return;
        const results = await res.json();

        if (countEl) countEl.textContent = formatNumber(results[0]?.token_count || 0);

        if (tableWrap) {
            tableWrap.innerHTML = `
                <table class="model-compare-table">
                    <thead>
                        <tr>
                            <th>Model</th>
                            <th>Tokens</th>
                            <th>% Limit</th>
                            <th>Cost USD</th>
                            <th>Cost ₹</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${results.map(r => `
                            <tr class="${r.model === TOKEN_STATE.currentModel ? 'current-model' : ''}">
                                <td>
                                    ${escHtml(r.display_name)}
                                    ${r.model === TOKEN_STATE.currentModel ? '<span class="model-indicator"></span>' : ''}
                                </td>
                                <td>${formatNumber(r.token_count)}</td>
                                <td>${r.percentage_of_limit}%</td>
                                <td>$${r.cost_usd.toFixed(6)}</td>
                                <td>₹${r.cost_inr.toFixed(4)}</td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>`;
        }

        // Savings tip: cheapest vs current
        const cheapest = results.reduce((a, b) => a.cost_usd < b.cost_usd ? a : b);
        const current  = results.find(r => r.model === TOKEN_STATE.currentModel);
        if (tipEl && cheapest && current && cheapest.model !== current.model && current.cost_usd > 0) {
            const savings_inr = (current.cost_inr - cheapest.cost_inr).toFixed(4);
            const pct = Math.round((1 - cheapest.cost_usd / current.cost_usd) * 100);
            tipEl.style.display = "flex";
            tipEl.innerHTML = `
                <span class="tip-icon">💡</span>
                <span>Using ${escHtml(cheapest.display_name)} would save ₹${savings_inr} per execution (${pct}% cheaper than ${escHtml(current.display_name)})</span>`;
        } else if (tipEl) {
            tipEl.style.display = "none";
        }
    } catch (_) {}
}

function closeModelCompareModal() {
    const modal = document.getElementById("model-compare-modal");
    if (modal) modal.style.display = "none";
}

// ── Budget check ──────────────────────────────────────────────────────────────

async function checkBudget(slug, phaseId, model) {
    try {
        const res = await fetch(`/api/projects/${slug}/phases/${phaseId}/tokens/budget?model=${model}`);
        if (!res.ok) return;
        const data = await res.json();

        const banner = document.getElementById("budget-banner");
        if (!banner) return;

        if (data.status === "exceeded") {
            banner.className = "budget-warning budget-exceeded";
            banner.textContent = "⚠️ " + data.message;
            banner.style.display = "flex";
        } else if (data.status === "warning") {
            banner.className = "budget-warning";
            banner.textContent = "⚡ " + data.message;
            banner.style.display = "flex";
        } else {
            banner.style.display = "none";
        }
    } catch (_) {}
}

// ── Token history chart (used on dashboard and optionally editor) ─────────────

async function loadTokenHistory(slug, phaseId, containerId) {
    try {
        const res = await fetch(`/api/projects/${slug}/phases/${phaseId}/tokens/history`);
        if (!res.ok) return;
        const data = await res.json();
        renderTokenChart(data.history, containerId);
    } catch (_) {}
}

function renderTokenChart(history, containerId) {
    const container = document.getElementById(containerId || "token-chart");
    if (!container) return;

    if (!history || history.length === 0) {
        container.innerHTML = '<p style="font-size:12px;color:var(--text-secondary);padding:20px">No commit history yet.</p>';
        return;
    }

    // Downsample to 200 points if needed
    let data = history;
    if (data.length > 200) {
        const step = Math.ceil(data.length / 200);
        data = data.filter((_, i) => i % step === 0 || i === data.length - 1);
    }

    const width = container.clientWidth || 600;
    const height = 200;
    const pad = { top: 20, right: 20, bottom: 30, left: 56 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const counts = data.map(h => h.token_count);
    const maxTk = Math.max(...counts, 1);
    const minTk = Math.min(...counts, 0);
    const range = maxTk - minTk || 1;

    const xScale = i => pad.left + (data.length === 1 ? plotW / 2 : (i / (data.length - 1)) * plotW);
    const yScale = v => pad.top + plotH - ((v - minTk) / range) * plotH;

    const linePoints = data.map((h, i) => `${xScale(i).toFixed(1)},${yScale(h.token_count).toFixed(1)}`).join(" ");
    const linePath   = data.map((h, i) => `${i === 0 ? "M" : "L"}${xScale(i).toFixed(1)},${yScale(h.token_count).toFixed(1)}`).join(" ");
    const areaPath   = linePath
        + ` L${xScale(data.length - 1).toFixed(1)},${(pad.top + plotH).toFixed(1)}`
        + ` L${xScale(0).toFixed(1)},${(pad.top + plotH).toFixed(1)} Z`;

    const gridLines = [0, 0.25, 0.5, 0.75, 1].map(pct => {
        const y = pad.top + plotH * (1 - pct);
        const val = Math.round(minTk + range * pct);
        return `
            <line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${(width - pad.right).toFixed(1)}" y2="${y.toFixed(1)}" class="chart-grid-line"/>
            <text x="${(pad.left - 6).toFixed(1)}" y="${(y + 4).toFixed(1)}" class="chart-axis-label" text-anchor="end">${val}</text>`;
    }).join("");

    const xLabels = data.map((h, i) => {
        if (data.length > 12 && i % Math.ceil(data.length / 12) !== 0 && i !== data.length - 1) return "";
        return `<text x="${xScale(i).toFixed(1)}" y="${(height - 5).toFixed(1)}" class="chart-axis-label" text-anchor="middle">${escHtml(h.hash.slice(0, 4))}</text>`;
    }).join("");

    const dots = data.map((h, i) => `
        <circle cx="${xScale(i).toFixed(1)}" cy="${yScale(h.token_count).toFixed(1)}" r="4" class="chart-point"
            data-hash="${escHtml(h.hash)}" data-tokens="${h.token_count}" data-msg="${escHtml(h.message || '')}"
            onmouseenter="showChartTooltip(event)" onmouseleave="hideChartTooltip()"/>`).join("");

    container.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" class="token-chart">
            ${gridLines}
            <path d="${areaPath}" class="chart-area"/>
            <polyline points="${linePoints}" class="chart-line"/>
            ${dots}
            ${xLabels}
        </svg>`;
}

function showChartTooltip(event) {
    const el = event.target;
    const tooltip = document.getElementById("chart-tooltip");
    if (!tooltip) return;
    tooltip.innerHTML = `
        <strong style="font-family:monospace">${el.dataset.hash}</strong><br>
        ${formatNumber(parseInt(el.dataset.tokens))} tokens<br>
        <span style="color:var(--text-secondary)">${el.dataset.msg || "No message"}</span>`;
    tooltip.style.left  = (event.clientX + 14) + "px";
    tooltip.style.top   = (event.clientY - 44) + "px";
    tooltip.style.display = "block";
}

function hideChartTooltip() {
    const tooltip = document.getElementById("chart-tooltip");
    if (tooltip) tooltip.style.display = "none";
}

// ── Dashboard helpers ─────────────────────────────────────────────────────────

async function loadDashboard(slug, model) {
    try {
        const res = await fetch(`/api/projects/${slug}/tokens/summary?model=${model}`);
        if (!res.ok) return;
        const data = await res.json();
        renderDashboard(data, slug);
    } catch (_) {}
}

function renderDashboard(data, slug) {
    // Project total card
    const totalTk  = document.getElementById("dash-total-tokens");
    const totalCost = document.getElementById("dash-total-cost");
    const phaseCount = document.getElementById("dash-phase-count");
    const budgetBar  = document.getElementById("dash-budget-bar");
    const budgetPct  = document.getElementById("dash-budget-pct");

    if (totalTk)    totalTk.textContent    = formatNumber(data.total_tokens);
    if (totalCost)  totalCost.textContent  = `$${data.total_cost_usd.toFixed(6)} / ₹${data.total_cost_inr.toFixed(2)}`;
    if (phaseCount) phaseCount.textContent = `${data.phases_with_content} / ${data.phase_count}`;
    if (budgetBar)  budgetBar.style.width  = Math.min(data.budget_used_percentage, 100) + "%";
    if (budgetBar)  budgetBar.className    = "token-progress-fill " + getProgressClass(data.budget_used_percentage);
    if (budgetPct)  budgetPct.textContent  = `${data.budget_used_percentage}% of ${formatNumber(data.budget)} tk budget`;

    // Phase breakdown bars
    renderPhaseBars(data.phases, slug);

    // Model comparison
    renderModelCompareTable(data, slug);

    // Optimization tips
    renderOptimizationTips(data.optimization_tips || []);
}

function renderPhaseBars(phases, slug) {
    const container = document.getElementById("phase-bars-container");
    if (!container) return;

    const maxTk = Math.max(...phases.map(p => p.tokens), 1);
    const statusIcon = { completed: "✅", in_progress: "🔄", locked: "🔒" };

    container.innerHTML = phases.map(p => `
        <div class="phase-token-row" onclick="togglePhaseExpand('${escHtml(p.phase_id)}', '${escHtml(slug)}')">
            <div class="phase-token-name">
                <span class="phase-id-badge">${escHtml(p.phase_id)}</span>${escHtml(p.name)}
            </div>
            <div class="phase-bar-track">
                <div class="phase-bar-fill" style="width:${p.tokens > 0 ? Math.max((p.tokens / maxTk) * 100, 2) : 0}%"></div>
            </div>
            <span class="phase-token-count">${p.tokens > 0 ? formatNumber(p.tokens) + " tk" : "—"}</span>
            <span class="phase-status-icon">${statusIcon[p.status] || "⬜"}</span>
        </div>
        <div id="phase-expand-${escHtml(p.phase_id)}" style="display:none;padding:8px 0 8px 220px;"></div>
    `).join("");
}

async function togglePhaseExpand(phaseId, slug) {
    const el = document.getElementById(`phase-expand-${phaseId}`);
    if (!el) return;
    if (el.style.display !== "none") { el.style.display = "none"; return; }
    el.style.display = "block";
    if (el.dataset.loaded) return;
    el.dataset.loaded = "1";
    el.innerHTML = '<span style="font-size:12px;color:var(--text-secondary)">Loading…</span>';

    const model = document.getElementById("dash-model-selector")?.value || "claude-sonnet-4-6";
    try {
        const res = await fetch(`/api/projects/${slug}/phases/${phaseId}/tokens?model=${model}`);
        if (!res.ok) { el.innerHTML = ""; return; }
        const data = await res.json();
        const bd = data.breakdown;
        el.innerHTML = `
            <div class="token-breakdown" style="font-size:12px;max-width:500px">
                <div class="token-row"><span>Prompt only</span><span>${formatNumber(bd.current_prompt.tokens)} tk (${bd.current_prompt.percentage}%)</span></div>
                <div class="token-row"><span>+ Context</span><span>${formatNumber(bd.project_context.tokens)} tk (${bd.project_context.percentage}%)</span></div>
                <div class="token-row"><span>+ Dependencies</span><span>${formatNumber(bd.dependency_context.tokens)} tk (${bd.dependency_context.percentage}%)</span></div>
                <div class="token-row total"><span>Total to agent</span><span>${formatNumber(data.total.token_count)} tk</span></div>
            </div>`;
    } catch (_) { el.innerHTML = ""; }
}

function renderModelCompareTable(data, slug) {
    const container = document.getElementById("model-compare-container");
    if (!container) return;

    const models = Object.entries(CLAUDE_MODELS);
    const currentModel = document.getElementById("dash-model-selector")?.value || "claude-sonnet-4-6";

    container.innerHTML = `
        <table class="model-compare-table">
            <thead><tr>
                <th>Model</th><th>Total Tokens</th><th>Est. Cost USD</th><th>Est. Cost ₹</th>
            </tr></thead>
            <tbody>
                ${models.map(([id, info]) => {
                    const costUSD = (data.total_tokens / 1_000_000) * info.input_price_per_mtok;
                    const costINR = costUSD * USD_TO_INR;
                    return `<tr class="${id === currentModel ? 'current-model' : ''}">
                        <td>${escHtml(info.display_name)}${id === currentModel ? '<span class="model-indicator"></span>' : ''}</td>
                        <td>${formatNumber(data.total_tokens)}</td>
                        <td>$${costUSD.toFixed(6)}</td>
                        <td>₹${costINR.toFixed(2)}</td>
                    </tr>`;
                }).join("")}
            </tbody>
        </table>`;
}

function renderOptimizationTips(tips) {
    const container = document.getElementById("optimization-tips-container");
    if (!container) return;

    if (!tips || tips.length === 0) {
        container.innerHTML = '<p style="font-size:13px;color:var(--text-secondary)">No optimization suggestions at this time.</p>';
        return;
    }

    container.innerHTML = tips.map(t => `
        <div class="tip-card">
            <span class="tip-icon">${escHtml(t.icon)}</span>
            <span>${escHtml(t.text)}</span>
        </div>`).join("");
}

// ── Utility ───────────────────────────────────────────────────────────────────

function debounce(fn, ms) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => fn(...args), ms);
    };
}

function escHtml(str) {
    return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}
