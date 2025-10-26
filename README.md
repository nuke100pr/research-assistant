# Folio · AI Research Assistant

Ask a question about your own papers and inspect the exact paragraph behind each answer. Folio is a private document reader built with FastAPI, LangChain, local MiniLM embeddings and PostgreSQL with pgvector.

**Stage 1 is runnable locally.** The default reader ranks and quotes relevant sentences. It works without an API key after model download. Optional OpenAI mode uses structured output to select quotations. Neither mode writes a free-form literature review.

![Folio login](docs/signin.png)

## Run the MVP

Use Python 3.12, Docker Compose v2 and a POSIX shell. Run from the repository root. On first setup, create a local password and initialize a new database once.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c "import secrets,pathlib; p=pathlib.Path('.env'); p.write_text(p.read_text().replace('POSTGRES_PASSWORD=', 'POSTGRES_PASSWORD='+secrets.token_hex(32)))"
docker compose up -d --wait
docker compose exec -T db psql -U scholar -v ON_ERROR_STOP=1 < database/schema.sql
python -m ai.download
python -m uvicorn backend.main:app --port 8000
```

Open **http://127.0.0.1:8000**. For later starts, activate the environment, run `docker compose up -d --wait`, then start Uvicorn. Reuse the existing password and database. Do not reapply the initial schema. Stop the API with Ctrl+C and run `docker compose stop` to preserve the volume.

The downloader fetches the tokenizer and quantized ONNX model from [Xenova/all-MiniLM-L6-v2](https://huggingface.co/Xenova/all-MiniLM-L6-v2) and checks SHA-256 before writing. The [original model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) is licensed under Apache 2.0. For cached air-gapped use, copy the verified .models directory alongside the repository.

## First question

1. Create an account with a password of at least ten characters. A private workspace appears automatically.
2. Choose **Add a source**. Use a PDF with selectable text, a UTF-8 TXT file or Markdown. Wait for **ready**. Image-only PDFs need OCR before upload.
3. Ask a specific question, such as “What limitations did the authors report?” Select checkboxes to restrict retrieval. With none checked, all ready files in the workspace are eligible.
4. Expand a numbered source to inspect the passage and PDF page. Download the original to check context. A quote can be accurate yet irrelevant. Verify conclusions yourself.
5. Rename or reopen the conversation from the library. Removing a source also deletes turns that cite it. Deleting a workspace removes its files, vectors and threads.

<img src="docs/citation.png" width="300" alt="Example question with expanded page two citation from a synthetic test PDF">

## Optional OpenAI mode

Set OPENAI_API_KEY in the ignored .env file, optionally set OPENAI_MODEL to a structured-output-compatible model, and restart the API. The checkbox defaults to off. Enabling it sends the current question, a potential follow-up context snippet and up to six passages to OpenAI for quote selection. Provider charges and data policies apply. No entire file is sent as an attachment. A short document may fit completely inside those passages. Use only content you have permission to process. No credentials belong in the browser or repository.

## Verify

With the server running against a disposable local database, run `python -m pytest -q` from a second activated shell. The integration test registers two temporary users, checks access control, indexes a real text fixture, asks supported and unrelated questions and removes those accounts. The unit test rejects changed text and nonexistent citations.

A Chromium smoke check also exercised a synthetic two-page PDF, opened the correct page-two excerpt and signed out at mobile width. No live paid model call was required. These checks are functional tests, not retrieval accuracy benchmarks.

## Engineering guide

- [Requirements, acceptance criteria and ordered roadmap](docs/requirements.md)
- [Architecture decisions, database ER diagram, retrieval sequence and planned agent graph](docs/architecture.md)
- [Executable PostgreSQL schema](database/schema.sql)
- [API, operations and limitations](docs/operations.md)
- [Interview guide](docs/interview.md)
- Interactive API reference at /docs and OpenAPI schema at /openapi.json while running.

## Scope

| Stage | Status |
| --- | --- |
| 1 · Private library | Implemented. Accounts, workspaces, upload queue, semantic retrieval, quote validation, citations and history |
| 2 · Literature review | Planned. Publication discovery, extraction, comparison, summaries, notes and reports |
| 3 · Advanced AI | Planned. LangGraph, MCP, provider switching, speech, evaluation suite and optional Microsoft workflows |
| 4 · Public launch | Planned. Production isolation, deployment, administration, cost controls and onboarding |

Use the current release for local evaluation with trusted files. It has no public deployment. See the release gates before processing sensitive documents or exposing it to the internet.
