import { API_URL } from "./address";

/** An answer from the backend that says no, or no answer at all (status 0). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fields: { field: string; message: string }[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type QueryValues = Record<string, string | number | boolean | null | undefined>;

/** Leaves out everything that is empty. */
export function toQueryString(values: QueryValues): string {
  const parameters = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") {
      parameters.set(name, String(value));
    }
  }
  const text = parameters.toString();
  return text ? `?${text}` : "";
}

export function apiUrl(path: string, query: QueryValues = {}): string {
  return `${API_URL}${path}${toQueryString(query)}`;
}

export function unreachable(): ApiError {
  return new ApiError(0, "unreachable", "The server does not answer. Check that it is running.");
}

/** Reads the error shape of the backend: {"error": {code, message, details}}. */
export function toApiError(status: number, body: unknown): ApiError {
  const error = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)
    ?.error;
  if (!error?.code || !error.message) {
    return new ApiError(status, `http_${status}`, "Something went wrong on the server.");
  }
  const fields = Array.isArray(error.details) ? error.details : [];
  return new ApiError(status, error.code, error.message, fields);
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  query?: QueryValues;
  /** Sent as JSON, or as a form if it is URLSearchParams. */
  body?: object;
  signal?: AbortSignal;
}

export async function request<Result>(path: string, options: RequestOptions = {}): Promise<Result> {
  const { method = "GET", query, body, signal } = options;
  const isForm = body instanceof URLSearchParams;
  let response: Response;
  try {
    response = await fetch(apiUrl(path, query), {
      method,
      signal,
      // The sign-in is a cookie that scripts cannot read.
      credentials: "include",
      headers: body && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: isForm ? body : body && JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw unreachable();
  }
  const text = await response.text();
  let answer: unknown = null;
  try {
    answer = text ? JSON.parse(text) : null;
  } catch {
    // Not from the backend, for example an error page of a proxy.
    throw toApiError(response.status, null);
  }
  if (!response.ok) throw toApiError(response.status, answer);
  return answer as Result;
}
