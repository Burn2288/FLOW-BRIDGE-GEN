"""Read-only projection of the existing service history; no media storage of its own."""
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

# Both product surfaces use the same R1 labels; the legacy DTO stays compatible.
from .r106_library import grapheme_excerpt, price_label, work_label


@dataclass(frozen=True)
class LibraryItem:
    id: str
    kind: str
    model: str | None
    status: str
    available: bool
    created_at: datetime
    price: str | None
    result_url: str | None
    prompt: str | None

    @classmethod
    def from_history(cls, row: Any):
        return cls(id=str(row['id']), kind=row['kind'], model=row['model_id'],
                   status=row['status'], available=result_url(row) is not None,
                   created_at=row['created_at'],
                   price=str(row['price']) if row['price'] is not None else None,
                   result_url=result_url(row), prompt=row.get('prompt'))

    def as_dict(self):
        return {'id': self.id, 'kind': self.kind, 'model': self.model,
                'status': self.status, 'available': self.available,
                'created_at': self.created_at.isoformat(), 'price': self.price,
                'result_url': self.result_url, 'prompt': self.prompt}


def result_url(row):
    """A result link exists only for a saved, available work of a supported kind."""
    kind = row['kind']
    if row['status'] != 'succeeded' or not row['file_available'] or kind not in ('image', 'video', 'audio', 'chat', 'music'):
        return None
    return f"/api/v1/works/{kind}/{row['id']}"


def project_history(row):
    """Preserve original fields and IDs for the Telegram and Mini App consumers."""
    result = dict(row)
    if not str(result['id']).startswith('image-job:'):
        result['id'] = UUID(str(result['id']))
    result['result_url'] = result_url(row)
    return result
