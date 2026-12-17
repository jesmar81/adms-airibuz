import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import type { AuthUser, LoginResponse } from '@/types';

interface AuthContextType {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (username: string, password: string, codigo?: string) => Promise<{ success: boolean; error?: string; mfa?: boolean }>;
  setSession: (token: string, user: AuthUser) => void;
  logout: () => void;
  can: (section: string, action: string) => boolean;
  canViewSensitive: () => boolean;
  isSuperAdmin: () => boolean;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = 'adms_jwt_token';
const USER_KEY = 'adms_auth_user';

export function isTokenExpired(jwtToken: string | null): boolean {
  if (!jwtToken) return true;
  try {
    const parts = jwtToken.split('.');
    if (parts.length !== 3) return true;
    const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (!payload.exp) return false;
    // Expirado si el tiempo actual supera exp (con 30s de gracia)
    return Date.now() >= (payload.exp * 1000) - 30000;
  } catch {
    return true;
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => {
    const saved = localStorage.getItem(TOKEN_KEY);
    if (saved && !isTokenExpired(saved)) {
      return saved;
    }
    localStorage.removeItem(TOKEN_KEY);
    return null;
  });

  const [user, setUser] = useState<AuthUser | null>(() => {
    const saved = localStorage.getItem(USER_KEY);
    if (saved) {
      try {
        return JSON.parse(saved);
      } catch {
        return null;
      }
    }
    return null;
  });

  const [isLoading, setIsLoading] = useState<boolean>(false);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }, []);

  const refreshProfile = useCallback(async () => {
    const currentToken = localStorage.getItem(TOKEN_KEY);
    if (!currentToken || isTokenExpired(currentToken)) {
      logout();
      return;
    }

    try {
      const res = await fetch('/api/v1/auth/me', {
        headers: { Authorization: `Bearer ${currentToken}` },
      });
      if (res.ok) {
        const freshUser: AuthUser = await res.json();
        setUser(freshUser);
        localStorage.setItem(USER_KEY, JSON.stringify(freshUser));
      } else if (res.status === 401) {
        // Token revocado o inválido
        logout();
      }
    } catch {
      // Error de red, mantener caché de usuario actual
    }
  }, [logout]);

  useEffect(() => {
    if (!token || isTokenExpired(token)) {
      logout();
    } else {
      refreshProfile();
    }

    // Comprobación periódica de expiración cada 60s
    const interval = setInterval(() => {
      const currentToken = localStorage.getItem(TOKEN_KEY);
      if (!currentToken || isTokenExpired(currentToken)) {
        logout();
      }
    }, 60000);

    const handleUnauthorized = () => {
      logout();
    };
    window.addEventListener('adms:unauthorized', handleUnauthorized);

    return () => {
      clearInterval(interval);
      window.removeEventListener('adms:unauthorized', handleUnauthorized);
    };
  }, [token, refreshProfile, logout]);

  useEffect(() => {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  }, [token]);

  useEffect(() => {
    if (user) {
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(USER_KEY);
    }
  }, [user]);

  const setSession = useCallback((newToken: string, newUser: AuthUser) => {
    setToken(newToken);
    setUser(newUser);
    localStorage.setItem(TOKEN_KEY, newToken);
    localStorage.setItem(USER_KEY, JSON.stringify(newUser));
  }, []);

  const login = async (username: string, password: string, codigo?: string): Promise<{ success: boolean; error?: string; mfa?: boolean }> => {
    setIsLoading(true);
    try {
      const res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password, codigo: codigo || undefined }),
      });

      if (res.ok) {
        const data: LoginResponse = await res.json();
        setToken(data.access_token);
        setUser(data.user);
        localStorage.setItem(TOKEN_KEY, data.access_token);
        localStorage.setItem(USER_KEY, JSON.stringify(data.user));
        setIsLoading(false);
        return { success: true };
      } else {
        const errData = await res.json().catch(() => ({ detail: 'Credenciales inválidas' }));
        setIsLoading(false);
        if (errData.detail === 'mfa_requerido') return { success: false, mfa: true };
        return { success: false, error: errData.detail || 'Error al iniciar sesión' };
      }
    } catch (err: any) {
      setIsLoading(false);
      return { success: false, error: 'No se pudo contactar al servidor ADMS' };
    }
  };

  const can = useCallback((section: string, action: string): boolean => {
    if (!user) return false;
    if (user.is_superadmin || user.role === 'superadmin') return true;
    if (!user.permissions) return false;
    const actions = user.permissions[section];
    if (!actions || !Array.isArray(actions)) return false;
    return actions.includes(action);
  }, [user]);

  const canViewSensitive = useCallback((): boolean => {
    if (!user) return false;
    return !!(
      user.is_superadmin ||
      user.can_view_sensitive ||
      user.role === 'superadmin' ||
      user.role === 'admin' ||
      user.role === 'rh'
    );
  }, [user]);

  const isSuperAdmin = useCallback((): boolean => {
    return !!(user?.is_superadmin || user?.role === 'superadmin');
  }, [user]);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!token && !!user,
        isLoading,
        login,
        setSession,
        logout,
        can,
        canViewSensitive,
        isSuperAdmin,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
