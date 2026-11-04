"""Motion mixin for Deck: fade between slides and one-click-per-item entrances on the components.

Off unless the brand sets `[deck] motion = true` or the deck is built with `Deck(..., motion=True)`.
`animate()` works either way, for shapes drawn freely.
"""

from __future__ import annotations

from contextlib import contextmanager

from pathlib import Path

from deck_motion import NS, P, Step, build_timing, set_transition

FADE_MS = 700
MORPH_MS = 1000
PREVIOUS_STATE = "office-docs:previous-module-state"   # alt-text marker of shapes shown only before the click
EMU_PER_IN = 914400


def _cnvpr(shape):
    return shape._element.find(".//" + P + "cNvPr")


def print_copy(src, dst) -> Path:
    """Copy of a deck for PDF/printing: module separators keep only their final state.

    A module-change separator holds the previous module's shapes too (they leave on the click); a static
    export would show both states overlaid. Returns dst."""
    from pptx import Presentation
    prs = Presentation(str(src))
    for slide in prs.slides:
        marked = [sh for sh in slide.shapes if _cnvpr(sh).get("descr") == PREVIOUS_STATE]
        if not marked:
            continue
        for sh in marked:
            sh._element.getparent().remove(sh._element)
        for t in slide._element.findall(P + "timing"):
            slide._element.remove(t)
    prs.save(str(dst))
    return Path(dst)


def has_module_changes(path) -> bool:
    """True if the deck has separators that need print_copy() for a clean static export."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        return any(PREVIOUS_STATE.encode() in z.read(n) for n in z.namelist()
                   if n.startswith("ppt/slides/slide") and n.endswith(".xml"))


class Motion:
    def _new_slide_motion(self, s) -> None:
        if getattr(self, "_morph_next", False):
            set_transition(s._element, "morph", MORPH_MS)
            self._morph_next = False
        elif self.motion:
            set_transition(s._element, "fade", FADE_MS)

    # ── modules ──
    def modules(self, names: list[str]):
        """Turn on module navigation: section_slide("NN", ...) becomes an animated module change and
        content slides carry a thin progress bar with the module number. Uses Morph (PowerPoint 2019+)."""
        if not names:
            raise ValueError("modules() needs at least one module name")
        self._modules = list(names)
        self._module = 0
        return self

    @staticmethod
    def _set(m: int) -> str:
        """Morph name suffix: alternates so a separator matches the slide before (N-1) and after (N)."""
        return "A" if m % 2 else "B"

    def _seg_geom(self, big: bool):
        n = len(self._modules)
        x0, x1, gap = self._m, self.W - self._m, 0.08
        seg_w = (x1 - x0 - gap * (n - 1)) / n
        y, h = (self.H - 1.0, 0.07) if big else (self.H - 0.14, 0.05)
        return x0, seg_w, gap, y, h

    def _module_bar(self, s, module: int, big: bool):
        x0, seg_w, gap, y, h = self._seg_geom(big)
        bar = self.rect(s, x0 + (module - 1) * (seg_w + gap), y, seg_w, h, fill="on_primary" if big else "accent")
        bar.name = f"!!module-bar-{self._set(module)}"
        return bar

    def _number_box(self, s):
        """(x, y) of the small module number: right end of the kicker line; None if it would cross text."""
        w, h = 1.2, 0.3
        x = self.W - self._m - w
        y = 0.5
        texts = [sh for sh in s.shapes if sh.has_text_frame and sh.width is not None]
        kicker = next((sh for sh in s.placeholders if sh.name != "title" and sh.has_text_frame
                       and sh.text_frame.text.strip() and sh.top / EMU_PER_IN < 1.2), None)
        if kicker is not None:
            y = kicker.top / EMU_PER_IN
        box = (x, y, x + w, y + h)
        for sh in texts:
            l, t = sh.left / EMU_PER_IN, sh.top / EMU_PER_IN
            r, b = l + sh.width / EMU_PER_IN, t + sh.height / EMU_PER_IN
            tol = 0.06
            inside = l <= box[0] + tol and t <= box[1] + tol and r >= box[2] - tol and b >= box[3] - tol
            apart = r <= box[0] + tol or l >= box[2] - tol or b <= box[1] + tol or t >= box[3] - tol
            if not (inside or apart):
                return None
        return x, y

    def _module_progress(self, s, big: bool = False) -> None:
        x0, seg_w, gap, y, h = self._seg_geom(big)
        track = self._mix("primary", "on_primary", 0.35) if big else "card_border"
        for i, name in enumerate(self._modules):
            x = x0 + i * (seg_w + gap)
            self.rect(s, x, y, seg_w, h, fill=track).name = f"!!module-seg-{i + 1}"
            if big:
                self.text(s, x, y + 0.16, seg_w, 0.3, f"{i + 1:02d} · {name}", size=11, color="on_primary")
        if not big and self._module:
            self._module_bar(s, self._module, big=False)
            spot = self._number_box(s)
            if spot is not None:
                num = self.text(s, spot[0], spot[1], 1.2, 0.3, f"{self._module:02d}", size=12,
                                color="accent", font="heading", bold=True, align="right")
                num.name = f"!!module-number-{self._set(self._module)}"

    def _module_state(self, s, n: int, label: str, title: str):
        """Number, kicker and title of module n on a separator; returns the three shapes."""
        num = self.text(s, self.W - 5.13, 0.95, 5.0, 5.5, f"{n:02d}", size=320, font="heading", bold=True,
                        color=self._mix("primary", "on_primary", 0.12), align="right", anchor="middle")
        num.name = f"!!module-number-{self._set(n)}"
        tw = min(7.6, self.W - 5.13 - self._m - 0.2)   # text stays left of the big number
        kicker = self.text(s, self._m, 2.55, tw, 0.4, label, size=14, color="on_primary", font="heading",
                           bold=True)
        head = self.text(s, self._m, 3.05, tw, 1.8, title, size=44, color="on_primary", font="heading",
                         bold=True)
        return num, kicker, head

    def _module_separator(self, number: str, title: str, kicker: str):
        try:
            n = int(number)
        except ValueError:
            raise ValueError(f"with modules(), section_slide number must be 1..{len(self._modules)}, "
                             f"got {number!r}") from None
        if not 1 <= n <= len(self._modules):
            raise ValueError(f"module {n} not in 1..{len(self._modules)} ({self._modules})")
        prev = n - 1 if self._module == n - 1 else 0
        self._module = n
        self._morph_next = False
        s = self.blank_slide("primary")
        set_transition(s._element, "morph", MORPH_MS)
        self._module_progress(s, big=True)
        num, kick, head = self._module_state(s, n, f"{kicker} {n:02d}".strip(), title)
        end_bar = self._module_bar(s, n, big=True)
        if prev:
            old = self._module_state(s, prev, f"{kicker} {prev:02d}".strip(), self._modules[prev - 1])
            old_bar = self._module_bar(s, prev, big=True)
            for sh in (*old, old_bar):
                _cnvpr(sh).set("descr", PREVIOUS_STATE)
            _, seg_w, gap, _, _ = self._seg_geom(big=True)
            dx = round((seg_w + gap) / self.W, 5)
            self._steps(s).extend([
                Step(old_bar.shape_id, effect="move", dx=dx, dur_ms=800),
                *(Step(sh.shape_id, effect="fade_out", start="with", dur_ms=350) for sh in old),
                Step(old_bar.shape_id, effect="disappear", start="with", delay_ms=800),
                Step(end_bar.shape_id, effect="appear", start="with", delay_ms=800),
                *(Step(sh.shape_id, effect="rise", start="with", delay_ms=300, dur_ms=600) for sh in (num, head, kick)),
            ])
            self._commit(s)
        self._morph_next = True
        return s

    def _steps(self, s) -> list[Step]:
        return self._anim.setdefault(s.slide_id, [])

    def _commit(self, s) -> None:
        build_timing(s._element, self._steps(s))

    def animate(self, s, shapes, effect: str = "rise", together: bool = False):
        """Reveal `shapes` on click, in order: one click each, or one click for all with `together`.
        effect: rise (fade + small upward float) or fade. Clicks add up across calls on the same slide."""
        steps = self._steps(s)
        for i, sh in enumerate(shapes):
            steps.append(Step(sh.shape_id, effect=effect, start="with" if together and i else "click"))
        self._commit(s)
        return s

    @contextmanager
    def _item(self, s, effect: str = "rise"):
        """Every shape drawn inside the block enters together on one click (no-op without motion)."""
        n0 = len(s.shapes)
        yield
        if not self.motion:
            return
        new = [sh.shape_id for sh in list(s.shapes)[n0:]]
        if new:
            self._steps(s).extend(Step(spid, effect=effect, start="with" if i else "click")
                                  for i, spid in enumerate(new))
            self._commit(s)

    def _animate_paragraphs(self, s, shape, top_level: list[bool]) -> None:
        """One click per top-level paragraph; sub-items (False) enter with their parent."""
        if not self.motion:
            return
        self._steps(s).extend(Step(shape.shape_id, para=i, start="click" if top or not i else "with")
                              for i, top in enumerate(top_level))
        self._commit(s)
