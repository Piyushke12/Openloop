import { Routes, Route, Navigate } from 'react-router-dom';
import { ROUTES } from '@/utils/constants';
import { KnowledgeBasePage, ChatPage, RepositoryPage } from '@/pages';

export default function Router() {
  return (
    <Routes>
      <Route path={ROUTES.HOME} element={<Navigate to={ROUTES.KNOWLEDGE_BASE} replace />} />
      <Route path={ROUTES.KNOWLEDGE_BASE} element={<KnowledgeBasePage />} />
      <Route path={ROUTES.REPOSITORIES} element={<RepositoryPage />} />
      <Route path={ROUTES.CHAT} element={<ChatPage />} />
      <Route path={`${ROUTES.CHAT}/:chatId`} element={<ChatPage />} />
      <Route path="*" element={<Navigate to={ROUTES.KNOWLEDGE_BASE} replace />} />
    </Routes>
  );
}