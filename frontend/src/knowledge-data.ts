export const glossary = [
  ["Bounded agent", "A model-selected action loop constrained by policy, step, token and time limits."],
  ["Deterministic workflow", "A fixed sequence defined by application code; here it adds or subtracts one."],
  ["Proposal", "Untrusted structured model output. It is not permission to execute."],
  ["Postcondition", "An independently checked result: every action reduces distance to the target."],
  ["Idempotency", "Repeating the same tenant-scoped key and payload returns the same task, not new work."],
  ["Tenant isolation", "Credential-derived tenant filters on every task read, write and cancellation."],
  ["Unknown outcome", "The executor stopped without a confirmed terminal checkpoint. Never assume success."],
  ["pgvector", "A PostgreSQL extension for vector similarity search; installed but not used by P01."],
];

export const tools = [
  ["Python 3.11 + FastAPI", "Typed HTTP contracts, OpenAPI and dependency-based authentication.", "Runtime"],
  ["LangGraph", "One explicit bounded-step node, policy gates and conditional termination.", "Orchestration"],
  ["LangChain + Azure OpenAI", "Structured proposals behind a provider interface. No silent fixture fallback.", "Inference"],
  ["PostgreSQL 16 + SQLAlchemy", "Durable snapshots, tenant filters and a unique idempotency constraint.", "Persistence"],
  ["pgvector", "Extension-ready database. Embeddings and ingestion are not needed for this arithmetic lab.", "Future boundary"],
  ["React + TypeScript + Vite", "Accessible interactive lab, evidence explorer and project learning material.", "Experience"],
  ["OpenTelemetry + Prometheus", "Content-minimized spans, outcome counters and latency histograms.", "Observability"],
  ["Docker Compose + Azure Container Apps", "Reproducible local services and a managed-identity cloud deployment template.", "Delivery"],
  ["pytest + Vitest + Playwright", "Unit, PostgreSQL contract and actual browser checks.", "Verification"],
];

export interface Question {
  prompt: string;
  options: [string, string, string];
  correct: number;
  explanation: string;
}

export const quizzes: Record<string, Question[]> = {
  "About this Project": [
    { prompt: "Who authorizes a model proposal?", options: ["The model", "The deterministic runtime", "The browser"], correct: 1, explanation: "Application policy, never model output, owns execution authority." },
    { prompt: "What is the workflow's next action?", options: ["Add or subtract one", "Ask the model", "Execute arbitrary code"], correct: 0, explanation: "The workflow always takes a fixed unit step toward the target." },
    { prompt: "What proves task completion?", options: ["A finish claim", "A successful HTTP POST", "The runtime value equals the target"], correct: 2, explanation: "Completion is a verified postcondition, not a model claim." },
    { prompt: "Is the fixture a live LLM?", options: ["Yes", "No, it is a deterministic test policy", "Only in Docker"], correct: 1, explanation: "Fixture mode is explicitly labeled and never claimed as model inference." },
    { prompt: "Which action is allowed?", options: ["Run a shell command", "Change a tenant", "Double the current value if it progresses"], correct: 2, explanation: "Only add, double and verified finish pass the proposal schema." },
    { prompt: "Why bound steps?", options: ["Limit runaway execution", "Improve model intelligence", "Remove verification"], correct: 0, explanation: "A hard step budget limits runtime-controlled actions." },
    { prompt: "Are tutorial benchmarks production certification?", options: ["Always", "No", "If the UI is green"], correct: 1, explanation: "P01 is an educational vertical slice with documented limits." },
  ],
  "Code Explained": [
    { prompt: "Where is the agent loop?", options: ["agent.py", "nginx.conf.template", "index.html"], correct: 0, explanation: "agent.py contains the single LangGraph bounded-step node and policy checks." },
    { prompt: "What happens before an action?", options: ["Trust the proposal", "Validate schema and enforce policy", "Mark the task complete"], correct: 1, explanation: "The runtime validates the contract and progress invariant before updating state." },
    { prompt: "What does contracts.py reject?", options: ["Unknown proposal fields", "Every negative number", "All retries"], correct: 0, explanation: "extra=forbid prevents hidden commands or extra authority in proposals." },
    { prompt: "How is duplicate work prevented?", options: ["A UI flag only", "A unique tenant/idempotency constraint", "Random delays"], correct: 1, explanation: "The database constraint is the final durable duplicate-execution guard." },
    { prompt: "What happens on an executor restart?", options: ["Unfinished tasks become unknown_outcome", "Every task succeeds", "Evidence is deleted"], correct: 0, explanation: "Recovery exposes uncertainty instead of inventing a successful result." },
    { prompt: "Can the code API read .env?", options: ["Yes", "Only with a model request", "No, source modules are allowlisted"], correct: 2, explanation: "The route maps five exact module names, never arbitrary file paths." },
    { prompt: "Where is evidence saved?", options: ["Only in browser memory", "PostgreSQL after runtime steps", "In model reasoning"], correct: 1, explanation: "Durable snapshots retain actions and verification, not private reasoning." },
  ],
  "Term Glossary": [
    { prompt: "What is an idempotency conflict?", options: ["Same key with a different payload", "A slow animation", "A missing glossary"], correct: 0, explanation: "Key reuse with a changed request returns a 409 conflict." },
    { prompt: "What is a postcondition?", options: ["An API key", "A checked property after execution", "A model temperature"], correct: 1, explanation: "P01 checks progress and target equality independently of model claims." },
    { prompt: "What does tenant isolation protect?", options: ["Only UI colors", "Only model prompts", "One tenant's tasks from another"], correct: 2, explanation: "The server derives tenant scope from the authenticated credential." },
    { prompt: "What does unknown_outcome mean?", options: ["Unconfirmed terminal execution", "Success", "Invalid CSS"], correct: 0, explanation: "A crash may interrupt persistence; the system reports that uncertainty explicitly." },
    { prompt: "What is a token budget?", options: ["A currency invoice", "An inference resource allowance", "A password length"], correct: 1, explanation: "Tokens measure model usage; pricing still requires deployment-specific cost data." },
    { prompt: "What is a proposal?", options: ["Permission", "A database role", "Untrusted suggested action"], correct: 2, explanation: "Schema-valid proposals still need runtime policy enforcement." },
    { prompt: "What is pgvector used for?", options: ["Vector similarity search", "HTTP routing", "React rendering"], correct: 0, explanation: "P01 installs the extension without fabricating a retrieval requirement." },
  ],
  "Tools & Frameworks": [
    { prompt: "Which library defines the control graph?", options: ["React", "LangGraph", "Prometheus"], correct: 1, explanation: "LangGraph owns graph routing; policy remains ordinary deterministic Python." },
    { prompt: "Where is Swagger exposed?", options: ["/docs", "/metrics", "/.env"], correct: 0, explanation: "FastAPI serves interactive Swagger using the generated OpenAPI contract." },
    { prompt: "What stores task state?", options: ["An LLM", "CSS", "PostgreSQL"], correct: 2, explanation: "SQLAlchemy persists task snapshots and idempotency metadata in PostgreSQL." },
    { prompt: "Which Azure authentication is preferred?", options: ["Hard-coded API keys", "Managed identity", "No authentication"], correct: 1, explanation: "DefaultAzureCredential enables secretless Azure OpenAI access with RBAC." },
    { prompt: "What does Compose provide?", options: ["Reproducible multi-service startup", "Cloud certification", "Unlimited model calls"], correct: 0, explanation: "Compose runs the database, API and UI with explicit health dependencies." },
    { prompt: "What does OpenTelemetry export?", options: ["Secrets", "Private chain-of-thought", "Content-minimized spans"], correct: 2, explanation: "Configure an OTLP collector; prompts and secrets are not span attributes." },
    { prompt: "Does P01 need embeddings?", options: ["No, this task has no retrieval corpus", "For adding integers", "For HTTP auth"], correct: 0, explanation: "Ingestion, embeddings and MCP are introduced by later PRDs, not forced into P01." },
  ],
};
