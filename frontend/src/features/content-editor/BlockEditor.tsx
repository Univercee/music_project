import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { KeyboardPicker, NoteGroupsPicker } from '@/music/editor/NoteGroups';
import { NotePicker } from '@/music/editor/NotePicker';
import { ScoreEditor } from '@/music/editor/ScoreEditor';
import type { DraftBlock, Score } from '@/shared/api/types';

import { Checkbox, JsonField, LocalizedField, MoreSettings, NumberInput, Select } from './fields';

interface BlockEditorProps {
  block: DraftBlock;
  onChange: (block: DraftBlock) => void;
}

const VARIANTS = ['info', 'tip', 'warning'] as const;

interface MusicDataProps {
  /** Names the JSON view of the same data. */
  label: string;
  value: unknown;
  onChange: (value: unknown) => void;
  /** The picker that edits the data: a staff, a keyboard, a list of notes. */
  children: ReactNode;
}

/**
 * Music data of a block, edited with its picker, or, for what the picker cannot
 * express and for those who prefer it, as the JSON it is stored as.
 */
function MusicData({ label, value, onChange, children }: MusicDataProps) {
  const { t } = useTranslation('admin');
  const [asJson, setAsJson] = useState(false);
  return (
    <div className="space-y-2">
      {asJson ? <JsonField label={label} rows={8} value={value} onChange={onChange} /> : children}
      <MoreSettings summary={asJson ? t('schema.json') : undefined} open={asJson}>
        <button
          type="button"
          aria-pressed={asJson}
          onClick={() => setAsJson(!asJson)}
          className="h-8 rounded-lg border border-line bg-surface px-3 text-xs hover:bg-sunken aria-pressed:border-brand aria-pressed:bg-brand-soft aria-pressed:text-brand"
        >
          {t('schema.json')}
        </button>
      </MoreSettings>
    </div>
  );
}

/**
 * The form for one theory block. Texts get a field per language; music is written
 * on a staff, picked on a keyboard or chosen note by note, and can be opened as JSON.
 */
export function BlockEditor({ block, onChange }: BlockEditorProps) {
  const { t } = useTranslation('admin');

  switch (block.type) {
    case 'markdown':
      return (
        <LocalizedField
          label={t('fields.text')}
          // Examples of music tokens, passed in so that i18next does not read them as variables.
          hint={t('fields.textHint', { note: '{{note:G4}}', interval: '{{interval:M3}}' })}
          multiline
          value={block.text}
          onChange={(text) => onChange({ ...block, text })}
        />
      );
    case 'callout':
      return (
        <div className="space-y-3">
          <Select
            label={t('fields.variant')}
            value={block.variant ?? 'info'}
            options={VARIANTS.map((value) => ({ value, label: t(`variants.${value}`) }))}
            onChange={(variant) => onChange({ ...block, variant })}
            className="max-w-xs"
          />
          <LocalizedField
            label={t('fields.text')}
            multiline
            value={block.text}
            onChange={(text) => onChange({ ...block, text })}
          />
        </div>
      );
    case 'notation':
      return (
        <div className="space-y-3">
          <MusicData
            label={t('fields.score')}
            value={block.score}
            onChange={(score) => onChange({ ...block, score: score as typeof block.score })}
          >
            <ScoreEditor
              label={t('fields.scoreEditor')}
              value={block.score as Score}
              tempo={block.tempo ?? 80}
              onChange={(score) => onChange({ ...block, score: score as typeof block.score })}
            />
          </MusicData>
          <div className="flex flex-wrap items-end gap-4">
            <Checkbox
              label={t('fields.playable')}
              checked={block.playable ?? false}
              onChange={(playable) => onChange({ ...block, playable })}
            />
            <NumberInput
              label={t('fields.tempo')}
              value={block.tempo ?? 80}
              min={30}
              max={240}
              onChange={(tempo) => onChange({ ...block, tempo })}
              className="w-28"
            />
          </div>
          <LocalizedField
            label={t('fields.caption')}
            value={block.caption}
            onChange={(caption) => onChange({ ...block, caption })}
          />
        </div>
      );
    case 'audio':
      return (
        <div className="space-y-3">
          <MusicData
            label={t('fields.sequence')}
            value={block.sequence}
            onChange={(sequence) => onChange({ ...block, sequence: sequence as string[][] })}
          >
            <NoteGroupsPicker
              label={t('fields.sounds')}
              value={block.sequence}
              onChange={(sequence) => onChange({ ...block, sequence })}
            />
          </MusicData>
          <NumberInput
            label={t('fields.tempo')}
            value={block.tempo ?? 80}
            min={30}
            max={240}
            onChange={(tempo) => onChange({ ...block, tempo })}
            className="w-28"
          />
          <LocalizedField
            label={t('fields.caption')}
            value={block.caption}
            onChange={(caption) => onChange({ ...block, caption })}
          />
        </div>
      );
    case 'keyboard':
      return (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-4">
            <NotePicker
              label={t('fields.low')}
              value={block.low ?? 'C4'}
              onChange={(low) => onChange({ ...block, low })}
            />
            <NotePicker
              label={t('fields.high')}
              value={block.high ?? 'B4'}
              onChange={(high) => onChange({ ...block, high })}
            />
          </div>
          <MusicData
            label={t('fields.highlight')}
            value={block.highlight ?? []}
            onChange={(highlight) => onChange({ ...block, highlight: highlight as string[] })}
          >
            <KeyboardPicker
              label={t('fields.keys')}
              low={block.low ?? 'C4'}
              high={block.high ?? 'B4'}
              value={block.highlight ?? []}
              onChange={(highlight) => onChange({ ...block, highlight })}
            />
          </MusicData>
          <Checkbox
            label={t('fields.labels')}
            checked={block.labels ?? true}
            onChange={(labels) => onChange({ ...block, labels })}
          />
          <LocalizedField
            label={t('fields.caption')}
            value={block.caption}
            onChange={(caption) => onChange({ ...block, caption })}
          />
        </div>
      );
    default:
      // A block type this editor has no form for yet: still editable, as JSON.
      return (
        <JsonField
          label={t('fields.json')}
          value={block}
          onChange={(next) => onChange(next as DraftBlock)}
        />
      );
  }
}
