import { API_URL } from "./api";

type ApiErrorBody = { detail?: unknown };

async function responseError(response: Response): Promise<Error> {
  let message = `${response.status} ${response.statusText}`;
  try {
    const body = (await response.json()) as ApiErrorBody;
    if (typeof body.detail === "string") message = body.detail;
  } catch {
    // Preserve the HTTP status when the API did not return JSON.
  }
  const requestId = response.headers.get("X-Request-ID");
  if (requestId) message = `${message} · Request ${requestId}`;
  return new Error(message);
}

export async function labJson<T>(path: string, init?: RequestInit): Promise<T> {
  const request = () => fetch(`${API_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  let response: Response;
  try {
    response = await request();
  } catch (caught) {
    const method = (init?.method ?? "GET").toUpperCase();
    if (method !== "GET") throw caught;
    await new Promise((resolve) => window.setTimeout(resolve, 150));
    response = await request();
  }
  if (!response.ok) throw await responseError(response);
  return (await response.json()) as T;
}

export async function labUpload<T>(path: string, body: FormData): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { method: "POST", body });
  if (!response.ok) throw await responseError(response);
  return (await response.json()) as T;
}

export function readableError(value: unknown): string {
  return value instanceof Error ? value.message : "The request could not be completed.";
}
