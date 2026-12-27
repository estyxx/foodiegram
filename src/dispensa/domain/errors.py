class DispensaError(Exception):
    """Base class for all Dispensa errors."""


class InstagramFetchError(DispensaError):
    """Raised when fetching data from Instagram fails."""


class ExtractionError(DispensaError):
    """Raised when LLM recipe extraction fails or returns invalid data."""


class PromptTemplateError(DispensaError):
    """Raised when a prompt template lacks exactly one caption marker."""


class StorageError(DispensaError):
    """Raised when reading or writing persisted recipes fails."""


class ImageUploadError(DispensaError):
    """Raised when hosting a durable image copy (Cloudinary) fails."""


class ConfigurationError(DispensaError):
    """Raised when a required setting is missing for the requested operation."""


class RecipeNotFoundError(DispensaError):
    """Raised when a write names a recipe code that is not in the library."""


class MealNotFoundError(DispensaError):
    """Raised when a write targets a plan slot that holds no meal."""


class PantryItemNotFoundError(DispensaError):
    """Raised when a write names a pantry item id that is not stored."""


class FoodEntryNotFoundError(DispensaError):
    """Raised when a write names a food-log entry id that is not stored."""


class KitchenNotFoundError(DispensaError):
    """Raised when a write names a kitchen that is not stored."""


class PendingLinkNotFoundError(DispensaError):
    """A capture-queue link was referenced by a code that is not queued."""


class PushSendError(DispensaError):
    """Raised when a Web Push message could not be delivered and may be retried."""


class PushTargetGoneError(DispensaError):
    """Raised when a push subscription no longer exists (expired or revoked)."""


class LinkAlreadyKnownError(DispensaError):
    """A shared link is already a recipe in the library, so it is not queued."""
