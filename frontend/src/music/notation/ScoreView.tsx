import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { cn } from '@/shared/lib/cn';

import { useRendererLoader } from './NotationProvider';
import type { NotationRenderer, NoteState, RenderScore, ScoreLayout } from './renderer';

interface ScoreViewProps {
  score: RenderScore;
  /** What the fragment shows, for screen readers. The SVG itself is hidden from them. */
  label: string;
  /** Called after every draw with the staff geometry. */
  onLayout?: (layout: ScoreLayout) => void;
  /**
   * Where a staff narrower than its frame sits. Input widgets keep `start`: they map
   * pointer positions from the frame's left edge.
   */
  align?: 'start' | 'center';
  className?: string;
}

const PREFIX_WIDTH = 96;
const NOTE_WIDTH = 46;
const BAR_WIDTH = 16;
const MIN_WIDTH = 220;
const HEIGHT = 170;

/** The width a score would like to take at scale 1. */
function naturalWidth(score: RenderScore): number {
  const notes = score.measures.reduce((count, measure) => count + measure.length, 0);
  const extras = (score.time ? 28 : 0) + (score.key === 'C' ? 0 : 36);
  return Math.max(
    MIN_WIDTH,
    PREFIX_WIDTH + extras + notes * NOTE_WIDTH + score.measures.length * BAR_WIDTH,
  );
}

function cssColor(element: HTMLElement, variable: string): string {
  return getComputedStyle(element).getPropertyValue(variable).trim();
}

function stateColors(element: HTMLElement): Record<Exclude<NoteState, 'normal'>, string> {
  return {
    locked: cssColor(element, '--muted'),
    active: cssColor(element, '--brand'),
    correct: cssColor(element, '--ok'),
    wrong: cssColor(element, '--bad'),
  };
}

/**
 * Draws a score through the notation port.
 *
 * Narrow screens get a larger scale so that staff lines stay far enough apart to
 * tap; a score too long for its container scrolls sideways instead of shrinking.
 */
export function ScoreView({
  score: scoreProp,
  label,
  onLayout,
  align = 'start',
  className,
}: ScoreViewProps) {
  // Redraw when the music changes, not when a caller merely rebuilt an equal object.
  const scoreKey = JSON.stringify(scoreProp);
  const score = useMemo(() => JSON.parse(scoreKey) as RenderScore, [scoreKey]);
  const frameRef = useRef<HTMLDivElement>(null);
  const hostRef = useRef<HTMLDivElement>(null);
  const loadRenderer = useRendererLoader();
  const [renderer, setRenderer] = useState<NotationRenderer | null>(null);
  const [available, setAvailable] = useState(0);
  const onLayoutRef = useRef(onLayout);
  useEffect(() => {
    onLayoutRef.current = onLayout;
  });

  useEffect(() => {
    let cancelled = false;
    void loadRenderer().then((loaded) => {
      if (!cancelled) setRenderer(loaded);
    });
    return () => {
      cancelled = true;
    };
  }, [loadRenderer]);

  useLayoutEffect(() => {
    const frame = frameRef.current;
    if (!frame) return;
    setAvailable(frame.clientWidth);
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => setAvailable(frame.clientWidth));
    observer.observe(frame);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    const host = hostRef.current;
    if (!host || !renderer || available <= 0) return;
    const scale = available < 480 ? 1.25 : 1.4;
    const width = Math.max(Math.min(available, naturalWidth(score) * scale), MIN_WIDTH);
    const layout = renderer.render(host, score, {
      width,
      scale,
      ink: cssColor(host, '--ink'),
      colors: stateColors(host),
    });
    onLayoutRef.current?.(layout);
  }, [renderer, score, available]);

  return (
    <div
      ref={frameRef}
      role="img"
      aria-label={label}
      className={cn('w-full overflow-x-auto', className)}
      style={{ minHeight: renderer ? undefined : HEIGHT }}
    >
      <div ref={hostRef} className={align === 'center' ? 'mx-auto w-fit' : undefined} />
    </div>
  );
}
