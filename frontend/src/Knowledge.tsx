import { ArrowRight, BookOpen, CheckCircle2, Code2, Layers, ShieldCheck } from "lucide-react";
import { glossary, tools } from "./knowledge-data";

export function Architecture() {
  return <div className="architecture" aria-label="Authenticated input flows through proposal, policy, action and evidence">
    {[["01", "Authenticate", "Credential-bound scope"], ["02", "Propose", "Workflow or model"],
      ["03", "Enforce", "Schema + progress policy"], ["04", "Verify & persist", "PostgreSQL evidence"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
      </div>,
    )}
  </div>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P01</span>
      <h1>{page}</h1><p>Understand the boundaries, not just the happy path.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">CHAPTER 01 / AGENT FUNDAMENTALS</span>
        <h2>Autonomy is a design choice.<br />Authority is not.</h2>
        <p>Compare a fixed workflow with a model-selected action loop. Both must reach an integer target using only permitted arithmetic operations.</p></div>
        <ShieldCheck size={100} strokeWidth={1} /></article>
      <Architecture />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>The smallest useful agent</h2>
          <p>Start at an integer. Reach a target. Add one, subtract one, or double. Every proposed action must reduce the distance and remain within [-1000, 1000]. No shell access. No arbitrary prompts.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>The runtime stays in charge</h2>
          <p>Credential-derived tenant scope, typed proposals, deadlines, step and token limits, cancellation, idempotency and durable action evidence are application controls, not model suggestions.</p></article>
        <article className="card"><Layers className="teal" /><h2>Deliberately not included</h2>
          <p>No retrieval corpus, ingestion or embeddings: those belong to P11-P13. pgvector is installed for the platform path. No MCP endpoint: P20 introduces that protocol. P01 is a single agent in its own file.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Honest evidence</h2>
          <p>Fixture mode is not LLM inference. Azure is opt-in. Screenshots and tests demonstrate only the tested environment. Monetary cost, live Azure behavior and production readiness are not inferred from a green task.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend source files, loaded from the API container. Configuration and secrets are never exposed.</p></div></div>
      <div className="tabs">{["agent", "providers", "contracts", "store", "main"].map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{({
        agent: "One agent per file: LangGraph owns routing; deterministic policy owns action authority.",
        providers: "A stable provider interface: explicit fixture mode or LangChain structured Azure inference.",
        contracts: "Pydantic contracts reject extra fields, invalid actions and out-of-range budgets.",
        store: "Tenant-filtered PostgreSQL state, atomic idempotency, executor locking and restart reconciliation.",
        main: "FastAPI authentication, versioned routes, bounded submission and explicit errors.",
      } as Record<string, string>)[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
