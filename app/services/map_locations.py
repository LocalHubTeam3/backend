from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Location


def get_map_locations(db: Session, content_type: str) -> list[Location]:
    return list(
        db.scalars(
            select(Location)
            .where(
                Location.content_type_id == content_type,
                Location.latitude.is_not(None),
                Location.longitude.is_not(None),
            )
            .order_by(Location.id)
        ).all()
    )
