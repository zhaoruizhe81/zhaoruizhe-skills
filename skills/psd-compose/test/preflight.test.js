import test from 'node:test';
import assert from 'node:assert/strict';
import { preflight } from '../lib/preflight.js';

const photo = { name: 'photo', src: 'photo.png' };
const doc = { width: 1024, height: 1024, layers: [photo] };

test('preflight counts background, nested hidden groups, layers and disabled masks', () => {
  const base = preflight(doc, 4096);
  const group = { name: 'folder', type: 'group', hidden: true,
    layers: [{ ...photo, mask: { src: 'mask.png', disabled: true } }] };
  const heavy = preflight({ ...doc, background: '#fff', layers: [photo, group] }, 4096);
  assert.ok(heavy.estimatedMiB >= base.estimatedMiB + 64);
  assert.throws(() => preflight(doc, 1), /estimated .* exceeds memory budget 1 MiB/);
  for (const invalid of ['oops', '0', '-1', '1.1'])
    assert.throws(() => preflight(doc, invalid), /PSQ_MEMORY_MB/);
});

test('oversized document rejected by arithmetic only', () => {
  assert.throws(() => preflight({ ...doc, width: 30000, height: 30000 }, 6144), /30000x30000/);
});

test('manifest validation rejects unknown keys and malformed backgrounds', () => {
  assert.throws(() => preflight({ ...doc, dpi: 300 }), /manifest.dpi/);
  assert.throws(() => preflight({ ...doc, background: ['#abc'] }), /manifest.background/);
  assert.throws(() => preflight(null), /manifest/);
});
