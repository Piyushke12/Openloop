# OpenLoop

> Autonomous coding agents that loop until your build passes.

OpenLoop runs AI coding agents against your own repositories through a tight **write → build → verify → retry** cycle. Point it at a repo, define what "built" means, and let it iterate until the job is done — or jump into chat and talk it through.

---

## Features

- **Loop sessions** — Give the agent a plan, a repo, and a build command. It writes code, runs the build, inspects failures, and retries until it passes or hits the iteration limit.
- **Chat sessions** — Conversational interface for brainstorming, exploring a codebase, or planning before you build.
- **Live session dashboard** — Watch loops run in real time, inspect every iteration, and see pass/fail breakdowns at a glance.
- **Pluggable engine** — Swap the agent backend between Claude, Pi, or Codex-style engines via environment config.
- **Persistent sessions** — Loop state, chat history, and events are stored in PostgreSQL and Redis so you can pause and resume.
- **RAG-ready infra** — Neo4j and Qdrant are wired in for repo indexing and semantic retrieval.

---

## Architecture

```
┌─────────────────┐      HTTP       ┌──────────────────────┐
│   dashboard/    │ ◄──────────────► │      backend/        │
│ React + Vite    │                  │ Express + TypeScript │
│ Tailwind v4     │                  │ Prisma + PostgreSQL  │
└─────────────────┘                  │ Redis + Bull workers │
                                     │ Neo4j + Qdrant       │
                                     └──────────────────────┘
```

- **`backend/`** — REST API, loop orchestration, chat service, build runner, and background workers.
- **`dashboard/`** — React SPA for managing loops, chats, and viewing live session telemetry.
- **`docker-compose.infra.yml`** — Spins up the data stores: PostgreSQL, Redis, Neo4j, and Qdrant.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 19, Vite 6, TypeScript 5.9, Tailwind CSS 4, React Router 7 |
| Backend | Node.js, Express 5, TypeScript 5.9, Prisma 5 |
| Databases | PostgreSQL 15, Redis 7 |
| Graph / Vector | Neo4j, Qdrant |
| Build tooling | `tsx`, `tsc`, `vite` |

---

## Quick Start

### 1. Start infrastructure

```bash
docker compose -f docker-compose.infra.yml up -d
```

This starts PostgreSQL, Redis, Neo4j, and Qdrant.

### 2. Configure the backend

```bash
cd backend
cp .env.example .env
# Edit .env with your database URLs and LLM credentials
```

Apply the Prisma schema:

```bash
npx prisma migrate dev
```

### 3. Run the backend

```bash
# API server
npm run dev

# In another terminal, start the loop worker
npm run dev:worker
```

### 4. Run the dashboard

```bash
cd ../dashboard
npm install
npm run dev
```

The dashboard will be available at `http://localhost:5173` by default.

---

## Environment Variables

See `backend/.env.example` for the full list. Key variables:

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Redis connection string |
| `LOOP_ENGINE` | Agent engine for loops: `claude`, `pi`, or `codex` |
| `LOOP_MODEL` | Model used by the loop engine |
| `LLM_API_URL` | Anthropic-compatible chat completions endpoint |
| `LLM_API_KEY` | API key for the LLM provider |
| `LLM_PROVIDER` | Provider slug for chat completions |
| `ENABLE_LOOP_WORKER` | Set to `true` to process loop jobs |

---

## Available Scripts

### Backend

```bash
npm run dev          # Start API server with hot reload
npm run dev:worker   # Start the loop worker with hot reload
npm run build        # Compile TypeScript to dist/
npm start            # Run compiled server
npm run start:worker # Run compiled worker
```

### Dashboard

```bash
npm run dev      # Start Vite dev server
npm run build    # Type-check and build for production
npm run preview  # Preview the production build
```

---

## Development Notes

- The backend assumes an Anthropic-compatible `/v1/chat/completions` endpoint for Claude-style loop engines.
- Loop sessions are executed asynchronously by a Redis-backed worker; the API streams events back to the dashboard via SSE or polling depending on the consumer.
- Chat sessions can optionally be scoped to a `repoPath`; the default workspace can be set with `CHAT_WORKSPACE`.

---

## Roadmap / TODO

- [ ] Codex loop engine implementation
- [ ] Repo ingestion and vector search in chat
- [ ] Team workspaces and multi-user auth
- [ ] Loop replay and diff viewer

---

## License

ISC
