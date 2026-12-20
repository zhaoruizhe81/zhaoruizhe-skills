"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFile } = require("node:child_process");
const { promisify } = require("node:util");
const JSZip = require("jszip");
const { PNG } = require("pngjs");
const execFileAsync = promisify(execFile);

const ROOT = path.resolve(__dirname, "..");
const SCRIPTS = path.join(ROOT, "scripts");
const CONVERT = path.join(SCRIPTS, "convert.cjs");
const EXTRACT = path.join(SCRIPTS, "extract.cjs");
const BUILD = path.join(SCRIPTS, "build-sketch.cjs");
const FIXTURES = path.join(__dirname, "fixtures");
const W = 420;
const H = 420;
const RUN_TIMEOUT = 90_000;
const CASE_TIMEOUT = 120_000;

const WHITE = [255, 255, 255];
const BLUE = [30, 100, 200];
const PANEL = [255, 253, 245];
const IMAGE_PINK = [233, 30, 99];
const TAIL_BG = [227, 242, 253];
const LEGACY_PANEL = [240, 244, 248];
const TASK_A_BG = [252, 228, 236];
const TASK_B_BG = [232, 245, 233];

function scratch(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "h2s-cli-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function childEnv(extra = {}) {
  const env = { ...process.env, ...extra };
  // 旧实现默认在 cwd 建共享素材目录；测试必须证明新流程不依赖它。
  delete env.STORAGE_DIR;
  return env;
}

async function runNode(script, args, { cwd, timeout = RUN_TIMEOUT, env = {} } = {}) {
  assert.ok(path.isAbsolute(script), `测试脚本必须用绝对路径: ${script}`);
  try {
    const { stdout, stderr } = await execFileAsync(process.execPath, [script, ...args], {
      cwd,
      env: childEnv(env),
      timeout,
      maxBuffer: 8 * 1024 * 1024,
      encoding: "utf8",
    });
    return { code: 0, signal: null, stdout, stderr, timedOut: false };
  } catch (error) {
    const timedOut = Boolean(error.killed && error.signal);
    return {
      code: typeof error.code === "number" ? error.code : null,
      signal: error.signal ?? null,
      stdout: error.stdout ?? "",
      stderr: error.stderr ?? "",
      timedOut,
    };
  }
}

function assertOk(result, label) {
  assert.equal(
    result.code,
    0,
    `${label} 失败 (code=${result.code}, signal=${result.signal}, timedOut=${result.timedOut})\n` +
      `stdout:\n${result.stdout}\nstderr:\n${result.stderr}`
  );
}

function assertFailed(result, label) {
  assert.ok(
    typeof result.code === "number" && result.code !== 0,
    `${label} 应非零退出，实际 code=${result.code}, signal=${result.signal}, timedOut=${result.timedOut}\n` +
      `stdout:\n${result.stdout}\nstderr:\n${result.stderr}`
  );
}

function decodeUtf8(buf, label) {
  const text = new TextDecoder("utf-8", { fatal: true }).decode(buf);
  assert.ok(!text.includes("\uFFFD"), `${label} 含 U+FFFD 替换字符`);
  return text;
}

function readStrictJson(file) {
  return JSON.parse(decodeUtf8(fs.readFileSync(file), file));
}

async function loadSketch(file) {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const decoder = new TextDecoder("utf-8", { fatal: true });

  async function jsonAt(name) {
    const entry = zip.file(name);
    assert.ok(entry, `归档缺少 ${name}`);
    const text = decoder.decode(await entry.async("nodebuffer"));
    assert.ok(!text.includes("\uFFFD"), `${name} 含 U+FFFD 替换字符`);
    return JSON.parse(text);
  }

  const document = await jsonAt("document.json");
  const meta = await jsonAt("meta.json");
  const user = await jsonAt("user.json");
  assert.equal(document._class, "document");
  assert.ok(meta && typeof meta === "object");
  assert.ok(Number.isFinite(meta.version), "meta.version 缺失");
  assert.ok(meta.pagesAndArtboards && typeof meta.pagesAndArtboards === "object");
  assert.ok(user && typeof user === "object");
  assert.ok(Array.isArray(document.pages) && document.pages.length > 0, "document.pages 为空");

  const documentPageIds = document.pages
    .map(ref => String(ref._ref || "").replace(/^pages\//, "").replace(/\.json$/, ""))
    .sort();
  const metaPageIds = Object.keys(meta.pagesAndArtboards || {}).sort();
  assert.deepEqual(documentPageIds, metaPageIds, "document 与 meta 的页面列表不一致");

  const pages = new Map();
  for (const ref of document.pages) {
    const name = ref._ref.endsWith(".json") ? ref._ref : `${ref._ref}.json`;
    const page = await jsonAt(name);
    assert.equal(page._class, "page");
    assert.equal(page.do_objectID, path.basename(name, ".json"));
    pages.set(page.do_objectID, page);

    const registry = meta.pagesAndArtboards[page.do_objectID];
    assert.ok(registry, `meta 缺少页面 ${page.do_objectID}`);
    assert.equal(registry.name, page.name);
    const artboards = page.layers.filter(layer => layer._class === "artboard");
    assert.deepEqual(
      Object.keys(registry.artboards || {}).sort(),
      artboards.map(artboard => artboard.do_objectID).sort(),
      "meta.pagesAndArtboards 的画板与页面图层不一致"
    );
    for (const artboard of artboards) {
      assert.equal(registry.artboards[artboard.do_objectID].name, artboard.name);
    }
  }
  return { zip, document, meta, user, pages, pageList: [...pages.values()] };
}

function singlePageArtboards(sketch) {
  assert.equal(sketch.pageList.length, 1, "convert 应把多个页面放进同一个 Sketch page");
  return sketch.pageList[0].layers.filter(layer => layer._class === "artboard");
}

function textLayers(artboard) {
  return artboard.layers.filter(layer => layer._class === "text");
}

function layerText(layer) {
  return String(layer?.attributedString?.string ?? "");
}

function findText(artboard, needle) {
  const layer = textLayers(artboard).find(item => layerText(item).includes(needle));
  assert.ok(
    layer,
    `画板 ${artboard.name} 缺少文字 ${JSON.stringify(needle)}，实际: ${JSON.stringify(textLayers(artboard).map(layerText))}`
  );
  return layer;
}

function bitmapLayers(artboard) {
  return artboard.layers.filter(layer => layer._class === "bitmap");
}

function textAlpha(layer) {
  let alpha = 1;
  const colors = [
    layer?.style?.textStyle?.encodedAttributes?.MSAttributedStringColorAttribute,
    layer?.attributedString?.attributes?.[0]?.attributes?.MSAttributedStringColorAttribute,
  ];
  for (const color of colors) {
    if (color && Number.isFinite(color.alpha)) alpha = Math.min(alpha, color.alpha);
  }
  const opacity = layer?.style?.contextSettings?.opacity;
  if (Number.isFinite(opacity)) alpha = Math.min(alpha, opacity);
  return alpha;
}

function assertFlatArtboard(artboard) {
  assert.ok(Array.isArray(artboard.layers), `画板 ${artboard.name} 缺少 layers`);
  for (const layer of artboard.layers) {
    assert.ok(
      ["text", "bitmap"].includes(layer._class),
      `画板 ${artboard.name} 只能有直属 text/bitmap，发现 ${layer._class}`
    );
  }
}

function assertArtboardMeta(artboard, { x, y } = {}) {
  assert.equal(artboard.frame.width, W);
  assert.equal(artboard.frame.height, H);
  if (x != null) assert.equal(artboard.frame.x, x);
  if (y != null) assert.equal(artboard.frame.y, y);
  assert.equal(artboard.hasBackgroundColor, true, `${artboard.name} 缺画板底色标记`);
  assert.equal(artboard.backgroundColor?._class, "color");
  for (const key of ["red", "green", "blue", "alpha"]) {
    const value = artboard.backgroundColor[key];
    assert.ok(Number.isFinite(value) && value >= 0 && value <= 1, `${artboard.name} 底色 ${key}=${value}`);
  }
  assertFlatArtboard(artboard);
}

async function embeddedPngs(sketch, artboard) {
  const bitmaps = bitmapLayers(artboard);
  assert.equal(bitmaps.length, 1, `画板 ${artboard.name} 应有且仅有一张背景位图`);
  const layer = bitmaps[0];
  assert.deepEqual(
    [layer.frame.x, layer.frame.y, layer.frame.width, layer.frame.height],
    [0, 0, W, H],
    `画板 ${artboard.name} 背景位图 frame 应铺满画板`
  );
  const ref = layer.image?._ref;
  assert.match(String(ref), /^images\/[A-Za-z0-9._-]+\.png$/, `位图引用格式异常: ${ref}`);
  const entry = sketch.zip.file(ref);
  assert.ok(entry, `位图引用在归档中不存在: ${ref}`);
  const buf = await entry.async("nodebuffer");
  const png = PNG.sync.read(buf, { checkCRC: true });
  assert.equal(png.width, W, `${artboard.name} 背景 PNG 宽度`);
  assert.equal(png.height, H, `${artboard.name} 背景 PNG 高度`);
  return { ref, png };
}

function assertPixel(png, x, y, expected, tolerance, label) {
  const i = (y * png.width + x) * 4;
  const actual = [png.data[i], png.data[i + 1], png.data[i + 2], png.data[i + 3]];
  for (let c = 0; c < 3; c++) {
    assert.ok(
      Math.abs(actual[c] - expected[c]) <= tolerance,
      `${label}: 像素(${x},${y}) 期望 ${expected.join(",")} 实际 ${actual.slice(0, 3).join(",")}`
    );
  }
  assert.ok(actual[3] >= 255 - tolerance, `${label}: 像素(${x},${y}) alpha=${actual[3]} 应不透明`);
}

function assertRectColor(png, x0, y0, x1, y1, expected, tolerance, label) {
  assert.ok(x0 >= 0 && y0 >= 0 && x1 <= png.width && y1 <= png.height && x0 < x1 && y0 < y1,
    `${label}: 扫描区 [${x0},${y0})-[${x1},${y1}) 超出 ${png.width}x${png.height}`);
  for (let y = y0; y < y1; y++) {
    for (let x = x0; x < x1; x++) {
      const i = (y * png.width + x) * 4;
      const actual = [png.data[i], png.data[i + 1], png.data[i + 2]];
      if (actual.some((value, c) => Math.abs(value - expected[c]) > tolerance)) {
        assert.fail(
          `${label}: 像素(${x},${y}) 仍为 ${actual.join(",")}，期望背景 ${expected.join(",")}`
        );
      }
    }
  }
}

test("convert 目录：单 page 多画板、UTF-8、JSONEND、图片引用、元数据、原点、隐藏/半透明、边框与异步就绪", { timeout: CASE_TIMEOUT }, async t => {
  const tmp = scratch(t);
  const site = path.join(tmp, "site");
  fs.cpSync(path.join(FIXTURES, "core"), site, { recursive: true });
  const out = path.join(tmp, "out", "core.sketch");

  const result = await runNode(
    CONVERT,
    [site, "-o", out, "--width", String(W), "--height", String(H), "--wait-for", "#ready"],
    { cwd: tmp }
  );
  assertOk(result, "convert core 目录");

  const sketch = await loadSketch(out);
  const artboards = singlePageArtboards(sketch);
  assert.equal(artboards.length, 2, "两个 HTML 应生成两个画板");
  assert.match(artboards[0].name, /01-main/, "画板应按文件名排序，01-main 在前");
  assert.match(artboards[1].name, /02-tail/, "02-tail 应在后");
  assertArtboardMeta(artboards[0], { x: 0, y: 0 });
  assert.equal(artboards[1].frame.y, 0);
  assert.equal(artboards[1].frame.width, W);
  assert.equal(artboards[1].frame.height, H);
  assert.ok(artboards[1].frame.x >= W, "第二个画板不应与第一个重叠");
  assertArtboardMeta(artboards[1]);

  const [main, tail] = artboards;
  const mainCopy = textLayers(main).map(layerText).join("\n");
  assert.ok(textLayers(main).some(layer => /[\u4e00-\u9fff]/.test(layer.name || "")), "归档应保留中文图层名");
  for (const expected of [
    "你好，设计稿",
    "JSONEND 之后仍保留 & <标签>",
    "边框保留",
    "半透明文字",
    "异步就绪内容",
  ]) {
    assert.ok(mainCopy.includes(expected), `主画板缺少文字 ${JSON.stringify(expected)}，实际层: ${JSON.stringify(mainCopy)}`);
  }
  for (const hidden of ["隐藏可见性文字", "隐藏显示文字", "零透明度文字"]) {
    assert.ok(!mainCopy.includes(hidden), `隐藏文字不应生成图层: ${hidden}`);
  }

  const heading = findText(main, "你好，设计稿");
  assert.ok(Math.abs(heading.frame.x - 24) <= 2, `标题应保留非零 x=24，实际 ${heading.frame.x}`);
  assert.ok(heading.frame.y >= 17 && heading.frame.y <= 28, `标题应保留非零 y≈20，实际 ${heading.frame.y}`);
  const translucent = findText(main, "半透明文字");
  const alpha = textAlpha(translucent);
  assert.ok(alpha > 0.2 && alpha < 0.9, `半透明文字应保留约 0.45 alpha，实际 ${alpha}`);

  const tailCopy = textLayers(tail).map(layerText).join("\n");
  assert.ok(tailCopy.includes("尾页画板文字"));
  assert.ok(!tailCopy.includes("你好，设计稿"), "第二个画板不应混入第一页文字");
  const tailText = findText(tail, "尾页画板文字");
  assert.ok(Math.abs(tailText.frame.x - 32) <= 2, `尾页文字 x 应约 32，实际 ${tailText.frame.x}`);
  assert.ok(tailText.frame.y >= 33 && tailText.frame.y <= 44, `尾页文字 y 应约 36，实际 ${tailText.frame.y}`);

  const mainImage = await embeddedPngs(sketch, main);
  const tailImage = await embeddedPngs(sketch, tail);
  assert.notEqual(mainImage.ref, tailImage.ref, "两页背景应各自引用独立图片");
  const imageNames = Object.keys(sketch.zip.files).filter(
    name => name.startsWith("images/") && !sketch.zip.files[name].dir
  );
  assert.deepEqual(imageNames.sort(), [mainImage.ref, tailImage.ref].sort(), "归档中应只有两张背景图");

  const mainPng = mainImage.png;
  assertPixel(mainPng, 2, 2, WHITE, 4, "主画板白底");
  assertPixel(mainPng, 36, 100, IMAGE_PINK, 6, "页面内 SVG 图片应渲染进背景");
  assertPixel(mainPng, 300, 23, BLUE, 6, "currentColor 上边框应保留");
  assertPixel(mainPng, 223, 60, BLUE, 6, "currentColor 左边框应保留");
  assertPixel(mainPng, 300, 101, BLUE, 6, "currentColor 下边框应保留");
  assertPixel(mainPng, 393, 60, BLUE, 6, "currentColor 右边框应保留");
  assertRectColor(mainPng, 228, 28, 388, 96, PANEL, 4, "边框内文字应去除干净");
  assertRectColor(mainPng, 24, 132, 220, 164, WHITE, 4, "半透明文字区域应无残影");
  assertRectColor(mainPng, 24, 236, 200, 264, WHITE, 4, "异步文字区域应无残影");

  const tailPng = tailImage.png;
  assertPixel(tailPng, 2, 2, TAIL_BG, 4, "尾页应保留页面底色");
  assertRectColor(tailPng, 32, 36, 176, 68, TAIL_BG, 4, "尾页文字区域应无残影");
});

test("旧版 extract/build：非零页面原点、相对清单路径、去字背景与缺失资产", { timeout: CASE_TIMEOUT }, async t => {
  const tmp = scratch(t);
  const site = path.join(tmp, "site");
  fs.cpSync(path.join(FIXTURES, "legacy"), site, { recursive: true });
  const assets = path.join(tmp, "assets");
  const textPath = path.join(assets, "text.json");
  const bgPath = path.join(assets, "bg.png");
  fs.mkdirSync(assets, { recursive: true });

  const textRun = await runNode(
    EXTRACT,
    ["text", "--root", site, "--page", "origin.html", "--out", textPath, "--w", String(W), "--h", String(H)],
    { cwd: tmp }
  );
  assertOk(textRun, "extract text");
  const extracted = readStrictJson(textPath);
  assert.ok(Array.isArray(extracted.texts), "extract text 应写出 { texts: [...] }");
  const line = extracted.texts.find(item => item.t === "旧版原点与相对路径");
  assert.ok(line, `未提取到旧版中文文字: ${JSON.stringify(extracted.texts.map(item => item.t))}`);
  assert.ok(Math.abs(line.x - 60) <= 3, `非零原点下文字应取视口 x≈60，实际 ${line.x}`);
  assert.ok(line.y >= 45 && line.y <= 58, `非零原点下文字应取视口 y≈48，实际 ${line.y}`);

  const shotRun = await runNode(
    EXTRACT,
    ["shot", "--root", site, "--page", "origin.html", "--out", bgPath, "--w", String(W), "--h", String(H)],
    { cwd: tmp }
  );
  assertOk(shotRun, "extract shot");
  const shot = PNG.sync.read(fs.readFileSync(bgPath), { checkCRC: true });
  assert.equal(shot.width, W);
  assert.equal(shot.height, H);
  assertPixel(shot, 10, 10, WHITE, 4, "旧版画布外白底");
  assertPixel(shot, 40, 32, LEGACY_PANEL, 4, "旧版 frame 背景");
  assertRectColor(shot, 60, 48, 270, 80, LEGACY_PANEL, 4, "旧版 shot 应去除文字");

  const manifests = path.join(tmp, "manifests");
  const elsewhere = path.join(tmp, "elsewhere");
  fs.mkdirSync(manifests, { recursive: true });
  fs.mkdirSync(elsewhere, { recursive: true });
  const manifestPath = path.join(manifests, "manifest.json");
  fs.writeFileSync(
    manifestPath,
    JSON.stringify({
      canvas: { w: W, h: H, bg: "#ffffff" },
      gap: 160,
      pages: [{ name: "旧版相对路径", text: "../assets/text.json", bg: "../assets/bg.png" }],
    })
  );
  const out = path.join(tmp, "out", "legacy.sketch");
  const buildRun = await runNode(BUILD, [manifestPath, out], { cwd: elsewhere });
  assertOk(buildRun, "build-sketch 相对清单路径");

  const sketch = await loadSketch(out);
  const artboards = singlePageArtboards(sketch);
  assert.equal(artboards.length, 1);
  assert.equal(artboards[0].name, "旧版相对路径");
  assertArtboardMeta(artboards[0], { x: 0, y: 0 });
  assert.ok(textLayers(artboards[0]).some(layer => layerText(layer) === "旧版原点与相对路径"));
  const image = await embeddedPngs(sketch, artboards[0]);
  assertPixel(image.png, 40, 32, LEGACY_PANEL, 4, "构建后的旧版背景");
  assertRectColor(image.png, 60, 48, 270, 80, LEGACY_PANEL, 4, "构建后的去字背景");
});

test("并发 convert 共用 cwd：无 STORAGE_DIR 误删或图片/文字混入", { timeout: CASE_TIMEOUT }, async t => {
  const shared = scratch(t);
  const inputs = path.join(shared, "inputs");
  const outputs = path.join(shared, "outputs");
  fs.mkdirSync(inputs, { recursive: true });
  fs.mkdirSync(outputs, { recursive: true });
  fs.copyFileSync(path.join(FIXTURES, "concurrent", "task-a.html"), path.join(inputs, "task-a.html"));
  fs.copyFileSync(path.join(FIXTURES, "concurrent", "task-b.html"), path.join(inputs, "task-b.html"));
  const sentinel = path.join(shared, "keep.txt");
  fs.writeFileSync(sentinel, "do-not-delete");
  const storageImages = path.join(shared, ".sketch-constructor", "images");
  fs.mkdirSync(storageImages, { recursive: true });
  const storageSentinel = path.join(storageImages, "keep.txt");
  fs.writeFileSync(storageSentinel, "keep-storage-sentinel");

  const runA = path.join(outputs, "task-a.sketch");
  const runB = path.join(outputs, "task-b.sketch");
  const common = ["--width", String(W), "--height", String(H), "--wait-for", "#ready"];
  const [aResult, bResult] = await Promise.all([
    runNode(CONVERT, [path.join(inputs, "task-a.html"), "-o", runA, ...common], { cwd: shared }),
    runNode(CONVERT, [path.join(inputs, "task-b.html"), "-o", runB, ...common], { cwd: shared }),
  ]);
  assertOk(aResult, "并发任务甲");
  assertOk(bResult, "并发任务乙");

  for (const [label, file, ownText, otherText, bg] of [
    ["并发任务甲", runA, "并发任务甲", "并发任务乙", TASK_A_BG],
    ["并发任务乙", runB, "并发任务乙", "并发任务甲", TASK_B_BG],
  ]) {
    const sketch = await loadSketch(file);
    const artboards = singlePageArtboards(sketch);
    assert.equal(artboards.length, 1, `${label} 应生成一个画板`);
    const text = textLayers(artboards[0]).map(layerText).join("\n");
    assert.ok(text.includes(ownText), `${label} 输出混入或丢失文字: ${text}`);
    assert.ok(!text.includes(otherText), `${label} 输出混入另一任务文字: ${text}`);
    const image = await embeddedPngs(sketch, artboards[0]);
    assertPixel(image.png, 2, 2, bg, 4, `${label} 背景色混入`);
    assertRectColor(image.png, 30, 40, 170, 72, bg, 4, `${label} 去字背景残留`);
  }

  assert.equal(fs.readFileSync(sentinel, "utf8"), "do-not-delete", "共享 cwd 文件被误删或改写");
  assert.equal(
    fs.readFileSync(storageSentinel, "utf8"),
    "keep-storage-sentinel",
    "旧 STORAGE_DIR 内的哨兵文件被误删或改写"
  );
});

test("无效页面、缺背景、非法 UTF-8 清单：非零退出并保留原输出", { timeout: CASE_TIMEOUT }, async t => {
  const tmp = scratch(t);
  const guarded = path.join(tmp, "keep.sketch");
  const original = Buffer.from("ORIGINAL-OUTPUT-不可覆盖\n");
  fs.writeFileSync(guarded, original);

  const missing = await runNode(
    CONVERT,
    [path.join(tmp, "missing.html"), "-o", guarded, "--width", String(W), "--height", String(H)],
    { cwd: tmp, timeout: 30_000 }
  );
  assertFailed(missing, "convert 不存在的页面");
  assert.deepEqual(fs.readFileSync(guarded), original, "无效页面失败后原输出被改写");

  const emptyDir = path.join(tmp, "empty");
  fs.mkdirSync(emptyDir);
  const empty = await runNode(
    CONVERT,
    [emptyDir, "-o", guarded, "--width", String(W), "--height", String(H)],
    { cwd: tmp, timeout: 30_000 }
  );
  assertFailed(empty, "convert 空目录");
  assert.deepEqual(fs.readFileSync(guarded), original, "空目录失败后原输出被改写");

  const buildDir = path.join(tmp, "missing-bg");
  fs.cpSync(path.join(FIXTURES, "missing-bg"), buildDir, { recursive: true });
  const elsewhere = path.join(tmp, "elsewhere");
  fs.mkdirSync(elsewhere);
  const missingBgOut = path.join(buildDir, "existing.sketch");
  fs.writeFileSync(missingBgOut, original);
  const noBg = await runNode(BUILD, [path.join(buildDir, "manifest.json"), missingBgOut], {
    cwd: elsewhere,
    timeout: 30_000,
  });
  assertFailed(noBg, "build-sketch 缺背景");
  assert.deepEqual(fs.readFileSync(missingBgOut), original, "缺背景失败后原输出被改写");

  const invalidManifest = path.join(buildDir, "invalid-utf8.json");
  fs.writeFileSync(
    invalidManifest,
    Buffer.concat([
      Buffer.from('{"canvas":{"w":420,"h":420,"bg":"#ffffff"},"pages":[{"name":"坏'),
      Buffer.from([0xff]),
      Buffer.from('字节","text":"text.json"}]}'),
    ])
  );
  const invalidOut = path.join(buildDir, "invalid-utf8.sketch");
  fs.writeFileSync(invalidOut, original);
  const badUtf8 = await runNode(BUILD, [invalidManifest, invalidOut], {
    cwd: elsewhere,
    timeout: 30_000,
  });
  assertFailed(badUtf8, "build-sketch 非法 UTF-8 清单");
  assert.deepEqual(fs.readFileSync(invalidOut), original, "非法 UTF-8 失败后原输出被改写");
});
