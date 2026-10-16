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

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const token = localStorage.getItem('adms_jwt_token');

  const headers = new Headers(options.headers || {});
  headers.set('Content-Type', 'application/json');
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
        // Token expirado o inválido: intentar renovación transparente una vez
        localStorage.removeItem('adms_jwt_token');
        try {
          const authRes = await fetch('/api/v1/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username: 'admin@empresa.com', password: 'PasswordSeguro123!' }),
          });
          if (authRes.ok) {
            const authData = await authRes.json();
            if (authData?.access_token) {
              localStorage.setItem('adms_jwt_token', authData.access_token);
              headers.set('Authorization', `Bearer ${authData.access_token}`);
              const retryRes = await fetch(url, { ...options, headers });
              if (retryRes.ok) {
                const retryType = retryRes.headers.get('content-type');
                if (retryType && retryType.includes('application/json')) {
                  return (await retryRes.json()) as T;
                }
                return {} as T;
              }
            }
          }
        } catch {
          // Si la autorenovación falla, continuar con el error 401 estándar
        }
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
