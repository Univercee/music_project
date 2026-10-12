import { useEffect, type ReactNode } from 'react';

import { cn } from '@/shared/lib/cn';

import { useRendererLoader } from './NotationProvider';

/**
 * Music symbols written as text in the notation font (SMuFL code points).
 *
 * The font comes with the notation renderer, which is loaded on demand. A glyph
 * therefore asks for the renderer itself: where no staff is drawn beside it (the
 * rhythm cells of an exercise, a palette of note values), nothing else would, and
 * the symbols would be blank. The text is redrawn by the browser once the font is in.
 */
export function MusicGlyph({ children, className }: { children: ReactNode; className?: string }) {
  const load = useRendererLoader();
  useEffect(() => {
    // Without the font the buttons still have their names; nothing to report here.
    void load().catch(() => undefined);
  }, [load]);
  return (
    <span aria-hidden className={cn('music-glyph', className)}>
      {children}
    </span>
  );
}
