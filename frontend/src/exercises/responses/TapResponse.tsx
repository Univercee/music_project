import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useAudio } from '@/music/audio/AudioProvider';
import { quarterSeconds, type AudioEngine, type Playback } from '@/music/audio/engine';
import type { Answer, TapResponseSpec } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { Button } from '@/shared/ui/Button';
import { Alert } from '@/shared/ui/primitives';

import { revealed, type ResponseProps } from '../types';

type Phase = 'idle' | 'count-in' | 'recording' | 'done';

/** Taps this early before the first beat still count as an attempt at it. */
const EARLY_SECONDS = 0.25;
/** Keep listening a little after the last beat, for a late final tap. */
const LATE_SECONDS = 0.35;

function onsetsOf(answer: Answer | null | undefined): number[] {
  return answer?.kind === 'onsets' ? answer.onsetsMs : [];
}

interface Session {
  engine: AudioEngine;
  playback: Playback;
  frame: number;
  taps: number[];
}

/**
 * Perform a rhythm by tapping along with a metronome.
 *
 * Tap times are taken on the audio clock, at the moment the learner heard, and
 * are corrected by the calibrated device latency. Wall-clock timers are not
 * precise enough for this.
 */
export function TapResponse({
  spec,
  initial,
  onChange,
  disabled,
  result,
}: ResponseProps<TapResponseSpec>) {
  const { t } = useTranslation('exercises');
  const { getEngine, latencyOffsetMs } = useAudio();
  const session = useRef<Session | null>(null);
  const [phase, setPhase] = useState<Phase>(() => (initial ? 'done' : 'idle'));
  const [taps, setTaps] = useState<number[]>(() => onsetsOf(initial));
  const [beat, setBeat] = useState(-1);
  const [flash, setFlash] = useState(0);
  const [failed, setFailed] = useState(false);
  const graded = revealed(result);

  const beatSeconds = spec.beat * quarterSeconds(spec.tempo);

  const finish = useCallback(() => {
    const current = session.current;
    if (!current) return;
    session.current = null;
    cancelAnimationFrame(current.frame);
    current.playback.stop();
    setPhase('done');
    setBeat(-1);
    setTaps(current.taps);
    onChange(current.taps.length > 0 ? { kind: 'onsets', onsetsMs: current.taps } : null);
  }, [onChange]);

  const tap = useCallback(
    (event: { timeStamp: number }) => {
      const current = session.current;
      if (!current) return;
      const heard = current.engine.heardAt(event);
      const fromStart = heard - current.playback.startTime;
      if (fromStart < -EARLY_SECONDS) return; // tapping along with the count-in is not recorded
      // `|| 0` turns the -0 that rounding can produce into a plain 0.
      current.taps.push(Math.round(fromStart * 1000 - latencyOffsetMs) || 0);
      setFlash((count) => count + 1);
    },
    [latencyOffsetMs],
  );

  const start = async () => {
    try {
      const engine = await getEngine();
      const playback = engine.play(
        {
          tempo: spec.tempo,
          timbre: 'click',
          events: [],
          countInBeats: spec.countInBeats,
          beat: spec.beat,
        },
        { metronome: true, totalBeats: spec.totalBeats },
      );
      const firstClick = playback.startTime - spec.countInBeats * beatSeconds;
      const current: Session = { engine, playback, frame: 0, taps: [] };
      session.current = current;
      setFailed(false);
      setTaps([]);
      onChange(null);

      const follow = () => {
        if (session.current !== current) return;
        const now = engine.now();
        if (now >= playback.endTime + LATE_SECONDS) return finish();
        setPhase(now >= playback.startTime - EARLY_SECONDS ? 'recording' : 'count-in');
        setBeat(Math.floor((now - firstClick) / beatSeconds));
        current.frame = requestAnimationFrame(follow);
      };
      follow();
    } catch {
      setFailed(true);
    }
  };

  // The Space key taps for as long as a take is running.
  const running = phase === 'count-in' || phase === 'recording';
  useEffect(() => {
    if (!running) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code !== 'Space') return;
      event.preventDefault();
      if (!event.repeat) tap(event);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [running, tap]);

  useEffect(
    () => () => {
      const current = session.current;
      session.current = null;
      if (current) {
        cancelAnimationFrame(current.frame);
        current.playback.stop();
      }
    },
    [],
  );

  if (graded) return <TapReview spec={spec} result={graded} />;

  const countInLeft = spec.countInBeats - beat;
  return (
    <div className="space-y-4">
      {failed ? <Alert tone="bad">{t('tap.audioFailed')}</Alert> : null}

      {running ? (
        <>
          <p className="text-center text-lg font-semibold" aria-live="assertive">
            {phase === 'count-in' ? t('tap.countIn', { count: Math.max(countInLeft, 1) }) : t('tap.go')}
          </p>
          <button
            type="button"
            onPointerDown={(event) => {
              event.preventDefault();
              tap(event);
            }}
            className={cn(
              'flex h-36 w-full touch-none items-center justify-center rounded-2xl border-2 text-xl font-semibold select-none',
              phase === 'recording'
                ? 'border-brand bg-brand-soft text-brand'
                : 'border-line bg-sunken text-muted',
              flash % 2 === 1 && 'bg-brand/25',
            )}
          >
            {t('tap.pad')}
          </button>
          <div className="flex justify-center">
            <Button variant="ghost" size="sm" onClick={finish}>
              {t('tap.stop')}
            </Button>
          </div>
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="lg" onClick={() => void start()} disabled={disabled}>
            {phase === 'done' ? t('tap.again') : t('tap.start')}
          </Button>
          {phase === 'done' ? (
            <span className="text-sm text-muted" aria-live="polite">
              {taps.length > 0 ? t('tap.recorded', { count: taps.length }) : t('tap.nothing')}
            </span>
          ) : (
            <span className="text-sm text-muted">{t('tap.hint', { count: spec.countInBeats })}</span>
          )}
        </div>
      )}
    </div>
  );
}

/** After grading: where each beat was, where the taps landed, and how far apart. */
function TapReview({
  spec,
  result,
}: {
  spec: TapResponseSpec;
  result: NonNullable<ResponseProps['result']>;
}) {
  const { t } = useTranslation('exercises');
  const expected = onsetsOf(result.solution);
  const taps = onsetsOf(result.answer);
  const raw = result.details?.deviationsMs;
  const deviations = Array.isArray(raw) ? (raw as (number | null)[]) : [];
  const hits = deviations.filter((value): value is number => value !== null);
  const mean = hits.length > 0 ? hits.reduce((sum, value) => sum + value, 0) / hits.length : 0;

  const length = spec.totalBeats * quarterSeconds(spec.tempo) * 1000;
  const pad = length * 0.06;
  const x = (ms: number) => ((ms + pad) / (length + 2 * pad)) * 1000;

  return (
    <div className="space-y-3">
      <svg
        viewBox="0 0 1000 90"
        role="img"
        aria-label={t('tap.timeline')}
        className="h-auto w-full rounded-xl border border-line bg-surface"
      >
        <line x1="0" x2="1000" y1="45" y2="45" className="stroke-line" strokeWidth="2" />
        {expected.map((onset, index) => (
          <line
            key={`beat-${onset}`}
            x1={x(onset)}
            x2={x(onset)}
            y1="16"
            y2="74"
            strokeWidth="5"
            strokeLinecap="round"
            className={deviations[index] == null ? 'stroke-bad' : 'stroke-ok'}
          />
        ))}
        {taps.map((onset, index) => (
          // Taps have no identity other than their order.
          <circle key={index} cx={x(onset)} cy="45" r="9" className="fill-brand" />
        ))}
      </svg>
      <p className="text-sm text-muted">
        <span className="mr-3 inline-flex items-center gap-1">
          <span aria-hidden className="inline-block h-4 w-1 rounded bg-ok" />
          {t('tap.legendBeat')}
        </span>
        <span className="inline-flex items-center gap-1">
          <span aria-hidden className="inline-block size-3 rounded-full bg-brand" />
          {t('tap.legendTap')}
        </span>
      </p>
      <p className="text-sm">
        {t('tap.hits', { hits: hits.length, total: expected.length })}{' '}
        {hits.length > 0
          ? t(mean >= 0 ? 'tap.late' : 'tap.early', { ms: Math.round(Math.abs(mean)) })
          : null}
      </p>
    </div>
  );
}
