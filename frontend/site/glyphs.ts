/**
 * The symbol of each feature card, drawn in a tile of the same size for all of them.
 * A musical symbol's font box says little about where its ink is (a treble clef runs
 * far below its line), so each one is measured and drawn fitted and centred by its ink.
 */
export function drawCardGlyphs(): void {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  for (const tile of document.querySelectorAll<HTMLElement>('.card .glyph')) {
    const char = tile.dataset.glyph ?? (tile.dataset.glyph = (tile.textContent ?? '').trim());
    tile.textContent = '';
    const size = tile.clientWidth;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = Math.round(size * dpr);
    tile.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    if (!ctx || !size) continue;
    ctx.scale(dpr, dpr);
    const family = getComputedStyle(tile).fontFamily;
    ctx.font = `100px ${family}`;
    const m = ctx.measureText(char);
    const inkWidth = m.actualBoundingBoxLeft + m.actualBoundingBoxRight;
    const inkHeight = m.actualBoundingBoxAscent + m.actualBoundingBoxDescent;
    if (!inkWidth || !inkHeight) continue;
    const scale = Math.min((size * 0.56) / inkWidth, (size * 0.62) / inkHeight);
    ctx.font = `${100 * scale}px ${family}`;
    const x = size / 2 + ((m.actualBoundingBoxLeft - m.actualBoundingBoxRight) * scale) / 2;
    const y = size / 2 + ((m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) * scale) / 2;
    const gradient = ctx.createLinearGradient(0, 0, size, size);
    gradient.addColorStop(0.15, '#e6deff');
    gradient.addColorStop(0.85, '#cbe9af');
    ctx.fillStyle = gradient;
    ctx.shadowColor = 'rgba(203, 233, 175, .35)';
    ctx.shadowBlur = 14;
    ctx.fillText(char, x, y);
  }
}
