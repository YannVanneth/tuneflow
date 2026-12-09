// Sends a training file to POST /api/datasets with upload progress (fetch can't report it, so this uses XHR).
// Errors come back as ApiError with the API's plain sentence, e.g. which line of the file is wrong.

import { ApiError, messageOf } from "@/lib/api";
import type { DatasetOut } from "@/lib/runs-types";

export function uploadDataset(file: File, onProgress: (fraction: number) => void): Promise<DatasetOut> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/datasets");
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => { if (e.lengthComputable && e.total > 0) onProgress(e.loaded / e.total); };
    xhr.onerror = () => reject(new ApiError(0, "Can't reach the server. Check your connection and try again."));
    xhr.onload = () => {
      let body: unknown = undefined;
      try { body = xhr.responseText ? JSON.parse(xhr.responseText) : undefined; } catch { body = xhr.responseText; }
      if (xhr.status >= 200 && xhr.status < 300) { onProgress(1); return resolve(body as DatasetOut); }
      const detail = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : body;
      reject(new ApiError(xhr.status, messageOf(detail, xhr.status)));
    };
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}
