export interface KnowledgeFormInput {
  content: string;
  source?: string;
  tags?: string[];
}

export interface KnowledgeFormProps {
  onSubmit: (input: KnowledgeFormInput) => Promise<void>;
  isLoading: boolean;
  error?: string | null;
  success?: string | null;
  onClearMessages?: () => void;
}
