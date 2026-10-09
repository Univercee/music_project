/**
 * VexFlow adapter for the notation port. This is the only file that imports VexFlow.
 * It is loaded on demand (see NotationProvider), so pages without notation never
 * download the library or its fonts.
 */
import {
  Accidental,
  BarNote,
  Beam,
  Dot,
  Formatter,
  GhostNote,
  Renderer,
  Stave,
  StaveNote,
  Voice,
  type StemmableNote,
  type Tickable,
} from 'vexflow/bravura';

import { parsePitch } from '../theory/pitch';

import type {
  NotationRenderer,
  RenderNote,
  RenderOptions,
  RenderScore,
  ScoreLayout,
} from './renderer';

// Unscaled layout, in VexFlow units.
const HEIGHT = 170;
const STAVE_Y = 38;
const MARGIN = 6;
const RIGHT_PADDING = 14;
const NOTEHEAD_HALF = 6;

const REST_KEY: Record<RenderScore['clef'], string> = {
  treble: 'b/4',
  bass: 'd/3',
  percussion: 'b/4',
};

/** "F#4" -> "f#/4", the key syntax VexFlow expects. */
function toVexKey(pitch: string): string {
  const { letter, alter, octave } = parsePitch(pitch);
  const accidental = alter >= 0 ? '#'.repeat(alter) : 'b'.repeat(-alter);
  return `${letter.toLowerCase()}${accidental}/${octave}`;
}

function buildNote(note: RenderNote, clef: RenderScore['clef']): StaveNote | GhostNote {
  if (note.empty) {
    return new GhostNote({ duration: note.dur, dots: note.dots });
  }
  const staveNote = new StaveNote({
    keys: note.rest ? [REST_KEY[clef]] : note.keys.map(toVexKey),
    duration: note.dur,
    dots: note.dots,
    type: note.rest ? 'r' : 'n',
    clef,
    autoStem: true,
  });
  for (let dot = 0; dot < note.dots; dot += 1) {
    Dot.buildAndAttach([staveNote], { all: true });
  }
  return staveNote;
}

function noteCenter(note: StaveNote | GhostNote): number {
  if (note instanceof StaveNote) {
    return (note.getNoteHeadBeginX() + note.getNoteHeadEndX()) / 2;
  }
  return note.getAbsoluteX() + NOTEHEAD_HALF;
}

function render(container: HTMLElement, score: RenderScore, options: RenderOptions): ScoreLayout {
  const { scale } = options;
  container.replaceChildren();

  const renderer = new Renderer(container as HTMLDivElement, Renderer.Backends.SVG);
  renderer.resize(options.width, HEIGHT * scale);
  const context = renderer.getContext();
  context.scale(scale, scale);
  context.setFillStyle(options.ink);
  context.setStrokeStyle(options.ink);

  const stave = new Stave(MARGIN, STAVE_Y, options.width / scale - 2 * MARGIN);
  stave.addClef(score.clef);
  if (score.clef !== 'percussion' && score.key !== 'C' && score.key !== 'Am') {
    stave.addKeySignature(score.key);
  }
  if (score.time) stave.addTimeSignature(score.time);
  stave.setContext(context).draw();

  const tickables: Tickable[] = [];
  const notes: (StaveNote | GhostNote)[] = [];
  const beams: Beam[] = [];
  score.measures.forEach((measure, index) => {
    if (index > 0) tickables.push(new BarNote());
    const beamable: StemmableNote[] = [];
    for (const item of measure) {
      const note = buildNote(item, score.clef);
      if (note instanceof StaveNote) {
        const color = item.state && item.state !== 'normal' ? options.colors[item.state] : null;
        if (color) note.setStyle({ fillStyle: color, strokeStyle: color });
        beamable.push(note);
      }
      notes.push(note);
      tickables.push(note);
    }
    beams.push(...Beam.generateBeams(beamable));
  });

  // SOFT mode: fragments are not required to add up to whole measures.
  const voice = new Voice().setMode(Voice.Mode.SOFT).addTickables(tickables);
  if (score.clef !== 'percussion') Accidental.applyAccidentals([voice], score.key);
  const room = stave.getNoteEndX() - stave.getNoteStartX() - RIGHT_PADDING;
  new Formatter().joinVoices([voice]).format([voice], Math.max(room, 40));
  voice.draw(context, stave);
  for (const beam of beams) beam.setContext(context).draw();

  const svg = container.querySelector('svg');
  if (svg) {
    svg.setAttribute('aria-hidden', 'true');
    svg.style.display = 'block';
  }

  return {
    width: options.width,
    height: HEIGHT * scale,
    topLineY: stave.getYForLine(0) * scale,
    lineSpacing: stave.getSpacingBetweenLines() * scale,
    noteX: notes.map((note) => noteCenter(note) * scale),
  };
}

async function ready(): Promise<void> {
  // The entry module registers the fonts as FontFace objects; wait until they are usable.
  await Promise.all([document.fonts.load('30px Bravura'), document.fonts.load('12px Academico')]);
}

export const vexflowRenderer: NotationRenderer = { ready, render };
