// Calls the API on the same origin (/api/* is proxied by next.config.ts). Errors carry a plain message for the UI.

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export function messageOf(detail: unknown, status: number): string {
  // The API answers with one plain sentence; raw validation lists are never shown to people.
  if (typeof detail === "string" && detail) return detail;
  if (status === 422 || Array.isArray(detail)) return "Some of the values aren't valid. Please check the form and try again.";
  if (status >= 500) return "Something went wrong on the server. Please try again in a moment.";
  return "That didn't work. Please try again.";
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body != null && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(path, { credentials: "same-origin", ...init, headers });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  const text = await res.text();
  let body: unknown = undefined;
  if (text) {
    try { body = JSON.parse(text); } catch { body = text; }
  }
  if (!res.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : body;
    throw new ApiError(res.status, messageOf(detail, res.status));
  }
  return body as T;
}
