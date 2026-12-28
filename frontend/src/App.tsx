import { FormEvent, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { loadLanguage, PROVIDER_LABEL, saveLanguage, SOURCE_LABEL, t } from "./i18n";
import type { Hypothesis, Language, Paper, RunSummary, Settings, User, Workspace } from "./types";

type Tab = "hypotheses" | "literature" | "report";
type AuthMode = "login" | "register";

const STAGES = ["planning", "literature", "hypotheses", "review", "ranking", "report"] as const;
const SOURCES = ["arxiv", "semantic_scholar", "pubmed", "europe_pmc", "openalex"];

export default function App() {
  const [lang, setLang] = useState<Language>(loadLanguage);
  const copy = t(lang);
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [settings, setSettings] = useState<Settings | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [tab, setTab] = useState<Tab>("hypotheses");
  const [selectedHyp, setSelectedHyp] = useState<string | null>(null);
  const [focusPaper, setFocusPaper] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
    saveLanguage(lang);
  }, [lang]);

  useEffect(() => {
    api.me()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setBooting(false));
  }, []);

  async function refreshRuns(nextQuery = query, nextStatus = statusFilter) {
    const params = new URLSearchParams();
    if (nextQuery) params.set("q", nextQuery);
    if (nextStatus) params.set("status", nextStatus);
    const suffix = params.toString() ? `?${params}` : "";
    const payload = await api.runs(suffix);
    setRuns(payload.runs);
  }

  useEffect(() => {
    if (!user) return;
    refreshRuns().catch(() => undefined);
    api.settings().then(setSettings).catch(() => undefined);
  }, [user]);

  useEffect(() => {
    if (!activeId) {
      setWorkspace(null);
      return;
    }
    let stop = false;
    async function load() {
      const snap = await api.run(activeId!);
      if (stop) return;
      setWorkspace(snap);
      setSelectedHyp((current) => current || snap.hypotheses[0]?.id || null);
    }
    load().catch(() => undefined);
    const timer = window.setInterval(() => {
      load().catch(() => undefined);
      refreshRuns().catch(() => undefined);
    }, 4000);
    return () => {
      stop = true;
      window.clearInterval(timer);
    };
  }, [activeId]);

  if (booting) return <div className="studio" />;
  if (!user) {
    return <AuthScreen lang={lang} setLang={setLang} onAuthed={setUser} />;
  }

  const pinned = runs.filter((run) => run.pinned);
  const recent = runs.filter((run) => !run.pinned);

  return (
    <div className={`shell${collapsed ? " collapsed" : ""}`}>
      <aside className={`sidebar${sidebarOpen ? " open" : ""}`}>
        <div className="side-top">
          <div className="brand-row">
            {!collapsed && <div className="brand">{copy.brand}</div>}
            <button className="icon-btn" onClick={() => setCollapsed((v) => !v)} aria-label="menu">
              ≡
            </button>
          </div>
          <button
            className="btn"
            style={{ width: "100%" }}
            onClick={() => {
              setActiveId(null);
              setSidebarOpen(false);
            }}
          >
            {copy.newResearch}
          </button>
          {!collapsed && (
            <>
              <input
                className="side-search"
                value={query}
                placeholder={copy.search}
                onChange={(e) => {
                  setQuery(e.target.value);
                  refreshRuns(e.target.value, statusFilter).catch(() => undefined);
                }}
              />
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  refreshRuns(query, e.target.value).catch(() => undefined);
                }}
              >
                <option value="">{copy.all}</option>
                <option value="running">{copy.running}</option>
                <option value="done">{copy.done}</option>
                <option value="failed">{copy.failed}</option>
              </select>
            </>
          )}
        </div>
        {!collapsed && (
          <div className="run-list">
            {pinned.length > 0 && <div className="run-group">{copy.pinned}</div>}
            {pinned.map((run) => (
              <RunRow
                key={run.id}
                run={run}
                active={run.id === activeId}
                copy={copy}
                onOpen={() => {
                  setActiveId(run.id);
                  setTab("hypotheses");
                  setSidebarOpen(false);
                }}
                onChanged={() => refreshRuns()}
              />
            ))}
            <div className="run-group">{copy.recent}</div>
            {recent.length === 0 && pinned.length === 0 ? <div className="run-group">{copy.emptyRuns}</div> : null}
            {recent.map((run) => (
              <RunRow
                key={run.id}
                run={run}
                active={run.id === activeId}
                copy={copy}
                onOpen={() => {
                  setActiveId(run.id);
                  setTab("hypotheses");
                  setSidebarOpen(false);
                }}
                onChanged={() => refreshRuns()}
              />
            ))}
          </div>
        )}
        <div className="side-bottom">
          {!collapsed && (
            <button className="model-pill" onClick={() => setSettingsOpen(true)}>
              <span>{PROVIDER_LABEL[settings?.provider || ""] || settings?.provider || copy.settings}</span>
              <span>{settings?.model || "—"}</span>
            </button>
          )}
          <div className="lang-toggle">
            <button className={lang === "zh" ? "active" : ""} onClick={() => setLang("zh")}>
              中文
            </button>
            <button className={lang === "en" ? "active" : ""} onClick={() => setLang("en")}>
              EN
            </button>
          </div>
          {!collapsed && (
            <div className="user-row">
              <span>{user.display_name}</span>
              <button
                onClick={async () => {
                  await api.logout();
                  setUser(null);
                }}
              >
                {copy.logout}
              </button>
            </div>
          )}
        </div>
      </aside>
      <main className="main">
        <div className="mobile-bar">
          <button className="icon-btn" onClick={() => setSidebarOpen(true)}>
            ≡
          </button>
          <div className="brand">{copy.brand}</div>
          <button className="icon-btn" onClick={() => setSettingsOpen(true)}>
            {copy.settings}
          </button>
        </div>
        {!activeId || !workspace ? (
          <Studio
            copy={copy}
            lang={lang}
            settings={settings}
            onNeedSettings={() => setSettingsOpen(true)}
            onCreated={async (id) => {
              await refreshRuns();
              setActiveId(id);
              setTab("hypotheses");
            }}
          />
        ) : (
          <Results
            copy={copy}
            workspace={workspace}
            tab={tab}
            setTab={setTab}
            selectedHyp={selectedHyp}
            setSelectedHyp={setSelectedHyp}
            focusPaper={focusPaper}
            onCite={(paperId) => {
              setFocusPaper(paperId);
              setTab("literature");
            }}
          />
        )}
      </main>
      {settingsOpen && settings && (
        <SettingsModal
          copy={copy}
          settings={settings}
          onClose={() => setSettingsOpen(false)}
          onSaved={setSettings}
        />
      )}
    </div>
  );
}

function AuthScreen({
  lang,
  setLang,
  onAuthed,
}: {
  lang: Language;
  setLang: (lang: Language) => void;
  onAuthed: (user: User) => void;
}) {
  const copy = t(lang);
  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const user =
        mode === "register"
          ? ((await api.register(email, password, name)) as User)
          : ((await api.login(email, password)) as User);
      onAuthed(user);
    } catch {
      setError(copy.authError);
    }
  }

  return (
    <div className="auth">
      <section className="auth-mark">
        <h1>{copy.brand}</h1>
        <div className="auth-rule" />
        <div className="lang-toggle">
          <button className={lang === "zh" ? "active" : ""} onClick={() => setLang("zh")}>
            中文
          </button>
          <button className={lang === "en" ? "active" : ""} onClick={() => setLang("en")}>
            EN
          </button>
        </div>
      </section>
      <section className="auth-card">
        <form className="auth-form" onSubmit={submit}>
          <div className="auth-tabs">
            <button type="button" className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>
              {copy.login}
            </button>
            <button type="button" className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>
              {copy.register}
            </button>
          </div>
          {mode === "register" && (
            <label className="field">
              {copy.name}
              <input value={name} onChange={(e) => setName(e.target.value)} />
            </label>
          )}
          <label className="field">
            {copy.email}
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label className="field">
            {copy.password}
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
          </label>
          <div className="error">{error}</div>
          <button className="btn" type="submit">
            {mode === "login" ? copy.login : copy.register}
          </button>
        </form>
      </section>
    </div>
  );
}

function RunRow({
  run,
  active,
  copy,
  onOpen,
  onChanged,
}: {
  run: RunSummary;
  active: boolean;
  copy: ReturnType<typeof t>;
  onOpen: () => void;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(run.title || run.research_goal);
  return (
    <div className={`run-item${active ? " active" : ""}`}>
      {editing ? (
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={async () => {
            await api.rename(run.id, title);
            setEditing(false);
            onChanged();
          }}
        />
      ) : (
        <button onClick={onOpen} style={{ border: 0, background: "none", padding: 0, textAlign: "left" }}>
          <strong>{run.title || run.research_goal}</strong>
        </button>
      )}
      <div className="run-meta">
        {run.status} · {run.n_hyps} · {run.top_elo ? Math.round(run.top_elo) : "—"}
      </div>
      <div className="run-actions">
        <button className="icon-btn" onClick={() => setEditing(true)}>
          {copy.rename}
        </button>
        <button
          className="icon-btn"
          onClick={async () => {
            await api.pin(run.id, !run.pinned);
            onChanged();
          }}
        >
          {run.pinned ? copy.unpin : copy.pin}
        </button>
        <button
          className="icon-btn"
          onClick={async () => {
            await api.remove(run.id);
            onChanged();
          }}
        >
          {copy.remove}
        </button>
      </div>
    </div>
  );
}

function Studio({
  copy,
  lang,
  settings,
  onNeedSettings,
  onCreated,
}: {
  copy: ReturnType<typeof t>;
  lang: Language;
  settings: Settings | null;
  onNeedSettings: () => void;
  onCreated: (id: string) => void;
}) {
  const [goal, setGoal] = useState("");
  const [depth, setDepth] = useState<"brief" | "standard" | "deep">("standard");
  const [sources, setSources] = useState<string[]>(SOURCES);
  const [error, setError] = useState("");
  const examples = [copy.example1, copy.example2, copy.example3];

  async function launch() {
    setError("");
    if (!settings?.has_key) {
      setError(copy.needKey);
      onNeedSettings();
      return;
    }
    try {
      const created = await api.createRun({ goal, language: lang, depth, sources });
      onCreated(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : copy.needKey);
    }
  }

  return (
    <div className="studio">
      <div className="composer">
        <h2>{copy.studioTitle}</h2>
        <textarea value={goal} onChange={(e) => setGoal(e.target.value)} />
        <div className="composer-bar">
          <button className="pill" onClick={onNeedSettings}>
            {PROVIDER_LABEL[settings?.provider || ""] || copy.settings} · {settings?.model || "—"}
          </button>
          {(["brief", "standard", "deep"] as const).map((item) => (
            <button key={item} className={`pill${depth === item ? " active" : ""}`} onClick={() => setDepth(item)}>
              {copy[item]}
            </button>
          ))}
          {SOURCES.map((source) => (
            <button
              key={source}
              className={`pill${sources.includes(source) ? " active" : ""}`}
              onClick={() =>
                setSources((current) =>
                  current.includes(source) ? current.filter((item) => item !== source) : [...current, source],
                )
              }
            >
              {SOURCE_LABEL[source]}
            </button>
          ))}
          <button className="btn" onClick={launch} disabled={!goal.trim()}>
            {copy.launch}
          </button>
        </div>
        <div className="error">{error}</div>
        <div className="examples">
          {examples.map((example) => (
            <button key={example} onClick={() => setGoal(example)}>
              {example}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function Results({
  copy,
  workspace,
  tab,
  setTab,
  selectedHyp,
  setSelectedHyp,
  focusPaper,
  onCite,
}: {
  copy: ReturnType<typeof t>;
  workspace: Workspace;
  tab: Tab;
  setTab: (tab: Tab) => void;
  selectedHyp: string | null;
  setSelectedHyp: (id: string) => void;
  focusPaper: string | null;
  onCite: (id: string) => void;
}) {
  const selected = workspace.hypotheses.find((item) => item.id === selectedHyp) || workspace.hypotheses[0];
  const stageIndex = STAGES.indexOf(workspace.stage as (typeof STAGES)[number]);
  return (
    <div className="workspace">
      <div className="work-head">
        <h1>{workspace.title}</h1>
      </div>
      <div className="stepper">
        {STAGES.map((stage, index) => (
          <span key={stage} className={index < stageIndex ? "done" : index === stageIndex ? "current" : ""}>
            {copy[stage]}
          </span>
        ))}
      </div>
      <div className="telemetry">
        <div className="metric">
          <b>{workspace.n_papers}</b>
          <i>{copy.papers}</i>
        </div>
        <div className="metric">
          <b>{workspace.n_hypotheses}</b>
          <i>{copy.hypotheses}</i>
        </div>
        <div className="metric">
          <b>{workspace.top_elo ?? "—"}</b>
          <i>{copy.elo}</i>
        </div>
        <div className="exports">
          <a className="btn ghost small" href={`/api/runs/${workspace.id}/export?format=markdown`}>
            {copy.exportMd}
          </a>
          <a className="btn ghost small" href={`/api/runs/${workspace.id}/export?format=bibtex`}>
            {copy.exportBib}
          </a>
          <a className="btn ghost small" href={`/api/runs/${workspace.id}/export?format=json`}>
            {copy.exportJson}
          </a>
        </div>
      </div>
      <div className="tabs">
        <button className={tab === "hypotheses" ? "active" : ""} onClick={() => setTab("hypotheses")}>
          {copy.hypotheses}
        </button>
        <button className={tab === "literature" ? "active" : ""} onClick={() => setTab("literature")}>
          {copy.literature}
        </button>
        <button className={tab === "report" ? "active" : ""} onClick={() => setTab("report")}>
          {copy.report}
        </button>
      </div>
      {tab === "hypotheses" && (
        <HypothesisPane copy={copy} items={workspace.hypotheses} selected={selected} onSelect={setSelectedHyp} onCite={onCite} />
      )}
      {tab === "literature" && <LiteraturePane copy={copy} runId={workspace.id} papers={workspace.papers} focusPaper={focusPaper} />}
      {tab === "report" && <ReportPane copy={copy} workspace={workspace} />}
    </div>
  );
}

function ScoreBars({ copy, hyp }: { copy: ReturnType<typeof t>; hyp: Hypothesis }) {
  const eloPct = Math.max(8, Math.min(100, ((hyp.elo - 1000) / 600) * 100));
  const rows = [
    [copy.elo, eloPct, String(hyp.elo)],
    [copy.novelty, hyp.novelty, String(hyp.novelty)],
    [copy.feasibility, hyp.feasibility, String(hyp.feasibility)],
    [copy.grounding, hyp.grounding, String(hyp.grounding)],
  ] as const;
  return (
    <div className="bars">
      {rows.map(([label, pct, value]) => (
        <div className="bar" key={label}>
          <span>{label}</span>
          <span className="track">
            <i style={{ width: `${pct}%` }} />
          </span>
          <span>{value}</span>
        </div>
      ))}
    </div>
  );
}

function HypothesisPane({
  copy,
  items,
  selected,
  onSelect,
  onCite,
}: {
  copy: ReturnType<typeof t>;
  items: Hypothesis[];
  selected?: Hypothesis;
  onSelect: (id: string) => void;
  onCite: (id: string) => void;
}) {
  if (!items.length) return <div className="run-group">{copy.emptyHypotheses}</div>;
  return (
    <div className="split">
      <div className="hyp-list">
        {items.map((hyp) => (
          <button key={hyp.id} className={`hyp-card${selected?.id === hyp.id ? " active" : ""}`} onClick={() => onSelect(hyp.id)}>
            <div className="hyp-top">
              <span className="rank">{String(hyp.rank).padStart(2, "0")}</span>
              <span className="elo">{hyp.elo}</span>
            </div>
            <h3>{hyp.title}</h3>
            <ScoreBars copy={copy} hyp={hyp} />
          </button>
        ))}
      </div>
      {selected && (
        <article className="detail">
          <h2>{selected.title}</h2>
          <section className="section">
            <h3>{copy.statement}</h3>
            <div className="prose">{selected.statement}</div>
          </section>
          <section className="section">
            <ScoreBars copy={copy} hyp={selected} />
          </section>
          <section className="section">
            <h3>{copy.mechanism}</h3>
            <div className="prose">{selected.mechanism}</div>
          </section>
          <section className="section">
            <h3>{copy.experiment}</h3>
            <div className="prose">{selected.experiment}</div>
          </section>
          <section className="section">
            <h3>{copy.critique}</h3>
            <div className="prose" dangerouslySetInnerHTML={{ __html: selected.review_html || selected.review }} />
          </section>
          <section className="section">
            <h3>{copy.citations}</h3>
            <div className="chips">
              {selected.citations.map((citation) => (
                <button key={citation.id} className="chip" onClick={() => onCite(citation.id)}>
                  {citation.title}
                  {citation.year ? ` · ${citation.year}` : ""}
                </button>
              ))}
            </div>
          </section>
        </article>
      )}
    </div>
  );
}

function LiteraturePane({
  copy,
  runId,
  papers,
  focusPaper,
}: {
  copy: ReturnType<typeof t>;
  runId: string;
  papers: Paper[];
  focusPaper: string | null;
}) {
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [sort, setSort] = useState("relevance");
  const [rows, setRows] = useState(papers);
  const [openId, setOpenId] = useState<string | null>(focusPaper);

  useEffect(() => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    if (source) params.set("source", source);
    if (sort) params.set("sort", sort);
    const suffix = params.toString() ? `?${params}` : "";
    api.papers(runId, suffix).then((payload) => setRows(payload.papers)).catch(() => setRows(papers));
  }, [runId, query, source, sort, papers]);

  useEffect(() => {
    if (focusPaper) setOpenId(focusPaper);
  }, [focusPaper]);

  const sources = useMemo(() => Array.from(new Set(papers.map((paper) => paper.source))), [papers]);

  return (
    <div>
      <div className="lit-bar">
        <input value={query} placeholder={copy.search} onChange={(e) => setQuery(e.target.value)} style={{ maxWidth: 280 }} />
        <button className={`pill${source === "" ? " active" : ""}`} onClick={() => setSource("")}>
          {copy.all}
        </button>
        {sources.map((item) => (
          <button key={item} className={`pill${source === item ? " active" : ""}`} onClick={() => setSource(item)}>
            {SOURCE_LABEL[item] || item}
          </button>
        ))}
        <button className={`pill${sort === "relevance" ? " active" : ""}`} onClick={() => setSort("relevance")}>
          {copy.relevance}
        </button>
        <button className={`pill${sort === "year" ? " active" : ""}`} onClick={() => setSort("year")}>
          {copy.year}
        </button>
        <button className={`pill${sort === "citations" ? " active" : ""}`} onClick={() => setSort("citations")}>
          {copy.citationsSort}
        </button>
      </div>
      {rows.length === 0 && <div className="run-group">{copy.emptyPapers}</div>}
      {rows.map((paper) => (
        <article className="paper" key={paper.id} id={paper.id}>
          <h3>{paper.title}</h3>
          <div className="paper-meta">
            <span>{paper.authors.slice(0, 6).join(", ")}</span>
            <span className="mono">{paper.year || "n.d."}</span>
            <span>{paper.venue}</span>
            {paper.citation_count != null && <span className="mono">{paper.citation_count}</span>}
            {SOURCE_LABEL[paper.source] !== paper.venue && <span>{SOURCE_LABEL[paper.source] || paper.source}</span>}
            {paper.doi && <span className="mono">{paper.doi}</span>}
          </div>
          {openId === paper.id && (
            <>
              <p>{paper.abstract}</p>
              {paper.relevance_note && paper.relevance_note !== paper.abstract ? <p>{paper.relevance_note}</p> : null}
            </>
          )}
          <div className="paper-actions">
            <button className="btn ghost small" onClick={() => setOpenId(openId === paper.id ? null : paper.id)}>
              {openId === paper.id ? "–" : "+"}
            </button>
            <button
              className="btn ghost small"
              onClick={() => navigator.clipboard.writeText(toBibtex(paper))}
            >
              {copy.copyBibtex}
            </button>
            <a className="btn ghost small" href={paper.url} target="_blank" rel="noreferrer">
              {copy.open}
            </a>
          </div>
        </article>
      ))}
    </div>
  );
}

function ReportPane({ copy, workspace }: { copy: ReturnType<typeof t>; workspace: Workspace }) {
  const headings = useMemo(() => {
    const matches = [...(workspace.report_markdown || "").matchAll(/^#{1,3} (.+)$/gm)];
    return matches.map((match) => match[1]);
  }, [workspace.report_markdown]);
  if (!workspace.report_html) return <div className="run-group">{copy.emptyReport}</div>;
  return (
    <div>
      <div className="report-nav">
        {headings.map((heading) => (
          <a key={heading} href={`#${encodeURIComponent(heading)}`}>
            {heading}
          </a>
        ))}
      </div>
      <article className="report" dangerouslySetInnerHTML={{ __html: workspace.report_html }} />
    </div>
  );
}

function SettingsModal({
  copy,
  settings,
  onClose,
  onSaved,
}: {
  copy: ReturnType<typeof t>;
  settings: Settings;
  onClose: () => void;
  onSaved: (settings: Settings) => void;
}) {
  const [provider, setProvider] = useState(settings.provider);
  const [model, setModel] = useState(settings.model);
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(settings.base_url || "");
  const [error, setError] = useState("");

  async function save() {
    setError("");
    try {
      const saved = await api.saveSettings({
        provider,
        model,
        api_key: apiKey || undefined,
        base_url: baseUrl || undefined,
      });
      onSaved(saved);
      setApiKey("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "error");
    }
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>{copy.settings}</h2>
        <label className="field">
          {copy.provider}
          <select
            value={provider}
            onChange={(e) => {
              const next = e.target.value;
              setProvider(next);
              setModel(settings.default_models?.[next] || model);
            }}
          >
            {(settings.providers || Object.keys(PROVIDER_LABEL)).map((item) => (
              <option key={item} value={item}>
                {PROVIDER_LABEL[item] || item}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {copy.model}
          <input value={model} onChange={(e) => setModel(e.target.value)} />
        </label>
        <label className="field">
          {copy.apiKey}
          <input
            type="password"
            value={apiKey}
            placeholder={settings.key_hint || ""}
            onChange={(e) => setApiKey(e.target.value)}
          />
        </label>
        {provider === "openai_compatible" && (
          <label className="field">
            {copy.baseUrl}
            <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
          </label>
        )}
        <div className="error">{error}</div>
        <div className="modal-actions">
          <button
            className="btn ghost"
            onClick={async () => {
              const saved = await api.clearKey();
              onSaved(saved);
            }}
          >
            {copy.clear}
          </button>
          <button
            className="btn ghost"
            onClick={async () => {
              try {
                await api.testSettings();
                setError("");
              } catch (err) {
                setError(err instanceof Error ? err.message : "error");
              }
            }}
          >
            {copy.test}
          </button>
          <button className="btn" onClick={save}>
            {copy.save}
          </button>
        </div>
      </div>
    </div>
  );
}

function toBibtex(paper: Paper) {
  const key = (paper.arxiv_id || paper.doi || paper.pmid || paper.id).replace(/[^A-Za-z0-9]/g, "").slice(0, 40);
  return `@article{${key},\n  title = {${paper.title}},\n  author = {${paper.authors.join(" and ")}},\n  year = {${paper.year || "n.d."}},\n  url = {${paper.url}}\n}`;
}
