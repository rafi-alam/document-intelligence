import { apiUrl, toApiError, unreachable } from "./client";
import type { UploadResult } from "./types";

/**
 * Sends one file. fetch cannot say how much was sent, so this uses the older XMLHttpRequest.
 * Every file gets its own request, so that each has its own progress and one failure stays alone.
 */
export function uploadFile(file: File, onProgress: (share: number) => void): Promise<UploadResult> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("files", file);
    const request = new XMLHttpRequest();
    request.open("POST", apiUrl("/documents"));
    request.withCredentials = true;
    request.responseType = "json";
    request.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) onProgress(event.loaded / event.total);
    };
    request.onerror = () => reject(unreachable());
    request.onload = () => {
      // A refused file is a normal answer: 422, with the reason in the results.
      const result = (request.response as { results?: UploadResult[] } | null)?.results?.[0];
      if (result) resolve(result);
      else reject(toApiError(request.status, request.response));
    };
    request.send(form);
  });
}
