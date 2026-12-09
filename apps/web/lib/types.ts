// Shapes the API returns (apps/api/src/tuneflow_api/routers). Secret settings come back only as {is_set}.

export type Role = "admin" | "member";

export type User = {
  id: number;
  email: string;
  name: string;
  role: Role;
  monthly_budget_usd: number;
  language: "en" | "km";
};

export type GroupName = "public_url" | "vast" | "llm" | "google" | "huggingface" | "telegram" | "defaults";
export type GroupStatus = Record<GroupName, boolean>;

export type SetupStatus = { needs_admin: boolean; completed: boolean; status: GroupStatus };

export type SecretState = { is_set: boolean };
export type GroupValues = Record<string, unknown>;
export type SettingsResponse = { groups: Record<GroupName, GroupValues>; status: GroupStatus };

export type TestResult = { ok: boolean; message: string };

/** Fired on window after any settings group is saved, so the missing-settings banner can look again. */
export const SETTINGS_SAVED_EVENT = "tf:settings-saved";
