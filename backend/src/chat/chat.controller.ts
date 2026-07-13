import { Request, Response } from 'express';
import { chatService } from './chat.service';
import { runPi } from '../loops/pi-client';
import config from '../utils/config';
import logger from '../utils/logger';
import { existsSync, mkdirSync } from 'fs';

function chatIdFromReq(req: Request): string {
  const id = req.params.id;
  if (typeof id !== 'string') throw new Error('Missing chat id');
  return id;
}

function ensureWorkspace(p: string) {
  if (!existsSync(p)) {
    try {
      mkdirSync(p, { recursive: true });
    } catch (e: any) {
      logger.warn(`[chat] could not create workspace ${p}: ${e.message}`);
    }
  }
}

function buildChatPrompt(history: Array<{ role: string; content: string }>, current: string): string {
  const lines: string[] = [];
  if (history.length > 0) {
    lines.push('Previous conversation:');
    for (const m of history) {
      const speaker = m.role === 'user' ? 'User' : 'Assistant';
      lines.push(`${speaker}: ${m.content}`);
    }
    lines.push('');
  }
  lines.push(`User: ${current}`);
  lines.push('Assistant:');
  return lines.join('\n');
}

export const chatController = {
  async createChat(req: Request, res: Response): Promise<void> {
    try {
      const { title, repoPath } = req.body ?? {};
      const chat = await chatService.createChat({ title, repoPath: repoPath || null });
      res.status(201).json({ success: true, data: chat });
    } catch (e: any) {
      logger.error('createChat failed', e);
      res.status(400).json({ success: false, error: e.message });
    }
  },

  async listChats(_req: Request, res: Response): Promise<void> {
    try {
      const chats = await chatService.listChats();
      res.json({ success: true, data: chats });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async getChat(req: Request, res: Response): Promise<void> {
    try {
      const chat = await chatService.getChat(chatIdFromReq(req));
      if (!chat) {
        res.status(404).json({ success: false, error: 'Chat not found' });
        return;
      }
      res.json({ success: true, data: chat });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async deleteChat(req: Request, res: Response): Promise<void> {
    try {
      await chatService.deleteChat(chatIdFromReq(req));
      res.json({ success: true });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  async updateTitle(req: Request, res: Response): Promise<void> {
    try {
      const { title } = req.body ?? {};
      if (!title) {
        res.status(400).json({ success: false, error: 'title is required' });
        return;
      }
      const chat = await chatService.setTitle(chatIdFromReq(req), title);
      res.json({ success: true, data: chat });
    } catch (e: any) {
      res.status(500).json({ success: false, error: e.message });
    }
  },

  /** SSE stream. Body: { chatId?: string, content: string, repoPath?: string, initialTitle?: string }.
   *  Creates a chat if chatId is missing. Persists user + assistant messages. */
  async sendMessage(req: Request, res: Response): Promise<void> {
    const { chatId, content, repoPath, initialTitle } = req.body ?? {};
    if (!content || typeof content !== 'string' || !content.trim()) {
      res.status(400).json({ success: false, error: 'content is required' });
      return;
    }

    res.setHeader('Content-Type', 'text/event-stream');
    res.setHeader('Cache-Control', 'no-cache');
    res.setHeader('Connection', 'keep-alive');
    res.setHeader('X-Accel-Buffering', 'no');
    res.flushHeaders?.();

    const send = (obj: any) => {
      try {
        res.write(`data: ${JSON.stringify(obj)}\n\n`);
      } catch {
        // client gone
      }
    };

    try {
      // Resolve or create chat session
      let chat = chatId ? await chatService.getChat(chatId) : null;
      if (!chat) {
        const created = await chatService.createChat({
          title: initialTitle || content.trim().slice(0, 60),
          repoPath: repoPath || null,
        });
        chat = await chatService.getChat(created.id);
      }
      if (!chat) {
        send({ type: 'error', message: 'Could not create or load chat' });
        res.end();
        return;
      }
      send({ type: 'chat_created', chat_id: chat.id, title: chat.title });

      // Persist user message
      await chatService.addMessage({ sessionId: chat.id, role: 'user', content: content.trim() });

      // Build conversation history (all prior messages)
      const refreshed = await chatService.getChat(chat.id);
      const history = (refreshed?.messages || [])
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .slice(-20) // last 20 messages as context
        .map((m) => ({ role: m.role, content: m.content }))
        // exclude the just-added user message; it goes in `current`
        .slice(0, -1);
      const prompt = buildChatPrompt(history, content.trim());

      // Resolve cwd
      const cwd = chat.repoPath || config.chatWorkspace;
      if (!chat.repoPath) {
        ensureWorkspace(cwd);
      }

      send({ type: 'agent_start', agent: 'pi', cwd });

      const abort = new AbortController();
      const cleanup = () => abort.abort();
      req.on('close', cleanup);
      res.on('close', cleanup);

      let finalText = '';
      let tokensUsed = 0;
      const start = Date.now();

      await runPi({
        prompt,
        cwd,
        provider: config.llmProvider,
        model: config.llmModel,
        apiKey: config.llmApiKey,
        signal: abort.signal,
        onEvent: (event) => {
          // Forward interesting events to the UI
          if (event.type === 'message_start' || event.type === 'message_update') {
            // text deltas
            const payload: any = { type: event.type };
            if (event.message) payload.message = event.message;
            send(payload);
          } else if (event.type === 'tool_execution_start') {
            send({
              type: 'tool_start',
              tool: event.toolName || event.tool,
              input: event.toolInput,
            });
          } else if (event.type === 'tool_execution_end') {
            send({
              type: 'tool_end',
              tool: event.toolName || event.tool,
              output: event.toolOutput,
              isError: event.isError,
            });
          } else if (event.type === 'agent_end') {
            if (Array.isArray(event.messages)) {
              for (const m of event.messages) {
                if (m.role === 'assistant' && Array.isArray(m.content)) {
                  for (const c of m.content) {
                    if (c.type === 'text' && typeof c.text === 'string') {
                      finalText += c.text;
                    }
                  }
                }
              }
            }
            if ((event as any).usage?.totalTokens) {
              tokensUsed = (event as any).usage.totalTokens;
            }
          } else if (event.type === 'error') {
            send({ type: 'error', message: (event as any).message || 'pi error' });
          }
        },
      });

      const durationMs = Date.now() - start;

      // Persist assistant message
      if (finalText.trim()) {
        await chatService.addMessage({
          sessionId: chat.id,
          role: 'assistant',
          content: finalText,
          tokensUsed,
          durationMs,
        });
      }

      send({
        type: 'complete',
        chat_id: chat.id,
        response: finalText,
        tokensUsed,
        durationMs,
      });
    } catch (e: any) {
      logger.error('sendMessage stream failed', e);
      send({ type: 'error', message: e.message || 'Stream failed' });
    } finally {
      try {
        res.end();
      } catch {
        // already closed
      }
    }
  },
};
