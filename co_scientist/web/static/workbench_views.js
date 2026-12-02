"use strict";

// Shared view controller. Runtime state is supplied by the Phase 3 engine.
const dataElement = document.getElementById("workbench-data");
if (dataElement) {
    const snapshots = JSON.parse(dataElement.textContent);
    const state = { domain: "agent_rl", view: "tournament", selected: "H-04", filter: "all" };
    const $ = (selector) => document.querySelector(selector);
    const $$ = (selector) => [...document.querySelectorAll(selector)];
    const escapeHTML = (value) => String(value).replace(/[&<>"']/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[char]);
    const esc = escapeHTML;

    function snapshot() { return snapshots[state.domain]; }
    function hypothesis(hid = state.selected) { return snapshot()?.hypotheses.find((item) => item.id === hid); }
    function notify(name, detail = {}) { document.dispatchEvent(new CustomEvent(`workbench:${name}`, { detail })); }
    function fillList(selector, values) {
        const list = $(selector);
        list.replaceChildren(...(values.length ? values : ["No recorded evidence in this category."]).map((value) => {
            const item = document.createElement("li"); item.textContent = value; return item;
        }));
    }

    function renderMatchups(item) {
        $("#matchup-record").textContent = `${String(item.wins).padStart(2, "0")}W — ${String(item.losses).padStart(2, "0")}L`;
        const nodes = item.matchups.map((match) => {
            const article = document.createElement("article"); article.className = "matchup-item";
            const opponent = document.createElement("button"); opponent.type = "button";
            opponent.className = "matchup-opponent"; opponent.dataset.selectHypothesis = match.opponent;
            opponent.textContent = match.opponent;
            const outcome = document.createElement("span"); outcome.className = `matchup-outcome outcome-${match.outcome.toLowerCase()}`;
            outcome.textContent = match.outcome; opponent.append(outcome);
            const delta = document.createElement("span"); delta.className = "matchup-change";
            delta.textContent = `${match.delta} ELO`;
            const rationale = document.createElement("p"); rationale.textContent = match.rationale;
            article.append(opponent, delta, rationale); return article;
        });
        if (!nodes.length) {
            const empty = document.createElement("p"); empty.className = "inspector-footnote";
            empty.textContent = "No pairwise matches recorded for this hypothesis."; nodes.push(empty);
        }
        $("#matchup-list").replaceChildren(...nodes);
    }

    function renderCitations(item) {
        $("#citation-hypothesis-id").textContent = item.id;
        const nodes = item.citations.map((referenceId) => {
            const reference = snapshot().references[referenceId];
            if (!reference) return null;
            const article = document.createElement("article"); article.className = "reference-item";
            const index = document.createElement("span"); index.className = "reference-index"; index.textContent = `[${reference.id}]`;
            const title = document.createElement("h3"); title.textContent = reference.title;
            const byline = document.createElement("p"); byline.className = "reference-byline";
            byline.textContent = `${reference.authors} · ${reference.year} · ${reference.venue}`;
            const note = document.createElement("blockquote"); note.textContent = reference.note;
            const link = document.createElement("a"); link.className = "reference-link"; link.href = reference.url;
            link.target = "_blank"; link.rel = "noopener noreferrer"; link.textContent = reference.identifier;
            const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            icon.setAttribute("viewBox", "0 0 24 24"); icon.setAttribute("fill", "none");
            icon.setAttribute("stroke", "currentColor"); icon.setAttribute("stroke-width", "1.5"); icon.setAttribute("aria-hidden", "true");
            const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
            path.setAttribute("d", "M14 5h5v5M19 5l-8 8M18 13v5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5");
            icon.append(path); link.append(icon); article.append(index, title, byline, note, link); return article;
        }).filter(Boolean);
        if (!nodes.length) {
            const empty = document.createElement("p"); empty.className = "inspector-footnote";
            empty.textContent = "No literature citations have been persisted for this hypothesis."; nodes.push(empty);
        }
        $("#citation-list").replaceChildren(...nodes);
    }

    function renderInspector() {
        const item = hypothesis(); if (!item) return;
        $("#selected-id").textContent = item.id; $("#selected-elo").textContent = item.elo;
        $("#selected-title").textContent = item.title; $("#selected-summary").textContent = item.summary;
        $("#selected-novelty").textContent = item.novelty; $("#selected-grounding").textContent = item.grounding;
        $("#selected-feasibility").textContent = item.feasibility;
        const badge = $("#selected-state"); badge.textContent = item.state; badge.className = `state-label state-${item.state}`;
        $("#reflection-mechanism").textContent = item.mechanism;
        fillList("#reflection-strengths", item.strengths); fillList("#reflection-flaws", item.flaws);
        $("#reflection-experiment").textContent = item.experiment; renderMatchups(item); renderCitations(item);
    }

    function selectHypothesis(hid) {
        if (!hypothesis(hid)) return;
        state.selected = hid;
        for (const row of $$(".hypothesis-row")) {
            const selected = row.closest("[data-arena-domain]").dataset.arenaDomain === state.domain && row.dataset.hypothesis === hid;
            row.classList.toggle("is-selected", selected); row.setAttribute("aria-selected", String(selected));
        }
        for (const node of $$(".lineage-node")) {
            const selected = node.closest("[data-arena-domain]").dataset.arenaDomain === state.domain && node.dataset.hypothesis === hid;
            node.classList.toggle("is-selected", selected); node.setAttribute("aria-pressed", String(selected));
        }
        renderInspector(); notify("selection", { id: hid });
    }

    function switchView(view) {
        state.view = view;
        for (const tab of $$("[data-view]")) {
            const selected = tab.dataset.view === view; tab.classList.toggle("is-active", selected); tab.setAttribute("aria-selected", String(selected));
        }
        for (const panel of $$("[data-arena-view]")) panel.hidden = panel.dataset.arenaView !== view;
        const status = { tournament: "ELO TOURNAMENT", evolution: "DIRECTED LINEAGE", review: "META-REVIEW SYNTHESIS" };
        $("#arena-view-status").textContent = `${status[view]} · ${document.body.dataset.engine === "live" ? "LIVE SESSION" : "SIMULATION"}`;
        $(".arena-canvas").scrollTop = 0;
    }

    function setInspectorTab(tabName) {
        for (const tab of $$("[data-inspector-tab]")) {
            const selected = tab.dataset.inspectorTab === tabName;
            tab.classList.toggle("is-active", selected); tab.setAttribute("aria-selected", String(selected)); tab.tabIndex = selected ? 0 : -1;
        }
        for (const panel of $$("[data-inspector-panel]")) panel.hidden = panel.dataset.inspectorPanel !== tabName;
    }

    function rowHTML(item, index) {
        const total = item.wins + item.losses;
        const rankChange = index === 0 ? "↑2" : index === 1 ? "↑1" : index < 5 ? "—" : "↓1";
        const lineage = item.parents.length ? `${item.origin} from ${item.parents.join(" × ")}` : `${item.origin} hypothesis`;
        const status = item.state.toLowerCase() === "pruned" ? "pruned" : item.origin.toLowerCase();
        return `<tr class="hypothesis-row${item.id === state.selected ? " is-selected" : ""}" data-hypothesis="${esc(item.id)}" data-status="${esc(status)}" data-elo="${item.elo}" data-win-rate="${total ? item.wins / total : 0}" data-novelty="${item.novelty}" tabindex="0" aria-selected="${item.id === state.selected}">
            <td class="rank-cell"><span class="rank-value">${String(index + 1).padStart(2, "0")}</span><span class="rank-change${index === 0 ? " rank-up" : ""}">${rankChange}</span></td>
            <td class="hypothesis-cell"><div class="hypothesis-title-line"><h2>${esc(item.title)}</h2><span class="state-label state-${esc(item.state)}">${esc(item.state)}</span></div><p>${esc(item.summary)}</p><span class="lineage-label">${esc(lineage)}</span></td>
            <td class="elo-cell"><strong>${item.elo}</strong><span class="rating-track" aria-hidden="true"><span style="--rating:${Math.max(0, Math.min(100, (item.elo - 1200) / 5))}%"></span></span></td>
            <td class="matchup-cell"><span>${String(item.wins).padStart(2, "0")}W</span><span class="matchup-separator">—</span><span>${String(item.losses).padStart(2, "0")}L</span></td>
            <td class="score-cell"><div><span>${item.novelty}</span><span class="score-track"><i style="--score:${item.novelty}%"></i></span></div><div><span>${item.feasibility}</span><span class="score-track"><i style="--score:${item.feasibility}%"></i></span></div></td></tr>`;
    }

    function renderTable(root) {
        root.querySelector("[data-arena-view='tournament'] tbody").innerHTML = snapshot().hypotheses.map(rowHTML).join("");
        root.querySelector("[data-filter='all'] span").textContent = snapshot().hypotheses.length;
        updateTable();
    }

    function renderLineage(root) {
        const items = snapshot().hypotheses;
        const svg = root.querySelector(".lineage-graph");
        const width = Math.max(880, items.length * 280 + 60);
        svg.setAttribute("viewBox", `0 0 ${width} ${Math.max(240, items.length * 105 + 70)}`);
        svg.innerHTML = `<title>Hypothesis evolution</title><desc>Select a persisted hypothesis to inspect its lineage.</desc><g class="generation-guides"><text x="24" y="36">PARENT / ORIGIN</text><text x="320" y="36">HYPOTHESIS</text></g><g class="lineage-edges"></g><g class="lineage-nodes"></g>`;
        const nodes = [];
        const edges = [];
        items.forEach((item, index) => {
            const y = 65 + index * 105;
            const x = 320 + (index % 3) * 260;
            const node = document.createElementNS("http://www.w3.org/2000/svg", "g");
            node.setAttribute("class", `lineage-node node-${item.state}${item.id === state.selected ? " is-selected" : ""}`);
            node.setAttribute("transform", `translate(${x} ${y})`); node.dataset.hypothesis = item.id;
            node.setAttribute("tabindex", "0"); node.setAttribute("role", "button"); node.setAttribute("aria-label", `Inspect ${item.id}: ${item.title}`);
            node.innerHTML = `<rect width="192" height="78" rx="4"></rect><circle class="node-indicator" cx="18" cy="21" r="3"></circle><text class="node-id" x="30" y="25">${esc(item.id)}</text><text class="node-state" x="175" y="25" text-anchor="end">${esc(item.state.toUpperCase())}</text><text class="node-elo" x="16" y="55">${item.elo}</text><text class="node-rating-label" x="63" y="54">ELO</text><path class="node-rating" d="M16 66H176"></path><path class="node-rating-value" d="M16 66H${Math.min(176, 16 + Math.max(0, (item.elo - 1200) / 3))}"></path>`;
            nodes.push(node);
            if (!item.parents.length) {
                const seed = document.createElementNS("http://www.w3.org/2000/svg", "g");
                seed.setAttribute("class", "lineage-seed");
                seed.innerHTML = `<circle cx="48" cy="${y + 39}" r="5"></circle><text x="64" y="${y + 43}">SEED</text><path d="M120 ${y + 39}H${x - 8}"></path>`;
                edges.push(seed);
            } else {
                const label = document.createElementNS("http://www.w3.org/2000/svg", "g");
                label.setAttribute("class", "lineage-parent");
                label.innerHTML = `<text x="24" y="${y + 26}">${esc(item.origin.toUpperCase())}</text><text class="parent-id" x="24" y="${y + 47}">${esc(item.parents.join(" × "))}</text><path d="M200 ${y + 39}H${x - 24}Q${x - 8} ${y + 39} ${x - 8} ${y + 39}" class="${item.parents.length > 1 ? "edge-crossover" : ""}"></path>`;
                edges.push(label);
            }
        });
        svg.querySelector(".lineage-edges").append(...edges);
        svg.querySelector(".lineage-nodes").append(...nodes);
    }

    function renderReport(root) {
        const article = root.querySelector(".meta-review");
        if (snapshot().reportMarkdown) {
            article.innerHTML = `<header class="paper-header"><span class="micro-label">PERSISTED FINAL REPORT</span><h2>${esc(snapshot().title)}</h2></header><div class="report-markdown">${markdownHTML(snapshot().reportMarkdown)}</div>`;
            return;
        }
        if (snapshot().mode === "live") {
            article.innerHTML = `<header class="paper-header"><span class="micro-label">META-REVIEW / LIVE SESSION</span><h2>${esc(snapshot().title)}</h2><p class="paper-deck">The final research overview has not been generated yet.</p></header><p class="paper-note">Start or resume the research session to generate a persisted report. Demo prose is never substituted for a real result.</p>`;
            return;
        }
        const top = [...snapshot().hypotheses].sort((a, b) => b.elo - a.elo).slice(0, 3);
        article.innerHTML = `<header class="paper-header"><span class="micro-label">CO-SCIENTIST / META-REVIEW</span><h2>${esc(snapshot().title)}</h2><p class="paper-deck">A comparative synthesis of candidate research hypotheses, their evidentiary basis and paths to experimental validation.</p><div class="paper-meta"><span>${esc(snapshot().short)}</span><span>ITERATION <span id="paper-iteration">03</span> / 05</span><span>SIMULATED SYNTHESIS</span></div></header>
        <section><h3><span>01</span>Executive Synthesis</h3><p>The current tournament favors <button class="citation-link" type="button" data-citation="${esc(top[0].id)}">[${esc(top[0].id)}]</button>, which combines complementary lines of inquiry rather than extending a single baseline. Its position reflects an illustrative pairwise tournament, not realized task performance.</p><p>${esc(snapshot().goal)}</p></section>
        <section><h3><span>02</span>Top Ranked Hypotheses Comparison</h3><div class="paper-comparison"><div><span>HYP.</span><span>ELO</span><span>NOVELTY</span><span>FEASIBILITY</span></div>${top.map((item) => `<button type="button" data-citation="${esc(item.id)}"><span>${esc(item.id)}</span><span>${item.elo}</span><span>${item.novelty} / 100</span><span>${item.feasibility} / 100</span></button>`).join("")}</div></section>
        <section><h3><span>03</span>Identified Research Gaps</h3><p>${esc(snapshot().gaps)}</p></section><section><h3><span>04</span>Recommended Experimental Roadmap</h3><ol class="research-roadmap">${snapshot().roadmap.map((step) => `<li>${esc(step)}</li>`).join("")}</ol></section><footer class="paper-note">Illustrative synthesis from simulated demo data. Claims require empirical validation.</footer>`;
    }

    function markdownHTML(markdown) {
        return esc(markdown).split(/\n{2,}/).map((block) => {
            if (block.startsWith("### ")) return `<h4>${inlineMarkdown(block.slice(4))}</h4>`;
            if (block.startsWith("## ")) return `<h3>${inlineMarkdown(block.slice(3))}</h3>`;
            if (block.startsWith("# ")) return `<h2>${inlineMarkdown(block.slice(2))}</h2>`;
            if (/^- /m.test(block)) return `<ul>${block.split("\n").filter((line) => line.startsWith("- ")).map((line) => `<li>${inlineMarkdown(line.slice(2))}</li>`).join("")}</ul>`;
            return `<p>${inlineMarkdown(block).replace(/\n/g, "<br>")}</p>`;
        }).join("");
    }
    function inlineMarkdown(value) { return value.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`(.+?)`/g, "<code>$1</code>"); }

    function updateTable() {
        const root = $(`[data-arena-domain="${state.domain}"]`); if (!root) return;
        const query = root.querySelector("[data-search]").value.trim().toLocaleLowerCase();
        const sort = root.querySelector("[data-sort]").value; const tbody = root.querySelector("tbody");
        const rows = [...tbody.rows]; const key = sort === "win_rate" ? "winRate" : sort;
        rows.sort((a, b) => Number(b.dataset[key]) - Number(a.dataset[key]));
        let visible = 0;
        rows.forEach((row, index) => {
            tbody.append(row);
            row.hidden = !((state.filter === "all" || row.dataset.status === state.filter) && (!query || row.textContent.toLocaleLowerCase().includes(query)));
            if (!row.hidden) { visible += 1; row.querySelector(".rank-value").textContent = String(index + 1).padStart(2, "0"); }
        });
        root.querySelector(".table-empty").hidden = visible > 0;
        $("#visible-hypotheses").textContent = String(visible).padStart(2, "0");
    }

    function setDomain(domain) {
        if (!snapshots[domain]) return;
        state.domain = domain; state.selected = snapshots[domain].hypotheses[0]?.id || ""; state.filter = "all";
        for (const section of $$("[data-arena-domain], [data-rail-domain]")) {
            section.hidden = (section.dataset.arenaDomain || section.dataset.railDomain) !== domain;
        }
        $("#research-title").textContent = snapshot().title; $("#active-domain-label").textContent = snapshot().short;
        for (const input of $$("[data-search]")) input.value = "";
        for (const select of $$("[data-sort]")) select.value = "elo";
        for (const button of $$("[data-filter]")) {
            const active = button.dataset.filter === "all"; button.classList.toggle("is-active", active); button.setAttribute("aria-pressed", String(active));
        }
        updateResearchObjective($(`[data-arena-domain="${state.domain}"]`));
        updateTable(); selectHypothesis(state.selected); switchView("tournament");
    }

    function updateResearchObjective(root) {
        const objective = root.querySelector(".tournament-intro p");
        if (objective) {
            objective.textContent = snapshot().goal || snapshot().title;
            objective.title = objective.textContent;
        }
    }

    function updateLive(root) {
        const current = snapshot();
        root.querySelector(".brief-title").textContent = current.title;
        root.querySelector(".brief-title").title = current.title;
        root.querySelector(".metric-weights").innerHTML = Object.entries(current.weights || {}).map(([metric, weight]) => `<div><dt>${esc(metric)}</dt><dd>${Number(weight).toFixed(2)}</dd></div>`).join("");
        const agents = current.agents || [];
        root.querySelector(".agent-matrix").closest(".rail-section").querySelector(".section-code").textContent = `${String(agents.length).padStart(2, "0")} UNITS`;
        root.querySelector(".agent-matrix").innerHTML = agents.map((agent) => `<li><span class="agent-state state-${agent.status}" aria-hidden="true"></span><span class="agent-name">${esc(agent.name)}</span><span class="agent-metric">${agent.task_count} tasks</span></li>`).join("");
        root.querySelector(".iteration-timeline").innerHTML = `<li><span class="iteration-node"></span><span class="iteration-name">LIVE</span><span class="iteration-stats">${current.hypotheses.length} ideas</span><span class="iteration-note">Database-backed session</span></li>`;
    }

    document.addEventListener("click", (event) => {
        const view = event.target.closest("[data-view]"); if (view) return switchView(view.dataset.view);
        const tab = event.target.closest("[data-inspector-tab]"); if (tab) return setInspectorTab(tab.dataset.inspectorTab);
        const filter = event.target.closest("[data-filter]");
        if (filter) {
            state.filter = filter.dataset.filter;
            for (const button of filter.closest("[data-arena-domain]").querySelectorAll("[data-filter]")) {
                const active = button === filter; button.classList.toggle("is-active", active); button.setAttribute("aria-pressed", String(active));
            }
            return updateTable();
        }
        const opponent = event.target.closest("[data-select-hypothesis]"); if (opponent) return selectHypothesis(opponent.dataset.selectHypothesis);
        const citation = event.target.closest("[data-citation]"); if (citation) return selectHypothesis(citation.dataset.citation);
        const selection = event.target.closest("[data-hypothesis]"); if (selection) selectHypothesis(selection.dataset.hypothesis);
    });
    document.addEventListener("input", (event) => { if (event.target.matches("[data-search]")) updateTable(); });
    document.addEventListener("change", (event) => { if (event.target.matches("[data-sort]")) updateTable(); });
    document.addEventListener("keydown", (event) => {
        if ((event.key === "Enter" || event.key === " ") && event.target.matches("tr[data-hypothesis], g[data-hypothesis]")) {
            event.preventDefault(); selectHypothesis(event.target.dataset.hypothesis);
        }
    });
    $("#domain-select").addEventListener("change", (event) => setDomain(event.target.value));

    window.Workbench = {
        state, snapshots, selectHypothesis, switchView, updateTable, setDomain,
        moveSelection(direction) {
            const root = $(`[data-arena-domain="${state.domain}"]`);
            const visible = [...root.querySelectorAll(".hypothesis-row")].filter((row) => !row.hidden);
            if (!visible.length) return;
            const index = visible.findIndex((row) => row.dataset.hypothesis === state.selected);
            const next = visible[(index + direction + visible.length) % visible.length];
            selectHypothesis(next.dataset.hypothesis); next.focus({ preventScroll: true }); next.scrollIntoView({ block: "nearest" });
        },
        updateLive(root) { renderTable(root); renderLineage(root); renderReport(root); updateLive(root); },
        refresh() {
            const root = $(`[data-arena-domain="${state.domain}"]`);
            renderTable(root); renderLineage(root); renderReport(root); updateResearchObjective(root);
            if (snapshot().mode === "live") updateLive($(`[data-rail-domain="${state.domain}"]`));
            selectHypothesis(state.selected);
        },
        installLive(snapshotData) {
            snapshots.live = snapshotData;
            const arena = $("[data-arena-domain='agent_rl']").cloneNode(true);
            arena.dataset.arenaDomain = "live"; arena.hidden = true;
            const iteration = arena.querySelector(".iteration-badge");
            if (iteration) iteration.hidden = true;
            const caption = arena.querySelector(".table-caption");
            if (caption) caption.innerHTML = "<span>Database-backed session</span><span>Scores reflect persisted research artifacts</span>";
            $(".arena-canvas").append(arena);
            const rail = $("[data-rail-domain='agent_rl']").cloneNode(true);
            rail.dataset.railDomain = "live"; rail.hidden = true;
            for (const id of rail.querySelectorAll("[id]")) {
                id.id = id.id.replace("agent_rl", "live");
            }
            for (const section of rail.querySelectorAll(".rail-section[aria-labelledby]")) {
                section.setAttribute("aria-labelledby", section.getAttribute("aria-labelledby").replace("agent_rl", "live"));
            }
            rail.querySelector(".brief-section .section-code").textContent = "LIVE";
            rail.querySelector(".agent-matrix").setAttribute("aria-label", "Live agent snapshot");
            rail.querySelector(".iteration-section .section-code").textContent = "LIVE";
            $("#rail-content").append(rail);
            const option = document.createElement("option"); option.value = "live"; option.textContent = "Live research session";
            $("#domain-select").append(option); updateLive(rail);
        },
        markdownHTML,
    };
    selectHypothesis(state.selected); updateTable();
}
