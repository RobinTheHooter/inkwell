"""End-to-end API tests for the core flows: auth, editing, sharing/access, concurrency."""


def create(client, headers, **body):
    res = client.post("/api/documents", json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_requires_auth(client):
    assert client.get("/api/documents").status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/api/documents", headers=bad).status_code == 401


def test_wrong_password_rejected(client):
    res = client.post("/api/auth/login", json={"email": "alice@ajaia.test", "password": "nope"})
    assert res.status_code == 401


def test_create_rename_edit_and_reopen(client, alice):
    doc = create(client, alice)
    assert doc["title"] == "Untitled document"
    assert doc["access"] == "owner"

    html = "<h1>Plan</h1><p><strong>bold</strong> <em>it</em> <u>under</u></p><ul><li>one</li></ul>"
    res = client.patch(
        f"/api/documents/{doc['id']}",
        json={"title": "  Q1   plan ", "content": html, "base_version": doc["version"]},
        headers=alice,
    )
    assert res.status_code == 200, res.text
    saved = res.json()
    assert saved["title"] == "Q1 plan"  # whitespace normalized
    assert saved["version"] == doc["version"] + 1

    reopened = client.get(f"/api/documents/{doc['id']}", headers=alice).json()
    assert reopened["content"] == html  # formatting preserved round-trip


def test_content_is_sanitized(client, alice):
    doc = create(client, alice, content='<p onclick="x()">hi</p><script>alert(1)</script><a href="javascript:x">l</a>')
    assert "script" not in doc["content"]
    assert "onclick" not in doc["content"]
    assert "javascript:" not in doc["content"]
    assert doc["content"].startswith("<p>hi</p>")


def test_validation_errors(client, alice):
    doc = create(client, alice)
    res = client.patch(
        f"/api/documents/{doc['id']}", json={"title": "   ", "base_version": 1}, headers=alice
    )
    assert res.status_code == 422
    assert "Title cannot be empty" in res.json()["detail"]


def test_sharing_controls_access(client, alice, bob, carol):
    doc = create(client, alice, title="Secret roadmap")
    doc_url = f"/api/documents/{doc['id']}"

    # Before sharing: Bob can't see it, and it doesn't leak via 403.
    assert client.get(doc_url, headers=bob).status_code == 404
    assert all(d["id"] != doc["id"] for d in client.get("/api/documents", headers=bob).json()["shared"])

    # Alice shares with Bob (editor) and Carol (viewer).
    assert client.post(f"{doc_url}/shares", json={"email": "bob@ajaia.test", "role": "editor"}, headers=alice).status_code == 200
    assert client.post(f"{doc_url}/shares", json={"email": "carol@ajaia.test", "role": "viewer"}, headers=alice).status_code == 200

    # It now appears under Bob's "shared with me", not "owned".
    bob_list = client.get("/api/documents", headers=bob).json()
    shared = next(d for d in bob_list["shared"] if d["id"] == doc["id"])
    assert shared["access"] == "editor"
    assert shared["owner"]["email"] == "alice@ajaia.test"
    assert all(d["id"] != doc["id"] for d in bob_list["owned"])

    # Editor can edit; viewer can read but not edit.
    res = client.patch(doc_url, json={"content": "<p>bob was here</p>", "base_version": 1}, headers=bob)
    assert res.status_code == 200
    assert res.json()["updated_by"]["email"] == "bob@ajaia.test"
    assert client.get(doc_url, headers=carol).json()["content"] == "<p>bob was here</p>"
    assert client.patch(doc_url, json={"content": "<p>x</p>", "base_version": 2}, headers=carol).status_code == 403

    # Only the owner can share or delete.
    assert client.post(f"{doc_url}/shares", json={"email": "carol@ajaia.test", "role": "editor"}, headers=bob).status_code == 403
    assert client.delete(doc_url, headers=bob).status_code == 403

    # Revoking removes access immediately.
    bob_id = shared_user_id(client, doc_url, alice, "bob@ajaia.test")
    assert client.delete(f"{doc_url}/shares/{bob_id}", headers=alice).status_code == 200
    assert client.get(doc_url, headers=bob).status_code == 404


def shared_user_id(client, doc_url, headers, email):
    shares = client.get(f"{doc_url}/shares", headers=headers).json()
    return next(s["user"]["id"] for s in shares if s["user"]["email"] == email)


def test_share_errors(client, alice):
    doc = create(client, alice)
    url = f"/api/documents/{doc['id']}/shares"
    assert client.post(url, json={"email": "nobody@ajaia.test"}, headers=alice).status_code == 404
    assert client.post(url, json={"email": "alice@ajaia.test"}, headers=alice).status_code == 400
    assert client.post(url, json={"email": "bob@ajaia.test", "role": "admin"}, headers=alice).status_code == 422


def test_stale_save_is_rejected_not_overwritten(client, alice, bob):
    doc = create(client, alice)
    url = f"/api/documents/{doc['id']}"
    client.post(f"{url}/shares", json={"email": "bob@ajaia.test", "role": "editor"}, headers=alice)

    # Both open version 1. Bob saves first.
    assert client.patch(url, json={"content": "<p>bob</p>", "base_version": 1}, headers=bob).status_code == 200

    # Alice's save is based on the stale version and must not clobber Bob's work.
    res = client.patch(url, json={"content": "<p>alice</p>", "base_version": 1}, headers=alice)
    assert res.status_code == 409
    body = res.json()
    assert "Bob Rivera" in body["detail"]
    assert body["document"]["content"] == "<p>bob</p>"
    assert client.get(url, headers=alice).json()["content"] == "<p>bob</p>"


def test_owner_can_delete(client, alice):
    doc = create(client, alice)
    assert client.delete(f"/api/documents/{doc['id']}", headers=alice).status_code == 204
    assert client.get(f"/api/documents/{doc['id']}", headers=alice).status_code == 404


def test_timestamps_are_timezone_aware(client, alice):
    doc = create(client, alice)
    assert doc["updated_at"].endswith(("Z", "+00:00"))
    listed = client.get("/api/documents", headers=alice).json()["owned"][0]
    assert listed["updated_at"].endswith(("Z", "+00:00"))


def test_list_includes_plain_text_excerpt(client, alice):
    create(client, alice, title="Notes", content="<h1>Notes</h1><p>Hello <strong>world</strong>.</p><ul><li><p>a &amp; b</p></li></ul>")
    owned = client.get("/api/documents", headers=alice).json()["owned"]
    # Leading heading that repeats the title is skipped; inline tags don't add stray spaces.
    assert next(d for d in owned if d["title"] == "Notes")["excerpt"] == "Hello world. a & b"
