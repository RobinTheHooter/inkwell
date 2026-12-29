from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .. import config
from ..access import access_level, require_access
from ..auth import current_user
from ..content import ImportError_, excerpt, file_to_html, sanitize_html, title_from_filename
from ..db import get_db
from ..models import Document, DocumentShare, User, utcnow
from ..schemas import (
    DocumentCreate,
    DocumentList,
    DocumentOut,
    DocumentSummary,
    DocumentUpdate,
    ShareIn,
    ShareOut,
    UserOut,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


# ---------- serialization ----------

def _summary(doc: Document, access: str) -> DocumentSummary:
    return DocumentSummary(
        id=doc.id,
        title=doc.title,
        owner=UserOut.model_validate(doc.owner),
        access=access,
        updated_at=doc.updated_at,
        updated_by=UserOut.model_validate(doc.updated_by) if doc.updated_by else None,
        share_count=len(doc.shares),
        excerpt=excerpt(doc.content, doc.title),
    )


def _shares(doc: Document) -> list[ShareOut]:
    return [
        ShareOut(user=UserOut.model_validate(s.user), role=s.role, created_at=s.created_at)
        for s in sorted(doc.shares, key=lambda s: s.user.name)
    ]


def _full(doc: Document, access: str) -> DocumentOut:
    return DocumentOut(
        **_summary(doc, access).model_dump(),
        content=doc.content,
        version=doc.version,
        created_at=doc.created_at,
        source_filename=doc.source_filename,
        shares=_shares(doc),
    )


# ---------- documents ----------

@router.get("", response_model=DocumentList)
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned = (
        db.query(Document).filter(Document.owner_id == user.id).order_by(Document.updated_at.desc()).all()
    )
    shared_rows = (
        db.query(Document, DocumentShare.role)
        .join(DocumentShare, DocumentShare.document_id == Document.id)
        .filter(DocumentShare.user_id == user.id)
        .order_by(Document.updated_at.desc())
        .all()
    )
    return DocumentList(
        owned=[_summary(d, "owner") for d in owned],
        shared=[_summary(d, role) for d, role in shared_rows],
    )


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document(body: DocumentCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = Document(
        title=body.title or "Untitled document",
        content=sanitize_html(body.content or ""),
        owner_id=user.id,
        updated_by_id=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _full(doc, "owner")


@router.post("/import", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def import_document(
    file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Upload a .txt, .md or .docx file and turn it into a new editable document."""
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Files must be 2 MB or smaller")
    filename = file.filename or "upload.txt"
    try:
        content = file_to_html(filename, data)
    except ImportError_ as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))

    if len(content) > config.MAX_CONTENT_CHARS:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "That file has too much content to import")

    doc = Document(
        title=title_from_filename(filename),
        content=content,
        owner_id=user.id,
        updated_by_id=user.id,
        source_filename=filename[:255],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _full(doc, "owner")


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc, level = require_access(db, doc_id, user, "viewer")
    return _full(doc, level)


@router.patch("/{doc_id}", response_model=DocumentOut)
def update_document(
    doc_id: int, body: DocumentUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    doc, level = require_access(db, doc_id, user, "editor")

    # Optimistic concurrency: reject saves based on a stale copy instead of silently
    # overwriting someone else's changes. The client shows a "reload" prompt.
    if body.base_version != doc.version:
        name = doc.updated_by.name if doc.updated_by else "Someone"
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": f"{name} changed this document after you opened it.",
                "document": _full(doc, level).model_dump(mode="json"),
            },
        )

    changed = False
    if body.title is not None and body.title != doc.title:
        doc.title = body.title
        changed = True
    if body.content is not None:
        content = sanitize_html(body.content)
        if content != doc.content:
            doc.content = content
            changed = True

    if changed:
        doc.version += 1
        doc.updated_at = utcnow()
        doc.updated_by_id = user.id
        db.commit()
        db.refresh(doc)
    return _full(doc, level)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc, _ = require_access(db, doc_id, user, "owner")
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- sharing ----------

@router.get("/{doc_id}/shares", response_model=list[ShareOut])
def list_shares(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc, _ = require_access(db, doc_id, user, "viewer")
    return _shares(doc)


@router.post("/{doc_id}/shares", response_model=list[ShareOut])
def share_document(
    doc_id: int, body: ShareIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Grant (or change) another user's access. Re-sharing updates the role."""
    doc, _ = require_access(db, doc_id, user, "owner")
    target = db.query(User).filter(User.email == body.email.strip().lower()).one_or_none()
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No user with email {body.email.strip()}")
    if target.id == doc.owner_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The owner already has full access")

    existing = next((s for s in doc.shares if s.user_id == target.id), None)
    if existing:
        existing.role = body.role
    else:
        doc.shares.append(DocumentShare(user_id=target.id, role=body.role))
    db.commit()
    db.refresh(doc)
    return _shares(doc)


@router.delete("/{doc_id}/shares/{user_id}", response_model=list[ShareOut])
def revoke_share(doc_id: int, user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc, _ = require_access(db, doc_id, user, "owner")
    share = next((s for s in doc.shares if s.user_id == user_id), None)
    if share is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That user doesn't have access")
    doc.shares.remove(share)
    db.commit()
    db.refresh(doc)
    return _shares(doc)
