import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, post, setUnauthorizedHandler, token } from './api';
import type { User } from './types';

interface Auth {
  user: User | null;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const signOut = useCallback(() => {
    token.set(null);
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

  const accept = useCallback(async (access: string) => {
    token.set(access);
    setUser(await api<User>('/me'));
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(signOut);
    const saved = token.get();
    if (!saved) return setReady(true);
    accept(saved)
      .catch(signOut)
      .finally(() => setReady(true));
  }, [accept, signOut]);

  const value = useMemo<Auth>(
    () => ({
      user,
      ready,
      signOut,
      signIn: async (email, password) => accept((await post<{ access_token: string }>('/auth/login', { email, password })).access_token),
      register: async (full_name, email, password) =>
        accept((await post<{ access_token: string }>('/auth/register', { full_name, email, password })).access_token),
    }),
    [user, ready, signOut, accept],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth outside AuthProvider');
  return ctx;
}
