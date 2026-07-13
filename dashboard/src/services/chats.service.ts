import { backendClient } from './backend-client';

export interface ChatSession {
  id: string;
  title: string;
  repoPath: string | null;
  createdAt: string;
  updatedAt: string;
}

export const chatsService = {
  async listChats(limit = 50): Promise<ChatSession[]> {
    const res = await backendClient.get<ChatSession[]>(`/chats?limit=${limit}`);
    return res.data || [];
  },

  async createChat(title = 'New chat', repoPath: string | null = null): Promise<ChatSession> {
    const res = await backendClient.post<ChatSession>('/chats', { title, repoPath });
    if (!res.data) throw new Error('Failed to create chat');
    return res.data;
  },
};
