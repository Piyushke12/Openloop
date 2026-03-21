# AI Service

A modular, production-ready AI service providing RAG (Retrieval-Augmented Generation) capabilities.

## Features

- **Document Ingestion**: Chunk, embed, and store documents in Qdrant
- **Semantic Search**: Vector similarity search with metadata filtering
- **Configurable Chunking**: Recursive and fixed-size strategies
- **Type-Safe**: Full Pydantic models and type hints
- **Async**: Async/await throughout for high concurrency
- **Extensible**: Clean architecture ready for agents and tools

## Architecture

```
aiservice/
├── app/
│   ├── main.py              # FastAPI application
│   ├── core/                # Config and logging
│   │   ├── config.py        # Pydantic settings
│   │   └── logging.py       # Structured logging
│   ├── models/              # Pydantic schemas
│   │   ├── chunk.py         # Chunk domain model
│   │   ├── requests.py      # API request models
│   │   └── responses.py     # API response models
│   ├── api/                 # HTTP layer
│   │   ├── dependencies.py  # FastAPI dependencies
│   │   └── routers/
│   │       ├── health.py    # Health checks
│   │       ├── ingestion.py # Document ingestion
│   │       └── rag.py       # Search endpoints
│   ├── services/            # Business logic
│   │   ├── embedding_service.py    # Text embeddings
│   │   ├── ingestion_service.py    # Ingestion pipeline
│   │   └── rag_service.py          # Search logic
│   ├── rag/                 # RAG components
│   │   └── chunking.py      # Chunking strategies
│   ├── db/                  # Data layer
│   │   └── qdrant_client.py # Qdrant manager
│   ├── agents/              # Future agents (placeholder)
│   └── utils/               # Utilities
├── requirements.txt
└── .env.example
```

## Quick Start

### 1. Install Dependencies

```bash
cd aiservice
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your settings
```

### 3. Start Qdrant

```bash
# Using Docker
docker run -p 6333:6333 qdrant/qdrant
```

### 4. Run the Service

```bash
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`

## API Endpoints

### Health

```bash
GET /health          # Service health status
GET /health/ready    # Kubernetes readiness probe
GET /health/live     # Kubernetes liveness probe
```

### Ingestion

```bash
POST /ingest         # Ingest a single document
POST /ingest/batch   # Ingest multiple documents
GET /ingest/stats    # Get collection statistics
DELETE /ingest/document/{id}  # Delete a document
DELETE /ingest/dataset/{id}   # Delete a dataset
```

### Search

```bash
POST /search         # Semantic search (POST)
GET /search          # Semantic search (GET)
POST /search/context # Get raw context text
```

## Usage Examples

### Ingest a Document

```bash
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Your document text here...",
    "dataset_id": "my-dataset",
    "source": "example.txt",
    "tags": ["important"]
  }'
```

### Search

```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is this document about?",
    "top_k": 5,
    "filter": {
      "dataset_id": "my-dataset"
    }
  }'
```

### Batch Ingestion

```bash
curl -X POST http://localhost:8000/ingest/batch \
  -H "Content-Type: application/json" \
  -d '{
    "documents": [
      {
        "content": "Document 1 text...",
        "dataset_id": "batch-dataset"
      },
      {
        "content": "Document 2 text...",
        "dataset_id": "batch-dataset"
      }
    ]
  }'
```

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `QDRANT_URL` | Qdrant server URL | `http://localhost:6333` |
| `COLLECTION_NAME` | Vector collection name | `documents` |
| `EMBEDDING_MODEL` | Sentence transformer model | `sentence-transformers/all-MiniLM-L6-v2` |
| `EMBEDDING_DEVICE` | Device (cpu/cuda/mps) | `cpu` |
| `CHUNK_SIZE` | Default chunk size | `512` |
| `CHUNK_OVERLAP` | Chunk overlap | `50` |
| `CHUNK_STRATEGY` | Chunking strategy | `recursive` |

## Design Principles

1. **Single Responsibility**: Each module has one clear purpose
2. **Thin Controllers**: Routes delegate to services
3. **Reusable Services**: Services are composable and testable
4. **Dependency Injection**: FastAPI dependencies for clean testing
5. **No Global State**: Except for singleton model loading
6. **Async First**: All I/O operations are async

## Future Extensions

The architecture supports:

- **Agents**: Placeholder `agents/` module ready for implementation
- **Multimodal**: Ingestion service can be extended for images/audio
- **Tool Execution**: Services can be extended with tool calling
- **Conversation Memory**: Chunk metadata supports conversation tracking
- **Dataset Isolation**: All operations support dataset-level filtering
