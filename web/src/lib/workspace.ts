import { createContext, useContext } from 'react';

import type { AddMode } from '@/components/AddDialog';

import type { Month } from './format';

export interface Workspace {
  month: Month;
  setMonth: (m: Month) => void;
  openAdd: (mode?: AddMode) => void;
}

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace outside Shell');
  return ctx;
}
