"""角色市场、创作者工坊、互动社交、序言预览与 SillyTavern 角色卡编解码强类型 Schema。

Usage:
    from app.schemas.character import (
        CharacterCreateRequest,
        CharacterDetailData,
        CharacterListItem,
        ParsedCharacterCard,
    )
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.wallet import CurrencyType, TransferTipData

CharacterStatus = Literal["draft", "published", "private", "banned", "deleted"]
CreatorEditableStatus = Literal["draft", "published", "private"]
CharacterSpecVersion = Literal["v2", "v3"]
CharacterSort = Literal["hot", "latest", "rating", "chats", "trend", "random"]
CharacterCommentSort = Literal["latest", "oldest"]
CharacterExportFormat = Literal["png", "json"]
WorldBookSelectiveLogic = Literal["and_any", "and_all", "not_any", "not_all"]
WorldBookPosition = Literal["before_char", "after_char", "before_an", "after_an", "at_depth"]
PrologueTheme = Literal["obsidian_amber", "moonlit_velvet", "crimson_chronicle"]

_ALLOWED_MEDIA_PREFIXES = ("/", "http://", "https://")
_MAX_TAGS_COUNT = 20
_MAX_TAG_LEN = 32
_MAX_ALT_GREETINGS = 20


def _validate_media_url(value: object) -> object:
    """限制媒体地址为空串、站内代理路径或 HTTP(S) 链接, 阻断危险伪协议。"""
    if value is None or not isinstance(value, str):
        return value
    cleaned = value.strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(_ALLOWED_MEDIA_PREFIXES):
        msg = "媒体地址必须为站内路径或 http/https 链接"
        raise ValueError(msg)
    return cleaned


def _normalize_tags(value: object) -> object:
    """规范化标签列表: 去首尾空白、去空项、保序去重并限制数量与单标签长度。"""
    if value is None or not isinstance(value, list):
        return value
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in value:
        if not isinstance(raw, str):
            continue
        tag = raw.strip()
        if not tag or tag in seen:
            continue
        if len(tag) > _MAX_TAG_LEN:
            tag = tag[:_MAX_TAG_LEN]
        seen.add(tag)
        cleaned.append(tag)
        if len(cleaned) >= _MAX_TAGS_COUNT:
            break
    return cleaned


def _normalize_greetings(value: object) -> object:
    """规范化备用开场白列表, 过滤非字符串与纯空白项并限制条数。"""
    if value is None or not isinstance(value, list):
        return value
    result: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            continue
        text = raw.strip()
        if text:
            result.append(text)
        if len(result) >= _MAX_ALT_GREETINGS:
            break
    return result


class ParsedWorldBookEntry(BaseModel):
    """从 SillyTavern character_book 解析出的规范化单轨词条结构。"""

    title: str = Field(default="", max_length=160, description="词条名称或备注标题")
    keys: list[str] = Field(default_factory=list, description="主触发关键词列表")
    secondary_keys: list[str] = Field(default_factory=list, description="次级过滤关键词列表")
    selective: bool = Field(default=False, description="是否启用次级关键词逻辑")
    selective_logic: WorldBookSelectiveLogic = Field(default="and_any", description="次级匹配逻辑")
    content: str = Field(default="", description="注入提示词的世界观正文")
    constant: bool = Field(default=False, description="是否常驻注入")
    enabled: bool = Field(default=True, description="是否启用")
    insertion_order: int = Field(default=100, description="升序插入顺序")
    position: WorldBookPosition = Field(default="before_char", description="提示词注入位置")
    depth: int = Field(default=4, ge=0, le=50, description="at_depth 注入深度")


class ParsedWorldBook(BaseModel):
    """从 SillyTavern character_book 解析出的规范化单轨世界书结构。"""

    name: str = Field(default="", max_length=120, description="世界书名称")
    description: str = Field(default="", description="世界书说明")
    scan_depth: int = Field(default=6, ge=1, le=50, description="关键词扫描回顾轮次")
    token_budget: int = Field(default=2048, ge=128, le=32768, description="单轮召回 Token 预算")
    recursive_scan: bool = Field(default=False, description="是否开启递归扫描")
    max_recursion_depth: int = Field(default=2, ge=0, le=3, description="最大递归扫描层数")
    entries: list[ParsedWorldBookEntry] = Field(default_factory=list, description="词条列表")


class ParsedCharacterCard(BaseModel):
    """SillyTavern V2/V3 PNG 或 JSON 角色卡统一解析产物。"""

    spec_version: CharacterSpecVersion = Field(default="v3", description="识别到的规范版本")
    name: str = Field(..., min_length=1, max_length=120, description="角色名称")
    tagline: str = Field(default="", max_length=280, description="角色副标题")
    description: str = Field(default="", description="角色人设描述")
    personality: str = Field(default="", description="性格摘要")
    scenario: str = Field(default="", description="场景与世界观设定")
    first_message: str = Field(default="", description="首条开场白")
    alternate_greetings: list[str] = Field(default_factory=list, description="备用开场白列表")
    example_dialogues: str = Field(default="", description="示例对话模板")
    system_prompt: str = Field(default="", description="角色级系统提示词")
    post_history_instructions: str = Field(default="", description="历史消息后指令")
    creator_notes: str = Field(default="", description="创作者说明")
    creator: str = Field(default="", description="原作者署名")
    character_version: str = Field(default="1.0.0", max_length=32, description="角色卡版本号")
    tags: list[str] = Field(default_factory=list, description="角色标签列表")
    extensions: dict[str, Any] = Field(default_factory=dict, description="扩展元数据字典")
    world_book: ParsedWorldBook | None = Field(default=None, description="内嵌世界书")
    source_sha256: str = Field(default="", max_length=64, description="原始导入载荷 SHA-256")


class CharacterMetricsData(BaseModel):
    """角色卡聚合互动指标与综合热度分。"""

    model_config = ConfigDict(from_attributes=True)

    view_count: int = Field(default=0, ge=0, description="累计浏览数")
    chat_count: int = Field(default=0, ge=0, description="累计对话会话数")
    message_count: int = Field(default=0, ge=0, description="累计对话消息轮次数")
    like_count: int = Field(default=0, ge=0, description="点赞数")
    favorite_count: int = Field(default=0, ge=0, description="收藏数")
    comment_count: int = Field(default=0, ge=0, description="有效评论数")
    rating_count: int = Field(default=0, ge=0, description="评分人数")
    rating_sum: int = Field(default=0, ge=0, description="评分总分")
    average_rating: float = Field(default=0.0, ge=0.0, le=5.0, description="平均评分 (0-5)")
    tip_total_coins: int = Field(default=0, ge=0, description="累计获赏星元总额")
    hot_score: float = Field(default=0.0, description="综合热度排序分")


class CharacterCreatorSummary(BaseModel):
    """角色创作者公开基础信息与真实粉丝数。"""

    user_id: uuid.UUID = Field(..., description="创作者用户 ID")
    username: str = Field(..., description="创作者昵称")
    avatar_url: str = Field(default="", description="创作者头像地址")
    creator_level: int = Field(default=1, ge=1, description="创作者等级")
    follower_count: int = Field(default=0, ge=0, description="真实粉丝关注数")


class CharacterListItem(BaseModel):
    """角色市场与个人工坊卡片列表单项。"""

    id: uuid.UUID = Field(..., description="角色卡 ID")
    creator_id: uuid.UUID = Field(..., description="创作者用户 ID")
    creator_name: str = Field(..., description="创作者展示昵称")
    creator_avatar_url: str = Field(default="", description="创作者头像地址")
    name: str = Field(..., description="角色名称")
    tagline: str = Field(default="", description="一句话简介")
    category: str = Field(..., description="题材分类")
    avatar_url: str = Field(default="", description="海报封面受控代理路径")
    tags: list[str] = Field(default_factory=list, description="角色标签数组")
    spec_version: CharacterSpecVersion = Field(..., description="兼容规范版本 (v2 / v3)")
    is_nsfw: bool = Field(default=False, description="是否成人敏感分级")
    status: CharacterStatus = Field(..., description="发布审核状态")
    metrics: CharacterMetricsData = Field(..., description="聚合指标")
    published_at: datetime | None = Field(default=None, description="首次公开上架时间 (UTC)")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="最后更新时间 (UTC)")


class CharacterDetailData(BaseModel):
    """角色卡完整详情 (含指标、创作者真实粉丝数与当前访问者互动态)。"""

    id: uuid.UUID = Field(..., description="角色卡 ID")
    creator_id: uuid.UUID = Field(..., description="创作者用户 ID")
    name: str = Field(..., description="角色名称")
    tagline: str = Field(default="", description="一句话简介")
    category: str = Field(..., description="题材分类")
    avatar_url: str = Field(default="", description="海报封面受控代理路径")
    banner_url: str = Field(default="", description="详情页横幅受控代理路径")
    description: str = Field(default="", description="角色人设描述")
    personality: str = Field(default="", description="性格摘要")
    scenario: str = Field(default="", description="当前场景与世界观设定")
    first_message: str = Field(default="", description="首条开场白")
    alternate_greetings: list[str] = Field(default_factory=list, description="备用开场白列表")
    example_dialogues: str = Field(default="", description="示例对话模板")
    system_prompt: str = Field(default="", description="角色级系统提示词")
    post_history_instructions: str = Field(default="", description="历史消息后指令")
    creator_notes: str = Field(default="", description="创作者说明")
    prologue_html: str = Field(default="", description="受控展示序言 HTML")
    tags: list[str] = Field(default_factory=list, description="角色标签列表")
    extensions: dict[str, Any] = Field(default_factory=dict, description="扩展元数据")
    character_version: str = Field(default="1.0.0", description="角色卡版本号")
    spec_version: CharacterSpecVersion = Field(..., description="兼容规范版本 (v2 / v3)")
    is_nsfw: bool = Field(default=False, description="是否成人敏感分级")
    status: CharacterStatus = Field(..., description="发布审核状态")
    review_note: str = Field(default="", description="运营审核与下架说明")
    source_card_sha256: str = Field(default="", description="导入角色卡内容摘要")
    published_at: datetime | None = Field(default=None, description="首次公开上架时间 (UTC)")
    created_at: datetime = Field(..., description="创建时间 (UTC)")
    updated_at: datetime = Field(..., description="最后更新时间 (UTC)")
    creator: CharacterCreatorSummary = Field(..., description="创作者基础信息与真实粉丝数")
    metrics: CharacterMetricsData = Field(..., description="实时聚合指标")
    is_liked: bool = Field(default=False, description="当前用户是否已点赞")
    is_favorited: bool = Field(default=False, description="当前用户是否已收藏")
    rating: int | None = Field(default=None, ge=1, le=5, description="当前用户评分 (1-5)")
    is_following_creator: bool = Field(default=False, description="当前用户是否已关注创作者")
    world_book_id: uuid.UUID | None = Field(default=None, description="绑定的单轨世界书 ID")
    world_book_entry_count: int = Field(default=0, ge=0, description="绑定世界书词条总数")
    setting_char_count: int = Field(default=0, ge=0, description="人设与开场白设定总字数")


class CharacterHotTagItem(BaseModel):
    """公开角色广场热门标签聚合项。"""

    tag: str = Field(..., description="标签名称")
    count: int = Field(..., ge=0, description="匹配公开角色数量")


class CharacterMarketSummaryData(BaseModel):
    """角色广场分区统计与热门标签摘要。"""

    story_count: int = Field(default=0, ge=0, description="全年龄剧情卡数量")
    nsfw_count: int = Field(default=0, ge=0, description="成人分区绅士卡数量")
    total_count: int = Field(default=0, ge=0, description="公开上架角色总数")
    hot_tags: list[CharacterHotTagItem] = Field(
        default_factory=list, description="Top 热门标签及作品计数"
    )


class CharacterCreateRequest(BaseModel):
    """创建角色卡请求体。"""

    name: str = Field(..., min_length=1, max_length=120, description="角色名称")
    tagline: str = Field(default="", max_length=280, description="一句话简介")
    category: str = Field(default="fantasy", min_length=1, max_length=32, description="题材分类")
    avatar_url: str = Field(default="", max_length=1024, description="头像/海报受控路径")
    banner_url: str = Field(default="", max_length=1024, description="横幅受控路径")
    description: str = Field(default="", description="角色人设描述")
    personality: str = Field(default="", description="性格摘要")
    scenario: str = Field(default="", description="当前场景与世界观设定")
    first_message: str = Field(default="", description="首条开场白")
    alternate_greetings: list[str] = Field(default_factory=list, description="备用开场白列表")
    example_dialogues: str = Field(default="", description="示例对话模板")
    system_prompt: str = Field(default="", description="角色级系统提示词")
    post_history_instructions: str = Field(default="", description="历史消息后指令")
    creator_notes: str = Field(default="", description="创作者说明")
    prologue_html: str = Field(default="", description="受控展示序言 HTML")
    tags: list[str] = Field(default_factory=list, description="角色标签列表")
    extensions: dict[str, Any] = Field(default_factory=dict, description="扩展元数据")
    character_version: str = Field(default="1.0.0", max_length=32, description="角色卡版本号")
    spec_version: CharacterSpecVersion = Field(default="v3", description="规范版本")
    is_nsfw: bool = Field(default=False, description="是否成人敏感分级")
    status: CreatorEditableStatus = Field(default="draft", description="初始状态")

    @field_validator("name", "category", "character_version", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        """去除必填文本首尾空白并拦截纯空白输入。"""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            msg = "必填字段不能为空白字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("tagline", mode="before")
    @classmethod
    def strip_tagline(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("avatar_url", "banner_url", mode="before")
    @classmethod
    def check_media_urls(cls, value: object) -> object:
        return _validate_media_url(value)

    @field_validator("tags", mode="before")
    @classmethod
    def clean_tags(cls, value: object) -> object:
        return _normalize_tags(value)

    @field_validator("alternate_greetings", mode="before")
    @classmethod
    def clean_greetings(cls, value: object) -> object:
        return _normalize_greetings(value)


class CharacterUpdateRequest(BaseModel):
    """更新角色卡主体信息请求体 (局部更新, 状态切换请走 PATCH /status)。"""

    name: str | None = Field(default=None, min_length=1, max_length=120, description="角色名称")
    tagline: str | None = Field(default=None, max_length=280, description="一句话简介")
    category: str | None = Field(default=None, min_length=1, max_length=32, description="题材分类")
    avatar_url: str | None = Field(default=None, max_length=1024, description="头像/海报受控路径")
    banner_url: str | None = Field(default=None, max_length=1024, description="横幅受控路径")
    description: str | None = Field(default=None, description="角色人设描述")
    personality: str | None = Field(default=None, description="性格摘要")
    scenario: str | None = Field(default=None, description="当前场景与世界观设定")
    first_message: str | None = Field(default=None, description="首条开场白")
    alternate_greetings: list[str] | None = Field(default=None, description="备用开场白列表")
    example_dialogues: str | None = Field(default=None, description="示例对话模板")
    system_prompt: str | None = Field(default=None, description="角色级系统提示词")
    post_history_instructions: str | None = Field(default=None, description="历史消息后指令")
    creator_notes: str | None = Field(default=None, description="创作者说明")
    prologue_html: str | None = Field(default=None, description="受控展示序言 HTML")
    tags: list[str] | None = Field(default=None, description="角色标签列表")
    extensions: dict[str, Any] | None = Field(default=None, description="扩展元数据")
    character_version: str | None = Field(default=None, max_length=32, description="角色卡版本号")
    spec_version: CharacterSpecVersion | None = Field(default=None, description="规范版本")
    is_nsfw: bool | None = Field(default=None, description="是否成人敏感分级")

    @field_validator("name", "category", "character_version", mode="before")
    @classmethod
    def strip_optional_nonempty(cls, value: object) -> object:
        """若提供核心名称或分类则禁止为空白字符。"""
        if value is None or not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            msg = "字段不能为空白字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("tagline", mode="before")
    @classmethod
    def strip_tagline(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("avatar_url", "banner_url", mode="before")
    @classmethod
    def check_media_urls(cls, value: object) -> object:
        return _validate_media_url(value)

    @field_validator("tags", mode="before")
    @classmethod
    def clean_tags(cls, value: object) -> object:
        return _normalize_tags(value)

    @field_validator("alternate_greetings", mode="before")
    @classmethod
    def clean_greetings(cls, value: object) -> object:
        return _normalize_greetings(value)


class CharacterStatusUpdateRequest(BaseModel):
    """创作者合法状态切换请求体 (严禁自助恢复 banned 状态)。"""

    status: CreatorEditableStatus = Field(..., description="目标状态 (draft / published / private)")


class CharacterDeleteData(BaseModel):
    """角色卡软删除响应载荷。"""

    character_id: uuid.UUID = Field(..., description="已删除角色卡 ID")
    deleted: bool = Field(default=True, description="是否删除成功")


class CharacterImportData(BaseModel):
    """导入 SillyTavern PNG/JSON 角色卡结果载荷。"""

    character: CharacterDetailData = Field(..., description="落库后的角色详情")
    imported_world_book_id: uuid.UUID | None = Field(
        default=None,
        description="内嵌 character_book 落入单轨 world_books 后的主键 ID",
    )
    imported_world_book_entries: int = Field(
        default=0,
        ge=0,
        description="写入单轨 world_book_entries 的词条数量",
    )
    spec_version: CharacterSpecVersion = Field(..., description="导入识别出的角色卡规范版本")


class ToggleLikeData(BaseModel):
    """切换点赞状态结果。"""

    character_id: uuid.UUID = Field(..., description="目标角色卡 ID")
    is_liked: bool = Field(..., description="切换后的点赞状态")
    like_count: int = Field(..., ge=0, description="最新点赞总数")
    hot_score: float = Field(..., description="最新综合热度分")


class ToggleFavoriteData(BaseModel):
    """切换收藏状态结果。"""

    character_id: uuid.UUID = Field(..., description="目标角色卡 ID")
    is_favorited: bool = Field(..., description="切换后的收藏状态")
    favorite_count: int = Field(..., ge=0, description="最新收藏总数")
    hot_score: float = Field(..., description="最新综合热度分")


class RateCharacterRequest(BaseModel):
    """角色卡 1-5 星评分请求体。"""

    rating: int = Field(..., ge=1, le=5, description="星级评分 (1 至 5)")


class RateCharacterData(BaseModel):
    """角色卡评分结果载荷。"""

    character_id: uuid.UUID = Field(..., description="目标角色卡 ID")
    rating: int = Field(..., ge=1, le=5, description="当前用户提交的星级")
    rating_count: int = Field(..., ge=0, description="最新评分总人数")
    rating_sum: int = Field(..., ge=0, description="最新评分总分")
    average_rating: float = Field(..., ge=0.0, le=5.0, description="最新平均分")
    hot_score: float = Field(..., description="最新综合热度分")


class ToggleFollowData(BaseModel):
    """切换关注创作者结果载荷。"""

    creator_id: uuid.UUID = Field(..., description="目标创作者用户 ID")
    is_following: bool = Field(..., description="切换后的关注状态")
    follower_count: int = Field(..., ge=0, description="创作者最新真实粉丝数")


class CharacterCommentCreateRequest(BaseModel):
    """发表角色卡评论或楼中楼回复请求体。"""

    content: str = Field(..., min_length=1, max_length=2000, description="评论纯文本正文")
    parent_id: uuid.UUID | None = Field(default=None, description="回复的父评论 ID")

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value: object) -> object:
        """去除评论首尾空白并拒绝纯空白评论。"""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            msg = "评论内容不能为空白字符"
            raise ValueError(msg)
        return cleaned


class CharacterCommentData(BaseModel):
    """角色卡评论视图对象。"""

    id: uuid.UUID = Field(..., description="评论 ID")
    character_id: uuid.UUID = Field(..., description="关联角色卡 ID")
    user_id: uuid.UUID = Field(..., description="评论者用户 ID")
    username: str = Field(..., description="评论者展示昵称")
    avatar_url: str = Field(default="", description="评论者头像地址")
    player_level: int = Field(default=1, ge=1, description="评论者玩家等级")
    creator_level: int = Field(default=1, ge=1, description="评论者创作者等级")
    tipped_total: int = Field(default=0, ge=0, description="评论者对该角色的累计打赏额")
    parent_id: uuid.UUID | None = Field(default=None, description="父评论 ID")
    content: str = Field(..., description="评论纯文本内容")
    created_at: datetime = Field(..., description="发表时间 (UTC)")
    updated_at: datetime = Field(..., description="最后更新时间 (UTC)")


class CharacterTipLeaderItem(BaseModel):
    """角色卡打赏榜单单项。"""

    user_id: uuid.UUID = Field(..., description="打赏玩家用户 ID")
    username: str = Field(..., description="玩家昵称")
    avatar_url: str = Field(default="", description="玩家头像地址")
    player_level: int = Field(default=1, ge=1, description="玩家等级")
    total_amount: int = Field(..., ge=0, description="累计打赏金额")
    tip_count: int = Field(..., ge=1, description="累计打赏次数")
    last_tipped_at: datetime = Field(..., description="最近一次打赏时间 (UTC)")


class CharacterTipLeaderboardData(BaseModel):
    """角色卡真实资金流水聚合打赏榜。"""

    character_id: uuid.UUID = Field(..., description="角色卡 ID")
    total_coins: int = Field(default=0, ge=0, description="累计获赏总额")
    total_tip_count: int = Field(default=0, ge=0, description="累计打赏笔数")
    unique_supporters: int = Field(default=0, ge=0, description="参与打赏独立玩家人数")
    items: list[CharacterTipLeaderItem] = Field(
        default_factory=list, description="按累计打赏额降序排列的 Top 榜单"
    )


class CharacterCommentDeleteData(BaseModel):
    """软删除角色评论结果载荷。"""

    comment_id: uuid.UUID = Field(..., description="已删除评论 ID")
    deleted: bool = Field(default=True, description="是否删除成功")
    comment_count: int = Field(..., ge=0, description="角色卡最新有效评论数")


class CharacterTipRequest(BaseModel):
    """角色卡详情页打赏请求体 (复用 CSO 90/10 分成钱包账本)。"""

    currency: CurrencyType = Field(default="star", description="打赏币种 (star / moon)")
    amount: int = Field(..., ge=10, le=1_000_000, description="打赏金额 (最低 10 币)")
    note: str = Field(default="", max_length=200, description="打赏留言")

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: object) -> object:
        """规范化留言首尾空白。"""
        return value.strip() if isinstance(value, str) else value


class CharacterTipData(BaseModel):
    """角色卡打赏结算结果 (含双边账本回执与累计获赏总额)。"""

    character_id: uuid.UUID = Field(..., description="获赏角色卡 ID")
    tip: TransferTipData = Field(..., description="CSO 钱包 90/10 分成转账回执")
    tip_total_coins: int = Field(..., ge=0, description="角色卡累计获赏总额")


class ProloguePreviewRequest(BaseModel):
    """从结构化人设生成安全展示序言 HTML 片段的请求体。"""

    name: str = Field(..., min_length=1, max_length=120, description="角色名称")
    tagline: str = Field(default="", max_length=280, description="一句话简介")
    description: str = Field(default="", max_length=4000, description="人设描述")
    personality: str = Field(default="", max_length=2000, description="性格摘要")
    scenario: str = Field(default="", max_length=4000, description="场景设定")
    first_message: str = Field(default="", max_length=4000, description="首条开场白")
    tags: list[str] = Field(default_factory=list, description="角色标签")
    theme: PrologueTheme = Field(default="obsidian_amber", description="展示主题风格")

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        """校验角色名称非纯空白。"""
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if not cleaned:
            msg = "角色名称不能为空白字符"
            raise ValueError(msg)
        return cleaned

    @field_validator("tags", mode="before")
    @classmethod
    def clean_tags(cls, value: object) -> object:
        """去重规范化标签数组。"""
        return _normalize_tags(value)


class ProloguePreviewData(BaseModel):
    """规范化安全序言 HTML 片段预览响应。"""

    prologue_html: str = Field(..., description="经全字段 HTML 转义的安全序言片段")
    theme: PrologueTheme = Field(..., description="应用的主题样式标识")
    plain_summary: str = Field(..., description="用于检索或回退展示的纯文本摘要")


__all__ = [
    "CharacterCommentCreateRequest", "CharacterCommentData", "CharacterCommentDeleteData",
    "CharacterCommentSort", "CharacterCreateRequest", "CharacterCreatorSummary",
    "CharacterDeleteData", "CharacterDetailData", "CharacterExportFormat", "CharacterHotTagItem",
    "CharacterImportData", "CharacterListItem", "CharacterMarketSummaryData",
    "CharacterMetricsData", "CharacterSort", "CharacterSpecVersion", "CharacterStatus",
    "CharacterStatusUpdateRequest", "CharacterTipData", "CharacterTipLeaderItem",
    "CharacterTipLeaderboardData", "CharacterTipRequest", "CharacterUpdateRequest",
    "CreatorEditableStatus", "ParsedCharacterCard", "ParsedWorldBook", "ParsedWorldBookEntry",
    "ProloguePreviewData", "ProloguePreviewRequest", "PrologueTheme", "RateCharacterData",
    "RateCharacterRequest", "ToggleFavoriteData", "ToggleFollowData", "ToggleLikeData",
    "WorldBookPosition", "WorldBookSelectiveLogic",
]
