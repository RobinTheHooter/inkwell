"""Single place that decides who can do what with a document.

owner  > editor > viewer > (no access)

- owner:  read, edit, rename, share/unshare, delete
- editor: read, edit, rename
- viewer: read only

A user with no access gets a 404 (not 403) so document ids don't leak.
"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .models import Document, DocumentShare, User

RANK = {"viewer": 1, "editor": 2, "owner": 3}


def access_level(db: Session, doc: Document, user: User) -> str | None:
    if doc.owner_id == user.id:
        return "owner"
    share = (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == doc.id, DocumentShare.user_id == user.id)
        .one_or_none()
    )
    return share.role if share else None


def require_access(db: Session, doc_id: int, user: User, minimum: str) -> tuple[Document, str]:
    """Load a document and check the user has at least `minimum` access."""
    doc = db.get(Document, doc_id)
    level = access_level(db, doc, user) if doc else None
    if doc is None or level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    if RANK[level] < RANK[minimum]:
        messages = {
            "editor": "You have view-only access to this document",
            "owner": "Only the document owner can do that",
        }
        raise HTTPException(status.HTTP_403_FORBIDDEN, messages[minimum])
    return doc, level
