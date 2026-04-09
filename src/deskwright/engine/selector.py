"""Selector engine — Playwright-style selectors for Windows UIA tree.

Syntax:
    name="Notepad"          — exact Name match
    name~="note"            — partial Name (case-insensitive)
    automationid="txtInput" — AutomationId match
    controltype="Button"    — ControlType match (short form, no "Control" suffix needed)
    classname="Edit"        — ClassName match
    [pattern=Invoke]        — has pattern
    "Settings"              — bare text: fuzzy match on Name
"""

from __future__ import annotations

import re
from typing import Any

from deskwright.core.element import DesktopElement

_SELECTOR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("name_exact", re.compile(r'^name="(.+)"$')),
    ("name_partial", re.compile(r'^name~="(.+)"$')),
    ("automationid", re.compile(r'^automationid="(.+)"$', re.IGNORECASE)),
    ("controltype", re.compile(r'^controltype="(.+)"$', re.IGNORECASE)),
    ("classname", re.compile(r'^classname="(.+)"$', re.IGNORECASE)),
    ("pattern", re.compile(r'^\[pattern=(\w+)\]$', re.IGNORECASE)),
]


def parse_selector(selector: str) -> dict[str, Any]:
    """Parse a Deskwright selector string into UIA search kwargs.

    Returns a dict with keys like:
        {"Name": "Notepad"} or {"SubName": "note"} or {"AutomationId": "x"} etc.
    """
    for kind, pat in _SELECTOR_PATTERNS:
        m = pat.match(selector)
        if not m:
            continue
        val = m.group(1)
        if kind == "name_exact":
            return {"Name": val}
        if kind == "name_partial":
            return {"SubName": val}
        if kind == "automationid":
            return {"AutomationId": val}
        if kind == "controltype":
            ct = val if val.endswith("Control") else val + "Control"
            return {"ControlType": ct}
        if kind == "classname":
            return {"ClassName": val}
        if kind == "pattern":
            return {"_pattern": val}
    # Bare string — fuzzy Name search
    return {"SubName": selector}


def matches_element(el: DesktopElement, selector: str) -> bool:
    """Check if a DesktopElement matches a selector string."""
    for kind, pat in _SELECTOR_PATTERNS:
        m = pat.match(selector)
        if not m:
            continue
        val = m.group(1)
        if kind == "name_exact":
            return el.name == val
        if kind == "name_partial":
            return val.lower() in el.name.lower()
        if kind == "automationid":
            return el.automation_id == val
        if kind == "controltype":
            ct = val if val.endswith("Control") else val + "Control"
            return el.control_type == ct
        if kind == "classname":
            return el.class_name == val
        if kind == "pattern":
            return val + "Pattern" in el.patterns or val in el.patterns
    # Bare text — fuzzy on name
    low = selector.lower()
    return low in el.name.lower()


def selector_to_uia_kwargs(selector: str) -> dict[str, Any]:
    """Convert selector string to kwargs for uiautomation Control methods.

    Used to build fast native UIA queries:
        parsed = selector_to_uia_kwargs('name="File"')
        ctrl = parent.Control(**parsed)
    """
    parsed = parse_selector(selector)
    # Map our keys to uiautomation's parameter names
    uia_kwargs: dict[str, Any] = {}
    for k, v in parsed.items():
        if k == "Name":
            uia_kwargs["Name"] = v
        elif k == "SubName":
            uia_kwargs["SubName"] = v
        elif k == "AutomationId":
            uia_kwargs["AutomationId"] = v
        elif k == "ControlType":
            # uiautomation uses ControlType as class method, not kwarg
            uia_kwargs["_control_type"] = v
        elif k == "ClassName":
            uia_kwargs["ClassName"] = v
        elif k == "_pattern":
            uia_kwargs["_pattern"] = v
    return uia_kwargs
