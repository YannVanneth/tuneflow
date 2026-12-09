export type NotifyChannel = "none" | "discord" | "telegram" | "webhook";

export type NotifyPrefs = {
  channel: NotifyChannel;
  target: { is_set: boolean };
  on_done: boolean;
  on_failed: boolean;
  telegram_configured: boolean;
};
