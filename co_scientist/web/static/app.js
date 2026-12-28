"use strict";

(() => {
    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
    const defaults = JSON.parse($("#app-defaults").textContent || "{}");
    const STORE = "co-scientist-llm";

    const state = {
        catalog: null,
        sessionId: null,
        workspace: null,
        selectedHypothesis: null,
        source: null,
        tab: "results",
        poll: null,
    };

    function settings() {
        try { return JSON.parse(localStorage.getItem(STORE) || "{}"); }
        catch { return {}; }
    }

    function saveSettings(next) {
        localStorage.setItem(STORE, JSON.stringify(next));
    }

    function llmHeaders() {
        const current = settings();
        const headers = {};
        if (current.provider) headers["X-CoScientist-Provider"] = current.provider;
        if (current.model) headers["X-CoScientist-Model"] = current.model;
        if (current.api_key) headers["X-CoScientist-Api-Key"] = current.api_key;
        if (current.base_url) headers["X-CoScientist-Base-Url"] = current.base_url;
        return headers;
    }

    async function api(path, options = {}) {
        const headers = { Accept: "application/json", ...(options.headers || {}), ...llmHeaders() };
        if (options.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
        const response = await fetch(path, { ...options, headers });
        const text = await response.text();
        let body = {};
        try { body = text ? JSON.parse(text) : {}; } catch { body = { detail: text }; }
        if (!response.ok) {
            const detail = typeof body.detail === "string" ? body.detail : "Request failed";
            const error = new Error(detail);
            error.status = response.status;
            throw error;
        }
        return body;
    }

    function route() {
        const path = location.pathname;
        if (path === "/settings") return { name: "settings" };
        if (path === "/history") return { name: "history" };
        const literature = path.match(/^\/s\/([^/]+)\/literature$/);
        if (literature) return { name: "session", id: literature[1], tab: "literature" };
        const session = path.match(/^\/s\/([^/]+)$/);
        if (session) return { name: "session", id: session[1], tab: new URLSearchParams(location.search).get("view") || "results" };
        return { name: "home" };
    }

    function show(name) {
        for (const view of $$(".view")) view.hidden = true;
        $(`#view-${name}`).hidden = false;
        for (const link of $$("[data-nav]")) {
            link.classList.toggle("is-active", link.dataset.nav === name);
        }
    }

    async function loadCatalog() {
        state.catalog = await api("/api/llm");
        const select = $("#provider");
        select.innerHTML = state.catalog.providers.map((provider) =>
            `<option value="${provider.id}">${provider.label}</option>`
        ).join("");
        fillSettingsForm();
    }

    function fillSettingsForm() {
        const current = settings();
        const provider = current.provider || state.catalog?.default_provider || "openrouter";
        $("#provider").value = provider;
        const meta = (state.catalog?.providers || []).find((item) => item.id === provider);
        $("#model").value = current.model || meta?.default_model || "";
        $("#model-options").innerHTML = (meta?.models || []).map((model) => `<option value="${model}">`).join("");
        $("#base-url").value = current.base_url || "";
        $("#base-url-field").hidden = !(meta?.needs_base_url || provider === "openai_compatible");
        $("#api-key").value = current.api_key || "";
        $("#api-key").placeholder = current.api_key ? "Saved in this browser" : (meta?.server_key ? "Using server key" : "");
    }

    function currentSettingsFromForm() {
        return {
            provider: $("#provider").value,
            model: $("#model").value.trim(),
            base_url: $("#base-url").value.trim(),
            api_key: $("#api-key").value.trim() || settings().api_key || "",
        };
    }

    async function renderHome() {
        show("home");
        $("#goal-error").hidden = true;
        if (!settings().api_key && state.catalog && !state.catalog.server_ready) {
            $("#goal-error").hidden = false;
            $("#goal-error").innerHTML = `Add an API key in <a href="/settings">Settings</a>.`;
        }
    }

    async function renderHistory() {
        show("history");
        const data = await api("/api/sessions");
        const root = $("#history-list");
        if (!data.sessions.length) {
            root.innerHTML = `<p class="empty">No research runs yet.</p>`;
            return;
        }
        root.innerHTML = data.sessions.map((session) => `
            <a class="history-item" href="/s/${session.id}">
                <div>
                    <div>${escapeHtml(session.research_goal)}</div>
                    <small>${escapeHtml(session.status)} · ${session.n_hyps || 0} hypotheses · ${session.n_papers || 0} papers</small>
                </div>
                <small>${formatTime(session.updated_at)}</small>
            </a>
        `).join("");
    }

    async function renderSettings() {
        show("settings");
        fillSettingsForm();
    }

    async function renderSession(id, tab) {
        show("session");
        state.sessionId = id;
        state.tab = tab === "report" || tab === "literature" ? tab : "results";
        await refreshWorkspace();
        connectEvents(id);
        startPoll();
        const selected = new URLSearchParams(location.search).get("h");
        if (selected) state.selectedHypothesis = selected;
        paintSession();
    }

    async function refreshWorkspace() {
        state.workspace = await api(`/api/sessions/${state.sessionId}/workspace`);
        if (!state.selectedHypothesis && state.workspace.hypotheses[0]) {
            state.selectedHypothesis = state.workspace.hypotheses[0].id;
        }
    }

    function paintSession() {
        const data = state.workspace;
        if (!data) return;
        $("#session-goal").textContent = data.goal;
        $("#session-error").hidden = !data.error;
        $("#session-error").textContent = data.error || "";
        $("#pause-run").hidden = data.status !== "running";
        $("#resume-run").hidden = data.status !== "paused";
        $("#stages").innerHTML = data.stages.map((stage) =>
            `<li data-state="${stage.state}">${stage.label}</li>`
        ).join("");
        for (const link of $$("[data-tab]")) {
            link.classList.toggle("is-active", link.dataset.tab === state.tab);
            const href = state.tabPath(link.dataset.tab);
            link.setAttribute("href", href);
        }
        $("#tab-results").hidden = state.tab !== "results";
        $("#tab-literature").hidden = state.tab !== "literature";
        $("#tab-report").hidden = state.tab !== "report";
        paintResults();
        paintLiterature();
        paintReport();
    }

    state.tabPath = (tab) => {
        if (tab === "literature") return `/s/${state.sessionId}/literature`;
        if (tab === "report") return `/s/${state.sessionId}?view=report`;
        return `/s/${state.sessionId}`;
    };

    function paintResults() {
        const list = $("#hypothesis-list");
        const detail = $("#hypothesis-detail");
        const items = state.workspace?.hypotheses || [];
        if (!items.length) {
            list.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? "Working…" : "No hypotheses yet."}</p>`;
            detail.innerHTML = "";
            return;
        }
        list.innerHTML = items.map((item, index) => `
            <button class="hypothesis-item${item.id === state.selectedHypothesis ? " is-active" : ""}" data-hyp="${item.id}" type="button">
                <small>${String(index + 1).padStart(2, "0")} · ${item.elo}</small>
                <strong>${escapeHtml(item.title)}</strong>
                <span>${escapeHtml(item.summary)}</span>
            </button>
        `).join("");
        const current = items.find((item) => item.id === state.selectedHypothesis) || items[0];
        const scores = current.scores || {};
        detail.innerHTML = `
            ${current.body_html ? "" : `<h2>${escapeHtml(current.title)}</h2>`}
            <p class="scores">
                <span>Elo ${current.elo}</span>
                ${score("Novelty", scores.novelty)}
                ${score("Feasibility", scores.feasibility)}
                ${score("Grounding", scores.correctness)}
            </p>
            <div>${current.body_html || `<p>${escapeHtml(current.summary)}</p>`}</div>
            ${current.review_html ? `<h3>Review</h3>${current.review_html}` : ""}
            ${current.citations?.length ? `<h3>Literature</h3><ul class="cite-list">${current.citations.map((paper) =>
                `<li><a href="${escapeAttr(paper.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(paper.title)}</a></li>`
            ).join("")}</ul>` : ""}
        `;
    }

    function paintLiterature() {
        const query = ($("#lit-search").value || "").trim().toLowerCase();
        const source = $("#lit-source").value;
        let papers = state.workspace?.literature || [];
        if (query) {
            papers = papers.filter((paper) =>
                [paper.title, paper.authors, paper.abstract, paper.venue].join(" ").toLowerCase().includes(query)
            );
        }
        if (source) papers = papers.filter((paper) => paper.source === source);
        const root = $("#literature-list");
        if (!papers.length) {
            root.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? "Searching literature…" : "No papers retrieved yet."}</p>`;
            return;
        }
        root.innerHTML = papers.map((paper) => `
            <article class="paper" data-paper="${escapeAttr(paper.url)}">
                <button class="linkish" type="button" data-expand="${escapeAttr(paper.url)}">
                    <h2>${escapeHtml(paper.title)}</h2>
                </button>
                <small>${[paper.authors, paper.year, paper.venue || paper.source].filter(Boolean).map(escapeHtml).join(" · ")}</small>
                <div class="abstract" hidden>${escapeHtml(paper.abstract || "No abstract available.")}</div>
                <div class="paper-actions">
                    <a href="${escapeAttr(paper.url)}" target="_blank" rel="noopener noreferrer">Open</a>
                    ${paper.doi ? `<a href="https://doi.org/${escapeAttr(paper.doi)}" target="_blank" rel="noopener noreferrer">DOI</a>` : ""}
                </div>
            </article>
        `).join("");
    }

    function paintReport() {
        const body = $("#report-body");
        if (state.workspace?.report_html) body.innerHTML = state.workspace.report_html;
        else body.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? "The report will appear here." : "No report yet."}</p>`;
    }

    function connectEvents(sessionId) {
        if (state.source) state.source.close();
        state.source = new EventSource(`/api/sessions/${sessionId}/events`);
        state.source.onmessage = () => refreshWorkspace().then(paintSession).catch(() => {});
        state.source.addEventListener("hypothesis_created", () => refreshWorkspace().then(paintSession));
        state.source.addEventListener("agent_status", () => refreshWorkspace().then(paintSession));
        state.source.addEventListener("matchup_result", () => refreshWorkspace().then(paintSession));
        state.source.addEventListener("meta_review_chunk", () => refreshWorkspace().then(paintSession));
        state.source.addEventListener("raw_log", () => refreshWorkspace().then(paintSession));
    }

    function startPoll() {
        clearInterval(state.poll);
        state.poll = setInterval(() => {
            if (!state.sessionId) return;
            if (state.workspace && !["running", "paused"].includes(state.workspace.status)) return;
            refreshWorkspace().then(paintSession).catch(() => {});
        }, 4000);
    }

    function score(label, value) {
        if (value == null) return "";
        return `<span>${label} ${Math.round(value * 100)}</span>`;
    }

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
        }[char]));
    }
    function escapeAttr(value) { return escapeHtml(value); }
    function formatTime(value) {
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
    }

    async function boot() {
        await loadCatalog();
        const current = route();
        if (current.name === "home") await renderHome();
        else if (current.name === "history") await renderHistory();
        else if (current.name === "settings") await renderSettings();
        else await renderSession(current.id, current.tab);
    }

    $("#goal-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const error = $("#goal-error");
        error.hidden = true;
        if (!settings().api_key && state.catalog && !state.catalog.server_ready) {
            error.hidden = false;
            error.innerHTML = `Add an API key in <a href="/settings">Settings</a>.`;
            return;
        }
        const launch = $("#launch");
        launch.disabled = true;
        try {
            const minutes = Number($("#minutes").value || 30);
            const body = await api("/api/sessions", {
                method: "POST",
                body: JSON.stringify({
                    goal: $("#goal").value.trim(),
                    preferences: $("#preferences").value.trim(),
                    n_initial: Number($("#n-initial").value || defaults.n_initial || 3),
                    wall_clock_seconds: Math.max(300, Math.round(minutes * 60)),
                    budget_usd: Number($("#budget").value || defaults.budget_usd || 10),
                    workflow_mode: $("#workflow").value,
                }),
            });
            location.href = `/s/${body.session_id}`;
        } catch (err) {
            error.hidden = false;
            error.textContent = err.message;
        } finally {
            launch.disabled = false;
        }
    });

    $("#settings-form").addEventListener("submit", (event) => {
        event.preventDefault();
        saveSettings(currentSettingsFromForm());
        $("#api-key").value = "";
        fillSettingsForm();
        const status = $("#settings-status");
        status.hidden = false;
        status.classList.remove("is-error");
        status.textContent = "Saved";
    });

    $("#provider").addEventListener("change", () => {
        const meta = (state.catalog?.providers || []).find((item) => item.id === $("#provider").value);
        $("#model").value = meta?.default_model || "";
        $("#model-options").innerHTML = (meta?.models || []).map((model) => `<option value="${model}">`).join("");
        $("#base-url-field").hidden = !(meta?.needs_base_url || $("#provider").value === "openai_compatible");
    });

    $("#test-key").addEventListener("click", async () => {
        const status = $("#settings-status");
        status.hidden = false;
        status.classList.remove("is-error");
        status.textContent = "Testing…";
        const draft = currentSettingsFromForm();
        saveSettings(draft);
        try {
            const result = await api("/api/llm/test", { method: "POST" });
            status.textContent = result.detail || "Connected";
        } catch (err) {
            status.classList.add("is-error");
            status.textContent = err.message;
        }
    });

    $("#clear-key").addEventListener("click", () => {
        const current = settings();
        saveSettings({ ...current, api_key: "" });
        $("#api-key").value = "";
        fillSettingsForm();
        $("#settings-status").hidden = false;
        $("#settings-status").textContent = "Cleared";
    });

    $("#hypothesis-list").addEventListener("click", (event) => {
        const button = event.target.closest("[data-hyp]");
        if (!button) return;
        state.selectedHypothesis = button.dataset.hyp;
        paintResults();
        if (window.matchMedia("(max-width: 860px)").matches) {
            $("#hypothesis-detail").scrollIntoView({ behavior: "smooth", block: "start" });
        }
    });

    $("#literature-list").addEventListener("click", (event) => {
        const button = event.target.closest("[data-expand]");
        if (!button) return;
        const paper = button.closest(".paper");
        const abstract = $(".abstract", paper);
        abstract.hidden = !abstract.hidden;
        paper.classList.toggle("is-open", !abstract.hidden);
    });

    $("#lit-search").addEventListener("input", paintLiterature);
    $("#lit-source").addEventListener("change", paintLiterature);

    $("#pause-run").addEventListener("click", async () => {
        await api(`/api/sessions/${state.sessionId}/pause`, { method: "POST" });
        await refreshWorkspace();
        paintSession();
    });
    $("#resume-run").addEventListener("click", async () => {
        await api(`/api/sessions/${state.sessionId}/resume`, { method: "POST" });
        await refreshWorkspace();
        paintSession();
    });
    $("#export-md").addEventListener("click", () => {
        location.href = `/api/sessions/${state.sessionId}/report.md`;
    });
    $("#export-json").addEventListener("click", () => {
        location.href = `/api/sessions/${state.sessionId}/export.json`;
    });

    document.addEventListener("click", (event) => {
        const link = event.target.closest("a[href^='/']");
        if (!link || event.metaKey || event.ctrlKey || event.shiftKey || link.target === "_blank") return;
        const url = new URL(link.href);
        if (url.origin !== location.origin) return;
        event.preventDefault();
        history.pushState({}, "", url);
        boot().catch((err) => console.error(err));
    });
    window.addEventListener("popstate", () => boot().catch((err) => console.error(err)));

    boot().catch((err) => {
        console.error(err);
    });
})();
