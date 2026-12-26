"""语音合成 (TTS) 音色白名单目录与合成请求强类型 Pydantic v2 Schema。

Usage:
    from app.schemas.tts import TTSSynthesizeRequest, TTSVoiceItem, TTSVoiceListData
"""

from __future__ import annotations

import re
from typing import Final, Literal

from pydantic import BaseModel, Field, field_validator

VoiceGender = Literal["Female", "Male"]

_RATE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^([+-]?)(\d{1,2})%$")
_PITCH_PATTERN: Final[re.Pattern[str]] = re.compile(r"^([+-]?)(\d{1,2})Hz$")
_MIN_RATE_PCT: Final[int] = -50
_MAX_RATE_PCT: Final[int] = 50
_MIN_PITCH_HZ: Final[int] = -20
_MAX_PITCH_HZ: Final[int] = 20

TTS_VOICE_ITEMS: Final[tuple[tuple[str, str, str, VoiceGender, tuple[str, ...]], ...]] = (
    ("zh-CN-XiaoxiaoNeural", "晓晓 (温暖自然)", "zh-CN", "Female", ("日常", "温柔", "女主")),
    ("zh-CN-YunxiNeural", "云希 (阳光少年)", "zh-CN", "Male", ("少年", "热血", "男主")),
    ("zh-CN-XiaoyiNeural", "晓伊 (灵动甜美)", "zh-CN", "Female", ("活泼", "甜美", "少女")),
    ("zh-CN-YunjianNeural", "云健 (沉稳磁性)", "zh-CN", "Male", ("沉稳", "旁白", "成熟")),
    ("zh-CN-YunyangNeural", "云扬 (清晰播音)", "zh-CN", "Male", ("清晰", "解说", "理性")),
    ("zh-CN-XiaochenNeural", "晓辰 (知性柔美)", "zh-CN", "Female", ("知性", "治愈", "御姐")),
    ("zh-HK-HiuGaaiNeural", "晓佳 (粤语自然)", "zh-HK", "Female", ("粤语", "自然")),
    ("zh-TW-HsiaoChenNeural", "晓臻 (台湾温和)", "zh-TW", "Female", ("温和", "亲和")),
    ("ja-JP-NanamiNeural", "七海 (日语清澈)", "ja-JP", "Female", ("日语", "清澈")),
    ("ja-JP-KeitaNeural", "圭太 (日语温和)", "ja-JP", "Male", ("日语", "温和")),
    ("en-US-JennyNeural", "Jenny (美式自然)", "en-US", "Female", ("英语", "自然")),
    ("en-US-GuyNeural", "Guy (美式沉稳)", "en-US", "Male", ("英语", "沉稳")),
)

ALLOWED_TTS_VOICE_IDS: Final[frozenset[str]] = frozenset(item[0] for item in TTS_VOICE_ITEMS)


def normalize_tts_rate(raw: str) -> str:
    """校验并规范化语速参数至 Edge TTS 要求的 ``+N%`` / ``-N%`` 格式 (范围 -50% ~ +50%)。"""
    cleaned = raw.strip()
    match = _RATE_PATTERN.fullmatch(cleaned)
    if match is None:
        msg = "rate 格式无效, 必须为 -50% 至 +50% 之间的整数百分比 (如 +0% / -15%)"
        raise ValueError(msg)
    sign_str, digits_str = match.group(1), match.group(2)
    value = int(digits_str)
    if sign_str == "-":
        value = -value
    if value < _MIN_RATE_PCT or value > _MAX_RATE_PCT:
        msg = f"rate 必须在 {_MIN_RATE_PCT}% 至 +{_MAX_RATE_PCT}% 之间"
        raise ValueError(msg)
    return f"{value:+d}%"


def normalize_tts_pitch(raw: str) -> str:
    """校验并规范化音调参数至 Edge TTS 要求的 ``+NHz`` / ``-NHz`` 格式 (范围 -20Hz ~ +20Hz)。"""
    cleaned = raw.strip()
    match = _PITCH_PATTERN.fullmatch(cleaned)
    if match is None:
        msg = "pitch 格式无效, 必须为 -20Hz 至 +20Hz 之间的整数赫兹值 (如 +0Hz / -5Hz)"
        raise ValueError(msg)
    sign_str, digits_str = match.group(1), match.group(2)
    value = int(digits_str)
    if sign_str == "-":
        value = -value
    if value < _MIN_PITCH_HZ or value > _MAX_PITCH_HZ:
        msg = f"pitch 必须在 {_MIN_PITCH_HZ}Hz 至 +{_MAX_PITCH_HZ}Hz 之间"
        raise ValueError(msg)
    return f"{value:+d}Hz"


class TTSVoiceItem(BaseModel):
    """白名单可用语音音色元数据项。"""

    voice_id: str = Field(..., description="Edge TTS 标准音色标识")
    display_name: str = Field(..., description="音色可读名称")
    locale: str = Field(..., description="语种区域码 (如 zh-CN / ja-JP / en-US)")
    gender: VoiceGender = Field(..., description="音色性别 (Female / Male)")
    style_tags: list[str] = Field(default_factory=list, description="推荐人设与风格标签")


class TTSVoiceListData(BaseModel):
    """白名单可用语音音色目录响应体。"""

    items: list[TTSVoiceItem] = Field(default_factory=list, description="可用音色列表")
    total: int = Field(default=0, ge=0, description="音色总数")


class TTSSynthesizeRequest(BaseModel):
    """受控语音合成请求体 (强制文本长度、白名单音色、语速与音调区间校验)。"""

    text: str = Field(..., min_length=1, max_length=500, description="待合成文本 (1-500 字符)")
    voice: str = Field(
        default="zh-CN-XiaoxiaoNeural",
        max_length=80,
        description="白名单音色标识",
    )
    rate: str = Field(default="+0%", max_length=16, description="语速调节 (-50% 至 +50%)")
    pitch: str = Field(default="+0Hz", max_length=16, description="音调调节 (-20Hz 至 +20Hz)")

    @field_validator("text", mode="before")
    @classmethod
    def validate_text(cls, value: object) -> str:
        """去除首尾空白并确保有效文本长度为 1-500 字符。"""
        if not isinstance(value, str):
            msg = "text 必须为字符串"
            raise ValueError(msg)
        cleaned = value.strip()
        if not cleaned or len(cleaned) > 500:
            msg = "待合成文本长度必须在 1 至 500 字符之间"
            raise ValueError(msg)
        return cleaned

    @field_validator("voice", mode="before")
    @classmethod
    def validate_voice(cls, value: object) -> str:
        """强制校验音色标识位于平台白名单内。"""
        if not isinstance(value, str):
            msg = "voice 必须为字符串"
            raise ValueError(msg)
        cleaned = value.strip()
        if cleaned not in ALLOWED_TTS_VOICE_IDS:
            msg = "指定的语音音色不在平台允许白名单内"
            raise ValueError(msg)
        return cleaned

    @field_validator("rate", mode="before")
    @classmethod
    def validate_rate(cls, value: object) -> str:
        """校验并规范化语速调节范围。"""
        if not isinstance(value, str):
            msg = "rate 必须为字符串"
            raise ValueError(msg)
        return normalize_tts_rate(value)

    @field_validator("pitch", mode="before")
    @classmethod
    def validate_pitch(cls, value: object) -> str:
        """校验并规范化音调调节范围。"""
        if not isinstance(value, str):
            msg = "pitch 必须为字符串"
            raise ValueError(msg)
        return normalize_tts_pitch(value)


__all__ = [
    "ALLOWED_TTS_VOICE_IDS",
    "TTS_VOICE_ITEMS",
    "TTSSynthesizeRequest",
    "TTSVoiceItem",
    "TTSVoiceListData",
    "VoiceGender",
    "normalize_tts_pitch",
    "normalize_tts_rate",
]
