import { UserRole } from '../types';

export interface AuthUser {
  email: string;
  fullName: string;
}

export interface StoredAuthSession {
  accessToken: string;
  role: UserRole;
  user: AuthUser;
}

const SESSION_KEY = 'nova_auth_session';
export const UNAUTHORIZED_EVENT = 'nova:unauthorized';

export function saveAuthSession(session: StoredAuthSession, remember: boolean): void {
  const raw = JSON.stringify(session);
  clearAuthSession();
  if (remember) {
    localStorage.setItem(SESSION_KEY, raw);
  } else {
    sessionStorage.setItem(SESSION_KEY, raw);
  }
}

export function loadAuthSession(): StoredAuthSession | null {
  const raw = localStorage.getItem(SESSION_KEY) || sessionStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredAuthSession;
    if (!parsed?.accessToken || !parsed?.role || !parsed?.user?.email) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function clearAuthSession(): void {
  localStorage.removeItem(SESSION_KEY);
  sessionStorage.removeItem(SESSION_KEY);
}

export function getAccessToken(): string | null {
  return loadAuthSession()?.accessToken ?? null;
}

export async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  const token = getAccessToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(input, { ...init, headers });
  if (response.status === 401 && token) {
    clearAuthSession();
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
  }
  return response;
}
