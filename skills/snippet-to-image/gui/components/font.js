"use strict";

window.sessionFont = async (name, fallback, app) => {
  if (name) {
    // local() expects a face name, which can differ from the family (e.g. Menlo Regular).
    const sources = [name, `${name} Regular`].map(value => `local(${JSON.stringify(value)})`);
    const face = new FontFace("SessionFont", sources.join(","));
    try {
      document.fonts.add(await face.load());
    } catch {
      throw new Error(`${app} font not found: ${name}`);
    }
  }
  await document.fonts.ready;
  return name ? `SessionFont, ${fallback}` : fallback;
};
