"""SQLAlchemy 2.0 ORM 数据模型聚合包。

导入全部实体模型确保 ``Base.metadata`` 完整注册, 供 Alembic 单轨迁移与业务层复用。
"""

from __future__ import annotations

from app.models.admin import (
    AdminDepartment,
    AdminPermission,
    AdminRole,
    AdminUser,
    AuditLog,
    admin_role_permissions,
    admin_user_roles,
)
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.character import (
    Character,
    CharacterComment,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.chat import (
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.models.llm import LLMModel, LLMProvider
from app.models.mod import ModItem, UserActiveMod, UserModPurchase
from app.models.tavern import TavernPreset
from app.models.user import (
    DailyCheckin,
    RefreshToken,
    User,
    UserProfile,
    UserWallet,
    WalletTransaction,
)
from app.models.world_book import WORLDBOOK_EMBEDDING_DIM, WorldBook, WorldBookEntry

__all__ = [
    "WORLDBOOK_EMBEDDING_DIM",
    "AdminDepartment",
    "AdminPermission",
    "AdminRole",
    "AdminUser",
    "AuditLog",
    "Base",
    "Character",
    "CharacterComment",
    "CharacterFollow",
    "CharacterInteraction",
    "CharacterMetrics",
    "ChatControlPanel",
    "ChatMessage",
    "ChatNarrativeState",
    "ChatSession",
    "DailyCheckin",
    "LLMModel",
    "LLMProvider",
    "ModItem",
    "RefreshToken",
    "StoryBranch",
    "TavernPreset",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "User",
    "UserActiveMod",
    "UserModPurchase",
    "UserProfile",
    "UserWallet",
    "WalletTransaction",
    "WorldBook",
    "WorldBookEntry",
    "admin_role_permissions",
    "admin_user_roles",
]
