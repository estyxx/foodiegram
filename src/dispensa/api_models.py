from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from dispensa.domain.enums import Difficulty, FoodGroup, PantryLocation
from dispensa.domain.exercise_log import ExerciseCategory, ExerciseProgram
from dispensa.domain.exercise_nudges import NudgeHours
from dispensa.domain.models import CategoryServing, ExtractedCategoryServing, Recipe
from dispensa.domain.proteins import category_servings_for, facets_for

# Longest caption snippet surfaced as a card description; the card clamps to two
# lines, so this only bounds payload size (the full caption stays on the detail).
_SNIPPET_MAX = 180


def _snippet(caption: str | None) -> str | None:
    """Return a single-line caption snippet for card descriptions, or None."""
    if not caption:
        return None
    text = " ".join(caption.split())
    if not text:
        return None
    if len(text) <= _SNIPPET_MAX:
        return text
    return text[:_SNIPPET_MAX].rstrip() + "\u2026"


class CategoryServingSummary(BaseModel):
    """Servings one recipe adds to one category, as the weekly balance counts them."""

    model_config = ConfigDict(frozen=True)

    category: str
    servings: float


class RecipeSummary(BaseModel):
    """Lightweight recipe representation for list views."""

    model_config = ConfigDict(frozen=True)

    code: str
    title: str | None
    description: str | None
    author_username: str | None
    cuisine_type: str
    meal_type: str
    dish_type: str
    difficulty: str
    total_time: str | None
    base_servings: int | None
    dietary_tags: list[str]
    proteins: list[str]
    mediterranean_categories: list[str]
    # The weights behind the plan's half-portion chips (e.g. 0.5 legumes).
    category_servings: list[CategoryServingSummary]
    thumbnail_url: str | None
    cloudinary_url: str | None
    is_favorite: bool
    has_ingredients: bool
    has_instructions: bool
    score: float | None = None

    @classmethod
    def from_recipe(
        cls,
        recipe: Recipe,
        *,
        is_favorite: bool = False,
        score: float | None = None,
    ) -> RecipeSummary:
        """Build a RecipeSummary from a Recipe, with favourite state applied."""
        return cls(
            code=recipe.code,
            title=recipe.title,
            description=_snippet(recipe.caption),
            author_username=recipe.author_username,
            cuisine_type=recipe.cuisine_type,
            meal_type=recipe.meal_type,
            dish_type=recipe.dish_type,
            difficulty=recipe.difficulty,
            total_time=recipe.total_time,
            base_servings=recipe.base_servings,
            dietary_tags=recipe.dietary_tags,
            proteins=recipe.proteins,
            mediterranean_categories=sorted(
                {cat.category.value for cat in recipe.mediterranean_categories},
            ),
            category_servings=[
                CategoryServingSummary(category=category.value, servings=servings)
                for category, servings in category_servings_for(recipe).items()
            ],
            thumbnail_url=recipe.thumbnail_url,
            cloudinary_url=recipe.cloudinary_url,
            is_favorite=is_favorite,
            has_ingredients=bool(recipe.ingredients),
            has_instructions=bool(recipe.instructions),
            score=score,
        )


class RecipeIndexEntry(RecipeSummary):
    """A slim recipe plus the server-derived fields Browse filters on locally (D27).

    facets, is_complete and search_text are computed here so the browser never
    re-derives a domain rule: it only compares, intersects and substring-matches.
    """

    is_recipe: bool
    is_complete: bool
    facets: list[str]
    # Lowercased title, ingredient lines and caption, newline-joined: the text
    # the server's lexical search (q and ingredient chips) matches against.
    search_text: str

    @classmethod
    def from_recipe_for_index(
        cls,
        recipe: Recipe,
        *,
        is_favorite: bool,
    ) -> RecipeIndexEntry:
        """Build the index entry for recipe with its favourite state applied."""
        summary = RecipeSummary.from_recipe(recipe, is_favorite=is_favorite)
        return cls.model_validate(
            {
                **summary.model_dump(),
                "is_recipe": recipe.is_recipe,
                "is_complete": recipe.is_complete,
                "facets": sorted(category.value for category in facets_for(recipe)),
                "search_text": "\n".join(
                    [recipe.title or "", *recipe.ingredients, recipe.caption or ""],
                ).lower(),
            },
        )


class RecipeIndex(BaseModel):
    """Everything Browse needs to search and count locally, fetched once per session."""

    model_config = ConfigDict(frozen=True)

    recipes: list[RecipeIndexEntry]
    # Cross-language synonym groups (domain/synonyms.py), lowercased.
    synonyms: list[list[str]]


class RecipeCounts(BaseModel):
    """The three Browse segment totals under the current facets.

    Nested, widest last: every complete recipe is a recipe, and every recipe is
    a save. The gap between complete and recipes is the re-extraction backlog.
    """

    model_config = ConfigDict(frozen=True)

    complete: int
    recipes: int
    all_saves: int


class RecipeDetail(Recipe):
    """Full recipe response for single-recipe API endpoints.

    Carries per-user app state (favourite, notes) resolved from user_state at
    the API boundary; the domain Recipe stays free of app state.
    """

    is_favorite: bool = False
    user_notes: str | None = None


class ScaledIngredient(BaseModel):
    """One ingredient with its original and scaled text."""

    model_config = ConfigDict(frozen=True)

    raw_text: str
    scaled_text: str
    factor: float


class ScaleResult(BaseModel):
    """Response for the /recipes/{code}/scale endpoint."""

    model_config = ConfigDict(frozen=True)

    code: str
    factor: float
    base_servings: int | None
    scaled_servings: float | None
    ingredients: list[ScaledIngredient]


class RecipeCreate(BaseModel):
    """POST body for /recipes: a hand-authored draft saved as a MANUAL recipe.

    Shaped like the extractor's output but with only title/ingredients/
    instructions required; classifications and Mediterranean categories are
    optional. inspired_by may point at is_recipe=false posts (D24).
    """

    model_config = ConfigDict(extra="forbid")

    title: str
    ingredients: list[str]
    instructions: list[str]
    summary: str = ""
    mediterranean_categories: list[ExtractedCategoryServing] = Field(
        default_factory=list,
    )
    inspired_by: list[str] = Field(default_factory=list)
    meal_type: str = "unknown"
    dish_type: str = "unknown"
    cuisine_type: str = "unknown"
    difficulty: str = "unknown"
    course: str = "unknown"


class RecipeUpdate(BaseModel):
    """PATCH body for /recipes/{code}. Only provided fields are applied."""

    model_config = ConfigDict(extra="forbid")

    user_notes: str | None = None
    is_favorite: bool | None = None
    base_servings: int | None = None
    title: str | None = None
    ingredients: list[str] | None = None
    instructions: list[str] | None = None
    summary: str | None = None
    prep_time: str | None = None
    cook_time: str | None = None
    total_time: str | None = None
    difficulty: Difficulty | None = None
    mediterranean_categories: list[CategoryServing] | None = None
    archived: bool | None = None
    language: str | None = None


class PlannedMealOut(BaseModel):
    """One dish in a meal slot of the plan response."""

    model_config = ConfigDict(frozen=True)

    id: int | None
    day: date
    meal: str
    recipe_code: str
    portions: int


class CategoryStatusOut(BaseModel):
    """One category's planned servings against its target, flattened for the FE."""

    model_config = ConfigDict(frozen=True)

    category: str
    planned: float
    min_servings: float
    max_servings: float | None
    state: str


class GapSuggestion(BaseModel):
    """Suggested recipes to fill one under-target category."""

    model_config = ConfigDict(frozen=True)

    category: str
    recipes: list[RecipeSummary]


class PlanResponse(BaseModel):
    """Plan + balance + suggestions in one payload; the FE does no balance math."""

    model_config = ConfigDict(frozen=True)

    week_start: date
    meals: list[PlannedMealOut]
    balance: list[CategoryStatusOut]
    oily_fish: float
    suggestions: list[GapSuggestion]


class MealCreate(BaseModel):
    """POST body adding a dish to a (day, meal) slot; one recipe per slot once."""

    model_config = ConfigDict(extra="forbid")

    day: date
    meal: Literal["lunch", "dinner"]
    recipe_code: str
    portions: int = 2


class MealUpdate(BaseModel):
    """PUT body swapping the recipe or portions of one planned dish, by id."""

    model_config = ConfigDict(extra="forbid")

    recipe_code: str
    portions: int = 2


class MealMove(BaseModel):
    """POST body moving one planned dish to (day, slot); day may be in any week."""

    model_config = ConfigDict(extra="forbid")

    day: date
    meal: Literal["lunch", "dinner"]


class PantryItemOut(BaseModel):
    """A pantry item in API responses."""

    model_config = ConfigDict(frozen=True)

    id: int | None
    name: str
    kind: str
    location: str
    food_group: str
    quantity: str
    expires: date | None
    running_low: bool


class PantryGuessOut(BaseModel):
    """The group and place a new item's name suggests, before it is saved."""

    model_config = ConfigDict(frozen=True)

    food_group: str
    location: str


class KitchenOut(BaseModel):
    """A kitchen in API responses, with whether the owner is in it now."""

    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    is_home: bool
    is_current: bool


class KitchenCreate(BaseModel):
    """POST body to add a kitchen, or PATCH body to rename one."""

    model_config = ConfigDict(extra="forbid")

    name: str


class SettingsOut(BaseModel):
    """The owner's preferences: where they are now, and every kitchen."""

    model_config = ConfigDict(frozen=True)

    current_kitchen_id: int
    kitchens: list[KitchenOut]


class SettingsUpdate(BaseModel):
    """PATCH body for settings; only the fields set are applied."""

    model_config = ConfigDict(extra="forbid")

    current_kitchen_id: int | None = None


class PantryItemCreate(BaseModel):
    """POST body to add a pantry item."""

    model_config = ConfigDict(extra="forbid")

    name: str
    kind: Literal["staple", "fresh"]
    # Left out: guessed from the name (group) and the group (place), D59.
    location: PantryLocation | None = None
    food_group: FoodGroup | None = None
    quantity: str = ""
    expires: date | None = None


class PantryItemUpdate(BaseModel):
    """PATCH body for a pantry item; only the fields set are applied.

    Changing location moves the item to another section.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    kind: Literal["staple", "fresh"] | None = None
    location: PantryLocation | None = None
    food_group: FoodGroup | None = None
    quantity: str | None = None
    expires: date | None = None
    running_low: bool | None = None


class PantryItemEdit(BaseModel):
    """One MCP pantry edit: the item's id and only the fields to change."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str | None = None
    kind: Literal["staple", "fresh"] | None = None
    location: PantryLocation | None = None
    food_group: FoodGroup | None = None
    quantity: str | None = None
    expires: date | None = None
    running_low: bool | None = None


class ExerciseLogCreate(BaseModel):
    """POST body to log one completed exercise."""

    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(min_length=1, max_length=64)
    exercise_id: str = Field(min_length=1, max_length=120)
    exercise: str = Field(min_length=1, max_length=120)
    # Defaults to back: taps queued offline by the page before the wrist page
    # existed carry no program, and they were all back exercises.
    program: ExerciseProgram = ExerciseProgram.BACK
    category: ExerciseCategory
    done_on: date
    completed_at: AwareDatetime


class ExerciseLogOut(BaseModel):
    """A logged exercise completion in API responses."""

    model_config = ConfigDict(frozen=True)

    id: int | None
    client_id: str
    exercise_id: str
    exercise: str
    program: str
    category: str
    done_on: date
    completed_at: datetime


class TargetOut(BaseModel):
    """A weekly category target in API responses."""

    model_config = ConfigDict(frozen=True)

    category: str
    min_servings: float
    max_servings: float | None


class TargetIn(BaseModel):
    """One target inside a PUT /targets body."""

    model_config = ConfigDict(extra="forbid")

    category: str
    min_servings: float
    max_servings: float | None = None


class TargetsUpdate(BaseModel):
    """PUT body replacing the weekly targets."""

    model_config = ConfigDict(extra="forbid")

    targets: list[TargetIn]


class ShoppingItemOut(BaseModel):
    """A needed ingredient with the raw lines it came from."""

    model_config = ConfigDict(frozen=True)

    name: str
    raw_lines: list[str]
    running_low: bool


class AisleGroupOut(BaseModel):
    """Shopping items grouped by aisle."""

    model_config = ConfigDict(frozen=True)

    aisle: str
    items: list[ShoppingItemOut]


class PendingLinkOut(BaseModel):
    """A capture-queue link in API responses."""

    model_config = ConfigDict(frozen=True)

    code: str
    url: str
    caption: str | None
    thumbnail_url: str | None
    status: str
    created_at: datetime
    imported_at: datetime | None = None
    # What the caption lookup found, on the response that ran one: found,
    # no_caption, login_wall, rate_limited, not_found or failed.
    caption_lookup: str | None = None


class QueueLinkCreate(BaseModel):
    """POST body to queue a shared Instagram URL, with its caption if known."""

    model_config = ConfigDict(extra="forbid")

    url: str
    # Optional: a caption the sender already has (a share sheet, a paste). When
    # absent the server reads it from the public post.
    caption: str | None = None
    # False queues the link without asking Instagram, for when it has just
    # refused: the caption is read later, in one go.
    read_caption: bool = True


class QueueCaption(BaseModel):
    """PATCH body: the caption pasted onto a queued link."""

    model_config = ConfigDict(extra="forbid")

    caption: str


class QueueExtractResult(BaseModel):
    """How many links a launch submitted, or a finished batch imported."""

    model_config = ConfigDict(frozen=True)

    count: int


class PushKeys(BaseModel):
    """The encryption keys of a browser push subscription."""

    model_config = ConfigDict(extra="ignore")

    p256dh: str
    auth: str


class PushSubscriptionIn(BaseModel):
    """A browser's PushSubscription.toJSON(), as the service worker hands it over."""

    model_config = ConfigDict(extra="ignore")

    endpoint: str = Field(pattern=r"^https://")
    keys: PushKeys


class TimerAlertIn(BaseModel):
    """PUT body: ring this subscription when the timer has `seconds` left to run."""

    model_config = ConfigDict(extra="forbid")

    subscription: PushSubscriptionIn
    label: str = Field(min_length=1, max_length=120)
    seconds: float = Field(gt=0, le=24 * 60 * 60)


class PushKeyOut(BaseModel):
    """The VAPID public key a browser subscribes with."""

    public_key: str


class SendDueOut(BaseModel):
    """What one pass over the due timer alerts did."""

    sent: int
    dropped: int
    retrying: int


class NudgesIn(BaseModel):
    """PUT body: send exercise nudges to this subscription."""

    model_config = ConfigDict(extra="forbid")

    subscription: PushSubscriptionIn
    time_zone: str = Field(min_length=1, max_length=64)
    hours: NudgeHours = NudgeHours()


class NudgeHoursIn(BaseModel):
    """PUT body: the local hours nudges may arrive in."""

    model_config = ConfigDict(extra="forbid")

    hours: NudgeHours


class NudgesOut(BaseModel):
    """Whether exercise nudges are on, and their hours."""

    on: bool
    first_hour: int
    last_hour: int
    per_day: int


class ExerciseCardOut(BaseModel):
    """One exercise to do now, and the days already moved this week."""

    key: str
    program: ExerciseProgram
    category: ExerciseCategory
    exercise_id: str
    exercise: str
    reps: str
    tip: str
    image_url: str | None
    active_days: tuple[date, ...]
