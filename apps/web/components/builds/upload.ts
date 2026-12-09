// Sends one file to POST /api/builds/{id}/sources (field `files`) with upload progress, so each file in a
// many-file drop gets its own bar. Uses XHR because fetch can't report upload progress.

import { ApiError, messageOf } from "@/lib/api";
import type { SourceOut } from "@/lib/builds-types";

export function uploadSource(buildId: string, file: File, onProgress: (fraction: number) => void): Promise<SourceOut[]> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/builds/${encodeURIComponent(buildId)}/sources`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => { if (e.lengthComputable && e.total > 0) onProgress(e.loaded / e.total); };
    xhr.onerror = () => reject(new ApiError(0, "Can't reach the server. Check your connection and try again."));
    xhr.onload = () => {
      let body: unknown = undefined;
      try { body = xhr.responseText ? JSON.parse(xhr.responseText) : undefined; } catch { body = xhr.responseText; }
      if (xhr.status >= 200 && xhr.status < 300) { onProgress(1); return resolve((body as SourceOut[]) ?? []); }
      const detail = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : body;
      reject(new ApiError(xhr.status, messageOf(detail, xhr.status)));
    };
    const form = new FormData();
    form.append("files", file);
    xhr.send(form);
  });
}

/** Runs `work` over `items`, at most `limit` at a time. */
export async function eachLimited<T>(items: T[], limit: number, work: (item: T) => Promise<void>): Promise<void> {
  let next = 0;
  const lane = async () => { while (next < items.length) await work(items[next++]); };
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, lane));
}
