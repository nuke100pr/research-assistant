"""Run against a disposable database and running API. Deletes only test-owned accounts."""

import os
import time
from uuid import uuid4

import httpx

from ai.rag import Quote, Selection, verify
from backend.store import pool


def test_reject_unknown_or_changed_quote():
    rows = [dict(id="a", passage="An exact sentence.")]
    for source, text in [(2, "An exact sentence."), (1, "A different sentence.")]:
        assert verify(Selection(quotes=[Quote(source=source, text=text)]), rows) == []


def test_private_library():
    url = os.getenv("TEST_URL", "http://127.0.0.1:8000")
    emails = [str(uuid4()) + "@example.org" for _ in range(2)]
    a, b = [
        httpx.Client(base_url=url, headers={"X-Folio": "1"}, timeout=30) for i in emails
    ]
    pool.open()
    try:
        for client, email in zip([a, b], emails):
            assert (
                client.post(
                    "/auth/register",
                    json={"email": email, "password": "a-test-password"},
                ).status_code
                == 200
            )
        w = a.get("/workspaces").json()[0]["id"]
        assert b.get("/workspaces/" + w).status_code == 404
        assert (
            b.post(
                "/documents/upload?workspace=" + w, files={"file": ("x.md", "hello")}
            ).status_code
            == 404
        )
        upload = "/documents/upload?workspace=" + w
        assert a.post(upload, files={"file": ("x.pdf", b"fake")}).status_code == 415
        content = "The trial enrolled 82 participants. The study was limited by its small sample size and short follow-up period."
        d = a.post(upload, files={"file": ("study.md", content)}).json()["id"]
        for _ in range(80):
            if a.get("/documents/" + d + "/status").json()["status"] == "ready":
                break
            time.sleep(0.25)
        assert b.get("/documents/" + d).status_code == 404
        assert a.get("/documents/" + d).text == content
        ask = {
            "workspace": w,
            "question": "What were the limitations of the study?",
            "documents": [d],
        }
        result = a.post("/chat", json=ask).raise_for_status().json()
        assert "small sample size" in result["answer"]
        assert result["sources"][0]["passage"] == content
        thread = "/conversations/" + result["conversation"]
        assert b.get(thread).status_code == 404
        assert b.delete(thread).status_code == 404
        assert a.patch(thread, json={"name": "Trial"}).is_success
        unknown = a.post(
            "/chat", json={**ask, "question": "What is the capital of France?"}
        ).json()
        assert not unknown["sources"]
        assert a.delete("/documents/" + d).is_success
        assert a.get(thread).json() == []
        assert a.post("/auth/logout").is_success
        assert a.get("/workspaces").status_code == 401
    finally:
        with pool.connection() as db:
            db.execute("DELETE FROM users WHERE email=ANY(%s)", (emails,))
        pool.close()
