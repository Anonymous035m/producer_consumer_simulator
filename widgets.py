"""widgets.py - small custom Tkinter widgets (rounded buttons/cards, animated buffer)."""
import time
import tkinter as tk

# ---- palette -------------------------------------------------------------
HEAD_BG = "#0E4F5C"      # dark teal title bar
LOG_BG = "#0B3A45"       # dark teal log panel
LOG_FG = "#D6EEF0"
WORK_BG = "#F1F3F5"      # light-grey workspace
CARD = "#FFFFFF"
TILE = "#F0F6F7"
BORDER = "#D5DCE1"
TEXT = "#1F2D33"
MUTED = "#6B7A83"
TEAL = "#127A8A"
TEAL_HOVER = "#0F6573"
GREEN = "#2E9E5B"        # active / running
GREEN_DARK = "#237A46"
ORANGE = "#F28C28"       # waiting / blocked
ORANGE_HOVER = "#D97A1C"
SLATE = "#8FA3AD"        # ready / idle
DISABLED = "#C9D2D8"

FAMILY = "Segoe UI"
MONO = "Consolas"


def font(px, bold=False, mono=False):
    """Fonts are given in pixels (negative size) so layout stays identical at any DPI scale."""
    fam = MONO if mono else FAMILY
    return (fam, -px, "bold") if bold else (fam, -px)


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class RoundedButton(tk.Canvas):
    def __init__(self, parent, text, command, bg=TEAL, hover=TEAL_HOVER, fg="white",
                 width=110, height=34, radius=12, size=12):
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0)
        self._text, self._cmd, self._bg, self._hover_bg, self._fg = text, command, bg, hover, fg
        self._r, self._font = radius, font(size, bold=True)
        self._enabled, self._over = True, False
        self.configure(cursor="hand2")
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        fill = DISABLED if not self._enabled else (self._hover_bg if self._over else self._bg)
        round_rect(self, 1, 1, w - 1, h - 1, self._r, fill=fill, outline="")
        self.create_text(w / 2, h / 2, text=self._text, fill="white" if self._enabled else "#F5F7F8",
                         font=self._font)

    def _enter(self, _e):
        self._over = True
        self._draw()

    def _leave(self, _e):
        self._over = False
        self._draw()

    def _click(self, e):
        if self._enabled and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self._cmd()

    def set_enabled(self, flag):
        flag = bool(flag)
        if flag != self._enabled:
            self._enabled = flag
            self.configure(cursor="hand2" if flag else "arrow")
            self._draw()

    def set_text(self, text):
        if text != self._text:
            self._text = text
            self._draw()


class Card(tk.Canvas):
    """Rounded panel. Put child widgets into card.body."""

    def __init__(self, parent, height=100, bg=CARD, outline=BORDER, radius=14, pad=12):
        super().__init__(parent, width=10, height=height, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self._fill, self._outline, self._r, self._pad, self._ow = bg, outline, radius, pad, 1
        self.body = tk.Frame(self, bg=bg)
        self._win = self.create_window(pad, pad, anchor="nw", window=self.body)
        self.bind("<Configure>", self._on_conf)

    def _on_conf(self, e):
        self.delete("bg")
        round_rect(self, 1, 1, e.width - 1, e.height - 1, self._r, fill=self._fill,
                   outline=self._outline, width=self._ow, tags="bg")
        self.tag_lower("bg")
        self.itemconfigure(self._win, width=max(1, e.width - 2 * self._pad),
                           height=max(1, e.height - 2 * self._pad))

    def set_outline(self, color, width=1):
        self._outline, self._ow = color, width
        self.itemconfigure("bg", outline=color, width=width)


class BufferView(tk.Canvas):
    """Draws the bounded buffer, IN/OUT pointers and the item enter/leave animation."""
    ANIM = 0.45

    def __init__(self, parent):
        super().__init__(parent, width=10, height=10, bg=CARD, highlightthickness=0, bd=0)
        self.snap = None
        self.anims = {}          # slot -> (kind, start_time, item)
        self._key = None
        self.bind("<Configure>", lambda e: self.render())

    def clear(self):
        self.anims.clear()
        self.snap = None
        self._key = None
        self.render()

    def set_snapshot(self, snap):
        self.snap = snap

    def animate(self, kind, slot, item):
        self.anims[slot] = (kind, time.time(), item)

    def render_if_needed(self):
        s = self.snap
        key = None if s is None else (tuple(s["slots"]), s["in"], s["out"], s["count"])
        if self.anims or key != self._key:
            self._key = key
            self.render()

    def render(self):
        self.delete("all")
        W, H = self.winfo_width(), self.winfo_height()
        self.create_text(4, 4, anchor="nw", text="Shared Buffer (Bounded)", font=font(16, True), fill=TEXT)
        self.create_text(4, 28, anchor="nw", text="Circular FIFO queue: insert at IN, remove at OUT",
                         font=font(11), fill=MUTED)
        s = self.snap
        if not s or W < 50:
            return
        cap, slots = s["cap"], s["slots"]
        gap = 8
        sw = max(30, min(86, (W - 8 - gap * (cap - 1)) / cap))
        sh = min(sw * 1.1, 96)
        x0 = (W - (cap * sw + (cap - 1) * gap)) / 2
        y0 = max(110, H * 0.42 - sh / 2)
        now = time.time()
        finished, chips = [], []
        for i in range(cap):
            x = x0 + i * (sw + gap)
            anim = self.anims.get(i)
            kind, p = None, 0.0
            if anim:
                kind, t0, aitem = anim
                p = (now - t0) / self.ANIM
                if p >= 1:
                    finished.append(i)
                    anim = None
            filled = slots[i] != 0 and not (anim and kind == "in")
            if filled:
                round_rect(self, x, y0, x + sw, y0 + sh, 12, fill=GREEN, outline=GREEN_DARK, width=2)
                self.create_text(x + sw / 2, y0 + sh / 2, text=str(slots[i]), fill="white", font=font(18, True))
            else:
                round_rect(self, x, y0, x + sw, y0 + sh, 12, fill="#EEF2F4",
                           outline=TEAL if anim else BORDER, width=2 if anim else 1)
            self.create_text(x + sw / 2, y0 + sh + 12, text="[%d]" % i, fill=MUTED, font=font(11))
            if anim:
                ease = 1 - (1 - min(p, 1)) ** 2
                if kind == "in":
                    cy, color = y0 - 120 * (1 - ease), GREEN
                else:
                    cy, color = y0 + 130 * ease, ORANGE
                chips.append((x, cy, sw, sh, color, aitem))
        for x, cy, w_, h_, color, item in chips:      # chips on top of the slots
            round_rect(self, x + 4, cy + 4, x + w_ - 4, cy + h_ - 4, 10, fill=color, outline="")
            self.create_text(x + w_ / 2, cy + h_ / 2, text=str(item), fill="white", font=font(18, True))
        for i in finished:
            self.anims.pop(i, None)
        # IN / OUT pointers
        ox = x0 + s["out"] * (sw + gap) + sw / 2
        ix = x0 + s["in"] * (sw + gap) + sw / 2
        self.create_text(ox, y0 - 14, text="OUT \u25BC", fill=ORANGE_HOVER, font=font(13, True))
        self.create_text(ix, y0 + sh + 34, text="\u25B2 IN", fill=TEAL, font=font(13, True))
        # status line
        cnt = s["count"]
        if cnt >= cap:
            msg, col = "BUFFER FULL \u2013 producers must wait (EMPTY = 0)", ORANGE_HOVER
        elif cnt == 0:
            msg, col = "BUFFER EMPTY \u2013 consumers must wait (FULL = 0)", ORANGE_HOVER
        else:
            msg, col = "%d of %d slots occupied" % (cnt, cap), GREEN_DARK
        self.create_text(W / 2, H - 18, text=msg, fill=col, font=font(14, True))
