import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { AudioSpec } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';

import { useAudio } from './AudioProvider';
import { CountInNotice } from './CountInNotice';
import type { Playback } from './engine';

interface PlayButtonProps {
  audio: AudioSpec;
  /** How many times the fragment may be played; unlimited when absent. */
  maxPlays?: number | null;
  /**
   * Plays used so far, when the owner keeps the count. The button's own count
   * lives only as long as the button is mounted; an owner that must not lose it
   * (an exercise the learner can leave and return to) passes it in.
   */
  plays?: number | undefined;
  /** Called each time playback starts. */
  onPlayed?: (() => void) | undefined;
  size?: 'sm' | 'md' | 'lg';
  variant?: 'primary' | 'secondary' | 'sound';
}

/** Plays a fragment. Starting audio from this click is what unlocks sound in the browser. */
export function PlayButton({
  audio,
  maxPlays,
  plays,
  onPlayed,
  size = 'md',
  variant = 'sound',
}: PlayButtonProps) {
  const { t } = useTranslation('music');
  const { getEngine } = useAudio();
  const playback = useRef<Playback | null>(null);
  const [playing, setPlaying] = useState(false);
  const [ownPlays, setOwnPlays] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => () => playback.current?.stop(), []);

  const used = plays ?? ownPlays;
  const remaining = maxPlays == null ? null : maxPlays - used;
  const exhausted = remaining !== null && remaining <= 0;

  const toggle = async () => {
    if (playing) {
      playback.current?.stop();
      return;
    }
    try {
      const engine = await getEngine();
      const current = engine.play(audio);
      playback.current = current;
      setPlaying(true);
      setFailed(false);
      setOwnPlays((count) => count + 1);
      onPlayed?.();
      await current.done;
    } catch {
      setFailed(true);
    } finally {
      setPlaying(false);
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant={variant}
          size={size}
          onClick={() => void toggle()}
          disabled={exhausted && !playing}
          aria-pressed={playing}
        >
          <span aria-hidden>{playing ? '■' : '▶'}</span>
          {playing ? t('audio.stop') : t('audio.play')}
        </Button>
        {remaining !== null ? (
          <span className="text-sm text-muted" aria-live="polite">
            {t('audio.playsLeft', { count: Math.max(remaining, 0) })}
          </span>
        ) : null}
        {failed ? <span className="text-sm text-bad">{t('audio.failed')}</span> : null}
      </div>
      <CountInNotice count={audio.countInBeats} />
    </div>
  );
}
