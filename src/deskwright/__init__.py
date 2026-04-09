"""Deskwright — Playwright for Windows Desktop.

Structured accessibility tree selectors, not screenshots.
Built on Windows UI Automation (UIA).
"""

__version__ = "0.1.0"

from deskwright.core.desktop import WindowsDesktop
from deskwright.core.page import DesktopPage, DesktopLocator
from deskwright.core.element import DesktopElement
from deskwright.tools.watchers import StuckDetector, PopupWatcher

__all__ = [
    "WindowsDesktop",
    "DesktopPage",
    "DesktopLocator",
    "DesktopElement",
    "StuckDetector",
    "PopupWatcher",
]
