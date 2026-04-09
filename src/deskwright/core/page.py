"""DesktopPage — Playwright-style page API for a Windows window.

Each DesktopPage wraps a single window's UIA subtree.
Provides tap/click, type, snapshot, wait_for, scroll, locator — all
querying the accessibility tree first.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

import uiautomation as auto

from deskwright.core.element import DesktopElement
from deskwright.engine.renderer import render_snapshot
from deskwright.engine.selector import matches_element, parse_selector

if TYPE_CHECKING:
    from deskwright.core.desktop import WindowsDesktop

logger = logging.getLogger("deskwright.page")


class DesktopLocator:
    """Chainable locator for Windows UI elements — like Playwright's Locator."""

    def __init__(self, page: DesktopPage, selector: str) -> None:
        self._page = page
        self._selector = selector

    def click(self, timeout: float = 10.0) -> bool:
        return self._page.click(self._selector, timeout=timeout)

    def fill(self, text: str) -> bool:
        return self._page.fill(self._selector, text)

    def text(self) -> str:
        el = self._page.find(self._selector)
        return el.label if el else ""

    def is_visible(self) -> bool:
        return self._page.find(self._selector) is not None

    def wait(self, timeout: float = 10.0) -> DesktopLocator:
        self._page.wait_for(self._selector, timeout=timeout)
        return self

    def count(self) -> int:
        return len(self._page.find_all(self._selector))


class DesktopPage:
    """Playwright-style page for a Windows window.

    Usage:
        page = desktop.window('name="Notepad"')
        page.click('name="File"')
        page.click('name="Open"')
        page.fill('controltype="Edit"', "hello.txt")
        print(page.snapshot())
    """

    def __init__(self, ctrl: auto.Control, desktop: WindowsDesktop) -> None:
        self._ctrl = ctrl
        self._desktop = desktop

    @property
    def title(self) -> str:
        return self._ctrl.Name or ""

    @property
    def handle(self) -> int:
        return self._ctrl.NativeWindowHandle

    def _find_uia(self, selector: str, timeout: float = 0) -> auto.Control | None:
        """Find a UIA control using selector, optionally waiting."""
        parsed = parse_selector(selector)

        # Extract control type if specified
        control_type = parsed.pop("ControlType", None) or parsed.pop("_control_type", None)
        parsed.pop("_pattern", None)

        # Build search kwargs
        search_kwargs = dict(parsed)
        search_kwargs["searchDepth"] = 10

        if control_type:
            # Use typed control method for better performance
            method_name = control_type
            find_method = getattr(self._ctrl, method_name, None)
            if find_method:
                ctrl = find_method(**search_kwargs)
                if ctrl.Exists(maxSearchSeconds=max(timeout, 1)):
                    return ctrl
                return None

        # Generic control search
        ctrl = self._ctrl.Control(**search_kwargs)
        if ctrl.Exists(maxSearchSeconds=max(timeout, 1)):
            return ctrl
        return None

    def _get_elements(self, max_depth: int = 8) -> list[DesktopElement]:
        """Get the window's UI tree as DesktopElements."""
        from deskwright.core.desktop import control_to_element
        children = self._ctrl.GetChildren()
        if not children:
            return [control_to_element(self._ctrl, max_depth=max_depth)]
        return [control_to_element(c, max_depth=max_depth) for c in children]

    def snapshot(self, max_lines: int = 200) -> str:
        """Compact, numbered, LLM-readable tree of the window.

        Returns something like:
            [1] MenuBar
              [2] MenuItem "File" (clickable)
              [3] MenuItem "Edit" (clickable)
            [4] Edit "document content" (editable)
            [5] StatusBar "Ln 1, Col 1"
        """
        elements = self._get_elements()
        return render_snapshot(elements, max_lines=max_lines)

    def text_content(self) -> str:
        """Get all visible text in the window."""
        elements = self._get_elements(max_depth=6)
        texts: list[str] = []

        def _collect(el: DesktopElement) -> None:
            if el.name:
                texts.append(el.name)
            for child in el.children:
                _collect(child)

        for el in elements:
            _collect(el)
        return " ".join(texts)

    def locator(self, selector: str) -> DesktopLocator:
        """Create a chainable locator."""
        return DesktopLocator(self, selector)

    def find(self, selector: str) -> DesktopElement | None:
        """Find first element matching selector."""
        elements = self._get_elements()
        flat = _flatten_elements(elements)
        for el in flat:
            if matches_element(el, selector):
                return el
        return None

    def find_all(self, selector: str) -> list[DesktopElement]:
        """Find all elements matching selector."""
        elements = self._get_elements()
        flat = _flatten_elements(elements)
        return [el for el in flat if matches_element(el, selector)]

    def click(self, selector: str, timeout: float = 10.0) -> bool:
        """Click an element by selector. Uses UIA InvokePattern first, falls back to coordinate click.

        Resolution chain (like Tapwright):
        1. Fast UIA native query → InvokePattern.Invoke()
        2. UIA native query → coordinate click
        3. Tree walk + selector match → coordinate click
        """
        # 1. Try fast UIA native query
        ctrl = self._find_uia(selector, timeout=timeout)
        if ctrl:
            try:
                invoke = ctrl.GetInvokePattern()
                if invoke:
                    invoke.Invoke()
                    return True
            except Exception:
                pass
            # Fall back to coordinate click
            try:
                ctrl.Click()
                return True
            except Exception:
                pass

        # 2. Tree walk fallback
        deadline = time.time() + timeout
        while time.time() < deadline:
            el = self.find(selector)
            if el:
                x, y = el.center
                auto.Click(x, y)
                return True
            time.sleep(0.5)

        logger.warning("click(%r) failed after %.1fs", selector, timeout)
        return False

    def double_click(self, selector: str, timeout: float = 10.0) -> bool:
        """Double-click an element."""
        ctrl = self._find_uia(selector, timeout=timeout)
        if ctrl:
            try:
                r = ctrl.BoundingRectangle
                x = (r.left + r.right) // 2
                y = (r.top + r.bottom) // 2
                auto.Click(x, y, clickCount=2)
                return True
            except Exception:
                pass
        el = self.find(selector)
        if el:
            auto.Click(*el.center, clickCount=2)
            return True
        return False

    def right_click(self, selector: str, timeout: float = 10.0) -> bool:
        """Right-click an element."""
        ctrl = self._find_uia(selector, timeout=timeout)
        if ctrl:
            try:
                r = ctrl.BoundingRectangle
                x = (r.left + r.right) // 2
                y = (r.top + r.bottom) // 2
                auto.RightClick(x, y)
                return True
            except Exception:
                pass
        el = self.find(selector)
        if el:
            auto.RightClick(*el.center)
            return True
        return False

    def fill(self, selector: str, text: str) -> bool:
        """Clear a field and type new text (like Playwright's fill)."""
        ctrl = self._find_uia(selector, timeout=5)
        if ctrl:
            try:
                value_pattern = ctrl.GetValuePattern()
                if value_pattern:
                    value_pattern.SetValue(text)
                    return True
            except Exception:
                pass
            # Fallback: click + select all + type
            try:
                ctrl.Click()
                time.sleep(0.2)
                auto.SendKeys("{Ctrl}a")
                time.sleep(0.1)
                auto.SendKeys(text, interval=0.02)
                return True
            except Exception:
                pass
        return False

    def type_text(self, selector: str, text: str) -> bool:
        """Click an element and type into it (appends, doesn't clear)."""
        ctrl = self._find_uia(selector, timeout=5)
        if ctrl:
            try:
                ctrl.Click()
                time.sleep(0.2)
                auto.SendKeys(text, interval=0.02)
                return True
            except Exception:
                pass
        return False

    def send_keys(self, keys: str) -> None:
        """Send keyboard keys to the active window.

        Uses uiautomation key syntax:
            {Enter}, {Tab}, {Escape}, {Ctrl}c, {Alt}F4, {Win}d, etc.
        """
        self.focus()
        auto.SendKeys(keys)

    def wait_for(self, selector: str, timeout: float = 30.0) -> DesktopElement:
        """Wait for an element to appear."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            el = self.find(selector)
            if el:
                return el
            time.sleep(0.5)
        raise TimeoutError(f"Element '{selector}' not found within {timeout}s")

    def scroll(self, direction: str = "down", amount: int = 3) -> None:
        """Scroll the window. direction: up, down, left, right."""
        self.focus()
        if direction == "down":
            auto.SendKeys("{WheelDown}" * amount)
        elif direction == "up":
            auto.SendKeys("{WheelUp}" * amount)
        elif direction == "left":
            auto.SendKeys("{WheelLeft}" * amount)
        elif direction == "right":
            auto.SendKeys("{WheelRight}" * amount)

    def scroll_to(self, selector: str, max_scrolls: int = 10) -> DesktopElement | None:
        """Scroll until element is found."""
        for _ in range(max_scrolls):
            el = self.find(selector)
            if el:
                return el
            self.scroll("down", 3)
            time.sleep(0.3)
        return None

    def focus(self) -> None:
        """Bring window to foreground."""
        try:
            self._ctrl.SetFocus()
        except Exception:
            try:
                auto.SwitchToThisWindow(self._ctrl.NativeWindowHandle)
            except Exception:
                pass

    def close(self) -> None:
        """Close the window."""
        try:
            wp = self._ctrl.GetWindowPattern()
            if wp:
                wp.Close()
                return
        except Exception:
            pass
        self.send_keys("{Alt}F4")

    def minimize(self) -> None:
        """Minimize the window."""
        try:
            wp = self._ctrl.GetWindowPattern()
            if wp:
                wp.SetWindowVisualState(auto.WindowVisualState.Minimized)
        except Exception:
            self.send_keys("{Win}{Down}")

    def maximize(self) -> None:
        """Maximize the window."""
        try:
            wp = self._ctrl.GetWindowPattern()
            if wp:
                wp.SetWindowVisualState(auto.WindowVisualState.Maximized)
        except Exception:
            self.send_keys("{Win}{Up}")

    def restore(self) -> None:
        """Restore window from minimized/maximized."""
        try:
            wp = self._ctrl.GetWindowPattern()
            if wp:
                wp.SetWindowVisualState(auto.WindowVisualState.Normal)
        except Exception:
            pass

    def screenshot(self, path: str = "window.png") -> str:
        """Screenshot this window only."""
        from PIL import ImageGrab
        r = _get_rect_safe(self._ctrl)
        img = ImageGrab.grab(bbox=r)
        img.save(path)
        return path

    def toggle(self, selector: str) -> bool:
        """Toggle a checkbox or toggle button."""
        ctrl = self._find_uia(selector, timeout=5)
        if ctrl:
            try:
                tp = ctrl.GetTogglePattern()
                if tp:
                    tp.Toggle()
                    return True
            except Exception:
                pass
            return self.click(selector, timeout=1)
        return False

    def expand(self, selector: str) -> bool:
        """Expand a collapsible element (tree node, menu, etc.)."""
        ctrl = self._find_uia(selector, timeout=5)
        if ctrl:
            try:
                ep = ctrl.GetExpandCollapsePattern()
                if ep:
                    ep.Expand()
                    return True
            except Exception:
                pass
        return False

    def collapse(self, selector: str) -> bool:
        """Collapse an expanded element."""
        ctrl = self._find_uia(selector, timeout=5)
        if ctrl:
            try:
                ep = ctrl.GetExpandCollapsePattern()
                if ep:
                    ep.Collapse()
                    return True
            except Exception:
                pass
        return False

    def get_value(self, selector: str) -> str | None:
        """Get the text value of an element (edit box, etc.)."""
        ctrl = self._find_uia(selector, timeout=3)
        if ctrl:
            # Try ValuePattern first
            try:
                vp = ctrl.GetValuePattern()
                if vp and vp.Value:
                    return vp.Value
            except Exception:
                pass
            # Try TextPattern (modern apps like Windows 11 Notepad)
            try:
                tp = ctrl.GetTextPattern()
                if tp:
                    dr = tp.DocumentRange
                    text = dr.GetText(10000)
                    if text:
                        return text
            except Exception:
                pass
            return ctrl.Name or ""
        el = self.find(selector)
        return el.name if el else None

    def diagnose(self) -> str:
        """Debug tool: describe what's in this window."""
        lines = [
            f"Window: {self.title}",
            f"Handle: {self.handle}",
            f"Class: {self._ctrl.ClassName}",
        ]
        elements = self._get_elements(max_depth=3)
        flat = _flatten_elements(elements)
        interactive = [e for e in flat if e.is_interactive]
        lines.append(f"Total elements (depth 3): {len(flat)}")
        lines.append(f"Interactive elements: {len(interactive)}")
        if interactive:
            lines.append("Interactive:")
            for el in interactive[:20]:
                lines.append(f"  [{el.short_type}] {el.label[:60]}")
        return "\n".join(lines)


def _flatten_elements(elements: list[DesktopElement]) -> list[DesktopElement]:
    """Flatten element tree."""
    result: list[DesktopElement] = []
    for el in elements:
        result.append(el)
        result.extend(_flatten_elements(list(el.children)))
    return result


def _get_rect_safe(ctrl: auto.Control) -> tuple[int, int, int, int]:
    try:
        r = ctrl.BoundingRectangle
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return (0, 0, 0, 0)
