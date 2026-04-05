import type { ChatMessage } from '@/types';
import type { ToolStatus } from '@/hooks/use-chat-stream';

export interface ChatContainerProps {
  messages: ChatMessage[];
  isLoading: boolean;
  onSend: (message: string) => void;
  onClear?: () => void;
  currentTool?: ToolStatus | null;
  toolHistory?: ToolStatus[];
  chatId?: string;
}
