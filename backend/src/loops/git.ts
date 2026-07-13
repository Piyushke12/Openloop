import { execFile } from 'child_process';
import { promisify } from 'util';
import logger from '../utils/logger';

const execFileAsync = promisify(execFile);

function git(repoPath: string, args: string[]): Promise<{ stdout: string; stderr: string }> {
  return execFileAsync('git', args, { cwd: repoPath, maxBuffer: 50 * 1024 * 1024 });
}

/** Stage all changes and commit. Returns the new commit SHA. */
export async function commitAll(repoPath: string, message: string): Promise<string> {
  await git(repoPath, ['add', '-A']);
  // If nothing to commit, return the current HEAD
  try {
    await git(repoPath, ['commit', '-m', message, '--allow-empty']);
    const sha = (await git(repoPath, ['rev-parse', 'HEAD'])).stdout.trim();
    logger.info(`[git] committed ${sha} in ${repoPath}`);
    return sha;
  } catch (e: any) {
    // "nothing to commit" is not a failure
    if (e.stderr && /nothing to commit/.test(e.stderr)) {
      const sha = (await git(repoPath, ['rev-parse', 'HEAD'])).stdout.trim();
      logger.info(`[git] nothing to commit, HEAD remains ${sha}`);
      return sha;
    }
    throw e;
  }
}

/** Revert all uncommitted changes (tracked + untracked). */
export async function revertAll(repoPath: string): Promise<void> {
  try {
    await git(repoPath, ['checkout', '--', '.']);
    await git(repoPath, ['clean', '-fd']);
    logger.info(`[git] reverted changes in ${repoPath}`);
  } catch (e) {
    logger.error(`[git] revert failed in ${repoPath}`, e);
    throw e;
  }
}

/** Uncommitted diff (stat + full). Truncated to a max length for storage. */
export async function currentDiff(repoPath: string, maxLen = 20000): Promise<string> {
  try {
    const { stdout } = await git(repoPath, ['diff', 'HEAD']);
    return stdout.length > maxLen ? stdout.slice(0, maxLen) + '\n...[truncated]' : stdout;
  } catch (e) {
    logger.warn(`[git] diff failed in ${repoPath}`, e);
    return '';
  }
}

export async function currentBranch(repoPath: string): Promise<string | null> {
  try {
    const { stdout } = await git(repoPath, ['rev-parse', '--abbrev-ref', 'HEAD']);
    return stdout.trim() || null;
  } catch {
    return null;
  }
}

/** Whether the repo path is a git repo. */
export async function isGitRepo(repoPath: string): Promise<boolean> {
  try {
    await git(repoPath, ['rev-parse', '--is-inside-work-tree']);
    return true;
  } catch {
    return false;
  }
}
