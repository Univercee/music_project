import { useTranslation } from 'react-i18next';

import type { DraftBlock } from '@/shared/api/types';

import { Checkbox, JsonField, LocalizedField, NumberInput, Select, TextInput } from './fields';

interface BlockEditorProps {
  block: DraftBlock;
  onChange: (block: DraftBlock) => void;
}

const VARIANTS = ['info', 'tip', 'warning'] as const;

/**
 * The form for one theory block. Texts get a field per language; music data
 * (a score, a sequence of notes) is edited as JSON and validated by the server.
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
          <JsonField
            label={t('fields.score')}
            hint={t('fields.scoreHint')}
            rows={8}
            value={block.score}
            onChange={(score) => onChange({ ...block, score: score as typeof block.score })}
          />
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
          <JsonField
            label={t('fields.sequence')}
            hint={t('fields.sequenceHint')}
            rows={4}
            value={block.sequence}
            onChange={(sequence) => onChange({ ...block, sequence: sequence as string[][] })}
          />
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
            <TextInput
              label={t('fields.low')}
              value={block.low ?? 'C4'}
              onChange={(low) => onChange({ ...block, low })}
              className="w-28"
            />
            <TextInput
              label={t('fields.high')}
              value={block.high ?? 'B4'}
              onChange={(high) => onChange({ ...block, high })}
              className="w-28"
            />
          </div>
          <JsonField
            label={t('fields.highlight')}
            rows={2}
            value={block.highlight ?? []}
            onChange={(highlight) => onChange({ ...block, highlight: highlight as string[] })}
          />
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
