"""Offset pagination helper for SQLAlchemy select() statements."""
from flask import request
from sqlalchemy import func, select

from ..extensions import db

MAX_PER_PAGE = 100


def page_args(default_per_page: int = 25) -> tuple[int, int]:
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1
    try:
        per_page = int(request.args.get("per_page", default_per_page))
    except ValueError:
        per_page = default_per_page
    return page, min(max(1, per_page), MAX_PER_PAGE)


def paginate(stmt, serializer, default_per_page: int = 25) -> dict:
    page, per_page = page_args(default_per_page)
    total = db.session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.session.scalars(stmt.limit(per_page).offset((page - 1) * per_page)).unique().all()
    return {
        "items": [serializer(r) for r in rows],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total or 0,
            "pages": max(1, -(-(total or 0) // per_page)),
        },
    }
