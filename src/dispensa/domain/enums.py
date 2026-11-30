from enum import StrEnum


class MealType(StrEnum):
    """When a recipe is typically eaten."""

    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"
    DESSERT = "dessert"
    APPETIZER = "appetizer"
    UNKNOWN = "unknown"


class DishType(StrEnum):
    """The kind of dish a recipe produces."""

    SOUP = "soup"
    SALAD = "salad"
    MAIN_COURSE = "main_course"
    SIDE_DISH = "side_dish"
    DESSERT = "dessert"
    BEVERAGE = "beverage"
    BREAD = "bread"
    SAUCE = "sauce"
    SNACK = "snack"
    PASTA = "pasta"
    RISOTTO = "risotto"
    PIZZA = "pizza"
    SANDWICH = "sandwich"
    PASTRY = "pastry"
    UNKNOWN = "unknown"


class MedCategory(StrEnum):
    """Mediterranean protein group — the colour key, the facets, and the balance.

    One vocabulary for all three readings: the LLM assigns these per recipe with
    servings, proteins.py derives plant_protein from protein words when missing,
    and the weekly balance grades every category that has a target.
    """

    FISH = "fish"
    LEGUMES = "legumes"
    PLANT_PROTEIN = "plant_protein"
    POULTRY = "poultry"
    EGGS = "eggs"
    DAIRY = "dairy"
    RED_MEAT = "red_meat"
    PROCESSED_MEAT = "processed_meat"


class ProteinTier(StrEnum):
    """How often a protein group belongs in a Mediterranean week."""

    EAT_FREELY = "eat_freely"
    MODERATE = "moderate"
    OCCASIONAL = "occasional"


class RecipeSource(StrEnum):
    """Where a recipe originated."""

    INSTAGRAM = "instagram"
    MANUAL = "manual"


class Course(StrEnum):
    """Italian meal-structure grouping — Browse shelf order."""

    ANTIPASTO = "antipasto"
    PRIMO = "primo"
    SECONDO = "secondo"
    CONTORNO = "contorno"
    DOLCE = "dolce"
    LIEVITATI = "lievitati"
    COLAZIONE = "colazione"
    OTHER = "other"
    UNKNOWN = "unknown"


class CuisineType(StrEnum):
    """The culinary tradition a recipe belongs to."""

    ITALIAN = "italian"
    ASIAN = "asian"
    KOREAN = "korean"
    MEXICAN = "mexican"
    MEDITERRANEAN = "mediterranean"
    AMERICAN = "american"
    FRENCH = "french"
    FUSION = "fusion"
    OTHER = "other"
    UNKNOWN = "unknown"


class Difficulty(StrEnum):
    """How hard a recipe is to make."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    UNKNOWN = "unknown"


class PantryLocation(StrEnum):
    """Where a pantry item is kept (D31)."""

    FRIDGE = "fridge"
    FREEZER = "freezer"
    PANTRY = "pantry"
    UNKNOWN = "unknown"


class FoodGroup(StrEnum):
    """What kind of thing a pantry item is, for grouping the shelves (D59).

    Orthogonal to PantryLocation: spices are a group, the cupboard is a place.
    """

    SPICES = "spices"
    PASTA = "pasta"
    GRAINS = "grains"
    LEGUMES = "legumes"
    BAKING = "baking"
    OILS_SAUCES = "oils_sauces"
    TINS_JARS = "tins_jars"
    DAIRY_EGGS = "dairy_eggs"
    MEAT_FISH = "meat_fish"
    FRUIT_VEG = "fruit_veg"
    DRINKS = "drinks"
    UNKNOWN = "unknown"


class PendingStatus(StrEnum):
    """Lifecycle of a shared link in the capture queue (D54)."""

    NEW = "new"
    READY = "ready"
    EXTRACTING = "extracting"
    IMPORTED = "imported"
    FAILED = "failed"
    UNKNOWN = "unknown"


class BatchStatus(StrEnum):
    """Lifecycle of an OpenAI extraction batch, tracked in the database."""

    SUBMITTED = "submitted"
    APPLIED = "applied"
    FAILED = "failed"
    UNKNOWN = "unknown"
