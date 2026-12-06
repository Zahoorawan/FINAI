import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';

import { api, post, setUnauthorizedHandler, token } from './api';
import type { User } from './types';

import { AuthContext, type Auth } from './auth-context';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(() => !token.get());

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
    if (!saved) return;
    // Check the saved token with the server; either way the app is ready once it answers.
    api<User>('/me')
      .then(
        (me) => setUser(me),
        () => signOut(),
      )
      .finally(() => setReady(true));
  }, [signOut]);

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
