const test = require("node:test");
const assert = require("node:assert/strict");
const { Color, Text } = require("sketch-constructor");
const { textLayers, color } = require("../scripts/typography.cjs");

function serialized(item, cfg) {
  const layers = textLayers(item, cfg);
  for (const layer of layers) assert.ok(layer instanceof Text);
  const json = JSON.parse(JSON.stringify(layers));
  for (const layer of json) {
    const { string, attributes } = layer.attributedString;
    assert.equal(layer._class, "text");
    assert.deepEqual(layer.layers, []);
    assert.equal(attributes.length, 1);
    assert.equal(attributes[0].location, 0);
    assert.equal(attributes[0].length, string.length);
    assert.deepEqual(layer.style.textStyle.encodedAttributes, attributes[0].attributes);
  }
  return json;
}

test("modern CSS colors become sRGB with composited alpha, including zero", () => {
  for (const [css, opacity, expected] of [
    ["color(display-p3 1 0.3 0 / 50%)", 0.25, [255, 52, 0, 0.125]],
    ["oklch(70% 0.2 30)", 1, [255, 97, 77, 1]],
    ["rgb(10 20 30 / 25%)", 0, [10, 20, 30, 0]],
    ["#04070a", undefined, [4, 7, 10, 1]],
    ["transparent", undefined, [0, 0, 0, 0]],
    [" RED ", 0.003, [255, 0, 0, 0.003]],
  ]) {
    const result = color(css, opacity);
    assert.match(result, /^rgba?\(/);
    const { red, green, blue, alpha } = new Color(result);
    assert.deepEqual([red * 255, green * 255, blue * 255, alpha], expected, css);
  }
});

test("bad colors and out-of-range opacities yield actionable errors", () => {
  for (const css of ["not-a-color", "bad", "rgb(1 2 3", "#xyz", "", null]) {
    assert.throws(() => color(css), /Invalid CSS color/);
  }
  assert.throws(() => textLayers({ t: "x", color: "var(--brand)" }), /var\(--brand\)/);
  assert.throws(() => textLayers({ t: "x", color: null }), /Invalid CSS color/);
  for (const opacity of [-0.1, 2, NaN]) {
    assert.throws(() => color("red", opacity), /opacity/);
  }
});

test("a serialized paragraph carries the same typography in both importer paths", () => {
  const [layer] = serialized({
    t: "Hello 🚀 world", cls: "title primary", lines: 2, h: 32, w: 140,
    fs: 18.5, fw: "700", ff: '"Arial", sans-serif', italic: true,
    ta: "justify", ls: "-0.75px", lh: "23.5px", color: "rgba(255, 0, 0, 0.5)", opacity: 0.5,
  });
  assert.equal(layer.name, "title_primary");
  assert.equal(layer.textBehaviour, 1);
  const style = layer.style.textStyle.encodedAttributes;
  assert.deepEqual(style.MSAttributedStringFontAttribute.attributes, { name: "Arial-BoldItalicMT", size: 18.5 });
  assert.deepEqual(style.MSAttributedStringColorAttribute, { _class: "color", red: 1, green: 0, blue: 0, alpha: 0.25 });
  assert.equal(style.kerning, -0.75);
  assert.equal(style.textStyleVerticalAlignmentKey, 0);
  assert.deepEqual(style.paragraphStyle, {
    _class: "paragraphStyle", alignment: 3, minimumLineHeight: 23.5, maximumLineHeight: 23.5,
  });
});

test("font families resolve to usable weights and respect fixed PostScript overrides", () => {
  for (const [t, ff, fw, italic, font, expected] of [
    ["字", "PingFang SC", 900, false, undefined, "PingFangSC-Semibold"],
    ["字", "sans-serif", 300, false, undefined, "PingFangSC-Light"],
    ["字", "宋体", 700, false, undefined, "STSongti-SC-Bold"],
    ["字", "STSong, serif", 400, false, undefined, "STSongti-SC-Regular"],
    ["字", "serif", 400, false, undefined, "STSongti-SC-Regular"],
    ["字", "sans-serif", 900, false, { cjk: "SongtiSC" }, "STSongti-SC-Black"],
    ["字", "sans-serif", 700, false, { cjk: "MyFont" }, "MyFont-Semibold"],
    ["字", "sans-serif", 700, false, { cjk: "MyFont-Regular" }, "MyFont-Regular"],
    ["abc", "monospace", 700, true, { mono: "SFMono-Regular" }, "SFMono-Regular"],
    ["abc", "Menlo", 700, true, { mono: "Menlo" }, "Menlo-BoldItalic"],
    ["abc", "Times New Roman", 400, true, undefined, "TimesNewRomanPS-ItalicMT"],
    ["abc", "Helvetica", 600, true, undefined, "Helvetica-BoldOblique"],
    ["abc", "Georgia", 400, false, undefined, "Georgia"],
  ]) {
    const [layer] = serialized({ t, ff, fw, italic }, { font });
    assert.equal(layer.style.textStyle.encodedAttributes.MSAttributedStringFontAttribute.attributes.name, expected);
  }
});

test("measured CJK graphemes keep absolute subpixel bounds, even for variation selectors", () => {
  const glyphs = [
    { t: "葛\u{E0100}", x: -2.75, y: 17.25, w: 39, h: 37 },
    { t: "𠮷", x: 36.125, y: 18.5, w: 30.5, h: 36 },
  ];
  const layers = serialized({
    t: "葛\u{E0100}𠮷", fs: 32, x: 12, y: 20, w: 80, h: 74, lines: 1, ls: "4px", glyphs,
  }, { splitMaxChars: 2 });
  assert.deepEqual(layers.map(layer => ({
    t: layer.attributedString.string, x: layer.frame.x, y: layer.frame.y,
    w: layer.frame.width, h: layer.frame.height,
  })), glyphs);
  for (const layer of layers) {
    assert.equal(layer.textBehaviour, 0);
    assert.equal(layer.style.textStyle.encodedAttributes.kerning, 0);
  }
});

test("legacy short headings split by grapheme, honoring both manifest thresholds", () => {
  const item = { t: "世界", x: 10, y: 31, fs: 32, w: 77, h: 39 };
  assert.deepEqual(serialized(item).map(l => [l.attributedString.string, l.frame.x]), [["世", 10], ["界", 48.5]]);
  const stale = [{ t: "旧", x: 0, y: 0, w: 32, h: 32 }, { t: "稿", x: 32, y: 0, w: 32, h: 32 }];
  assert.deepEqual(serialized({ ...item, glyphs: stale }).map(l => l.attributedString.string), ["世", "界"]);
  assert.equal(serialized(item, { splitMinSize: 36 }).length, 1);
  assert.equal(serialized(item, { splitMaxChars: 1 }).length, 1);
  assert.deepEqual(serialized({ t: " \t " }), []);
  for (const t of ["Logo", "2026", "中A", "🖊️💡", "超过六个字的标题"]) {
    assert.equal(serialized({ ...item, t }).length, 1);
  }
});

test("line counts, explicit breaks and legacy range height all prevent splitting", () => {
  const title = { t: "标题", fs: 32, ta: "end" };
  for (const data of [{ lines: 2, h: 42 }, { t: "标\n题" }, { lh: "34px", h: 66 }, { h: 70 }]) {
    const layers = serialized({ ...title, ...data });
    assert.equal(layers.length, 1);
    assert.equal(layers[0].textBehaviour, 1);
    assert.equal(layers[0].style.textStyle.encodedAttributes.paragraphStyle.alignment, 1);
  }
});

test("logical text alignment follows writing direction", () => {
  for (const [direction, ta, expected] of [["rtl", "start", 1], ["rtl", "end", 0], ["ltr", "start", 0], ["ltr", "end", 1]]) {
    const [layer] = serialized({ t: "نص", direction, ta });
    assert.equal(layer.style.textStyle.encodedAttributes.paragraphStyle.alignment, expected);
  }
});

test("decorations survive serialization independently on whole runs and split glyphs", () => {
  for (const [underline, strikethrough] of [[false, false], [true, false], [false, true], [true, true]]) {
    for (const t of ["Sale", "特价"]) {
      const layers = serialized({ t, fs: 32, underline, strikethrough });
      assert.equal(layers.length, t === "Sale" ? 1 : 2);
      for (const layer of layers) {
        const style = layer.style.textStyle.encodedAttributes;
        assert.equal(style.underlineStyle, Number(underline));
        assert.equal(style.strikethroughStyle, Number(strikethrough));
      }
    }
  }
});

test("multiline blocks keep exact bounds even below one em and with a first-line indent", () => {
  for (const ta of ["left", "center", "right", "justify"]) {
    for (const w of [11.25, 146.5]) {
      const [layer] = serialized({
        t: "One Two", fs: 18, ta, blockFrame: true, firstLineHeadIndent: 6.5,
        x: 13.75, y: 29.5, w, h: 30,
      });
      assert.equal(layer.textBehaviour, 1);
      assert.equal(layer.frame.x, 13.75);
      assert.equal(layer.frame.width, w);
      assert.equal(layer.attributedString.string, "One Two");
    }
  }
});

test("horizontal anchors survive both padding and the legacy minimum width", () => {
  const x = 20.25;
  for (const w of [5.5, 60.75]) {
    const item = { t: "i", fs: 18, x, w, lines: 1 };
    for (const [ta, direction] of [["right", "ltr"], ["end", "ltr"], ["start", "rtl"]]) {
      const [{ frame }] = serialized({ ...item, ta, direction });
      assert.equal(frame.x + frame.width, x + w);
    }
    const [center] = serialized({ ...item, ta: "center" });
    assert.equal(center.frame.x + center.frame.width / 2, x + w / 2);
    for (const [ta, direction] of [["left", "ltr"], ["end", "rtl"]]) {
      const [{ frame }] = serialized({ ...item, ta, direction });
      assert.equal(frame.x, x);
      assert.equal(frame.width, w === 5.5 ? 18 : 64.75);
    }
  }
});

test("vertical text stays centered in its measured frame without reapplying spacing", () => {
  const [layer] = serialized({ t: "竖", vertical: true, x: 9, y: 11, w: 29, h: 34, fs: 32, ls: "5px", lh: "normal" });
  assert.deepEqual(layer.frame, { _class: "rect", constrainProportions: false, x: 9, y: 11, width: 29, height: 34 });
  assert.equal(layer.textBehaviour, 0);
  const style = layer.style.textStyle.encodedAttributes;
  assert.equal(style.kerning, 0);
  assert.deepEqual(style.paragraphStyle, { _class: "paragraphStyle", alignment: 2 });
});
