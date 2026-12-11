export class ApiError extends Error {
  status: number;

  constructor(message: string, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const API_BASE = ['localhost', '127.0.0.1'].includes(window.location.hostname) ? 'http://127.0.0.1:8017/api' : '/api';

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { credentials: 'same-origin', ...init, headers });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError('The local service is unavailable. Check that the backend is running.');
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string; message?: string } | null;
    throw new ApiError(body?.detail || body?.message || `The request failed with status ${response.status}.`, response.status);
  }

  if (response.status === 204) return undefined as T;
  if (init.method === 'HEAD') return undefined as T;
  if (response.headers.get('content-type')?.includes('application/json') !== true) return await response.blob() as T;
  return response.json() as Promise<T>;
}

export async function apiFileUrl(path: string): Promise<string> {
  const headers = new Headers();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { credentials: 'same-origin', headers });
  } catch {
    throw new ApiError('The local service is unavailable. Check that the backend is running.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new ApiError(body?.detail || `The request failed with status ${response.status}.`, response.status);
  }
  return URL.createObjectURL(await response.blob());
}
