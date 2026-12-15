import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

// Keep 15-min JWT strictly in memory (never localStorage) to prevent XSS token theft
let inMemoryAccessToken: string | null = null;
let onLicenseRenewalRequired: (() => void) | null = null;
let onSessionExpired: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("timemap_csrf_token="));
  if (!match) return null;
  return decodeURIComponent(match.split("=").slice(1).join("="));
}

export function registerApiHooks(hooks: {
  onLicenseRenewalRequired?: () => void;
  onSessionExpired?: () => void;
}): void {
  onLicenseRenewalRequired = hooks.onLicenseRenewalRequired ?? null;
  onSessionExpired = hooks.onSessionExpired ?? null;
}

export const apiClient = axios.create({
  baseURL: "/api/v1",
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (inMemoryAccessToken) {
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  const csrfToken = readCsrfCookie();
  if (csrfToken && config.method && !["get", "head", "options"].includes(config.method.toLowerCase())) {
    config.headers["X-CSRF-Token"] = csrfToken;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  if (!refreshPromise) {
    const csrfToken = readCsrfCookie();
    refreshPromise = axios
      .post(
        "/api/v1/auth/refresh",
        {},
        {
          withCredentials: true,
          headers: csrfToken ? { "X-CSRF-Token": csrfToken } : undefined,
        }
      )
      .then((res) => {
        const nextToken: string | undefined = res.data?.data?.access_token;
        if (nextToken) {
          setAccessToken(nextToken);
          return nextToken;
        }
        return null;
      })
      .catch(() => {
        setAccessToken(null);
        return null;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined;

    const status = error.response?.status;
    const responseData = error.response?.data as
      | { code?: string; detail?: string | { code?: string; detail?: string } }
      | undefined;

    const code =
      responseData?.code ??
      (typeof responseData?.detail === "object"
        ? responseData.detail?.code
        : undefined);

    if (status === 403 && code === "SUBSCRIPTION_RENEWAL_REQUIRED") {
      onLicenseRenewalRequired?.();
    }

    const requestUrl = originalRequest?.url ?? "";
    const isAuthEndpoint =
      requestUrl.includes("/auth/login") ||
      requestUrl.includes("/auth/refresh") ||
      requestUrl.includes("/auth/logout");

    if (status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
      originalRequest._retry = true;
      const newToken = await attemptTokenRefresh();
      if (newToken) {
        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return apiClient(originalRequest);
      }
      onSessionExpired?.();
    }

    return Promise.reject(error);
  }
);

export function extractApiErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | {
          detail?:
            | string
            | { detail?: string; message?: string; code?: string }
            | Array<{ msg?: string; loc?: Array<string | number> }>;
          error?: { detail?: string };
        }
      | undefined;

    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail
        .map((d) => d.msg ?? "Validation error")
        .join(" ");
    }
    if (data?.detail && typeof data.detail === "object" && !Array.isArray(data.detail)) {
      if (data.detail.detail) return data.detail.detail;
      if (data.detail.message) return data.detail.message;
    }
    if (data?.error?.detail) return data.error.detail;
    return err.message || "Request failed.";
  }
  if (err instanceof Error) return err.message;
  return "An unexpected error occurred.";
}
