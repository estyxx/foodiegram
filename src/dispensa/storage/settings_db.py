from typing import TYPE_CHECKING

from dispensa.domain.kitchens import UserSettings
from dispensa.storage._tables import UserSettingsRow
from dispensa.storage.db import get_session

if TYPE_CHECKING:
    from sqlalchemy import Engine

# The single settings row, until per-user accounts give each person their own.
_ROW_ID = 1


def _to_settings(row: UserSettingsRow) -> UserSettings:
    """Map the settings row to the domain model."""
    return UserSettings(
        current_kitchen_id=row.current_kitchen_id,
        daily_kcal_target=row.daily_kcal_target,
    )


class SettingsRepository:
    """Store for the owner's app preferences (one row)."""

    def __init__(self, engine: Engine) -> None:
        """Bind the repository to a database engine."""
        self._engine = engine

    def get(self) -> UserSettings:
        """Return the stored settings, or the defaults when none are saved yet."""
        with get_session(self._engine) as session:
            row = session.get(UserSettingsRow, _ROW_ID)
            if row is None:
                return UserSettings()
            return _to_settings(row)

    def save(self, settings: UserSettings) -> UserSettings:
        """Store the settings and return them as saved."""
        with get_session(self._engine) as session:
            row = session.get(UserSettingsRow, _ROW_ID) or UserSettingsRow(id=_ROW_ID)
            row.current_kitchen_id = settings.current_kitchen_id
            row.daily_kcal_target = settings.daily_kcal_target
            session.add(row)
            session.commit()
            return _to_settings(row)
