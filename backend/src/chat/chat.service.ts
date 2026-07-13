import prisma from '../db/prisma';

export const chatService = {
  async createChat(input: { title?: string; repoPath?: string | null }) {
    return prisma.chatSession.create({
      data: {
        title: input.title || 'New chat',
        repoPath: input.repoPath || null,
      },
    });
  },

  async getChat(id: string) {
    return prisma.chatSession.findUnique({
      where: { id },
      include: { messages: { orderBy: { createdAt: 'asc' } } },
    });
  },

  async listChats(limit = 50) {
    return prisma.chatSession.findMany({
      orderBy: { updatedAt: 'desc' },
      take: limit,
      include: { _count: { select: { messages: true } } },
    });
  },

  async addMessage(input: { sessionId: string; role: string; content: string; tokensUsed?: number; durationMs?: number }) {
    const msg = await prisma.chatMessage.create({
      data: {
        sessionId: input.sessionId,
        role: input.role,
        content: input.content,
        tokensUsed: input.tokensUsed || 0,
        durationMs: input.durationMs || 0,
      },
    });
    await prisma.chatSession.update({ where: { id: input.sessionId }, data: { updatedAt: new Date() } });
    return msg;
  },

  async setTitle(id: string, title: string) {
    return prisma.chatSession.update({ where: { id }, data: { title } });
  },

  async deleteChat(id: string) {
    return prisma.chatSession.delete({ where: { id } });
  },
};
