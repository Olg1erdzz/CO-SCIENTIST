"use strict";

(() => {
    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
    const defaults = JSON.parse($("#app-defaults").textContent || "{}");
    const STORE = "co-scientist-llm";
    const LANG_STORE = "co-scientist-lang";

    const I18N = {
        zh: {
            history: "历史",
            settings: "设置",
            goalPlaceholder: "你想研究什么？",
            options: "选项",
            preferencesPlaceholder: "约束或背景",
            hypotheses: "假设数量",
            minutes: "时长（分钟）",
            budget: "预算",
            workflow: "流程",
            workflowGeneral: "通用研究",
            workflowAgentRl: "Agent-RL",
            start: "开始研究",
            needKey: "请先在<a href=\"/settings\">设置</a>中添加 API 密钥。",
            goalRequired: "请填写研究目标。",
            requestFailed: "请求失败",
            provider: "服务商",
            model: "模型",
            baseUrl: "接口地址",
            apiKey: "API 密钥",
            save: "保存",
            test: "测试",
            clear: "清除",
            saved: "已保存",
            cleared: "已清除",
            testing: "测试中…",
            connected: "已连接",
            keyRejected: "API 密钥被拒绝。",
            keyRequired: "请先填写 API 密钥。",
            baseUrlRequired: "请填写该服务商的接口地址。",
            savedInBrowser: "已保存在此浏览器",
            usingServerKey: "使用服务器密钥",
            pause: "暂停",
            resume: "继续",
            results: "结果",
            literature: "文献",
            report: "报告",
            searchPapers: "搜索文献",
            allSources: "全部来源",
            sourceWeb: "网页",
            sourceCited: "已引用",
            open: "打开",
            noAbstract: "暂无摘要。",
            working: "研究进行中…",
            noHypotheses: "还没有假设。",
            searchingLiterature: "正在检索文献…",
            noPapers: "还没有检索到文献。",
            reportPending: "报告完成后会显示在这里。",
            noReport: "还没有报告。",
            noRuns: "还没有研究记录。",
            review: "审阅",
            novelty: "新颖性",
            feasibility: "可行性",
            grounding: "依据",
            hypothesesCount: "个假设",
            papersCount: "篇文献",
            planning: "规划",
            stageLiterature: "文献",
            stageHypotheses: "假设",
            stageReview: "审阅",
            ranking: "排序",
            stageReport: "报告",
            status_running: "进行中",
            status_paused: "已暂停",
            status_done: "已完成",
            status_failed: "失败",
            status_aborted: "已中止",
        },
        en: {
            history: "History",
            settings: "Settings",
            goalPlaceholder: "What do you want to investigate?",
            options: "Options",
            preferencesPlaceholder: "Constraints or context",
            hypotheses: "Hypotheses",
            minutes: "Minutes",
            budget: "Budget",
            workflow: "Workflow",
            workflowGeneral: "General",
            workflowAgentRl: "Agent-RL",
            start: "Start",
            needKey: "Add an API key in <a href=\"/settings\">Settings</a>.",
            goalRequired: "Enter a research goal.",
            requestFailed: "Request failed",
            provider: "Provider",
            model: "Model",
            baseUrl: "Base URL",
            apiKey: "API key",
            save: "Save",
            test: "Test",
            clear: "Clear",
            saved: "Saved",
            cleared: "Cleared",
            testing: "Testing…",
            connected: "Connected",
            keyRejected: "The API key was rejected.",
            keyRequired: "Add an API key first.",
            baseUrlRequired: "Add a base URL for this provider.",
            savedInBrowser: "Saved in this browser",
            usingServerKey: "Using server key",
            pause: "Pause",
            resume: "Resume",
            results: "Results",
            literature: "Literature",
            report: "Report",
            searchPapers: "Search papers",
            allSources: "All sources",
            sourceWeb: "Web",
            sourceCited: "Cited",
            open: "Open",
            noAbstract: "No abstract available.",
            working: "Working…",
            noHypotheses: "No hypotheses yet.",
            searchingLiterature: "Searching literature…",
            noPapers: "No papers retrieved yet.",
            reportPending: "The report will appear here.",
            noReport: "No report yet.",
            noRuns: "No research runs yet.",
            review: "Review",
            novelty: "Novelty",
            feasibility: "Feasibility",
            grounding: "Grounding",
            hypothesesCount: "hypotheses",
            papersCount: "papers",
            planning: "Planning",
            stageLiterature: "Literature",
            stageHypotheses: "Hypotheses",
            stageReview: "Review",
            ranking: "Ranking",
            stageReport: "Report",
            status_running: "running",
            status_paused: "paused",
            status_done: "done",
            status_failed: "failed",
            status_aborted: "aborted",
        },
    };

    const STAGE_KEYS = {
        planning: "planning",
        literature: "stageLiterature",
        hypotheses: "stageHypotheses",
        review: "stageReview",
        ranking: "ranking",
        report: "stageReport",
    };

    const state = {
        catalog: null,
        sessionId: null,
        workspace: null,
        selectedHypothesis: null,
        source: null,
        tab: "results",
        poll: null,
        lang: "zh",
    };

    function currentLang() {
        try {
            return localStorage.getItem(LANG_STORE) === "en" ? "en" : "zh";
        } catch {
            return "zh";
        }
    }

    function t(key) {
        return (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
    }

    function localizeMessage(message) {
        const map = {
            "Add an API key in Settings": t("needKey").replace(/<[^>]+>/g, ""),
            "The API key was rejected.": t("keyRejected"),
            "Add an API key first.": t("keyRequired"),
            "Add a base URL for this provider.": t("baseUrlRequired"),
            "Connected": t("connected"),
            "Request failed": t("requestFailed"),
            "Research goal must not be blank": t("goalRequired"),
        };
        return map[message] || message;
    }

    function applyI18n() {
        state.lang = currentLang();
        document.documentElement.lang = state.lang === "en" ? "en" : "zh-CN";
        for (const node of $$("[data-i18n]")) node.textContent = t(node.dataset.i18n);
        for (const node of $$("[data-i18n-placeholder]")) node.setAttribute("placeholder", t(node.dataset.i18nPlaceholder));
        for (const button of $$("[data-lang]")) {
            const active = button.dataset.lang === state.lang;
            button.classList.toggle("is-active", active);
            button.setAttribute("aria-pressed", active ? "true" : "false");
        }
        if (state.catalog) fillSettingsForm();
    }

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
            const detail = typeof body.detail === "string" ? body.detail : t("requestFailed");
            const error = new Error(localizeMessage(detail));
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
        $("#api-key").placeholder = current.api_key ? t("savedInBrowser") : (meta?.server_key ? t("usingServerKey") : "");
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
            $("#goal-error").innerHTML = t("needKey");
        }
    }

    async function renderHistory() {
        show("history");
        const data = await api("/api/sessions");
        const root = $("#history-list");
        if (!data.sessions.length) {
            root.innerHTML = `<p class="empty">${t("noRuns")}</p>`;
            return;
        }
        root.innerHTML = data.sessions.map((session) => `
            <a class="history-item" href="/s/${session.id}">
                <div>
                    <div>${escapeHtml(session.research_goal)}</div>
                    <small>${escapeHtml(t(`status_${session.status}`) || session.status)} · ${session.n_hyps || 0} ${t("hypothesesCount")} · ${session.n_papers || 0} ${t("papersCount")}</small>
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
            `<li data-state="${stage.state}">${escapeHtml(t(STAGE_KEYS[stage.id] || stage.id))}</li>`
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
            list.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? t("working") : t("noHypotheses")}</p>`;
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
                ${score(t("novelty"), scores.novelty)}
                ${score(t("feasibility"), scores.feasibility)}
                ${score(t("grounding"), scores.correctness)}
            </p>
            <div>${current.body_html || `<p>${escapeHtml(current.summary)}</p>`}</div>
            ${current.review_html ? `<h3>${t("review")}</h3>${current.review_html}` : ""}
            ${current.citations?.length ? `<h3>${t("literature")}</h3><ul class="cite-list">${current.citations.map((paper) =>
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
            root.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? t("searchingLiterature") : t("noPapers")}</p>`;
            return;
        }
        root.innerHTML = papers.map((paper) => `
            <article class="paper" data-paper="${escapeAttr(paper.url)}">
                <button class="linkish" type="button" data-expand="${escapeAttr(paper.url)}">
                    <h2>${escapeHtml(paper.title)}</h2>
                </button>
                <small>${[paper.authors, paper.year, paper.venue || paper.source].filter(Boolean).map(escapeHtml).join(" · ")}</small>
                <div class="abstract" hidden>${escapeHtml(paper.abstract || t("noAbstract"))}</div>
                <div class="paper-actions">
                    <a href="${escapeAttr(paper.url)}" target="_blank" rel="noopener noreferrer">${t("open")}</a>
                    ${paper.doi ? `<a href="https://doi.org/${escapeAttr(paper.doi)}" target="_blank" rel="noopener noreferrer">DOI</a>` : ""}
                </div>
            </article>
        `).join("");
    }

    function paintReport() {
        const body = $("#report-body");
        if (state.workspace?.report_html) body.innerHTML = state.workspace.report_html;
        else body.innerHTML = `<p class="empty">${state.workspace?.status === "running" ? t("reportPending") : t("noReport")}</p>`;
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
        return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(state.lang === "en" ? "en" : "zh-CN");
    }

    async function refreshCurrentView() {
        const current = route();
        if (current.name === "home") await renderHome();
        else if (current.name === "history") await renderHistory();
        else if (current.name === "settings") await renderSettings();
        else if (state.workspace && state.sessionId === current.id) paintSession();
        else await renderSession(current.id, current.tab);
    }

    async function boot() {
        applyI18n();
        if (!state.catalog) await loadCatalog();
        await refreshCurrentView();
    }

    $("#goal-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const error = $("#goal-error");
        error.hidden = true;
        if (!$("#goal").value.trim()) {
            error.hidden = false;
            error.textContent = t("goalRequired");
            return;
        }
        if (!settings().api_key && state.catalog && !state.catalog.server_ready) {
            error.hidden = false;
            error.innerHTML = t("needKey");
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
                    language: state.lang,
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
        status.textContent = t("saved");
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
        status.textContent = t("testing");
        const draft = currentSettingsFromForm();
        saveSettings(draft);
        try {
            const result = await api("/api/llm/test", { method: "POST" });
            status.textContent = localizeMessage(result.detail || "Connected");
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
        $("#settings-status").textContent = t("cleared");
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

    for (const button of $$("[data-lang]")) {
        button.addEventListener("click", () => {
            localStorage.setItem(LANG_STORE, button.dataset.lang === "en" ? "en" : "zh");
            applyI18n();
            refreshCurrentView().catch((err) => console.error(err));
        });
    }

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
