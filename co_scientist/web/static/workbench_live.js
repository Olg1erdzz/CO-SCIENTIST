"use strict";

// Phase 3 engines: local deterministic simulation or database-backed SSE.
(() => {
    const $ = (selector) => document.querySelector(selector);
    const app = window.Workbench;
    if (!app) return;
    const engine = { mode: "simulation", running: false, timer: null, step: 0, source: null, session: "", connected: false, refreshing: false, refreshAgain: false, seen: new Set(), liveReport: false };
    const logs = [];
    let logFilter = "all";
    let logOpen = false;
    let logRenderTimer = null;
    const demoBaseline = structuredClone(app.snapshots);
    const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const simulationSteps = [
        { agent: "generation", status: "complete", message: "Seed hypotheses indexed · 06 candidates" },
        { agent: "reflection", status: "running", message: "Checking mechanism and verification assumptions" },
        { agent: "reflection", status: "complete", message: "Evidence review persisted · 02 risks identified" },
        { agent: "ranking", status: "running", match: ["H-04", "H-02"], delta: 8, message: "H-04 vs H-02 · comparing experimental grounding" },
        { agent: "ranking", status: "complete", match: ["H-04", "H-02"], delta: 8, message: "H-04 defeated H-02 · stronger verification design" },
        { agent: "ranking", status: "complete", match: ["H-05", "H-03"], delta: 7, message: "H-05 defeated H-03 · clearer coverage mechanism" },
        { agent: "proximity", status: "complete", message: "Proximity graph updated · lineage edges verified" },
        { agent: "evolution", status: "running", message: "Crossover branch proposed · H-02 × H-05" },
        { agent: "evolution", status: "complete", match: ["H-04", "H-01"], delta: 5, message: "Evolved hypothesis H-04 retained in tournament" },
        { agent: "metareview", status: "running", message: "Synthesizing research gaps and experimental roadmap" },
        { agent: "metareview", status: "complete", message: "Meta-review snapshot committed · iteration 03" },
        { agent: "ranking", status: "complete", match: ["H-02", "H-01"], delta: 4, message: "H-02 defeated H-01 · improved robustness to label noise" },
    ];

    function setConnection(label, status = "idle") {
        $("#connection-label").textContent = label;
        $("#connection-state").dataset.status = status;
        document.body.classList.toggle("engine-running", engine.running);
    }

    function updateRunButton() {
        $("#run-toggle").textContent = engine.mode === "simulation" ? (engine.running ? "Pause" : engine.step >= simulationSteps.length ? "Restart" : "Start") : engine.connected ? "Disconnect" : app.snapshots.live?.status === "paused" ? "Resume" : app.snapshots.live?.status === "running" ? "Pause" : "Connect";
        $("#reset-simulation").hidden = engine.mode !== "simulation";
        $("#live-session").hidden = engine.mode !== "live";
        $("#domain-select").hidden = engine.mode === "live";
    }

    function appendLog(agent, message, timestamp = Date.now()) {
        const entry = { agent, message, timestamp, id: `${timestamp}:${logs.length}` };
        logs.push(entry); if (logs.length > 500) logs.shift();
        if (logRenderTimer) window.clearTimeout(logRenderTimer);
        logRenderTimer = window.setTimeout(renderLogs, 50);
        const filter = $("#log-agent-filter");
        if (![...filter.options].some((option) => option.value === agent)) {
            const option = document.createElement("option"); option.value = agent; option.textContent = agent; filter.append(option);
        }
        $("#latest-event").textContent = `[${formatTime(timestamp)}] ${agent}: ${message}`;
        renderLogs();
    }

    function formatTime(timestamp) { return new Date(timestamp).toLocaleTimeString("en-GB", { hour12: false }); }
    function renderLogs() {
        const visible = logs.filter((entry) => logFilter === "all" || entry.agent === logFilter);
        const stream = $("#log-stream");
        const atBottom = stream.scrollHeight - stream.scrollTop - stream.clientHeight < 24;
        stream.replaceChildren(...visible.map((entry) => {
            const item = document.createElement("li");
            const time = document.createElement("time"); time.textContent = formatTime(entry.timestamp);
            const agent = document.createElement("span"); agent.className = "log-agent"; agent.textContent = entry.agent;
            const message = document.createElement("span"); message.textContent = entry.message;
            item.append(time, agent, message); return item;
        }));
        $("#log-count").textContent = `${String(visible.length).padStart(2, "0")} EVENTS`;
        if (atBottom || logOpen) stream.scrollTop = stream.scrollHeight;
    }

    function toggleLog(force) {
        logOpen = typeof force === "boolean" ? force : !logOpen;
        $("#log-panel").hidden = !logOpen; $("#log-toggle").setAttribute("aria-expanded", String(logOpen));
        $("#log-state").textContent = logOpen ? "EXPANDED · `" : "COLLAPSED · `";
        $("#telemetry-drawer").classList.toggle("is-expanded", logOpen);
        document.body.classList.toggle("log-expanded", logOpen);
        if (logOpen) renderLogs();
    }

    function setAgent(agent, status) {
        const rail = $(`[data-rail-domain="${app.state.domain}"]`);
        const names = [...rail.querySelectorAll(".agent-name")];
        const row = names.find((element) => element.textContent.toLowerCase() === agent.toLowerCase())?.closest("li");
        if (row) row.querySelector(".agent-state").className = `agent-state state-${status}`;
    }

    function flashRows(ids) {
        for (const id of ids) {
            const row = $(`[data-arena-domain="${app.state.domain}"] .hypothesis-row[data-hypothesis="${CSS.escape(id)}"]`);
            if (!row) continue;
            row.classList.remove("is-updated"); void row.offsetWidth; row.classList.add("is-updated");
            setTimeout(() => row.classList.remove("is-updated"), reducedMotion ? 0 : 600);
        }
    }

    function applySimulatedMatch(ids, delta) {
        if (!delta) return;
        const [winnerId, loserId] = ids;
        const winner = app.snapshots[app.state.domain].hypotheses.find((item) => item.id === winnerId);
        const loser = app.snapshots[app.state.domain].hypotheses.find((item) => item.id === loserId);
        if (!winner || !loser) return;
        winner.elo += delta; winner.wins += 1; loser.elo = Math.max(0, loser.elo - delta); loser.losses += 1;
        winner.matchups.unshift({ opponent: loserId, outcome: "WIN", delta: `+${delta}`, rationale: "Simulated pairwise preference grounded in the verification pathway." });
        loser.matchups.unshift({ opponent: winnerId, outcome: "LOSS", delta: `−${delta}`, rationale: "Simulated pairwise comparison favored the opposing mechanism." });
        const scroll = $(".arena-canvas").scrollTop;
        app.refresh(); $(".arena-canvas").scrollTop = scroll; flashRows(ids);
    }

    function runSimulationStep() {
        if (!engine.running || engine.mode !== "simulation") return;
        if (engine.step >= simulationSteps.length) {
            engine.running = false; clearInterval(engine.timer); setConnection("DEMO COMPLETE", "complete"); updateRunButton(); return;
        }
        const event = simulationSteps[engine.step++];
        appendLog(event.agent, event.message); setAgent(event.agent, event.status);
        if (event.status === "complete" && event.match) applySimulatedMatch(event.match, event.delta);
        const iteration = Math.min(5, 3 + Math.floor(engine.step / 6));
        $("#context-iteration").textContent = `ITER ${String(iteration).padStart(2, "0")} / 05`;
        const paperIteration = $("#paper-iteration"); if (paperIteration) paperIteration.textContent = String(iteration).padStart(2, "0");
        document.body.classList.toggle("is-running", engine.running);
        updateRunButton();
    }

    function stopSimulation() {
        engine.running = false; clearInterval(engine.timer); engine.timer = null;
        document.body.classList.remove("is-running"); setConnection("DEMO PAUSED"); updateRunButton();
    }

    function startSimulation() {
        if (engine.step >= simulationSteps.length) resetSimulation(false);
        engine.running = true; setConnection("SIMULATION LIVE", "running");
        clearInterval(engine.timer); runSimulationStep(); engine.timer = setInterval(runSimulationStep, 1100); updateRunButton();
    }

    function resetSimulation(shouldLog = true) {
        stopSimulation(); engine.step = 0;
        for (const domain of Object.keys(demoBaseline)) app.snapshots[domain] = structuredClone(demoBaseline[domain]);
        app.refresh(); $("#context-iteration").textContent = "ITER 03 / 05";
        setConnection("STATIC DEMO"); if (shouldLog) appendLog("supervisor", "Simulation reset to baseline snapshot");
    }

    function closeSSE() {
        if (engine.source) { engine.source.close(); engine.source = null; }
        engine.connected = false; document.body.classList.remove("is-running"); updateRunButton();
    }

    async function fetchJSON(url, options) {
        const response = await fetch(url, options);
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || `${response.status} ${response.statusText}`);
        }
        return response.json();
    }

    async function loadSessions(preferredId = "") {
        try {
            const result = await fetchJSON("/api/sessions");
            const select = $("#live-session");
            select.replaceChildren(...result.sessions.map((session) => {
                const option = document.createElement("option"); option.value = session.id;
                option.textContent = `${session.research_goal} · ${session.status}`;
                option.title = `${session.research_goal} · ${session.status}`;
                option.setAttribute("aria-label", `${session.research_goal} · ${session.status}`);
                return option;
            }));
            if (!result.sessions.length) {
                const option = document.createElement("option"); option.value = ""; option.textContent = "No live sessions — create research"; select.append(option);
                $("#research-title").textContent = "No live research session";
                setConnection("NO LIVE SESSION"); appendLog("supervisor", "Create a research session to use Live SSE");
            }
            if (preferredId && result.sessions.some((session) => session.id === preferredId)) select.value = preferredId;
            return select.value;
        } catch (error) { appendLog("supervisor", `Session list failed: ${error.message}`); return ""; }
    }

    async function loadLiveSnapshot({ connect = false } = {}) {
        if (!engine.session) return;
        if (engine.refreshing) { engine.refreshAgain = true; return; }
        engine.refreshing = true;
        try {
            const data = await fetchJSON(`/api/sessions/${encodeURIComponent(engine.session)}/workbench`);
            if (app.snapshots.live) data.reportMarkdown = app.snapshots.live.reportMarkdown;
            if (data.report && !data.reportMarkdown && !engine.liveReport) {
                const report = await fetch(`/api/sessions/${encodeURIComponent(engine.session)}/report.md`);
                if (report.ok) { data.reportMarkdown = await report.text(); engine.liveReport = true; }
            }
            app.snapshots.live = data;
            $("#research-title").textContent = data.title; $("#research-title").title = data.title;
            $("#active-domain-label").textContent = data.short;
            if (!app.state.selected || !data.hypotheses.some((item) => item.id === app.state.selected)) app.state.selected = data.hypotheses[0]?.id || "";
            const scroll = $(".arena-canvas").scrollTop; app.refresh(); $(".arena-canvas").scrollTop = scroll;
            $("#context-iteration").textContent = `${data.hypotheses.length} HYPOTHESES`;
            $(".rail-footnote .micro-label").textContent = "DATABASE-BACKED RESEARCH SESSION";
            $(".rail-footnote .mono").textContent = `LIVE / ${data.status.toUpperCase()}`;
            updateRunButton();
            if (connect) connectSSE();
        } catch (error) { appendLog("supervisor", `Live snapshot failed: ${error.message}`); setConnection("LIVE ERROR", "error"); }
        finally {
            engine.refreshing = false;
            if (engine.refreshAgain) { engine.refreshAgain = false; await loadLiveSnapshot(); }
        }
    }

    function parseSSE(event) {
        try {
            const data = JSON.parse(event.data);
            if (data.v !== 1 || data.session_id !== engine.session) return;
            const eventId = event.lastEventId || `${data.ts}:${data.type}`;
            if (engine.seen.has(eventId)) return;
            engine.seen.add(eventId); if (engine.seen.size > 1000) engine.seen = new Set([...engine.seen].slice(-500));
            const payload = data.payload || {};
            if (data.type === "raw_log") appendLog(payload.agent || "supervisor", payload.message || "event", data.ts);
            else if (data.type === "agent_status") {
                setAgent(payload.agent, payload.status); appendLog(payload.agent, `status → ${payload.status}`, data.ts);
                if (payload.agent === "supervisor" && ["complete", "error"].includes(payload.status)) {
                    closeSSE();
                    if (payload.status === "error") setConnection("RESEARCH FAILED", "error");
                    loadLiveSnapshot();
                }
            } else if (data.type === "hypothesis_created") {
                appendLog("generation", `${payload.hypothesis_ids?.length || 1} hypothesis artifact(s) created`, data.ts); loadLiveSnapshot();
            } else if (data.type === "matchup_result") {
                const ids = payload.hypothesis_ids || [];
                appendLog("ranking", `Matchup committed${ids.length ? `: ${ids.join(" / ")}` : ""}`, data.ts);
                loadLiveSnapshot().then(() => flashRows(ids));
            } else if (data.type === "meta_review_chunk") {
                appendLog("metareview", payload.final ? "Final report available" : "Meta-review update", data.ts);
                if (payload.text && app.snapshots.live) { app.snapshots.live.reportMarkdown = (app.snapshots.live.reportMarkdown || "") + payload.text; app.refresh(); }
                if (payload.final) loadLiveSnapshot();
            }
        } catch (error) { appendLog("supervisor", `Invalid SSE event ignored: ${error.message}`); }
    }

    function connectSSE() {
        closeSSE(); if (!engine.session) return;
        setConnection("SSE CONNECTING", "running");
        const source = new EventSource(`/api/sessions/${encodeURIComponent(engine.session)}/events`); engine.source = source;
        for (const type of ["agent_status", "hypothesis_created", "matchup_result", "meta_review_chunk", "raw_log"]) source.addEventListener(type, parseSSE);
        source.onopen = () => { engine.connected = true; setConnection("SSE LIVE", "running"); appendLog("supervisor", `SSE connected · ${engine.session}`); updateRunButton(); };
        source.onerror = () => { if (engine.source === source) setConnection("SSE RECONNECTING", "error"); };
    }

    async function setMode(mode, preferredSession = "") {
        stopSimulation(); closeSSE(); engine.mode = mode; document.body.dataset.engine = mode;
        if (mode === "simulation") {
            $("#domain-select").hidden = false; $("#domain-select").value = "agent_rl"; app.setDomain?.("agent_rl");
            // Domain select is handled by its existing listener when changed by the user.
            $("#domain-select").dispatchEvent(new Event("change"));
            $(".snapshot-stamp").textContent = "SIMULATION / ITER 03";
            $(".rail-footnote .micro-label").textContent = "STATIC RESEARCH SNAPSHOT"; $(".rail-footnote .mono").textContent = "DEMO / LOCAL SIMULATION";
            setConnection("STATIC DEMO");
        } else {
            const session = await loadSessions(preferredSession);
            if (!app.snapshots.live) app.installLive({ id: "live", short: "LIVE", title: "Loading live session", goal: "", mode: "live", references: {}, hypotheses: [], agents: [], weights: {} });
            $("#domain-select").value = "live"; app.setDomain?.("live"); $("#domain-select").dispatchEvent(new Event("change"));
            engine.session = session; setConnection(session ? "LIVE READY" : "NO LIVE SESSION");
            if (session) await loadLiveSnapshot({ connect: true });
            $(".snapshot-stamp").textContent = "LIVE FASTAPI / SSE";
        }
        updateRunButton();
    }

    async function controlLive() {
        if (!engine.session) { window.location.href = "/sessions/new"; return; }
        if (engine.connected) { closeSSE(); setConnection("SSE DISCONNECTED"); return; }
        const status = app.snapshots.live?.status;
        if (["running", "paused"].includes(status)) {
            const endpoint = status === "running" ? "pause" : "resume";
            try {
                await fetchJSON(`/api/sessions/${encodeURIComponent(engine.session)}/${endpoint}`, { method: "POST" });
                appendLog("supervisor", `Session ${endpoint} requested`); await loadLiveSnapshot({ connect: endpoint === "resume" });
            } catch (error) { appendLog("supervisor", `Session control failed: ${error.message}`); }
        } else await loadLiveSnapshot({ connect: true });
    }

    function demoMarkdown() {
        const data = app.snapshots[app.state.domain];
        const rows = [...data.hypotheses].sort((a, b) => b.elo - a.elo).map((item, index) => `| ${index + 1} | ${item.id} | ${item.title.replace(/\|/g, "\\|")} | ${item.elo} | ${item.wins}W–${item.losses}L | ${item.novelty} | ${item.feasibility} |`);
        return `# Co-Scientist Research Report\n\n**Research goal.** ${data.title}\n\n**Mode.** Illustrative simulation — not empirical results.\n\n## Executive Synthesis\n\n${data.goal}\n\n## Tournament\n\n| Rank | ID | Hypothesis | Elo | Record | Novelty | Feasibility |\n|---:|---|---|---:|---:|---:|---:|\n${rows.join("\n")}\n\n## Research Gaps\n\n${data.gaps}\n\n## Recommended Experimental Roadmap\n\n${data.roadmap.map((step, index) => `${index + 1}. ${step}`).join("\n")}\n\n## Hypothesis Evidence\n\n${data.hypotheses.map((item) => `### ${item.id} · ${item.title}\n\n${item.summary}\n\n**Mechanism.** ${item.mechanism}\n\n**Verification.** ${item.experiment}`).join("\n\n")}\n`;
    }

    async function exportMarkdown() {
        if (engine.mode === "live") {
            if (!engine.session) return;
            try {
                const response = await fetch(`/api/sessions/${encodeURIComponent(engine.session)}/report.md`);
                if (!response.ok) throw new Error("Final report is not available yet");
                download(await response.text(), `co-scientist-${engine.session}.md`, "text/markdown;charset=utf-8");
            } catch (error) { appendLog("supervisor", `Export failed: ${error.message}`); }
        } else download(demoMarkdown(), `co-scientist-${app.state.domain}-simulation.md`, "text/markdown;charset=utf-8");
    }

    function download(content, filename, type) {
        const url = URL.createObjectURL(new Blob([content], { type }));
        const link = document.createElement("a"); link.href = url; link.download = filename; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
        appendLog("supervisor", `Markdown report exported · ${filename}`);
    }

    async function printPDF() {
        if (app.state.view !== "review") app.switchView("review");
        document.body.classList.add("printing-report");
        const cleanup = () => document.body.classList.remove("printing-report");
        window.addEventListener("afterprint", cleanup, { once: true });
        window.print(); setTimeout(cleanup, 1000);
    }

    $("#run-toggle").addEventListener("click", () => engine.mode === "simulation" ? (engine.running ? stopSimulation() : startSimulation()) : controlLive());
    $("#reset-simulation").addEventListener("click", () => resetSimulation());
    $("#mode-select").addEventListener("change", (event) => {
        setMode(event.target.value);
        const url = new URL(location.href); url.searchParams.delete("session_id"); history.replaceState(null, "", url);
    });
    $("#live-session").addEventListener("change", async (event) => {
        closeSSE(); engine.session = event.target.value; engine.liveReport = false; app.state.selected = "";
        const url = new URL(location.href);
        if (engine.session) url.searchParams.set("session_id", engine.session); else url.searchParams.delete("session_id");
        history.replaceState(null, "", url); await loadLiveSnapshot({ connect: true });
    });
    $("#log-toggle").addEventListener("click", () => toggleLog());
    $("#log-agent-filter").addEventListener("change", (event) => { logFilter = event.target.value; renderLogs(); });
    $("#copy-logs").addEventListener("click", async () => {
        const text = logs.filter((entry) => logFilter === "all" || entry.agent === logFilter).map((entry) => `[${formatTime(entry.timestamp)}] ${entry.agent}: ${entry.message}`).join("\n");
        try { await navigator.clipboard.writeText(text); $("#copy-logs").textContent = "Copied"; }
        catch { const area = document.createElement("textarea"); area.value = text; document.body.append(area); area.select(); document.execCommand("copy"); area.remove(); $("#copy-logs").textContent = "Copied"; }
        setTimeout(() => $("#copy-logs").textContent = "Copy log", 1200);
    });
    $("#export-md").addEventListener("click", exportMarkdown); $("#export-pdf").addEventListener("click", printPDF);
    window.WorkbenchEngine = {
        demoMarkdown,
        async openSession(sessionId) {
            engine.session = sessionId; engine.liveReport = false; app.state.selected = "";
            if (engine.mode !== "live") {
                $("#mode-select").value = "live";
                await setMode("live", sessionId);
            } else {
                await loadSessions(sessionId);
                $("#live-session").value = sessionId;
                closeSSE(); await loadLiveSnapshot({ connect: true });
            }
        },
    };

    document.addEventListener("keydown", (event) => {
        const editing = event.target.closest("input, textarea, select, [contenteditable='true']");
        if (event.key === "Escape") {
            toggleLog(false); document.activeElement?.blur(); return;
        }
        if (editing || event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key.toLowerCase() === "j") { event.preventDefault(); app.moveSelection(1); }
        else if (event.key.toLowerCase() === "k") { event.preventDefault(); app.moveSelection(-1); }
        else if (["1", "2", "3"].includes(event.key)) { event.preventDefault(); app.switchView({ 1: "tournament", 2: "evolution", 3: "review" }[event.key]); }
        else if (event.key === "`") { event.preventDefault(); toggleLog(); }
    });
    window.addEventListener("beforeunload", closeSSE);
    updateRunButton(); setConnection("STATIC DEMO");
    const initialParams = new URLSearchParams(location.search);
    if (initialParams.get("mode") === "live") { $("#mode-select").value = "live"; setMode("live", initialParams.get("session_id") || ""); }
})();
