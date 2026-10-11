import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { useAudio } from '@/music/audio/AudioProvider';
import { quarterSeconds, type AudioEngine, type Playback } from '@/music/audio/engine';
import { useAppDispatch } from '@/shared/lib/hooks';
import { Button } from '@/shared/ui/Button';
import { Alert } from '@/shared/ui/primitives';

import { LATENCY_RANGE, latencyCalibrated, selectSettings } from './settingsSlice';

const TEMPO = 90;
const COUNT_IN = 4;
const BEATS = 8;
const MIN_TAPS = 5;

type Phase = 'idle' | 'running' | 'done' | 'failed';

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
}

/**
 * Measures how late this device's sound reaches the learner.
 *
 * The learner taps along with eight clicks; the median distance between each tap
 * and the click it belongs to is the delay (wireless headphones add up to 300 ms).
 * Rhythm exercises subtract it from every tap.
 */
export function LatencyCalibration() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const { getEngine } = useAudio();
  const { latencyOffsetMs } = useSelector(selectSettings);
  const [phase, setPhase] = useState<Phase>('idle');
  const run = useRef<{ engine: AudioEngine; playback: Playback; taps: number[] } | null>(null);

  const beat = quarterSeconds(TEMPO);

  const tap = (event: { timeStamp: number }) => {
    const current = run.current;
    if (!current) return;
    current.taps.push(current.engine.heardAt(event) - current.playback.startTime);
  };

  const start = async () => {
    try {
      const engine = await getEngine();
      const playback = engine.play(
        { tempo: TEMPO, timbre: 'click', events: [], countInBeats: COUNT_IN, beat: 1 },
        { metronome: true, totalBeats: BEATS },
      );
      const current = { engine, playback, taps: [] as number[] };
      run.current = current;
      setPhase('running');
      await playback.done;
      if (run.current !== current) return;
      run.current = null;

      // Distance of each tap from the nearest click, ignoring taps during the count-in.
      const offsets = current.taps
        .filter((time) => time > -beat / 2)
        .map((time) => (time - Math.round(time / beat) * beat) * 1000);
      if (offsets.length < MIN_TAPS) return setPhase('failed');
      dispatch(latencyCalibrated(median(offsets)));
      setPhase('done');
    } catch {
      setPhase('failed');
    }
  };

  useEffect(() => {
    if (phase !== 'running') return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code !== 'Space') return;
      event.preventDefault();
      if (!event.repeat) tap(event);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [phase]);

  useEffect(
    () => () => {
      run.current?.playback.stop();
      run.current = null;
    },
    [],
  );

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">{t('settings.latency.help')}</p>
      <p className="text-sm text-muted">{t('settings.latency.countIn', { count: COUNT_IN })}</p>
      <p className="text-sm">
        {t('settings.latency.current', { ms: latencyOffsetMs })}
        {latencyOffsetMs !== 0 ? (
          <Button
            variant="ghost"
            size="sm"
            className="ml-2"
            onClick={() => dispatch(latencyCalibrated(0))}
          >
            {t('settings.latency.reset')}
          </Button>
        ) : null}
      </p>

      {phase === 'running' ? (
        <button
          type="button"
          onPointerDown={(event) => {
            event.preventDefault();
            tap(event);
          }}
          className="flex h-28 w-full touch-none items-center justify-center rounded-2xl border-2 border-brand bg-brand-soft text-lg font-semibold text-brand select-none"
        >
          {t('settings.latency.pad')}
        </button>
      ) : (
        <Button variant="secondary" onClick={() => void start()}>
          {t('settings.latency.start')}
        </Button>
      )}

      {phase === 'done' ? (
        <Alert tone="ok" live>
          {t('settings.latency.done', { ms: latencyOffsetMs })}
        </Alert>
      ) : null}
      {phase === 'failed' ? (
        <Alert tone="warn" live>
          {t('settings.latency.failed', { count: MIN_TAPS })}
        </Alert>
      ) : null}
      <p className="text-xs text-muted">
        {t('settings.latency.range', { min: LATENCY_RANGE.min, max: LATENCY_RANGE.max })}
      </p>
    </div>
  );
}
