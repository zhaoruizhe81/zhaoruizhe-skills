import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import vm from 'node:vm';
import { compose } from '../lib/assemble.js';
import { jsx, verify } from '../scripts/verify-photoshop.mjs';
import { readPsd } from 'ag-psd';
import { verifyFilterMasks } from '../lib/gate.js';
import { structure, differences } from '../scripts/photopea-structure.mjs';

test('shared nested PSD has independent pre-filter caches, verified byte for byte', async t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-instance-'));
  t.after(() => fs.rmSync(dir,{recursive:true,force:true}));
  const manifest = path.join(dir,'a.json'), out = path.join(dir,'a.psd');
  fs.writeFileSync(manifest,JSON.stringify({width:12,height:12,layers:[{type:'fill',fill:'#1288ee',name:'ink'}]}));
  await compose(manifest,path.join(dir,'child.psd'));
  const shared = { smartObject:true, instance:'shared', src:'child.psd' };
  const layers = [{...shared,name:'one',filters:[{type:'sharpen'}]},
    {...shared,name:'two',left:12,filters:[{type:'gaussianBlur',radius:3}]}];
  fs.writeFileSync(manifest,JSON.stringify({width:24,height:12,layers}));
  await compose(manifest,out);
  const bytes = fs.readFileSync(out), doc = readPsd(bytes), masks = doc.filterEffectsMasks;
  assert.equal(masks.length,2);
  assert.notEqual(masks[0].id,masks[1].id);
  assert.deepEqual(masks.map(m=>m.id),doc.children.map(l=>l.placedLayer.placed));
  const changed = structuredClone(masks);
  changed[1].channels[0].data[0] ^= 1;
  assert.throws(()=>verifyFilterMasks(masks,changed), /cache bytes differ/);
  const expected = structure(bytes), actual = structuredClone(expected);
  assert.equal(expected.layers[0].smartObject.embeddedLayers[0].name,'ink');
  delete actual.layers[0].smartObject.embeddedLayers;
  assert.equal(differences(expected,actual).length,1);
});

test('Photoshop bridge with simulated host restores dialogs, closes only the copy, checks re-save before publishing', async t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-host-'));
  t.after(() => fs.rmSync(dir, {recursive:true,force:true}));
  const manifest = path.join(dir,'test.json'), input = path.join(dir,'test.psd'), out = path.join(dir,'out.png');
  const build = async name => {
    fs.writeFileSync(manifest, JSON.stringify({width:8,height:8,layers:[{name,type:'fill',fill:'#0088ff'}]}));
    await compose(manifest,input);
    return fs.readFileSync(input);
  };
  const wrong = await build('changed'), original = await build('original');
  const png = fs.readFileSync(path.join(dir,'test.preview.png'));
  const simulate = (resaved, fail) => tmp => {
    const prev = {}, app = {documents:[prev],activeDocument:prev,displayDialogs:1};
    let closed = false;
    app.open = file => {
      assert.notEqual(file.fsName,input);
      assert.deepEqual(fs.readFileSync(file.fsName),original);
      return app.activeDocument = { fullName:file, close(){closed=true;}, saveAs(target, opts, copy){
        assert.equal(copy,true);
        if(fail) throw Error('host error');
        fs.writeFileSync(target.fsName,target.fsName.endsWith('.png') ? png : resaved);
      }};
    };
    try {
      vm.runInNewContext(jsx(tmp), {app, File:function(p){this.fsName=p;}, PhotoshopSaveOptions:function(){},
        PNGSaveOptions:function(){}, Extension:{}, SaveOptions:{}, DialogModes:{NO:0}});
    } finally { assert.ok(closed); assert.equal(app.activeDocument,prev); assert.equal(app.displayDialogs,1); }
  };
  fs.writeFileSync(out,'old');
  await assert.rejects(verify(input,{out},simulate(original,true)),/host error/);
  assert.equal((await verify(input,{out},simulate(wrong))).pass,false);
  assert.equal(fs.readFileSync(out,'utf8'),'old');
  const result = await verify(input,{out},simulate(original));
  assert.equal(result.pass,true);
  assert.equal(result.pixelDiff.changed,0);
  assert.deepEqual(fs.readFileSync(input),original);
  assert.deepEqual(fs.readFileSync(out),png);
});

test('adjustment integration preserves semi-transparent backdrop and respects layer opacity', async t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'psq-alpha-'));
  t.after(() => fs.rmSync(dir,{recursive:true,force:true}));
  const manifest = path.join(dir,'a.json'), out = path.join(dir,'a.psd');
  const layers = [{name:'black',type:'fill',fill:'#000000',opacity:0.5},
    {name:'invert',type:'adjustment',adjustment:{type:'levels',output:[255,0]},opacity:0.5}];
  fs.writeFileSync(manifest,JSON.stringify({width:10,height:10,layers}));
  await compose(manifest,out);
  const doc = readPsd(fs.readFileSync(out));
  assert.equal(doc.children[1].adjustment.type,'levels');
  const pixel = doc.canvas.getContext('2d').getImageData(0,0,1,1).data;
  assert.ok(pixel.every(x=>Math.abs(x-128)<=2),String(pixel));
});
