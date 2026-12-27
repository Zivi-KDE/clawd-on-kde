"""Clawds Animationen: einmal in den RAM laden, in jeder Groesse gestochen scharf zeichnen.

Jedes Bild ist eine Liste von Rechtecken statt eines Pixelbilds. Gezeichnet wird direkt in
Geraetepixeln, deshalb gibt es kein Hochskalieren und damit weder Matsch noch Treppen.
Erzeugt wird die Datei von tools/export.ts.
"""
import gzip
import json
import math
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter

FINE = 64  # Koordinaten sind in 64steln eines Clawd-Pixels gespeichert
GRID = 32  # halbe Clawd-Pixel: was darauf liegt, rastet auf ganze Geraetepixel ein
CRISP = 4.0  # ab so vielen Geraetepixeln je Clawd-Pixel wird direkt gezeichnet, darunter geglaettet


class Clip:
    """Eine Animation: Bildnummern in fester Bildrate, optional mit Schleife."""

    def __init__(self, info: dict, base: int, helper: int):
        self.name = info["name"]
        self.loop = info["loop"]  # Bild, ab dem sie sich wiederholt, -1 = laeuft einmal
        self.soft = info["soft"]  # Schleifenende ueberblenden, weil Text auf dem Bildschirm springt
        self.seat = info["seat"]  # an welchem Computer, -1 = im Stehen
        self.width = base + info["room"] * helper  # Breite in Clawd-Pixeln
        self.frames = info["frames"]
        # Zu jedem Bild: das naechste, das anders aussieht. So lange muss nichts neu gezeichnet werden.
        self.until = [len(self.frames)] * len(self.frames)
        for i in range(len(self.frames) - 2, -1, -1):
            self.until[i] = self.until[i + 1] if self.frames[i] == self.frames[i + 1] else i + 1


class Library:
    def __init__(self, path: Path):
        raw = gzip.decompress(path.read_bytes())
        size = int.from_bytes(raw[:4], "little")
        head = json.loads(raw[4 : 4 + size])
        at = 4 + size + (-(4 + size) % 4)

        def take(count: int, kind) -> np.ndarray:
            nonlocal at
            part = np.frombuffer(raw, kind, count, at)
            at += part.nbytes
            return part

        starts = take(head["frames"] + 1, np.uint32)
        cells = take(head["cells"], np.uint32)
        table = take(head["rects"] * 6, np.int16).reshape(-1, 6)
        self.fps = head["fps"]
        self.height = head["height"]
        self.colors = [QColor(c) for c in head["colors"]]
        self.clips = {c["name"]: Clip(c, 96, 38) for c in head["clips"]}
        self._cells = [cells[a:b] for a, b in zip(starts[:-1].tolist(), starts[1:].tolist())]
        self._edges = table[:, :4].astype(np.float32)
        self._color = table[:, 4]
        self._moves = (1 - table[:, 5:6]).astype(np.float32)  # Bildschirminhalte gleiten nicht
        self._ways: dict[tuple[int, int], tuple | None] = {}
        # Farben fuer den live gezeichneten Clawd: vier Beine, zwei Arme, Koerper, zwei Augen
        clay, hand, ink = (head["colors"].index(c) for c in ("#d97757", "#bf5f3e", "#1f1e1d"))
        self._clawd = np.array([clay, hand, ink])
        self.standing = np.array([clay] * 7 + [ink] * 2, np.int16)

    def seconds(self, clip: Clip) -> float:
        return len(clip.frames) / self.fps

    def at(self, clip: Clip, t: float) -> tuple[int, float, int]:
        """Das wievielte Bild zum Zeitpunkt `t` dran ist, wie weit es zum naechsten ist, und in welcher Runde."""
        pos = max(0.0, t) * self.fps
        i, last = int(pos), len(clip.frames) - 1
        if i <= last:
            return i, pos - i, 0
        if clip.loop < 0:
            return last, 0.0, 0
        rounds, i = divmod(i - clip.loop, last + 1 - clip.loop)
        return clip.loop + i, pos - int(pos), rounds

    def edges(self, clip: Clip) -> np.ndarray:
        """Alle Rechtecke, die in einer Animation vorkommen."""
        return self._edges[np.unique(np.concatenate([self._cells[f] for f in set(clip.frames)]))]

    def look(self, clip: Clip, t: float):
        """Alle Rechtecke zum Zeitpunkt `t` und wie viele Sekunden das Bild noch genau so bleibt."""
        i, part, _ = self.at(clip, t)
        last = len(clip.frames) - 1
        j = i + 1 if i < last else clip.loop if clip.loop >= 0 and not clip.soft else i
        a, b = clip.frames[i], clip.frames[j]
        edges, colors = self.shapes(a)
        way = self.way(a, b) if a != b else None
        if way is None:
            return (edges, colors), (clip.until[i] - i - part) / self.fps
        edges = edges.copy()
        edges[way[0]] += way[1] * part
        return (edges, colors), 0.0

    def way(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray] | None:
        """Welche Teile von Bild `a` in Bild `b` weiterlaufen und wie weit sie bis dahin kommen; None, wenn keins.

        Taucht irgendwo ein Wort oder ein Funke auf, passen die Listen nicht mehr ganz zusammen. Dann wird von vorn
        und von hinten verglichen, und wenigstens Clawd selbst bewegt sich fluessig weiter.
        """
        if (a, b) not in self._ways:
            if len(self._ways) > 64:
                self._ways.clear()
            one, two = self._cells[a], self._cells[b]
            first, second = self._color[one], self._color[two]
            n = min(len(one), len(two))
            front = _agree(first[:n], second[:n])
            back = _agree(first[::-1][: n - front], second[::-1][: n - front])
            here = np.r_[0:front, len(one) - back : len(one)]
            there = np.r_[0:front, len(two) - back : len(two)]
            step = (self._edges[two[there]] - self._edges[one[here]]) * self._moves[one[here]]
            far = np.abs(step).max(axis=1, initial=0)
            goes = (far > 0) & (far < 8 * FINE)  # was weiter springt, ist etwas Neues
            if front < max(len(one), len(two)):
                goes &= np.isin(first[here], self._clawd)
                body = (first[here] == self._clawd[0]) & (np.ptp(self._edges[one[here]][:, ::2], axis=1) >= 16 * FINE)
                for part in (slice(0, front), slice(front, None)):  # Helfer sind schmaler und bleiben aus dem Spiel
                    if not body[part].any():
                        goes[part] = False
            self._ways[(a, b)] = (here[goes], step[goes]) if goes.any() else None
        return self._ways[(a, b)]

    def shapes(self, a: int) -> tuple[np.ndarray, np.ndarray]:
        """Kanten (links, oben, rechts, unten) und Farbnummern aller Rechtecke von Bild `a`."""
        one = self._cells[a]
        return self._edges[one], self._color[one]

    def draw(self, p: QPainter, shapes, sx: float, sy: float, x: float, y: float, tint: QColor | None = None):
        """Zeichnet mit `sx` mal `sy` Geraetepixeln je Clawd-Pixel; der Nullpunkt der Szene liegt bei x, y."""
        edges, colors = shapes
        at = edges * np.array((sx, sy, sx, sy), np.float32) / FINE
        if sy >= CRISP:
            at = np.where(np.mod(edges, GRID) == 0, np.rint(at), at)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fill, own = p.fillRect, self.colors
        for (x0, y0, x1, y1), c in zip(at.tolist(), colors.tolist()):
            if x1 > x0 and y1 > y0:
                fill(QRectF(x + x0, y + y0, x1 - x0, y1 - y0), tint or own[c])

    def image(self, shapes, sx: float, sy: float, width: int, height: int, x: float, y: float) -> QImage:
        """Dasselbe als eigenes Bild. Winzige Groessen werden groesser gezeichnet und sauber verkleinert."""
        more = 1 if sy >= CRISP else math.ceil(CRISP / sy)
        img = QImage(width * more, height * more, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        self.draw(p, shapes, sx * more, sy * more, x * more, y * more)
        p.end()
        if more == 1:
            return img
        return img.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _agree(a: np.ndarray, b: np.ndarray) -> int:
    """Wie viele Eintraege von vorn uebereinstimmen."""
    same = a == b
    return len(same) if same.all() else int(same.argmin())
