# Interview guide

**Why retrieve before answering?** Model weights do not include private uploads. Retrieval chooses a small, relevant evidence set at request time. The user can correct or delete a source without retraining a model.

**How does the index work?** Each page becomes overlapping passages. MiniLM turns each passage into a vector. For normalized vectors the dot product measures cosine similarity. Filtering by ownership and source scope happens in the database before results reach the reader.

**Why use both LangChain and SQL?** LangChain supplies splitting and a typed chat adapter. SQL makes ownership, similarity ranking and transactional citation references visible. No independent vector store needs synchronization.

**What prevents invented references?** The model can select only numbered candidates. The server rejects an unknown number or changed excerpt, then joins chunk IDs to actual filenames and page numbers. Exact attribution does not establish that a quote answers the question. Human review and labelled relevance tests still matter.

**How is prompt injection handled?** Source text is untrusted data. The provider receives a fixed system instruction, no tools and no database credentials. Outputs are validated and rendered as text. Injection can still bias quote selection.

**Why defer agents?** A single document question has fixed steps. Discovery and comparison require branching on availability, tracking budget and recovering after cancellation. The planned LangGraph state machine handles those decisions. An MCP client will discover and invoke schema-checked tools only within approved permissions.

**How would you evaluate the system?** Label supporting spans before choosing thresholds. Compare retrieval recall and precision separately from citation validity, answer relevance, cost and tail latency. See the evaluation contract in requirements.md.

**Resume description for this stage**

Built a private document research assistant with Python, FastAPI, LangChain and PostgreSQL/pgvector. Implemented asynchronous indexing, local ONNX semantic retrieval, optional structured OpenAI quote selection, source-level validation and multi-user isolation tests.
