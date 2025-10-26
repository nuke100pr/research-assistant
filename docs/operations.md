# API and operating guide

All routes are same-origin. Send the HttpOnly sid cookie after registration or login. Writes also need the X-Folio header with value 1, including when using an API client. JSON is the default. Use a fixed content length. Relative URLs below start at the API root.

| Request | Input | Success |
| --- | --- | --- |
| POST /auth/register or /auth/login | email, password | 200, id and email, session cookie |
| POST /auth/logout | Empty | 200, session revoked |
| GET /auth/me | Cookie | 200, account and provider availability |
| GET or POST /workspaces | For creation send name | Array or new id and name |
| GET or DELETE /workspaces/{id} | Owned workspace UUID | Workspace or deleted ID |
| POST /documents/upload?workspace={id} | Multipart file | 202, id and pending status |
| GET /documents?workspace={id} | Workspace UUID | Array with name, pages, status and error |
| GET /documents/{id}/status | Document UUID | pending, indexing, ready or failed |
| GET or DELETE /documents/{id} | Document UUID | Binary attachment or empty object |
| POST /chat or /chat/stream | Ask payload below | Turn JSON or validated passage events followed by a complete event |
| GET /conversations?workspace={id} | Workspace UUID | Thread list |
| GET, PATCH or DELETE /conversations/{id} | PATCH takes name | Turn array or empty object |

Example body with placeholders. Omit conversation for a new thread. Pass an existing conversation UUID for a follow-up.

```json
{
  "workspace": "<workspace UUID>",
  "question": "How many participants were enrolled?",
  "documents": [],
  "cloud": false
}
```

A turn has id, workspace, conversation, question, answer, model, created and ordered sources. Each source has a document ID, chunk ID, filename, nullable page and original passage. Page numbers are one-based PDF positions. Plain text has no fabricated page. The stream waits for evidence verification before emitting any content. It does not expose raw provider tokens. MVP lists are unpaginated.

Errors use a detail field. Expect 401 on invalid sessions, 403 for missing write headers, 404 for unavailable or foreign records, 409 for duplicates or incomplete indexing, 411 for chunked requests, 413 for size failures, 415 for unsupported files, 422 for invalid fields, 429 for limits and 502 for provider failures. A failed indexing job stays visible until removed. Check file encoding, encryption, page count and extractable text before retrying.

## Processing limits

- Single API process, one indexing thread and three concurrent chat slots. A restart requeues interrupted jobs. Do not run multiple API replicas against this queue.
- 10 MB per upload, 100 PDF pages, 200,000 characters per page and 500 chunks per file. Up to 20 explicit source IDs per question.
- 20 uploads and 60 accepted questions per account per rolling day. Upstream failures may count. The in-memory IP limiter allows 12 authentication attempts and 80 other writes per minute per bucket.
- Page-local LangChain recursive splitting targets 620 characters with 85 overlap. Tokenizer input truncates at 256 tokens. English prose is the primary target. Tables, formulae, columns and other languages need extra evaluation.
- The local encoder uses masked mean pooling and unit normalization. SQL filters workspace, owner, ready document IDs and index version, then retrieves six candidates by cosine similarity. The local answer path reranks at most 64 sentences. Score cutoffs are initial heuristics. They cannot guarantee relevance or reliably detect every unsupported question.
- The OpenAI path validates the schema and exact substring membership. The API assigns labels independently. Conversation context may append 180 characters from the prior question for pronoun follow-ups. No full history enters the model.

## Public launch gates

- [ ] Deploy behind HTTPS with SECURE_COOKIES=true and explicit trusted proxy settings. Enforce ingress request sizes and shared throttles.
- [ ] Replace the local Compose database owner with least-privilege runtime credentials. Restrict network access and encrypt storage and backups. Exercise restore and deletion.
- [ ] Separate parsing into a restricted worker with memory and CPU limits, malware checks and no unrestricted outbound network. Limit decompressed PDF size. The current in-process parser is for trusted documents.
- [ ] Add verified email, password reset, account deletion, administrator controls, user-configurable retention and incident reporting.
- [ ] Enforce token and monetary budgets before enabling paid models. Review provider terms and prevent document content in traces. The current limits count requests and record reported token usage.
- [ ] Validate retrieval and groundedness against labelled data, run adversarial and load tests, add observability, cursor pagination and durable job leases.
- [ ] Review permissions, accessibility, onboarding and privacy language with real users.
