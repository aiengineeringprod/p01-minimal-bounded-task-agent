export type Status = "queued" | "running" | "completed" | "budget_exhausted" |
  "timed_out" | "cancelled" | "policy_denied" | "dependency_failed" | "unknown_outcome" | "failed";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: "engineer" | "operator";
  provider: "fixture" | "azure";
}

export interface Task {
  id: string;
  request: {
    request_id: string;
    tenant_id: string;
    caller_id: string;
    purpose: string;
    mode: "workflow" | "agent";
    start: number;
    target: number;
    max_steps: number;
    timeout_seconds: number;
    max_retries: number;
    token_budget: number;
  };
  snapshot: {
    status: Status;
    value: number;
    steps: number;
    model_calls: number;
    tokens: number;
    retries: number;
    error_code: string | null;
    evidence: { sequence: number; action: string; before: number; after: number;
      verified: boolean; timestamp: string; policy_version: string }[];
  };
  created_at: string;
  updated_at: string;
  cancel_requested: boolean;
  provider: string;
  trace_id: string;
  evidence_reference: string;
}

export interface ApiOperation {
  path: string;
  method: string;
  summary: string;
}

export const isActive = (task: Task) => ["queued", "running"].includes(task.snapshot.status);
