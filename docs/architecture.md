# Architecture and decisions

The diagrams describe the target system. The README tracks implemented modules.

```mermaid
flowchart LR
 Browser -->|same origin| API[FastAPI]
 API -->|owner predicates| DB[(PostgreSQL + pgvector)]
 API --> Index[Parser and local encoder]
 Index --> DB
 API --> RAG[Retriever and evidence validator]
 RAG --> DB
 RAG -->|opt in| Model[Provider adapter]
 API -.-> Worker[LangGraph worker]
 Worker -.-> DB
 Worker -.-> MCP[Restricted MCP client]
 MCP -.-> Search[Academic metadata API]
 Worker -.-> RAG
```

## Decisions

1. **Python modular monolith.** FastAPI validates requests with Pydantic. Plain browser modules keep the reader small. Blocking database and inference work runs outside the asynchronous request loop. Introduce a separate durable worker for expensive research tasks.
2. **One PostgreSQL database.** Exact cosine ranking over workspace-filtered pgvector rows trades throughput for simple isolation and deterministic search. Keep the MVP's small originals in bytea so document deletion and index updates are transactional. Move large objects to encrypted private storage when backup size justifies lifecycle coordination. Benchmark HNSW recall under metadata filters before adopting it.
3. **Local encoding, optional generation.** MiniLM gives 384-dimensional English embeddings on CPU. The index version binds encoder, pooling and chunking. A new version requires full reindexing before query cutover. LangChain handles recursive splitting and the OpenAI chat adapter. Local extractive answers keep documents usable without a provider account.
4. **Evidence before fluent output.** Constrain the initial model to selecting exact supporting excerpts. Verify each quote against the retrieved chunk and derive source labels server-side. Later paraphrases require separate claim review. A user must be able to open the original. Treat all retrieved text as untrusted data. Models never hold credentials or issue SQL.
5. **No open-ended agents.** A direct question uses one retrieval pipeline. Reserve LangGraph for work with branching, checkpoints and cancellation. Each MCP tool advertises a typed schema. The server rechecks identity and arguments. External responses cannot broaden scope.

## Repository map

| Location | Responsibility |
| --- | --- |
| database/schema.sql, compose.yaml | Fresh PostgreSQL installation, constraints and vector extension |
| backend/main.py | FastAPI session boundary, ownership and lifecycle |
| ai/rag.py | Page extraction, splitting, embedding, evidence selection and answer verification |
| frontend/ | Workspace, thread reader, source inspector and settings |
| tests/ | Integration tests and negative access checks |
| docs/ | Requirements, decisions and runbooks |
| Later: integrations/, workers/, ai/agents/, ai/evaluation/ | Metadata, MCP, durable orchestration and reproducible benchmarks |

## Database design

[Executable DDL](../database/schema.sql) is authoritative. Documents belong to exactly one workspace. Each message stores one question-answer turn. Composite foreign keys reject cross-workspace references. Chats and documents must also be selected under the authenticated owner. Database constraints cannot replace API access checks.

```mermaid
erDiagram
 users ||--o{ sessions : authenticates
 users ||--o{ workspaces : owns
 users ||--o{ usage_records : incurs
 users ||--o| preferences : sets
 models ||--o{ preferences : selects
 workspaces ||--o{ documents : contains
 documents ||--o{ chunks : embeds
 workspaces ||--o{ conversations : contains
 conversations ||--o{ messages : holds
 messages ||--o{ citations : anchors
 chunks ||--o{ citations : supports
 workspaces ||--o{ papers : bookmarks
 workspaces ||--o{ notes : groups
 workspaces ||--o{ tasks : schedules
 tasks ||--o{ executions : records
 workspaces ||--o{ reports : owns
 reports ||--o{ report_sources : cites
 chunks ||--o{ report_sources : grounds
 models ||--o{ evaluations : measures
```

Keep originals and chat until deletion. Cascade workspace and account deletion. Remove derived turns before deleting evidence. Expire sessions after seven days. Production policy must include backup expiry, removal of checkpoints, and limited retention for usage logs. Keep credentials out of model configuration JSON.

## Retrieval and generation

```mermaid
flowchart LR
 File --> Validate --> Pages --> Split --> Encode --> Index
 Question --> Scope --> Embed --> Rank
 Index --> Rank
 Rank --> Threshold
 Threshold -->|weak| Abstain
 Threshold -->|strong| Evidence --> Verify
 Verify -->|invalid| Abstain
 Verify -->|valid| Citations
```

```mermaid
sequenceDiagram
 actor Reader
 participant API
 participant DB
 participant Encoder
 participant Provider
 Reader->>API: Upload file to selected workspace
 API->>DB: Verify ownership and save pending source
 API->>Encoder: Split pages and embed locally
 Encoder->>DB: Commit chunks and ready status together
 Reader->>API: Ask within thread and selected files
 API->>DB: Check scope and load bounded context
 API->>Encoder: Encode query
 API->>DB: Rank only authorised chunks
 opt Explicit generation consent
 API->>Provider: Question and numbered excerpts
 Provider-->>API: Structured evidence selections
 end
 API->>DB: Recheck references and commit turn
 API-->>Reader: Answer with expandable evidence
```

## Planned agent state machine

```mermaid
flowchart LR
 PENDING -->|discover| SEARCHING
 PENDING -->|selected files| ANALYSING
 SEARCHING --> ANALYSING
 ANALYSING -->|multiple sources| COMPARING
 ANALYSING -->|one source| GENERATING
 COMPARING --> GENERATING
 GENERATING --> COMPLETED
 Guard{Before each node} -->|cancel| CANCELLED
 Guard -->|deadline or error| FAILED
```

State carries task ID, request, approved queries, discovered paper IDs, access scopes, chunk IDs, validated findings, comparison cells, sections, citations, budget, deadline, node and error. Checkpoint references after each node. Re-authorise on resume. Proposed per-task caps are three external searches, five sources, eight model calls, 24,000 total tokens and 120 seconds. Reserve usage before dispatch. Stop on cancellation, expired permission, timeout or budget exhaustion. No evidence yields a gap report. Restrict MCP discovery to approved servers and allowlisted read tools. Keep report delivery outside the graph.
