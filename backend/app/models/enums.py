from enum import Enum


def enum_values(enum_class: type[Enum]) -> list[str]:
    return [member.value for member in enum_class]


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class Locale(str, Enum):
    VI = "vi"
    EN = "en"


class PostType(str, Enum):
    LOST = "lost"
    FOUND = "found"


class PostCategory(str, Enum):
    STUDENT_CARD = "student_card"
    WALLET = "wallet"
    PHONE = "phone"
    KEY = "key"
    ELECTRONICS = "electronics"
    VEHICLE_RELATED = "vehicle_related"
    OTHER = "other"


class PostStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETURNED = "returned"
    HIDDEN = "hidden"
    EXPIRED = "expired"


class ReportReason(str, Enum):
    SPAM = "spam"
    ABUSIVE = "abusive"
    PRIVACY = "privacy"
    DUPLICATE = "duplicate"
    OTHER = "other"


class ReportStatus(str, Enum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"
    ACTIONED = "actioned"


class BackgroundJobType(str, Enum):
    SANITIZE_PREVIEW = "sanitize_preview"
    EXPIRY_CHECK = "expiry_check"
    MAINTENANCE = "maintenance"


class BackgroundJobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ImageScope(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    CHAT = "chat"
