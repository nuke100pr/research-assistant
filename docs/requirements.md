# Requirements and delivery order

A student should be able to find the paragraph behind an answer. A researcher should be able to distinguish a result in a paper from a model's inference. Teachers and independent learners should be able to revisit that evidence privately. No public sharing by default.

## Acceptance criteria

| ID | Capability | Release test |
| --- | --- | --- |
| R1 | Account and personal workspaces | Two accounts may reuse a project name. Guessing another owner's IDs gives no access to files, chat or citations. Logout invalidates the session. |
| R2 | Ingestion | Accept UTF-8 TXT and Markdown and text PDFs. Preserve original file, filename, page boundaries and extraction status. Explain unsupported scans without inventing OCR text. Reject oversize, malformed or encrypted input. |
| R3 | Question answering | Ask about all or selected ready files. Inspect the passage and original behind each answer. Abstain on weak evidence. Review provider disclosure before sending excerpts outside the service. |
| R4 | Memory | Start, rename, reopen and delete threads. Bound follow-up context. Deleting source material must remove associated derived answers. |
| R5 | Discovery | Search OpenAlex by topic and year. Show authors, abstract availability, canonical links and related topics. Save metadata to one workspace. Never silently fetch restricted text. |
| R6 | Review | Select multiple papers. Extract title, year, authors, goal, method, data, metrics, findings and limitations into typed cells with evidence IDs. Mark gaps as unknown. Compare disagreements and export CSV safely. |
| R7 | Writing | Offer short, detailed, findings, methodology, limitations, contribution and outline formats. Save searchable notes by collection. Bookmark sources. Export notes and grounded reports to Markdown and PDF with scope, questions, findings, gaps and references. |
| R8 | Automation | Authorise search tools, inspect progress and cancel bounded research tasks. Keep metadata, abstracts, full text and interpretations visibly distinct. |
| R9 | Accessibility and models | Review speech transcription before submitting. Support read-aloud and keyboard fallback. Switch only between configured providers. Track capabilities, cost, errors and token use. |
| R10 | Operations | Administrators suspend users, configure quotas, retention and models, review feedback and inspect aggregate usage without ordinary access to document bodies. Users can delete their data. |

## Ordered roadmap

1. **Stage 1, personal library.** Provision PostgreSQL and pgvector. Add account sessions and ownership tests. Implement document validation, page splitting, local embeddings and indexing. Add scoped retrieval, evidence validation, optional OpenAI generation, chat history and the web reader. Exit with R1–R4 and a real upload-to-answer smoke test.
2. **Stage 2, literature review.** Add OpenAlex metadata and source scope before extraction. Build Pydantic field schemas, per-document retrieval and cell provenance before comparison. Add summaries, searchable notes and report exporters last. Exit with R5–R7 on two permitted sources, one missing a field. Escape spreadsheet formulas in exports.
3. **Stage 3, controlled automation.** Freeze prompt and evaluation versions. Add a read-only MCP client and server, then a checkpointed LangGraph worker. Add Claude, Azure OpenAI and Bedrock capability adapters. Implement speech recognition, review, intent routing and speech synthesis. Exit with R8–R9 including cancellation, provider failures and transcript correction. Optional Power Automate export requires explicit approval of the exact report and destination. Copilot Studio may call only authenticated, scoped endpoints.
4. **Stage 4, public service.** Complete R10, deploy with TLS and separate restricted database roles, move parsing to isolated workers and test backup restore and erasure. Add onboarding, policy disclosures, account recovery and abuse reporting. Perform concurrent load, cost, file abuse and isolation tests before opening registration.

## Evaluation contract

Create a permission-cleared corpus with labelled page spans, answerable questions, distractors and unanswerable cases. Hold out papers, not random chunks. Compare fixed, paragraph and recursive chunks with different overlaps, top-k, lexical/vector fusion and per-paper quotas. Log model and prompt revisions. Report precision@k, recall@k, unsupported claims per answer, exact source matches, human relevance, extraction field accuracy and abstention errors. Track indexing, embedding, search and response p50/p95, concurrent failures, tool calls, task completion, tokens and cost using dated provider rates. Missing measurements stay unknown. A valid reference alone does not prove entailment.
