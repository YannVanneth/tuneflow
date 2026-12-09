export type PlaygroundMode = "cpu" | "gpu";
export type PlaygroundState = "starting" | "ready" | "stopped" | "failed" | "destroy_failed";

export interface CpuOption {
  available: boolean;
  busy: boolean;
  reason: string | null;
  max_model_size_b: number;
  idle_minutes: number;
}

export interface GpuOption {
  available: boolean;
  can_start: boolean;
  reason: string | null;
  price_usd: number | null;
  dph_usd: number | null;
  gpu_name: string | null;
  max_minutes: number;
  available_budget_usd: number;
  over_budget: boolean;
}

export interface PlaygroundSessionOut {
  id: string;
  run_id: string;
  mode: PlaygroundMode;
  status: PlaygroundState;
  gpu_name: string | null;
  dph_usd: number;
  max_cost_usd: number;
  spent_usd: number;
  seconds_left: number | null;
  error: string | null;
}

export interface PlaygroundStatus {
  run_id: string;
  run_name: string;
  model_id: string;
  model_label: string;
  run_ready: boolean;
  cpu: CpuOption;
  gpu: GpuOption;
  session: PlaygroundSessionOut | null;
}

export interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
}
