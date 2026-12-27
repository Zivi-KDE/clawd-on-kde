import { writeFileSync } from 'node:fs'
import { gzipSync } from 'node:zlib'

import { ARRIVALS } from './busy-clawd/hooks/arrivals'
import { greet, step, typing } from './busy-clawd/hooks/clicks'
import { IDLES } from './busy-clawd/hooks/idles'
import { begin, betweenOf, dropOf, hear, idleOf, move, tick, timeOf } from './busy-clawd/hooks/motion'
import { ABOVE, coarse, HEIGHT, LEFT, paint } from './busy-clawd/hooks/pixels'
import type { Part } from './busy-clawd/hooks/pixels'
import { deliver } from './busy-clawd/hooks/post'
import { frame, HOPPER, restOf, SCREENS } from './busy-clawd/hooks/scenes'
import type { Doing, OwnWork } from './busy-clawd/types'
import { EXTRAS, greets, oops, passed } from './extras'

/**
 * Nimmt alle Animationen als Rechteck-Listen auf (30 Bilder je Sekunde, die Bilder dazwischen rechnet das Overlay aus)
 * und schreibt sie nach assets/clips.bin.gz. Aufruf: node --import ./loader.mjs export.ts <ziel>
 */

const FPS = 30
const PER_TICK = FPS / 10
/**
 * `loop`: ab welchem Bild sie sich wiederholt, -1 fuer einmal. `isSoft`: am Ende ueberblenden, weil Text springt.
 * `seat`: an welchem Computer er sitzt, -1 im Stehen. `room`: wie viele Helfer links neben ihm Platz haben.
 */
type Clip = { name: string; room: number; loop: number; isSoft: boolean; seat: number; frames: Part[][] }
const clips: Clip[] = []

// Blinzeln und andere Zufaelle sollen bei jedem Export gleich ausfallen.
let seed = 7
Math.random = () => {
  seed = (seed * 16807) % 2147483647
  return seed / 2147483647
}

const film = (name: string, ticks: number, draw: (t: number) => Part[], how: Partial<Omit<Clip, 'name' | 'frames'>> & { loopAt?: number } = {}): void => {
  const { loopAt, room = 0, isSoft = false, seat = -1 } = how
  const frames = Array.from({ length: Math.round(ticks * PER_TICK) }, (_, i) => draw(i / PER_TICK))
  clips.push({ name, room, isSoft, seat, loop: loopAt === undefined ? -1 : Math.round(loopAt * PER_TICK), frames })
}
/** Etwas, das mit den Bausteinen selbst gezeichnet ist, an Clawds Platz. */
const alone = (draw: () => void): Part[] => {
  Object.assign(paint, { parts: [], origin: LEFT, drop: 0, isBlinking: false, into: 1, lean: 0, shrug: 0, turned: 0 })
  draw()
  return paint.parts
}
const isShut = (t: number, at: readonly number[]): boolean => at.some(from => t >= from && t < from + 1.7)

// ---- Allein und im Stehen ----

IDLES.forEach((one, i) => film(`idle-${i}`, one.lasts, t => frame('idle', 0, 0, undefined, undefined, 0, { which: i, t })))
ARRIVALS.forEach((one, i) => film(`arrive-${i}`, one.lasts / PER_TICK, t => alone(() => one.draw(t * PER_TICK))))
EXTRAS.forEach(({ name, lasts, loop, draw }) => film(name, lasts, t => alone(() => draw(t)), loop === undefined ? {} : { loopAt: loop }))
film('click', 30, t => frame('idle', 0, 0, undefined, undefined, 0, { which: 7, t }))
film('done', 28, t => frame('done', t, 0))
film('thinking', 482, t => frame('ponder', t, 0, undefined, undefined, 0, undefined, isShut(t % 160, [27, 81, 84.5, 133]), { aloft: Math.min(1, t / 2) }), { loopAt: 2 })
film('asleep', 120, t => frame('sleep', t, 0), { loopAt: 60 })
film('usage', 254, t => frame('spent', Math.max(0, t - 14), 0, undefined, undefined, 0, undefined, isShut(t % 120, [70, 95]), { cap: Math.min(1, t / 6), cocoa: Math.max(0, Math.min(1, (t - 7) / 6)) }), { loopAt: 14 })
film('compact', 14 + 180, t => {
  const p = Math.max(0, t - 14)
  return frame('compact', t, 0, undefined, undefined, 0, undefined, false, { press: { n: Math.floor(p / 45), p: p % 45, up: Math.min(1, t / 9), sat: Math.max(0, Math.min(1, (t - 9) / 3)) } })
}, { loopAt: 14, isSoft: true })

// ---- An den fuenf Computern ----

/** Der Kleine auf der Riesentastatur huepft immer ganze Runden und ruht dann auf der linken Taste. */
const beatFor = (computer: number, hands: 'type' | 'scroll', t: number, lasts: number): number => {
  if (computer !== HOPPER) return t
  const [hops, round] = hands === 'type' ? [48, 60] : [16, 64]
  const whole = Math.floor(lasts / round) * round + (lasts % round >= hops ? hops : 0)
  return t < whole ? t : hops
}
const two = { helpers: [1, 2], born: 2 }
const LAST: readonly OwnWork[] = ['code', 'command', 'read', 'code', 'command']
const WORK = [
  ['command', 'command', 'type', 0, 240],
  ['edit', 'code', 'type', 0, 224],
  ['read', 'read', 'scroll', 0, 140],
  ['web', 'web', 'scroll', 240, 240],
  ['reply', 'reply', 'type', 0, 60],
] as const
const atDesk = (computer: number): void => {
  for (const [name, act, hands, from, lasts] of WORK)
    film(`${name}@${computer}`, lasts, t => frame(act, t + from, computer, { act, t: t + from }, undefined, 0, undefined, isShut(t, [23, 58, 97, 100.5, 144, 183, 219]), { beat: beatFor(computer, hands, t, lasts) }), { loopAt: 0, isSoft: name !== 'reply' && name !== 'web', seat: computer })
  const act = LAST[computer] ?? 'code'
  const shown = { act, t: restOf({ act, t: 100 }) }
  film(`thinking-again@${computer}`, 162, t => frame('think', t, computer, shown, undefined, 0, undefined, isShut(t, [34, 79, 82.5, 131]), { aloft: Math.min(1, t / 2) }), { loopAt: 2, seat: computer })
  film(`offline@${computer}`, 140, t => frame('stuck', t, computer, { act: 'stuck', t }, undefined, 0, undefined, isShut(t, [12, 78, 124]), { beat: computer === HOPPER ? Math.min(t % 35, 16) : t }), { loopAt: 0, seat: computer })
  const last = (x: number, y: number, w: number, h: number): void => coarse(() => SCREENS[act](x, y, w, h, shown.t, { helpers: [], room: 0 }, 0))
  film(`oops@${computer}`, 28, t => alone(() => oops(t, computer, last)), { seat: computer })
  film(`passed@${computer}`, 28, t => alone(() => passed(t, computer, last)), { seat: computer })
  film(`click@${computer}`, 18, t => alone(() => greets(t, computer, false, 18, last)), { seat: computer })
  film(`love@${computer}`, 30, t => alone(() => greets(t, computer, true, 30, last)), { seat: computer })

  play(`agents@${computer}`, 2, { act: 'team', computer }, [[0.4, { helpers: [1], born: 1 }], [0.9, two]], 0, 24, { loopAt: 3 })
  play(`failed@${computer}`, 2, { act: 'team', computer, ...two }, [[1, { helpers: [1], cut: [{ id: 2, how: 'failed' }] }]], 0, 4.6)
  play(`plane@${computer}`, 2, { act: 'think', computer, ...two }, [[0.5, { mail: [{ id: 1, way: 'out', to: 2 }] }]], 0, 4.6)
  play(`screens@${computer}`, 2, { act: 'think', computer, ...two, mail: [{ id: 1, way: 'out', to: 1 }] }, [[0.4, { mail: [{ id: 2, way: 'out', to: 1 }] }]], 0, 4.4)
  play(`letter-in@${computer}`, 0, { act: 'think', computer, ...(computer % 2 === 1 && { mail: [{ id: 1, way: 'in' }] }) }, [[0.2, { mail: [{ id: 2 + (computer % 2), way: 'in' }] }], [6, { act: 'read' }]], 0.2, 7.6)
  play(`letter-out@${computer}`, 0, { act: 'think', computer, ...(computer % 2 === 1 && { mail: [{ id: 1, way: 'out' }] }) }, [[0.2, { mail: [{ id: 2 + (computer % 2), way: 'out' }] }], [5.4, { act: 'read' }]], 0.2, 7)
}

// ---- Geschichten mit Helfern und Post, vom Original selbst gespielt ----

type Event = readonly [second: number, change: Partial<Doing>]
const play = (name: string, room: number, start: Partial<Doing>, events: readonly Event[], from: number, to: number, how: { loopAt?: number; seat?: number } = {}): void => {
  const doing: Doing = { act: 'idle', task: 'code', computer: 4, helpers: [], born: 0, ...start }
  const live = begin(doing)
  live.untilIdle = 1e9
  let now = doing
  const frames: Part[][] = []
  for (let i = 0; i < to * FPS; i++) {
    for (const [second, change] of events) {
      if (Math.round(second * FPS) !== i) continue
      now = { ...now, ...change }
      hear(live, now)
    }
    if (i % 3 === 0) tick(live, false)
    deliver(live, room, false)
    move(live, room, false)
    step(live, false)
    if (i < from * FPS) continue
    greet(live, false)
    // Was in Zehntelsekunden laeuft, bekommt hier seine Zwischenwerte.
    const part = (i % 3) / 3
    const isTyping = live.finishing === undefined && live.stop === undefined && live.show === undefined
    const shown = live.shown && { ...live.shown, t: live.shown.t + (isTyping && live.scene !== 'think' ? part : 0) }
    const between = betweenOf(live)
    const isGoing = isTyping && between.isResting !== true && live.scene !== 'think' && live.scene !== 'team'
    const helpers = typing(live).map(one => ({ ...one, age: one.age + (one.reads === undefined && one.leaving === undefined ? part : 0) }))
    frames.push(frame(live.scene, timeOf(live) + (live.scene === 'think' ? part : 0), live.computer, shown, { helpers, room }, dropOf(live), idleOf(live), live.lids.shut > 0, { ...between, beat: (between.beat ?? 0) + (isGoing ? part : 0) }))
  }
  const { loopAt, seat = doing.computer } = how
  clips.push({ name, room, isSoft: loopAt !== undefined, seat, loop: loopAt === undefined ? -1 : Math.round((loopAt - from) * FPS), frames })
}
for (let computer = 0; computer < 5; computer++) atDesk(computer)
play('background', 0, { act: 'idle', shell: 'running' }, [[8, { shell: 'completed' }]], 0, 11, { seat: -1 })

// ---- Glaetten: Wo dieselben Teile weiterlaufen, werden Spruenge zu kurzen Bewegungen ----

const FAR = 7
const isSame = (a: readonly Part[], b: readonly Part[]): boolean => a.length === b.length && a.every((p, i) => p[4] === b[i]?.[4] && p[5] === b[i]?.[5])
const ease3 = (frames: Part[][], loop: number): Part[][] => {
  const last = frames.length - 1
  return frames.map((now, i) => {
    const near = [i === 0 ? undefined : frames[i - 1], i === last ? (loop < 0 ? undefined : frames[loop]) : frames[i + 1]].map(one => (one !== undefined && isSame(now, one) ? one : undefined))
    if (near[0] === undefined && near[1] === undefined) return now
    return now.map((part, j) => {
      if (part[5] === true) return part
      const at = (one: Part[] | undefined, k: 0 | 1 | 2 | 3): number => {
        const other = one?.[j]
        const isClose = other !== undefined && Math.abs(other[0] - part[0]) < FAR && Math.abs(other[1] - part[1]) < FAR && Math.abs(other[3] - part[3]) < FAR
        return isClose ? other[k] : part[k]
      }
      const mix = (k: 0 | 1 | 2 | 3): number => (at(near[0], k) + 2 * part[k] + at(near[1], k)) / 4
      return [mix(0), mix(1), mix(2), mix(3), part[4], part[5]] as Part
    })
  })
}

// ---- Fugen ----

/**
 * Teile, die sich beruehren, bekaemen in Bewegung eine haarfeine Fuge, weil beide den Pixel an der Naht nur halb decken.
 * Deshalb reicht das untere Teil dort ein Stueck unter das obere. Zu sehen ist davon nichts.
 */
const key = (n: number): number => Math.round(n * 64)
const isOff = (n: number): boolean => key(n) % 32 !== 0
const joined = (parts: readonly Part[]): Part[] => {
  const at = new Map<string, number[]>()
  parts.forEach(([x, y, w, h], i) => {
    for (const [side, n] of [['l', x], ['t', y], ['r', x + w], ['b', y + h]] as const) if (isOff(n)) at.set(side + key(n), [...(at.get(side + key(n)) ?? []), i])
  })
  if (at.size === 0) return [...parts]
  return parts.flatMap((part, i) => {
    let [left, top, right, low] = [part[0], part[1], part[0] + part[2], part[1] + part[3]]
    const [l, t, rr, b] = [left, top, right, low]
    const more: Part[] = []
    const over = (side: string, n: number): readonly Part[] =>
      [-1, 0, 1].flatMap(d => at.get(side + (key(n) + d)) ?? []).flatMap(j => (j > i && parts[j] !== undefined ? [parts[j]] : []))
    const lay = (x: number, y: number, x2: number, y2: number): void => void more.push([x, y, x2 - x, y2 - y, part[4], part[5]])
    for (const [x, y, w, h] of over('l', rr)) {
      const [from, to, far] = [Math.max(y, t), Math.min(y + h, b), Math.min(0.5, w)]
      if (to > from) from <= t && to >= b ? (right = Math.max(right, rr + far)) : lay(rr - 0.25, from, rr + far, to)
    }
    for (const [x, y, w, h] of over('r', l)) {
      const [from, to, far] = [Math.max(y, t), Math.min(y + h, b), Math.min(0.5, w)]
      if (to > from) from <= t && to >= b ? (left = Math.min(left, l - far)) : lay(l - far, from, l + 0.25, to)
    }
    for (const [x, y, w, h] of over('t', b)) {
      const [from, to, far] = [Math.max(x, l), Math.min(x + w, rr), Math.min(0.5, h)]
      if (to > from) from <= l && to >= rr ? (low = Math.max(low, b + far)) : lay(from, b - 0.25, to, b + far)
    }
    for (const [x, y, w, h] of over('b', t)) {
      const [from, to, far] = [Math.max(x, l), Math.min(x + w, rr), Math.min(0.5, h)]
      if (to > from) from <= l && to >= rr ? (top = Math.min(top, t - far)) : lay(from, t - far, to, t + 0.25)
    }
    return [[left, top, right - left, low - top, part[4], part[5]] as Part, ...more]
  })
}

// ---- Schreiben ----

const colors: string[] = []
const rects = new Map<string, number>()
const table: number[] = []
const known = new Map<string, number>()
const cells: number[] = []
const starts: number[] = [0]
const store = (parts: readonly Part[]): number => {
  const ids = parts.map(([x, y, w, h, color, isCoarse]) => {
    if (!colors.includes(color)) colors.push(color)
    // Was nur noch einen Hauch neben dem Raster liegt, kommt darauf zur Ruhe.
    const row = [x, y, x + w, y + h].map(n => (Math.abs(n * 64 - Math.round(n * 2) * 32) < 2.5 ? Math.round(n * 2) * 32 : Math.round(n * 64)))
    row.push(colors.indexOf(color), isCoarse === true ? 1 : 0)
    const name = row.join()
    let id = rects.get(name)
    if (id === undefined) {
      id = rects.size
      rects.set(name, id)
      table.push(...row)
    }
    return id
  })
  const all = ids.join()
  let id = known.get(all)
  if (id === undefined) {
    id = known.size
    known.set(all, id)
    cells.push(...ids)
    starts.push(cells.length)
  }
  return id
}
const listed = clips.map(({ name, room, loop, isSoft, seat, frames }) => {
  const smooth = ease3(ease3(frames, loop), loop)
  return { name, room, loop, soft: isSoft, seat, frames: smooth.map(parts => store(joined(parts))) }
})
const head = Buffer.from(JSON.stringify({ fps: FPS, height: HEIGHT, above: ABOVE, left: LEFT, colors, rects: rects.size, frames: known.size, cells: cells.length, clips: listed }))
const size = Buffer.alloc(4)
size.writeUInt32LE(head.length)
const pad = Buffer.alloc((4 - ((4 + head.length) % 4)) % 4)
const raw = Buffer.concat([size, head, pad, Buffer.from(new Uint32Array(starts).buffer), Buffer.from(new Uint32Array(cells).buffer), Buffer.from(new Int16Array(table).buffer)])
const target = process.argv[2] ?? '../assets/clips.bin.gz'
writeFileSync(target, gzipSync(raw, { level: 9 }))
console.log(`${clips.length} Animationen, ${known.size} Bilder, ${rects.size} Rechtecke, ${(raw.length / 1e6).toFixed(1)} MB roh, Farben: ${colors.length}`)
