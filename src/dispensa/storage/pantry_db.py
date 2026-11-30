from typing import TYPE_CHECKING

from sqlmodel import col, select

from dispensa.domain.enums import FoodGroup, PantryLocation
from dispensa.domain.pantry import PantryItem
from dispensa.storage._tables import PantryItemRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from sqlalchemy import Engine


def _to_item(row: PantryItemRow) -> PantryItem:
    """Map a pantry row to the domain model."""
    return PantryItem.model_validate(
        {
            "id": row.id,
            "name": row.name,
            "kind": row.kind,
            "location": row.location or PantryLocation.UNKNOWN,
            "food_group": row.food_group or FoodGroup.UNKNOWN,
            "quantity": row.quantity or "",
            "expires": row.expires,
            "running_low": row.running_low,
        },
    )


class PantryRepository:
    """Store for pantry items the kitchen already has."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def list_all(self, *, kitchen_id: int) -> list[PantryItem]:
        """Return the pantry items of one kitchen, ordered by name."""
        with get_session(self._engine) as session:
            rows = session.exec(
                select(PantryItemRow)
                .where(col(PantryItemRow.kitchen_id) == kitchen_id)
                .order_by(col(PantryItemRow.name)),
            ).all()
            return [_to_item(row) for row in rows]

    def ids_everywhere(self) -> set[int]:
        """Return the id of every stored item, whatever kitchen holds it."""
        with get_session(self._engine) as session:
            return {
                item_id
                for item_id in session.exec(select(PantryItemRow.id)).all()
                if item_id is not None
            }

    def get(self, item_id: int) -> PantryItem | None:
        """Return one item by id, from any kitchen, or None."""
        with get_session(self._engine) as session:
            row = session.get(PantryItemRow, item_id)
            return None if row is None else _to_item(row)

    def add(self, item: PantryItem, *, kitchen_id: int) -> PantryItem:
        """Insert a pantry item into a kitchen and return it with its id."""
        with get_session(self._engine) as session:
            row = PantryItemRow(
                kitchen_id=kitchen_id,
                name=item.name,
                kind=item.kind,
                location=item.location.value,
                food_group=item.food_group.value,
                quantity=item.quantity,
                expires=item.expires,
                running_low=item.running_low,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_item(row)

    def update(self, item: PantryItem) -> PantryItem | None:
        """Replace a stored item's fields by its id; None if it does not exist."""
        with get_session(self._engine) as session:
            row = session.get(PantryItemRow, item.id)
            if row is None:
                return None
            row.name = item.name
            row.kind = item.kind
            row.location = item.location.value
            row.food_group = item.food_group.value
            row.quantity = item.quantity
            row.expires = item.expires
            row.running_low = item.running_low
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_item(row)

    def delete(self, item_id: int) -> bool:
        """Delete the pantry item for item_id; return True if it existed."""
        with get_session(self._engine) as session:
            row = session.get(PantryItemRow, item_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True
