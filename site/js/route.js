// The line between two boxes of the overview. It has no page parts, so the tests can read it.
const IN = 24                                   // how far from a corner a line may start

/** Boxes are { x0, x1, y0, y1 }. "down" leaves at the bottom: straight, or from the middle when the other box stands beside it.
    Anything else leaves at the side that faces the other box. */
export function route(a, b, way) {
  if (way === 'down') {
    const to = (b.x0 + b.x1) / 2, from = to >= a.x0 + IN && to <= a.x1 - IN ? to : (a.x0 + a.x1) / 2, half = (a.y1 + b.y0) / 2
    return from === to ? [[from, a.y1], [to, b.y0]] : [[from, a.y1], [from, half], [to, half], [to, b.y0]]
  }
  const right = a.x1 <= b.x0, x0 = right ? a.x1 : a.x0, x1 = right ? b.x0 : b.x1
  const low = Math.max(a.y0, b.y0), high = Math.min(a.y1, b.y1)
  if (high - low > 2 * IN) { const y = (low + high) / 2; return [[x0, y], [x1, y]] }
  const up = b.y0 < a.y0, x = (x0 + x1) / 2, y0 = up ? a.y0 + IN : a.y1 - IN, y1 = up ? b.y1 - IN : b.y0 + IN
  return [[x0, y0], [x, y0], [x, y1], [x1, y1]]
}
