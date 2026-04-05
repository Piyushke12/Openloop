import { Request, Response } from 'express';
import { chatService } from '../services/chat.service';
import { aiServiceClient } from '../services/aiservice.client';
import prisma from '../db/prisma';
import logger from '../utils/logger';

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
};

export default chatController;
