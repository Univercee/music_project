/**
 * The notation port. Components draw music only through this interface, so the
 * engraving library can be swapped by writing another adapter (see vexflowRenderer.ts).
 */
import type { Duration, Score } from '@/shared/api/types';

/** How a note should look: answer feedback, a locked given note, the slot being edited. */
export type NoteState = 'normal' | 'locked' | 'active' | 'correct' | 'wrong';

export interface RenderNote {
  keys: string[];
  dur: Duration;
  dots: number;
  rest: boolean;
  state?: NoteState;
  /** Takes its place in the layout but draws nothing: an answer slot not filled yet. */
  empty?: boolean;
}

export interface RenderScore {
  clef: Score['clef'];
  key: string;
  time?: string | null;
  measures: RenderNote[][];
}

export interface RenderOptions {
  /** Available width in CSS pixels. */
  width: number;
  scale: number;
  /** Colour of the staff and of notes in the `normal` state. */
  ink: string;
  colors: Record<Exclude<NoteState, 'normal'>, string>;
}

/** Geometry of the drawn staff in CSS pixels, for hit-testing pointer input. */
export interface ScoreLayout {
  width: number;
  height: number;
  /** Y of the top staff line. */
  topLineY: number;
  /** Distance between two neighbouring staff lines. */
  lineSpacing: number;
  /** Horizontal centre of every note, rest and empty slot, in reading order. */
  noteX: number[];
}

export interface NotationRenderer {
  /** Resolves when fonts are loaded; drawing earlier would use wrong glyph metrics. */
  ready(): Promise<void>;
  /** Replace the container's content with the engraved score. */
  render(container: HTMLElement, score: RenderScore, options: RenderOptions): ScoreLayout;
}

export function toRenderScore(score: Score): RenderScore {
  return {
    clef: score.clef,
    key: score.key,
    time: score.time,
    measures: score.measures.map((measure) =>
      measure.map((note) => ({
        keys: note.keys ?? [],
        dur: note.dur,
        dots: note.dots,
        rest: note.rest,
      })),
    ),
  };
}
