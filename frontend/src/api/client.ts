// Enterprise API HTTP Client

const API_BASE_URL = '/api/v1';

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(message: string, status: number, data?: any) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export function getAuthToken(): string | null {
  return localStorage.getItem('adms_jwt_token') || localStorage.getItem('token');
}

export function triggerFileDownload(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.style.display = 'none';
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    window.URL.revokeObjectURL(url);
    if (a.parentNode) {
      a.parentNode.removeChild(a);
    }
  }, 1000);
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();

  const headers = new Headers(options.headers || {});
  // Con FormData el navegador pone el Content-Type multipart con su boundary.
  if (!(options.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  headers.set('Accept', 'application/json');

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const url = endpoint.startsWith('http') ? endpoint : `${API_BASE_URL}${endpoint}`;

  try {
    const res = await fetch(url, {
      ...options,
      headers,
    });

    if (!res.ok) {
      if (res.status === 401) {
        localStorage.removeItem('adms_jwt_token');
        localStorage.removeItem('adms_auth_user');
        window.dispatchEvent(new CustomEvent('adms:unauthorized'));
      }
      let errData;
      try {
        errData = await res.json();
      } catch {
        errData = { detail: res.statusText };
      }
      throw new ApiError(errData.detail || errData.title || `Error ${res.status}`, res.status, errData);
    }

    // Check if response is empty
    const contentType = res.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      return (await res.json()) as T;
    }
    return {} as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    // Network error or backend unreachable
    throw new ApiError('No se pudo conectar al servidor ADMS', 503, err);
  }
}

export async function apiDownloadBlob(
  endpoint: string,
  options: RequestInit = {}
): Promise<Blob> {
  const token = getAuthToken();

  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const url = endpoint.startsWith('http') ? endpoint : `${API_BASE_URL}${endpoint}`;

  try {
    const res = await fetch(url, {
      ...options,
      headers,
    });

    if (!res.ok) {
      if (res.status === 401) {
        localStorage.removeItem('adms_jwt_token');
        localStorage.removeItem('adms_auth_user');
        window.dispatchEvent(new CustomEvent('adms:unauthorized'));
      }
      let errData;
      try {
        errData = await res.json();
      } catch {
        errData = { detail: res.statusText };
      }
      throw new ApiError(errData.detail || errData.title || `Error ${res.status}`, res.status, errData);
    }

    return await res.blob();
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    throw new ApiError('No se pudo conectar al servidor ADMS', 503, err);
  }
}

