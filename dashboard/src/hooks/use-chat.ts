import { useState, useCallback } from 'react';
import { ragService } from '@/services';
import type { ChatMessage, ChatMessageAPI } from '@/types';

interface UseChatState {
  messages: ChatMessage[];
  isLoading: boolean;
  error: string | null;
}

interface UseChatReturn extends UseChatState {
  sendMessage: (content: string) => Promise<void>;
  clearMessages: () => void;
}

// Generate unique ID
function generateId(): string {
  return `${Date.now()}-${Math.random().toString(36).substring(2, 9)}`;
}

export function useChat(): UseChatReturn {
  const [state, setState] = useState<UseChatState>({
    messages: [],
    isLoading: false,
    error: null,
  });

  const sendMessage = useCallback(async (content: string) => {
    if (!content.trim()) return;

    // Add user message
    const userMessage: ChatMessage = {
      id: generateId(),
      role: 'user',
      content: content.trim(),
      timestamp: new Date(),
    };

    // Get current messages to send as history (before adding new user message)
    const currentMessages = state.messages;

    setState((prev) => ({
      ...prev,
      messages: [...prev.messages, userMessage],
      isLoading: true,
      error: null,
    }));

    try {
      // Build message history for context (excluding current message being sent)
      const messageHistory: ChatMessageAPI[] = currentMessages.map((msg) => ({
        role: msg.role,
        content: msg.content,
      }));

      // Call RAG chat endpoint with conversation history
      const response = await ragService.chat({
        query: content,
        topK: 5,
        messages: messageHistory,
      });

      // Create assistant message with LLM response
      const assistantMessage: ChatMessage = {
        id: generateId(),
        role: 'assistant',
        content: response.message,
        timestamp: new Date(),
        sources: response.sources,
      };

      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, assistantMessage],
        isLoading: false,
      }));
    } catch (error) {
      const errorMessage: ChatMessage = {
        id: generateId(),
        role: 'assistant',
        content: 'Sorry, I encountered an error while processing your question. Please try again.',
        timestamp: new Date(),
      };

      setState((prev) => ({
        ...prev,
        messages: [...prev.messages, errorMessage],
        isLoading: false,
        error: error instanceof Error ? error.message : 'Chat failed',
      }));
    }
  }, [state.messages]);

  const clearMessages = useCallback(() => {
    setState({ messages: [], isLoading: false, error: null });
  }, []);

  return {
    ...state,
    sendMessage,
    clearMessages,
  };
}
