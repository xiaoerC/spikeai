"""酒馆单遍安全宏展开引擎 (杜绝递归宏炸弹与指数级内存膨胀)。

通过单次线性 ``re.sub`` 扫描替换 ``{{char}}``、``{{user}}``、``{{persona}}``、
``{{time}}``、``{{date}}``、``{{var:key}}`` 等常用酒馆宏, 绝不二次解析替换产物。

Usage:
    from app.services.tavern.macro_engine import expand_macros

    rendered = expand_macros(
        "你好 {{user}}, 我是 {{char}}, 好感度={{var:affinity}}",
        char_name="林栖",
        user_name="旅人",
        variables={"affinity": 88},
    )
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Final

_MACRO_PATTERN: Final[re.Pattern[str]] = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
_WEEKDAYS_ZH: Final[tuple[str, ...]] = (
    "星期一",
    "星期二",
    "星期三",
    "星期四",
    "星期五",
    "星期六",
    "星期日",
)


def _format_var_value(value: Any) -> str:
    """将变量上下文值安全转换为展示字符串。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def expand_macros(
    text: str,
    *,
    char_name: str,
    user_name: str,
    user_persona: str = "",
    character_description: str = "",
    character_personality: str = "",
    character_scenario: str = "",
    variables: Mapping[str, Any] | None = None,
    now: datetime | None = None,
) -> str:
    """对输入文本执行单遍不可递归的酒馆宏替换, 未识别宏原样保留。"""
    if not text or "{{" not in text:
        return text

    current_dt = now if now is not None else datetime.now(UTC)
    var_map = variables or {}

    builtin_map: dict[str, str] = {
        "char": char_name,
        "user": user_name,
        "persona": user_persona,
        "description": character_description,
        "personality": character_personality,
        "scenario": character_scenario,
        "time": current_dt.strftime("%H:%M"),
        "isotime": current_dt.strftime("%H:%M:%S"),
        "date": current_dt.strftime("%Y-%m-%d"),
        "isodate": current_dt.strftime("%Y-%m-%d"),
        "weekday": _WEEKDAYS_ZH[current_dt.weekday()],
        "newline": "\n",
        "trim": "",
    }

    def _replace_once(match: re.Match[str]) -> str:
        raw_expr = match.group(1).strip()
        lower_expr = raw_expr.lower()

        if lower_expr in builtin_map:
            return builtin_map[lower_expr]

        if lower_expr.startswith("var:"):
            var_key = raw_expr[4:].strip()
            return _format_var_value(var_map.get(var_key)) if var_key in var_map else ""

        if lower_expr.startswith("getvar::"):
            var_key = raw_expr[8:].strip()
            return _format_var_value(var_map.get(var_key)) if var_key in var_map else ""

        return match.group(0)

    return _MACRO_PATTERN.sub(_replace_once, text)


__all__ = ["expand_macros"]
