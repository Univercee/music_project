/**
 * The section where musical symbols fly past at different depths while its frame is pinned.
 *
 * They are drawn on two canvases, behind the heading and in front of it. Each symbol,
 * blur included, is rasterised once into a sprite; a frame only moves and turns the
 * sprites, and frames are drawn only while the section is on screen. (Fifty-odd elements
 * with a CSS blur each, moved by the scroll, made the page stutter.)
 */
import { gsap, must, reduce, ScrollTrigger } from './motion';

const GLYPHS = ['𝄞', '𝄢', '♪', '♫', '♩', '♬', '♭', '♯', '♮'];
const COLORS = ['#e6deff', '#cbe9af', '#8f84d6', '#ffffff'];
// A symbol at depth d travels 2 * TRAVEL * d screen heights while the section is pinned, so
// they are laid out on a jittered grid over a band taller than the screen: the frame stays full.
const TRAVEL = 0.45;
// The share of the frame's height over which a symbol fades out before reaching its top or
// bottom edge: no symbol is cut by the edge while the frame scrolls in or out.
const FADE = 0.14;
const BAND_TOP = -0.45;
const BAND_HEIGHT = 1.9;

interface Glyph {
  char: string;
  color: string;
  depth: number;
  x: number;
  y: number;
  size: number;
  alpha: number;
  blur: number;
  front: boolean;
  sprite: HTMLCanvasElement;
  half: number;
}

export function initDepth(): void {
  const section = must('.depth');
  const frame = must('.depth-sticky');
  const mobile = innerWidth < 700;
  const columns = mobile ? 4 : 8;
  const rows = 7;
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

  const glyphs: Glyph[] = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < columns; c++) {
      const depth = 0.25 + random() * 1.6;
      const i = glyphs.length;
      glyphs.push({
        char: GLYPHS[i % GLYPHS.length] ?? '♪',
        color: COLORS[i % COLORS.length] ?? '#ffffff',
        depth,
        x: (c + 0.15 + random() * 0.7) / columns,
        y: BAND_TOP + ((r + 0.15 + random() * 0.7) / rows) * BAND_HEIGHT,
        size: (mobile ? 22 : 28) + depth * (mobile ? 60 : 90),
        alpha: Math.min(1, 0.2 + depth * 0.45),
        blur: depth < 0.6 ? (0.6 - depth) * 7 : depth > 1.5 ? (depth - 1.5) * 14 : 0,
        front: depth > 1.1,
        sprite: document.createElement('canvas'),
        half: 0,
      });
    }
  }

  const layers = ['back', 'front'].map((name) => {
    const canvas = document.createElement('canvas');
    canvas.className = `depth-layer ${name}`;
    frame.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('no 2D canvas');
    return ctx;
  });
  const [back, front] = layers as [CanvasRenderingContext2D, CanvasRenderingContext2D];
  const musicFont = getComputedStyle(document.documentElement).getPropertyValue('--font-music');
  let dpr = 1;

  // The blur is the shadow of a symbol drawn far off the canvas: it works in every browser,
  // unlike the canvas's own filter.
  const buildSprites = () => {
    dpr = Math.min(devicePixelRatio || 1, 2);
    for (const glyph of glyphs) {
      const pad = glyph.blur * 3 + 4;
      const side = Math.ceil((glyph.size * 1.5 + pad * 2) * dpr);
      glyph.sprite.width = glyph.sprite.height = side;
      const ctx = glyph.sprite.getContext('2d');
      if (!ctx) continue;
      ctx.clearRect(0, 0, side, side);
      ctx.font = `${glyph.size * dpr}px ${musicFont}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      if (glyph.blur) {
        const off = side * 2;
        ctx.shadowColor = glyph.color;
        ctx.shadowBlur = glyph.blur * 2 * dpr;
        ctx.shadowOffsetX = off;
        ctx.fillStyle = '#000';
        ctx.fillText(glyph.char, side / 2 - off, side / 2);
      } else {
        ctx.fillStyle = glyph.color;
        ctx.fillText(glyph.char, side / 2, side / 2);
      }
      glyph.half = side / dpr / 2;
    }
  };

  const sizeLayers = () => {
    for (const ctx of layers) {
      ctx.canvas.width = Math.round(frame.clientWidth * dpr);
      ctx.canvas.height = Math.round(frame.clientHeight * dpr);
    }
  };

  /** `progress`: 0..1 through the pinned part of the section. */
  const draw = (progress: number) => {
    const w = frame.clientWidth;
    const h = frame.clientHeight;
    for (const ctx of layers) {
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
    }
    for (const glyph of glyphs) {
      const cx = glyph.x * w;
      const cy = glyph.y * h + innerHeight * glyph.depth * TRAVEL * (1 - 2 * progress);
      const edge = Math.min(cy - glyph.half, h - (cy + glyph.half));
      const alpha = glyph.alpha * Math.min(1, Math.max(0, edge / (h * FADE)));
      if (alpha <= 0.01 || cx + glyph.half < 0 || cx - glyph.half > w) continue;
      const ctx = glyph.front ? front : back;
      const turn = ((-20 + 40 * progress) * glyph.depth * Math.PI) / 180;
      const cos = Math.cos(turn) * dpr;
      const sin = Math.sin(turn) * dpr;
      ctx.setTransform(cos, sin, -sin, cos, cx * dpr, cy * dpr);
      ctx.globalAlpha = alpha;
      ctx.drawImage(glyph.sprite, -glyph.half, -glyph.half, glyph.half * 2, glyph.half * 2);
    }
    for (const ctx of layers) ctx.globalAlpha = 1;
  };

  const progress = () => {
    const r = section.getBoundingClientRect();
    return Math.min(1, Math.max(0, -r.top / (r.height - innerHeight)));
  };
  let queued = false;
  const queue = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      draw(reduce ? 0.5 : progress());
    });
  };
  const setup = () => {
    buildSprites();
    sizeLayers();
    queue();
  };
  setup();
  void document.fonts.ready.then(setup);
  addEventListener('resize', setup);
  ScrollTrigger.create({ trigger: section, start: 'top bottom', end: 'bottom top', onUpdate: queue, onToggle: queue });

  if (!reduce) {
    gsap.fromTo('.depth h2', { scale: 0.7, opacity: 0.15 }, {
      scale: 1,
      opacity: 1,
      ease: 'none',
      scrollTrigger: { trigger: section, start: 'top 80%', end: 'top top', scrub: true },
    });
    gsap.fromTo('.depth h2', { scale: 1 }, {
      scale: 1.12,
      ease: 'none',
      immediateRender: false,
      scrollTrigger: { trigger: section, start: 'top top', end: 'bottom bottom', scrub: true },
    });
  }
}
