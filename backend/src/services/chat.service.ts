import prisma from '../db/prisma';
import { getRedisClient, chatKeys, TTL } from './redis.service';
import logger from '../utils/logger';
import type { MessageType, ToolExecutionStatus } from '@prisma/client';

// Types
export interface Chat {
  id: string;
  title: string | null;
  summary: string | null;
  createdAt: Date;
  updatedAt: Date | null;
}

export interface Message {
  id: string;
  chatId: string;
  type: MessageType;
  role: string;
  content: any;
  toolId: string | null;
  metadata: any | null;
  createdAt: Date;
}

export interface Session {
  id: string;
  chatId: string;
  status: string;
  agentName: string | null;
  repositoryId: string | null;
  createdAt: Date;
  updatedAt: Date | null;
}

export interface ToolExecution {
  id: string;
  sessionId: string;
  toolName: string;
  inputArgs: any;
  output: string | null;
  status: ToolExecutionStatus;
  createdAt: Date;
}

/**
 * Unified chat storage with Redis hot cache + PostgreSQL persistence.
 *
 * WRITE PATH: Always writes to Redis first.
 * READ PATH: Redis first, fallback to PostgreSQL + hydrate Redis.
 */
class ChatService {
  private redis = getRedisClient();

  // ═══════════════════════════════════════════════════════════════
  // CHAT OPERATIONS
  // ═══════════════════════════════════════════════════════════════

  async createChat(title?: string): Promise<Chat> {
    // Create in PostgreSQL first (source of truth for IDs)
    const chat = await prisma.chat.create({
      data: {
        title: title || null,
      },
    });

    // Cache in Redis
    await this.cacheChat(chat);
    await this.redis.sadd(chatKeys.activeChats(), chat.id);

    logger.info(`Created chat ${chat.id}`);
    return chat;
  }

  async getChat(chatId: string): Promise<Chat | null> {
    // Try Redis first
    const cached = await this.getCachedChat(chatId);
    if (cached) {
      await this.extendChatTTL(chatId);
      return cached;
    }

    // Fallback to PostgreSQL
    const chat = await prisma.chat.findUnique({
      where: { id: chatId },
    });

    if (chat) {
      // Hydrate Redis
      await this.cacheChat(chat);
      await this.hydrateMessages(chatId);
    }

    return chat;
  }

  async listChats(limit: number = 50, offset: number = 0): Promise<Chat[]> {
    return prisma.chat.findMany({
      orderBy: { updatedAt: 'desc' },
      take: limit,
      skip: offset,
    });
  }

  async updateChat(chatId: string, updates: { title?: string; summary?: string }): Promise<Chat> {
    const chat = await prisma.chat.update({
      where: { id: chatId },
      data: {
        ...updates,
        updatedAt: new Date(),
      },
    });

    await this.cacheChat(chat);
    return chat;
  }

  // ═══════════════════════════════════════════════════════════════
  // MESSAGE OPERATIONS
  // ═══════════════════════════════════════════════════════════════

  async addMessage(
    chatId: string,
    role: string,
    content: any,
    metadata?: any
  ): Promise<Message> {
    const type = this.roleToMessageType(role);

    // Create in PostgreSQL
    const message = await prisma.message.create({
      data: {
        chatId,
        type,
        role,
        content,
        metadata: metadata || null,
      },
    });

    // Add to Redis list
    await this.cacheMessage(chatId, message);
    await this.extendChatTTL(chatId);

    // Update chat updatedAt
    await prisma.chat.update({
      where: { id: chatId },
      data: { updatedAt: new Date() },
    });

    return message;
  }

  async getMessages(chatId: string, limit: number = 50, offset: number = 0): Promise<Message[]> {
    // For recent messages (offset=0), try Redis first
    if (offset === 0) {
      const redisMessages = await this.getCachedMessages(chatId, limit);
      if (redisMessages.length > 0) {
        const messageCount = await this.redis.llen(chatKeys.chatMessages(chatId));
        // If we have enough in Redis or we have all messages
        if (redisMessages.length >= limit || messageCount < 100) {
          await this.extendChatTTL(chatId);
          return redisMessages;
        }
      }
    }

    // Fallback to PostgreSQL
    const messages = await prisma.message.findMany({
      where: { chatId },
      orderBy: { createdAt: 'desc' },
      take: limit,
      skip: offset,
    });

    // Return in chronological order
    const sorted = messages.reverse();

    // Hydrate Redis if fetching recent messages
    if (offset === 0) {
      const exists = await this.redis.exists(chatKeys.chat(chatId));
      if (!exists) {
        await this.hydrateMessages(chatId);
      }
    }

    return sorted;
  }

  async getMessagesForContext(chatId: string, maxMessages: number = 20): Promise<any[]> {
    const messages = await this.getMessages(chatId, maxMessages);
    return messages.map(m => ({
      role: m.role,
      content: m.content?.text || m.content,
    }));
  }

  // ═══════════════════════════════════════════════════════════════
  // SESSION OPERATIONS
  // ═══════════════════════════════════════════════════════════════

  async createSession(
    chatId: string,
    agentName: string,
    repositoryId?: string
  ): Promise<Session> {
    // Create in PostgreSQL
    const session = await prisma.session.create({
      data: {
        status: 'pending',
        agnetName: agentName, // Note: typo in schema
        repositoryId: repositoryId || null,
      },
    });

    // Create chat-session link
    await prisma.chatSession.create({
      data: {
        chatId,
        sessionId: session.id,
      },
    });

    // Map to Session interface (handling schema typo)
    const sessionData: Session = {
      id: session.id,
      chatId,
      status: session.status,
      agentName: (session as any).agnetName || agentName,
      repositoryId: session.repositoryId,
      createdAt: session.createdAt,
      updatedAt: session.updatedAt,
    };

    // Cache in Redis
    await this.cacheSession(sessionData);
    await this.redis.sadd(chatKeys.pendingSessions(), session.id);

    return sessionData;
  }

  async updateSessionStatus(sessionId: string, status: string): Promise<void> {
    // Update PostgreSQL
    await prisma.session.update({
      where: { id: sessionId },
      data: { status, updatedAt: new Date() },
    });

    // Update Redis
    await this.redis.hset(chatKeys.session(sessionId), { status });
    await this.redis.sadd(chatKeys.pendingSessions(), sessionId);
  }

  async getSession(sessionId: string): Promise<Session | null> {
    // Try Redis first
    const cached = await this.getCachedSession(sessionId);
    if (cached) return cached;

    // Fallback to PostgreSQL
    const chatSession = await prisma.chatSession.findUnique({
      where: { sessionId },
      include: { session: true },
    });

    if (!chatSession) return null;

    const session: Session = {
      id: chatSession.session.id,
      chatId: chatSession.chatId,
      status: chatSession.session.status,
      agentName: (chatSession.session as any).agnetName || null,
      repositoryId: chatSession.session.repositoryId,
      createdAt: chatSession.session.createdAt,
      updatedAt: chatSession.session.updatedAt,
    };

    await this.cacheSession(session);
    return session;
  }

  // ═══════════════════════════════════════════════════════════════
  // TOOL EXECUTION OPERATIONS
  // ═══════════════════════════════════════════════════════════════

  async recordToolExecution(
    sessionId: string,
    toolName: string,
    inputArgs: any
  ): Promise<ToolExecution> {
    const tool = await prisma.toolExecution.create({
      data: {
        sessionId,
        toolName,
        inputArgs,
        status: 'RUNNING',
      },
    });

    await this.cacheTool(tool);
    await this.redis.sadd(chatKeys.pendingSessions(), sessionId);

    return tool;
  }

  async completeToolExecution(
    toolId: string,
    output: string,
    status: ToolExecutionStatus = 'COMPLETED'
  ): Promise<void> {
    const tool = await prisma.toolExecution.update({
      where: { id: toolId },
      data: { output, status },
    });

    await this.cacheTool(tool);
    await this.redis.sadd(chatKeys.pendingSessions(), tool.sessionId);
  }

  // ═══════════════════════════════════════════════════════════════
  // SYNC OPERATIONS
  // ═══════════════════════════════════════════════════════════════

  async syncToPostgres(): Promise<void> {
    const pendingSessionIds = await this.redis.smembers(chatKeys.pendingSessions());

    for (const sessionId of pendingSessionIds) {
      await this.syncSession(sessionId);
    }

    logger.debug(`Synced ${pendingSessionIds.length} sessions`);
  }

  async syncSession(sessionId: string): Promise<void> {
    // Session is already in PostgreSQL (we write there first)
    // This is mainly for any additional Redis-only data
    await this.redis.srem(chatKeys.pendingSessions(), sessionId);
  }

  // ═══════════════════════════════════════════════════════════════
  // TITLE GENERATION
  // ═══════════════════════════════════════════════════════════════

  async generateChatTitle(userMessage: string, assistantResponse: string): Promise<string | null> {
    try {
      // Import here to avoid circular dependency
      const { aiServiceClient } = await import('./aiservice.client.js');
      const title = await aiServiceClient.generateChatTitle(userMessage, assistantResponse);
      logger.info(`Generated chat title: "${title}"`);
      return title;
    } catch (error) {
      logger.error('Failed to generate chat title:', error);
      return null;
    }
  }

  // ═══════════════════════════════════════════════════════════════
  // REDIS CACHE HELPERS
  // ═══════════════════════════════════════════════════════════════

  private async cacheChat(chat: any): Promise<void> {
    const key = chatKeys.chat(chat.id);
    await this.redis.hset(key, {
      id: chat.id,
      title: chat.title || '',
      summary: chat.summary || '',
      createdAt: chat.createdAt.toISOString(),
      updatedAt: chat.updatedAt?.toISOString() || '',
    });
    await this.redis.expire(key, TTL.CHAT);
  }

  private async getCachedChat(chatId: string): Promise<Chat | null> {
    const key = chatKeys.chat(chatId);
    const data = await this.redis.hgetall(key);

    if (!data || Object.keys(data).length === 0) return null;
    if (!data.id || !data.createdAt) return null;

    return {
      id: data.id,
      title: data.title || null,
      summary: data.summary || null,
      createdAt: new Date(data.createdAt),
      updatedAt: data.updatedAt ? new Date(data.updatedAt) : null,
    };
  }

  private async extendChatTTL(chatId: string): Promise<void> {
    await this.redis.expire(chatKeys.chat(chatId), TTL.CHAT);
    await this.redis.expire(chatKeys.chatMessages(chatId), TTL.CHAT);
    await this.redis.sadd(chatKeys.activeChats(), chatId);
  }

  private async cacheMessage(chatId: string, message: Message): Promise<void> {
    const key = chatKeys.chatMessages(chatId);
    const data = JSON.stringify({
      id: message.id,
      chatId: message.chatId,
      type: message.type,
      role: message.role,
      content: message.content,
      toolId: message.toolId,
      metadata: message.metadata,
      createdAt: message.createdAt.toISOString(),
    });

    await this.redis.rpush(key, data);
    await this.redis.ltrim(key, -100, -1); // Keep last 100
    await this.redis.expire(key, TTL.CHAT);
  }

  private async getCachedMessages(chatId: string, limit: number): Promise<Message[]> {
    const key = chatKeys.chatMessages(chatId);
    const data = await this.redis.lrange(key, -limit, -1);

    return data
      .map((item) => {
        try {
          const parsed = JSON.parse(item);
          return {
            ...parsed,
            createdAt: new Date(parsed.createdAt),
          };
        } catch {
          return null;
        }
      })
      .filter(Boolean) as Message[];
  }

  private async hydrateMessages(chatId: string): Promise<void> {
    const messages = await prisma.message.findMany({
      where: { chatId },
      orderBy: { createdAt: 'asc' },
      take: 100,
    });

    const key = chatKeys.chatMessages(chatId);
    await this.redis.del(key);

    for (const message of messages) {
      await this.cacheMessage(chatId, message);
    }
  }

  private async cacheSession(session: Session): Promise<void> {
    const key = chatKeys.session(session.id);
    await this.redis.hset(key, {
      id: session.id,
      chatId: session.chatId,
      status: session.status,
      agentName: session.agentName || '',
      repositoryId: session.repositoryId || '',
      createdAt: session.createdAt.toISOString(),
      updatedAt: session.updatedAt?.toISOString() || '',
    });
    await this.redis.expire(key, TTL.SESSION);
    await this.redis.sadd(`chat:${session.chatId}:sessions`, session.id);
  }

  private async getCachedSession(sessionId: string): Promise<Session | null> {
    const key = chatKeys.session(sessionId);
    const data = await this.redis.hgetall(key);

    if (!data || Object.keys(data).length === 0) return null;
    if (!data.id || !data.chatId || !data.status || !data.createdAt) return null;

    return {
      id: data.id,
      chatId: data.chatId,
      status: data.status,
      agentName: data.agentName || null,
      repositoryId: data.repositoryId || null,
      createdAt: new Date(data.createdAt),
      updatedAt: data.updatedAt ? new Date(data.updatedAt) : null,
    };
  }

  private async cacheTool(tool: ToolExecution): Promise<void> {
    const key = chatKeys.tool(tool.id);
    await this.redis.hset(key, {
      id: tool.id,
      sessionId: tool.sessionId,
      toolName: tool.toolName,
      inputArgs: JSON.stringify(tool.inputArgs),
      output: tool.output || '',
      status: tool.status,
      createdAt: tool.createdAt.toISOString(),
    });
    await this.redis.expire(key, TTL.SESSION);
    await this.redis.sadd(chatKeys.sessionTools(tool.sessionId), tool.id);
  }

  private roleToMessageType(role: string): MessageType {
    switch (role) {
      case 'user':
        return 'USER';
      case 'assistant':
        return 'ASSISTANT';
      case 'system':
        return 'SYSTEM';
      case 'tool':
        return 'TOOL';
      default:
        return 'USER';
    }
  }
}

export const chatService = new ChatService();
export default chatService;
