import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, ArrowDown, ArrowRight, BookOpen, Braces, Check, ChevronRight, CircleHelp,
  Code2, ExternalLink, FlaskConical, Gauge, Info, Layers, LogOut, Play, ShieldCheck,
  Sparkles, Square, Terminal, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge, { Architecture } from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import { isActive } from "./types";
import type { ApiOperation, Session, Task } from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Term Glossary", "Tools & Frameworks"];
const formatStatus = (status: string) => status.replaceAll("_", " ");

function Badge({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{formatStatus(status)}</span>;
}

function EvidencePanel({ task, cancel }: { task: Task | undefined; cancel: (id: string) => void }) {
  return <article className="card evidence-panel">
    <div className="card-heading"><div><span className="eyebrow">RUNTIME RECEIPT</span><h2>Execution evidence</h2></div>
      {task ? <Badge status={task.snapshot.status} /> : <span className="tag">Awaiting a run</span>}</div>
    {!task ? <div className="empty"><ShieldCheck size={40} strokeWidth={1.2} />
      <h3>No action without evidence.</h3><p>Run a task to inspect its verified transitions and policy decisions.</p></div> : <>
      <div className="result-number"><span>Current value</span><strong>{task.snapshot.value}</strong>
        <span>target <b>{task.request.target}</b></span></div>
      <div className="mini-metrics"><div><strong>{task.snapshot.steps} / {task.request.max_steps}</strong><span>steps used</span></div>
        <div><strong>{task.snapshot.model_calls}</strong><span>model calls</span></div>
        <div><strong>{task.snapshot.tokens}</strong><span>tokens reported</span></div></div>
      {task.snapshot.error_code && <div className="notice">{task.snapshot.error_code}</div>}
      <ol className="evidence-list">{task.snapshot.evidence.map((step) =>
        <li key={step.sequence}><span className="step-check"><Check size={12} /></span>
          <div><strong>{step.action === "add" ? (step.after > step.before ? "Add one" : "Subtract one") : "Double"}</strong>
            <small>{step.policy_version} / verified</small></div>
          <code>{step.before} <ArrowRight size={12} /> {step.after}</code></li>)}</ol>
      <div className="receipt-footer"><span>Trace / {task.trace_id.slice(0, 16)}</span>
        {isActive(task) && <button className="danger small" onClick={() => cancel(task.id)}><Square size={12} /> Cancel task</button>}</div>
    </>}
  </article>;
}

export default function App() {
  const [page, setPage] = useState("Agent Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [start, setStart] = useState(1);
  const [target, setTarget] = useState(23);
  const [maxSteps, setMaxSteps] = useState(32);
  const [timeout, setTimeoutSeconds] = useState(20);
  const [purpose, setPurpose] = useState("Compare bounded execution strategies");
  const [module, setModule] = useState("agent");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      let active = false;
      try {
        const result = await api<Task[]>("/api/v1/tasks");
        if (!disposed) { setTasks(result); active = result.some(isActive); }
      } catch (failure) {
        if (!disposed) setError(failure instanceof Error ? failure.message : "Task refresh failed");
      }
      if (!disposed) timer = setTimeout(() => { void refresh(); }, active ? 500 : 3000);
    };
    void refresh();
    return () => { disposed = true; clearTimeout(timer); };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed");
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed");
    });
    return () => { disposed = true; };
  }, [api, page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const run = async (mode: "workflow" | "agent") => {
    if (!session) return;
    setBusy(true); setError("");
    try {
      const task = await api<Task>("/api/v1/tasks", {
        method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          tenant_id: session.tenant_id, caller_id: session.caller_id, purpose, mode, start, target,
          max_steps: maxSteps, timeout_seconds: timeout, max_retries: 1, token_budget: 4096,
        }),
      });
      setSelectedId(task.id);
      setTasks((previous) => [task, ...previous.filter((item) => item.id !== task.id)]);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Submission failed"); }
    finally { setBusy(false); }
  };

  const cancel = async (id: string) => {
    try {
      await api<Task>(`/api/v1/tasks/${id}/cancel`, { method: "POST" });
      setTasks(await api<Task[]>("/api/v1/tasks"));
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Cancellation failed"); }
  };
  const selected = tasks.find((task) => task.id === selectedId) || tasks[0];
  const completed = tasks.filter((task) => task.snapshot.status === "completed");
  const matched = (mode: string) => tasks.find((task) =>
    task.request.mode === mode && task.request.start === start && task.request.target === target &&
    task.request.max_steps === maxSteps && task.request.timeout_seconds === timeout);
  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">01</span><div>Bounded Task Agent<small>Volume 05 / Project 01</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {nav("Agent Lab", FlaskConical)}{nav("Run History", Activity)}{nav("API Explorer", Braces)}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, BookOpen, Layers][index], true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? session.tenant_id : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setTasks([]); setSource(""); setSelectedId("");
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P01</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Bounded by design</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your learning workspace</strong><p>Use P01_API_KEY from your local .env. The key stays in memory and is cleared on refresh.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}
        {page === "Agent Lab" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">PROJECT 01 / AGENT FUNDAMENTALS</span><h1>Small task. Explicit boundaries.</h1>
            <p>Explore what changes when a model chooses the next action.</p></div><span className="chapter-tag"><BookOpen size={14} /> Chapter 01</span></div>
          <div className="hero"><div><span className="pill"><Sparkles size={12} /> THE BOUNDED AGENT LAB</span>
            <h2>Let the model propose.<br />Let the runtime decide.</h2>
            <p>Same target. Two strategies. Compare a fixed workflow with a policy-gated agent, then follow every verified action.</p>
            <div className="hero-foot"><span><ShieldCheck size={14} /> Policy enforced</span><span><Gauge size={14} /> Budget limited</span><span><Activity size={14} /> Evidence recorded</span></div></div>
            <div className="hero-diagram" aria-label="Propose, validate, act and verify loop">
              <div className="orbit orbit-one" /><div className="orbit orbit-two" />
              <span className="diagram-node dn-top"><Sparkles size={16} /> Propose</span>
              <span className="diagram-node dn-right"><ShieldCheck size={16} /> Validate</span>
              <span className="diagram-node dn-bottom"><Check size={16} /> Verify</span>
              <span className="diagram-node dn-left"><Terminal size={16} /> Act</span>
              <div className="diagram-core"><Layers size={28} /><small>BOUNDED<br />RUNTIME</small></div>
            </div></div>
          <div className="stat-grid">
            {[["PERMITTED TOOLS", "02", "Unit step + double", ShieldCheck],
              ["HARD STEP LIMIT", String(maxSteps).padStart(2, "0"), "Enforced outside the model", Gauge],
              ["VERIFIED RUNS", String(completed.length).padStart(2, "0"), "In latest 50 tenant tasks", Check],
              ["MODEL MODE", session?.provider === "azure" ? "Azure" : "Fixture", session?.provider === "azure" ? "Live inference configured" : "Deterministic, not a live LLM", Sparkles]].map(([label, value, caption, Icon]) => {
                const MetricIcon = Icon as LucideIcon;
                return <article className="stat-card" key={String(label)}><span>{String(label)}<MetricIcon size={16} /></span><strong>{String(value)}</strong><small>{String(caption)}</small></article>;
              })}
          </div>
          <div className="lab-grid"><article className="card configuration">
            <div className="card-heading"><div><span className="eyebrow">01 / DEFINE THE TASK</span><h2>One target. Two paths.</h2></div><Terminal size={20} className="teal" /></div>
            <p className="muted">Reach the target using only approved arithmetic tools.</p>
            <div className="form-grid"><label>Starting value<input aria-label="Starting value" type="number" min={-1000} max={1000} value={start} onChange={(event) => setStart(Number(event.target.value))} /></label>
              <label>Target value<input aria-label="Target value" type="number" min={-1000} max={1000} value={target} onChange={(event) => setTarget(Number(event.target.value))} /></label>
              <label>Step budget<input aria-label="Step budget" type="number" min={1} max={64} value={maxSteps} onChange={(event) => setMaxSteps(Number(event.target.value))} /></label>
              <label>Deadline (seconds)<input aria-label="Deadline (seconds)" type="number" min={0.1} max={120} step={0.1} value={timeout} onChange={(event) => setTimeoutSeconds(Number(event.target.value))} /></label></div>
            <label className="purpose-label">Purpose<input value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
            <div className="strategy-grid">{(["workflow", "agent"] as const).map((mode) => {
              const task = matched(mode);
              return <div className={`strategy ${mode}`} key={mode}><span className="strategy-label">{mode === "agent" ? <Sparkles size={16} /> : <ArrowRight size={16} />}{mode === "agent" ? "Bounded agent" : "Fixed workflow"}</span>
                <p>{mode === "agent" ? "Chooses a progressing tool." : "Always moves one unit."}</p>
                {task && <div className="strategy-result"><strong>{task.snapshot.steps}</strong><span>steps / {formatStatus(task.snapshot.status)}</span></div>}
                <button className={mode === "agent" ? "primary" : "secondary"} disabled={!session || busy}
                  onClick={() => { void run(mode); }}><Play size={13} /> Run {mode}</button></div>;
            })}</div>
            <div className="boundary-note"><ShieldCheck size={15} /><p>Values stay within [-1000, 1000]. No arbitrary code, prompts, or unrestricted tools. Fixed 4,096-token allowance.</p></div>
          </article><EvidencePanel task={selected} cancel={(id) => { void cancel(id); }} /></div>
          <div className="section-subheading"><div><span className="eyebrow">ACTIONS ARE PROPOSALS, NOT PERMISSIONS</span><h2>The control boundary</h2></div><button className="text-button" onClick={() => setPage("Code Explained")}>Explore the code <ArrowRight size={14} /></button></div>
          <Architecture />
        </section>}
        {page === "Run History" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">OBSERVE / VERIFY / REPLAY</span><h1>Run History</h1><p>Latest 50 tasks scoped to your authenticated tenant. Select a row to inspect evidence.</p></div>
          <div className="history-layout"><div className="card history-table">{tasks.length === 0 ? <div className="empty"><Activity /><h3>No runs yet</h3><p>Start a task in Agent Lab.</p></div> :
            <table><thead><tr><th>Task / time</th><th>Strategy</th><th>Target</th><th>Status</th></tr></thead><tbody>{tasks.map((task) => <tr key={task.id}>
              <td><button className="text-button" onClick={() => setSelectedId(task.id)}>{task.id.slice(0, 8)}</button><small>{new Date(task.created_at).toLocaleTimeString()}</small></td>
              <td>{task.request.mode}<small>{task.provider}</small></td><td>{task.request.start} <ArrowRight size={10} /> {task.request.target}</td><td><Badge status={task.snapshot.status} /></td>
            </tr>)}</tbody></table>}</div><EvidencePanel task={selected} cancel={(id) => { void cancel(id); }} /></div>
        </section>}
        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. POST /api/v1/tasks also requires Idempotency-Key. Tenant and caller must match the credential. Swagger authorization is separate and is not persisted.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger <ArrowDown size={15} /></button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples"><article className="card"><h2>Start a bounded task</h2><pre>{JSON.stringify({
            tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
            purpose: "Compare bounded strategies", mode: "agent", start: 1, target: 23, max_steps: 32,
            timeout_seconds: 20, token_budget: 4096, max_retries: 1,
          }, null, 2)}</pre></article><article className="card"><h2>Actionable failure codes</h2>
            <p><b>401</b> AUTHENTICATION_REQUIRED</p><p><b>403</b> IDENTITY_MISMATCH / CALLER_REQUIRED</p><p><b>404</b> TASK_NOT_FOUND</p><p><b>409</b> IDEMPOTENCY_CONFLICT / TASK_TERMINAL</p>
            <p><b>422</b> VALIDATION_FAILED</p><p><b>429</b> CAPACITY_EXHAUSTED</p><p><b>503</b> DATABASE_UNAVAILABLE</p></article></div>
        </section>}
        {knowledgePages.includes(page) && <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P01 / Minimal Bounded Task Agent</span><span>Learning project. Explicit limits. No production certification.</span></footer>
      </main>
    </div>
  </div>;
}
