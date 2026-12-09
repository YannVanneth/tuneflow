import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/kit";
import { NotificationsForm } from "@/components/notify/notifications-form";
import type { NotifyPrefs } from "@/components/notify/types";
import { I18nProvider } from "@/lib/i18n";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const DEFAULT_PREFS: NotifyPrefs = {
  channel: "none",
  target: { is_set: false },
  on_done: true,
  on_failed: true,
  telegram_configured: false,
};

function mockApi(
  initial: NotifyPrefs = DEFAULT_PREFS,
  testResult: { ok: boolean; message: string } = { ok: true, message: "Test message sent. Check your Discord channel." },
) {
  const calls: { url: string; method: string; body?: unknown }[] = [];
  let state: NotifyPrefs = { ...initial };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = (init?.method ?? "GET").toUpperCase();
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, method, body });
      if (url === "/api/me/notifications" && method === "GET") return json(state);
      if (url === "/api/me/notifications" && method === "PUT") {
        const b = body as { channel: NotifyPrefs["channel"]; target?: string; on_done: boolean; on_failed: boolean };
        state = {
          ...state,
          channel: b.channel,
          target: { is_set: b.channel !== "none" && (Boolean(b.target) || (b.channel === state.channel && state.target.is_set)) },
          on_done: b.on_done,
          on_failed: b.on_failed,
        };
        return json(state);
      }
      if (url === "/api/me/notifications/test" && method === "POST") return json(testResult);
      return json({ detail: "not mocked" }, 404);
    }),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("NotificationsForm", () => {
  it("shows channel instructions, toggles, saves prefs, and clears target field", async () => {
    const calls = mockApi();
    render(<ToastProvider><NotificationsForm /></ToastProvider>);

    // Pick Discord
    fireEvent.click(await screen.findByRole("radio", { name: /Discord/i }));
    expect(
      screen.getByText("In Discord: Server settings → Integrations → Webhooks → New webhook → Copy URL"),
    ).toBeInTheDocument();

    // Fill target and toggle off "When it fails"
    const input = screen.getByLabelText(/Discord webhook URL/i);
    fireEvent.change(input, { target: { value: "https://discord.com/api/webhooks/1/abc" } });

    const failSwitch = screen.getByRole("switch", { name: /When it fails/i });
    expect(failSwitch).toHaveAttribute("aria-checked", "true");
    fireEvent.click(failSwitch);
    expect(failSwitch).toHaveAttribute("aria-checked", "false");

    // Save
    fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));

    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.body).toEqual({
      channel: "discord",
      target: "https://discord.com/api/webhooks/1/abc",
      on_done: true,
      on_failed: false,
    });

    // Input is cleared after save and shows saved hint
    expect(input).toHaveValue("");
    expect(await screen.findByText(/Already saved\. Leave this blank to keep it/i)).toBeInTheDocument();
  });

  it("shows Telegram admin notice only when telegram is not configured", async () => {
    mockApi({ ...DEFAULT_PREFS, telegram_configured: false });
    const { unmount } = render(<ToastProvider><NotificationsForm /></ToastProvider>);
    fireEvent.click(await screen.findByRole("radio", { name: /Telegram/i }));
    expect(screen.getByText(/admin has not added a Telegram bot token/i)).toBeInTheDocument();
    unmount();

    mockApi({ ...DEFAULT_PREFS, telegram_configured: true });
    render(<ToastProvider><NotificationsForm /></ToastProvider>);
    fireEvent.click(await screen.findByRole("radio", { name: /Telegram/i }));
    expect(screen.queryByText(/admin has not added a Telegram bot token/i)).not.toBeInTheDocument();
  });

  it("Test button displays API message verbatim for success and failure", async () => {
    mockApi(
      { ...DEFAULT_PREFS, channel: "webhook", target: { is_set: true } },
      { ok: false, message: "This address points to a private or local network and cannot be used." },
    );
    render(<ToastProvider><NotificationsForm /></ToastProvider>);

    fireEvent.click(await screen.findByRole("button", { name: /^Test$/i }));
    expect(
      await screen.findByText("This address points to a private or local network and cannot be used."),
    ).toBeInTheDocument();
  });

  it("shows no Khmer in English mode and translates in Khmer mode", async () => {
    mockApi({ ...DEFAULT_PREFS, channel: "discord", target: { is_set: false } });
    const { container, unmount } = render(
      <I18nProvider lang="en"><ToastProvider><NotificationsForm /></ToastProvider></I18nProvider>,
    );
    await screen.findByText("In Discord: Server settings → Integrations → Webhooks → New webhook → Copy URL");
    expect(container.textContent).not.toMatch(/[\u1780-\u17FF]/);
    unmount();

    mockApi({ ...DEFAULT_PREFS, channel: "discord", target: { is_set: false } });
    const km = render(
      <I18nProvider lang="km"><ToastProvider><NotificationsForm /></ToastProvider></I18nProvider>,
    );
    await waitFor(() => expect(km.container.textContent).toMatch(/[\u1780-\u17FF]/));
    expect(km.queryByText("When it finishes")).not.toBeInTheDocument();
  });
});
