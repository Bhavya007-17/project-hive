// Draws a part to scale from its data: outline, holes and sizes, all in millimeters.
import { h, s, doubt, rich } from './dom.js'

const WIDTH = 470, HEIGHT = 360, LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
const round = (n) => String(Math.round(n * 100) / 100).replace('-', '−')
const textWidth = (text) => String(text).length * 6.6

/** The smallest box around all shapes and holes. */
export function bounds(d) {
  const points = []
  for (const q of [...d.shapes, ...(d.holes ?? [])]) {
    if (q.pts) points.push(...q.pts)
    else if (q.t === 'rect') points.push([q.x, q.y], [q.x + q.w, q.y + q.h])
    else { const rx = (q.d ?? q.w) / 2, ry = (q.d ?? q.h) / 2; points.push([q.x - rx, q.y - ry], [q.x + rx, q.y + ry]) }
  }
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1])
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) }
}

/** Holes of the same kind and size share one letter. */
export function holeGroups(holes = []) {
  const groups = new Map()
  for (const hole of holes) {
    const size = hole.d ? `Ø${round(hole.d)}` : `${round(hole.w)} × ${round(hole.h)}`
    const name = hole.kind === 'threaded' ? `${hole.thread ?? size} thread${hole.depth ? `, ${round(hole.depth)} mm deep` : ''}` : hole.kind === 'slot' ? `slot ${size} mm` : `${size} mm hole${hole.depth ? `, ${round(hole.depth)} mm deep` : ''}`
    if (!groups.has(name)) groups.set(name, { letter: LETTERS[groups.size] ?? '?', name, holes: [] })
    groups.get(name).holes.push(hole)
  }
  return [...groups.values()]
}

/** Give each size line a level, so that lines on one side never lie on each other. */
export function levels(dims, side, scale) {
  const flat = side === 'top' || side === 'bottom', axis = flat ? 0 : 1, rows = []
  const own = dims.filter((q) => q.a && q.side === side).map((q) => {
    const from = Math.min(q.a[axis], q.b[axis]) * scale, to = Math.max(q.a[axis], q.b[axis]) * scale
    const need = flat ? Math.max(0, textWidth(q.text) + 8 - (to - from)) / 2 : 0
    return { q, from: from - need, to: to + need, size: to - from }
  }).sort((a, b) => a.size - b.size)
  for (const item of own) {
    let level = rows.findIndex((row) => row.every((r) => item.to + 4 < r.from || item.from - 4 > r.to))
    if (level < 0) level = rows.push([]) - 1
    rows[level].push(item)
  }
  return rows.map((row) => row.map((r) => r.q))
}

export function drawing(d) {
  const b = bounds(d), w = Math.max(b.x1 - b.x0, 1), t = Math.max(b.y1 - b.y0, 1), dims = d.dims ?? []
  const rounds = dims.filter((q) => q.circle)
  let scale = Math.min(WIDTH / w, HEIGHT / t)
  const side = Object.fromEntries(['top', 'bottom', 'left', 'right'].map((k) => [k, levels(dims, k, scale)]))
  const vertical = (rows) => rows.reduce((sum, row) => sum + 14 + Math.max(...row.map((q) => textWidth(q.text))), 0)
  const label = (which) => Math.max(0, ...rounds.filter((_, i) => i % 2 === which).map((q) => textWidth(q.text) + 14))
  const m = { left: 12 + vertical(side.left) + label(1), right: 12 + vertical(side.right) + label(0), top: 14 + side.top.length * 22, bottom: 14 + side.bottom.length * 22 }
  const W = Math.round(w * scale + m.left + m.right), H = Math.round(t * scale + m.top + m.bottom)
  const X = (x) => m.left + (x - b.x0) * scale, Y = (y) => m.top + (b.y1 - y) * scale
  const art = [], over = [], list = []

  d.shapes.forEach((q, i) => {
    const props = { class: `s-${q.k ?? 'body'}` }
    let node, at, room = 0
    if (q.t === 'rect') {
      node = s('rect', { ...props, x: X(q.x), y: Y(q.y + q.h), width: q.w * scale, height: q.h * scale, rx: (q.r ?? 0) * scale })
      const big = q.k === 'body' || q.k === 'keepout'
      at = big ? [X(q.x) + 11, Y(q.y + q.h) + 12] : [X(q.x + q.w / 2), Y(q.y + q.h / 2)]
      room = !big && q.h * scale > 14 ? q.w * scale - 6 : 0
    } else if (q.t === 'circle') {
      const r = q.d / 2 * scale, turn = (200 + i * 28) * Math.PI / 180
      node = s('circle', { ...props, cx: X(q.x), cy: Y(q.y), r })
      at = [X(q.x) + r * Math.cos(turn), Y(q.y) + r * Math.sin(turn)]
    } else {
      node = s('polygon', { ...props, points: q.pts.map((p) => `${X(p[0])},${Y(p[1])}`).join(' ') })
      at = [X(q.pts.reduce((a, p) => a + p[0], 0) / q.pts.length), Y(q.pts.reduce((a, p) => a + p[1], 0) / q.pts.length)]
    }
    art.push(node)
    if (!q.label) return
    if (textWidth(q.label) < room) return over.push(s('text', { class: 'in', x: at[0], y: at[1] }, q.label))
    list.push(q.label)
    over.push(s('g', { class: 'no' }, s('circle', { cx: at[0], cy: at[1], r: 7.5 }), s('text', { x: at[0], y: at[1] }, String(list.length))))
  })

  const groups = holeGroups(d.holes)
  for (const g of groups) {
    for (const q of g.holes) {
      const cx = X(q.x), cy = Y(q.y), r = (q.d ?? Math.min(q.w, q.h)) / 2 * scale
      if (q.d) {
        art.push(s('circle', { class: 'hole', cx, cy, r }))
        if (q.kind === 'threaded') art.push(s('path', { class: 'thread', d: `M${cx + r + 2} ${cy}A${r + 2} ${r + 2} 0 1 1 ${cx} ${cy - r - 2}` }))
      } else art.push(s('rect', { class: 'hole', x: cx - q.w * scale / 2, y: cy - q.h * scale / 2, width: q.w * scale, height: q.h * scale, rx: r, transform: q.angle ? `rotate(${-q.angle} ${cx} ${cy})` : null }))
      const c = Math.max(r + 5, 7)
      art.push(s('path', { class: 'cross', d: `M${cx - c} ${cy}h${2 * c}M${cx} ${cy - c}v${2 * c}` }))
      over.push(s('text', { class: 'letter', x: cx + r * 0.75 + 7, y: cy - r * 0.75 - 6 }, g.letter))
    }
  }

  const line = (d2) => art.push(s('path', { class: 'dim', d: d2 }))
  const arrow = (x, y, dx, dy) => art.push(s('path', { class: 'head', d: `M${x} ${y}l${dx * 7 - dy * 2.4} ${dy * 7 - dx * 2.4}l${dy * 4.8} ${dx * 4.8}z` }))
  for (const k of ['top', 'bottom']) {
    side[k].forEach((row, i) => row.forEach((q) => {
      const y = k === 'top' ? Y(b.y1) - 14 - i * 22 : Y(b.y0) + 14 + i * 22
      const [x1, x2] = [X(q.a[0]), X(q.b[0])].sort((p, r) => p - r), small = x2 - x1 < 18
      line(`M${X(q.a[0])} ${Y(q.a[1])}V${y + (k === 'top' ? -4 : 4)}M${X(q.b[0])} ${Y(q.b[1])}V${y + (k === 'top' ? -4 : 4)}M${small ? x1 - 9 : x1} ${y}H${small ? x2 + 9 : x2}`)
      arrow(x1, y, small ? -1 : 1, 0); arrow(x2, y, small ? 1 : -1, 0)
      over.push(s('text', { class: 'size', x: (x1 + x2) / 2, y: y - 1 }, q.text))
    }))
  }
  for (const k of ['left', 'right']) {
    let x = k === 'left' ? X(b.x0) - label(1) - 12 : X(b.x1) + label(0) + 12
    for (const row of side[k]) {
      const wide = Math.max(...row.map((q) => textWidth(q.text)))
      for (const q of row) {
        const [y1, y2] = [Y(q.a[1]), Y(q.b[1])].sort((p, r) => p - r), small = y2 - y1 < 18, e = k === 'left' ? -4 : 4
        line(`M${X(q.a[0])} ${Y(q.a[1])}H${x + e}M${X(q.b[0])} ${Y(q.b[1])}H${x + e}M${x} ${small ? y1 - 9 : y1}V${small ? y2 + 9 : y2}`)
        arrow(x, y1, 0, small ? -1 : 1); arrow(x, y2, 0, small ? 1 : -1)
        over.push(s('text', { class: `size ${k}`, x: x + (k === 'left' ? -5 : 5), y: (y1 + y2) / 2 }, q.text))
      }
      x += (k === 'left' ? -1 : 1) * (wide + 14)
    }
  }
  for (const q of dims.filter((k) => k.a && k.side === 'along')) {
    let ends = [q.a, q.b].map((p) => [X(p[0]), Y(p[1])])
    if (ends[0][0] > ends[1][0]) ends = ends.reverse()
    const [[ax, ay], [bx, by]] = ends, long = Math.hypot(bx - ax, by - ay), ux = (bx - ax) / long, uy = (by - ay) / long
    const mx = (ax + bx) / 2, my = (ay + by) / 2, outside = -uy * (mx - X((b.x0 + b.x1) / 2)) + ux * (my - Y((b.y0 + b.y1) / 2)) >= 0 ? 1 : -1
    const ox = -uy * 24 * outside, oy = ux * 24 * outside
    line(`M${ax} ${ay}l${ox * 1.17} ${oy * 1.17}M${bx} ${by}l${ox * 1.17} ${oy * 1.17}M${ax + ox} ${ay + oy}L${bx + ox} ${by + oy}`)
    for (const [x, y, k] of [[ax + ox, ay + oy, 1], [bx + ox, by + oy, -1]]) {
      const tip = (along, across) => `${x + (ux * along - uy * across) * k} ${y + (uy * along + ux * across) * k}`
      art.push(s('path', { class: 'head', d: `M${x} ${y}L${tip(7, 2.4)}L${tip(7, -2.4)}z` }))
    }
    over.push(s('text', { class: 'size', x: mx + ox, y: my + oy, transform: `rotate(${Math.atan2(uy, ux) * 180 / Math.PI} ${mx + ox} ${my + oy})` }, q.text))
  }
  rounds.forEach((q, i) => {
    const right = i % 2 === 0, row = Math.floor(i / 2), up = row % 2 === 0, dia = q.circle[2]
    const tx = right ? X(b.x1) + 10 : X(b.x0) - 10, ty = up ? Y(b.y1) + 8 + row * 9 : Y(b.y0) - 8 - (row - 1) * 9
    // Of several holes with this size, the line goes to the nearest one.
    const far = ([x, y]) => Math.hypot(X(x) - tx, Y(y) - ty)
    const [cx, cy] = [q.circle, ...(d.holes ?? []).filter((k) => k.d === dia).map((k) => [k.x, k.y])].sort((p, r) => far(p) - far(r))[0]
    const turn = Math.atan2(ty - Y(cy), tx - X(cx)), r = dia / 2 * scale
    line(`M${X(cx) + r * Math.cos(turn)} ${Y(cy) + r * Math.sin(turn)}L${tx} ${ty}`)
    over.push(s('text', { class: `size ${right ? 'right' : 'left'}`, x: tx + (right ? 3 : -3), y: ty }, q.text))
  })

  return h('figure', { class: 'drawing' },
    h('figcaption', null, h('strong', null, d.title), doubt(d.state)),
    h('div', { class: 'scroll' }, s('svg', { viewBox: `0 0 ${W} ${H}`, style: `min-width:${Math.round(W * 0.8)}px;max-width:${W}px`, role: 'img', 'aria-label': `${d.title}. The sizes stand in the table below.` }, art, over)),
    list.length > 0 && h('ol', { class: 'legend-list' }, list.map((text) => h('li', null, text))),
    groups.length > 0 && h('table', { class: 'holes' },
      h('thead', null, h('tr', null, h('th', null, 'Holes'), h('th', null, 'Centers in mm (across, up)'))),
      h('tbody', null, groups.map((g) => h('tr', null,
        h('th', { scope: 'row' }, h('b', null, g.letter), ` ${g.holes.length} × ${g.name}`),
        h('td', null, g.holes.map((q) => `(${round(q.x)}, ${round(q.y)})`).join('  ')))))),
    d.note && h('p', { class: 'note' }, rich(d.note)))
}
