"""Mod 广场、付费购买凭证、安全正则与用户激活优先级矩阵强类型 Schema。

Usage:
    from app.schemas.mod import (
        ActiveModMatrixData,
        ActiveModPatchSummary,
        ModCreateRequest,
        ModItemData,
        ModPurchaseData,
    )
"""

from __future__ import annotations

import importlib
import uuid
from datetime import datetime
from typing import Any, Final, Literal, Protocol, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _RegexModule(Protocol):
    """第三方 ``regex`` 模块最小编译协议。"""

    IGNORECASE: int
    MULTILINE: int
    DOTALL: int
    error: type[Exception]

    def compile(self, pattern: str, flags: int = 0) -> object: ...


_regex: _RegexModule = cast(_RegexModule, importlib.import_module("regex"))
_REGEX_ERROR: type[Exception] = _regex.error

ModCategory = Literal["gameplay", "writing", "state_engine", "world", "ui"]
ModCurrency = Literal["star", "moon"]
ModStatus = Literal["draft", "published", "private", "banned"]
CreatorModStatus = Literal["draft", "published", "private"]
ModPatchAnchor = Literal[
    "system_head",
    "before_char",
    "after_char",
    "post_history",
    "output_style",
]
ModRegexScope = Literal["input", "output", "both"]

SUPPORTED_MOD_ANCHORS: Final[tuple[ModPatchAnchor, ...]] = (
    "system_head",
    "before_char",
    "after_char",
    "post_history",
    "output_style",
)
_ALLOWED_ICON_PREFIXES: Final[tuple[str, ...]] = ("/", "http://", "https://")
_ALLOWED_REGEX_FLAGS: Final[frozenset[str]] = frozenset({"i", "m", "s"})
_VALID_ANCHORS: Final[frozenset[str]] = frozenset(SUPPORTED_MOD_ANCHORS)
_VALID_SCOPES: Final[frozenset[str]] = frozenset({"input", "output", "both"})
_MAX_REGEX_PATTERN_LEN: Final[int] = 500


def validate_safe_regex_pattern(pattern: str, flags: str = "") -> tuple[str, str]:
    """校验 Mod 正则规则语法与受控标志位, 拦截非法或高风险模式。"""
    cleaned_pattern = pattern.strip()
    if not cleaned_pattern or len(cleaned_pattern) > _MAX_REGEX_PATTERN_LEN:
        msg = f"正则表达式长度必须在 1 至 {_MAX_REGEX_PATTERN_LEN} 字符之间"
        raise ValueError(msg)

    normalized_flags = "".join(sorted({ch.lower() for ch in flags.strip()}))
    invalid_flags = [ch for ch in normalized_flags if ch not in _ALLOWED_REGEX_FLAGS]
    if invalid_flags:
        msg = f"正则标志仅允许 i/m/s, 发现非法标志: {''.join(invalid_flags)}"
        raise ValueError(msg)

    flag_bits = 0
    if "i" in normalized_flags:
        flag_bits |= _regex.IGNORECASE
    if "m" in normalized_flags:
        flag_bits |= _regex.MULTILINE
    if "s" in normalized_flags:
        flag_bits |= _regex.DOTALL

    try:
        _regex.compile(cleaned_pattern, flag_bits)
    except _REGEX_ERROR as exc:
        msg = f"正则表达式语法非法: {exc}"
        raise ValueError(msg) from exc
    return cleaned_pattern, normalized_flags


class ModPromptPatch(BaseModel):
    """Mod 多锚点提示词补丁条目。"""

    anchor: ModPatchAnchor = Field(default="after_char", description="提示词注入锚点位置")
    content: str = Field(..., min_length=1, max_length=16000, description="补丁正文内容")
    enabled: bool = Field(default=True, description="该补丁条目是否启用")

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value: object) -> object:
        """去除首尾空白并拒绝空白补丁。"""
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                msg = "补丁正文不能为空白字符"
                raise ValueError(msg)
            return cleaned
        return value


class ModRegexRule(BaseModel):
    """Mod 附带的受控安全正则脚本条目。"""

    name: str = Field(default="", max_length=120, description="规则名称")
    pattern: str = Field(..., min_length=1, max_length=_MAX_REGEX_PATTERN_LEN, description="正则")
    replacement: str = Field(default="", max_length=2000, description="替换内容")
    scope: ModRegexScope = Field(default="output", description="生效范围 (input / output / both)")
    flags: str = Field(default="", max_length=16, description="受控正则标志位 (仅 i/m/s)")
    enabled: bool = Field(default=True, description="规则是否启用")

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        """去除名称首尾空白。"""
        return value.strip() if isinstance(value, str) else value

    @field_validator("flags", mode="before")
    @classmethod
    def normalize_flags(cls, value: object) -> str:
        """规整标志字符串。"""
        return value.strip().lower() if isinstance(value, str) else ""

    def model_post_init(self, _context: Any) -> None:
        """编译校验正则语法与允许标志位。"""
        cleaned_pattern, normalized_flags = validate_safe_regex_pattern(self.pattern, self.flags)
        object.__setattr__(self, "pattern", cleaned_pattern)
        object.__setattr__(self, "flags", normalized_flags)


class ActiveModPatchSummary(BaseModel):
    """当前用户有效激活 Mod 聚合后的多锚点补丁、安全正则与默认变量快照。"""

    active_mod_ids: list[str] = Field(
        default_factory=list,
        description="按 priority_order 升序排列的有效激活 Mod ID 列表",
    )
    patches_by_anchor: dict[str, list[str]] = Field(
        default_factory=dict,
        description="按提示词锚点聚合的补丁正文列表",
    )
    regex_rules: list[dict[str, Any]] = Field(
        default_factory=list,
        description="按优先级聚合的受控安全正则规则列表",
    )
    default_variables: dict[str, Any] = Field(
        default_factory=dict,
        description="按优先级合并后的默认主控变量覆写字典",
    )


class ModItemData(BaseModel):
    """Mod 广场与详情统一强类型响应模型 (含当前用户购买与激活态)。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Mod 唯一 ID")
    creator_id: uuid.UUID = Field(..., description="创作者用户 ID")
    name: str = Field(..., description="Mod 名称")
    summary: str = Field(default="", description="一句话简介")
    description: str = Field(default="", description="详细玩法与机制说明")
    category: ModCategory = Field(..., description="Mod 分类")
    icon_url: str = Field(default="", description="图标受控代理路径或 URL")
    price_currency: ModCurrency = Field(..., description="定价币种 (star / moon)")
    price_amount: int = Field(..., ge=0, description="定价金额 (0 表示免费)")
    prompt_patch_count: int = Field(default=0, ge=0, description="提示词补丁条目数")
    prompt_patches: list[ModPromptPatch] = Field(
        default_factory=list,
        description="多锚点提示词补丁列表 (未购付费 Mod 对非创作者脱敏为空)",
    )
    regex_rules: list[ModRegexRule] = Field(
        default_factory=list,
        description="受控安全正则列表 (未购付费 Mod 对非创作者脱敏为空)",
    )
    default_variables: dict[str, Any] = Field(
        default_factory=dict,
        description="默认主控变量覆写 (未购付费 Mod 对非创作者脱敏为空)",
    )
    version: str = Field(..., description="Mod 版本号")
    status: ModStatus = Field(..., description="发布状态")
    install_count: int = Field(..., ge=0, description="累计装配用户数")
    is_purchased: bool = Field(default=False, description="当前用户是否已拥有使用权")
    is_active: bool = Field(default=False, description="当前用户是否已启用该 Mod")
    priority_order: int | None = Field(default=None, description="当前用户装配优先级权重")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="更新时间 (UTC)")


class ModCreateRequest(BaseModel):
    """创建叙事 Mod 请求体。"""

    name: str = Field(..., min_length=1, max_length=120, description="Mod 名称")
    summary: str = Field(default="", max_length=300, description="一句话简介")
    description: str = Field(default="", max_length=8000, description="详细玩法说明")
    category: ModCategory = Field(default="gameplay", description="模组分类")
    icon_url: str = Field(default="", max_length=1024, description="图标受控代理路径或 URL")
    price_currency: ModCurrency = Field(default="star", description="定价币种")
    price_amount: int = Field(default=0, ge=0, le=1_000_000, description="定价金额 (0 为免费)")
    prompt_patches: list[ModPromptPatch] = Field(
        default_factory=list,
        max_length=50,
        description="多锚点提示词补丁列表",
    )
    regex_rules: list[ModRegexRule] = Field(
        default_factory=list,
        max_length=30,
        description="受控安全正则列表",
    )
    default_variables: dict[str, Any] = Field(
        default_factory=dict,
        description="默认主控变量覆写字典",
    )
    version: str = Field(default="1.0.0", min_length=1, max_length=32, description="版本号")
    status: CreatorModStatus = Field(default="draft", description="初始发布状态")

    @field_validator("name", "version", mode="before")
    @classmethod
    def normalize_required_text(cls, value: object) -> object:
        """去除必填文本首尾空白。"""
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                msg = "字段不能为空白字符"
                raise ValueError(msg)
            return cleaned
        return value

    @field_validator("summary", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        """去除简介与描述首尾空白。"""
        return value.strip() if isinstance(value, str) else value

    @field_validator("icon_url", mode="before")
    @classmethod
    def validate_icon_url(cls, value: object) -> object:
        """限制图标地址仅允许空串、站内路径或 HTTP(S) 链接。"""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            return ""
        if not cleaned.startswith(_ALLOWED_ICON_PREFIXES):
            msg = "图标地址必须为站内路径或 http/https 链接"
            raise ValueError(msg)
        return cleaned


class ModUpdateRequest(BaseModel):
    """更新叙事 Mod 请求体。"""

    name: str | None = Field(default=None, min_length=1, max_length=120, description="Mod 名称")
    summary: str | None = Field(default=None, max_length=300, description="一句话简介")
    description: str | None = Field(default=None, max_length=8000, description="详细玩法说明")
    category: ModCategory | None = Field(default=None, description="模组分类")
    icon_url: str | None = Field(default=None, max_length=1024, description="图标路径或 URL")
    price_currency: ModCurrency | None = Field(default=None, description="定价币种")
    price_amount: int | None = Field(default=None, ge=0, le=1_000_000, description="定价金额")
    prompt_patches: list[ModPromptPatch] | None = Field(
        default=None,
        max_length=50,
        description="多锚点提示词补丁列表",
    )
    regex_rules: list[ModRegexRule] | None = Field(
        default=None,
        max_length=30,
        description="受控安全正则列表",
    )
    default_variables: dict[str, Any] | None = Field(
        default=None,
        description="默认主控变量覆写字典",
    )
    version: str | None = Field(default=None, min_length=1, max_length=32, description="版本号")

    @field_validator("name", "version", mode="before")
    @classmethod
    def normalize_required_text(cls, value: object) -> object:
        """去除必填文本首尾空白。"""
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                msg = "字段不能为空白字符"
                raise ValueError(msg)
            return cleaned
        return value

    @field_validator("summary", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        """去除简介与描述首尾空白。"""
        return value.strip() if isinstance(value, str) else value

    @field_validator("icon_url", mode="before")
    @classmethod
    def validate_icon_url(cls, value: object) -> object:
        """限制图标地址仅允许空串、站内路径或 HTTP(S) 链接。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            return ""
        if not cleaned.startswith(_ALLOWED_ICON_PREFIXES):
            msg = "图标地址必须为站内路径或 http/https 链接"
            raise ValueError(msg)
        return cleaned


class ModStatusUpdateRequest(BaseModel):
    """更新 Mod 发布状态请求体 (创作者仅可在 draft/published/private 间切换)。"""

    status: CreatorModStatus = Field(..., description="目标状态 (draft / published / private)")


class ModDeleteData(BaseModel):
    """删除 Mod 响应模型。"""

    deleted_id: uuid.UUID = Field(..., description="已删除的 Mod ID")


class ModPurchaseData(BaseModel):
    """购买付费 Mod 结算与幂等响应模型。"""

    mod_id: uuid.UUID = Field(..., description="购买的 Mod ID")
    purchase_id: uuid.UUID | None = Field(default=None, description="购买凭证记录 ID")
    transaction_id: uuid.UUID | None = Field(default=None, description="买家扣款流水 ID")
    creator_transaction_id: uuid.UUID | None = Field(
        default=None,
        description="创作者分成入账流水 ID",
    )
    currency: ModCurrency = Field(..., description="支付币种")
    amount_paid: int = Field(..., ge=0, description="实付总额")
    creator_net_amount: int = Field(..., ge=0, description="创作者 90% 实得分成")
    platform_fee: int = Field(..., ge=0, description="平台 10% 服务分成")
    buyer_balance_after: int = Field(..., ge=0, description="购买后买家剩余对应币种余额")
    already_owned: bool = Field(default=False, description="是否已免费/本人创作或已购幂等返回")


class ModActivateRequest(BaseModel):
    """启用或停用 Mod 请求体。"""

    is_active: bool = Field(default=True, description="是否启用")
    priority_order: int | None = Field(
        default=None,
        ge=0,
        le=100000,
        description="可选指定升序执行优先级权重",
    )
    config_json: dict[str, Any] | None = Field(
        default=None,
        description="可选用户级 Mod 参数覆写配置",
    )


class UserActiveModItemData(BaseModel):
    """用户已装配 Mod 矩阵条目模型。"""

    id: uuid.UUID = Field(..., description="装配记录 ID")
    mod_id: uuid.UUID = Field(..., description="Mod ID")
    mod_name: str = Field(..., description="Mod 名称")
    mod_summary: str = Field(default="", description="Mod 简介")
    mod_category: ModCategory = Field(..., description="Mod 分类")
    mod_status: ModStatus = Field(..., description="Mod 当前发布状态")
    mod_version: str = Field(..., description="Mod 版本号")
    price_currency: ModCurrency = Field(..., description="定价币种")
    price_amount: int = Field(..., ge=0, description="定价金额")
    priority_order: int = Field(..., ge=0, description="升序执行优先级权重")
    is_active: bool = Field(..., description="当前是否启用")
    config_json: dict[str, Any] = Field(default_factory=dict, description="用户级参数覆写配置")
    updated_at: datetime = Field(..., description="最后更新时间 (UTC)")


class ActiveModMatrixData(BaseModel):
    """用户激活 Mod 矩阵列表与聚合补丁摘要响应模型。"""

    items: list[UserActiveModItemData] = Field(
        default_factory=list,
        description="当前用户全部已装配 Mod 列表 (按 priority_order 升序)",
    )
    patch_summary: ActiveModPatchSummary = Field(
        ...,
        description="当前有效激活 Mod 聚合后的多锚点补丁、安全正则与默认变量",
    )


class ModReorderItem(BaseModel):
    """批量重排 Mod 优先级的单项配置。"""

    mod_id: uuid.UUID = Field(..., description="目标 Mod ID")
    priority_order: int = Field(..., ge=0, le=100000, description="新的升序优先级权重")
    is_active: bool | None = Field(default=None, description="可选同步切换启用状态")


class ModReorderRequest(BaseModel):
    """批量更新用户激活 Mod 优先级与开关状态请求体。"""

    items: list[ModReorderItem] = Field(
        ...,
        min_length=1,
        max_length=200,
        description="待更新的 Mod 排序项列表",
    )


def parse_mod_patches(raw: list[dict[str, Any]] | None) -> list[ModPromptPatch]:
    """容错解析库内 JSONB 多锚点提示词补丁列表。"""
    patches: list[ModPromptPatch] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        anchor = str(item.get("anchor", "after_char")).strip()
        content = str(item.get("content", "")).strip()
        if anchor in _VALID_ANCHORS and content:
            patches.append(
                ModPromptPatch(
                    anchor=anchor,  # type: ignore[arg-type]
                    content=content,
                    enabled=bool(item.get("enabled", True)),
                )
            )
    return patches


def parse_mod_regex_rules(raw: list[dict[str, Any]] | None) -> list[ModRegexRule]:
    """容错解析并过滤库内 JSONB 受控安全正则列表。"""
    rules: list[ModRegexRule] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        scope = str(item.get("scope", "output")).strip()
        scope = scope if scope in _VALID_SCOPES else "output"
        try:
            pattern, flags = validate_safe_regex_pattern(
                str(item.get("pattern", "")),
                str(item.get("flags", "")),
            )
        except ValueError:
            continue
        rules.append(
            ModRegexRule(
                name=str(item.get("name", "")).strip()[:120],
                pattern=pattern,
                replacement=str(item.get("replacement", ""))[:2000],
                scope=scope,  # type: ignore[arg-type]
                flags=flags,
                enabled=bool(item.get("enabled", True)),
            )
        )
    return rules


__all__ = [
    "SUPPORTED_MOD_ANCHORS",
    "ActiveModMatrixData",
    "ActiveModPatchSummary",
    "CreatorModStatus",
    "ModActivateRequest",
    "ModCategory",
    "ModCreateRequest",
    "ModCurrency",
    "ModDeleteData",
    "ModItemData",
    "ModPatchAnchor",
    "ModPromptPatch",
    "ModPurchaseData",
    "ModRegexRule",
    "ModRegexScope",
    "ModReorderItem",
    "ModReorderRequest",
    "ModStatus",
    "ModStatusUpdateRequest",
    "ModUpdateRequest",
    "UserActiveModItemData",
    "parse_mod_patches",
    "parse_mod_regex_rules",
    "validate_safe_regex_pattern",
]
