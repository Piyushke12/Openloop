import type { KnowledgeFormInput } from './KnowledgeForm.types';

export function validateInput(input: KnowledgeFormInput): string | null {
  if (!input.content.trim()) {
    return 'Content is required';
  }

  if (input.content.trim().length < 10) {
    return 'Content must be at least 10 characters';
  }

  if (input.content.length > 100000) {
    return 'Content must be less than 100,000 characters';
  }

  return null;
}

export function formatCharCount(count: number): string {
  if (count < 1000) return `${count} characters`;
  if (count < 1000000) return `${(count / 1000).toFixed(1)}K characters`;
  return `${(count / 1000000).toFixed(1)}M characters`;
}
