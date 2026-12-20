// EngineData moves common attributes to the parent and may split runs at newlines.
export function typeSpans(text, project = style => style) {
  const spans = [];
  let offset = 0;
  function append(length, style) {
    const end = Math.min(offset + length, text.text.length);
    if (end <= offset) return;
    const value = project({ ...text.style, ...style });
    if (spans.length && JSON.stringify(spans.at(-1).style) === JSON.stringify(value)) spans.at(-1).end = end;
    else spans.push({ end, style: value });
    offset = end;
  }
  for (const run of text.styleRuns ?? []) append(run.length, run.style);
  append(text.text.length - offset);
  return spans;
}

export function typeLayout(text) {
  if (!text) return undefined;
  const spans = typeSpans(text, style => ({
    fontSize: style.fontSize, tracking: style.tracking ?? 0, baselineShift: style.baselineShift ?? 0,
    color: style.fillColor && { r: style.fillColor.r, g: style.fillColor.g, b: style.fillColor.b },
    leading: style.autoLeading === false ? style.leading : undefined,
  }));
  // A uniform style has no boundaries tied to the length of the text being edited.
  return { transform: text.transform, box: text.shapeType === 'box' ? text.boxBounds : null,
    align: text.paragraphStyle?.justification ?? 'left',
    styles: spans.length === 1 ? spans[0].style : spans };
}
