import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { AudioSpec } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';

import { useAudio } from './AudioProvider';
import type { Playback } from './engine';

interface PlayButtonProps {
  audio: AudioSpec;
  /** How many times the fragment may be played; unlimited when absent. */
  maxPlays?: number | null;
  size?: 'sm' | 'md' | 'lg';
  variant?: 'primary' | 'secondary';
}

/** Plays a fragment. Starting audio from this click is what unlocks sound in the browser. */
export function PlayButton({ audio, maxPlays, size = 'md', variant = 'secondary' }: PlayButtonProps) {
  const { t } = useTranslation('music');
  const { getEngine } = useAudio();
  const playback = useRef<Playback | null>(null);
  const [playing, setPlaying] = useState(false);
  const [plays, setPlays] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => () => playback.current?.stop(), []);

  const remaining = maxPlays == null ? null : maxPlays - plays;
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
      setPlays((count) => count + 1);
      await current.done;
    } catch {
      setFailed(true);
    } finally {
      setPlaying(false);
    }
  };

  return (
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
  );
}
