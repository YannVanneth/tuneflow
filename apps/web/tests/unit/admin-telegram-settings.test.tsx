import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "@/app/(app)/admin/settings/page";
import { ToastProvider } from "@/components/kit";
import { I18nProvider } from "@/lib/i18n";

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

const SETTINGS_FIXTURE = {
  groups: {
    public_url: { mode: "tunnel", custom_url: "" },
    vast: { api_key: { is_set: true } },
    llm: { provider: "anthropic", base_url: "", api_key: { is_set: true }, model: "claude-haiku-5-5" },
    google: { client_id: "", client_secret: { is_set: false } },
    huggingface: { client_id: "", client_secret: { is_set: false }, fallback_token: { is_set: false } },
    telegram: { bot_token: { is_set: false } },
    defaults: { user_monthly_budget_usd: 20, run_max_spend_usd: 5, runner_image: "ghcr.io/tuneflow/runner:latest", gguf_quant: "q4_k_m" },
  },
  status: {
    public_url: true,
    vast: true,
    llm: true,
    google: false,
    huggingface: false,
    telegram: false,
    defaults: true,
  },
};

describe("Admin settings Telegram card", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("renders Telegram card with bot token secret field, BotFather guide, and working Test button", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/settings" && (!init?.method || init.method === "GET")) {
        return json(SETTINGS_FIXTURE);
      }
      if (url === "/api/settings/telegram/test" && init?.method === "POST") {
        return json({ ok: true, message: "Connected to Telegram bot @team_bot." });
      }
      if (url === "/api/settings/telegram" && init?.method === "PUT") {
        return json({
          ...SETTINGS_FIXTURE,
          groups: { ...SETTINGS_FIXTURE.groups, telegram: { bot_token: { is_set: true } } },
          status: { ...SETTINGS_FIXTURE.status, telegram: true },
        });
      }
      throw new Error(`Unexpected fetch ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <I18nProvider lang="en">
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </I18nProvider>,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });

    const card = screen.getByRole("region", { name: "Telegram" });
    expect(within(card).getByText("In Telegram, talk to @BotFather, send /newbot, copy the token")).toBeInTheDocument();

    const input = within(card).getByLabelText("Telegram bot token") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.change(input, { target: { value: "123456:ABC-DEF" } });

    await act(async () => {
      fireEvent.click(within(card).getByRole("button", { name: "Test" }));
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(within(card).getByText("Connected to Telegram bot @team_bot.")).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(within(card).getByRole("button", { name: "Save" }));
      await new Promise((r) => setTimeout(r, 0));
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/settings/telegram",
      expect.objectContaining({ method: "PUT", body: JSON.stringify({ bot_token: "123456:ABC-DEF" }) }),
    );
  });

  it("translates Telegram card guide in Khmer mode", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(SETTINGS_FIXTURE)));
    render(
      <I18nProvider lang="km">
        <ToastProvider>
          <SettingsPage />
        </ToastProvider>
      </I18nProvider>,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });

    const card = screen.getByRole("region", { name: "Telegram" });
    expect(within(card).queryByText("In Telegram, talk to @BotFather, send /newbot, copy the token")).toBeNull();
  });
});
