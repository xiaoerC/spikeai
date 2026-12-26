"""受控 Edge TTS 异步语音合成与白名单音色目录服务。

严格限制文本长度 (1-500 字符)、音色白名单、语速 (-50%~+50%)、音调 (-20Hz~+20Hz)
以及输出字节大小与超时阈值; 上游服务异常统一转换为 ``UpstreamUnavailableException``。

Usage:
    from app.services.tts_service import list_tts_voices, synthesize_speech

    voices = list_tts_voices()
    mp3_bytes = await synthesize_speech(text="你好, 欢迎来到叙梦", voice="zh-CN-XiaoxiaoNeural")
"""

from __future__ import annotations

import asyncio
import logging
from typing import Final

import edge_tts

from app.core.errors import BadRequestException, UpstreamUnavailableException
from app.schemas.tts import (
    ALLOWED_TTS_VOICE_IDS,
    TTS_VOICE_ITEMS,
    TTSVoiceItem,
    TTSVoiceListData,
    normalize_tts_pitch,
    normalize_tts_rate,
)

logger = logging.getLogger(__name__)

_MAX_TEXT_LENGTH: Final[int] = 500
_MAX_AUDIO_BYTES: Final[int] = 10 * 1024 * 1024
_DEFAULT_SYNTHESIS_TIMEOUT: Final[float] = 30.0


def list_tts_voices() -> TTSVoiceListData:
    """返回平台受控白名单支持的中文与多语种语音音色目录。"""
    items = [
        TTSVoiceItem(
            voice_id=voice_id,
            display_name=display_name,
            locale=locale,
            gender=gender,
            style_tags=list(tags),
        )
        for voice_id, display_name, locale, gender, tags in TTS_VOICE_ITEMS
    ]
    return TTSVoiceListData(items=items, total=len(items))


def validate_tts_params(
    *,
    text: str,
    voice: str,
    rate: str,
    pitch: str,
) -> tuple[str, str, str, str]:
    """服务层纵深校验文本、音色白名单、语速与音调参数, 违规抛出 ``BadRequestException``。"""
    cleaned_text = text.strip()
    if not cleaned_text or len(cleaned_text) > _MAX_TEXT_LENGTH:
        raise BadRequestException(f"待合成文本长度必须在 1 至 {_MAX_TEXT_LENGTH} 字符之间")

    cleaned_voice = voice.strip()
    if cleaned_voice not in ALLOWED_TTS_VOICE_IDS:
        raise BadRequestException(
            "指定的语音音色不在平台允许白名单内",
            details={"voice": cleaned_voice},
        )

    try:
        normalized_rate = normalize_tts_rate(rate)
        normalized_pitch = normalize_tts_pitch(pitch)
    except ValueError as exc:
        raise BadRequestException(str(exc)) from exc

    return cleaned_text, cleaned_voice, normalized_rate, normalized_pitch


async def synthesize_speech(
    *,
    text: str,
    voice: str = "zh-CN-XiaoxiaoNeural",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    timeout_seconds: float = _DEFAULT_SYNTHESIS_TIMEOUT,
) -> bytes:
    """通过 ``edge_tts.Communicate`` 异步流式合成 MP3 字节流并返回完整音频载荷。"""
    cleaned_text, valid_voice, valid_rate, valid_pitch = validate_tts_params(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )

    buffer = bytearray()
    try:
        async with asyncio.timeout(max(1.0, float(timeout_seconds))):
            communicator = edge_tts.Communicate(
                text=cleaned_text,
                voice=valid_voice,
                rate=valid_rate,
                pitch=valid_pitch,
            )
            async for chunk in communicator.stream():
                if chunk.get("type") != "audio":
                    continue
                audio_part = chunk.get("data")
                if not audio_part:
                    continue
                buffer.extend(audio_part)
                if len(buffer) > _MAX_AUDIO_BYTES:
                    raise UpstreamUnavailableException("上游语音合成输出音频超出大小限制")
    except (BadRequestException, UpstreamUnavailableException):
        raise
    except TimeoutError as exc:
        logger.warning("Edge TTS 语音合成超时: voice=%s", valid_voice)
        raise UpstreamUnavailableException(
            "语音合成上游服务响应超时, 请稍后重试",
            details={"voice": valid_voice},
        ) from exc
    except Exception as exc:
        logger.warning("Edge TTS 语音合成上游异常: voice=%s err=%s", valid_voice, exc)
        raise UpstreamUnavailableException(
            "语音合成上游服务暂不可用, 请稍后重试",
            details={"voice": valid_voice},
        ) from exc

    if not buffer:
        raise UpstreamUnavailableException(
            "语音合成上游服务未返回有效音频数据",
            details={"voice": valid_voice},
        )
    return bytes(buffer)


__all__ = ["list_tts_voices", "synthesize_speech", "validate_tts_params"]
