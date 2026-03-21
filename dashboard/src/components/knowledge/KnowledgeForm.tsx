import { useState, useCallback } from 'react';
import type { KnowledgeFormProps, KnowledgeFormInput } from './KnowledgeForm.types';
import { validateInput, formatCharCount } from './KnowledgeForm.utils';

export default function KnowledgeForm({
  onSubmit,
  isLoading,
  error,
  success,
  onClearMessages,
}: KnowledgeFormProps) {
  const [content, setContent] = useState('');
  const [source, setSource] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);

  const handleSubmit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      onClearMessages?.();
      setValidationError(null);

      const input: KnowledgeFormInput = {
        content: content.trim(),
        source: source.trim() || undefined,
      };

      const validation = validateInput(input);
      if (validation) {
        setValidationError(validation);
        return;
      }

      await onSubmit(input);
      setContent('');
      setSource('');
    },
    [content, source, onSubmit, onClearMessages]
  );

  const displayError = validationError || error;

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {/* Source input */}
      <div className="space-y-2">
        <label
          htmlFor="source"
          className="block text-sm font-semibold text-slate-700"
        >
          Source <span className="text-slate-400 font-normal">(optional)</span>
        </label>
        <input
          type="text"
          id="source"
          value={source}
          onChange={(e) => setSource(e.target.value)}
          placeholder="e.g., documentation.txt, meeting-notes.pdf"
          className="
            w-full px-4 py-2.5
            bg-white
            border border-slate-300
            rounded-lg
            text-sm text-slate-900
            placeholder:text-slate-400
            focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500
            outline-none
            transition-all
            disabled:bg-slate-50 disabled:text-slate-400
          "
          disabled={isLoading}
        />
      </div>

      {/* Content textarea */}
      <div className="space-y-2">
        <label
          htmlFor="content"
          className="block text-sm font-semibold text-slate-700"
        >
          Content <span className="text-red-500">*</span>
        </label>
        <textarea
          id="content"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Paste or type your knowledge content here..."
          rows={10}
          className="
            w-full px-4 py-3
            bg-white
            border border-slate-300
            rounded-lg
            text-sm text-slate-900
            placeholder:text-slate-400
            focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500
            outline-none
            transition-all
            resize-none
            disabled:bg-slate-50 disabled:text-slate-400
          "
          disabled={isLoading}
        />
        <div className="flex items-center justify-between">
          <span className="text-xs text-slate-400">
            {formatCharCount(content.length)}
          </span>
          <span className="text-xs text-slate-400">Minimum 10 characters</span>
        </div>
      </div>

      {/* Error message */}
      {displayError && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
          <p className="text-sm text-red-600 flex items-center gap-2">
            <span>⚠️</span>
            {displayError}
          </p>
        </div>
      )}

      {/* Success message */}
      {success && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg">
          <p className="text-sm text-emerald-600 flex items-center gap-2">
            <span>✅</span>
            {success}
          </p>
        </div>
      )}

      {/* Submit button */}
      <button
        type="submit"
        disabled={isLoading || !content.trim()}
        className="
          w-full py-3 px-4
          bg-indigo-600 hover:bg-indigo-700
          text-white font-semibold
          rounded-lg
          focus:ring-4 focus:ring-indigo-500/20
          disabled:opacity-50 disabled:cursor-not-allowed
          transition-all
          flex items-center justify-center gap-2
        "
      >
        {isLoading ? (
          <>
            <svg
              className="animate-spin h-4 w-4"
              viewBox="0 0 24 24"
              fill="none"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
            <span>Adding to Knowledge Base...</span>
          </>
        ) : (
          <span>Add to Knowledge Base</span>
        )}
      </button>
    </form>
  );
}
