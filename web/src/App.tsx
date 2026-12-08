import { Navigate, Route, Routes } from 'react-router';

import { Shell } from './components/Shell';
import { Spinner } from './components/ui';
import { useAuth } from './lib/auth-context';
import Assistant from './pages/Assistant';
import Settings from './pages/Settings';
import Bills from './pages/Bills';
import Budgets from './pages/Budgets';
import Goals from './pages/Goals';
import Reminders from './pages/Reminders';
import ImportReview from './pages/ImportReview';
import Overview from './pages/Overview';
import SignIn from './pages/SignIn';
import Transactions from './pages/Transactions';

export default function App() {
  const { user, ready } = useAuth();

  if (!ready) {
    return (
      <div className="grid min-h-dvh place-items-center bg-desk text-ink-3">
        <Spinner />
      </div>
    );
  }

  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<SignIn />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Overview />} />
        <Route path="transactions" element={<Transactions />} />
        <Route path="imports/:id" element={<ImportReview />} />
        <Route path="recurring" element={<Bills />} />
        <Route path="budgets" element={<Budgets />} />
        <Route path="goals" element={<Goals />} />
        <Route path="reminders" element={<Reminders />} />
        <Route path="assistant" element={<Assistant />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
