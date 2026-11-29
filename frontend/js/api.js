// Fetch API wrapper with in-memory JWT access token and HttpOnly refresh-cookie hydration

let accessToken = null;
let currentUser = null;
let refreshPromise = null;

export function getAccessToken() {
  return accessToken;
}

export function getCurrentUser() {
  return currentUser;
}

export function setSession(token, user) {
  accessToken = token || null;
  currentUser = user || null;
}

export function clearSession() {
  accessToken = null;
  currentUser = null;
}

export async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const res = await fetch('/api/auth/session', {
        method: 'GET',
        credentials: 'include',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
        },
      });
      if (!res.ok) {
        clearSession();
        return null;
      }
      const data = await res.json();
      if (!data?.authenticated || !data?.access_token) {
        clearSession();
        return null;
      }
      setSession(data.access_token, data.user);
      return data;
    } catch {
      clearSession();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function apiRequest(path, options = {}) {
  const {
    method = 'GET',
    body = undefined,
    isFormData = false,
    retryOn401 = true,
  } = options;

  const headers = new Headers(options.headers || {});
  headers.set('X-Requested-With', 'XMLHttpRequest');
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }
  if (!isFormData && body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const fetchOpts = {
    method,
    headers,
    credentials: 'include',
  };
  if (body !== undefined) {
    fetchOpts.body = isFormData ? body : JSON.stringify(body);
  }

  let response = await fetch(path, fetchOpts);
  if (response.status === 401 && retryOn401 && !path.startsWith('/api/auth/')) {
    const refreshed = await refreshAccessToken();
    if (refreshed && refreshed.access_token) {
      headers.set('Authorization', `Bearer ${refreshed.access_token}`);
      response = await fetch(path, { ...fetchOpts, headers });
    }
  }

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json')
    ? await response.json().catch(() => ({}))
    : await response.text().catch(() => '');

  if (!response.ok) {
    let msg = 'Request failed. Please try again.';
    if (typeof data === 'object' && data !== null) {
      if (typeof data.detail === 'string') {
        msg = data.detail;
      } else if (Array.isArray(data.detail) && data.detail.length > 0) {
        msg = data.detail.map((e) => e.msg || e.message || JSON.stringify(e)).join(' ');
      } else if (data.message) {
        msg = data.message;
      }
    }
    const err = new Error(msg);
    err.status = response.status;
    err.data = data;
    throw err;
  }

  return data;
}
