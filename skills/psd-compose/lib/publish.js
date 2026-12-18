import {
  lstatSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs';
import path from 'node:path';

export function publish(out, inputs, buffer, preview, verify) {
  if (!/\.psd$/i.test(out)) throw Error('output must end in .psd');
  const previewPath = out.slice(0, -4) + '.preview.png';
  const dir = path.dirname(path.resolve(out));
  mkdirSync(dir, { recursive: true });
  const originals = inputs.map((file) => statSync(realpathSync(file)));
  const targets = [out, previewPath];
  const existing = targets.map((file) => {
    const info = lstatSync(file, { throwIfNoEntry: false });
    if (!info) return false;
    if (!info.isFile() || originals.some((s) => s.dev === info.dev && s.ino === info.ino))
      throw Error(`unsafe output or input collision: ${file}`);
    return true;
  });
  const stage = mkdtempSync(path.join(dir, '.psq-'));
  const tmp = (i) => path.join(stage, `new-${i}`);
  const old = (i) => path.join(stage, `old-${i}`);
  const undo = [];
  let cleanup = true;
  try {
    writeFileSync(tmp(0), buffer);
    writeFileSync(tmp(1), preview);
    const layers = verify(readFileSync(tmp(0)));
    for (const [i, file] of targets.entries()) {
      if (existing[i]) {
        renameSync(file, old(i));
        undo.push(() => renameSync(old(i), file));
      }
      renameSync(tmp(i), file);
      undo.push(() => rmSync(file));
    }
    return { layers, preview: previewPath };
  } catch (error) {
    try {
      for (const rollback of undo.reverse()) rollback();
    } catch {
      cleanup = false;
      throw Error(`restore failed, backups in ${stage}`, { cause: error });
    }
    throw error;
  } finally {
    if (cleanup) rmSync(stage, { recursive: true, force: true });
  }
}
