"""流式 ``<think>...</think>`` 思考链标签状态机解析器。

支持标签被任意切分至多个网络 Chunk (乃至逐字符拆分) 时的无损分离,
并在流尾 ``flush()`` 时将未闭合的前缀安全吐出, 杜绝字符丢失或正则回溯风险。

Usage:
    from app.services.llm.think_parser import ThinkStreamParser

    parser = ThinkStreamParser()
    visible, thinking = parser.feed("<thi")
    visible2, thinking2 = parser.feed("nk>推理中</think>正文")
"""

from __future__ import annotations

from typing import Final

_OPEN_TAG: Final[str] = "<think>"
_CLOSE_TAG: Final[str] = "</think>"


def _trailing_prefix_len(lower_text: str, tag: str) -> int:
    """计算 ``lower_text`` 尾部与目标 ``tag`` 前缀重合的最长长度 (严格小于 ``len(tag)``)。"""
    max_check = min(len(lower_text), len(tag) - 1)
    for length in range(max_check, 0, -1):
        if lower_text.endswith(tag[:length]):
            return length
    return 0


class ThinkStreamParser:
    """线性时间复杂度的流式 ``<think>...</think>`` 状态机分离器。"""

    def __init__(self) -> None:
        self._in_think: bool = False
        self._pending: str = ""

    @property
    def in_think(self) -> bool:
        """当前解析器是否处于 ``<think>`` 思考块内部。"""
        return self._in_think

    def reset(self) -> None:
        """重置内部状态与待定缓冲区。"""
        self._in_think = False
        self._pending = ""

    def feed(self, text: str) -> tuple[str, str]:
        """喂入一段上游增量文本, 返回 ``(visible_delta, thinking_delta)``。"""
        if not text:
            return "", ""

        buf = self._pending + text
        self._pending = ""
        visible_parts: list[str] = []
        thinking_parts: list[str] = []

        while buf:
            lower_buf = buf.lower()
            if not self._in_think:
                idx = lower_buf.find(_OPEN_TAG)
                if idx != -1:
                    if idx > 0:
                        visible_parts.append(buf[:idx])
                    buf = buf[idx + len(_OPEN_TAG) :]
                    self._in_think = True
                    continue

                hold_len = _trailing_prefix_len(lower_buf, _OPEN_TAG)
                if hold_len > 0:
                    emit_end = len(buf) - hold_len
                    if emit_end > 0:
                        visible_parts.append(buf[:emit_end])
                    self._pending = buf[emit_end:]
                else:
                    visible_parts.append(buf)
                break

            idx = lower_buf.find(_CLOSE_TAG)
            if idx != -1:
                if idx > 0:
                    thinking_parts.append(buf[:idx])
                buf = buf[idx + len(_CLOSE_TAG) :]
                self._in_think = False
                continue

            hold_len = _trailing_prefix_len(lower_buf, _CLOSE_TAG)
            if hold_len > 0:
                emit_end = len(buf) - hold_len
                if emit_end > 0:
                    thinking_parts.append(buf[:emit_end])
                self._pending = buf[emit_end:]
            else:
                thinking_parts.append(buf)
            break

        return "".join(visible_parts), "".join(thinking_parts)

    def flush(self) -> tuple[str, str]:
        """在流结束或中止时冲刷残留前缀缓冲, 防止尾部截断字符丢失。"""
        if not self._pending:
            return "", ""
        remainder = self._pending
        self._pending = ""
        if self._in_think:
            return "", remainder
        return remainder, ""


__all__ = ["ThinkStreamParser"]
