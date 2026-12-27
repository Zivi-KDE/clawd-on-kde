#!/usr/bin/env python3
"""Clawd Overlay: kleines Desktop-Maskottchen fuer Claude Code.

Das Fenster liegt unsichtbar ueber dem ganzen Bildschirm und laesst alle Klicks durch, die nicht Clawd treffen.
Darauf bewegt er sich selbst. Nur so kommt er buendig an jeden Rand und nie darueber hinaus: Verschoebe KWin ein
kleines Fenster, duerfte es halb verschwinden, kaeme aber nicht ueber die Leiste.
"""
import argparse
import json
import math
import os
import random
import signal
import socket
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy startet sonst einen Thread je Kern

import numpy as np
from PyQt6.QtCore import (
    QEvent, QFileSystemWatcher, QLocale, QObject, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QSocketNotifier, Qt, QTimer,
    pyqtSlot,
)
from PyQt6.QtDBus import QDBus, QDBusConnection, QDBusMessage
from PyQt6.QtGui import QAction, QColor, QImage, QLinearGradient, QPainter, QRegion
from PyQt6.QtWidgets import QApplication, QMenu, QToolTip, QWidget

import hook
from clips import CRISP, FINE, Clip, Library

BASE_DIR = Path(__file__).resolve().parent
CLIPS_FILE = BASE_DIR / "assets" / "clips.bin.gz"
CONFIG_FILE = BASE_DIR / "config.json"
STATE_FILE = Path(hook.STATE_FILE)
TITLE = "Clawd Overlay"
# Alle sichtbaren Texte stehen als Paar da: englisch, deutsch. Deutsch spricht er nur, wenn das System es auch tut.
IS_GERMAN = next((name for name in QLocale.system().uiLanguages() if name in ("en", "de")), "en") == "de"
HELP = (
    "Clawd: drag = move | scroll = resize | right-click = menu",
    "Clawd: Ziehen = Bewegen | Mausrad = Größe | Rechtsklick = Menü",
)

MIN_SIZE = 60
MAX_SIZE = 8000  # nur ein Schutz: Schluss ist schon, wenn er selbst so hoch ist wie der Bildschirm
WHEEL_STEP = 15  # so viele Pixel mindestens je Rasterung des Mausrads
WHEEL_GROWTH, WHEEL_GROWTH_BIG, BIG = 1.08, 1.12, 400  # sonst 8 %, ab 400 px 12 %
MAGNET = 8  # so nah am Bildschirmrand abgesetzt, stellt er sich buendig daran

# ---- Masse der Szene, in Clawd-Pixeln ----
UNIT = 1 / 72  # Clawd-Pixel je Pixel Groesse: gleiche Flaeche wie die alte quadratische Box, nur unverzerrt
STAGE = 96  # Breite einer Szene
FEET = 36  # Clawds Mitte darin
FLOOR = 48  # Bodenhoehe
ABOVE = 14  # Luft ueber der Szene, in der sich alles weich aufloest
BREATH, BREATH_TIME = 0.6, 3.6  # so weit senkt er sich beim Atmen, und wie viele Sekunden ein Atemzug dauert
FIGURE = (-16.0, -20.0, 16.0, 0.0)  # er selbst, wenn er dasteht, von den Fuessen aus: links, oben, rechts, unten

# ---- Zeiten in Sekunden ----
BLEND = 0.18  # Ueberblenden am selben Platz
DUCK, RISE = 0.22, 0.43  # abtauchen und wieder auftauchen, wenn er den Platz wechselt
FADE_IN, FADE_OUT = 0.3, 0.2
LEAST, LEAST_WORK = 0.8, 1.6  # so lange bleibt eine Szene mindestens, damit schnelle Schritte nicht flackern
TEST_FOR = 6.5  # so lange laeuft eine Schleife aus dem Menue
ASLEEP_AFTER = 300
STUCK_AFTER = 1800  # angeblich noch bei der Arbeit, aber ewig kein Ereignis mehr
IMPATIENT_AFTER = 45
ASKS_FOR = 60  # danach fragt er nur noch ab und zu: vielleicht laeuft der erlaubte Befehl ja laengst

# ---- Bilder je Sekunde: sonst, und wenn er Strom spart. Immer so, dass es mit der Bildrate des Bildschirms aufgeht ----
MOVES = (120, 60)  # Ziehen, Zoom, Uebergaenge
PLAYS = (60, 30)  # eine Szene laeuft
BREATHES = (30, 15)  # er steht nur da; hoechstens so viele, meist reichen weniger
SLEEPS = (10, 5)
SEEN = 0.25  # um so viele Geraetepixel muss sich etwas bewegen, damit sich ein neues Bild lohnt

# ---- Was es gibt ----
SEATS = 5  # verschiedene Computer, einer je Auftrag
AT_DESK = {
    "command", "edit", "read", "web", "reply", "thinking-again", "offline", "oops", "passed",
    "agents", "failed", "plane", "screens", "letter-in", "letter-out",
}
ON_BOTH = {"click", "love"}  # gibt es im Stehen und am Schreibtisch
WORK = {"command", "edit", "read", "web", "reply"}
SOLO = WORK | {"thinking", "thinking-again"}  # hier wird er irgendwann ungeduldig
SPECIAL = {"arrivals", "rocket", "passed", "oops", "failed", "party", "trophy"}  # wird immer zu Ende gespielt
# Was nach etwas Einmaligem kommt; alles Uebrige endet im Leerlauf.
THEN = dict.fromkeys(
    ("letter-in", "letter-out", "plane", "screens", "background", "oops", "passed", "rocket", "failed"), "thinking-again"
)
MENU = [
    (("At work", "Bei der Arbeit"), {
        "thinking": ("Thinks", "Denkt nach"),
        "thinking-again": ("Thinks at his desk", "Denkt am Schreibtisch"),
        "command": ("Types a command", "Tippt einen Befehl"),
        "edit": ("Edits code", "Ändert Code"),
        "read": ("Reads", "Liest"),
        "web": ("Browses the web", "Surft im Web"),
        "reply": ("Writes a reply", "Schreibt eine Antwort"),
        "agents": ("Works with helpers", "Helfer arbeiten mit"),
        "compact": ("Squashes the conversation", "Presst das Gespräch zusammen"),
        "background": ("Command runs in the background", "Befehl läuft im Hintergrund"),
    }),
    (("Successes", "Erfolge"), {
        "done": ("Jumps for joy", "Freudensprung"),
        "passed": ("Green check mark", "Grüner Haken"),
        "trophy": ("Lifts the trophy", "Hebt den Pokal"),
        "party": ("Confetti party", "Konfetti-Party"),
        "rocket": ("Rocket launch", "Raketenstart"),
    }),
    (("Reactions", "Reaktionen"), {
        "click": ("Waves", "Winkt"),
        "love": ("Hearts", "Herzchen"),
        "dance": ("Dances", "Tanzt"),
        "dizzy": ("Dizzy", "Schwindelig"),
        "carried": ("Dangles", "Baumelt"),
        "wakeup": ("Wakes with a start", "Schreckt hoch"),
    }),
    (("Waiting and mishaps", "Warten und Pannen"), {
        "question": ("Needs your answer", "Braucht deine Antwort"),
        "waiting": ("Hourglass", "Sanduhr"),
        "fishing": ("Fishes for a bug", "Angelt einen Bug"),
        "asleep": ("Sleeps", "Schläft"),
        "oops": ("Something went wrong", "Etwas ging schief"),
        "failed": ("A helper fails", "Helfer scheitert"),
        "offline": ("No connection", "Keine Verbindung"),
        "usage": ("Usage limit reached", "Limit erreicht"),
    }),
    (("Mail", "Post"), {
        "letter-in": ("A letter arrives", "Brief kommt an"),
        "letter-out": ("Sends a letter", "Brief geht raus"),
        "plane": ("Paper plane", "Papierflieger"),
        "screens": ("Video call", "Videoanruf"),
    }),
    (("Arrivals", "Ankommen"), {f"arrive-{i}": label for i, label in enumerate((
        ("Climbs up", "Klettert hoch"),
        ("Drops in", "Fällt herein"),
        ("Switches on", "Schaltet sich ein"),
        ("Comes up in a lift", "Kommt im Aufzug"),
        ("Pops up and waves", "Taucht auf und winkt"),
        ("Springs up", "Springt an der Feder"),
        ("Sprouts", "Sprießt"),
        ("Builds up", "Baut sich auf"),
        ("Is delivered", "Wird geliefert"),
    ))}),
    (("Pastimes", "Zeitvertreib"), {f"idle-{i}": label for i, label in enumerate((
        ("Looks around", "Schaut sich um"),
        ("Looks down", "Schaut nach unten"),
        ("Yawns", "Gähnt"),
        ("Stretches", "Streckt sich"),
        ("Taps his foot", "Tippt mit dem Fuß"),
        ("Sways", "Schaukelt"),
        ("Hums a tune", "Summt ein Lied"),
        ("Waves to himself", "Winkt vor sich hin"),
        ("Has a coffee", "Trinkt Kaffee"),
        ("Reads a little book", "Liest ein Büchlein"),
        ("Meets a butterfly", "Trifft einen Schmetterling"),
        ("Sits down for a bit", "Setzt sich kurz"),
        ("Goes for a stroll", "Geht spazieren"),
        ("Sneezes", "Niest"),
        ("Balances", "Balanciert"),
        ("Bounces a ball", "Prellt einen Ball"),
        ("Grows a sprout", "Lässt etwas wachsen"),
        ("Listens to music", "Hört Musik"),
        ("Catches a leaf", "Fängt ein Blatt"),
        ("Hides", "Versteckt sich"),
        ("Scratches his head", "Kratzt sich am Kopf"),
        ("Turns round", "Dreht sich um"),
        ("Blows a bubble", "Macht eine Kaugummiblase"),
        ("Sweeps up", "Fegt"),
    ))}),
]
YAWN = "idle-2"
IDLES = [*MENU[-1][1], "dance"]
NOWHERE = QRegion(0, 0, 1, 1)  # leer hiesse fuer Qt: das ganze Fenster nimmt Klicks an
# Wer wen unterbrechen darf
EVERYDAY, MOMENT, USER, DRAG = range(4)


def text(english: str, german: str) -> str:
    return german if IS_GERMAN else english


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def load_config() -> dict:
    try:
        return dict(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def save_config(cfg: dict):
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def smooth(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


class Spring:
    """Zieht einen Wert weich zu seinem Ziel; `bounce` unter 1 schwingt etwas nach."""

    def __init__(self, value: float, speed: float, bounce: float = 1.0):
        self.value = self.target = value
        self.speed, self.bounce, self.pace = speed, bounce, 0.0

    @property
    def rests(self) -> bool:
        return self.value == self.target and self.pace == 0

    def step(self, dt: float):
        while dt > 0 and not self.rests:
            h = min(0.004, dt)
            self.pace += (self.speed**2 * (self.target - self.value) - 2 * self.bounce * self.speed * self.pace) * h
            self.value += self.pace * h
            dt -= h
        near = 0.0008 * max(1.0, abs(self.target))
        if abs(self.target - self.value) < near and abs(self.pace) < near * self.speed:
            self.value, self.pace = self.target, 0.0


class Act:
    """Etwas, das er gerade tut. Ohne Animation steht er einfach da und wird live gezeichnet."""

    reach = FIGURE  # wie viel Platz es rund um seine Fuesse braucht

    def __init__(self, name: str, clip: Clip | None, since: float, rank: int = EVERYDAY, until: float = math.inf):
        self.name, self.clip, self.since, self.rank, self.until = name, clip, since, rank, until
        self.seat = clip.seat if clip else -1
        self.width = clip.width if clip else STAGE
        self.round = 0
        self.frozen = None  # ein festgehaltenes Bild, waehrend eine Schleife in ihren Anfang ueberblendet


class Mailbox(QObject):
    """Hier kommt an, was KWin und der Akku zu sagen haben. `subjects` nennt zu jedem Betreff, wen es angeht."""

    def __init__(self, parent: QObject, subjects: dict):
        super().__init__(parent)
        self.subjects = subjects

    @pyqtSlot(str)
    def told(self, message: str):
        for subject, what in json.loads(message).items():
            if subject in self.subjects:
                self.subjects[subject](what)

    @pyqtSlot(QDBusMessage)
    def power(self, message: QDBusMessage):
        changed = message.arguments()[1]
        if "OnBattery" in changed:
            self.subjects["battery"](changed["OnBattery"])


class Shade:
    """Der Schatten eines Bilds, winzig ausgerechnet: ein Punkt je Clawd-Pixel, fuer grosse Clawds glatt auf `fine` verfeinert."""

    def __init__(self, lib: Library, shapes, down: float, glow: float, fine: int):
        edges, colors = shapes
        self.key, self.since, self.images = None, 0.0, []
        self.edges, self.glow = edges, (glow, fine)
        self.x = self.y = self.w = self.h = 0
        if len(edges) == 0:
            return
        if down:
            edges = edges.copy()
            edges[:, 1::2] = np.minimum(edges[:, 1::2] + down * FINE, FLOOR * FINE)
        rim = 6
        (x0, y0), (x1, y1) = (edges[:, :2].min(axis=0) / FINE).tolist(), (edges[:, 2:].max(axis=0) / FINE).tolist()
        self.x, self.y = math.floor(x0) - rim, min(math.floor(y0), FLOOR - 5) - rim
        self.w, self.h = math.ceil(x1) + rim - self.x, max(math.ceil(y1), FLOOR) + rim - self.y
        img = QImage(self.w, self.h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        lib.draw(p, (edges, colors), 1, 1, -self.x, -self.y, QColor(0, 0, 0))
        p.end()
        bits = img.constBits()
        bits.setsize(self.w * self.h * 4)
        solid = np.frombuffer(bits, np.uint8).reshape(self.h, self.w, 4)[:, :, 3].astype(np.float32) / 255
        soft = blur(blur(solid))
        shadow = np.zeros_like(soft)
        shadow[1:] = 0.42 * soft[:-1]
        floor = FLOOR - self.y
        feet = solid[floor - 5 : floor].max(axis=0)[None, :]
        for _ in range(3):
            feet = blur(feet, up=False)
        for row, much in zip(range(floor - 2, floor + 4), (0.10, 0.34, 0.46, 0.34, 0.17, 0.05)):
            shadow[row] = np.maximum(shadow[row], feet[0] * much)
        if glow:
            self.images.append(tinted(finer(np.minimum(1, blur(blur(blur(soft))) * 0.85 * glow), fine), (255, 176, 128)))
        self.images.append(tinted(finer(shadow, fine), (18, 12, 10)))


class ClawdOverlay(QWidget):
    def __init__(self, watch_pid: int | None = None):
        super().__init__()
        self.lib = Library(CLIPS_FILE)
        self.watch_pid = watch_pid
        self.cfg = load_config()
        self.full = QSizeF(0, 0)  # der Bildschirm in Fensterpixeln, bei krummer Skalierung mit Nachkommastellen
        size = self.wanted_size()

        self.setWindowTitle(TITLE)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.setMouseTracking(True)

        # Bewegung
        self.zoom = Spring(size, 16)
        self.lift = Spring(0.0, 18, 0.55)  # Maus ueber ihm: hebt sich leicht
        self.jelly = Spring(0.0, 24, 0.28)  # staucht sich bei Klick und Landung
        self.gaze_x, self.gaze_y = Spring(0.0, 22), Spring(0.0, 22)
        # Platzbedarf der Szene. Dafuer rueckt er am Rand beiseite, und ist er zu gross dafuer, tritt er zurueck.
        self.reach = [Spring(edge, 13) for edge in FIGURE]
        self.slip_x, self.slip_y = Spring(0.0, 20), Spring(0.0, 20)  # rutscht nach dem Absetzen das letzte Stueck
        self.springs = (
            self.zoom, self.lift, self.jelly, self.gaze_x, self.gaze_y, *self.reach, self.slip_x, self.slip_y
        )
        self.blink_at = 0.0

        # Handlung
        now = time.perf_counter()
        self.born = self.now = self.last = now
        self.leaving: float | None = None
        self.computer = random.randrange(SEATS)
        self.act = Act("idle", None, now)
        self.before: Act | None = None  # was gerade weggeht
        self.turned = 0.0  # seit wann
        self.dives = False  # und ob er dafuer abtaucht
        self.cue: tuple[int, str] | None = None  # was als Naechstes gespielt werden soll, mit Rang
        self.mood, self.mood_since = "idle", 0.0  # was Claude zuletzt gemeldet hat
        self.event = ""  # und bei welchem Ereignis
        self.missed: str | None = None  # Arbeit, die schon wieder vorbei war, bevor sie zu sehen war
        self.stamp: tuple | None = None  # woran man sieht, dass die Zustandsdatei neu ist
        self.stirred = now  # letzte Regung, fuers Einschlafen
        self.fun_at = math.inf
        self.recent: list[str] = []

        # Platz
        self.area = QRect()  # der Bildschirm, auf dem er lebt
        self.screen_name = ""
        self.work: QRectF | None = None  # und wie viel davon neben der Leiste frei ist
        self.home: list = ["right", "bottom"]  # wo er steht: Pixel oder ein Rand, an dem er dann in jeder Groesse klebt
        self.feet, self.unit = (0.0, 0.0), 1.0  # wo und wie gross er gerade gezeichnet wird, in Geraetepixeln
        self.asked = 0.0  # wann KWin zuletzt die Flaeche zurechtgerueckt hat
        self.has_moved_in = False  # auf einen anderen Bildschirm, und KWin hat noch nicht geantwortet
        self.has_kwin = QApplication.platformName() == "wayland" and is_running("org.kde.KWin")

        # Maus
        self.press_at: QPointF | None = None
        self.grab = QPointF()  # wo er angefasst wurde, von den Fuessen aus
        self.dragging = False
        self.clicks: list[float] = []

        # Bild
        self.hertz = 60.0  # so viele Bilder je Sekunde zeigt sein Bildschirm
        self.due = 0.0  # wann das naechste Bild einer laufenden Szene faellig ist
        self.cost = 0.0  # wie viele Sekunden ein Bild zuletzt gekostet hat
        self.is_covered = False  # hinter einem Vollbildfenster
        self.is_on_battery = False
        self.layers: list[tuple] = []
        self.alpha = 0.0
        self.look = self.drawn = None
        self.is_up = False
        self.last_shown: tuple | None = None  # was zuletzt gezeichnet wurde
        self.hits: dict[str, tuple[list[QRectF], tuple]] = {}
        self.is_shade_late = False
        self.shadows: dict[int, Shade] = {}  # der letzte Schatten je Anzahl von Rechtecken, also praktisch je Szene
        self.grip = size  # Groesse des Klickbereichs: schrumpft erst, wenn das Mausrad ruht
        self.wake_timer = QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer, timeout=self.ask)
        self.save_timer = QTimer(self, singleShot=True, interval=500, timeout=self.settle)
        self.beats = 0
        self.poll_timer = QTimer(self, interval=1000, timeout=self.beat)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.poll)
        self.screen_timer = QTimer(self, singleShot=True, interval=400, timeout=self.find_screen)
        self.resize(16, 16)  # erst winzig: So haelt die Leiste das Fenster nicht kurz fuer ein bildschirmfuellendes
        self.watch()

    # ---- Fenster ----

    def begin(self) -> bool:
        """Breitet die Flaeche ueber den Bildschirm aus und tritt auf, sobald sie steht.

        Ein leeres Bild ist da schon gezeigt, denn vorher kennt KWin das Fenster nicht.
        """
        now = time.perf_counter()
        if not self.asked:
            self.mailbox = Mailbox(self, {"placed": self.placed, "covered": self.covered, "battery": self.powered})
            QDBusConnection.sessionBus().registerObject("/clawd", self.mailbox, QDBusConnection.RegisterOption.ExportAllSlots)
            self.watch_battery()
            app = QApplication.instance()
            app.screenAdded.connect(self.meet)
            app.screenRemoved.connect(self.look_around)
            for screen in app.screens():
                self.meet(screen)
            self.find_screen()
        if (self.size() != self.sheet() or self.work is None) and now - self.asked < 0.6:
            return False
        if self.size() != self.sheet():
            self.setFixedSize(self.sheet())
        self.is_up = True
        self.home = self.places().get(self.screen_name) or self.corner()
        self.born = self.now = self.last = self.stirred = now
        self.act = self.staged("arrivals", MOMENT)
        self.make_room(at_once=True)
        self.beat()
        self.poll_timer.start()
        self.aim()
        return True

    def meet(self, screen):
        """Ein Bildschirm, neu oder schon da: Auch Aufloesung, Skalierung und Bildrate koennen sich spaeter aendern."""
        screen.geometryChanged.connect(self.look_around)
        screen.refreshRateChanged.connect(self.look_around)
        self.look_around()

    def look_around(self, *_):
        self.screen_timer.start()  # meist aendert sich mehreres auf einmal

    def find_screen(self):
        """Der Bildschirm, auf dem er zuletzt stand; gibt es den gerade nicht, der, auf dem das Fenster aufging."""
        screens = {screen.name(): screen for screen in QApplication.screens() if not screen.geometry().isEmpty()}
        if not screens:
            return  # alle aus oder abgesteckt: dann wartet er, bis einer zurueckkommt
        known = [name for name in self.places() if name in screens]
        screen = screens[known[-1]] if known else screens.get(self.screen_name) or screens.get(self.screen().name())
        screen = screen or next(iter(screens.values()))
        if (screen.geometry(), screen.name(), hertz(screen)) != (self.area, self.screen_name, self.hertz):
            self.move_to(screen)
            self.home = self.places().get(self.screen_name) or self.home

    def move_to(self, screen):
        self.area, self.screen_name, self.hertz = screen.geometry(), screen.name(), hertz(screen)
        self.full, self.has_moved_in = QSizeF(self.area.size()), True
        self.fit()
        self.anchor()

    def fit(self):
        """Nimmt die gemerkte Groesse an, soweit sie auf diesen Bildschirm passt."""
        self.zoom.target = self.grip = min(self.wanted_size(), self.biggest())
        if not self.is_up:
            self.zoom.value = self.zoom.target

    def sheet(self) -> QSize:
        """Wie gross die Flaeche sein muss, um den Bildschirm bis zum letzten Pixel zu bedecken."""
        return QSize(math.ceil(self.full.width() - 0.01), math.ceil(self.full.height() - 0.01))

    def anchor(self, is_check: bool = False):
        """Legt die Flaeche genau auf den Bildschirm und haelt sie oben. Das darf unter KDE Wayland nur KWin.

        Beim ersten Mal bekommt das Terminal auch gleich den Tastaturfokus zurueck, den KWin neuen Fenstern gibt.
        Mit `is_check` meldet KWin, ob sie inzwischen verrutscht war.
        """
        self.asked = time.perf_counter()
        g = self.area
        if not is_check:
            self.setMinimumSize(1, 1)
            self.setMaximumSize(16777215, 16777215)
        focus = "" if self.is_up else """
            const now = workspace.currentDesktop;
            const isHere = o => o.onAllDesktops || (is6 ? o.desktops.some(d => d.id === now.id) : o.x11DesktopIds.includes(now));
            const last = all.filter(o => o !== w && o.normalWindow && o.wantsInput && !o.minimized && !o.keepAbove && isHere(o))
                .sort((a, b) => a.stackingOrder - b.stackingOrder).pop();
            if (active === w && last) {
                if (is6) workspace.activeWindow = last; else workspace.activeClient = last;
            }"""
        is_asked = self.tell_kwin(f"""
            w.keepAbove = w.skipTaskbar = w.skipPager = w.skipSwitcher = true;
            const area = (which, screen) => workspace.clientArea(which, screen, workspace.currentDesktop);
            const isMine = i => area(KWin.ScreenArea, i).x === {g.x()} && area(KWin.ScreenArea, i).y === {g.y()};
            const screen = is6 ? workspace.screens.find(s => s.name === {json.dumps(self.screen_name)}) || w.output
                : [...Array(workspace.numScreens).keys()].find(isMine) || 0;
            const full = area(KWin.FullScreenArea, screen), work = area(KWin.PlacementArea, screen);
            const off = {"[w.frameGeometry.x - full.x, w.frameGeometry.y - full.y]" if is_check else "[0, 0]"};
            w.frameGeometry = {{
                x: full.x, y: full.y, width: Math.ceil(full.width - 0.01), height: Math.ceil(full.height - 0.01),
            }};{focus}
            tell({{ placed: [
                ...off, work.x - full.x, work.y - full.y, work.width, work.height, full.width, full.height,
            ] }});""")
        if not is_asked:
            self.setGeometry(g)
            self.work = QRectF(self.screen().availableGeometry().translated(-g.topLeft()))

    def placed(self, numbers: list):
        """KWin antwortet auf anchor(): wie weit die Flaeche daneben lag, wo neben der Leiste Platz ist, und die genaue Groesse."""
        x, y, *work, wide, tall = numbers
        self.work, self.full = QRectF(*work), QSizeF(wide, tall)
        if self.size() == self.sheet():
            self.setFixedSize(self.size())
        if self.has_moved_in:
            self.has_moved_in = False
            self.fit()
            if self.is_up and not self.dragging and self.screen_name not in self.places():
                self.home = self.corner()
        elif self.is_up and max(abs(x), abs(y)) >= 1:  # jemand hat ihn mit Meta und Maus samt der ganzen Flaeche verschoben
            dpr = self.devicePixelRatioF()
            self.put_down(self.feet[0] / dpr + x, self.feet[1] / dpr + y)
        self.aim()
        self.ask()

    def resizeEvent(self, _):
        if self.size() == self.sheet():
            self.setFixedSize(self.size())  # sonst koennte KWin die Flaeche kacheln oder maximieren
        self.aim()
        self.ask()

    def tell_kwin(self, what: str) -> bool:
        """Laesst KWin einmal etwas mit genau diesem Fenster `w` tun; an seinen Einstellungen aendert das nichts.

        Das Skript wird sofort wieder entladen: KWin nummeriert Skripte nach ihrer Anzahl, und eine Luecke darin
        wuerde spaeter das falsche starten. Plasma 5 kennt fast alles auch, nennt es aber anders.
        """
        if not self.has_kwin:
            return False

        def call(path: str, interface: str, method: str, *args) -> list | None:
            message = QDBusMessage.createMethodCall("org.kde.KWin", path, interface, method)
            message.setArguments(list(args))
            answer = QDBusConnection.sessionBus().call(message, QDBus.CallMode.Block, 1000)
            return None if answer.type() == QDBusMessage.MessageType.ErrorMessage else answer.arguments()

        script = f"""
            const is6 = "windowList" in workspace, all = is6 ? workspace.windowList() : workspace.clientList();
            const active = is6 ? workspace.activeWindow : workspace.activeClient;
            const me = {json.dumps(QDBusConnection.sessionBus().baseService())};
            const tell = message => callDBus(me, "/clawd", "", "told", JSON.stringify(message));
            for (const w of all) if (w.pid === {os.getpid()} && w.caption === {json.dumps(TITLE)}) {{{what}
            }}"""
        name = f"clawd-overlay-{os.getpid()}"
        with tempfile.NamedTemporaryFile("w", suffix=".js") as f:
            f.write(script)
            f.flush()
            number = (call("/Scripting", "org.kde.kwin.Scripting", "loadScript", f.name, name) or [-1])[0]
            if not isinstance(number, int) or number < 0:
                return False
            if call(f"/Scripting/Script{number}", "org.kde.kwin.Script", "run") is None:
                call(f"/{number}", "org.kde.kwin.Script", "run")  # Plasma 5
            call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", name)
        return True

    # ---- Strom sparen ----

    def watch_battery(self):
        """Im Akkubetrieb spart er von selbst."""
        power, bus = ("org.freedesktop.UPower", "/org/freedesktop/UPower"), QDBusConnection.systemBus()
        question = QDBusMessage.createMethodCall(*power, "org.freedesktop.DBus.Properties", "Get")
        question.setArguments(["org.freedesktop.UPower", "OnBattery"])
        self.is_on_battery = bus.call(question, QDBus.CallMode.Block, 300).arguments() == [True]
        bus.connect(*power, "org.freedesktop.DBus.Properties", "PropertiesChanged", self.mailbox.power)

    def powered(self, is_on_battery: bool):
        self.is_on_battery = is_on_battery

    def is_thrifty(self) -> bool:
        return self.is_on_battery or bool(self.cfg.get("saver"))

    def covered(self, is_covered: bool):
        """Hinter einem Vollbildfenster, etwa einem Spiel oder Film, sieht ihn niemand: Dann zeichnet er auch nichts."""
        self.is_covered = is_covered
        if not is_covered:
            self.ask()

    def beat(self):
        """Einmal je Sekunde: Gibt es Claude noch? Ist etwas untergegangen? Sieht ihn ueberhaupt jemand?"""
        if self.watch_pid is not None and not alive(self.watch_pid):
            return self.leave()
        self.poll()
        if not self.windowHandle().isExposed():
            return
        self.beats += 1
        if self.is_covered or self.beats % 3 == 0:
            self.tell_kwin("""
                const isThere = active && (is6 ? active.output === w.output : active.screen === w.screen);
                tell({ covered: !!isThere && active !== w && active.fullScreen });""")
        if time.perf_counter() - self.last > 0.6:
            self.tick()  # nach Bildschirm-Standby oder Sperre vergisst Qt die Bitte um das naechste Bild

    # ---- Platz ----

    def places(self) -> dict[str, list]:
        """Wo er auf welchem Bildschirm zuletzt stand, das Neueste zuletzt: [x, y] der Fuesse, oder der Name eines Rands."""
        known = self.cfg.get("places")
        if not isinstance(known, dict):
            return {}

        def is_spot(spot) -> bool:
            return isinstance(spot, list) and len(spot) == 2 and all(
                isinstance(at, (int, float)) or at in edges for at, edges in zip(spot, (("left", "right"), ("top", "bottom")))
            )

        return {screen: spot for screen, spot in known.items() if is_spot(spot)}

    def corner(self) -> list:
        """Der Platz fuer den ersten Auftritt: unten rechts ueber der Leiste, mit Raum fuer seinen Computer."""
        work = self.work or QRectF(self.rect())
        return [work.right() - 24 - (STAGE - FEET) * self.zoom.target * UNIT, work.bottom() - 8]

    def put_down(self, x: float, y: float):
        """Setzt ihn ab und merkt sich den Platz. Knapp am Rand abgesetzt, rutscht er buendig daran und bleibt dort kleben."""
        unit, wide, tall = self.zoom.target * UNIT, self.full.width(), self.full.height()
        left, top, right, _ = (edge * unit for edge in FIGURE)
        self.home = [
            "left" if x + left < MAGNET else "right" if x + right > wide - MAGNET else round(x),
            "bottom" if y > tall - MAGNET else "top" if y + top < MAGNET else round(y),
        ]
        places = self.places()
        places.pop(self.screen_name, None)
        self.cfg["places"] = {**places, self.screen_name: self.home}
        save_config(self.cfg)
        self.aim()
        self.ask()

    def room(self) -> tuple[int, int]:
        """Der Bildschirm in Geraetepixeln."""
        dpr = self.devicePixelRatioF()
        return round(self.full.width() * dpr), round(self.full.height() * dpr)

    def scaled(self, reach, size: float | None = None) -> tuple[float, float]:
        """Geraetepixel je Clawd-Pixel, waagerecht und senkrecht; ohne `size` so, wie er gerade ist.

        Braucht eine Szene mehr Platz, als der Bildschirm hat, tritt er so weit zurueck, dass alles darauf passt.
        """
        unit = (size or self.zoom.value) * UNIT * self.devicePixelRatioF()
        sx = sy = unit
        if size is None:
            unit *= 1 + 0.05 * self.lift.value
            sx, sy = unit * (1 + 0.5 * self.jelly.value), unit * (1 - self.jelly.value)
        (wide, tall), (left, top, right, low) = self.room(), reach
        fit = min(1.0, wide / ((right - left) * sx), tall / ((low - top) * sy))
        return sx * fit, sy * fit

    def spot(self, reach, width: int, scale: tuple[float, float]) -> tuple[int, int, float, float]:
        """Wo die linke obere Ecke einer Szene hinkommt, in Geraetepixeln, samt Massstab.

        So nah wie moeglich an `home`, aber ganz auf dem Bildschirm. Zuerst zaehlt nur er selbst, danach alles in `reach`:
        Mit Computer rueckt er am Rand so weit wie noetig beiseite. Gerechnet wird mit denselben gerundeten Kanten wie
        beim Zeichnen, damit er auf den Pixel genau abschliesst.
        """
        dpr, room = self.devicePixelRatioF(), self.room()
        found = []
        for i, (at, slip, lead) in enumerate((
            (self.home[0], self.slip_x, width - STAGE + FEET), (self.home[1], self.slip_y, FLOOR)
        )):
            at = {"left": 0, "top": 0, "right": room[i], "bottom": room[i]}[at] if isinstance(at, str) else at * dpr
            at += slip.value * dpr
            for low, high in ((FIGURE[i], FIGURE[i + 2]), (reach[i], reach[i + 2])):
                least = lead * scale[i] - np.rint((lead + low) * scale[i])
                most = room[i] + lead * scale[i] - np.rint((lead + high) * scale[i])
                at = (least + most) / 2 if least > most else max(least, min(most, at))
            found.append(round(at - lead * scale[i]))
        return found[0], found[1], *scale

    def make_room(self, at_once: bool = False):
        for spring, edge in zip(self.reach, self.act.reach):
            spring.target = edge
            if at_once:
                spring.value, spring.pace = edge, 0.0

    def aim(self):
        """Nur Clawd und seine Sachen nehmen die Maus an; Klicks daneben gehen zum Fenster darunter."""
        handle = self.windowHandle()
        if handle is None or self.dragging or not self.is_up:
            return
        act, dpr = self.act, self.devicePixelRatioF()
        spot = self.spot(act.reach, act.width, self.scaled(act.reach, self.grip))
        unit = spot[2] / dpr
        x, y = (at / dpr for at in feet_of(spot, act.width))
        region = QRegion()
        for r in self.hit(act)[0]:
            region += QRectF(x + r.x() * unit, y + r.y() * unit, r.width() * unit, r.height() * unit).toAlignedRect()
        handle.setMask(region if not region.isEmpty() else NOWHERE)

    def hit(self, act: Act) -> tuple[list[QRectF], tuple]:
        """Wo in einer Szene etwas Groesseres zu sehen ist und wie weit es reicht, von den Fuessen aus.

        Konfetti, Herzen und Funken zaehlen nicht.
        """
        key = act.clip.name if act.clip else "idle"
        if key in self.hits:
            return self.hits[key]
        frames = act.clip.frames if act.clip else []
        looks = [self.lib.shapes(f) for f in frames[:: max(1, len(frames) // 12)]] or [self.stand()]
        taken = np.zeros((FLOOR + 6, act.width + 6), bool)
        for edges, _ in looks:
            for x0, y0, x1, y1 in big(edges).astype(int).tolist():
                taken[max(0, y0 + 1) : max(0, y1 + 5), max(0, x0 + 1) : x1 + 5] = True
        spots, above, since, lead = [], taken[0], 0, act.width - STAGE + FEET
        for y in range(1, len(taken) + 1):  # gleiche Zeilen zusammenfassen
            if y < len(taken) and np.array_equal(taken[y], above):
                continue
            ends = np.flatnonzero(np.diff(above, prepend=False, append=False)).tolist()
            spots += [QRectF(x0 - lead - 3, since - FLOOR - 3, x1 - x0, y - since) for x0, x1 in zip(ends[::2], ends[1::2])]
            if y < len(taken):
                above, since = taken[y], y
        reach = FIGURE
        if act.clip is not None:
            parts = big(self.lib.edges(act.clip))
            (x0, y0), (x1, y1) = parts[:, :2].min(axis=0).tolist(), parts[:, 2:].max(axis=0).tolist()
            own = (x0 - lead, max(0.0, y0) - FLOOR, x1 - lead, y1 - FLOOR)
            reach = (*map(min, FIGURE[:2], own[:2]), *map(max, FIGURE[2:], own[2:]))
        self.hits[key] = (spots, reach)
        return self.hits[key]

    def wanted_size(self) -> float:
        """Die gemerkte Groesse, beim allerersten Mal eine, die zum Bildschirm passt."""
        size = self.cfg.get("size")
        return float(max(MIN_SIZE, min(MAX_SIZE, size if isinstance(size, (int, float)) else self.full.height() / 5)))

    def biggest(self) -> float:
        """So gross, dass er selbst gerade noch ganz auf den Bildschirm passt."""
        left, top, right, low = FIGURE
        return min(float(MAX_SIZE), self.full.height() / ((low - top) * UNIT), self.full.width() / ((right - left) * UNIT))

    # ---- Takt ----

    def ask(self):
        """Bittet um das naechste Bild; Qt liefert es genau dann, wenn der Bildschirm dafuer bereit ist."""
        self.wake_timer.stop()
        if self.windowHandle() is not None:
            self.windowHandle().requestUpdate()

    def eventFilter(self, thing, event):
        if event.type() == QEvent.Type.UpdateRequest:
            self.tick()
            return True
        if event.type() == QEvent.Type.Expose and self.is_up:
            self.ask()  # wieder zu sehen: Bildschirm an, entsperrt oder zurueck auf dieser Arbeitsflaeche
        return super().eventFilter(thing, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.windowHandle().installEventFilter(self)
        self.windowHandle().setMask(NOWHERE)  # die Flaeche darf nie auch nur kurz alle Klicks abfangen
        self.ask()

    def tick(self):
        if not self.is_up:
            if not self.windowHandle().isExposed():
                return self.wake_timer.start(30)
            if self.drawn is None:
                self.drawn = ()
                self.repaint()
                return self.ask()
            if not self.begin():
                return self.wake_timer.start(5)
        if self.is_covered or not self.windowHandle().isExposed():
            return  # niemand sieht ihn; geweckt wird er von covered() oder einem Expose-Ereignis
        now = time.perf_counter()
        dt, self.last, self.now = min(0.05, now - self.last), now, now
        self.direct()
        for spring in self.springs:
            spring.step(dt)
        wait = self.compose()
        is_new = self.look != self.drawn
        if is_new:
            area = self.changes()
            self.drawn = self.look
            is_new = not area.isEmpty()
            if is_new:
                self.repaint(area)
                self.cost += 0.1 * (time.perf_counter() - now - self.cost)
        if not is_new:  # ohne neues Bild kommt vom Bildschirm auch kein Takt zurueck
            wait = max(wait, 1 / self.hertz)
        wait -= time.perf_counter() - now
        if is_new and wait <= 0.002:
            return self.ask()
        self.wake_timer.start(max(1, round(min(wait, 0.25) * 1000)))

    def rhythm(self, goals: tuple[int, int], share: float = 2) -> float:
        """Wann das naechste Bild dran ist: genau jedes n-te des Bildschirms, gezaehlt ab dem letzten, damit nichts wegdriftet.

        Auf einem schwachen Rechner werden es weniger: Ein Bild darf nur ein `share`-tel der Zeit bis zum naechsten kosten.
        """
        every = max(1, round(self.hertz / goals[self.is_thrifty()]), math.ceil(self.hertz * self.cost * share))
        if every == 1:
            return 0.0
        self.due = (self.due if abs(self.now - self.due) < 0.005 else self.now) + every / self.hertz
        return self.due - self.now

    # ---- Handlung ----

    def staged(self, name: str, rank: int = EVERYDAY, delay: float = 0.0) -> Act:
        """Macht aus einem Namen eine Szene, am Schreibtisch die fuer seinen jetzigen Computer."""
        find = name
        if name == "arrivals":
            find = f"arrive-{random.randrange(9)}"
        elif name in AT_DESK or (name in ON_BOTH and self.act.seat >= 0):
            find = f"{name}@{self.act.seat if name in ON_BOTH else self.computer}"
        clip = self.lib.clips.get(find)
        since = self.now + (delay if (clip.seat if clip else -1) != self.act.seat else 0)
        if clip is None:
            return Act(name, None, since, rank)
        until = since + self.lib.seconds(clip) if clip.loop < 0 else since + TEST_FOR if rank == USER else math.inf
        act = Act(name, clip, since, rank, until)
        act.reach = self.hit(act)[1]
        return act

    def switch(self, name: str, rank: int = EVERYDAY):
        """Geht weich zu etwas anderem ueber: am selben Platz ueberblenden, sonst abtauchen und dort wieder auftauchen."""
        is_lifted = name == "carried"  # wer hochgehoben wird, taucht nicht erst ab
        act = self.staged(name, rank, 0.0 if is_lifted else DUCK)
        self.before, self.act, self.turned = self.act, act, self.now
        self.dives = self.before.seat != act.seat and not is_lifted
        self.make_room(at_once=self.dives)
        if act.clip is None:
            self.fun_at = self.now + random.uniform(22, 42)
        self.aim()

    def wish(self) -> str:
        """Was dauerhaft dran waere: Claudes Zustand, bei langem Warten etwas Kurzweil, irgendwann Schlaf."""
        mood, age = self.mood, time.time() - self.mood_since
        if self.missed is not None:
            return self.missed
        if mood == "idle":
            return "asleep" if self.now - self.stirred > ASLEEP_AFTER else "idle"
        if age > STUCK_AFTER:
            return "asleep"
        if mood == "question" and self.event == "Notification" and age > ASKS_FOR and age % 60 > 20:
            return "waiting"
        if mood in SOLO and age > IMPATIENT_AFTER:
            turn = (age - IMPATIENT_AFTER) % 130
            return "waiting" if turn < 27 else "fishing" if 60 <= turn < 95 else mood
        return mood

    def direct(self):
        """Die Regie: entscheidet vor jedem Bild, ob etwas anderes dran ist."""
        if self.before is not None or self.leaving is not None:
            return
        act, now = self.act, self.now
        if act.rank == DRAG and not self.dragging:
            act.rank, act.until = EVERYDAY, now  # abgesetzt: sofort landen
        over = now >= act.until
        if over and act.name == "bye":
            return self.leave()
        if self.dragging:
            if act.name != "carried":
                self.switch("carried", DRAG)
            return
        if act.name == self.missed:
            self.missed = None
        held = act.clip is not None and now - act.since < (LEAST_WORK if act.name in WORK else LEAST) and not over
        want = self.wish()

        if self.cue is not None and (over or act.name != "wakeup" or self.cue[1] == "bye"):
            rank, name = self.cue
            if act.name == "asleep" and act.rank < USER and name != "bye":
                return self.switch("wakeup", MOMENT)
            if over or rank > act.rank or (rank == act.rank and (rank == USER or not held)):
                self.cue = None
                return self.switch(name, rank)
        if not over:
            # Einmaliges spielt er aus, solange Claude inzwischen nichts Neues macht.
            if act.rank > EVERYDAY or act.name == want or held:
                return
            if act.until < math.inf and want in (THEN.get(act.name, "idle"), "idle", "asleep"):
                return
        if act.name == "asleep":
            return self.switch("wakeup", MOMENT)
        if want == "asleep" and act.name != YAWN:
            return self.switch(YAWN)
        if want != "idle" or act.clip is not None:
            return self.switch(want)
        if now >= self.fun_at:
            pick = random.choice([name for name in IDLES if name not in self.recent])
            self.recent = [pick, *self.recent][:14]
            self.switch(pick)

    def poll(self, *_):
        """Liest, was Claude gerade macht: sobald sich die Datei aendert, und zur Sicherheit bei jedem beat()."""
        if not self.is_up:
            return
        if not self.watcher.directories() and STATE_FILE.parent.is_dir():
            self.watcher.addPath(str(STATE_FILE.parent))
        first = self.stamp is None
        try:
            info = STATE_FILE.stat()
            stamp = info.st_mtime_ns, info.st_ino
            if stamp == self.stamp:
                return
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            name, since = str(data["state"]), float(data["ts"])
        except (OSError, ValueError, KeyError, TypeError):
            return
        self.stamp = stamp
        # Beim Start liegt oft noch der letzte Stand einer frueheren Sitzung da.
        if first and time.time() - since > (2 if self.watch_pid is not None else 60):
            return
        self.event = data.get("event")
        if self.event == "UserPromptSubmit":
            self.computer = random.choice([c for c in range(SEATS) if c != self.computer])
        self.stirred = time.perf_counter()
        self.missed = name if name in WORK else self.missed if name == "thinking-again" else None
        clip = self.lib.clips.get(f"{name}@0" if name in AT_DESK else name)
        if name == "arrivals":
            if self.stirred - self.born > 12:
                self.cue = (MOMENT, name)
            self.mood = "idle"
        elif clip is not None and clip.loop < 0:
            self.cue, self.mood = (MOMENT if name in SPECIAL else EVERYDAY, name), THEN.get(name, "idle")
        else:
            self.mood = name if clip else "idle"
        self.mood_since = since
        self.ask()

    def play(self, name: str):
        """Klick oder Menue: geht vor und wird ganz ausgespielt."""
        self.cue = (USER, name)
        self.stirred = time.perf_counter()
        self.ask()

    # ---- Bild zusammenstellen ----

    def seen(self, act: Act):
        """Was von einer Szene gerade zu sehen ist und wie viele Sekunden es genau so bleibt."""
        if act.frozen is not None:
            return act.frozen, 0.0
        if act.clip is None:
            return self.stand(), 0.0
        return self.lib.look(act.clip, self.now - act.since)

    def stand(self):
        """Er steht da, atmet, blinzelt und schaut zur Maus."""
        t = self.now
        if t > self.blink_at + 0.16:
            self.blink_at = t + (0.2 if random.random() < 0.18 else random.uniform(2.6, 6.5))
        shut = max(0.0, 1 - abs((t - self.blink_at) / 0.08 - 1)) if t > self.blink_at else 0.0
        give = BREATH * (0.5 - 0.5 * math.cos(t * 2 * math.pi / BREATH_TIME))
        arm = 36 + 0.6 * give
        parts = [(24 + q, 43, 26 + q, 48) for q in (2, 6, 16, 20)]
        parts += [(20, arm, 25, arm + 4), (47, arm, 52, arm + 4), (24, 28 + give, 48, 44)]
        for x in (28 + self.gaze_x.value, 42 + self.gaze_x.value):
            y = 32 + give + self.gaze_y.value + 2 * shut
            parts.append((x - shut, y, x + 2 + shut, y + 4 - 3 * shut))
        edges = np.array(parts, np.float32)
        if self.home[1] == "top":  # klebt er oben, bleibt der Kopf am Rand und die Beine bewegen sich
            edges[:, 1::2] -= give
        return edges * FINE, self.lib.standing

    def compose(self) -> float:
        """Legt fest, was gezeichnet wird. Antwortet, in wie vielen Sekunden das naechste Bild dran ist."""
        now, act = self.now, self.act
        if act.clip is not None and act.clip.soft and self.before is None:
            turns = self.lib.at(act.clip, now - act.since)[2]
            if turns != act.round:  # Schleife faengt von vorn an: das letzte Bild blendet weich weg
                act.round = turns
                ghost = Act(act.name, act.clip, now)
                ghost.frozen = self.lib.shapes(act.clip.frames[-1])
                self.before, self.turned = ghost, now
        alpha = smooth((now - self.born) / FADE_IN)
        if self.leaving is not None:
            alpha *= 1 - smooth((now - self.leaving) / FADE_OUT)
        self.alpha = alpha

        shapes, still = self.seen(act)
        old, p = self.before, now - self.turned
        gone = self.seen(old)[0] if old is not None else None
        reach = wider([edge.value for edge in self.reach], shapes, act.width)
        if old is not None and not self.dives:
            reach = wider(reach, gone, old.width)
        spot = self.spot(reach, act.width, self.scaled(reach))
        self.feet = feet_of(spot, act.width)
        self.unit = spot[2]
        layers = [(shapes, 1.0, 0.0, spot)]
        if old is not None and not self.dives:
            by = smooth(p / BLEND)
            there = (round(self.feet[0] - (old.width - STAGE + FEET) * spot[2]), *spot[1:])
            layers = [(gone, 1 - by, 0.0, there), (shapes, by, 0.0, spot)]
            if by >= 1:
                self.before = None
        elif old is not None:
            if p < DUCK:
                away = wider(old.reach, gone, old.width)
                layers = [(gone, 1.0, (p / DUCK) ** 2 * height(gone), self.spot(away, old.width, self.scaled(away)))]
            else:  # kommt schwungvoll hoch, etwas zu weit, und setzt sich
                q = min(1.0, (p - DUCK) / RISE) - 1
                layers = [(shapes, 1.0, -(2.4 * q**3 + 1.4 * q**2) * height(shapes), spot)]
                if q >= 0:
                    self.before = None
        self.layers = [(*layer, self.shade(layer)) for layer in layers]

        moves = old is not None or self.dragging or 0 < alpha < 1 or not all(s.rests for s in self.springs)
        if moves:
            self.look = now
            return self.rhythm(MOVES, 0)  # nur kurz, da darf es kosten, was es will
        if still <= 0:
            self.look = now
            if act.clip is None and self.blink_at > now:  # er atmet: das naechste Bild, sobald man es sieht, oder zum Blinzeln
                speed = BREATH * math.pi / BREATH_TIME * abs(math.sin(now * 2 * math.pi / BREATH_TIME)) * spot[3]
                return min(max(self.rhythm(BREATHES), SEEN / max(1.0, speed)), self.blink_at - now)
            return self.rhythm(SLEEPS if act.name == "asleep" else PLAYS)
        self.look = (act.clip.name, self.lib.at(act.clip, now - act.since)[0], alpha, spot, id(self.layers[0][-1]))
        return min(still, 0.03) if self.is_shade_late else still

    def changes(self) -> QRegion:
        """Was neu gezeichnet werden muss. Laeuft nur eine Szene weiter, reicht, was sich darin bewegt."""
        now, last = (self.layers, self.alpha), self.last_shown
        if last is not None and last[1] == now[1] and len(now[0]) == len(last[0]) == 1:
            ((edges, colors), *how, shade), ((old, was), *before, faded) = now[0][0], last[0][0]
            if how == before and (colors is was or np.array_equal(colors, was)) and shade.glow == faded.glow:
                far = np.abs(edges - old)
                if self.look == self.now and far.max(initial=0) * how[2][3] < SEEN * FINE:
                    return QRegion()  # so wenig sieht niemand; last_shown bleibt, damit es sich aufsummiert
                self.last_shown = now
                moved = far.any(axis=1)
                area = self.trails(edges[moved], old[moved], how[2])
                if shade is not faded:  # ein neuer Schatten unterscheidet sich nur rund um das, was sich seither bewegt hat
                    moved = (shade.edges != faded.edges).any(axis=1)
                    area += self.around(np.concatenate((shade.edges[moved], faded.edges[moved])), how[1], how[2])
                return area
        self.last_shown = now
        return self.shown(now[0]) + (self.shown(last[0]) if last is not None else QRegion())

    def shown(self, layers) -> QRegion:
        """Wo ein ganzes Bild etwas zeigt, samt Schatten."""
        area = QRegion()
        for (edges, _), _, down, spot, _ in layers:
            area += self.around(edges, down, spot)
        return area

    def around(self, edges: np.ndarray, down: float, spot) -> QRect:
        """Umfasst Rechtecke samt ihrem Schatten."""
        if len(edges) == 0:
            return QRect()
        x, y, sx, sy = spot
        (x0, y0), (x1, y1) = (edges[:, :2].min(axis=0) / FINE).tolist(), (edges[:, 2:].max(axis=0) / FINE).tolist()
        return self.snapped(x + (x0 - 8) * sx, y + (y0 - 6) * sy, x + (x1 + 8) * sx, y + (y1 + 8 + down) * sy)

    def trails(self, edges: np.ndarray, old: np.ndarray, spot) -> QRegion:
        """Die Streifen zwischen alten und neuen Kanten: Ein bewegtes Rechteck aendert nur dort etwas, nicht in der Mitte."""
        area = QRegion()
        if len(edges) == 0:
            return area
        x, y, sx, sy = spot
        scale, shift = np.array((sx, sy, sx, sy)) / FINE, np.array((x, y, x, y))
        a, b = np.minimum(edges, old) * scale + shift - 2, np.maximum(edges, old) * scale + shift + 2
        if sx < 12:  # klein: ein Kasten um alles ist schneller
            return QRegion(self.snapped(*a[:, :2].min(axis=0).tolist(), *b[:, 2:].max(axis=0).tolist()))
        for least, most, is_moved in zip(a.tolist(), b.tolist(), (edges != old).tolist()):
            for i, has in enumerate(is_moved):
                if has:  # Kante i lief von least[i] bis most[i]
                    side = [least[0], least[1], most[2], most[3]]
                    side[i % 2], side[i % 2 + 2] = least[i], most[i]
                    area += self.snapped(*side)
        return area

    def snapped(self, x0: float, y0: float, x1: float, y1: float) -> QRect:
        """Geraetepixel in Fensterpixel, in 4er-Schritten: das sind bei jeder Skalierung wieder ganze Geraetepixel."""
        step = 4 * self.devicePixelRatioF()
        a, b, c, d = math.floor(x0 / step), math.floor(y0 / step), math.ceil(x1 / step), math.ceil(y1 / step)
        return QRect(a * 4, b * 4, (c - a) * 4, (d - b) * 4).intersected(self.rect())

    # ---- Zeichnen ----

    def paintEvent(self, _):
        dpr, (wide, tall) = self.devicePixelRatioF(), self.room()
        mode = QPainter.CompositionMode
        p = QPainter(self)
        p.scale(1 / dpr, 1 / dpr)  # ab hier in echten Bildschirmpixeln
        haze, parts, box = None, [], QRect()
        for (edges, colors), fade, down, (x, y, sx, sy), shade in self.layers:
            if len(edges) == 0 or fade <= 0:
                continue
            if down:  # hinter die Bodenkante gerutscht
                edges = edges.copy()
                edges[:, 1::2] = np.minimum(edges[:, 1::2] + down * FINE, FLOOR * FINE)
            x0, y0 = (edges[:, :2].min(axis=0) / FINE).tolist()
            x1, y1 = (edges[:, 2:].max(axis=0) / FINE).tolist()
            if y0 < -2:
                haze = (y - ABOVE * sy, y - 2 * sy)
            p.setOpacity(fade)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for img in shade.images:
                p.drawImage(QRectF(x + shade.x * sx, y + shade.y * sy, shade.w * sx, shade.h * sy), img)
            if fade == 1 and sy >= CRISP:
                self.lib.draw(p, (edges, colors), sx, sy, x, y)
                continue
            parts.append(((edges, colors), fade, x, y))
            a, b = math.floor(x + x0 * sx) - 1, math.floor(y + y0 * sy) - 1
            box |= QRect(a, b, math.ceil(x + x1 * sx) + 1 - a, math.ceil(y + y1 * sy) + 1 - b)
        box &= QRect(0, 0, wide, tall)
        if parts and not box.isEmpty():  # nur was auf dem Bildschirm liegt, und riesig in halber Aufloesung
            thin = 2 if sy > 24 else 1
            w, h = math.ceil(box.width() / thin), math.ceil(box.height() / thin)
            img, *others = (
                self.lib.image(shapes, sx / thin, sy / thin, w, h, (x - box.x()) / thin, (y - box.y()) / thin)
                for shapes, _, x, y in parts
            )
            if others:  # zwei Szenen, die ineinander uebergehen: genau dazwischen, ohne dass er durchsichtig wird
                q = QPainter(img)
                q.setCompositionMode(mode.CompositionMode_Source)
                q.setOpacity(parts[1][1])
                q.drawImage(0, 0, others[0])
                q.end()
            p.setOpacity(1.0 if others else parts[0][1])
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawImage(QRect(box.x(), box.y(), w * thin, h * thin), img)
        p.setOpacity(1.0)
        p.setCompositionMode(mode.CompositionMode_DestinationIn)
        if haze is not None:  # was nach oben verschwindet, loest sich auf
            fog = QLinearGradient(0, haze[0], 0, haze[1])
            fog.setColorAt(0, QColor(0, 0, 0, 0))
            fog.setColorAt(1, QColor(0, 0, 0, 255))
            p.fillRect(QRectF(0, 0, wide, haze[1]), fog)
        if self.alpha < 1:
            p.fillRect(QRectF(0, 0, wide, tall), QColor(0, 0, 0, round(self.alpha * 255)))
        p.end()

    def shade(self, layer) -> "Shade":
        """Weicher Schatten rundherum und am Boden, bei der Maus dazu ein warmer Schein."""
        (edges, colors), _, down, (_, _, _, sy) = layer
        glow = round(min(1.0, max(0.0, self.lift.value)) * 16)
        fine = 1 if sy < 12 else 2 if sy < 24 else 4
        key = (np.rint(edges / 8).tobytes(), round(down * 4), glow, fine)  # winzige Bewegungen aendern am Schatten nichts
        shade = self.shadows.get(len(colors))
        often = 0.25 if self.act.name == "asleep" else 0.03  # und 30-mal je Sekunde reicht
        if shade is None or (shade.key != key and not 0 <= self.now - shade.since < often):
            if len(self.shadows) > 7:
                self.shadows.clear()
            shade = self.shadows[len(colors)] = Shade(self.lib, (edges, colors), down, glow / 16, fine)
            shade.key, shade.since = key, self.now
        self.is_shade_late = shade.key != key
        return shade

    # ---- Maus ----

    def look_at(self, pos: QPointF):
        dpr = self.devicePixelRatioF()
        x, y = (pos.x() * dpr - self.feet[0]) / self.unit, (pos.y() * dpr - self.feet[1]) / self.unit + 14
        self.gaze_x.target = max(-3.0, min(3.0, x / 4))
        self.gaze_y.target = max(-2.0, min(2.5, y / 5))
        self.ask()

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:  # ueber dem Kopf statt mitten im Gesicht
            if not self.dragging and QApplication.activePopupWidget() is None:
                tip = text(*HELP)
                wide = self.fontMetrics().horizontalAdvance(tip) + 12
                x, box = round(self.feet[0] / self.devicePixelRatioF()), self.shown(self.layers).boundingRect()
                y = box.top() - 36 if box.top() > 40 else box.bottom()
                QToolTip.showText(self.mapToGlobal(QPoint(x - wide // 2, y)), tip, self)
            return True
        return super().event(event)

    def enterEvent(self, event):
        if self.is_up and time.perf_counter() - self.asked > 2:
            self.anchor(is_check=True)  # verrutscht sie, etwa durch Meta und Maus?
        self.lift.target = 1.0
        self.look_at(event.position())

    def leaveEvent(self, _):
        if self.dragging and not QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            self.drop()
        self.lift.target = self.gaze_x.target = self.gaze_y.target = 0.0
        self.ask()

    def wheelEvent(self, event):
        turn = event.angleDelta()
        notches, size = (turn.y() or turn.x()) / 120, self.zoom.target
        growth = WHEEL_GROWTH_BIG if size >= BIG else WHEEL_GROWTH
        sizes = (size + WHEEL_STEP * notches, size * growth**notches)
        self.apply_size(max(sizes) if notches > 0 else min(sizes))
        event.accept()

    def apply_size(self, size: float):
        self.zoom.target = max(float(MIN_SIZE), min(self.biggest(), size))
        self.grip = max(self.grip, self.zoom.target)
        self.aim()
        self.save_timer.start()
        self.ask()

    def settle(self):
        """Kurz nach dem letzten Dreh am Mausrad: Groesse merken und den Klickbereich wieder eng anlegen."""
        if not self.zoom.rests and self.windowHandle().isExposed():
            return self.save_timer.start()
        self.cfg["size"] = round(self.zoom.target)
        save_config(self.cfg)
        self.grip = self.zoom.target
        self.aim()
        self.ask()

    def mousePressEvent(self, event):
        QToolTip.hideText()
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_at, dpr = event.position(), self.devicePixelRatioF()
            self.grab = self.press_at - QPointF(self.feet[0] / dpr, self.feet[1] / dpr)
            self.jelly.pace += 1.2
            self.ask()
        elif event.button() == Qt.MouseButton.RightButton:
            self.show_menu(event.globalPosition().toPoint())
        event.accept()

    def mouseMoveEvent(self, event):
        if self.press_at is None or not event.buttons() & Qt.MouseButton.LeftButton:
            if self.dragging:
                self.drop()
            return self.look_at(event.position())
        if not self.dragging:
            if (event.position() - self.press_at).manhattanLength() < QApplication.startDragDistance():
                return
            self.dragging = True
            self.stirred = time.perf_counter()
            lag = self.press_at - event.position()  # die ersten Pixel holt er weich auf
            self.slip_x.value, self.slip_y.value = lag.x(), lag.y()
        self.carry(event.position())

    def carry(self, pos: QPointF):
        """Folgt der Maus. Am Rand bleibt er stehen, auf einen anderen Bildschirm kommt er mit, sobald die Maus dort ist."""
        there = pos + QPointF(self.area.topLeft())
        if not QRectF(self.area).contains(there):
            screen = QApplication.screenAt(there.toPoint())
            if screen is not None and screen.name() != self.screen_name:
                self.move_to(screen)
                pos = there - QPointF(self.area.topLeft())
        spot = pos - self.grab
        self.home = [spot.x(), spot.y()]
        self.ask()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.dragging:
                self.drop()
            elif self.press_at is not None:
                self.clicked()
            self.press_at = None
            event.accept()

    def drop(self):
        """Abgesetzt: Er landet dort, wo er zu sehen ist, und rutscht das letzte Stueck weich an seinen Platz."""
        self.dragging, self.press_at = False, None
        dpr = self.devicePixelRatioF()
        seen = self.feet[0] / dpr, self.feet[1] / dpr
        self.put_down(*self.home)
        self.slip_x.value = self.slip_y.value = 0.0
        x, y = feet_of(self.spot(FIGURE, STAGE, self.scaled(FIGURE, self.zoom.target)), STAGE)
        self.slip_x.value, self.slip_y.value = seen[0] - x / dpr, seen[1] - y / dpr
        self.jelly.pace += 2.2

    def clicked(self):
        """Ein Klick: winkt. Doppelklick: Herzchen. Zu viele Klicks: ihm wird schwindelig."""
        now = time.perf_counter()
        self.clicks = [t for t in self.clicks if now - t < 2.5] + [now]
        if len(self.clicks) >= 5:
            self.clicks.clear()
            self.play("dizzy")
        elif len(self.clicks) >= 2 and now - self.clicks[-2] < 0.45:
            self.play("love")
        elif self.act.name not in ("love", "dizzy"):
            self.play("dance" if self.act.seat < 0 and random.random() < 0.2 else "click")

    # ---- Menue ----

    def show_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def add(to: QMenu, label: str, do) -> QAction:
            act = to.addAction(label)
            act.triggered.connect(lambda _=False: do())
            return act

        now = round(self.zoom.target)
        sizes = menu.addMenu(f"{text('Size', 'Größe')} ({now} px)")
        for english, german, px in (
            ("Small", "Klein", 80), ("Normal", "Normal", 120), ("Medium", "Mittel", 180), ("Large", "Groß", 260),
            ("Huge", "Riesig", 360), ("Gigantic", "Gigantisch", 600), ("Colossal", "Kolossal", 1200),
            ("Titanic", "Titanisch", 2400), ("Maximum", "Maximal", round(self.biggest())),
        ):
            if px > self.biggest() + 1:
                continue
            act = add(sizes, f"{text(english, german)} ({px} px)", lambda px=px: self.apply_size(px))
            act.setCheckable(True)
            act.setChecked(px == now)
        sizes.addSeparator()
        add(sizes, text("+25 px larger", "+25 px größer"), lambda: self.apply_size(self.zoom.target + 25))
        add(sizes, text("-25 px smaller", "-25 px kleiner"), lambda: self.apply_size(self.zoom.target - 25))

        def save_power():
            self.cfg["saver"] = not self.cfg.get("saver")
            save_config(self.cfg)

        act = add(menu, text("Save power (always on battery)", "Strom sparen (im Akkubetrieb immer)"), save_power)
        act.setCheckable(True)
        act.setChecked(self.is_thrifty())

        tests = menu.addMenu(text("Try an animation", "Animation testen"))
        for group, names in MENU:
            sub = tests.addMenu(text(*group))
            for name, label in names.items():
                add(sub, text(*label), lambda name=name: self.play(name))
        menu.addSeparator()
        add(menu, text("Quit Clawd", "Clawd beenden"), lambda: self.play("bye"))
        menu.popup(pos)

    # ---- Ende ----

    def watch(self):
        """Merkt sofort, wenn das Terminal zugeht oder ihn jemand beendet."""
        self.pid_note = None
        if self.watch_pid is not None:
            try:
                self.pid_note = QSocketNotifier(os.pidfd_open(self.watch_pid), QSocketNotifier.Type.Read, self, activated=self.leave)
            except OSError:
                pass  # poll() prueft es ohnehin
        # Python bekommt Signale nur mit, wenn Qt es dafuer aufweckt.
        self.bell, self.ringer = socket.socketpair()
        self.bell.setblocking(False)
        self.ringer.setblocking(False)
        signal.set_wakeup_fd(self.ringer.fileno())
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, self.leave)
        self.bell_note = QSocketNotifier(self.bell.fileno(), QSocketNotifier.Type.Read, self, activated=lambda *_: self.bell.recv(64))

    def closeEvent(self, event):
        event.ignore()
        self.leave()

    def leave(self, *_):
        """Blendet kurz aus und ist weg. Der Zeitgeber beendet ihn auch, wenn gerade nichts gezeichnet wird."""
        if self.leaving is not None:
            return
        self.leaving = self.now = time.perf_counter()
        if self.pid_note is not None:
            self.pid_note.setEnabled(False)
        leave_process_list()
        QTimer.singleShot(int(FADE_OUT * 1000) + 30, lambda: QApplication.exit(0))
        self.ask()


def is_running(service: str) -> bool:
    """Ob es ein Programm auf dem D-Bus gibt."""
    bus = QDBusConnection.sessionBus().interface()
    answer = bus.isServiceRegistered(service) if bus is not None else None
    return answer is not None and answer.isValid() and answer.value()


def hertz(screen) -> float:
    """Wie viele Bilder je Sekunde ein Bildschirm zeigt. Manche melden 0."""
    rate = screen.refreshRate()
    return rate if rate >= 20 else 60.0


def big(edges: np.ndarray) -> np.ndarray:
    """Alles ausser Kleinkram, in ganzen Clawd-Pixeln, soweit es nicht schon nach oben verschwindet."""
    at = edges / FINE
    return at[((at[:, 2] - at[:, 0]) * (at[:, 3] - at[:, 1]) >= 14) & (at[:, 3] > 0)]


def wider(reach, shapes, width: int) -> list[float]:
    """`reach`, notfalls erweitert um das, was in diesem Augenblick wirklich zu sehen ist."""
    parts = big(shapes[0])
    if len(parts) == 0:
        return list(reach)
    lead = width - STAGE + FEET
    (x0, y0), (x1, y1) = parts[:, :2].min(axis=0).tolist(), parts[:, 2:].max(axis=0).tolist()
    left, top, right, low = reach
    return [min(left, x0 - lead), min(top, max(0.0, y0) - FLOOR), max(right, x1 - lead), max(low, y1 - FLOOR)]


def feet_of(spot, width: int) -> tuple[float, float]:
    x, y, sx, sy = spot
    return x + (width - STAGE + FEET) * sx, y + FLOOR * sy


def height(shapes) -> float:
    """Wie tief etwas rutschen muss, bis nichts mehr davon ueber den Boden schaut."""
    return FLOOR + 1 - max(-ABOVE, shapes[0][:, 1].min(initial=FLOOR * FINE) / FINE)


def blur(a: np.ndarray, up: bool = True) -> np.ndarray:
    wide = np.pad(a, ((0, 0), (1, 1)))
    a = (wide[:, :-2] + 2 * a + wide[:, 2:]) / 4
    if not up:
        return a
    tall = np.pad(a, ((1, 1), (0, 0)))
    return (tall[:-2] + 2 * a + tall[2:]) / 4


def finer(a: np.ndarray, times: int) -> np.ndarray:
    """Vergroessert ein kleines Bild glatt, ohne sichtbare Stufen (kubische Splines)."""
    if times == 1:
        return a

    def spread(n: int) -> np.ndarray:
        far = np.abs((np.arange(n * times) + 0.5) / times - 0.5 - np.arange(n)[:, None])
        near = np.where(far < 1, 2 / 3 - far**2 + far**3 / 2, np.maximum(0, 2 - far) ** 3 / 6)
        return near.astype(np.float32)

    return np.clip(spread(a.shape[0]).T @ a @ spread(a.shape[1]), 0, 1)


def tinted(alpha: np.ndarray, color: tuple[int, int, int]) -> QImage:
    h, w = alpha.shape
    red, green, blue = color
    pixels = (alpha[:, :, None] * np.array((blue, green, red, 255), np.float32)).astype(np.uint8)
    return QImage(pixels.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()


def leave_process_list():
    """Der Bash-Wrapper sucht per pgrep nach einem laufenden Clawd. Wer schon ausblendet, zaehlt nicht mehr."""
    try:
        fields = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()
        start, end = int(fields[45]), int(fields[46])  # arg_start, arg_end
        with open("/proc/self/mem", "r+b", buffering=0) as mem:
            mem.seek(start)
            mem.write(bytes(end - start))
    except (OSError, ValueError, IndexError):
        pass


def fail(*error):
    """Fehler landen im Log. Ohne das wuerde PyQt mit einem Absturzbericht abbrechen."""
    traceback.print_exception(*error)
    sys.stderr.flush()
    os._exit(1)


def has_wayland() -> bool:
    """Per SSH oder in einem alten tmux gibt es keinen Bildschirm, und Qt wuerde mit einem Absturzbericht abbrechen."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), os.environ["WAYLAND_DISPLAY"]))
    except (KeyError, OSError):
        return False
    return True


def main():
    sys.excepthook = fail
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch-pid", type=int, default=None)
    args, qt_args = parser.parse_known_args()
    if not has_wayland():
        sys.exit("Clawd needs a Wayland session (KDE Plasma), and there is none here.")
    os.environ["QT_QPA_PLATFORM"] = "wayland"
    # Was andere Programme passend machen soll, verschoebe hier alles oder mischte ein zweites Qt hinein.
    for name in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS", "QT_FONT_DPI", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        os.environ.pop(name, None)
    app = QApplication([sys.argv[0], *qt_args])
    app.setQuitOnLastWindowClosed(False)  # sonst beendet ihn ein geschlossenes Menue
    overlay = ClawdOverlay(watch_pid=args.watch_pid)
    overlay.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
