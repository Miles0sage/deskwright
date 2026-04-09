"""Snapshot renderer — prune and format the Windows UIA tree for LLM consumption.

The Windows UIA tree is MUCH deeper and noisier than Android's.
This module filters out structural noise and produces a compact, numbered,
LLM-readable tree — typically under 200 lines.
"""

from __future__ import annotations

from deskwright.core.element import DesktopElement

# Control types to always skip (structural noise)
SKIP_TYPES = frozenset({
    "ScrollBarControl",
    "ThumbControl",
    "SeparatorControl",
    "GroupControl",
    "CustomControl",
})

# Control types to keep even without a name
ALWAYS_KEEP_TYPES = frozenset({
    "ButtonControl",
    "EditControl",
    "MenuItemControl",
    "ListItemControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ComboBoxControl",
    "TabItemControl",
    "HyperlinkControl",
    "TreeItemControl",
})


def _should_include(el: DesktopElement) -> bool:
    """Decide if an element should appear in the snapshot."""
    if el.control_type in SKIP_TYPES:
        return False
    if not el.is_visible:
        return False
    if el.control_type in ALWAYS_KEEP_TYPES:
        return True
    if el.has_content:
        return True
    return False


def render_element(el: DesktopElement, depth: int = 0, counter: list[int] | None = None) -> list[str]:
    """Render a single element and its children as indented lines.

    Returns lines like:
        [1] Button "Save" (clickable)
        [2] Edit "Search..." (editable)
          [3] ListItem "Recent file.txt"
    """
    if counter is None:
        counter = [0]

    lines: list[str] = []

    # Render children first to check if any are visible
    child_lines: list[str] = []
    for child in el.children:
        child_lines.extend(render_element(child, depth + 1, counter))

    include_self = _should_include(el)

    if not include_self and not child_lines:
        return []

    if include_self:
        counter[0] += 1
        indent = "  " * depth
        parts: list[str] = [f"[{counter[0]}]", el.short_type]

        if el.name:
            # Truncate long names
            name = el.name[:80] + "..." if len(el.name) > 80 else el.name
            parts.append(f'"{name}"')
        elif el.automation_id:
            parts.append(f"id={el.automation_id}")

        # Interaction hints
        attrs: list[str] = []
        if "InvokePattern" in el.patterns:
            attrs.append("clickable")
        if "ValuePattern" in el.patterns:
            attrs.append("editable")
        if "TogglePattern" in el.patterns:
            attrs.append("toggleable")
        if "ExpandCollapsePattern" in el.patterns:
            attrs.append("expandable")
        if "ScrollPattern" in el.patterns:
            attrs.append("scrollable")
        if not el.is_enabled:
            attrs.append("disabled")
        if attrs:
            parts.append(f"({', '.join(attrs)})")

        lines.append(f"{indent}{' '.join(parts)}")

    lines.extend(child_lines)
    return lines


def render_snapshot(elements: list[DesktopElement], max_lines: int = 200) -> str:
    """Render a full window snapshot as a compact, numbered tree.

    Args:
        elements: Top-level elements (usually from a single window).
        max_lines: Maximum lines to return. Truncates with notice if exceeded.

    Returns:
        Human/LLM-readable string like:
        [1] Window "Notepad"
          [2] MenuBar
            [3] MenuItem "File" (clickable)
            [4] MenuItem "Edit" (clickable)
          [5] Edit "Untitled" (editable)
          [6] StatusBar "Ln 1, Col 1"
    """
    counter = [0]
    lines: list[str] = []
    for el in elements:
        lines.extend(render_element(el, depth=0, counter=counter))

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines.append(f"... ({counter[0] - max_lines} more elements truncated)")

    return "\n".join(lines) if lines else "(empty window)"
