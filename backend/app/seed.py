"""Seed demo users and a couple of documents (idempotent)."""

from sqlalchemy.orm import Session

from .models import Document, DocumentShare, User

DEMO_USERS = [
    ("alice@ajaia.test", "Alice Chen", "#4f46e5"),
    ("bob@ajaia.test", "Bob Rivera", "#0891b2"),
    ("carol@ajaia.test", "Carol Okafor", "#c2410c"),
]

WELCOME_HTML = (
    "<h1>Welcome to Inkwell</h1>"
    "<p>This document is <strong>owned by Alice</strong> and shared with Bob as an "
    "<em>editor</em> and Carol as a <u>viewer</u>.</p>"
    "<h2>Things to try</h2>"
    "<ul><li>Format text with the toolbar or Ctrl+B / Ctrl+I / Ctrl+U</li>"
    "<li>Rename the document by clicking its title</li>"
    "<li>Open <strong>Share</strong> to grant or revoke access</li></ul>"
    "<ol><li>Sign in as Bob to edit this as a collaborator</li>"
    "<li>Sign in as Carol to see the read-only view</li></ol>"
)


def seed(db: Session) -> None:
    users = {}
    for email, name, color in DEMO_USERS:
        user = db.query(User).filter_by(email=email).one_or_none()
        if user is None:
            user = User(email=email, name=name, color=color)
            db.add(user)
        users[email] = user
    db.flush()

    if db.query(Document).count() == 0:
        alice, bob, carol = (users[e] for e, _, _ in DEMO_USERS)
        welcome = Document(title="Welcome to Inkwell", content=WELCOME_HTML, owner_id=alice.id)
        db.add(welcome)
        db.add(
            Document(
                title="Bob's meeting notes",
                content="<h2>Weekly sync</h2><ul><li>Ship the editor MVP</li><li>Review sharing UX</li></ul>",
                owner_id=bob.id,
            )
        )
        db.flush()
        db.add_all(
            [
                DocumentShare(document_id=welcome.id, user_id=bob.id, role="editor"),
                DocumentShare(document_id=welcome.id, user_id=carol.id, role="viewer"),
            ]
        )
    db.commit()
