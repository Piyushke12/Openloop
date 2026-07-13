import { backendClient } from './backend-client';
import { API_BASE_URL } from '@/utils/constants';
import type { LoopSession, LoopIteration, CreateLoopInput } from '@/types';

export const loopsService = {
  async createLoop(input: CreateLoopInput): Promise<LoopSession> {
    const res = await backendClient.post<LoopSession>('/loops', input);
    return res.data;
  },

  async getLoop(id: string): Promise<LoopSession> {
    const res = await backendClient.get<LoopSession>(`/loops/${id}`);
    return res.data;
  },

  async listLoops(): Promise<LoopSession[]> {
    const res = await backendClient.get<LoopSession[]>('/loops');
    return res.data;
  },

  async getIteration(sessionId: string, n: number): Promise<LoopIteration> {
    const res = await backendClient.get<LoopIteration>(`/loops/${sessionId}/iterations/${n}`);
    return res.data;
  },

  async pauseLoop(id: string): Promise<LoopSession> {
    const res = await backendClient.post<LoopSession>(`/loops/${id}/pause`);
    return res.data;
  },

  async resumeLoop(id: string): Promise<LoopSession> {
    const res = await backendClient.post<LoopSession>(`/loops/${id}/resume`);
    return res.data;
  },

  async stopLoop(id: string): Promise<LoopSession> {
    const res = await backendClient.post<LoopSession>(`/loops/${id}/stop`);
    return res.data;
  },

  async rerunLoop(id: string): Promise<LoopSession> {
    const res = await backendClient.post<LoopSession>(`/loops/${id}/rerun`);
    return res.data;
  },

  async discussLoop(id: string): Promise<any> {
    const res = await backendClient.post<any>(`/loops/${id}/discuss`);
    return res.data;
  },

  /** Open an SSE stream to /loops/:id/stream. Returns the EventSource. */
  streamLoop(id: string, onEvent: (data: any) => void): EventSource {
    const url = `${API_BASE_URL}/loops/${id}/stream`;
    const es = new EventSource(url);
    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        onEvent(data);
      } catch {
        // ignore non-JSON (heartbeats)
      }
    };
    es.onerror = () => {
      // EventSource auto-reconnects; surface nothing here for now
    };
    return es;
  },
};
