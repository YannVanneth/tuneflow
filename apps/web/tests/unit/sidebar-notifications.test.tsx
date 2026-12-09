import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { SessionCtx } from "@/lib/session";

vi.mock("next/navigation", () => ({ usePathname: () => "/projects" }));
vi.mock("next/link", () => ({
  default: ({ children, href, ...rest }: { children: React.ReactNode; href: string }) => (
    <a href={href} {...rest}>{children}</a>
  ),
}));

import { AppSidebar } from "@/components/app-sidebar";

const memberSession = {
  user: {
    id: 2,
    email: "member@example.com",
    name: "Dara",
    role: "member" as const,
    monthly_budget_usd: 20,
    language: "en" as const,
  },
  signOut: async () => {},
};

describe("AppSidebar notifications link", () => {
  it("links Notifications to /account/notifications for signed-in users", () => {
    render(
      <I18nProvider lang="en">
        <SessionCtx.Provider value={memberSession}>
          <AppSidebar />
        </SessionCtx.Provider>
      </I18nProvider>,
    );
    const link = screen.getByRole("link", { name: "Notifications" });
    expect(link).toHaveAttribute("href", "/account/notifications");
  });

  it("translates Notifications in Khmer mode", () => {
    render(
      <I18nProvider lang="km">
        <SessionCtx.Provider value={memberSession}>
          <AppSidebar />
        </SessionCtx.Provider>
      </I18nProvider>,
    );
    const link = screen.getByRole("link", { name: "ការជូនដំណឹង" });
    expect(link).toHaveAttribute("href", "/account/notifications");
  });
});
