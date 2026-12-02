"use strict";

// Phase 1 applies the two token themes only. Session and telemetry behavior
// deliberately belongs to later phases.
const root = document.documentElement;
const themeOptions = document.querySelectorAll("[data-theme-toggle]");

function applyTheme(theme) {
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
    for (const option of themeOptions) {
        option.setAttribute("aria-pressed", String(option.dataset.themeToggle === theme));
    }
}

applyTheme(root.dataset.theme === "dark" ? "dark" : "light");

for (const option of themeOptions) {
    option.addEventListener("click", () => {
        const theme = option.dataset.themeToggle;
        applyTheme(theme);
        try {
            localStorage.setItem("co-scientist-theme", theme);
        } catch (_) { /* The visual selection still works without storage. */ }
    });
}
