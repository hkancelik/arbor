"""Küçük bir xterm/VT100 terminal öykünücüsü (Qt'ye bağlı değil). Kabuk, vim, htop, less, mc gibi programların
çıktısını ızgaraya işler: renkler (16/256/24 bit), imleç hareketi, kaydırma bölgeleri, alternatif ekran, geri kaydırma."""
import unicodedata
from collections import deque

DEFAULT = -1
TRUE = 1 << 24            # 24 bit renk: TRUE | 0xRRGGBB
BOLD, DIM, ITALIC, UNDERLINE, REVERSE, STRIKE, HIDDEN = 1, 2, 4, 8, 16, 32, 64
# hücre: (karakter, ön renk, arka renk, öznitelikler); geniş karakterin ikinci yarısı karakter olarak ""
BLANK = (" ", DEFAULT, DEFAULT, 0)

DEC_GRAPHICS = str.maketrans("`abcdefghijklmnopqrstuvwxyz{|}~",
                             "◆▒␉␌␍␊°±␤␋┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·")


def char_width(ch):
    if ch < " " or ch == "\x7f":
        return 0
    if ord(ch) < 0x300:
        return 1
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


class Screen:
    def __init__(self, cols=80, rows=24, scrollback=5000, reply=None):
        self.reply = reply or (lambda _b: None)
        self.cols, self.rows = cols, rows
        self.history = deque(maxlen=scrollback)
        self.pushed = 0                       # geri kaydırmaya şimdiye dek atılan toplam satır
        self.title = ""
        self.cwd_hint = ""                    # OSC 7 ile bildirilen klasör
        self.alt = False
        self._saved_main = None
        self.app_cursor = False
        self.bracketed = False
        self.mouse = 0                        # 0 kapalı, 1000/1002/1003
        self.mouse_sgr = False
        self.focus_events = False
        self._state = "ground"
        self._buf = ""
        self._reset()

    # ---------- durum ----------
    def _reset(self):
        self.cells = [[BLANK] * self.cols for _ in range(self.rows)]
        self.x = self.y = 0
        self.wrap_pending = False
        self.fg = self.bg = DEFAULT
        self.attr = 0
        self.top, self.bottom = 0, self.rows - 1
        self.autowrap = True
        self.origin = False
        self.insert = False
        self.cursor_visible = True
        self.tabs = set(range(8, self.cols, 8))
        self.saved = (0, 0, DEFAULT, DEFAULT, 0, False)
        self.charset = [None, None]           # None: ASCII, "0": DEC çizgi
        self.gl = 0
        self._leave_alt(keep=True)
        self.history.clear()

    def resize(self, cols, rows):
        cols, rows = max(2, cols), max(1, rows)
        if (cols, rows) == (self.cols, self.rows):
            return
        if rows < self.rows and not self.alt:
            # alttaki boş satırlar önce atılır, imleci taşıyan satırlar geri kaydırmaya gider
            drop = self.rows - rows
            while drop and self.cells and self.y < len(self.cells) - 1 and self._row_blank(self.cells[-1]):
                self.cells.pop()
                drop -= 1
            while drop:
                self.history.append(self.cells.pop(0))
                self.pushed += 1
                self.y = max(0, self.y - 1)
                drop -= 1
        for r in self.cells:
            if len(r) < cols:
                r.extend([BLANK] * (cols - len(r)))
            else:
                del r[cols:]
        while len(self.cells) < rows:
            self.cells.append([BLANK] * cols)
        self.cols, self.rows = cols, rows
        self.top, self.bottom = 0, rows - 1
        self.x = min(self.x, cols - 1)
        self.y = min(self.y, rows - 1)
        self.wrap_pending = False
        self.tabs = set(range(8, cols, 8))
        if self._saved_main is not None:
            self._saved_main = None if len(self._saved_main[0]) != rows else self._saved_main

    @staticmethod
    def _row_blank(row):
        return all(c[0] == " " and c[2] == DEFAULT for c in row)

    def _enter_alt(self):
        if self.alt:
            return
        self._saved_main = (self.cells, self.x, self.y, self.top, self.bottom)
        self.cells = [[BLANK] * self.cols for _ in range(self.rows)]
        self.alt = True
        self.top, self.bottom = 0, self.rows - 1

    def _leave_alt(self, keep=False):
        if not self.alt:
            return
        self.alt = False
        saved, self._saved_main = self._saved_main, None
        if saved and len(saved[0]) == self.rows and not keep:
            self.cells, self.x, self.y, self.top, self.bottom = saved
            self.x = min(self.x, self.cols - 1)
            for r in self.cells:
                if len(r) != self.cols:
                    r.extend([BLANK] * (self.cols - len(r)))
                    del r[self.cols:]
        else:
            self.cells = [[BLANK] * self.cols for _ in range(self.rows)]
            self.top, self.bottom = 0, self.rows - 1

    # ---------- yazma ----------
    def _blank(self):
        return (" ", DEFAULT, self.bg, 0)

    def _new_row(self):
        b = self._blank()
        return [b] * self.cols

    def _scroll_up(self, n=1):
        for _ in range(n):
            row = self.cells.pop(self.top)
            if not self.alt and self.top == 0:
                self.history.append(row)
                self.pushed += 1
            self.cells.insert(self.bottom, self._new_row())

    def _scroll_down(self, n=1):
        for _ in range(n):
            self.cells.pop(self.bottom)
            self.cells.insert(self.top, self._new_row())

    def _linefeed(self):
        if self.y == self.bottom:
            self._scroll_up()
        elif self.y < self.rows - 1:
            self.y += 1

    def _put(self, ch):
        w = char_width(ch)
        if w == 0:
            # birleştirici karakter: öncekine eklenir
            px, py = self.x - (0 if self.wrap_pending else 1), self.y
            if px >= 0:
                c = self.cells[py][px]
                if c[0] == "" and px > 0:
                    px -= 1
                    c = self.cells[py][px]
                self.cells[py][px] = (c[0] + ch,) + c[1:]
            return
        if self.wrap_pending:
            if self.autowrap:
                self.x = 0
                self._linefeed()
            self.wrap_pending = False
        if w == 2 and self.x == self.cols - 1:
            if self.autowrap:
                self.cells[self.y][self.x] = self._blank()
                self.x = 0
                self._linefeed()
            else:
                return
        row = self.cells[self.y]
        if self.insert:
            for _ in range(w):
                row.insert(self.x, self._blank())
                row.pop()
        row[self.x] = (ch, self.fg, self.bg, self.attr)
        if w == 2:
            row[self.x + 1] = ("", self.fg, self.bg, self.attr)
        self.x += w
        if self.x >= self.cols:
            self.x = self.cols - 1
            self.wrap_pending = True

    def _bounds(self):
        return (self.top, self.bottom) if self.origin else (0, self.rows - 1)

    def _goto(self, row, col):
        lo, hi = self._bounds()
        self.y = min(max(row + (self.top if self.origin else 0), lo), hi)
        self.x = min(max(col, 0), self.cols - 1)
        self.wrap_pending = False

    # ---------- ayrıştırıcı ----------
    def feed(self, data):
        for ch in data:
            st = self._state
            if st == "ground":
                self._ground(ch)
            elif st == "esc":
                self._esc(ch)
            elif st == "csi":
                if "@" <= ch <= "~":
                    self._state = "ground"
                    self._csi(self._buf, ch)
                elif ch == "\x1b":
                    self._state, self._buf = "esc", ""
                elif ch < " " and ch not in "\x1b":
                    self._ground(ch)          # CSI içinde gelen denetim karakterleri yine çalışır
                else:
                    self._buf += ch
                    if len(self._buf) > 64:
                        self._state = "ground"
            elif st == "osc":
                if ch == "\x07" or ch == "\x9c":
                    self._state = "ground"
                    self._osc(self._buf)
                elif ch == "\x1b":
                    self._state = "osc_esc"
                else:
                    self._buf += ch
                    if len(self._buf) > 4096:
                        self._state = "ground"
            elif st == "osc_esc":
                self._state = "ground"
                if ch == "\\":
                    self._osc(self._buf)
                else:
                    self._ground(ch)
            elif st == "str":                  # DCS/APC/PM/SOS: bitişine kadar yutulur
                if ch == "\x07" or ch == "\x9c":
                    self._state = "ground"
                elif ch == "\x1b":
                    self._state = "str_esc"
            elif st == "str_esc":
                self._state = "ground" if ch == "\\" else "str"
            elif st == "charset":
                self.charset[self._buf == ")" and 1 or 0] = "0" if ch == "0" else None
                self._state = "ground"
            elif st == "hash":
                if ch == "8":                  # DECALN: ekranı E ile doldur
                    self.cells = [[("E", DEFAULT, DEFAULT, 0)] * self.cols for _ in range(self.rows)]
                self._state = "ground"

    def _ground(self, ch):
        if ch >= " " and ch != "\x7f":
            if self.charset[self.gl] == "0":
                ch = ch.translate(DEC_GRAPHICS)
            self._put(ch)
        elif ch == "\n" or ch == "\x0b" or ch == "\x0c":
            self._linefeed()
            self.wrap_pending = False
        elif ch == "\r":
            self.x = 0
            self.wrap_pending = False
        elif ch == "\b":
            self.x = max(0, self.x - 1)
            self.wrap_pending = False
        elif ch == "\t":
            nxt = [t for t in self.tabs if t > self.x]
            self.x = min(nxt) if nxt else self.cols - 1
            self.wrap_pending = False
        elif ch == "\x1b":
            self._state, self._buf = "esc", ""
        elif ch == "\x0e":
            self.gl = 1
        elif ch == "\x0f":
            self.gl = 0
        elif ch == "\x9b":
            self._state, self._buf = "csi", ""

    def _esc(self, ch):
        self._state = "ground"
        if ch == "[":
            self._state, self._buf = "csi", ""
        elif ch == "]":
            self._state, self._buf = "osc", ""
        elif ch in "PX^_":
            self._state = "str"
        elif ch in "()":
            self._state, self._buf = "charset", ch
        elif ch == "#":
            self._state = "hash"
        elif ch == "7":
            self.saved = (self.x, self.y, self.fg, self.bg, self.attr, self.origin)
        elif ch == "8":
            self.x, self.y, self.fg, self.bg, self.attr, self.origin = self.saved
            self.x, self.y = min(self.x, self.cols - 1), min(self.y, self.rows - 1)
            self.wrap_pending = False
        elif ch == "D":
            self._linefeed()
        elif ch == "E":
            self.x = 0
            self._linefeed()
        elif ch == "M":
            if self.y == self.top:
                self._scroll_down()
            elif self.y > 0:
                self.y -= 1
        elif ch == "H":
            self.tabs.add(self.x)
        elif ch == "c":
            self._reset()
        elif ch == "=" or ch == ">":
            pass
        elif ch == "\x1b":
            self._state = "esc"

    def _osc(self, s):
        num, _, arg = s.partition(";")
        if num in ("0", "2"):
            self.title = arg
        elif num == "7" and arg.startswith("file://"):
            rest = arg[7:]
            path = rest[rest.find("/"):] if "/" in rest else ""
            from urllib.parse import unquote
            self.cwd_hint = unquote(path)

    # ---------- CSI ----------
    @staticmethod
    def _params(s):
        out = []
        for p in s.replace(":", ";").split(";"):
            try:
                out.append(int(p))
            except ValueError:
                out.append(-1 if p == "" else 0)
        return out or [-1]

    def _csi(self, buf, final):
        private = buf[:1] in ("?", ">", "<", "=")
        prefix = buf[:1] if private else ""
        body = buf[1:] if private else buf
        inter = ""
        while body and body[-1] in " !\"#$%&'()*+,-./":
            inter = body[-1] + inter
            body = body[:-1]
        p = self._params(body)

        def n(i=0, d=1):
            v = p[i] if i < len(p) else -1
            return d if v <= 0 else v

        if prefix == "?" and final in "hl":
            on = final == "h"
            for m in p:
                self._dec_mode(m, on)
            return
        if prefix == ">" and final == "c":
            self.reply(b"\x1b[>0;0;0c")
            return
        if prefix or inter:
            return
        if final == "m":
            self._sgr(p)
        elif final == "A":
            self.y = max(self.top if self.y >= self.top else 0, self.y - n())
            self.wrap_pending = False
        elif final in "Be":
            self.y = min(self.bottom if self.y <= self.bottom else self.rows - 1, self.y + n())
            self.wrap_pending = False
        elif final in "Ca":
            self.x = min(self.cols - 1, self.x + n())
            self.wrap_pending = False
        elif final == "D":
            self.x = max(0, self.x - n())
            self.wrap_pending = False
        elif final == "E":
            self.x = 0
            self.y = min(self.rows - 1, self.y + n())
            self.wrap_pending = False
        elif final == "F":
            self.x = 0
            self.y = max(0, self.y - n())
            self.wrap_pending = False
        elif final in "G`":
            self.x = min(self.cols - 1, n() - 1)
            self.wrap_pending = False
        elif final == "d":
            self._goto(n() - 1, self.x)
        elif final in "Hf":
            self._goto(n(0) - 1, n(1) - 1)
        elif final == "J":
            self._erase_display(p[0] if p[0] >= 0 else 0)
        elif final == "K":
            self._erase_line(p[0] if p[0] >= 0 else 0)
        elif final == "L":
            if self.top <= self.y <= self.bottom:
                for _ in range(min(n(), self.bottom - self.y + 1)):
                    self.cells.pop(self.bottom)
                    self.cells.insert(self.y, self._new_row())
                self.x = 0
        elif final == "M":
            if self.top <= self.y <= self.bottom:
                for _ in range(min(n(), self.bottom - self.y + 1)):
                    self.cells.pop(self.y)
                    self.cells.insert(self.bottom, self._new_row())
                self.x = 0
        elif final == "@":
            row = self.cells[self.y]
            for _ in range(min(n(), self.cols - self.x)):
                row.insert(self.x, self._blank())
                row.pop()
        elif final == "P":
            row = self.cells[self.y]
            for _ in range(min(n(), self.cols - self.x)):
                row.pop(self.x)
                row.append(self._blank())
        elif final == "X":
            row = self.cells[self.y]
            for i in range(self.x, min(self.cols, self.x + n())):
                row[i] = self._blank()
        elif final == "S":
            self._scroll_up(n())
        elif final == "T":
            self._scroll_down(n())
        elif final == "r":
            t, b = n(0) - 1, (p[1] if len(p) > 1 and p[1] > 0 else self.rows) - 1
            if 0 <= t < b < self.rows:
                self.top, self.bottom = t, b
                self._goto(0, 0)
        elif final == "s":
            self.saved = (self.x, self.y, self.fg, self.bg, self.attr, self.origin)
        elif final == "u":
            self._esc("8")
        elif final == "g":
            if p[0] == 3:
                self.tabs.clear()
            elif p[0] in (-1, 0):
                self.tabs.discard(self.x)
        elif final == "h" or final == "l":
            if 4 in p:
                self.insert = final == "h"
        elif final == "n":
            if p[0] == 5:
                self.reply(b"\x1b[0n")
            elif p[0] == 6:
                row = self.y - (self.top if self.origin else 0) + 1
                self.reply(f"\x1b[{row};{self.x + 1}R".encode())
        elif final == "c":
            if p[0] <= 0:
                self.reply(b"\x1b[?62;22c")
        elif final == "b":                      # REP: son karakteri yinele
            c = self.cells[self.y][max(0, self.x - 1)][0]
            for _ in range(min(n(), 500)):
                self._put(c or " ")

    def _dec_mode(self, m, on):
        if m == 1:
            self.app_cursor = on
        elif m == 6:
            self.origin = on
            self._goto(0, 0)
        elif m == 7:
            self.autowrap = on
        elif m == 25:
            self.cursor_visible = on
        elif m in (47, 1047, 1049):
            if on:
                if m == 1049:
                    self.saved = (self.x, self.y, self.fg, self.bg, self.attr, self.origin)
                self._enter_alt()
            else:
                self._leave_alt()
                if m == 1049:
                    self._esc("8")
        elif m == 2004:
            self.bracketed = on
        elif m in (1000, 1002, 1003):
            self.mouse = m if on else 0
        elif m == 1006:
            self.mouse_sgr = on
        elif m == 1004:
            self.focus_events = on

    def _erase_display(self, mode):
        b = self._blank()
        if mode == 0:
            self._erase_line(0)
            for y in range(self.y + 1, self.rows):
                self.cells[y] = [b] * self.cols
        elif mode == 1:
            self._erase_line(1)
            for y in range(0, self.y):
                self.cells[y] = [b] * self.cols
        elif mode in (2, 3):
            for y in range(self.rows):
                self.cells[y] = [b] * self.cols
            if mode == 3:
                self.history.clear()

    def _erase_line(self, mode):
        b = self._blank()
        row = self.cells[self.y]
        if mode == 0:
            lo, hi = self.x, self.cols
        elif mode == 1:
            lo, hi = 0, self.x + 1
        else:
            lo, hi = 0, self.cols
        for i in range(lo, hi):
            row[i] = b

    def _sgr(self, p):
        i = 0
        while i < len(p):
            v = p[i]
            if v <= 0:
                self.fg = self.bg = DEFAULT
                self.attr = 0
            elif v == 1:
                self.attr |= BOLD
            elif v == 2:
                self.attr |= DIM
            elif v == 3:
                self.attr |= ITALIC
            elif v == 4:
                self.attr |= UNDERLINE
            elif v in (5, 6):
                pass
            elif v == 7:
                self.attr |= REVERSE
            elif v == 8:
                self.attr |= HIDDEN
            elif v == 9:
                self.attr |= STRIKE
            elif v == 22:
                self.attr &= ~(BOLD | DIM)
            elif v == 23:
                self.attr &= ~ITALIC
            elif v == 24:
                self.attr &= ~UNDERLINE
            elif v == 27:
                self.attr &= ~REVERSE
            elif v == 28:
                self.attr &= ~HIDDEN
            elif v == 29:
                self.attr &= ~STRIKE
            elif 30 <= v <= 37:
                self.fg = v - 30
            elif v == 39:
                self.fg = DEFAULT
            elif 40 <= v <= 47:
                self.bg = v - 40
            elif v == 49:
                self.bg = DEFAULT
            elif 90 <= v <= 97:
                self.fg = v - 90 + 8
            elif 100 <= v <= 107:
                self.bg = v - 100 + 8
            elif v in (38, 48):
                col = None
                if i + 1 < len(p) and p[i + 1] == 5 and i + 2 < len(p):
                    col = max(0, min(255, p[i + 2]))
                    i += 2
                elif i + 1 < len(p) and p[i + 1] == 2 and i + 4 < len(p):
                    r, g, b = (max(0, min(255, c)) for c in p[i + 2:i + 5])
                    col = TRUE | (r << 16) | (g << 8) | b
                    i += 4
                if col is not None:
                    if v == 38:
                        self.fg = col
                    else:
                        self.bg = col
            i += 1

    # ---------- dışarıya ----------
    def line(self, index):
        """Geri kaydırma + ekran birleşik satır listesinde `index`. 0 en eski satırdır."""
        h = len(self.history)
        return self.history[index] if index < h else self.cells[index - h]

    def text_of(self, row, c0=0, c1=None):
        return "".join(c[0] for c in row[c0:c1]).rstrip()
