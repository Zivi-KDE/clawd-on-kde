import { during, him, isIn } from './busy-clawd/hooks/idles'
import { PLACES } from './busy-clawd/hooks/mail'
import { AT_COMPUTER, HEADS } from './busy-clawd/hooks/scenes'
import { BLUE, body, CLAY, coarse, ease, edge, eyes, GOLD, GRAY, GREEN, HAND, hand, INK, LINE, MINT, paint, PALE, PAPER, pick, put, r, RED, stub, times } from './busy-clawd/hooks/pixels'

/**
 * Eigene Animationen fuer das Overlay, mit denselben Bausteinen gezeichnet wie das Original.
 * Zeit `t` in Zehntelsekunden, Boden bei y = 48, Clawd steht bei x = 12 bis 36 mit dem Kopf bei y = 28.
 * `loop` ist der Zeitpunkt, ab dem sich eine Animation wiederholt; ohne `loop` laeuft sie einmal durch.
 */
export type Extra = { name: string; lasts: number; loop?: number; draw: (t: number) => void }

const PINK = '#ee8fb4'
const DARK_GOLD = '#c8922e'
const wave = (t: number, period: number): number => Math.sin((t / period) * Math.PI * 2)
const arc = (t: number, from: number, to: number): number => (t <= from || t >= to ? 0 : Math.sin(((t - from) / (to - from)) * Math.PI))
/** Feste Zufallswerte von 0 bis 1, damit jeder Export gleich aussieht. */
const dice = (i: number, salt: number): number => {
  const s = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453
  return s - Math.floor(s)
}
/** Alles, was `draw` zeichnet, um `by` angehoben. */
const lifted = (by: number, draw: () => void): void => {
  paint.drop -= by
  draw()
  paint.drop += by
}
/** Ein kleines Bild, ein Zeichen je Pixel. */
const picture = (x: number, y: number, rows: readonly string[], inks: Readonly<Record<string, string>>, size = 1): void =>
  rows.forEach((row, j) => {
    for (const run of row.matchAll(/([^.])\1*/g)) put(x + run.index * size, y + j * size, run[0].length * size, size, inks[run[1] ?? ''] ?? INK)
  })

const HEART = ['.##.##.', '#o#####', '#######', '.#####.', '..###..', '...#...'] as const
const STAR = ['..#..', '.###.', '#####', '.###.', '.#.#.'] as const
const QUESTION = ['.###.', '##.##', '...##', '..##.', '..##.', '.....', '..##.'] as const
const TICK = ['.......##', '......##.', '##...##..', '.##.##...', '..###....', '...#.....'] as const
const CROSS = ['##...##', '###.###', '.#####.', '..###..', '.#####.', '###.###', '##...##'] as const

/** Aufsteigende Herzen ueber einem Kopf, dessen Mitte bei `x` und dessen Oberkante knapp unter `y` liegt. */
const hearts = (t: number, x: number, y: number): void =>
  [[0, -10, 1], [3.5, 8, 0.75], [7, -3, 0.75], [10.5, 13, 1], [14, -15, 0.75], [16, 2, 1]].forEach(([from = 0, dx = 0, size = 1], i) => {
    const u = t - from
    const grows = u <= 0 || u >= 14 ? 0 : size * (ease(u, 0, 3) - ease(u, 11, 14))
    if (grows > 0.15) picture(x + dx - 3.5 * grows + wave(u + i * 4, 11) * 1.6, y - u * 1.65 - 3 * grows, HEART, { '#': i % 2 === 0 ? RED : PINK, o: PAPER }, grows)
  })
/** Kreuzaugen, wie nach zu viel Karussell. */
const crossed = (x: number, y: number): void =>
  [x, x + 14].forEach(q => [[-1, 0], [1, 2], [1, 0], [-1, 2], [0, 1]].forEach(([a = 0, b = 0]) => r(q + a, y + b + 0.5, 1, 1, INK)))

const CONFETTI = [GOLD, RED, BLUE, MINT, PINK, PALE] as const
/** Haelt den Platz fuer etwas, das gerade nicht zu sehen ist: ein Staubkorn hinter Clawd. So bleibt die Liste der Teile gleich. */
const hidden = (color: string): void => put(24, 38, 0.02, 0.02, color)
/** Konfetti, das nach oben schiesst und herabtrudelt, `u` Zehntelsekunden nach dem Knall. */
const confetti = (u: number, count: number, x: number, y: number, salt: number): void =>
  times(count, i => {
    const color = pick(CONFETTI, i)
    const age = u - dice(i, salt + 4) * 1.5
    if (age <= 0 || age > 30) return hidden(color)
    const side = dice(i, salt) * 2 - 1
    const up = 17 + 11 * dice(i, salt + 1)
    const speed = 1 - Math.exp(-age / 5)
    const left = x + side * 27 * speed + wave(age + i * 3, 9 + 4 * dice(i, salt + 2)) * 1.4
    const top = y - up * speed * (2 - speed) + 0.03 * age * age + 0.12 * age
    // Die Schnipsel drehen sich: mal breit, mal hochkant.
    const turn = Math.abs(wave(age + i * 2, 7 + 5 * dice(i, salt + 3)))
    if (top < 47) put(left, top, 1 + turn, 2 - turn, color)
    else hidden(color)
  })

const partyHat = (x: number, y: number): void => {
  r(x, y - 2, 12, 2, BLUE)
  r(x + 1.5, y - 4, 9, 2, GOLD)
  r(x + 3, y - 6, 6, 2, BLUE)
  r(x + 4.5, y - 8, 3, 2, GOLD)
  r(x + 4, y - 10, 4, 2, RED)
}

const trophy = (x: number, y: number): void => {
  r(x - 2, y + 1, 14, 1, GOLD)
  r(x - 2, y + 1, 1, 4, GOLD)
  r(x + 11, y + 1, 1, 4, GOLD)
  r(x - 2, y + 4, 14, 1, GOLD)
  r(x, y, 10, 6, GOLD)
  r(x + 1, y + 6, 8, 1, GOLD)
  r(x + 3, y + 7, 4, 3, DARK_GOLD)
  r(x + 1, y + 10, 8, 2, HAND)
  r(x + 2, y + 1, 1, 4, PAPER)
}

const flame = (x: number, y: number, t: number, size: number): void => {
  const long = size * (5 + 2 * wave(t, 1.7))
  r(x, y, 6, long, RED)
  r(x + 1, y, 4, long * 0.75, GOLD)
  r(x + 2, y, 2, long * 0.45, PAPER)
}
const rocket = (x: number, y: number): void => {
  edge(x, y + 5, 10, 13)
  r(x - 3, y + 14, 4, 6, RED)
  r(x + 9, y + 14, 4, 6, RED)
  r(x + 3, y, 4, 2, RED)
  r(x + 1.5, y + 2, 7, 3, RED)
  r(x, y + 5, 10, 13, PAPER)
  r(x + 2, y + 18, 6, 2, GRAY)
  r(x + 3, y + 7, 4, 4, GRAY)
  r(x + 3.5, y + 7.5, 3, 3, BLUE)
  r(x, y + 14, 10, 1, LINE)
}

/** Eine Sanduhr; `run` von 0 bis 1 ist, wie viel schon unten liegt. */
const GLASS = [[0, 6, 12], [6, 1, 11], [7, 1, 9], [8, 1, 6], [9, 1, 3], [10, 1, 6], [11, 1, 9], [12, 1, 11], [13, 6, 12]] as const
const hourglass = (x: number, y: number, run: number, t: number): void => {
  const top = y + 2.5
  /** Alles vom Glas zwischen zwei Hoehen, um `thin` schmaler. */
  const fill = (from: number, to: number, thin: number, color: string): void =>
    GLASS.forEach(([at, tall, wide]) => {
      const [a, b] = [Math.max(from, at), Math.min(to, at + tall)]
      if (b > a) r(x + 8 - (wide - thin) / 2, top + a, wide - thin, b - a, color)
    })
  fill(0, 19, 0, PALE)
  fill(2 + 7.5 * run, 9.6, 2, GOLD)
  if (run > 0 && run < 1) r(x + 7.5, top + 9.5, 1, 9.5 - 5 * run, GOLD)
  const heap = 5.5 * run
  fill(19 - heap, 19, 2, GOLD)
  if (heap > 0.5 && run < 1) r(x + 6, top + 18.2 - heap, 4, 1, GOLD)
  if (run > 0 && run < 1) r(x + 5 + (Math.floor(t * 2) % 3) * 2.5, top + 17.6 - heap, 1, 1, GOLD)
  r(x, y, 16, 2.5, HAND)
  r(x, y + 21.5, 16, 2.5, HAND)
}

/** Sitzt mit den Zehen nach vorn, `down` von 0 (steht) bis 4 (sitzt). */
const sits = (down: number, look: 'open' | 'shut' | 'happy', ex = 0, ey = 0, left = 0, right = 0): void => {
  stub(8, 35 + down - left)
  stub(35, 35 + down - right, true)
  body(12, 27 + down, 17)
  if (down < 4) [2, 6, 16, 20].forEach(q => r(12 + q, 43, 2, 5, CLAY))
  else {
    r(14, 46, 5, 2, HAND)
    r(29, 46, 5, 2, HAND)
  }
  eyes(16 + ex, 31 + down + ey, look, 14)
}

const bug = (x: number, y: number, t: number): void => {
  const kick = Math.floor(t) % 2
  ;[0.5, 3, 5.5].forEach((q, i) => {
    r(x + q + (i % 2 === kick ? 0.5 : 0), y - 1.5, 1, 2, GRAY)
    r(x + q + (i % 2 === kick ? 0 : 0.5), y + 3.5, 1, 2, GRAY)
  })
  r(x + 6.5, y + 0.5, 2.5, 3, INK)
  r(x + 7.5, y + 1, 1, 1, PAPER)
  r(x, y, 7, 4, GREEN)
  r(x + 1, y + 1, 1.5, 1, MINT)
  r(x + 4, y + 2, 1.5, 1, MINT)
}

const bubble = (x: number, y: number, w: number, h: number): void => {
  edge(x + 1, y, w - 2, h)
  edge(x, y + 1, w, h - 2)
  r(x + 1, y, w - 2, h, PAPER)
  r(x, y + 1, w, h - 2, PAPER)
}

export const EXTRAS: readonly Extra[] = [
  {
    // Doppelklick: Herzen steigen auf.
    name: 'love',
    lasts: 30,
    draw: t => {
      const glad = during(t, 1, 28, 3)
      him({ look: isIn(t, 2, 27) ? 'happy' : 'open', squash: 1.2 * Math.max(0, wave(t, 6)) * glad, left: 2 * glad, right: 2 * glad, lean: wave(t, 12) * glad })
      hearts(t, 24, 25)
    },
  },
  {
    // Zu oft angeklickt: Sterne kreisen um den Kopf.
    name: 'dizzy',
    lasts: 40,
    draw: t => {
      const has = during(t, 1, 34, 4)
      const stars = (isBehind: boolean): void =>
        times(4, i => {
          const a = (t / 13 + i / 4) * Math.PI * 2
          const depth = Math.sin(a)
          if (depth < 0 !== isBehind || has < 0.2) return
          const size = (0.85 + 0.25 * depth) * has
          picture(24 + Math.cos(a) * 17 - 2.5 * size, 23.5 + depth * 3 - 2.5 * size, STAR, { '#': i % 2 === 0 ? GOLD : PALE }, size)
        })
      stars(true)
      const lean = 2.4 * wave(t, 13) * has
      him({ look: isIn(t, 2, 33) ? 'none' : isIn(t, 34, 36) ? 'shut' : 'open', lean, squash: 0.8 + 0.8 * wave(t, 6.5) * has, left: 1.5 * has, right: 1.5 * has })
      if (isIn(t, 2, 33)) crossed(17 + lean, 32.8 + 0.8 * wave(t, 6.5) * has)
      stars(false)
    },
  },
  {
    // Wird gerade gezogen: baumelt und strampelt.
    name: 'carried',
    lasts: 28,
    loop: 4,
    draw: t => {
      const up = ease(t, 0, 3)
      const sway = wave(t - 4, 12) * up
      lifted(3 * up, () => {
        ;([2, 6, 16, 20] as const).forEach((q, i) => {
          const kick = wave(t - 4 + (i % 2) * 2 + i * 0.7, 4) * up
          r(12 + q + sway * 1.6 + kick * 0.8, 43, 2, 5 + kick * 1.1, CLAY)
        })
        const flap = wave(t - 4, 3) * up
        stub(8 + sway * 0.7, 36 - (8 + flap * 1.5) * up)
        stub(35 + sway * 0.7, 36 - (8 - flap * 1.5) * up, true)
        body(12 + sway * 0.7, 28 - up, 16 + up)
        eyes(16 + sway * 0.7 + sway, 31, 'open', 14)
        r(23 + sway * 1.2, 37.5, 2, 1 + up, INK)
      })
    },
  },
  {
    // Grosser Erfolg nach langer Arbeit: Partyhut und Konfetti.
    name: 'party',
    lasts: 62,
    draw: t => {
      const on = ease(t, 0, 4) - ease(t, 55, 60)
      const hop = 6 * (arc(t, 6, 11.5) + arc(t, 13, 18.5) + 0.8 * arc(t, 27, 32.5) + 0.8 * arc(t, 34, 39.5))
      const give = 2 * (arc(t, 4.5, 6) + arc(t, 11.5, 13) + arc(t, 18.5, 20.5) + arc(t, 25.5, 27) + arc(t, 32.5, 34) + arc(t, 39.5, 41.5))
      const sway = isIn(t, 41.5, 55) ? wave(t - 41.5, 9) * 1.6 * during(t, 41.5, 55, 3) : 0
      confetti(t - 6, 26, 24, 26, 1)
      confetti(t - 27, 22, 24, 26, 9)
      lifted(hop, () => {
        him({ look: isIn(t, 4, 56) ? 'happy' : 'open', squash: give, left: 1.1 * hop + 2 * on, right: 1.1 * hop + 2 * on, lean: sway })
        if (on > 0) partyHat(18 + sway, 28 + give - 26 * (1 - on))
      })
    },
  },
  {
    // Erfolg: hebt einen Pokal hoch.
    name: 'trophy',
    lasts: 44,
    draw: t => {
      const up = ease(t, 3, 9) - ease(t, 36, 42)
      const hop = 2.5 * (arc(t, 12, 16) + arc(t, 17, 21))
      lifted(hop, () => {
        const y = 15.5 + 15.5 * (1 - up)
        if (up > 0) {
          trophy(19, y)
          // Ein Glanzlicht wandert ueber den Pokal.
          const shine = ((t - 9) % 9) - 1
          if (t > 9 && shine > 0 && shine < 4) r(20 + shine * 2.2, y + 0.5, 1.2, 5, PAPER)
        }
        him({ look: isIn(t, 8, 37) ? 'happy' : 'open', left: 10 * up, right: 10 * up, squash: arc(t, 9, 12) * 1.5 + arc(t, 21, 23), ey: isIn(t, 4, 8) ? -2 : 0 })
      })
      ;[[14, 12, 0], [35, 9, 4], [11, 22, 8], [38, 19, 12], [24, 8, 16]].forEach(([x = 0, y = 0, from = 0]) => {
        const u = (t - 10 - from) % 20
        const size = t > 10 + from && t < 36 ? arc(u, 0, 6) : 0
        if (size < 0.1) return
        r(x - 2 * size, y - 0.5, 4 * size, 1, GOLD)
        r(x - 0.5, y - 2 * size, 1, 4 * size, GOLD)
      })
    },
  },
  {
    // Etwas geht raus (git push, Release): eine Rakete startet.
    name: 'rocket',
    lasts: 60,
    draw: t => {
      const shake = isIn(t, 17, 26) ? wave(t, 1.3) * 0.6 : 0
      const fly = Math.max(0, t - 25)
      const y = 28 + 30 * (1 - ease(t, 1, 8)) - 0.16 * fly * fly - fly * 0.4
      const x = 56 + shake
      const isLit = t >= 16
      if (y > -34) {
        if (isLit) flame(x + 2, y + 20, t, Math.min(1, (t - 16) / 6))
        rocket(x, y)
      }
      // Qualm am Boden, der sich ausbreitet und duenner wird.
      times(12, i => {
        const color = i % 3 === 0 ? LINE : PALE
        const u = t - 17 - i * 0.9
        if (u <= 0 || u > 15) return hidden(color)
        const side = i % 2 === 0 ? 1 : -1
        const size = 4.5 * ease(u, 0, 4) * (1 - ease(u, 7, 15))
        if (size > 0.3) r(61 + side * (3 + u * (0.8 + 0.7 * dice(i, 3))) - size / 2, 47.5 - size * 0.8 - u * 0.22, size, size * 0.8, color)
        else hidden(color)
      })
      const press = arc(t, 11, 16)
      const awe = ease(t, 22, 27) - ease(t, 52, 57)
      him({
        look: isIn(t, 40, 54) ? 'happy' : 'open',
        ex: isIn(t, 3, 54) ? 3 : 0,
        ey: t > 26 && t < 54 ? -2 : press > 0 ? 1 : 0,
        right: 2 * press + (t > 38 ? 8 * during(t, 38, 54, 3) + (isIn(t, 41, 51) ? 1.6 * wave(t, 4) : 0) : 0),
        squash: -1 * awe + press,
        lean: isIn(t, 17, 30) ? shake * 0.4 - 0.6 : 0,
      })
    },
  },
  {
    // Lange Wartezeit: sitzt neben einer Sanduhr.
    name: 'waiting',
    lasts: 132,
    loop: 12,
    draw: t => {
      const u = t - 12
      const come = ease(t, 0, 9)
      const run = Math.max(0, Math.min(1, u / 108))
      const turn = ease(u, 110, 119)
      const tap = isIn(u, 18, 44) || isIn(u, 74, 96) ? Math.floor(u / 2.5) % 2 : 0
      him({
        ex: isIn(u, 6, 50) ? 3 : isIn(u, 58, 70) ? -2 : u > 72 ? 3 : 0,
        ey: isIn(u, 26, 50) ? 1 : u > 110 ? -1 : 0,
        look: isIn(u, 50, 52) || isIn(u, 71, 73) ? 'shut' : 'open',
        feet: [0, 0, 0, tap * 2],
        squash: arc(u, 53, 60) * 1.4,
        right: turn > 0 && turn < 1 ? 7 * arc(u, 108, 120) : 0,
      })
      // Beim Umdrehen wird sie schmal und kommt andersherum wieder.
      const flat = Math.abs(Math.cos(turn * Math.PI))
      const x = 50
      if (turn === 0 || turn === 1) return hourglass(x, 24 + 26 * (1 - come), turn === 1 ? 0 : run, t)
      const high = Math.max(2, 24 * flat)
      const wide = 16 + 5 * (1 - flat)
      r(x + 8 - wide / 2, 36 - high / 2, wide, high, HAND)
      if (high > 7) {
        r(x + 10 - wide / 2, 36 - high / 2 + 2.5, wide - 4, high - 5, PALE)
        r(x + 11 - wide / 2, turn < 0.5 ? 36 + high / 2 - 6.5 : 36 - high / 2 + 2.5, wide - 6, 4, GOLD)
      }
    },
  },
  {
    // Sehr lange Wartezeit: angelt, und am Haken haengt ein Bug.
    name: 'fishing',
    lasts: 170,
    loop: 10,
    draw: t => {
      const u = t - 10
      const down = 4 * ease(t, 0, 6)
      const has = ease(t, 3, 10)
      const bite = arc(u, 84, 88) + arc(u, 90, 95)
      const pull = ease(u, 97, 103) - ease(u, 132, 140)
      const caught = isIn(u, 98, 134)
      const look = isIn(u, 40, 42) || isIn(u, 77, 79) ? 'shut' : caught && u > 104 && u < 128 ? 'happy' : 'open'
      sits(down, look, u > 4 ? (u > 104 && u < 130 ? 2 : 3) : 0, u > 84 && u < 98 ? 1 : 0, 0, 2 * has + 4 * pull)
      // Rute und Schnur
      const [gx, gy] = [39, 38.5 - 2 * has - 4 * pull]
      const tip = [66 - 6 * pull, 21 - 7 * pull + bite * 2.5] as const
      if (has > 0.05)
        times(30, i => {
          const p = (i / 29) * has
          const thick = 1.8 - 0.7 * p
          r(gx + (tip[0] - gx) * p, gy + (tip[1] - gy) * p - 3 * Math.sin(p * Math.PI) * (0.5 + pull), thick, thick, HAND)
        })
      hand(36, 37 + down - 4 - 2 * has - 4 * pull)
      if (has < 1) return
      const end = 45.5 - 13 * pull + bite * 2.4 + 0.5 * wave(u, 16)
      r(tip[0] + 0.6, tip[1] + 0.5, 0.5, Math.max(0, end - tip[1]), GRAY)
      if (caught) bug(tip[0] - 3 + wave(u, 5) * 0.8, end, u)
      else {
        r(tip[0] - 0.6, end - 0.5, 3, 1.5, RED)
        r(tip[0] - 0.6, end + 1, 3, 1, PAPER)
      }
      // Ringe auf dem Wasser
      const ring = bite > 0 ? 5 : 3 + wave(u, 16)
      if (!caught) {
        r(tip[0] + 0.9 - ring, 47.4, ring * 2, 0.6, BLUE)
      }
      if (isIn(u, 97, 103)) times(5, i => r(65 + (i - 2) * (u - 96) * 0.9, 45 - (u - 97) * (2 + dice(i, 2)) + (u - 97) ** 2 * 0.5, 1, 1, BLUE))
    },
  },
  {
    // Claude braucht eine Antwort: Sprechblase mit Fragezeichen, winkt.
    name: 'question',
    lasts: 72,
    loop: 12,
    draw: t => {
      const u = t - 12
      const size = ease(t, 2, 6) + 0.12 * arc(t, 5, 10)
      const hop = 3.5 * (arc(t, 0, 5) + arc(u, 30, 35) + arc(u, 36.5, 41))
      const waves = during(u, 4, 27, 4)
      lifted(hop, () =>
        him({ look: isIn(u, 44, 46) ? 'shut' : 'open', ey: isIn(u, 2, 42) ? -1 : 0, left: waves * (9 + 1.8 * wave(u, 6)), right: 1.2 * hop, squash: arc(t, 5, 7) + arc(u, 28, 30) + arc(u, 41, 43) }))
      const [w, h] = [17 * size, 14 * size]
      if (size < 0.2) return
      const bob = 0.8 * wave(u, 20)
      const [x, y] = [51 - w / 2, 18 - h / 2 + bob]
      edge(41.5, 25 + bob, 3, 2)
      r(41.5, 25 + bob, 3, 2, PAPER)
      r(39.5, 28 + bob, 2, 2, PAPER)
      bubble(x, y, w, h)
      if (size > 0.8) picture(48.5, 14.5 + bob, QUESTION, { '#': CLAY })
    },
  },
  {
    // Freut sich tanzend.
    name: 'dance',
    lasts: 52,
    draw: t => {
      const on = during(t, 1, 50, 4)
      const step = wave(t, 8)
      const beat = Math.abs(wave(t, 8))
      him({
        look: isIn(t, 3, 48) ? 'happy' : 'open',
        dx: step * 4 * on,
        lean: step * 1.6 * on,
        left: Math.max(0, step) * 9 * on,
        right: Math.max(0, -step) * 9 * on,
        squash: (1 - beat) * 1.8 * on,
        feet: [Math.max(0, step) * 2.5 * on, Math.max(0, step) * 2.5 * on, Math.max(0, -step) * 2.5 * on, Math.max(0, -step) * 2.5 * on],
      })
      ;[[4, 44, 1], [14, 3, 0], [24, 46, 0], [34, 1, 1]].forEach(([from = 0, x = 0, isDouble = 0]) => {
        const u = t - from
        if (u <= 0 || u >= 15) return
        const y = 28 - u * 1.1
        const at = x + wave(u, 10) * 1.2
        if (u < 1.5 || u > 13.5) return r(at, y + 4, 3, 2, GOLD)
        r(at, y + 4, 3, 2, GOLD)
        r(at + 2, y, 1, 5, GOLD)
        if (isDouble === 1) {
          r(at + 5, y + 4, 3, 2, GOLD)
          r(at + 7, y, 1, 5, GOLD)
          r(at + 2, y, 6, 1, GOLD)
        } else r(at + 3, y, 2, 1, GOLD)
      })
    },
  },
  {
    // Schreckt aus dem Schlaf hoch.
    name: 'wakeup',
    lasts: 16,
    draw: t => {
      const hop = 6 * arc(t, 1.5, 6.5)
      lifted(hop, () => him({ look: t < 1.5 ? 'shut' : 'open', squash: 1.4 * arc(t, 0, 1.5) + 2 * arc(t, 6.5, 9), left: 0.9 * hop, right: 0.9 * hop, ex: isIn(t, 9.5, 11.5) ? -3 : isIn(t, 12, 14.5) ? 3 : 0 }))
      const size = ease(t, 1.5, 3.5) - ease(t, 10, 12)
      if (size > 0.1) {
        r(24 - 1.5 * size, 17 - 6 * size - hop * 0.4, 3 * size, 6 * size, GOLD)
        r(24 - 1.5 * size, 18.5 - hop * 0.4, 3 * size, 2.5 * size, GOLD)
      }
    },
  },
  {
    // Winkt zum Abschied und taucht ab.
    name: 'bye',
    lasts: 16,
    draw: t => {
      const down = 22 * ease(t, 9, 14) - 2 * arc(t, 7, 10)
      paint.drop += down
      him({ look: 'happy', right: 9 * ease(t, 0, 3) + 2 * wave(t, 4) * ease(t, 2, 4), squash: arc(t, 6, 9) })
      paint.drop -= down
    },
  },
]

/** Am Schreibtisch: etwas ist schiefgegangen. Kreuz auf dem Bildschirm, Rauch, Schulterzucken. */
export const oops = (t: number, computer: number, last: (x: number, y: number, w: number, h: number) => void): void => {
  const shrug = during(t, 9, 20, 3)
  const jolt = arc(t, 0, 3)
  paint.lean = -1.5 * ease(t, 0, 1.5) * (1 - ease(t, 8, 11))
  paint.shrug = 4 * shrug + 2 * jolt
  pick(AT_COMPUTER, computer)({
    t,
    beat: 0,
    hands: 'still',
    aside: false,
    ex: isIn(t, 10, 20) ? -1 : 1,
    look: isIn(t, 12, 17) || isIn(t, 3, 4.5) ? 'shut' : 'open',
    screen: (x, y, w, h) => {
      if (t >= 24) return last(x, y, w, h)
      const isOn = t < 1 ? false : t < 2 || t > 3
      coarse(() => {
        r(x, y, w, h, t < 1 ? PAPER : INK)
        if (isOn) picture(x + w / 2 - 7, y + Math.floor(h / 2) - 7, CROSS, { '#': RED }, 2)
      })
    },
  })
  paint.lean = 0
  paint.shrug = 0
  times(5, i => {
    const u = t - 1 - i * 3
    if (u <= 0 || u > 11) return
    const size = 2.6 * ease(u, 0, 3) * (1 - ease(u, 5, 11))
    if (size > 0.2) r(66 + (i % 2) * 5 + wave(u + i * 3, 9) * 1.4 - size / 2, 8 - u * 0.75 - size / 2, size, size, i % 2 === 0 ? LINE : PALE)
  })
}

/** Am Schreibtisch: ein grosser gruener Haken, Clawd reisst die Arme hoch. */
export const passed = (t: number, computer: number, last: (x: number, y: number, w: number, h: number) => void): void => {
  const cheer = during(t, 3, 21, 3)
  paint.shrug = 6 * cheer
  pick(AT_COMPUTER, computer)({
    t,
    beat: 0,
    hands: 'still',
    aside: false,
    look: isIn(t, 4, 21) ? 'happy' : 'open',
    ey: 0,
    screen: (x, y, w, h) => {
      if (t >= 24) return last(x, y, w, h)
      coarse(() => {
        r(x, y, w, h, '#1f4a3a')
        picture(x + w / 2 - 9, y + Math.floor(h / 2) - 6, TICK.map(row => row.slice(0, Math.ceil((t - 1) * 3))), { '#': MINT }, 2)
      })
    },
  })
  paint.shrug = 0
  times(8, i => {
    const u = t - 4 - (i % 3)
    if (u <= 0 || u > 9) return
    const a = (i / 8) * Math.PI * 2
    const far = 1 - (1 - u / 9) ** 2
    const size = u > 6 ? 1 : 1.6
    r(64 + Math.cos(a) * 25 * far, 18 + Math.sin(a) * 19 * far, size, size, pick([GOLD, MINT, PALE], i))
  })
}

/** Am Schreibtisch angeklickt: schaut auf, lacht und winkt mit der freien Hand; bei `isLoved` steigen Herzen auf. */
export const greets = (t: number, computer: number, isLoved: boolean, lasts: number, last: (x: number, y: number, w: number, h: number) => void): void => {
  const up = during(t, 1, lasts - 1, 3)
  pick(AT_COMPUTER, computer)({ t, beat: 0, hands: 'still', aside: false, look: up > 0.3 ? 'happy' : 'open', lift: isLoved ? 2 * up : (6 + 1.6 * wave(t, 5)) * up, screen: last })
  if (isLoved) hearts(t, PLACES[computer]?.middle ?? 24, pick(HEADS, computer) - 3)
}
