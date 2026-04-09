"""Deskwright MCP Server — expose Windows desktop control as MCP tools.

Run with:
    python -m deskwright.tools.mcp_server
    # or via entry point:
    deskwright
"""

from __future__ import annotations

import json
import logging
import sys

from mcp.server.fastmcp import FastMCP

from deskwright.core.desktop import WindowsDesktop
from deskwright.tools.watchers import PopupWatcher

logger = logging.getLogger("deskwright.mcp")

mcp = FastMCP("deskwright")

# Global state
_desktop: WindowsDesktop | None = None
_watcher: PopupWatcher | None = None


def _get_desktop() -> WindowsDesktop:
    global _desktop
    if _desktop is None:
        _desktop = WindowsDesktop()
    return _desktop


# ── Window discovery ──────────────────────────────────────────────


@mcp.tool()
def desktop_list_windows() -> str:
    """List all open windows on the desktop.

    Returns a JSON list of windows with name, class_name, process_id, and handle.
    Use this to discover what's available before interacting.
    """
    desktop = _get_desktop()
    windows = desktop.windows()
    return json.dumps(windows, indent=2, default=str)


@mcp.tool()
def desktop_snapshot(window_name: str, max_lines: int = 200) -> str:
    """Get a compact, numbered accessibility tree of a window.

    This is the PRIMARY perception tool. Returns a structured tree like:
        [1] MenuBar
          [2] MenuItem "File" (clickable)
          [3] MenuItem "Edit" (clickable)
        [4] Edit "document content" (editable)
        [5] StatusBar "Ln 1, Col 1"

    Args:
        window_name: Partial window title to find (e.g., "Notepad", "Chrome")
        max_lines: Maximum lines in output (default 200)
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    return f"Window: {page.title}\n\n{page.snapshot(max_lines=max_lines)}"


@mcp.tool()
def desktop_text(window_name: str) -> str:
    """Get all visible text in a window as a single string.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    return page.text_content()


# ── Interactions ──────────────────────────────────────────────────


@mcp.tool()
def desktop_click(window_name: str, selector: str, timeout: float = 10.0) -> str:
    """Click an element in a window using accessibility tree selector.

    Selector syntax:
        name="File"              — exact Name match
        name~="settings"         — partial Name (case-insensitive)
        automationid="btnSave"   — AutomationId match
        controltype="Button"     — ControlType match
        "Save"                   — bare text (fuzzy Name match)

    Args:
        window_name: Partial window title
        selector: Deskwright selector string
        timeout: Max seconds to wait for element
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    ok = page.click(selector, timeout=timeout)
    return f"Clicked: {ok}"


@mcp.tool()
def desktop_double_click(window_name: str, selector: str) -> str:
    """Double-click an element.

    Args:
        window_name: Partial window title
        selector: Deskwright selector string
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    ok = page.double_click(selector)
    return f"Double-clicked: {ok}"


@mcp.tool()
def desktop_right_click(window_name: str, selector: str) -> str:
    """Right-click an element (open context menu).

    Args:
        window_name: Partial window title
        selector: Deskwright selector string
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    ok = page.right_click(selector)
    return f"Right-clicked: {ok}"


@mcp.tool()
def desktop_fill(window_name: str, selector: str, text: str) -> str:
    """Clear a text field and type new text (like Playwright's fill).

    Args:
        window_name: Partial window title
        selector: Selector for the text field
        text: Text to type
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    ok = page.fill(selector, text)
    return f"Filled: {ok}"


@mcp.tool()
def desktop_type(window_name: str, selector: str, text: str) -> str:
    """Click an element and type text into it (appends, doesn't clear).

    Args:
        window_name: Partial window title
        selector: Selector for the element to type into
        text: Text to type
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    ok = page.type_text(selector, text)
    return f"Typed: {ok}"


@mcp.tool()
def desktop_send_keys(window_name: str, keys: str) -> str:
    """Send keyboard keys/shortcuts to a window.

    Key syntax: {Enter}, {Tab}, {Escape}, {Ctrl}c, {Ctrl}v, {Alt}F4,
                {Win}d, {Shift}{Tab}, {F5}, {Delete}, {Backspace}

    Args:
        window_name: Partial window title
        keys: Key sequence in uiautomation format
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    page.send_keys(keys)
    return f"Sent keys: {keys}"


# ── Scroll ────────────────────────────────────────────────────────


@mcp.tool()
def desktop_scroll(window_name: str, direction: str = "down", amount: int = 3) -> str:
    """Scroll a window.

    Args:
        window_name: Partial window title
        direction: up, down, left, or right
        amount: Number of scroll ticks (default 3)
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    page.scroll(direction, amount)
    return f"Scrolled {direction} x{amount}"


# ── Toggle / Expand ───────────────────────────────────────────────


@mcp.tool()
def desktop_toggle(window_name: str, selector: str) -> str:
    """Toggle a checkbox or toggle button.

    Args:
        window_name: Partial window title
        selector: Selector for the toggle element
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    ok = page.toggle(selector)
    return f"Toggled: {ok}"


@mcp.tool()
def desktop_expand(window_name: str, selector: str) -> str:
    """Expand a collapsible element (tree node, dropdown, etc).

    Args:
        window_name: Partial window title
        selector: Selector for the expandable element
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    ok = page.expand(selector)
    return f"Expanded: {ok}"


# ── Value reading ─────────────────────────────────────────────────


@mcp.tool()
def desktop_get_value(window_name: str, selector: str) -> str:
    """Get the text value of an element (edit box, label, etc).

    Args:
        window_name: Partial window title
        selector: Selector for the element
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    val = page.get_value(selector)
    return val if val is not None else "(not found)"


@mcp.tool()
def desktop_wait_for(window_name: str, selector: str, timeout: float = 30.0) -> str:
    """Wait for an element to appear in a window.

    Args:
        window_name: Partial window title
        selector: Selector for the element to wait for
        timeout: Max seconds to wait
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    try:
        el = page.wait_for(selector, timeout=timeout)
        return f"Found: {el.label} ({el.short_type})"
    except TimeoutError as e:
        return f"Timeout: {e}"


# ── Window management ────────────────────────────────────────────


@mcp.tool()
def desktop_launch(target: str, wait: float = 2.0) -> str:
    """Launch an application.

    Args:
        target: App name ("notepad", "calc"), path, or URL
        wait: Seconds to wait after launch
    """
    desktop = _get_desktop()
    desktop.launch(target, wait=wait)
    return f"Launched: {target}"


@mcp.tool()
def desktop_focus_window(window_name: str) -> str:
    """Bring a window to the foreground.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.focus()
    return f"Focused: {page.title}"


@mcp.tool()
def desktop_close_window(window_name: str) -> str:
    """Close a window.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    ok = desktop.close_window(f'name~="{window_name}"')
    return f"Closed: {ok}"


@mcp.tool()
def desktop_minimize_window(window_name: str) -> str:
    """Minimize a window.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.minimize()
    return f"Minimized: {page.title}"


@mcp.tool()
def desktop_maximize_window(window_name: str) -> str:
    """Maximize a window.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    page.maximize()
    return f"Maximized: {page.title}"


# ── Screenshot ────────────────────────────────────────────────────


@mcp.tool()
def desktop_screenshot(window_name: str | None = None, path: str = "screenshot.png") -> str:
    """Take a screenshot of a window or the full desktop.

    Args:
        window_name: Partial window title (None for full desktop)
        path: Where to save the screenshot
    """
    desktop = _get_desktop()
    if window_name:
        page = desktop.find_window(window_name, timeout=5)
        saved = page.screenshot(path)
    else:
        saved = desktop.screenshot(path)
    return f"Screenshot saved: {saved}"


# ── Diagnose ──────────────────────────────────────────────────────


@mcp.tool()
def desktop_diagnose(window_name: str) -> str:
    """Debug tool: show window info, element counts, and interactive elements.

    Args:
        window_name: Partial window title
    """
    desktop = _get_desktop()
    page = desktop.find_window(window_name, timeout=5)
    return page.diagnose()


# ── Popup watcher ─────────────────────────────────────────────────


@mcp.tool()
def desktop_start_watcher(interval: float = 2.0) -> str:
    """Start the background popup watcher that auto-dismisses dialogs.

    Watches for Windows permission dialogs, consent prompts, and notification toasts.

    Args:
        interval: Seconds between checks (default 2.0)
    """
    global _watcher
    if _watcher and _watcher._running:
        return "Watcher already running"
    _watcher = PopupWatcher(interval=interval)
    _watcher.start()
    return f"PopupWatcher started (interval={interval}s)"


@mcp.tool()
def desktop_stop_watcher() -> str:
    """Stop the background popup watcher."""
    global _watcher
    if _watcher:
        count = _watcher.dismissed_count
        _watcher.stop()
        _watcher = None
        return f"PopupWatcher stopped (dismissed {count} popups)"
    return "No watcher running"


# ── Entry point ───────────────────────────────────────────────────


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
