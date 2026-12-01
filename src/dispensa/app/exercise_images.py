import logging
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from dispensa.domain.errors import ImageUploadError
from dispensa.exercise_catalog import image_public_id, routine_for

if TYPE_CHECKING:
    from pathlib import Path

    from dispensa.app.ingest import ThumbnailUploader
    from dispensa.domain.exercise_log import ExerciseProgram

# The video-guide export names each still after its video id.
_IMAGE_SUFFIX = ".jpg"

logger = logging.getLogger(__name__)


class ExerciseImageReport(BaseModel):
    """What one upload run did, by exercise id."""

    model_config = ConfigDict(frozen=True)

    uploaded: tuple[str, ...]
    missing: tuple[str, ...]
    failed: tuple[str, ...]


def upload_exercise_images(
    *,
    program: ExerciseProgram,
    folder: Path,
    upload: ThumbnailUploader,
    dry_run: bool,
) -> ExerciseImageReport:
    """Upload each catalog exercise's still from folder; re-running replaces them."""
    uploaded: list[str] = []
    missing: list[str] = []
    failed: list[str] = []
    for category in routine_for(program):
        for exercise in category.exercises:
            if exercise.image is None:
                continue
            path = folder / f"{exercise.image}{_IMAGE_SUFFIX}"
            if not path.is_file():
                missing.append(exercise.id)
                continue
            if dry_run:
                uploaded.append(exercise.id)
                continue
            try:
                upload(
                    shortcode=image_public_id(program=program, image=exercise.image),
                    source_url_or_path=str(path),
                )
            except ImageUploadError:
                logger.exception("exercise image upload failed: %s", exercise.id)
                failed.append(exercise.id)
                continue
            uploaded.append(exercise.id)
    return ExerciseImageReport(
        uploaded=tuple(uploaded),
        missing=tuple(missing),
        failed=tuple(failed),
    )
