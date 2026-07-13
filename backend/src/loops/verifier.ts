import logger from '../utils/logger';

export interface ParsedVerdict {
  verdict: 'pass' | 'fail';
  reasoning?: string;
}

export interface ParsedImprovement {
  mistakes: string;
  improvements: string;
}

/**
 * Extract a JSON verdict block from the validation agent's output.
 * Tolerant of markdown ```json fences and trailing prose.
 */
export function parseVerdict(text: string): ParsedVerdict {
  if (!text) {
    return { verdict: 'fail', reasoning: 'No verdict returned by validation agent.' };
  }

  const fenced = text.match(/```json\s*([\s\S]*?)```/i);
  if (fenced && fenced[1]) {
    const parsed = tryParse(fenced[1]);
    if (parsed) return normalizeVerdict(parsed);
  }

  const anyFenced = text.match(/```[\w]*\s*([\s\S]*?)```/i);
  if (anyFenced && anyFenced[1]) {
    const parsed = tryParse(anyFenced[1]);
    if (parsed) return normalizeVerdict(parsed);
  }

  const braceStart = text.indexOf('{');
  if (braceStart >= 0) {
    const parsed = tryParse(text.slice(braceStart));
    if (parsed) return normalizeVerdict(parsed);
  }

  logger.warn('[verifier] could not parse verdict from validation output', { textPreview: text.slice(0, 500) });
  return {
    verdict: 'fail',
    reasoning: 'Validation agent did not return a parseable JSON verdict. Raw output: ' + text.slice(0, 2000),
  };
}

/**
 * Extract mistakes and improvements from the improvement agent's output.
 */
export function parseImprovement(text: string): ParsedImprovement {
  if (!text) {
    return { mistakes: '', improvements: 'No improvement guidance returned.' };
  }

  const fenced = text.match(/```json\s*([\s\S]*?)```/i);
  if (fenced && fenced[1]) {
    const parsed = tryParse(fenced[1]);
    if (parsed) return normalizeImprovement(parsed);
  }

  const anyFenced = text.match(/```[\w]*\s*([\s\S]*?)```/i);
  if (anyFenced && anyFenced[1]) {
    const parsed = tryParse(anyFenced[1]);
    if (parsed) return normalizeImprovement(parsed);
  }

  const braceStart = text.indexOf('{');
  if (braceStart >= 0) {
    const parsed = tryParse(text.slice(braceStart));
    if (parsed) return normalizeImprovement(parsed);
  }

  logger.warn('[verifier] could not parse improvement JSON; using raw text', { textPreview: text.slice(0, 500) });
  return {
    mistakes: '',
    improvements: text.slice(0, 4000),
  };
}

function tryParse(s: string): any | null {
  try {
    return JSON.parse(s);
  } catch {
    const start = s.indexOf('{');
    if (start < 0) return null;
    let depth = 0;
    let end = -1;
    for (let i = start; i < s.length; i++) {
      if (s[i] === '{') depth++;
      else if (s[i] === '}') {
        depth--;
        if (depth === 0) { end = i; break; }
      }
    }
    if (end < 0) return null;
    try {
      return JSON.parse(s.slice(start, end + 1));
    } catch {
      return null;
    }
  }
}

function normalizeVerdict(obj: any): ParsedVerdict {
  const verdict: 'pass' | 'fail' = obj.verdict === 'pass' ? 'pass' : 'fail';
  return {
    verdict,
    reasoning: typeof obj.reasoning === 'string' ? obj.reasoning : '',
  };
}

function normalizeImprovement(obj: any): ParsedImprovement {
  return {
    mistakes: typeof obj.mistakes === 'string' ? obj.mistakes : '',
    improvements: typeof obj.improvements === 'string' ? obj.improvements : '',
  };
}
