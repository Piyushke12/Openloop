import { useMemo } from 'react';
import { marked } from 'marked';

interface MarkdownEditorProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  minHeight?: number;
}

export function MarkdownEditor({ value, onChange, placeholder, minHeight = 400 }: MarkdownEditorProps) {
  const html = useMemo(() => {
    try {
      return marked.parse(value || '', { async: false }) as string;
    } catch {
      return '';
    }
  }, [value]);

  return (
    <div className="loop-md-editor" style={{ minHeight }}>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder || 'Write your plan in markdown...'}
        spellCheck={false}
      />
      <div
        className="loop-md-preview"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    </div>
  );
}
