import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, post, setToken, setUnauthorizedHandler } from './api';
import { readToken, writeToken } from './storage';
import type { User } from './types';

interface AuthState {
  user: User | null;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const signOut = useCallback(async () => {
    setToken(null);
    await writeToken(null);
    setUser(null);
  }, []);

  const accept = useCallback(async (accessToken: string) => {
    setToken(accessToken);
    await writeToken(accessToken);
    setUser(await api<User>('/me'));
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => void signOut());
    readToken()
      .then(async (saved) => {
        if (saved) await accept(saved).catch(() => signOut());
      })
      .finally(() => setReady(true));
  }, [accept, signOut]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      ready,
      signOut,
      signIn: async (email, password) => {
        const { access_token } = await post<{ access_token: string }>('/auth/login', { email, password });
        await accept(access_token);
      },
      register: async (fullName, email, password) => {
        const { access_token } = await post<{ access_token: string }>('/auth/register', {
          full_name: fullName,
          email,
          password,
        });
        await accept(access_token);
      },
    }),
    [user, ready, signOut, accept],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
