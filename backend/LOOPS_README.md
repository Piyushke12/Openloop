# Loop Engineering + Chat — Setup

The backend runs two products against a single Postgres + Redis:

1. **Loops** — claude-cli-driven improvement loops. Each iteration runs three high-level steps: a plan/coding prompt, a validation prompt (after deterministic build commands), and either an improvement prompt or a success message. Changes accumulate across iterations and are committed only on final success.
2. **Chat** — ad-hoc conversation with the pi-agent, with optional repo cwd, messages persisted.

Loops use `claude` (Anthropic Claude Code CLI). Chat continues to use `pi-coding-agent`.

## Prerequisites

1. **Node 22+** (tested on 22.22.3)
2. **PostgreSQL** running on `localhost:5432` (DB name from `DATABASE_URL`)
3. **Redis** running on `localhost:6379`
4. **Claude Code CLI** installed globally:
   ```sh
   npm install -g @anthropic-ai/claude-code
   claude --version
   ```
5. **pi-coding-agent** installed globally (still used by Chat):
   ```sh
   npm install -g --ignore-scripts @earendil-works/pi-coding-agent
   pi --version  # should print 0.80.x
   ```

## Pi provider config (one-time)

Create `~/.pi/agent/models.json` with the Juspay grid provider (OpenAI-compatible):

```json
{
  "providers": {
    "juspay-grid": {
      "baseUrl": "https://grid.ai.juspay.net/v1",
      "api": "openai-completions",
      "models": [
        { "id": "glm-latest" }
      ]
    }
  }
}
```

The API key is passed via `--api-key` from `LLM_API_KEY` in `backend/.env`, so it does not need to live in `models.json`.

Verify (chat only):
```sh
pi --print --provider juspay-grid --model glm-latest --api-key sk-... "say hi"
```

For the loop engine:
- `claude`: `claude` must be on PATH and authenticated with `ANTHROPIC_API_KEY` in your environment.
- `pi`: `pi` must be installed globally and configured in `~/.pi/agent/models.json` (same setup as Chat).

## Environment

`backend/.env`:
```
DATABASE_URL="postgresql://user@localhost:5432/superagent"
REDIS_URL="redis://localhost:6379"
PORT=6896
NODE_ENV=development
# Loop engine: claude | pi (codex not yet implemented)
LOOP_ENGINE=claude
PI_BINARY=pi
LLM_PROVIDER=juspay-grid
LLM_MODEL=glm-latest
LLM_API_KEY=sk-doWGeJDLox3NoNOL76T-PQ
LLM_API_URL=https://grid.ai.juspay.net/v1
ENABLE_LOOP_WORKER=true
ANTHROPIC_API_KEY=sk-...
# Optional: default cwd for chats without an explicit repoPath
# CHAT_WORKSPACE=/Users/you/.openwing/chat-workspace
```

## Database setup

```sh
cd backend
npx prisma db push   # creates/updates tables to match schema.prisma
```

Schema covers: `loop_sessions`, `build_targets`, `loop_iterations`, `agent_runs`, `agent_events`, `chat_sessions`, `chat_messages`.

## Running

Three processes (use three terminals):

```sh
# 1. Backend API (Express) — serves /loops and /chats
cd backend && npm run dev          # http://localhost:6896

# 2. Loop worker — polls DB for running loops, spawns LoopRunner per session
cd backend && ENABLE_LOOP_WORKER=true npm run dev:worker

# 3. Dashboard (Vite) — proxies /api → :6896
cd dashboard && npm run dev         # http://localhost:5173
```

## Using

### Loops
- Open `http://localhost:5173/loops` → "New loop".
- Provide repo path (absolute, must be a git repo on this machine), build targets (label/path/command), and a markdown plan.
- Start. Each iteration shows three steps in the dashboard:
  1. **Plan** — prompt sent to Claude and the full output.
  2. **Validation** — build commands run by the backend, then a validation prompt to Claude; output includes the JSON verdict.
  3. **Success** or **Improvement** — green success message, or a red improvement prompt + output that seeds the next iteration.
- Changes accumulate across iterations and are committed only when the loop succeeds.
- After the loop finishes, click **Discuss** to open a pi-agent chat seeded with the loop plan, status, final diff, and last iteration outputs. You can ask implementation or plan questions there.

### Chat
- Open `http://localhost:5173/chat` → "New".
- Optionally set the cwd (repo path) at the top — the agent will work inside that directory.
- Send a message. The response streams in; messages persist.

## Architecture

```
Dashboard → /api (Vite proxy) → backend (Express, :6896)
                                   ├── /loops   → loopsService + LoopRunner (worker process, claude engine)
                                   └── /chats   → chatService  (runs pi inline, SSE stream)

LoopRunner (per session, in worker process):
  while status=='running' and currentIter < maxIterations:
    1. Plan/coding prompt  → claude subprocess → AgentRun row → Redis pub/sub → SSE → UI
    2. Build commands      → backend runs each target → capture exit code + output
    3. Validation prompt   → claude subprocess with diff + build results → JSON verdict
    4. If pass: success message + final git commit
       If fail: improvement prompt → claude subprocess → mistakes/improvements feed next iteration

Chat:
  POST /chats/stream → persist user msg → run pi with conversation history → SSE events → persist assistant msg
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/loops` | Create + start a loop |
| GET | `/loops` | List loops |
| GET | `/loops/:id` | Get loop with iterations + agent runs |
| GET | `/loops/:id/stream` | SSE stream of loop events |
| POST | `/loops/:id/pause` | Pause after current iteration |
| POST | `/loops/:id/resume` | Resume |
| POST | `/loops/:id/stop` | Stop (interrupts in-flight iteration) |
| POST | `/loops/:id/rerun` | Create a fresh copy of the loop and start it |
| POST | `/loops/:id/discuss` | Create a pi-agent chat seeded with loop context |
| GET | `/loops/:id/iterations/:n` | Full iteration with agent runs + events |
| POST | `/chats` | Create a chat |
| GET | `/chats` | List chats |
| GET | `/chats/:id` | Get chat with messages |
| DELETE | `/chats/:id` | Delete chat |
| PATCH | `/chats/:id/title` | Rename |
| POST | `/chats/stream` | SSE stream: send a message, stream pi response |
