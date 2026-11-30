export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

interface Options {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  form?: FormData;
}

const TOKEN_KEY = "loksetu.token";
export const UNAUTHORIZED_EVENT = "loksetu:unauthorized";

export const session = {
  get token(): string | null {
    return typeof window === "undefined" ? null : window.sessionStorage.getItem(TOKEN_KEY);
  },
  set(token: string) {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  },
  clear() {
    window.sessionStorage.removeItem(TOKEN_KEY);
  },
};

/** Calls the LokSetu API, signed in with the session token when there is one. */
export async function api<T>(path: string, { method = "GET", body, form }: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = session.token;
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Cannot reach the LokSetu server. Is the backend running?", 0);
  }
  if (res.status === 401 && token) {
    // The session expired or was revoked: drop it and let the app send the person to sign in.
    session.clear();
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

/** Fetches a private file (a photo). Staff send their token; citizens pass the access code in the path. */
export async function apiBlob(path: string, { auth = true }: { auth?: boolean } = {}): Promise<Blob> {
  const headers: Record<string, string> = {};
  const token = auth ? session.token : null;
  if (token) headers["Authorization"] = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { headers, cache: "no-store" });
  } catch {
    throw new ApiError("Cannot reach the LokSetu server. Is the backend running?", 0);
  }
  if (!res.ok) throw new ApiError(res.statusText, res.status);
  return res.blob();
}

export const TALUKAS = [
  "Nanded", "Ardhapur", "Mudkhed", "Bhokar", "Biloli", "Degloor", "Kandhar", "Loha",
  "Naigaon", "Hadgaon", "Kinwat", "Mahur", "Dharmabad", "Umri", "Himayatnagar", "Mukhed",
];
