import { FillType, Path2D, PathOp } from '@napi-rs/canvas';
import svgpath from 'svgpath';

const operations = {
  combine: PathOp.Union, subtract: PathOp.Difference,
  intersect: PathOp.Intersect, exclude: PathOp.Xor,
};
const fields = {
  rect: ['left', 'top', 'width', 'height', 'radius'],
  ellipse: ['left', 'top', 'width', 'height'],
  line: ['left', 'top', 'x2', 'y2'],
  path: ['path'],
};

function checkFields(spec, allowed) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) throw Error('Expected a shape object');
  for (const key of Object.keys(spec)) {
    if (!allowed.includes(key)) throw Error(`Unexpected path field: ${key}`);
    if (spec[key] === undefined) throw Error(`Missing value for ${key}`);
  }
}

function segments({ shape, left: x = 0, top: y = 0, width, height, radius = 0, x2, y2, path }) {
  if (shape === 'path') {
    if (typeof path !== 'string' || !path.trim()) throw Error('Expected SVG path data');
    const svg = svgpath(path);
    if (svg.err) throw Error(`Invalid SVG path: ${svg.err}`);
    svg.abs().unshort();
    for (const [cmd, ...args] of svg.segments) {
      if (!args.every(Number.isFinite) || (cmd === 'A' && (args[0] < 0 || args[1] < 0)))
        throw Error(`Invalid SVG path arguments for ${cmd}`);
    }
    return svg.unarc().segments;
  }
  if (![x, y].every(Number.isFinite)) throw Error('Invalid left or top');
  if (shape === 'line') {
    if (![x2, y2].every(Number.isFinite) || (x === x2 && y === y2)) throw Error('Invalid line endpoint x2/y2');
    return [['M', x, y], ['L', x2, y2]];
  }
  if (![width, height].every(n => Number.isFinite(n) && n > 0)) throw Error('Expected positive width and height');
  if (!Number.isFinite(radius) || radius < 0 || radius > Math.min(width, height) / 2)
    throw Error('Invalid rect radius');

  const right = x + width, bottom = y + height;
  if (shape === 'rect' && !radius)
    return [['M', x, y], ['H', right], ['V', bottom], ['H', x], ['Z']];

  // Ellipses and rounded rectangles share four cubic quarter arcs.
  const rx = shape === 'ellipse' ? width / 2 : radius;
  const ry = shape === 'ellipse' ? height / 2 : radius;
  const k = 4 * (Math.SQRT2 - 1) / 3;
  const dx = rx * k, dy = ry * k;
  const l = x + rx, t = y + ry;
  const r = width === rx * 2 ? l : right - rx, b = height === ry * 2 ? t : bottom - ry;
  const result = [['M', l, y]];
  if (l !== r) result.push(['H', r]);
  result.push(['C', r + dx, y, right, t - dy, right, t]);
  if (t !== b) result.push(['V', b]);
  result.push(['C', right, b + dy, r + dx, bottom, r, bottom]);
  if (l !== r) result.push(['H', l]);
  result.push(['C', l - dx, bottom, x, b + dy, x, b]);
  if (t !== b) result.push(['V', t]);
  result.push(['C', x, t - dy, l - dx, y, l, y], ['Z']);
  return result;
}

function knot(x, y) {
  return { linked: false, points: [x, y, x, y, x, y] };
}

function component(spec, index) {
  const { shape, operation = 'combine', fillRule = 'non-zero' } = spec ?? {};
  if (typeof shape !== 'string' || !Object.hasOwn(fields, shape)) throw Error('Invalid shape');
  checkFields(spec, ['shape', 'operation', 'fillRule', ...fields[shape]]);
  if (typeof operation !== 'string' || !Object.hasOwn(operations, operation)) throw Error('Invalid path operation');
  if (!index && operation !== 'combine') throw Error('First path operation must be combine');
  if (!['non-zero', 'even-odd'].includes(fillRule)) throw Error('Invalid fillRule');

  const result = [];
  let knots = [], x, y;
  function finish(open) {
    if (knots.length < 2) throw Error('Expected a drawable SVG subpath');
    const first = knots[0].points, last = knots.at(-1).points;
    if (!open) {
      x = first[2];
      y = first[3];
      if (knots.length > 2 && last[2] === x && last[3] === y) {
        [first[0], first[1]] = last;
        knots.pop();
      }
    }
    if (knots.length > 65535) throw Error('Too many knots for PSD subpath');
    if (knots.some(k => !k.points.every(n => Number.isFinite(Math.fround(n))))) throw Error('Invalid path coordinate');
    // ag-psd encodes continuation contours with an absent operation.
    const contour = { open, knots, fillRule };
    if (!result.length) contour.operation = operation;
    result.push(contour);
    knots = [];
  }
  for (const [cmd, a, b, c, d, e, f] of segments(spec)) {
    if (cmd === 'M') {
      if (knots.length) finish(true);
      x = a;
      y = b;
      knots.push(knot(x, y));
    } else if (cmd === 'Z') {
      finish(false);
    } else {
      if (!knots.length) knots.push(knot(x, y)); // Drawing after Z resumes at the start.
      const prev = knots.at(-1).points;
      let next;
      switch (cmd) {
        case 'L': next = knot(a, b); break;
        case 'H': next = knot(a, y); break;
        case 'V': next = knot(x, a); break;
        case 'C':
          next = knot(e, f);
          [prev[4], prev[5], next.points[0], next.points[1]] = [a, b, c, d];
          break;
        case 'Q':
          next = knot(c, d);
          prev[4] = (x + 2 * a) / 3;
          prev[5] = (y + 2 * b) / 3;
          next.points[0] = (c + 2 * a) / 3;
          next.points[1] = (d + 2 * b) / 3;
          break;
        default: throw Error(`Unsupported SVG path command: ${cmd}`);
      }
      x = next.points[2];
      y = next.points[3];
      knots.push(next);
    }
  }
  if (knots.length) finish(true);
  if (!result.length) throw Error('Empty SVG path');
  return result;
}

export function paths(spec) {
  let items = [spec];
  if (Object.hasOwn(spec ?? {}, 'paths')) {
    checkFields(spec, ['paths']);
    if (!Array.isArray(spec.paths) || !spec.paths.length) throw Error('Expected non-empty paths array');
    items = Array.from(spec.paths);
  }
  const contours = items.flatMap(component);
  validateOperations(contours);
  return contours;
}

function validateOperations(contours) {
  if (!Array.isArray(contours) || contours[0]?.operation !== 'combine') throw Error('First path operation must be combine');
  let hasOpen = false, operation;
  for (const contour of contours) {
    if (contour.operation !== undefined) operation = contour.operation;
    if (!Object.hasOwn(operations, operation)) throw Error('Invalid path operation');
    hasOpen ||= contour.open;
    if (hasOpen && operation !== 'combine') throw Error('Open paths require combine and must follow area operations');
  }
}

function draw(path, { knots, open }) {
  const start = knots[0].points;
  path.moveTo(start[2], start[3]);
  for (let i = 1; i < knots.length + (open ? 0 : 1); i++) {
    const p = knots[i - 1].points, q = knots[i % knots.length].points;
    if (p[4] === p[2] && p[5] === p[3] && q[0] === q[2] && q[1] === q[3]) {
      if (i < knots.length) path.lineTo(q[2], q[3]);
    } else path.bezierCurveTo(p[4], p[5], q[0], q[1], q[2], q[3]);
  }
  if (!open) path.closePath();
}

export function outline(paths) {
  validateOperations(paths);
  let closed;
  const strokes = new Path2D();
  for (let i = 0; i < paths.length;) {
    const { operation, fillRule } = paths[i];
    const part = new Path2D();
    let hasClosed = false;
    do {
      const current = paths[i++];
      // Skia path operations implicitly close curves and discard straight lines.
      draw(current.open ? strokes : part, current);
      if (!current.open) hasClosed = true;
    } while (i < paths.length && paths[i].operation === undefined);
    if (!hasClosed) continue;
    if (fillRule === 'even-odd') part.setFillType(FillType.EvenOdd);
    closed = closed ? closed.op(part, operations[operation]) : part;
  }
  // Canvas fill() defaults to winding, regardless of the path's fill type.
  const result = closed ? closed.asWinding() : new Path2D();
  result.addPath(strokes);
  return result;
}
