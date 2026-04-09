"""WindowsDesktop — root connection to the Windows desktop.

Manages windows, launches apps, provides the entry point for DesktopPage instances.
Equivalent to Tapwright's AndroidDevice but for local Windows.
"""

from __future__ import annotations

import logging
import os
import subprocess
import time
from typing import Any

import uiautomation as auto

from deskwright.core.element import DesktopElement
from deskwright.core.page import DesktopPage

logger = logging.getLogger("deskwright.desktop")


def _get_patterns(ctrl: auto.Control) -> tuple[str, ...]:
    """Get supported UIA patterns for a control."""
    patterns = []
    pattern_checks = [
        ("InvokePattern", auto.PatternId.InvokePattern),
        ("ValuePattern", auto.PatternId.ValuePattern),
        ("TogglePattern", auto.PatternId.TogglePattern),
        ("SelectionItemPattern", auto.PatternId.SelectionItemPattern),
        ("ExpandCollapsePattern", auto.PatternId.ExpandCollapsePattern),
        ("ScrollPattern", auto.PatternId.ScrollPattern),
        ("ScrollItemPattern", auto.PatternId.ScrollItemPattern),
        ("TransformPattern", auto.PatternId.TransformPattern),
        ("WindowPattern", auto.PatternId.WindowPattern),
        ("TextPattern", auto.PatternId.TextPattern),
    ]
    for name, pid in pattern_checks:
        try:
            p = ctrl.GetPattern(pid)
            if p:
                patterns.append(name)
        except Exception:
            pass
    return tuple(patterns)


def _get_rect(ctrl: auto.Control) -> tuple[int, int, int, int]:
    """Get bounding rectangle safely."""
    try:
        r = ctrl.BoundingRectangle
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return (0, 0, 0, 0)


def control_to_element(ctrl: auto.Control, max_depth: int = 8, depth: int = 0) -> DesktopElement:
    """Convert a uiautomation Control to a DesktopElement tree."""
    children: tuple[DesktopElement, ...] = ()
    if depth < max_depth:
        child_ctrls = ctrl.GetChildren()
        if child_ctrls:
            children = tuple(
                control_to_element(c, max_depth, depth + 1)
                for c in child_ctrls
            )

    return DesktopElement(
        name=ctrl.Name or "",
        automation_id=ctrl.AutomationId or "",
        class_name=ctrl.ClassName or "",
        control_type=ctrl.ControlTypeName or "",
        rect=_get_rect(ctrl),
        is_enabled=ctrl.IsEnabled,
        is_keyboard_focusable=ctrl.IsKeyboardFocusable,
        process_id=ctrl.ProcessId,
        patterns=_get_patterns(ctrl),
        children=children,
        _handle=ctrl.NativeWindowHandle,
    )


class WindowsDesktop:
    """Root connection to the Windows desktop.

    Usage:
        desktop = WindowsDesktop()
        page = desktop.window('name="Notepad"')
        await page.click('name="File"')
        print(await page.snapshot())
    """

    def __init__(self) -> None:
        self._root = auto.GetRootControl()
        logger.info("Connected to desktop: %s", self._root.Name)

    @property
    def root(self) -> auto.Control:
        return self._root

    def windows(self) -> list[dict[str, Any]]:
        """List all top-level windows with basic info."""
        result = []
        for ctrl in self._root.GetChildren():
            if ctrl.ControlTypeName == "WindowControl":
                result.append({
                    "name": ctrl.Name or "(no name)",
                    "class_name": ctrl.ClassName or "",
                    "automation_id": ctrl.AutomationId or "",
                    "process_id": ctrl.ProcessId,
                    "handle": ctrl.NativeWindowHandle,
                    "rect": _get_rect(ctrl),
                })
        return result

    def window(self, selector: str | None = None, **kwargs: Any) -> DesktopPage:
        """Get a DesktopPage for a window.

        Args:
            selector: Deskwright selector string (e.g., 'name="Notepad"')
            **kwargs: Direct uiautomation kwargs (Name, SubName, ClassName, etc.)

        Returns:
            DesktopPage scoped to that window.
        """
        if selector:
            from deskwright.engine.selector import parse_selector
            parsed = parse_selector(selector)
            # Merge, selector takes precedence
            kwargs.update({k: v for k, v in parsed.items() if not k.startswith("_")})

        ctrl = self._root.WindowControl(searchDepth=1, **kwargs)
        if not ctrl.Exists(maxSearchSeconds=5):
            raise LookupError(f"Window not found: selector={selector!r} kwargs={kwargs}")
        return DesktopPage(ctrl, self)

    def foreground_window(self) -> DesktopPage:
        """Get the currently focused/foreground window."""
        ctrl = auto.GetForegroundControl()
        if ctrl is None:
            raise LookupError("No foreground window found")
        # Walk up to the top-level window
        while ctrl.GetParentControl() and ctrl.GetParentControl().Name != self._root.Name:
            parent = ctrl.GetParentControl()
            if parent is None or parent.ControlTypeName == "PaneControl":
                break
            ctrl = parent
        return DesktopPage(ctrl, self)

    def launch(self, target: str, args: str = "", wait: float = 2.0) -> None:
        """Launch an application.

        Args:
            target: App name, path, or shell command.
                    Common names: "notepad", "calc", "explorer", "cmd", "powershell"
                    Paths: "C:\\Program Files\\...\\app.exe"
                    URLs: "https://example.com" (opens default browser)
            args: Command-line arguments.
            wait: Seconds to wait after launch.
        """
        try:
            if os.path.exists(target) or target.startswith("http"):
                os.startfile(target)
            else:
                subprocess.Popen(
                    f"{target} {args}".strip(),
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except Exception as e:
            logger.warning("launch(%r) failed: %s, trying os.startfile", target, e)
            os.startfile(target)
        time.sleep(wait)

    def screenshot(self, path: str = "screenshot.png") -> str:
        """Take a full desktop screenshot."""
        import ctypes
        from PIL import ImageGrab
        img = ImageGrab.grab()
        img.save(path)
        return path

    def find_window(self, name: str, timeout: float = 10.0) -> DesktopPage:
        """Find a window by partial name, waiting up to timeout."""
        ctrl = self._root.WindowControl(searchDepth=1, SubName=name)
        if not ctrl.Exists(maxSearchSeconds=timeout):
            raise LookupError(f"Window '{name}' not found within {timeout}s")
        return DesktopPage(ctrl, self)

    def close_window(self, selector: str) -> bool:
        """Close a window by selector."""
        try:
            page = self.window(selector)
            page.close()
            return True
        except LookupError:
            return False
