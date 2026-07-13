export interface BuildTargetInput {
  label: string;
  path: string;
  command: string;
}

export interface BuildResult {
  label: string;
  command: string;
  path: string;
  exitCode: number;
  output: string;
  passed: boolean;
}

export interface PreviousIteration {
  n: number;
  mistakes: string | null;
  improvements: string | null;
  diff: string | null;
}

/**
 * System + task prompt for the plan/coding step.
 *
 * Claude is asked to read plan.md from the repo root and continue implementing
 * the plan, incorporating all feedback from previous failed attempts.
 */
export function planPrompt(opts: {
  planMd: string;
  repoPath: string;
  previousIterations?: PreviousIteration[];
}): string {
  const previous = opts.previousIterations ?? [];
  const failed = previous.filter((p) => p.mistakes || p.improvements);

  const feedbackBlock = failed.length > 0
    ? `
## Feedback from previous failed iteration(s) — READ THIS FIRST

This is a continuous improvement loop. The previous attempt(s) did not pass validation. You MUST address every item below before making new edits.

${failed
  .map(
    (p) => `### Iteration #${p.n}

Mistakes to avoid:
${p.mistakes || '(none recorded)'}

Improvements to apply:
${p.improvements || '(none recorded)'}

Diff from that attempt:
\`\`\`diff
${(p.diff || '').slice(0, 3000)}
\`\`\``
  )
  .join('\n\n')}

Do NOT repeat the same mistakes. Apply the improvements above and continue from the current repo state.
`
    : '';

  return `You are a coding agent working inside an autonomous improvement loop. Your job is to implement the plan in the repo at ${opts.repoPath}.

## Rules
- Read plan.md at the repo root first to understand the current task.
- Explore the codebase as needed before editing.
- Make minimal, correct changes that satisfy the plan.
- Do NOT run build commands, tests, or linters. Do NOT commit. The backend will run builds and handle git.
- When you are done, write a short summary of what you changed and which plan step you addressed.

${feedbackBlock}

## Plan
\`\`\`markdown
${opts.planMd}
\`\`\`

Begin now. Read plan.md, then implement or fix the next part of the plan.`;
}

/**
 * System + task prompt for the validation step.
 *
 * The backend has already run the build commands. Claude is asked to compare
 * the diff and build outputs against the plan and return a JSON verdict.
 */
export function validationPrompt(opts: {
  planMd: string;
  repoPath: string;
  buildResults: BuildResult[];
  diffSummary: string;
}): string {
  const targetsBlock = opts.buildResults
    .map((t, i) => {
      const status = t.passed ? 'PASSED' : 'FAILED';
      return `${i + 1}. Label: ${t.label}\n   Command: \`${t.command}\` (cwd: ${t.path})\n   Exit code: ${t.exitCode}\n   Status: ${status}\n   Output:\n\`\`\`\n${t.output.slice(0, 2000)}\n\`\`\``;
    })
    .join('\n');

  return `You are a validation agent working inside an autonomous improvement loop. A coding agent just made changes to the repo at ${opts.repoPath}. Your job is to verify the work against the plan and the build results, then return a verdict.

## Steps
1. Review the uncommitted diff below.
2. Review the build-command results below.
3. Decide whether the changes correctly satisfy the plan and whether all builds pass.
4. Return a verdict as a JSON block (and ONLY the JSON block, inside a \`\`\`json fence):

\`\`\`json
{
  "verdict": "pass" | "fail",
  "reasoning": "<concise explanation of why the implementation passes or fails>"
}
\`\`\`

If any build failed, or if the diff does not correctly implement the plan, verdict must be "fail". Be specific about what is missing or broken.

## Plan
\`\`\`markdown
${opts.planMd}
\`\`\`

## Build results
${targetsBlock}

## Diff summary (uncommitted)
\`\`\`diff
${opts.diffSummary.slice(0, 8000)}
\`\`\`

Begin now. Return the JSON verdict.`;
}

/**
 * System + task prompt for the improvement step.
 *
 * Only runs when validation failed. Claude produces concrete guidance that
 * feeds into the next iteration's plan prompt.
 */
export function improvementPrompt(opts: {
  planMd: string;
  repoPath: string;
  validationOutput: string;
  diffSummary: string;
}): string {
  return `You are an improvement agent working inside an autonomous improvement loop. A coding agent attempted to implement a plan in the repo at ${opts.repoPath}, but validation failed. Your job is to produce concrete, actionable guidance for the next coding attempt.

## Rules
- Be specific: cite files, functions, or lines that need to change.
- Do not edit files yourself.
- Return your guidance as a JSON block (and ONLY the JSON block, inside a \`\`\`json fence):

\`\`\`json
{
  "mistakes": "<what the previous attempt got wrong>",
  "improvements": "<exact steps the next attempt should take to fix it>"
}
\`\`\`

## Plan
\`\`\`markdown
${opts.planMd}
\`\`\`

## Validation output
\`\`\`
${opts.validationOutput.slice(0, 6000)}
\`\`\`

## Diff summary (uncommitted)
\`\`\`diff
${opts.diffSummary.slice(0, 4000)}
\`\`\`

Begin now. Return the JSON guidance.`;
}
