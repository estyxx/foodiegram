from typing import TYPE_CHECKING

from sqlmodel import col, select, update

from dispensa.domain.errors import KitchenNotFoundError, StorageError
from dispensa.domain.kitchens import HOME_KITCHEN_NAME, Kitchen
from dispensa.storage._tables import KitchenRow, PantryItemRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from sqlalchemy import Engine
    from sqlmodel import Session


def _to_kitchen(row: KitchenRow) -> Kitchen:
    """Map a kitchen row to the domain model."""
    if row.id is None:
        msg = "kitchen row has no id"
        raise StorageError(msg)
    return Kitchen(id=row.id, name=row.name, is_home=row.is_home)


class KitchenRepository:
    """Store for the kitchens a pantry can live in; Home always exists."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def list_all(self) -> list[Kitchen]:
        """Return every kitchen, Home first, then by name."""
        with get_session(self._engine) as session:
            self._ensure_home(session)
            rows = session.exec(
                select(KitchenRow).order_by(
                    col(KitchenRow.is_home).desc(),
                    col(KitchenRow.name),
                ),
            ).all()
            return [_to_kitchen(row) for row in rows]

    def add(self, name: str) -> Kitchen:
        """Insert a kitchen (never home) and return it with its id."""
        with get_session(self._engine) as session:
            row = KitchenRow(name=name, is_home=False)
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_kitchen(row)

    def rename(self, kitchen_id: int, name: str) -> Kitchen:
        """Rename a kitchen; raise KitchenNotFoundError if it is not stored."""
        with get_session(self._engine) as session:
            row = session.get(KitchenRow, kitchen_id)
            if row is None:
                msg = f"Kitchen id {kitchen_id} not found"
                raise KitchenNotFoundError(msg)
            row.name = name
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_kitchen(row)

    def delete_into(self, kitchen_id: int, *, move_to: int) -> None:
        """Move a kitchen's pantry items to move_to, then delete it, in one go."""
        with get_session(self._engine) as session:
            row = session.get(KitchenRow, kitchen_id)
            if row is None:
                msg = f"Kitchen id {kitchen_id} not found"
                raise KitchenNotFoundError(msg)
            session.exec(
                update(PantryItemRow)
                .where(col(PantryItemRow.kitchen_id) == kitchen_id)
                .values(kitchen_id=move_to),
            )
            session.delete(row)
            session.commit()

    @staticmethod
    def _ensure_home(session: Session) -> None:
        """Create the home kitchen if none is stored (a fresh or truncated DB)."""
        home = session.exec(select(KitchenRow).where(col(KitchenRow.is_home))).first()
        if home is None:
            session.add(KitchenRow(name=HOME_KITCHEN_NAME, is_home=True))
            session.commit()
