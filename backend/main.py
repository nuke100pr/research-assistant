import json
import os
import re
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore, Thread
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from pwdlib import PasswordHash
from pydantic import BaseModel, Field

from ai.rag import answer, embed, encoder
from backend.store import pool, stop, worker


@asynccontextmanager
async def lifespan(app):
    encoder()
    pool.open(wait=True)
    with pool.connection() as db:
        db.execute("UPDATE documents SET status='pending' WHERE status='indexing'")
        db.execute("DELETE FROM sessions WHERE expires<=now()")
    stop.clear()
    thread = Thread(target=worker, daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(timeout=30)
    pool.close()


app = FastAPI(title="Folio Research Assistant", lifespan=lifespan)
passwords = PasswordHash.recommended()
rates = defaultdict(deque)
slots = BoundedSemaphore(3)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method != "GET":
        if request.headers.get("x-folio") != "1":
            return JSONResponse({"detail": "Missing request header"}, 403)
        if request.headers.get("transfer-encoding"):
            return JSONResponse({"detail": "Send a fixed-length request"}, 411)
        if int(request.headers.get("content-length") or 0) > 11_000_000:
            return JSONResponse({"detail": "Request too large"}, 413)
        auth = request.url.path in ["/auth/register", "/auth/login"]
        hits = rates[(request.client.host, auth)]
        while hits and hits[0] < time.monotonic() - 60:
            hits.popleft()
        if len(hits) >= (12 if auth else 80):
            return JSONResponse({"detail": "Please wait one minute."}, 429)
        hits.append(time.monotonic())
    res = await call_next(request)
    res.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
            if request.url.path not in ["/docs", "/redoc"]
            else "frame-ancestors 'none'",
        }
    )
    return res


@app.exception_handler(UniqueViolation)
async def duplicate(request, exc):
    return JSONResponse({"detail": "This record already exists."}, 409)


@app.exception_handler(ForeignKeyViolation)
async def changed(request, exc):
    return JSONResponse({"detail": "Source changed. Refresh the workspace."}, 409)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    # Never echo passwords or source text on invalid requests.
    return JSONResponse(
        {
            "detail": "Invalid input. Check the highlighted fields.",
            "fields": [e["loc"] for e in exc.errors()],
        },
        422,
    )


class Source(BaseModel):
    name: str
    page: int | None
    passage: str
    document: UUID
    chunk: UUID


class Turn(BaseModel):
    id: UUID
    workspace: UUID
    conversation: UUID
    question: str
    answer: str
    model: str
    created: datetime
    sources: list[Source]


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10, max_length=160)


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=90, pattern=r"\S")


class Ask(BaseModel):
    workspace: UUID
    question: str = Field(min_length=2, max_length=1000, pattern=r"\S")
    conversation: UUID | None = None
    documents: list[UUID] = Field(default_factory=list, max_length=20)
    cloud: bool = False


def digest(token):
    return sha256(token.encode()).hexdigest()


def required(row):
    if not row:
        raise HTTPException(404, "Record unavailable")
    return row


def current(request: Request):
    with pool.connection() as db:
        user = db.execute(
            "SELECT id,email FROM users JOIN sessions ON owner=id WHERE digest=%s AND expires>now() AND NOT disabled",
            (digest(request.cookies.get("sid", "")),),
        ).fetchone()
        if not user:
            raise HTTPException(401, "Sign in to continue.")
        return user


User = Annotated[dict, Depends(current)]


@app.post("/auth/login")
@app.post("/auth/register")
def auth(c: Credentials, request: Request, response: Response):
    email = c.email.lower()
    with pool.connection() as db:
        if request.url.path.endswith("register"):
            user = db.execute(
                "INSERT INTO users(email,password_hash) VALUES(%s,%s) RETURNING id,email",
                (email, passwords.hash(c.password)),
            ).fetchone()
            db.execute(
                "INSERT INTO workspaces(owner,name) VALUES(%s,'My research')",
                (user["id"],),
            )
        else:
            user = db.execute(
                "SELECT id,email,password_hash FROM users WHERE email=%s AND NOT disabled",
                (email,),
            ).fetchone()
            if not user or not passwords.verify(c.password, user.pop("password_hash")):
                raise HTTPException(401, "Invalid credentials.")
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO sessions(digest,owner) VALUES(%s,%s)",
            (digest(token), user["id"]),
        )
        response.set_cookie(
            "sid",
            token,
            httponly=True,
            samesite="lax",
            secure=os.getenv("SECURE_COOKIES") == "true",
            max_age=604800,
        )
        return user


@app.get("/auth/me")
def me(user: User):
    return {**user, "cloud": bool(os.getenv("OPENAI_API_KEY"))}


@app.post("/auth/logout")
def logout(request: Request, response: Response):
    with pool.connection() as db:
        db.execute(
            "DELETE FROM sessions WHERE digest=%s",
            (digest(request.cookies.get("sid", "")),),
        )
    response.delete_cookie("sid")
    return {}


def scope(db, user, w):
    return required(
        db.execute(
            "SELECT id,name FROM workspaces WHERE id=%s AND owner=%s", (w, user["id"])
        ).fetchone()
    )


@app.get("/workspaces")
def spaces(user: User):
    with pool.connection() as db:
        return db.execute(
            "SELECT id,name FROM workspaces WHERE owner=%s ORDER BY created",
            (user["id"],),
        ).fetchall()


@app.post("/workspaces")
def create(user: User, data: Name):
    with pool.connection() as db:
        return db.execute(
            "INSERT INTO workspaces(owner,name) VALUES(%s,%s) RETURNING id,name",
            (user["id"], data.name),
        ).fetchone()


@app.get("/workspaces/{wid}")
def workspace(wid: UUID, user: User):
    with pool.connection() as db:
        return scope(db, user, wid)


@app.delete("/workspaces/{wid}")
def remove(wid: UUID, user: User):
    with pool.connection() as db:
        return required(
            db.execute(
                "DELETE FROM workspaces WHERE id=%s AND owner=%s RETURNING id",
                (wid, user["id"]),
            ).fetchone()
        )


def quota(db, user, action, limit):
    db.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (user["id"],))
    if (
        db.execute(
            "SELECT count(*) n FROM usage_records WHERE owner=%s AND action=%s AND created>now()-interval '1 day'",
            (user["id"], action),
        ).fetchone()["n"]
        >= limit
    ):
        raise HTTPException(429, "Daily " + action + " limit reached.")
    return db.execute(
        "INSERT INTO usage_records(owner,action) VALUES(%s,%s) RETURNING id",
        (user["id"], action),
    ).fetchone()["id"]


@app.post("/documents/upload", status_code=202)
def upload(workspace: UUID, file: UploadFile, user: User):
    name = Path(file.filename or "").name[:180]
    content = file.file.read(10_000_001)
    if not content or len(content) > 10_000_000:
        raise HTTPException(413, "Upload a nonempty file up to 10 MB.")
    ext = Path(name).suffix.lower()
    if (
        ext not in (".md", ".txt", ".pdf")
        or (ext == ".pdf") != content.startswith(b"%PDF-")
        or (ext != ".pdf" and b"\x00" in content)
    ):
        raise HTTPException(415, "Use PDF or UTF-8 text or Markdown.")
    with pool.connection() as db:
        scope(db, user, workspace)
        quota(db, user, "upload", 20)
        return db.execute(
            "INSERT INTO documents(workspace,name,content,digest) VALUES(%s,%s,%s,%s) RETURNING id,status",
            (workspace, name, content, sha256(content).hexdigest()),
        ).fetchone()


@app.get("/documents")
def docs(workspace: UUID, user: User):
    with pool.connection() as db:
        scope(db, user, workspace)
        return db.execute(
            "SELECT id,name,status,error,pages FROM documents WHERE workspace=%s ORDER BY created DESC",
            (workspace,),
        ).fetchall()


@app.get("/documents/{did}/status")
def status(did: UUID, user: User):
    with pool.connection() as db:
        return required(
            db.execute(
                "SELECT d.id,d.status,d.error FROM documents d JOIN workspaces w ON w.id=d.workspace WHERE d.id=%s AND w.owner=%s",
                (did, user["id"]),
            ).fetchone()
        )


@app.get("/documents/{did}")
def download(did: UUID, user: User):
    from urllib.parse import quote

    with pool.connection() as db:
        d = required(
            db.execute(
                "SELECT d.content,d.name FROM documents d JOIN workspaces w ON w.id=d.workspace WHERE d.id=%s AND w.owner=%s",
                (did, user["id"]),
            ).fetchone()
        )
        return Response(
            d["content"],
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": "attachment; filename*=UTF-8''"
                + quote(d["name"])
            },
        )


@app.delete("/documents/{did}")
def delete_doc(did: UUID, user: User):
    with pool.connection() as db:
        required(
            db.execute(
                "SELECT d.id FROM documents d JOIN workspaces w ON w.id=d.workspace WHERE d.id=%s AND w.owner=%s FOR UPDATE",
                (did, user["id"]),
            ).fetchone()
        )
        db.execute(
            "DELETE FROM messages WHERE id IN (SELECT message FROM citations JOIN chunks ON chunk=id WHERE document=%s)",
            (did,),
        )
        db.execute("DELETE FROM documents WHERE id=%s", (did,))
    return {}


@app.get("/conversations")
def threads(workspace: UUID, user: User):
    with pool.connection() as db:
        scope(db, user, workspace)
        return db.execute(
            "SELECT id,name FROM conversations WHERE workspace=%s ORDER BY created DESC",
            (workspace,),
        ).fetchall()


def thread(db, user, cid):
    return required(
        db.execute(
            "SELECT c.* FROM conversations c JOIN workspaces w ON c.workspace=w.id WHERE c.id=%s AND w.owner=%s",
            (cid, user["id"]),
        ).fetchone()
    )


@app.get("/conversations/{cid}", response_model=list[Turn])
def history(cid: UUID, user: User):
    with pool.connection() as db:
        thread(db, user, cid)
        return db.execute(
            """SELECT m.*,coalesce((SELECT json_agg(json_build_object('name',d.name,'page',k.page,'passage',k.passage,'document',d.id,'chunk',k.id) ORDER BY c.position)
 FROM citations c JOIN chunks k ON k.id=c.chunk JOIN documents d ON d.id=k.document WHERE c.message=m.id),'[]') sources
 FROM messages m WHERE conversation=%s ORDER BY created""",
            (cid,),
        ).fetchall()


@app.patch("/conversations/{cid}")
def rename(cid: UUID, data: Name, user: User):
    with pool.connection() as db:
        thread(db, user, cid)
        db.execute("UPDATE conversations SET name=%s WHERE id=%s", (data.name, cid))
    return {}


@app.delete("/conversations/{cid}")
def delete_thread(cid: UUID, user: User):
    with pool.connection() as db:
        thread(db, user, cid)
        db.execute("DELETE FROM conversations WHERE id=%s", (cid,))
    return {}


def run_chat(data, user):
    if data.cloud and not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(400, "OpenAI is not configured.")
    w, cid, q = data.workspace, data.conversation, data.question
    with pool.connection() as db:
        scope(db, user, w)
        if cid and thread(db, user, cid)["workspace"] != w:
            raise HTTPException(404)
        files = db.execute(
            "SELECT id FROM documents WHERE workspace=%s AND status='ready'", (w,)
        ).fetchall()
        allowed = {x["id"] for x in files}
        if not set(data.documents) <= allowed:
            raise HTTPException(404, "Check the selected sources.")
        if not allowed:
            raise HTTPException(409, "Add a source and wait for indexing.")
        if cid and re.search(r"\b(it|they|them|that|those|this|their|its)\b", q, re.I):
            previous = db.execute(
                "SELECT question FROM messages WHERE conversation=%s ORDER BY created DESC LIMIT 1",
                (cid,),
            ).fetchone()
            if previous:
                q += " Previous question: " + previous["question"][:180]
        usage = quota(db, user, "question", 60)
    vector = json.dumps(embed([q])[0])
    with pool.connection() as db:
        rows = db.execute(
            """SELECT k.id,k.passage,1-(embedding <=> %s::vector) score FROM chunks k JOIN workspaces w ON w.id=k.workspace
 WHERE w.owner=%s AND k.workspace=%s AND document=ANY(%s) AND version='minilm-v1' ORDER BY score DESC LIMIT 6""",
            (vector, user["id"], w, data.documents or list(allowed)),
        ).fetchall()
    try:
        text, ids, tokens = answer(q, rows, data.cloud)
    except Exception as exc:
        raise HTTPException(502, "Answer service unavailable. Try local mode.") from exc
    with pool.connection() as db:
        scope(db, user, w)
        if ids:
            locked = db.execute(
                "SELECT d.id FROM documents d JOIN chunks k ON k.document=d.id WHERE k.id=ANY(%s) AND d.workspace=%s FOR SHARE OF d",
                (ids, w),
            ).fetchall()
            if len(locked) != len(set(ids)):
                raise HTTPException(409, "A source was removed. Ask again.")
        if not cid:
            cid = db.execute(
                "INSERT INTO conversations(workspace,name) VALUES(%s,%s) RETURNING id",
                (w, data.question[:70]),
            ).fetchone()["id"]
        mid = db.execute(
            "INSERT INTO messages(workspace,conversation,question,answer,model) VALUES(%s,%s,%s,%s,%s) RETURNING id",
            (w, cid, data.question, text, "OpenAI" if data.cloud else "Local excerpts"),
        ).fetchone()["id"]
        for i, key in enumerate(ids, 1):
            db.execute("INSERT INTO citations VALUES(%s,%s,%s,%s)", (w, mid, key, i))
        db.execute("UPDATE usage_records SET tokens=%s WHERE id=%s", (tokens, usage))
    return next(x for x in history(cid, user) if x["id"] == mid)


@app.post("/chat", response_model=Turn)
def chat(data: Ask, user: User):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Busy. Try again shortly.")
    try:
        return run_chat(data, user)
    finally:
        slots.release()


@app.post("/chat/stream")
def stream(data: Ask, user: User):
    from fastapi.encoders import jsonable_encoder

    result = chat(data, user)

    def events():
        for part in result["answer"].splitlines():
            yield "event: passage\ndata: " + json.dumps(part) + "\n\n"
        yield "event: complete\ndata: " + json.dumps(jsonable_encoder(result)) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
