/**
 * Theory blocks. Like exercises, a lesson's theory is a list of typed blocks and
 * this registry maps each type to its component. Adding a block type means one
 * component and one entry in `BLOCKS`.
 */
import type { ComponentType } from 'react';
import Markdown from 'react-markdown';

import { PlayButton } from '@/music/audio/PlayButton';
import { MusicText, useMusicFormatter } from '@/music/i18n/MusicI18n';
import { PianoKeyboard } from '@/music/keyboard/PianoKeyboard';
import { Notation } from '@/music/notation/Notation';
import type { Block } from '@/shared/api/types';
import { Alert } from '@/shared/ui/primitives';

type BlockOf<Type extends Block['type']> = Extract<Block, { type: Type }>;
type BlockComponent<Type extends Block['type']> = ComponentType<{ block: BlockOf<Type> }>;

function Caption({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <figcaption className="mt-2 text-center text-sm text-muted">
      <MusicText text={text} />
    </figcaption>
  );
}

/** Markdown is rendered without raw HTML, so content cannot inject markup. */
function MarkdownBlock({ block }: { block: BlockOf<'markdown'> }) {
  const formatter = useMusicFormatter();
  return (
    <div className="prose-lesson">
      <Markdown>{formatter.text(block.text)}</Markdown>
    </div>
  );
}

const CALLOUT_TONE = { info: 'info', tip: 'ok', warning: 'warn' } as const;

function CalloutBlock({ block }: { block: BlockOf<'callout'> }) {
  const formatter = useMusicFormatter();
  return (
    <Alert tone={CALLOUT_TONE[block.variant]}>
      <div className="prose-lesson">
        <Markdown>{formatter.text(block.text)}</Markdown>
      </div>
    </Alert>
  );
}

function NotationBlock({ block }: { block: BlockOf<'notation'> }) {
  return (
    <figure>
      <div className="rounded-xl border border-line bg-surface">
        <Notation score={block.score} />
      </div>
      {block.audio ? (
        <div className="mt-3 flex justify-center">
          <PlayButton audio={block.audio} />
        </div>
      ) : null}
      <Caption text={block.caption} />
    </figure>
  );
}

function AudioBlock({ block }: { block: BlockOf<'audio'> }) {
  return (
    <figure className="flex flex-col items-center">
      <PlayButton audio={block.audio} />
      <Caption text={block.caption} />
    </figure>
  );
}

function KeyboardBlock({ block }: { block: BlockOf<'keyboard'> }) {
  return (
    <figure>
      <PianoKeyboard
        low={block.low}
        high={block.high}
        selected={block.highlight}
        labels={block.labels}
      />
      <Caption text={block.caption} />
    </figure>
  );
}

const BLOCKS: { [Type in Block['type']]: BlockComponent<Type> } = {
  markdown: MarkdownBlock,
  callout: CalloutBlock,
  notation: NotationBlock,
  audio: AudioBlock,
  keyboard: KeyboardBlock,
};

export function BlockView({ block }: { block: Block }) {
  const Component = BLOCKS[block.type] as ComponentType<{ block: Block }>;
  return <Component block={block} />;
}
