from sqlalchemy.orm import Session

from app import models


def log(db: Session, actor: str, event: str, entity: str,
        entity_id: int | None = None, details: dict | None = None) -> None:
    db.add(models.AuditLog(
        actor=actor, event=event, entity=entity,
        entity_id=entity_id, details=details or {},
    ))
    db.commit()
