"""受控 Edge TTS 音色白名单查询与限流语音合成 REST API 路由。

合成端点 ``POST /tts/synthesize`` 强制要求 C 端用户认证与 20 次/60 秒频率限制,
返回 ``audio/mpeg`` 二进制音频字节流。

Usage:
    from app.api.v1.tts import router as tts_router
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.core.audit import extract_request_id
from app.core.rate_limit import RateLimitDependency
from app.core.response import ApiResponse, ok
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.tts import TTSSynthesizeRequest, TTSVoiceListData
from app.services.tts_service import list_tts_voices, synthesize_speech

router = APIRouter(prefix="/tts", tags=["tts"])


def _request_id(request: Request) -> str | None:
    """提取链路追踪 ID, 空串归一为 ``None``。"""
    rid = extract_request_id(request)
    return rid or None


@router.get(
    "/voices",
    response_model=ApiResponse[TTSVoiceListData],
    summary="查询受控白名单语音音色目录",
)
async def get_tts_voices(request: Request) -> ApiResponse[TTSVoiceListData]:
    """返回平台允许调用的中文及多语种 Edge TTS 音色清单。"""
    data = list_tts_voices()
    return ok(data=data, request_id=_request_id(request))


@router.post(
    "/synthesize",
    response_class=Response,
    responses={
        200: {
            "description": "MP3 语音二进制流",
            "content": {"audio/mpeg": {}},
        }
    },
    dependencies=[
        Depends(RateLimitDependency("tts:synthesize", max_requests=20, window_seconds=60)),
    ],
    summary="受控限流文本转语音合成 (返回 MP3 字节流)",
)
async def synthesize_tts_audio(
    payload: TTSSynthesizeRequest,
    _current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
    """校验用户登录态、限流配额、白名单音色与语速音调参数后合成并返回 MP3 音频流。"""
    audio_bytes = await synthesize_speech(
        text=payload.text,
        voice=payload.voice,
        rate=payload.rate,
        pitch=payload.pitch,
    )
    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


__all__ = ["router"]
