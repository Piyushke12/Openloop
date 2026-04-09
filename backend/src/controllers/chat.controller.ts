import { Request, Response } from 'express';
import { chatService } from '../services/chat.service';
import { aiServiceClient } from '../services/aiservice.client';
import prisma from '../db/prisma';
import logger from '../utils/logger';
import config from '../utils/config';

export const chatController = {
  /**
   * Create a new chat
   */
  async createChat(req: Request, res: Response) {
    try {
      const { title } = req.body;
      const chat = await chatService.createChat(title);
      res.status(201).json({ success: true, data: chat });
    } catch (error) {
      logger.error('Failed to create chat:', error);
      res.status(500).json({ success: false, error: 'Failed to create chat' });
    }
  },

  /**
   * List all chats
   */
  async listChats(req: Request, res: Response) {
    try {
      const limit = parseInt(req.query.limit as string) || 50;
      const offset = parseInt(req.query.offset as string) || 0;
      const chats = await chatService.listChats(limit, offset);
      res.json({ success: true, data: { chats } });
    } catch (error) {
      logger.error('Failed to list chats:', error);
      res.status(500).json({ success: false, error: 'Failed to list chats' });
    }
  },

  /**
   * Get a single chat by ID
   */
  async getChat(req: Request, res: Response): Promise<Response> {
    try {
      const chatId = req.params.chatId as string;
      const chat = await chatService.getChat(chatId);

      if (!chat) {
        return res.status(404).json({ success: false, error: 'Chat not found' });
      }

      return res.json({ success: true, data: chat });
    } catch (error) {
      logger.error('Failed to get chat:', error);
      return res.status(500).json({ success: false, error: 'Failed to get chat' });
    }
  },

  /**
   * Get messages for a chat
   */
  async getMessages(req: Request, res: Response): Promise<Response> {
    try {
      const chatId = req.params.chatId as string;
      const limit = parseInt(req.query.limit as string) || 50;
      const offset = parseInt(req.query.offset as string) || 0;

      const chat = await chatService.getChat(chatId);
      if (!chat) {
        return res.status(404).json({ success: false, error: 'Chat not found' });
      }

      const messages = await chatService.getMessages(chatId, limit, offset);
      return res.json({ success: true, data: { chatId, messages, limit, offset } });
    } catch (error) {
      logger.error('Failed to get messages:', error);
      return res.status(500).json({ success: false, error: 'Failed to get messages' });
    }
  },

  /**
   * Send a message in a chat
   */
  async sendMessage(req: Request, res: Response): Promise<Response> {
    try {
      const chatId = req.params.chatId as string;
      const { content, role = 'user', metadata } = req.body;

      const chat = await chatService.getChat(chatId);
      if (!chat) {
        return res.status(404).json({ success: false, error: 'Chat not found' });
      }

      const message = await chatService.addMessage(chatId, role, content, metadata);

      // Generate AI title for new chats when assistant responds
      let generatedTitle: string | null = null;
      if (role === 'assistant') {
        // Check message count
        const messages = await chatService.getMessages(chatId, 10, 0);
        if (messages.length <= 2) {
          const firstUserMessage = messages.find((m: any) => m.role === 'user');
          const userContent = typeof firstUserMessage?.content === 'string'
            ? firstUserMessage.content
            : firstUserMessage?.content?.text || '';
          const assistantContent = typeof content === 'string' ? content : content?.text || '';

          if (userContent && assistantContent) {
            generatedTitle = await chatService.generateChatTitle(userContent, assistantContent);
            if (generatedTitle) {
              await chatService.updateChat(chatId, { title: generatedTitle });
              logger.info(`Updated chat ${chatId} title to: "${generatedTitle}"`);
            }
          }
        }
      }

      return res.status(201).json({
        success: true,
        data: {
          ...message,
          generated_title: generatedTitle,
        },
      });
    } catch (error) {
      logger.error('Failed to send message:', error);
      return res.status(500).json({ success: false, error: 'Failed to send message' });
    }
  },

  /**
   * Chat with AI (creates or continues a chat)
   */
  async chat(req: Request, res: Response): Promise<Response> {
    try {
      const {
        chatId,
        initialTitle,
        messages,
        repositoryId,
        repoName,
        repoUrl,
        repoDescription,
        temperature,
      } = req.body;

      // Get or create chat
      let chat;
      if (chatId) {
        chat = await chatService.getChat(chatId);
        if (!chat) {
          return res.status(404).json({ success: false, error: 'Chat not found' });
        }
      } else {
        const title = initialTitle || messages?.[0]?.content?.slice(0, 50) + '...';
        chat = await chatService.createChat(title);
      }

      // Get the last user message
      const lastUserMessage = [...(messages || [])].reverse().find((m: any) => m.role === 'user');
      if (!lastUserMessage) {
        return res.status(400).json({ success: false, error: 'No user message found' });
      }

      // Get context from previous messages
      const contextMessages = await chatService.getMessagesForContext(chat.id, 20);

      // Save user message
      await chatService.addMessage(chat.id, 'user', lastUserMessage.content);

      // Create session
      const session = await chatService.createSession(
        chat.id,
        repositoryId ? 'repo' : 'general',
        repositoryId
      );

      // Call AI service
      const aiResponse = await aiServiceClient.agenticChat({
        messages: [...contextMessages, ...(messages || [])],
        repository_id: repositoryId,
        repo_name: repoName,
        repo_url: repoUrl,
        repo_description: repoDescription,
        temperature: temperature || 0.7,
      });

      // Save assistant response
      const assistantMessage = await chatService.addMessage(
        chat.id,
        'assistant',
        { type: 'text', text: aiResponse.response },
        {
          tool_calls: aiResponse.tool_calls,
          sources: aiResponse.sources,
          session_id: session.id,
        }
      );

      // Update session status
      await chatService.updateSessionStatus(session.id, 'completed');

      // Generate AI title for new chats (if no initial title provided)
      let generatedTitle = null;
      if (!initialTitle && (!chat.title || chat.title.includes('...'))) {
        try {
          generatedTitle = await chatService.generateChatTitle(
            lastUserMessage.content,
            aiResponse.response
          );
          if (generatedTitle) {
            await chatService.updateChat(chat.id, { title: generatedTitle });
          }
        } catch (titleError) {
          logger.warn('Failed to generate chat title:', titleError);
          // Non-critical error, continue without title
        }
      }

      return res.json({
        success: true,
        data: {
          chat_id: chat.id,
          message_id: assistantMessage.id,
          session_id: session.id,
          response: aiResponse.response,
          tool_calls: aiResponse.tool_calls,
          sources: aiResponse.sources,
          generated_title: generatedTitle,
        }
      });
    } catch (error) {
      logger.error('Chat failed:', error);
      return res.status(500).json({ success: false, error: 'Chat failed' });
    }
  },

  /**
   * Update chat (title, summary)
   */
  async updateChat(req: Request, res: Response): Promise<Response> {
    try {
      const chatId = req.params.chatId as string;
      const { title, summary } = req.body;

      const chat = await chatService.updateChat(chatId, { title, summary });
      return res.json({ success: true, data: chat });
    } catch (error) {
      logger.error('Failed to update chat:', error);
      return res.status(500).json({ success: false, error: 'Failed to update chat' });
    }
  },

  /**
   * Delete a chat
   */
  async deleteChat(req: Request, res: Response): Promise<Response> {
    try {
      const chatId = req.params.chatId as string;

      // Delete from PostgreSQL (cascades to messages, sessions)
      await prisma.chat.delete({
        where: { id: chatId },
      });

      return res.json({ success: true, data: { status: 'deleted' } });
    } catch (error) {
      logger.error('Failed to delete chat:', error);
      return res.status(500).json({ success: false, error: 'Failed to delete chat' });
    }
  },

  /**
   * Chat with AI with streaming events (backend handles persistence)
   * Stream events are forwarded to frontend for UI display only
   * Messages are persisted by backend regardless of frontend connection
   */
  async chatStream(req: Request, res: Response): Promise<void> {
    logger.info('[ChatStream] Received request');

    const {
      chatId,
      initialTitle,
      messages,
      repositoryId,
      repoName,
      repoUrl,
      repoDescription,
      temperature,
    } = req.body;

    logger.info(`[ChatStream] chatId: ${chatId}, messages count: ${messages?.length}`);

    let chat: any;
    let session: any;
    let contextMessages: any[] = [];

    try {
      // Get or create chat
      if (chatId) {
        chat = await chatService.getChat(chatId);
        if (!chat) {
          res.status(404).json({ success: false, error: 'Chat not found' });
          return;
        }
      } else {
        const title = initialTitle || messages?.[0]?.content?.slice(0, 50) + '...';
        chat = await chatService.createChat(title);
      }

      // Get the last user message
      const lastUserMessage = [...(messages || [])].reverse().find((m: any) => m.role === 'user');
      if (!lastUserMessage) {
        res.status(400).json({ success: false, error: 'No user message found' });
        return;
      }

      // Get context from previous messages
      contextMessages = await chatService.getMessagesForContext(chat.id, 20);

      // Save user message to DB FIRST (before streaming)
      await chatService.addMessage(chat.id, 'user', lastUserMessage.content);

      // Create session
      session = await chatService.createSession(
        chat.id,
        repositoryId ? 'repo' : 'general',
        repositoryId
      );

      // Set up SSE headers
      res.setHeader('Content-Type', 'text/event-stream');
      res.setHeader('Cache-Control', 'no-cache');
      res.setHeader('Connection', 'keep-alive');
      res.setHeader('X-Accel-Buffering', 'no');

      // Send initial event with chat info
      res.write(`data: ${JSON.stringify({ type: 'chat_created', chat_id: chat.id })}\n\n`);
    } catch (error) {
      logger.error('Chat stream setup failed:', error);
      res.status(500).json({ success: false, error: 'Failed to setup chat stream' });
      return;
    }

    // Stream from AI service - this continues even if frontend disconnects
    let finalResponse = '';
    let toolCalls: any[] = [];
    let sources: any[] = [];
    let streamError: Error | null = null;

    try {
      const aiResponse = await fetch(`${config.aiServiceUrl}/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [...contextMessages, ...(messages || [])],
          repository_id: repositoryId,
          repo_name: repoName,
          repo_url: repoUrl,
          repo_description: repoDescription,
          temperature: temperature || 0.7,
        }),
      });

      if (!aiResponse.ok) {
        throw new Error(`AI service failed: ${aiResponse.statusText}`);
      }

      const reader = aiResponse.body?.getReader();
      if (!reader) {
        throw new Error('No response body from AI service');
      }

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6).trim();
            if (!data) continue;

            try {
              const event = JSON.parse(data);

              // Forward event to frontend (best effort - may fail if disconnected)
              try {
                res.write(`data: ${JSON.stringify(event)}\n\n`);
              } catch (e) {
                // Frontend disconnected, continue processing
              }

              // Track final response
              if (event.type === 'complete') {
                finalResponse = event.data?.response || '';
                if (event.data?.tool_calls) toolCalls = event.data.tool_calls;
                if (event.data?.sources) sources = event.data.sources;
              }
            } catch (e) {
              // Skip invalid JSON
            }
          }
        }
      }
    } catch (error) {
      streamError = error as Error;
      logger.error('AI stream failed:', error);
      try {
        res.write(`data: ${JSON.stringify({ type: 'error', message: 'Stream failed' })}\n\n`);
      } catch (e) {
        // Frontend disconnected
      }
    }

    // ALWAYS save assistant message to DB (even if frontend disconnected)
    try {
      if (finalResponse && session) {
        await chatService.addMessage(
          chat!.id,
          'assistant',
          { type: 'text', text: finalResponse },
          {
            tool_calls: toolCalls,
            sources,
            session_id: session.id,
          }
        );

        // Update session status
        await chatService.updateSessionStatus(session.id, 'completed');

        // Generate AI title for new chats
        let generatedTitle = null;
        if (!initialTitle && (!chat!.title || chat!.title.includes('...'))) {
          try {
            generatedTitle = await chatService.generateChatTitle(
              lastUserMessage!.content,
              finalResponse
            );
            if (generatedTitle) {
              await chatService.updateChat(chat!.id, { title: generatedTitle });
              try {
                res.write(`data: ${JSON.stringify({ type: 'title_generated', title: generatedTitle })}\n\n`);
              } catch (e) {
                // Frontend disconnected
              }
            }
          } catch (titleError) {
            logger.warn('Failed to generate chat title:', titleError);
          }
        }

        // Send final done event
        try {
          res.write(`data: ${JSON.stringify({
            type: 'done',
            data: {
              chat_id: chat!.id,
              session_id: session.id,
              response: finalResponse,
              generated_title: generatedTitle,
            },
          })}\n\n`);
        } catch (e) {
          // Frontend disconnected
        }

        logger.info(`Saved assistant response for chat ${chat!.id}`);
      } else if (streamError) {
        // Save error message as assistant response
        await chatService.addMessage(
          chat!.id,
          'assistant',
          { type: 'text', text: 'Sorry, I encountered an error. Please try again.' },
          {
            session_id: session!.id,
            error: streamError.message,
          }
        );
        await chatService.updateSessionStatus(session!.id, 'failed');
      }
    } catch (saveError) {
      logger.error('Failed to save assistant message:', saveError);
    }

    // End the response
    try {
      res.end();
    } catch (e) {
      // Already ended or disconnected
    }
  },
};

export default chatController;
