const { before, after, test } = require('node:test');
const assert = require('node:assert/strict');
const { PNG } = require('pngjs');
const { launch } = require('../scripts/browser.cjs');
const measure = require('../scripts/measure.cjs');

let browser;
before(async () => { browser = await launch({}); });
after(async () => { await browser?.close(); });

async function fixture(t, html, deviceScaleFactor = 1) {
  const page = await browser.newPage({ viewport: { width: 480, height: 360 }, deviceScaleFactor });
  t.after(() => page.close());
  await page.setContent(`<!doctype html><style>body { margin:0; font:16px/24px sans-serif }</style>${html}`);
  return page;
}

test('root selects a subtree without shifting viewport coordinates or dropping ancestor opacity', async t => {
  const page = await fixture(t, `<aside>outside</aside>
    <div style="opacity:.5; position:absolute; left:73px; top:120px; height:800px">
      <div class="frame" style="padding:13px; transform:translateX(4px)">
        <i class="label" style="opacity:.4;color:rgba(4,8,16,.3)">inside</i>
      </div>
    </div>`, 2);
  assert.deepEqual((await page.evaluate(measure)).texts.map(o => o.t), ['outside', 'inside']);
  await assert.rejects(page.evaluate(measure, { rootSel: '#missing' }), /#missing/);
  const expected = await page.evaluate(() => {
    scrollTo(0, 45);
    const range = document.createRange();
    range.selectNodeContents(document.querySelector('i').firstChild);
    const { x, y, width, height } = range.getBoundingClientRect();
    return [x, y, width, height];
  });
  const { texts, scrollX, scrollY } = await page.evaluate(measure, { rootSel: '.frame' });
  assert.deepEqual([scrollX, scrollY, texts[0].direction], [0, 45, 'ltr']);
  assert.equal(texts.length, 1);
  const [o] = texts;
  assert.deepEqual([o.x, o.y, o.w, o.h], expected);
  assert.deepEqual([o.t, o.cls, o.opacity, o.italic, o.color], ['inside', 'label', .2, true, 'rgba(4, 8, 16, 0.3)']);
});

test('decorations propagate through inline runs and opacity filters compose through ancestors', async t => {
  const page = await fixture(t, `<div style="opacity:.8;filter:opacity(50%) opacity(.5)">
    <a href="#"><span>link</span><s><em>both</em></s><span style="display:inline-block">atomic</span></a>
    <div style="text-decoration:line-through;filter:opacity(25%)"><b dir="rtl">strike</b></div>
    <div style="filter:opacity(30%) opacity(0%)">zero</div></div>`);
  const { texts, warnings } = await page.evaluate(measure, { hide: true });
  assert.deepEqual(warnings, []);
  assert.deepEqual(texts.map(o => [o.t, o.underline, o.strikethrough, o.opacity]), [
    ['link', true, false, .2], ['both', true, true, .2], ['atomic', false, false, .2],
    ['strike', false, true, .05],
  ]);
  assert.equal(texts.at(-1).direction, 'rtl');
  assert.ok(PNG.sync.read(await page.screenshot()).data.every(byte => byte === 255));
});

test('unsupported paint and icon fonts keep their pixels and report distinct reasons', async t => {
  const page = await fixture(t, `<style>div { height:24px; width:220px; margin-left:12px }</style>
    <div style="transform:translate3d(5px,0,2px);translate:3px;scale:1;rotate:0deg">editable</div>
    <div style="clip-path:inset(0 10% 0 0)"><span>clipped</span></div>
    <div style="position:relative;clip:rect(0px,90px,20px,0px)">legacy</div>
    <div style="position:absolute;clip:rect(0,0,0,0)">fully clipped</div>
    <div style="transform:rotate(2deg)"><b>matrix</b><i>rotation</i></div>
    <div style="rotate:3deg">individual rotation</div><div style="scale:.8">scaled</div>
    <div style="mix-blend-mode:multiply"><span>blend</span></div>
    <div style="filter:opacity(.8) blur(1px)">blur</div>
    <div style="font-family:'Material Icons'">search</div>
    <div style="font-family:'Material Symbols Outlined'">home</div>
    <div style="font-family:'Font Awesome 6 Free'">star</div>
    <div>\ue123 \u{f0123}</div>`);
  const shot = async () => PNG.sync.read(await page.screenshot()).data;
  const before = await shot();
  const measured = await page.evaluate(measure);
  const hidden = await page.evaluate(measure, { hide: true });
  assert.deepEqual(hidden, measured);
  assert.deepEqual(hidden.texts.map(o => o.t), ['editable']);
  assert.equal(hidden.warnings.length, new Set(hidden.warnings).size);
  for (const reason of [/^clip-path$/, /^clip$/, /^transform/, /^mix-blend-mode$/, /^filter/, /^icon font/, /PUA/]) {
    assert.ok(hidden.warnings.some(w => reason.test(w)), `missing warning ${reason}`);
  }
  const after = await shot();
  const boundary = 480 * 24 * 4;
  assert.ok(before.subarray(0, boundary).some(byte => byte !== 255));
  assert.ok(after.subarray(0, boundary).every(byte => byte === 255));
  assert.ok(after.subarray(boundary).equals(before.subarray(boundary)));
});

test('clamp resolves against the paragraph width and a failed conversion never invents an indent', async t => {
  const page = await fixture(t, `<p style="width:130px;text-indent:clamp(2px,10%,20px)">This is a long line that should span several lines and have an indent.</p>`);
  const { texts: [p] } = await page.evaluate(measure);
  assert.ok(p.lines > 1 && p.blockFrame);
  assert.equal(p.firstLineHeadIndent, 13);
  assert.equal(p.indentUnresolved, undefined);

  await page.evaluate(() => {
    CSSNumericValue.parse = () => { throw new TypeError('Unsupported numeric conversion'); };
  });
  const { texts: [unresolved], warnings } = await page.evaluate(measure);
  assert.equal(unresolved.indentUnresolved, true);
  assert.ok(!('firstLineHeadIndent' in unresolved));
  assert.equal(unresolved.w, 130);
  assert.deepEqual(warnings, []);
});

test('paint containment clips overflowing descendants, including content and strict shorthands', async t => {
  const page = await fixture(t, ['paint', 'content', 'strict'].map(contain =>
    `<div style="contain:${contain};height:24px;border:8px solid black;white-space:pre">${contain}\noverflow</div>`
  ).join(''));
  const { texts, warnings } = await page.evaluate(measure);
  assert.deepEqual(texts.map(o => o.t), ['paint', 'content', 'strict']);
  assert.deepEqual(warnings, []);
});

test('only a whole multiline block gets the content width and resolved first-line indent', async t => {
  const page = await fixture(t, `<style>
    section { box-sizing:border-box; margin-left:23px; width:160px; padding:0 12px 0 19px;
      border:solid black; border-width:0 4px 0 5px; text-indent:1.5em; transform:translateX(2px) }
    </style><section>alpha beta gamma delta</section>
    <section style="text-indent:calc(10% + 3px)">alpha beta gamma delta</section>
    <section>short</section><section><span>alpha beta gamma delta</span></section>
    <section style="height:48px;overflow:hidden">alpha beta gamma delta epsilon zeta eta theta</section>`);
  const { texts: [block, percent, single, nested, partial] } = await page.evaluate(measure);
  assert.ok(block.lines > 1 && percent.lines > 1 && nested.lines > 1 && partial.lines > 1);
  assert.deepEqual([block.x, block.w, block.blockFrame, block.firstLineHeadIndent], [49, 120, true, 24]);
  assert.equal(percent.firstLineHeadIndent, 15);
  for (const run of [single, nested, partial]) {
    assert.equal(run.blockFrame, undefined);
    assert.equal(run.firstLineHeadIndent, undefined);
  }
});

test('filters hidden ancestors, clipped text, script content and offscreen fragments', async t => {
  const page = await fixture(t, `<div hidden>hidden</div><div style="opacity:0"><b>zero</b></div>
    <div style="visibility:hidden">ghost<b style="visibility:visible">visible</b></div>
    <div style="content-visibility:hidden;height:24px">skipped</div>
    <span style="color:rgba(10,20,30,0)">clear</span><span style="-webkit-text-fill-color:transparent">fill</span>
    <div style="overflow:hidden;height:24px;white-space:pre">line one\nline two</div>
    <div style="position:absolute;top:400px">below</div><div style="position:fixed;right:110%">left</div>
    <div style="clip-path:inset(100%)">clipped</div><div style="filter:opacity(0)">filtered</div>
    <math><mi>x</mi></math>
    <div style="position:absolute;left:0;top:336px;white-space:pre">bottom\noffscreen</div>
    <script type="text/plain" style="display:block">script</script><style style="display:block">i { color:red }</style>`);
  const { texts } = await page.evaluate(measure);
  assert.deepEqual(texts.map(o => o.t), ['visible', 'line one', 'bottom']);
});

test('mixed inline nodes keep only rendered boundary spaces and vertical capitalization respects words', async t => {
  const page = await fixture(t, `<div>   Front <b> inside </b> after   </div>
    <div style="writing-mode:vertical-lr;text-transform:capitalize">foo bar</div>`);
  const { texts } = await page.evaluate(measure);
  assert.equal(texts.filter(o => !o.vertical).map(o => o.t).join(''), 'Front inside after');
  assert.equal(texts.filter(o => o.vertical).map(o => o.t).join(''), 'FooBar');
});

test('rendered case and whitespace preserve hard breaks and measure natural lines', async t => {
  const page = await fixture(t, `<div style="text-transform:uppercase">   a   ß\n c </div>
    <div style="text-transform:capitalize">hello world</div>
    <pre>  indented  \n\n\tend  </pre><div style="white-space:pre-line"> a   b \n c </div>
    <div style="width:3.2ch;word-break:break-all;font:20px/23px monospace">abcdefghi</div>
    <div>one&nbsp;&nbsp;two</div>`);
  const { texts } = await page.evaluate(measure);
  assert.deepEqual(texts.map(o => [o.t, o.lines]), [
    ['A SS C', 1], ['Hello World', 1], ['  indented  \n\n\tend  ', 3], ['a b\nc', 2],
    ['abcdefghi', 3], ['one\u00a0\u00a0two', 1],
  ]);
});

test('vertical graphemes and short CJK titles use actual Range positions', async t => {
  const page = await fixture(t, `<div style="padding:8px;font:32px/48px sans-serif;letter-spacing:5px">𠮷野</div>
    <div style="writing-mode:vertical-rl;font-size:24px">𠮷 👩‍💻á</div>`);
  const { texts: [title, ...column] } = await page.evaluate(measure);
  const second = await page.evaluate(() => {
    const node = document.querySelector('div').firstChild;
    const range = document.createRange();
    range.setStart(node, 2);
    range.setEnd(node, 3);
    const { x, y, width, height } = range.getBoundingClientRect();
    return { t: '野', x, y, w: width, h: height };
  });
  assert.deepEqual(title.glyphs.map(g => g.t), ['𠮷', '野']);
  assert.deepEqual(title.glyphs[1], second);
  assert.deepEqual(column.map(o => o.t), ['𠮷', '👩‍💻', 'á']);
  assert.ok(column.every(o => o.vertical && o.lines === 1 && o.w > 0 && o.h > 0));
  assert.ok(column[0].y < column[1].y && column[1].y < column[2].y);
});

test('hide removes glyphs, shadows and gradient masks while retaining unrelated pixels', async t => {
  const page = await fixture(t, `<style>
    main { color:rgb(15,80,160); font:24px/48px sans-serif }
    main div { height:48px }
    .label { border-left:6px solid currentColor; padding-left:74px }
    .label::before { content:'Icon'; position:absolute; left:12px }
    .shadow { text-shadow:3px 2px 2px red }
    .gradient { background:linear-gradient(transparent,rgba(10,20,30,.2),blue); background-clip:text; -webkit-text-fill-color:transparent }
    </style><main>
      <div class="label">Label</div><div class="shadow">Shadow</div>
      <div class="gradient"><span>Gradient</span></div>
      <input value="Typed"><textarea>Notes</textarea><select><option>Choice</option></select>
      <svg width="60" height="32"><circle cx="15" cy="16" r="12" fill="currentColor"/><text x="30" y="24">S</text></svg>
    </main><aside>Outside selection</aside>`);
  const shot = async () => PNG.sync.read(await page.screenshot()).data;
  const before = await shot();
  const options = { rootSel: 'main', hide: false };
  const { texts } = await page.evaluate(measure, options);
  assert.deepEqual(texts.map(o => o.t), ['Label', 'Shadow', 'Gradient']);
  assert.equal(texts[2].color, 'rgba(10, 20, 30, 0.2)');
  assert.deepEqual((await page.evaluate(measure, { ...options, hide: true })).texts, texts);
  const after = await shot();
  const removed = [0, 0, 0];
  let changedOutside = 0;
  let residual = 0;
  for (let y = 0; y < 360; y++) {
    for (let x = 0; x < 480; x++) {
      const i = (y * 480 + x) * 4;
      const changed = before.readUInt32BE(i) !== after.readUInt32BE(i);
      if (y >= 144 || (y < 48 && x < 80)) {
        if (changed) changedOutside++;
      } else {
        if (changed) removed[Math.floor(y / 48)]++;
        if (after.readUInt32BE(i) !== 0xffffffff) residual++;
      }
    }
  }
  assert.ok(removed.every(count => count > 0), `changed pixels per text row: ${removed}`);
  assert.equal(changedOutside, 0);
  assert.equal(residual, 0);
});
