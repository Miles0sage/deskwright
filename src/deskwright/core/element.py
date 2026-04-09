"""DesktopElement — immutable representation of a Windows UI element."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DesktopElement:
    """A single UI element from the Windows accessibility tree."""

    name: str
    automation_id: str
    class_name: str
    control_type: str
    rect: tuple[int, int, int, int]  # left, top, right, bottom
    is_enabled: bool
    is_keyboard_focusable: bool
    process_id: int
    patterns: tuple[str, ...] = field(default_factory=tuple)
    children: tuple[DesktopElement, ...] = field(default_factory=tuple)
    _handle: int = 0

    @property
    def center(self) -> tuple[int, int]:
        return (
            (self.rect[0] + self.rect[2]) // 2,
            (self.rect[1] + self.rect[3]) // 2,
        )

    @property
    def label(self) -> str:
        if self.name:
            return self.name
        if self.automation_id:
            return self.automation_id
        return self.control_type

    @property
    def is_interactive(self) -> bool:
        return bool(
            self.is_keyboard_focusable
            or "InvokePattern" in self.patterns
            or "ValuePattern" in self.patterns
            or "TogglePattern" in self.patterns
            or "SelectionItemPattern" in self.patterns
            or "ExpandCollapsePattern" in self.patterns
        )

    @property
    def is_visible(self) -> bool:
        w = self.rect[2] - self.rect[0]
        h = self.rect[3] - self.rect[1]
        return w > 0 and h > 0

    @property
    def has_content(self) -> bool:
        return bool(self.name or self.automation_id or self.is_interactive)

    @property
    def short_type(self) -> str:
        return self.control_type.replace("Control", "")
