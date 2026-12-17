# Copyright 2026 EPAM Systems, Inc. (“EPAM”)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import time

from hamcrest import (
    assert_that,
    empty,
    equal_to,
    greater_than_or_equal_to,
    has_length,
    not_none,
)
from playwright.sync_api import Locator, expect
from reportportal_client import step

TOAST_TIMEOUT_MS = 15_000
VARIANT_CLASSES = {
    "success": "codemie-toast-success",
    "info": "codemie-toast-info",
    "error": "codemie-toast-err",
    "warn": "codemie-toast-warn",
}
ERROR_TOAST_SELECTOR = f".{VARIANT_CLASSES['error']}"
ALL_VARIANTS = None  # every toast, including variants not listed above
CONFIRMATION_VARIANTS = ("success", "info")

# Keeps every toast added to the page after the call, so a check can see toasts that came and
# went between two assertions. Removed elements keep their text and classes.
_START_RECORDING_JS = """() => {
    window.__toastRecorder?.observer.disconnect();
    const seen = new Set();
    const collect = (node) => {
        if (!(node instanceof Element)) return;
        if (node.matches('.codemie-toast')) seen.add(node);
        node.querySelectorAll('.codemie-toast').forEach((el) => seen.add(el));
    };
    const observer = new MutationObserver((mutations) =>
        mutations.forEach((m) => m.addedNodes.forEach(collect)));
    observer.observe(document.body, {childList: true, subtree: true});
    window.__toastRecorder = {seen, observer};
}"""
# True when the topmost element at the point is inside the given toast.
_TOAST_IS_AT_POINT_JS = """(toast, [x, y]) => {
    const hit = document.elementFromPoint(x, y);
    return !!hit && hit.closest('.codemie-toast') === toast;
}"""
# Resolves false as soon as the toast is not at the point, true once it has stayed there for `ms`.
_TOAST_STAYS_AT_POINT_JS = """(toast, [x, y, ms]) => new Promise((resolve) => {
    const end = performance.now() + ms;
    const check = () => {
        const hit = document.elementFromPoint(x, y);
        if (!hit || hit.closest('.codemie-toast') !== toast) return resolve(false);
        if (performance.now() >= end) return resolve(true);
        requestAnimationFrame(check);
    };
    check();
})"""
# Resolves with the toast's box once it has stayed the same (within the tolerance) for `stableMs`,
# sampled on animation frames; resolves null when it keeps moving for `timeoutMs`.
_TOAST_SETTLED_BOX_JS = """(toast, [stableMs, timeoutMs, tolerance]) => new Promise((resolve) => \u007b
    const read = () => \u007b
        const r = toast.getBoundingClientRect();
        return \u007bx: r.x, y: r.y, width: r.width, height: r.height\u007d;
    \u007d;
    const start = performance.now();
    let last = read();
    let since = start;
    const check = () => \u007b
        const now = performance.now();
        const current = read();
        if (Object.keys(current).some((k) => Math.abs(current[k] - last[k]) > tolerance)) \u007b
            last = current;
            since = now;
        \u007d
        if (now - since >= stableMs) return resolve(current);
        if (now - start >= timeoutMs) return resolve(null);
        requestAnimationFrame(check);
    \u007d;
    requestAnimationFrame(check);
\u007d)"""
POINT_AT_TIMEOUT_MS = 2_000  # for the toast's box to stop moving
POINT_AT_STABLE_MS = 100  # the box must stay the same this long
POINT_AT_SETTLE_MS = 300  # pause before the final under-the-pointer check
BOX_STABLE_TOLERANCE_PX = 1
_RECORDED_JS = """() => window.__toastRecorder
    ? [...window.__toastRecorder.seen].map((el) => ({
        classes: [...el.classList], text: el.textContent }))
    : null"""


class Toast:
    """Toast notifications (codemie-toast markup).

    Toasts are found by their own classes anywhere on the page, so the screen-reader copy of a
    toast's text, which has no toast class, is left out.
    """

    def __init__(self, page):
        self.page = page
        self.shown_at = None

    @property
    def all_toasts(self) -> Locator:
        """Every open toast, whatever its variant."""
        return self.page.locator(".codemie-toast")

    @property
    def error(self) -> Locator:
        """The first error toast."""
        return self.page.locator(ERROR_TOAST_SELECTOR).first

    @property
    def error_header(self) -> Locator:
        """Header of the first error toast."""
        return self.error.locator(".codemie-toast-header")

    def _toasts(self, variants) -> Locator:
        if variants is ALL_VARIANTS:
            return self.all_toasts
        unknown = [variant for variant in variants if variant not in VARIANT_CLASSES]
        if unknown:
            raise ValueError(
                f"Unknown toast variant {unknown}; expected one of {sorted(VARIANT_CLASSES)}"
            )
        return self.page.locator(
            ", ".join(f".{VARIANT_CLASSES[variant]}" for variant in variants)
        )

    def _with_text(self, text: str, variants, exact: bool = False) -> Locator:
        if exact:
            return self._toasts(variants).filter(
                has=self.page.get_by_text(text, exact=True)
            )
        return self._toasts(variants).filter(has_text=text)

    @step
    def should_show(
        self,
        text: str,
        variants=CONFIRMATION_VARIANTS,
        exact: bool = False,
    ):
        """A toast of the variants shows the text in its header or content.

        `exact` asks for an element whose whole text is `text`.
        """
        expect(self._with_text(text, variants, exact).first).to_be_visible(
            timeout=TOAST_TIMEOUT_MS
        )
        return self

    @step
    def should_show_success(self, text: str):
        """A success toast shows the text in its header or content."""
        return self.should_show(text, ("success",))

    @step
    def should_show_any(self, variants=CONFIRMATION_VARIANTS, timeout=TOAST_TIMEOUT_MS):
        """A toast of the variants is visible, whatever its text."""
        expect(self._toasts(variants).first).to_be_visible(timeout=timeout)
        return self

    @step
    def should_not_show(self, text: str = None, variants=ALL_VARIANTS):
        """No toast of the variants is open, or none of them shows the text."""
        toasts = self._toasts(variants)
        if text is not None:
            toasts = toasts.filter(has_text=text)
        expect(toasts).to_have_count(0)
        return self

    @step
    def should_show_error(self, header: str, content: str):
        """The error toast shows the header and contains the content."""
        expect(self.error).to_be_visible(timeout=TOAST_TIMEOUT_MS)
        expect(self.error_header).to_have_text(header)
        expect(self.error.locator(".codemie-toast-content")).to_contain_text(content)
        return self

    @step
    def should_show_error_text(self, text: str, timeout=TOAST_TIMEOUT_MS):
        """The error toast contains the text."""
        expect(self.error).to_contain_text(text, timeout=timeout)
        return self

    @step
    def should_disappear(self, timeout=TOAST_TIMEOUT_MS, move_cursor_away=True):
        """Every toast leaves the screen by itself, with no click.

        The cursor moves off the toasts first, as hovering a toast holds it open; pass
        `move_cursor_away=False` to check that a toast goes away under the cursor.
        """
        if move_cursor_away:
            self.page.mouse.move(0, 0)
        expect(self.all_toasts).to_have_count(0, timeout=timeout)
        return self

    def _visible_centre(self, box: dict):
        """Centre of the part of the box inside the viewport, or None when no part is.

        A top toast can sit partly above the viewport, so its own centre may be off screen.
        """
        viewport = self.page.viewport_size
        if box is None or viewport is None:
            return None
        left = max(box["x"], 0)
        top = max(box["y"], 0)
        right = min(box["x"] + box["width"], viewport["width"])
        bottom = min(box["y"] + box["height"], viewport["height"])
        if right <= left or bottom <= top:
            return None
        return (left + right) / 2, (top + bottom) / 2

    def _settled_box(self, toast: Locator, text: str) -> dict:
        """The toast's box once it has stayed the same for `POINT_AT_STABLE_MS` (the toast has
        stopped sliding in), sampled on animation frames. Fails when it keeps moving for
        `POINT_AT_TIMEOUT_MS`."""
        box = toast.evaluate(
            _TOAST_SETTLED_BOX_JS,
            [POINT_AT_STABLE_MS, POINT_AT_TIMEOUT_MS, BOX_STABLE_TOLERANCE_PX],
        )
        assert_that(
            box,
            not_none(),
            f"The toast showing '{text}' kept moving for {POINT_AT_TIMEOUT_MS} ms",
        )
        return box

    def _should_be_at(self, toast: Locator, text: str, point, when: str):
        under_pointer = point is not None and toast.evaluate(
            _TOAST_IS_AT_POINT_JS, list(point)
        )
        assert_that(
            under_pointer,
            equal_to(True),
            f"{when}, the pointer at {point} is not on the toast showing '{text}' "
            "(no visible part of the toast, or another element is on top of it)",
        )

    def _should_stay_at(self, toast: Locator, text: str, point, duration_ms: int):
        stays = point is not None and toast.evaluate(
            _TOAST_STAYS_AT_POINT_JS, [*point, duration_ms]
        )
        assert_that(
            stays,
            equal_to(True),
            f"Within {duration_ms} ms after the move, the pointer at {point} left the toast "
            f"showing '{text}' (no visible part of the toast, or another element is on top of it)",
        )

    @step
    def point_at(self, text: str, variants=("success",)):
        """Move the pointer onto the visible part of the toast showing the text, without
        clicking, and check that the toast is the element under the pointer.

        The pointer moves only once the toast has stopped sliding in, and the toast is checked
        again under the still pointer, on every animation frame for `POINT_AT_SETTLE_MS`, so a
        toast that settles elsewhere fails the check.
        """
        toast = self._with_text(text, variants).first
        expect(toast).to_be_visible(timeout=TOAST_TIMEOUT_MS)
        point = self._visible_centre(self._settled_box(toast, text))
        if point is not None:
            self.page.mouse.move(*point)
        self._should_be_at(toast, text, point, "After the move")
        self._should_stay_at(toast, text, point, POINT_AT_SETTLE_MS)
        return self

    @step
    def should_show_only_one(self, text: str, variant: str):
        """Exactly one toast of the variant is open, and its whole text is `text`.

        Once the toast is seen, the cursor moves off the toasts, as hovering a toast holds it
        open, and the moment it was seen is kept for `should_close_between`.
        """
        toast = self._with_text(text, (variant,), exact=True)
        expect(toast.first).to_be_visible(timeout=TOAST_TIMEOUT_MS)
        self.shown_at = time.monotonic()
        self.page.mouse.move(0, 0)
        expect(self._toasts((variant,))).to_have_count(1)
        expect(toast).to_have_count(1)
        return self

    @step
    def should_close_between(
        self, text: str, variant: str, min_open_ms: int, max_open_ms: int
    ):
        """The toast seen by `should_show_only_one` stays open at least `min_open_ms` and
        closes by itself within `max_open_ms` of being seen."""
        if self.shown_at is None:
            raise RuntimeError("call should_show_only_one first on this Toast instance")
        toast = self._with_text(text, (variant,), exact=True)
        elapsed_ms = (time.monotonic() - self.shown_at) * 1000
        expect(
            toast,
            f"The '{variant}' toast is still open {max_open_ms} ms after it was seen",
        ).to_have_count(0, timeout=max(max_open_ms - elapsed_ms, 1))
        open_ms = (time.monotonic() - self.shown_at) * 1000
        assert_that(
            open_ms,
            greater_than_or_equal_to(min_open_ms),
            f"The '{variant}' toast closed after {open_ms:.0f} ms",
        )
        return self

    @step
    def start_recording(self):
        """Keep every toast added to the page from now on, for the `should_have_recorded_*`
        checks. A page navigation drops the recording."""
        self.page.evaluate(_START_RECORDING_JS)
        return self

    def _recorded(self) -> list[dict]:
        recorded = self.page.evaluate(_RECORDED_JS)
        if recorded is None:
            raise RuntimeError(
                "no toast recording on this page: call start_recording first, "
                "and do not navigate away before the check"
            )
        return recorded

    @step
    def should_have_recorded_none_with(self, text: str):
        """No toast added since `start_recording` showed the text, even one already closed."""
        matching = [
            toast["text"] for toast in self._recorded() if text in toast["text"]
        ]
        assert_that(matching, empty(), f"Toasts showing '{text}' were shown")
        return self

    @step
    def should_have_recorded_one(self, variant: str):
        """Exactly one toast of the variant was added since `start_recording`, even if it has
        closed since."""
        css_class = VARIANT_CLASSES[variant]
        matching = [
            toast["text"] for toast in self._recorded() if css_class in toast["classes"]
        ]
        assert_that(
            matching, has_length(1), f"'{variant}' toasts shown since recording started"
        )
        return self
