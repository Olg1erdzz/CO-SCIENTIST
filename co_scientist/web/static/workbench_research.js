"use strict";

// Session creation drawer. Payload fields mirror POST /api/sessions exactly.
(() => {
    const $ = (selector) => document.querySelector(selector);
    const form = $("#research-form");
    const overlay = $("#research-overlay");
    if (!form || !overlay) return;
    const goal = $("#research-goal");
    const launch = $("#research-launch");
    let previousFocus = null;
    let launching = false;
    const presets = {
        agent_rl: "How can verifiable process rewards improve credit assignment and sample efficiency in long-horizon tool-use agents?",
        retrieval: "Can uncertainty-aware retrieval and counterfactual feedback improve ranking robustness under severe popularity bias?",
        embodied: "How can language-grounded world models improve long-horizon robotic planning under partial observability and limited interaction data?",
    };

    function cleanURL() {
        const url = new URL(location.href);
        url.searchParams.delete("new");
        history.replaceState(null, "", url);
    }

    function openDrawer() {
        previousFocus = document.activeElement;
        overlay.hidden = false;
        document.body.classList.add("research-open");
        $("#new-research").setAttribute("aria-expanded", "true");
        window.setTimeout(() => goal.focus(), 0);
    }

    function closeDrawer() {
        if (launching) return;
        overlay.hidden = true;
        document.body.classList.remove("research-open");
        $("#new-research").setAttribute("aria-expanded", "false");
        clearErrors(); cleanURL(); previousFocus?.focus();
    }

    function clearErrors() {
        $("#protocol-error").hidden = true;
        for (const element of document.querySelectorAll("[data-error-for]")) { element.hidden = true; element.textContent = ""; }
        for (const field of form.querySelectorAll("[aria-invalid]")) field.removeAttribute("aria-invalid");
    }

    function showError(field, message) {
        const error = document.querySelector(`[data-error-for="${CSS.escape(field)}"]`);
        if (error) { error.textContent = message; error.hidden = false; }
        form.elements[field]?.setAttribute("aria-invalid", "true");
    }

    function clientValidation(payload) {
        clearErrors();
        let valid = true;
        if (!payload.goal) { showError("goal", "Enter a research goal."); valid = false; }
        for (const [field, min, max, label] of [["budget_usd", 1, null, "Budget"], ["n_initial", 1, 10, "Initial hypotheses"], ["wall_clock_seconds", 300, null, "Time limit"]]) {
            if (!Number.isFinite(payload[field]) || payload[field] < min || (max !== null && payload[field] > max)) {
                showError(field, `${label} must be between ${min}${max === null ? " or more" : ` and ${max}`}.`); valid = false;
            }
        }
        if (!valid) form.querySelector("[aria-invalid]")?.focus();
        return valid;
    }

    function payload() {
        return {
            goal: goal.value.trim(),
            preferences: $("#research-preferences").value.trim(),
            budget_usd: Number($("#research-budget").value),
            n_initial: Number($("#research-initial").value),
            wall_clock_seconds: Number($("#research-wall-clock").value),
            workflow_mode: $("#research-workflow").value,
        };
    }

    function updateSummary() {
        const data = payload();
        $("#protocol-summary").textContent = `${data.n_initial || 0} hypotheses · ${data.wall_clock_seconds || 0}s · $${data.budget_usd || 0} USD`;
    }

    async function submit(event) {
        event.preventDefault();
        if (launching) return;
        const data = payload();
        if (!clientValidation(data)) return;
        launching = true; launch.disabled = true; launch.textContent = "Launching...";
        $("#protocol-error").hidden = true;
        try {
            const response = await fetch("/api/sessions", {
                method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(data),
            });
            const body = await response.json().catch(() => ({}));
            if (!response.ok) {
                const errors = Array.isArray(body.detail) ? body.detail : [];
                for (const error of errors) {
                    const field = error.loc?.at(-1);
                    if (field) showError(field, error.msg || "Invalid value");
                }
                throw new Error(errors.length ? "Check the highlighted fields." : body.detail || `Session launch failed (${response.status})`);
            }
            await window.WorkbenchEngine.openSession(body.session_id);
            const url = new URL(location.href);
            url.search = "";
            url.searchParams.set("mode", "live"); url.searchParams.set("session_id", body.session_id);
            history.replaceState(null, "", url);
            overlay.hidden = true; document.body.classList.remove("research-open");
            $("#new-research").setAttribute("aria-expanded", "false");
            form.reset(); updateSummary();
        } catch (error) {
            const message = $("#protocol-error"); message.textContent = error.message; message.hidden = false;
        } finally {
            launching = false; launch.disabled = false; launch.textContent = "Launch Session";
        }
    }

    $("#new-research").addEventListener("click", openDrawer);
    $("#research-close").addEventListener("click", closeDrawer);
    $("#research-cancel").addEventListener("click", closeDrawer);
    overlay.addEventListener("mousedown", (event) => { if (event.target === overlay) closeDrawer(); });
    form.addEventListener("submit", submit);
    form.addEventListener("input", updateSummary);
    for (const button of document.querySelectorAll("[data-goal-preset]")) {
        button.addEventListener("click", () => { goal.value = presets[button.dataset.goalPreset]; goal.focus(); });
    }
    document.addEventListener("keydown", (event) => {
        if (overlay.hidden) return;
        if (event.key === "Escape") { event.preventDefault(); event.stopImmediatePropagation(); closeDrawer(); return; }
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); form.requestSubmit(); return; }
        if (event.key === "Tab") {
            const focusable = [...overlay.querySelectorAll("button:not(:disabled), textarea, input, select, summary")].filter((element) => !element.hidden);
            const first = focusable[0], last = focusable.at(-1);
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
            else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }
    });
    if (new URLSearchParams(location.search).get("new") === "1") openDrawer();
})();
