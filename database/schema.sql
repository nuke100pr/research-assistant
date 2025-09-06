BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE users (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), email text UNIQUE NOT NULL,
 password_hash text NOT NULL, created timestamptz DEFAULT now(), disabled boolean DEFAULT false
);
CREATE TABLE sessions (
 digest text PRIMARY KEY, owner uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 expires timestamptz NOT NULL DEFAULT now()+interval '7 days'
);
CREATE INDEX ON sessions(expires);
CREATE TABLE workspaces (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 name text NOT NULL, created timestamptz DEFAULT now(), UNIQUE(owner,name)
);
CREATE TABLE documents (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 name text NOT NULL, content bytea NOT NULL, digest text NOT NULL,
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','indexing','ready','failed')),
 error text, created timestamptz DEFAULT now(), pages int, UNIQUE(workspace,digest), UNIQUE(workspace,id)
);
CREATE TABLE chunks (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL, document uuid NOT NULL,
 page int CHECK(page>=1), ordinal int NOT NULL, passage text NOT NULL, embedding vector(384) NOT NULL,
 version text NOT NULL DEFAULT 'minilm-v1', UNIQUE(document,ordinal), UNIQUE(workspace,id),
 FOREIGN KEY(workspace,document) REFERENCES documents(workspace,id) ON DELETE CASCADE
);
CREATE INDEX ON chunks(workspace,version,document);
CREATE TABLE conversations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 name text NOT NULL, created timestamptz DEFAULT now(), UNIQUE(workspace,id)
);
CREATE TABLE messages (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL, conversation uuid NOT NULL,
 question text NOT NULL, answer text NOT NULL, model text NOT NULL, created timestamptz DEFAULT clock_timestamp(),
 UNIQUE(workspace,id), FOREIGN KEY(workspace,conversation) REFERENCES conversations(workspace,id) ON DELETE CASCADE
);
CREATE INDEX ON messages(conversation,created);
CREATE TABLE citations (
 workspace uuid NOT NULL, message uuid NOT NULL, chunk uuid NOT NULL, position int NOT NULL CHECK(position>0),
 PRIMARY KEY(message,position),
 FOREIGN KEY(workspace,message) REFERENCES messages(workspace,id) ON DELETE CASCADE,
 FOREIGN KEY(workspace,chunk) REFERENCES chunks(workspace,id) ON DELETE CASCADE
);
CREATE INDEX ON citations(chunk);
CREATE TABLE usage_records (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, owner uuid NOT NULL REFERENCES users ON DELETE CASCADE,
 action text NOT NULL, tokens int DEFAULT 0 CHECK(tokens>=0), created timestamptz DEFAULT now()
);
CREATE INDEX ON usage_records(owner,created);
-- Later-stage storage contracts. No external integration runs during setup.
CREATE TABLE papers (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 external_id text NOT NULL, metadata jsonb NOT NULL, scope text NOT NULL CHECK(scope IN ('metadata','abstract','full')),
 UNIQUE(workspace,external_id)
);
CREATE TABLE tasks (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 request text NOT NULL, state text NOT NULL CHECK(state IN ('PENDING','SEARCHING','ANALYSING','COMPARING','GENERATING','COMPLETED','FAILED','CANCELLED')),
 deadline timestamptz NOT NULL, checkpoint jsonb NOT NULL DEFAULT '{}', UNIQUE(workspace,id)
);
CREATE INDEX ON tasks(state,deadline);
CREATE TABLE executions (
 task uuid REFERENCES tasks ON DELETE CASCADE, step int CHECK(step>0), node text NOT NULL,
 tokens int NOT NULL DEFAULT 0, calls int NOT NULL DEFAULT 0, PRIMARY KEY(task,step)
);
CREATE TABLE reports (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 task uuid, title text NOT NULL, sections jsonb NOT NULL, UNIQUE(workspace,id), created timestamptz DEFAULT now(),
 FOREIGN KEY(workspace,task) REFERENCES tasks(workspace,id) ON DELETE CASCADE
);
CREATE TABLE report_sources (
 workspace uuid NOT NULL, report uuid, chunk uuid,
 FOREIGN KEY(workspace,report) REFERENCES reports(workspace,id) ON DELETE CASCADE,
 FOREIGN KEY(workspace,chunk) REFERENCES chunks(workspace,id) ON DELETE CASCADE,
 PRIMARY KEY(report,chunk)
);
CREATE TABLE notes (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace uuid NOT NULL REFERENCES workspaces ON DELETE CASCADE,
 collection text, body text NOT NULL, created timestamptz DEFAULT now()
);
CREATE INDEX ON notes(workspace,collection);
CREATE TABLE models (
 id text PRIMARY KEY, provider text NOT NULL, configuration jsonb NOT NULL, enabled boolean DEFAULT false
);
CREATE TABLE preferences (
 owner uuid PRIMARY KEY REFERENCES users ON DELETE CASCADE, model text REFERENCES models, settings jsonb DEFAULT '{}'
);
CREATE TABLE prompts (
 purpose text, version int, template text NOT NULL, PRIMARY KEY(purpose,version)
);
CREATE TABLE evaluations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), model text REFERENCES models, dataset text NOT NULL,
 configuration jsonb NOT NULL, metrics jsonb NOT NULL, created timestamptz DEFAULT now()
);
COMMIT;
