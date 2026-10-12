/**
 * Test doubles for the two ports, and a render helper that installs them.
 * jsdom can neither engrave music nor play sound, and tests should not depend on
 * either: components are exercised against the ports, exactly as in production.
 */
import { render, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { vi } from 'vitest';

import { AudioProvider } from '@/music/audio/AudioProvider';
import type { AudioEngine, Playback } from '@/music/audio/engine';
import { MusicI18nProvider } from '@/music/i18n/MusicI18n';
import { NotationProvider, type RendererLoader } from '@/music/notation/NotationProvider';
import type { NotationRenderer, RenderScore } from '@/music/notation/renderer';
import type { Glossary } from '@/shared/api/types';

import glossary from '../../../content/glossary/en.json';

/** Geometry the fake renderer reports. Staff lines are 10px apart, the top one at y=50. */
export const LAYOUT = { topLineY: 50, lineSpacing: 10, firstNoteX: 100, noteGap: 50 } as const;

/** Y coordinate of a staff position (0 is the top line, 8 the bottom line). */
export const yOf = (position: number) => LAYOUT.topLineY + (position * LAYOUT.lineSpacing) / 2;
export const xOf = (noteIndex: number) => LAYOUT.firstNoteX + noteIndex * LAYOUT.noteGap;

/** Records what it was asked to draw instead of drawing it. */
export function createFakeRenderer() {
  const drawn: RenderScore[] = [];
  const renderer: NotationRenderer = {
    ready: () => Promise.resolve(),
    render(container, score, options) {
      drawn.push(score);
      container.textContent = 'score';
      return {
        width: options.width,
        height: 170,
        topLineY: LAYOUT.topLineY,
        lineSpacing: LAYOUT.lineSpacing,
        noteX: score.measures.flat().map((_, index) => xOf(index)),
      };
    },
  };
  return { renderer, drawn, last: () => drawn.at(-1)! };
}

/** An engine with a clock the test controls. */
export function createFakeEngine() {
  let clock = 0;
  const playbacks: Playback[] = [];
  const engine: AudioEngine = {
    play: vi.fn((spec, options) => {
      const quarter = 60 / spec.tempo;
      const startTime = clock + spec.countInBeats * spec.beat * quarter;
      let finish = () => {};
      const done = new Promise<void>((resolve) => {
        finish = resolve;
      });
      const playback: Playback = {
        startTime,
        endTime: startTime + (options?.totalBeats ?? 0) * quarter,
        done,
        stop: vi.fn(() => finish()),
      };
      playbacks.push(playback);
      return playback;
    }),
    playNotes: vi.fn(),
    now: () => clock,
    // DOM events cannot be given a time stamp, so a tap is "heard" at the current fake time.
    heardAt: () => clock,
    setVolume: vi.fn(),
    stopAll: vi.fn(),
  };
  return {
    engine,
    playbacks,
    setClock: (seconds: number) => {
      clock = seconds;
    },
  };
}

interface HarnessOptions {
  renderer?: NotationRenderer;
  engine?: AudioEngine;
  latencyOffsetMs?: number;
  /** In place of the fake renderer: to see when, and whether, it is asked for. */
  loader?: RendererLoader;
}

export function renderWithMusic(ui: ReactElement, options: HarnessOptions = {}): RenderResult {
  const renderer = options.renderer ?? createFakeRenderer().renderer;
  const engine = options.engine ?? createFakeEngine().engine;
  return render(
    <MusicI18nProvider glossary={glossary as Glossary} naming={null}>
      <AudioProvider
        volume={1}
        latencyOffsetMs={options.latencyOffsetMs ?? 0}
        loader={() => Promise.resolve(engine)}
      >
        <NotationProvider loader={options.loader ?? (() => Promise.resolve(renderer))}>
          {ui}
        </NotationProvider>
      </AudioProvider>
    </MusicI18nProvider>,
  );
}
