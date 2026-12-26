"""受控防 ReDoS 安全正则执行引擎 (基于 ``regex`` 超时熔断)。

所有用户或预设配置的正则表达式强制限制模式长度 <= 1000 字符、仅允许安全标志位
(``i`` / ``m`` / ``s`` / ``u``) 并施加单次 0.2 秒硬超时保护, 遭遇灾难性回溯或非法语法时
安全跳过并记录告警, 绝不阻塞或拖垮主服务进程。

Usage:
    from app.services.tavern.safe_regex import apply_safe_regex_scripts, test_safe_regex_script

    cleaned = apply_safe_regex_scripts("hello world", scripts, stage="output")
    result = test_safe_regex_script(pattern=r"\\d+", replacement="#", sample_text="id=42")
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from typing import Any, Final, Literal

import regex

from app.schemas.tavern import RegexTestResult

logger = logging.getLogger(__name__)

REGEX_TIMEOUT_SECONDS: Final[float] = 0.2
MAX_REGEX_PATTERN_LENGTH: Final[int] = 1000
MAX_REGEX_SCRIPTS_PER_STAGE: Final[int] = 64
MAX_MATCH_PREVIEW_COUNT: Final[int] = 50

_FLAG_MAP: Final[dict[str, int]] = {
    "i": int(regex.IGNORECASE),
    "m": int(regex.MULTILINE),
    "s": int(regex.DOTALL),
    "u": int(regex.UNICODE),
}


def _parse_flags(flags_str: str, *, strict: bool = False) -> int:
    """将标志字符串解析为 ``regex`` 整型位掩码。"""
    combined = 0
    for ch in flags_str.strip().lower():
        bit = _FLAG_MAP.get(ch)
        if bit is None:
            if strict:
                msg = f"不支持的正则标志位: {ch}"
                raise ValueError(msg)
            continue
        combined |= bit
    return combined


def _stage_matches(script_stage: object, target_stage: Literal["input", "output"]) -> bool:
    """判断脚本声明的生效阶段是否命中当前执行阶段。"""
    if not isinstance(script_stage, str) or not script_stage.strip():
        return target_stage == "output"
    normalized = script_stage.strip().lower()
    return normalized == "both" or normalized == target_stage


def apply_safe_regex_scripts(
    text: str,
    scripts: Sequence[dict[str, Any]],
    *,
    stage: Literal["input", "output"],
) -> str:
    """按阶段顺序执行受控安全正则替换脚本, 超时或语法错误时安全跳过并告警。"""
    if not text or not scripts:
        return text

    current_text = text
    for index, script in enumerate(scripts[:MAX_REGEX_SCRIPTS_PER_STAGE]):
        if not isinstance(script, dict):
            continue
        if not bool(script.get("enabled", True)):
            continue
        if not _stage_matches(script.get("stage", "output"), stage):
            continue

        pattern = script.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            continue
        if len(pattern) > MAX_REGEX_PATTERN_LENGTH:
            logger.warning(
                "安全正则跳过超长模式: stage=%s index=%d length=%d",
                stage,
                index,
                len(pattern),
            )
            continue

        raw_replacement = script.get("replacement", "")
        replacement = raw_replacement if isinstance(raw_replacement, str) else str(raw_replacement)
        raw_flags = script.get("flags", "")
        flags_int = _parse_flags(raw_flags if isinstance(raw_flags, str) else "", strict=False)

        try:
            compiled = regex.compile(pattern, flags=flags_int)
        except regex.error as exc:
            logger.warning(
                "安全正则编译失败已跳过: stage=%s index=%d err=%s",
                stage,
                index,
                exc,
            )
            continue

        try:
            replaced = compiled.sub(replacement, current_text, timeout=REGEX_TIMEOUT_SECONDS)
            current_text = str(replaced)
        except TimeoutError:
            logger.warning(
                "安全正则执行超时已熔断跳过: stage=%s index=%d name=%s",
                stage,
                index,
                str(script.get("name", ""))[:64],
            )
        except (regex.error, ValueError) as exc:
            logger.warning(
                "安全正则替换执行异常已跳过: stage=%s index=%d err=%s",
                stage,
                index,
                exc,
            )

    return current_text


def test_safe_regex_script(
    *,
    pattern: str,
    replacement: str,
    sample_text: str,
    flags: str = "",
    timeout_seconds: float = REGEX_TIMEOUT_SECONDS,
) -> RegexTestResult:
    """在超时隔离保护下测试单条正则表达式, 返回匹配详情、替换预览与超时状态。"""
    started = time.perf_counter()
    effective_timeout = max(0.01, min(float(timeout_seconds), 1.0))

    if not pattern:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return RegexTestResult(
            matched=False,
            match_count=0,
            matches=[],
            output_text=sample_text,
            timed_out=False,
            error="正则表达式不能为空",
            elapsed_ms=elapsed_ms,
        )

    if len(pattern) > MAX_REGEX_PATTERN_LENGTH:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return RegexTestResult(
            matched=False,
            match_count=0,
            matches=[],
            output_text=sample_text,
            timed_out=False,
            error=f"正则表达式长度不能超过 {MAX_REGEX_PATTERN_LENGTH} 字符",
            elapsed_ms=elapsed_ms,
        )

    try:
        flags_int = _parse_flags(flags, strict=True)
        compiled = regex.compile(pattern, flags=flags_int)
    except (ValueError, regex.error) as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return RegexTestResult(
            matched=False,
            match_count=0,
            matches=[],
            output_text=sample_text,
            timed_out=False,
            error=f"正则语法或标志位无效: {exc}",
            elapsed_ms=elapsed_ms,
        )

    matches: list[str] = []
    match_count = 0
    try:
        for hit in compiled.finditer(sample_text, timeout=effective_timeout):
            match_count += 1
            if len(matches) < MAX_MATCH_PREVIEW_COUNT:
                matches.append(str(hit.group(0)))
        output_text = str(compiled.sub(replacement, sample_text, timeout=effective_timeout))
    except TimeoutError:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        logger.warning("正则测试接口触发防 ReDoS 超时熔断: elapsed_ms=%.2f", elapsed_ms)
        return RegexTestResult(
            matched=False,
            match_count=0,
            matches=[],
            output_text=sample_text,
            timed_out=True,
            error="正则表达式执行超时 (疑似灾难性回溯风险)",
            elapsed_ms=elapsed_ms,
        )
    except (regex.error, ValueError) as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return RegexTestResult(
            matched=False,
            match_count=0,
            matches=[],
            output_text=sample_text,
            timed_out=False,
            error=f"替换模板执行失败: {exc}",
            elapsed_ms=elapsed_ms,
        )

    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    return RegexTestResult(
        matched=match_count > 0,
        match_count=match_count,
        matches=matches,
        output_text=output_text,
        timed_out=False,
        error=None,
        elapsed_ms=elapsed_ms,
    )


test_safe_regex_script.__test__ = False  # type: ignore[attr-defined]


__all__ = [
    "MAX_REGEX_PATTERN_LENGTH",
    "MAX_REGEX_SCRIPTS_PER_STAGE",
    "REGEX_TIMEOUT_SECONDS",
    "apply_safe_regex_scripts",
    "test_safe_regex_script",
]
