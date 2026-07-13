import { Routes, Route, Navigate } from 'react-router-dom';
import { ROUTES } from '@/utils/constants';
import { ChatPage, PlanNew, SessionView, SessionsPage, SettingsPage } from '@/pages';

export default function Router() {
  return (
    <Routes>
      <Route path={ROUTES.HOME} element={<SessionsPage mode="all" />} />
      <Route path={ROUTES.LOOPS} element={<SessionsPage mode="loop" />} />
      <Route path={ROUTES.LOOP_NEW} element={<PlanNew />} />
      <Route path={ROUTES.LOOP_SESSION} element={<SessionView />} />
      <Route path={ROUTES.CHAT} element={<SessionsPage mode="chat" />} />
      <Route path={`${ROUTES.CHAT}/:chatId`} element={<ChatPage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="*" element={<Navigate to={ROUTES.HOME} replace />} />
    </Routes>
  );
}
