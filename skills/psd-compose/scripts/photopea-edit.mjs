import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { createCanvas, loadImage } from '@napi-rs/canvas';
import { readPsd } from 'ag-psd';
import { memoryBudget } from '../lib/preflight.js';
import { bitmap } from './layer-pixels.mjs';
import { differences } from './photopea-structure.mjs';
import { pixelDiff } from './pixel-diff.mjs';

function entries(layers, path = []) {
  return layers.flatMap((layer, i) => {
    const indices = [...path, layers.length - i - 1];
    return [{ layer, indices }, ...entries(layer.children ?? [], indices)];
  });
}

const readOptions = { useRawData: true, skipCompositeImageData: true, skipThumbnail: true };

function instances(bytes, index) {
  const doc = readPsd(bytes, readOptions);
  const all = entries(doc.children).map(item => item.layer).filter(l => l.placedLayer);
  const id = [...new Set(all.map(l => l.placedLayer.id))][index];
  const linked = doc.linkedFiles?.find(f => f.id === id)?.data;
  const layers = all.filter(l => l.placedLayer.id === id).map(layer => ({ name: layer.name, ...bitmap(layer) }));
  return { linked, layers };
}

async function replacement(file, { width, height }) {
  const budget = memoryBudget() * 1048576;
  if (fs.statSync(file).size + width * height * 16 > budget) throw Error('replacement exceeds memory budget');
  const data = fs.readFileSync(file);
  if (data.length < 24 || data.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a' ||
      data.readUInt32BE(16) !== width || data.readUInt32BE(20) !== height) throw Error('expected same-size PNG');
  const image = await loadImage(data);
  if (image.width !== width || image.height !== height) throw Error('replacement dimensions changed on decode');
  const ctx = createCanvas(width, height).getContext('2d');
  ctx.drawImage(image, 0, 0);
  const pixels = ctx.getImageData(0, 0, width, height).data;
  for (let i = 3; i < pixels.length; i += 4) if (pixels[i] !== 255) throw Error('replacement PNG must be opaque');
  return { data, hash: createHash('sha256').update(pixels).digest('hex') };
}

// Change only the requested field in the expected structure. Keep original typography for glyph review.
export async function planEdit(expected, bytes, options) {
  const name = options['edit-layer'];
  const keys = ['text', 'mask', 'smart', 'blur'].filter(key => options[`edit-${key}`] !== undefined);
  if (name === undefined && !keys.length) return;
  const matches = entries(expected.layers).filter(item => item.layer.name === name);
  if (matches.length !== 1 || keys.length !== 1) throw Error('expected unique --edit-layer and one of --edit-text, --edit-mask, --edit-smart, --edit-blur');
  const [{ layer, indices }] = matches, [kind] = keys, value = options[`edit-${kind}`];
  const target = 'app.activeDocument' + indices.map(i => `.layers[${i}]`).join('');
  const select = `app.activeDocument.activeLayer=${target};`;
  const plan = { kind, name, indices, steps: [] };
  if (kind === 'text') {
    const text = value.replace(/\r\n?/g, '\n');
    if (layer.text === undefined || !text.trim() || layer.text === text) throw Error('expected different nonempty text on a text layer');
    layer.text = text;
    plan.steps.push(`${target}.textItem.contents=${JSON.stringify(text.replaceAll('\n', '\r'))}`);
  } else if (kind === 'mask') {
    const disabled = value === 'disabled';
    if (!layer.mask || !['enabled', 'disabled'].includes(value) || layer.mask.disabled === disabled)
      throw Error('expected a change of raster mask state: enabled or disabled');
    layer.mask.disabled = disabled;
    plan.steps.push(`${select}var d=new ActionDescriptor(),r=new ActionReference();
      r.putEnumerated(charIDToTypeID("Lyr "),charIDToTypeID("Ordn"),charIDToTypeID("Trgt"));
      d.putReference(charIDToTypeID("null"),r);var opt=new ActionDescriptor();
      opt.putBoolean(stringIDToTypeID("userMaskEnabled"),${!disabled});
      d.putObject(charIDToTypeID("T   "),charIDToTypeID("Lyr "),opt);executeAction(charIDToTypeID("setd"),d,DialogModes.NO)`);
  } else if (kind === 'blur') {
    const active = layer.filters?.list.filter(f => f.type === 'gaussian blur');
    const radius = Number(value);
    if (!layer.filters?.enabled || active.length !== 1 || !active[0].enabled || !(radius >= 0.1 && radius <= 1000) ||
        active[0].filter.radius.value === radius) throw Error('expected one enabled Gaussian Blur and a different radius in 0.1..1000');
    plan.radius = radius;
    active[0].filter.radius.value = radius;
    plan.steps.push(select, 'filter-dialog');
  } else {
    const smart = layer.smartObject;
    if (!smart || entries(expected.layers).some(e => e.layer.smartObject?.source === smart.source && e.layer.smartObject.embeddedLayers))
      throw Error('expected a raster smart object for replacement');
    plan.source = smart.source;
    plan.before = instances(bytes, plan.source).layers;
    plan.replacement = await replacement(value, smart);
    plan.steps.push(select, 'executeAction(stringIDToTypeID("placedLayerEditContents"),new ActionDescriptor(),DialogModes.NO)',
      'replacement', 'var r=app.activeDocument;r.selection.selectAll();r.selection.copy();r.close(SaveOptions.DONOTSAVECHANGES)',
      'var c=app.activeDocument;c.paste();c.save()', 'app.activeDocument.close(SaveOptions.DONOTSAVECHANGES)');
  }
  return plan;
}

// Executed by playwright-cli in its own browser. Use the selected layer's actual filter row.
export async function editRadius(page, radius) {
  const frame = page.frames().find(f => f.url().startsWith('https://www.photopea.com/'));
  const selected = frame.locator('.lpbody .head.selected');
  await selected.waitFor({ state: 'visible', timeout: 5000 });
  const arrow = selected.locator('.arfx.closed');
  if (await arrow.count()) await arrow.click({ timeout: 5000 });
  const label = frame.locator('.head.selected + .lpineck .styleitem .label').filter({ hasText: /^(高斯模糊|Gaussian Blur)$/i });
  await label.dblclick({ timeout: 5000 });
  const box = frame.locator('.body .trangeinput input[type=text]:visible');
  await box.press('ControlOrMeta+a', { timeout: 5000 });
  await box.pressSequentially(String(radius));
  await frame.locator('.body button:visible').filter({ hasText: /^(确定|OK)$/i }).click({ timeout: 5000 });
  await box.waitFor({ state: 'hidden', timeout: 5000 });
}

export async function inspectEdit(report, plan, saved, reopened, originalPng, editedPng, finalPng) {
  const errors = [...saved.errors, ...differences(saved.document, report.document).map(e => `reopen: ${e}`)];
  const edit = report.edit = { kind: plan.kind, layer: plan.name, indices: plan.indices, errors,
    change: await pixelDiff(originalPng, editedPng), reopen: await pixelDiff(editedPng, finalPng) };
  if (!edit.change.changed) errors.push('edit produced no visible change');
  if (edit.reopen.changed) errors.push('edited image changed on reopen');
  if (plan.kind === 'smart') {
    const { linked, layers } = instances(reopened, plan.source);
    const child = linked?.length && Buffer.from(linked.subarray(0,4)).toString() === '8BPS' && readPsd(linked, readOptions);
    const pasted = child?.children?.at(-1);
    if (!pasted?.rawData || pasted.hidden || pasted.left !== 0 || pasted.top !== 0 ||
        pasted.right !== child.width || pasted.bottom !== child.height || bitmap(pasted).pixels !== plan.replacement.hash)
      errors.push('replacement pixels missing from embedded document');
    edit.instances = plan.before.map((item, i) => ({ name: item.name, changed: !!layers[i]?.pixels && item.pixels !== layers[i].pixels }));
    if (layers.length !== plan.before.length || edit.instances.some(l => !l.changed)) errors.push('not all linked instances updated');
  }
  report.editabilityStatus = !errors.length && report.structurePass ? 'pass' : 'fail';
}
