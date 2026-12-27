from datetime import date, datetime

from sqlalchemy import JSON, Column, false
from sqlmodel import Field, SQLModel


class RecipeRow(SQLModel, table=True):
    """Canonical mutable recipe row. JSON columns hold list/complex fields."""

    __tablename__ = "recipes"

    code: str = Field(primary_key=True)
    source: str
    pk: str | None = None
    post_url: str | None = None
    caption: str | None = None
    author_username: str | None = None
    # sha256 of the normalized caption; lets `sync ingest` detect a changed
    # caption and re-extract. Nullable until backfilled / set on next save.
    caption_hash: str | None = None

    title: str
    meal_type: str
    dish_type: str
    cuisine_type: str
    difficulty: str
    course: str

    prep_time: str | None = None
    cook_time: str | None = None
    total_time: str | None = None
    time_is_estimated: bool = False
    servings: str | None = None
    base_servings: int | None = None
    temperature: str | None = None
    skill_level: str | None = None

    cloudinary_url: str | None = None
    thumbnail_url: str | None = None

    archived: bool = False
    language: str = "it"
    is_recipe: bool = True
    confidence: float = 1.0
    extracted_at: datetime | None = None
    model_used: str | None = None
    prompt_version: str | None = None

    created_at: datetime
    updated_at: datetime

    ingredients: list[str] = Field(sa_column=Column(JSON))
    instructions: list[str] = Field(sa_column=Column(JSON))
    mediterranean_categories: list[dict[str, object]] = Field(sa_column=Column(JSON))
    proteins: list[str] = Field(sa_column=Column(JSON))
    vegetables: list[str] = Field(sa_column=Column(JSON))
    grains_starches: list[str] = Field(sa_column=Column(JSON))
    herbs_spices: list[str] = Field(sa_column=Column(JSON))
    cooking_methods: list[str] = Field(sa_column=Column(JSON))
    equipment: list[str] = Field(sa_column=Column(JSON))
    texture: list[str] = Field(sa_column=Column(JSON))
    flavor_profile: list[str] = Field(sa_column=Column(JSON))
    dietary_tags: list[str] = Field(sa_column=Column(JSON))
    health_tags: list[str] = Field(sa_column=Column(JSON))
    season: list[str] = Field(sa_column=Column(JSON))
    occasion: list[str] = Field(sa_column=Column(JSON))
    style_tags: list[str] = Field(sa_column=Column(JSON))
    prep_style: list[str] = Field(sa_column=Column(JSON))
    edited_fields: list[str] = Field(sa_column=Column(JSON))
    inspired_by: list[str] = Field(sa_column=Column(JSON))


class ExtractionRow(SQLModel, table=True):
    """Append-only immutable LLM extraction run for one recipe."""

    __tablename__ = "extractions"

    id: int | None = Field(default=None, primary_key=True)
    recipe_code: str = Field(foreign_key="recipes.code", ondelete="CASCADE")
    prompt_version: str
    model: str
    batch_id: str | None = None
    kind: str
    extracted_at: datetime
    payload: dict[str, object] = Field(sa_column=Column(JSON))


class RecipeEmbeddingRow(SQLModel, table=True):
    """One embedding vector per recipe for semantic similarity search."""

    __tablename__ = "recipe_embeddings"

    recipe_code: str = Field(
        primary_key=True,
        foreign_key="recipes.code",
        ondelete="CASCADE",
    )
    model: str
    embedding: list[float] = Field(sa_column=Column(JSON))
    # sha256 of the recipe_document() text this vector was built from; lets
    # `embed --changed` detect a stale embedding. Nullable until backfilled.
    embedding_source_hash: str | None = None
    created_at: datetime
    # Moves on every save, so a process-level vector cache can tell a re-embed
    # (which keeps created_at) from no change. NULL on rows from before it.
    updated_at: datetime | None = None


class WeekPlanRow(SQLModel, table=True):
    """A planned week, keyed by its (Monday) start date."""

    __tablename__ = "week_plans"

    id: int | None = Field(default=None, primary_key=True)
    week_start: date = Field(unique=True)


class PlannedMealRow(SQLModel, table=True):
    """One meal slot within a week plan."""

    __tablename__ = "planned_meals"

    id: int | None = Field(default=None, primary_key=True)
    plan_id: int = Field(foreign_key="week_plans.id", ondelete="CASCADE")
    day: date
    meal: str
    recipe_code: str
    portions: int = 2


class KitchenRow(SQLModel, table=True):
    """A place whose cupboards the pantry tracks; exactly one is home."""

    __tablename__ = "kitchens"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    is_home: bool = False


class UserSettingsRow(SQLModel, table=True):
    """The owner's preferences: one row, id 1, until per-user accounts exist."""

    __tablename__ = "user_settings"

    id: int = Field(default=1, primary_key=True)
    # Removing the kitchen you are in sends you back home (NULL means Home).
    current_kitchen_id: int | None = Field(
        default=None,
        foreign_key="kitchens.id",
        ondelete="SET NULL",
    )
    # NULL until the owner chooses one (D67).
    daily_kcal_target: int | None = None


class PantryItemRow(SQLModel, table=True):
    """A pantry entry: name + staple/fresh + location, quantity, optional expiry."""

    __tablename__ = "pantry_items"

    id: int | None = Field(default=None, primary_key=True)
    # Which kitchen holds it; a kitchen is emptied into Home before it is removed.
    kitchen_id: int = Field(foreign_key="kitchens.id")
    name: str
    kind: str
    # Nullable: rows from before D31 have neither; read back as unknown / "".
    location: str | None = None
    # D59; the migration guessed it for rows that existed before.
    food_group: str = Field(
        default="unknown", sa_column_kwargs={"server_default": "unknown"}
    )
    quantity: str | None = None
    expires: date | None = None
    running_low: bool = Field(
        default=False, sa_column_kwargs={"server_default": false()}
    )


class ExerciseLogRow(SQLModel, table=True):
    """One completed exercise; the same exercise may repeat within a day."""

    __tablename__ = "exercise_log"

    id: int | None = Field(default=None, primary_key=True)
    client_id: str = Field(unique=True)
    exercise_id: str
    exercise: str
    # Rows from before the wrist page are all back exercises.
    program: str = Field(default="back", sa_column_kwargs={"server_default": "back"})
    category: str
    done_on: date = Field(index=True)
    completed_at: datetime


class FoodLogRow(SQLModel, table=True):
    """Something eaten on a local day, with one portion's calories (D67)."""

    __tablename__ = "food_log"

    id: int | None = Field(default=None, primary_key=True)
    day: date = Field(index=True)
    meal: str
    name: str
    portions: float
    kcal_per_portion: int
    is_estimate: bool
    # Not a foreign key: deleting a recipe must not rewrite what was eaten.
    recipe_code: str | None = None


class RecipeCaloriesRow(SQLModel, table=True):
    """One portion's calories for a recipe (D67); apart from the recipe itself.

    Kept out of `recipes` so promote and sync push never touch it.
    """

    __tablename__ = "recipe_calories"

    recipe_code: str = Field(
        primary_key=True,
        foreign_key="recipes.code",
        ondelete="CASCADE",
    )
    kcal_per_portion: int
    is_estimate: bool


class UserStateRow(SQLModel, table=True):
    """Per-recipe app state (favourite / notes), keyed by recipe code."""

    __tablename__ = "user_state"

    recipe_code: str = Field(primary_key=True)
    is_favorite: bool = False
    user_notes: str | None = None
    updated_at: datetime


class TargetRow(SQLModel, table=True):
    """Weekly serving target for one Mediterranean category."""

    __tablename__ = "targets"

    category: str = Field(primary_key=True)
    min_servings: float
    max_servings: float | None = None


class PendingLinkRow(SQLModel, table=True):
    """A shared Instagram link in the capture queue, before it is a recipe."""

    __tablename__ = "pending_links"

    code: str = Field(primary_key=True)
    url: str
    caption: str | None = None
    thumbnail_url: str | None = None
    status: str
    batch_id: str | None = None
    created_at: datetime
    # When the link last became a recipe (import or re-extraction); orders the
    # queue. NULL until then.
    imported_at: datetime | None = None


class TimerAlertRow(SQLModel, table=True):
    """A pending "timer done" Web Push; deleted once sent or dropped (D63)."""

    __tablename__ = "timer_alerts"

    id: str = Field(primary_key=True)
    endpoint: str
    p256dh: str
    auth: str
    title: str
    body: str
    due_at: datetime = Field(index=True)


class ExerciseNudgeRow(SQLModel, table=True):
    """The exercise nudges: one row, id 1, present only while they are on (D64)."""

    __tablename__ = "exercise_nudges"

    id: int = Field(default=1, primary_key=True)
    endpoint: str
    p256dh: str
    auth: str
    time_zone: str
    first_hour: int
    last_hour: int
    next_at: datetime


class BatchRunRow(SQLModel, table=True):
    """A submitted OpenAI extraction batch and the recipe codes it carries."""

    __tablename__ = "batch_runs"

    batch_id: str = Field(primary_key=True)
    prompt_version: str
    status: str
    codes: list[str] = Field(sa_column=Column(JSON))
    submitted_at: datetime
