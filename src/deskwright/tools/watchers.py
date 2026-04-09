"""StuckDetector and PopupWatcher for Windows.

Handles UAC prompts, Windows notifications, consent dialogs,
and detects when automation loops on the same screen.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections import deque

import uiautomation as auto

logger = logging.getLogger("deskwright.watchers")

# Common Windows popup button texts to auto-dismiss
DISMISS_TEXTS = [
    "OK", "Close", "Cancel", "No", "Not now",
    "Don't send", "Dismiss", "Got it", "Later",
    "Remind me later", "Skip", "Continue",
    "Allow", "Yes", "Accept",
]

# Window class names that are typically popups
POPUP_CLASSES = frozenset({
    "#32770",  # Standard Windows dialog
    "NativeHWNDHost",
    "Notification",
})


class StuckDetector:
    """Detect when automation is looping on the same screen."""

    def __init__(self, window: int = 3) -> None:
        self._window = window
        self._hashes: deque[str] = deque(maxlen=window)
        self._recovery_count = 0

    def check(self, screen_text: str) -> bool:
        h = hashlib.md5(screen_text.strip().lower().encode()).hexdigest()[:12]
        self._hashes.append(h)
        if len(self._hashes) == self._window and len(set(self._hashes)) == 1:
            logger.warning("Stuck: screen unchanged for %d checks", self._window)
            return True
        return False

    def reset(self) -> None:
        self._hashes.clear()

    def recover(self) -> str:
        """Try to break out of a stuck state."""
        self._recovery_count += 1
        self._hashes.clear()

        if self._recovery_count % 3 == 1:
            auto.SendKeys("{Escape}")
            return "sent Escape"
        elif self._recovery_count % 3 == 2:
            auto.SendKeys("{Alt}F4")
            return "sent Alt+F4"
        else:
            auto.SendKeys("{Tab}")
            return "sent Tab"


class PopupWatcher:
    """Background thread that auto-dismisses Windows popups.

    Watches for dialog windows (#32770), UAC-like prompts,
    notification toasts, and consent dialogs.
    """

    def __init__(self, interval: float = 2.0) -> None:
        self._interval = interval
        self._running = False
        self._thread: threading.Thread | None = None
        self._dismissed_count = 0

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._watch_loop, daemon=True)
        self._thread.start()
        logger.info("PopupWatcher started (interval=%.1fs)", self._interval)

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        logger.info("PopupWatcher stopped (dismissed %d popups)", self._dismissed_count)

    @property
    def dismissed_count(self) -> int:
        return self._dismissed_count

    def _watch_loop(self) -> None:
        while self._running:
            try:
                self._check_popups()
            except Exception as e:
                logger.debug("PopupWatcher error: %s", e)
            time.sleep(self._interval)

    def _check_popups(self) -> None:
        root = auto.GetRootControl()
        for ctrl in root.GetChildren():
            if ctrl.ControlTypeName != "WindowControl":
                continue
            class_name = ctrl.ClassName or ""

            # Check if it's a known popup class
            if class_name not in POPUP_CLASSES:
                continue

            # Try to find and click dismiss buttons
            for text in DISMISS_TEXTS:
                try:
                    btn = ctrl.ButtonControl(searchDepth=3, Name=text)
                    if btn.Exists(maxSearchSeconds=0.5):
                        btn.Click()
                        self._dismissed_count += 1
                        logger.info("Dismissed popup: clicked '%s' in '%s'", text, ctrl.Name)
                        time.sleep(0.5)
                        return
                except Exception:
                    continue


def check_and_dismiss_popups() -> bool:
    """One-shot popup check and dismiss. Returns True if a popup was dismissed."""
    root = auto.GetRootControl()
    for ctrl in root.GetChildren():
        if ctrl.ControlTypeName != "WindowControl":
            continue
        if (ctrl.ClassName or "") not in POPUP_CLASSES:
            continue
        for text in DISMISS_TEXTS:
            try:
                btn = ctrl.ButtonControl(searchDepth=3, Name=text)
                if btn.Exists(maxSearchSeconds=0.5):
                    btn.Click()
                    logger.info("Dismissed popup: '%s'", text)
                    return True
            except Exception:
                continue
    return False
