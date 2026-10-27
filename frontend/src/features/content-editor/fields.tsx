import { useEffect, useId, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import type { LocalizedText } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { LOCALE_NAMES, type Locale } from '@/shared/lib/locale';
import { Checkbox as KitCheckbox, Radio, Select as KitSelect, TextArea, TextField } from '@/shared/ui/primitives';

import { missingTexts } from './draft';
import { useEditLanguage, useEditorEnv, useOptionalEditorEnv, useReportValidity } from './EditorContext';

/**
 * A control whose name is shown above it but which the kit names itself (its Select is
 * a button with a list, named by `aria-label`): the name is shown, and read once.
 */
function Labelled({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <div className={className}>
      <span aria-hidden className="mb-1.5 block text-sm font-semibold text-ink">
        {label}
      </span>
      {children}
    </div>
  );
}

interface TextInputProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  hint?: string;
  disabled?: boolean;
  invalid?: boolean;
  className?: string;
}

export function TextInput({ label, value, onChange, hint, disabled, invalid, className }: TextInputProps) {
  return (
    <TextField
      label={label}
      hint={hint}
      type="text"
      value={value}
      disabled={disabled}
      invalid={invalid}
      onChange={(event) => onChange(event.target.value)}
      className={className}
    />
  );
}

interface NumberInputProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  className?: string;
}

export function NumberInput({ label, value, onChange, min, max, step, className }: NumberInputProps) {
  return (
    <TextField
      label={label}
      type="number"
      value={Number.isFinite(value) ? value : ''}
      min={min}
      max={max}
      step={step}
      onChange={(event) => onChange(event.target.valueAsNumber)}
      className={className}
    />
  );
}

interface SelectProps<Value extends string> {
  label: string;
  value: Value;
  options: readonly { value: Value; label: string }[];
  onChange: (value: Value) => void;
  className?: string;
  /** Named for assistive technology only, where its neighbour says what it is. */
  hideLabel?: boolean;
}

export function Select<Value extends string>({
  label,
  value,
  options,
  onChange,
  className,
  hideLabel = false,
}: SelectProps<Value>) {
  const select = <KitSelect label={label} value={value} options={options} onChange={onChange} fullWidth />;
  if (hideLabel) return <div className={className}>{select}</div>;
  return (
    <Labelled label={label} className={className}>
      {select}
    </Labelled>
  );
}

export function Checkbox({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return <KitCheckbox label={label} hint={hint} checked={checked} onChange={(event) => onChange(event.target.checked)} />;
}

interface LocalizedFieldProps {
  label: string;
  value: LocalizedText | null | undefined;
  onChange: (value: LocalizedText) => void;
  /** A text area (lesson text, in Markdown) instead of a one-line input. */
  multiline?: boolean;
  hint?: string;
  /** What is usually written here, shown in an empty field. */
  placeholder?: string;
}

/**
 * One text of the course, in the language the author is writing in (see
 * `LanguageBar`); when comparing, in every language side by side. The text's `$key`
 * is passed through untouched: it is how the server recognises an existing text when
 * the draft is saved.
 */
export function LocalizedField({ label, value, onChange, multiline, hint, placeholder }: LocalizedFieldProps) {
  const { locales, defaultLocale } = useEditorEnv();
  const language = useEditLanguage();
  const texts = value?.$t ?? {};
  const shown = !language || language.compare || locales.length < 2 ? locales : [language.locale];

  const set = (locale: string, text: string) => {
    const complete = Object.fromEntries(locales.map((code) => [code, texts[code] ?? '']));
    onChange({ ...value, $t: { ...complete, [locale]: text } });
  };

  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-semibold text-ink">{label}</legend>
      <div className="space-y-2">
        {shown.map((locale) => {
          // Each language's field is named for assistive technology; the code beside it says it on screen.
          const name = `${label} (${locale.toUpperCase()})`;
          return (
            <div key={locale} className="flex items-start gap-2">
              <span
                aria-hidden
                title={locale === defaultLocale ? name : undefined}
                className={cn(
                  'mt-3 w-9 shrink-0 rounded-md px-1 py-0.5 text-center text-xs font-semibold uppercase',
                  locale === defaultLocale ? 'bg-brand-soft text-brand' : 'bg-sunken text-muted',
                )}
              >
                {locale}
              </span>
              {multiline ? (
                <TextArea
                  label={name}
                  hideLabel
                  lang={locale}
                  rows={4}
                  placeholder={placeholder}
                  value={texts[locale] ?? ''}
                  onChange={(event) => set(locale, event.target.value)}
                  className="flex-1"
                />
              ) : (
                <TextField
                  label={name}
                  hideLabel
                  lang={locale}
                  type="text"
                  placeholder={placeholder}
                  value={texts[locale] ?? ''}
                  onChange={(event) => set(locale, event.target.value)}
                  className="flex-1"
                />
              )}
            </div>
          );
        })}
      </div>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </fieldset>
  );
}

const nameOf = (locale: string) => LOCALE_NAMES[locale as Locale] ?? locale.toUpperCase();

/**
 * The language the author writes in, for a course with several. Each language says
 * how many texts of the draft are still empty in it: what is left to translate.
 */
export function LanguageBar({ draft }: { draft: unknown }) {
  const { t } = useTranslation('admin');
  const env = useOptionalEditorEnv();
  const language = useEditLanguage();
  if (!env || !language || env.locales.length < 2) return null;
  const tab =
    'inline-flex h-9 items-center gap-2 rounded-md px-3 text-sm hover:bg-sunken aria-pressed:bg-brand-soft aria-pressed:font-medium aria-pressed:text-brand';
  return (
    <div role="group" aria-label={t('language.label')} className="mb-5 flex flex-wrap items-center gap-3">
      <span aria-hidden className="text-sm font-semibold">
        {t('language.label')}
      </span>
      <span className="inline-flex flex-wrap gap-0.5 rounded-lg border border-line bg-surface p-0.5">
        {env.locales.map((locale) => {
          const missing = missingTexts(draft, locale);
          return (
            <button
              key={locale}
              type="button"
              aria-pressed={!language.compare && language.locale === locale}
              onClick={() => {
                language.setLocale(locale);
                language.setCompare(false);
              }}
              className={tab}
            >
              {nameOf(locale)}
              {missing > 0 ? ' ' : null}
              {missing > 0 ? (
                <span className={cn('text-xs', locale === env.defaultLocale ? 'text-bad' : 'text-warn')}>
                  {t('language.missing', { count: missing })}
                </span>
              ) : null}
            </button>
          );
        })}
      </span>
      <button
        type="button"
        aria-pressed={language.compare}
        onClick={() => language.setCompare(!language.compare)}
        className={cn(tab, 'border border-line bg-surface')}
      >
        {t('language.compare')}
      </button>
    </div>
  );
}

/**
 * Settings most authors never need, folded away: identifiers, JSON, fine-tuning.
 * Folded, it says in a few words what they are set to. `open` unfolds it from
 * outside, when something in it needs attention.
 */
export function MoreSettings({
  summary,
  open,
  children,
}: {
  summary?: string;
  open?: boolean;
  children: ReactNode;
}) {
  const { t } = useTranslation('admin');
  const id = useId();
  const [unfolded, setUnfolded] = useState(false);
  const shown = unfolded || Boolean(open);
  return (
    <div className="rounded-xl border border-dashed border-line">
      <button
        type="button"
        aria-expanded={shown}
        aria-controls={id}
        onClick={() => setUnfolded(!shown)}
        className="flex w-full min-w-0 items-center gap-2 rounded-xl px-3 py-2 text-left text-sm hover:bg-sunken"
      >
        <span aria-hidden className="text-muted">
          {shown ? '▾' : '▸'}
        </span>
        <span className="shrink-0 font-medium">{t('more.title')}</span>
        {summary && !shown ? (
          <span aria-hidden className="min-w-0 truncate text-muted">
            · {summary}
          </span>
        ) : null}
      </button>
      {shown ? (
        <div id={id} className="space-y-3 border-t border-dashed border-line p-3">
          {children}
        </div>
      ) : null}
    </div>
  );
}

/**
 * A part of a form under a heading that folds it: what is being worked on stays in
 * view, the rest says in a few words what it holds. A part that cannot be used now
 * (`disabled`) stays folded.
 */
export function Foldable({
  label,
  summary,
  disabled = false,
  className,
  children,
}: {
  label: string;
  /** Said beside the heading while folded. */
  summary?: string | undefined;
  disabled?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(true);
  const shown = open && !disabled;
  return (
    <fieldset className={cn(className, disabled && 'opacity-60')}>
      <legend className="mb-1.5 w-full">
        <button
          type="button"
          aria-expanded={shown}
          aria-controls={id}
          disabled={disabled}
          onClick={() => setOpen(!open)}
          className="flex w-full min-w-0 items-center gap-2 text-left text-sm font-semibold text-ink disabled:cursor-not-allowed"
        >
          <span aria-hidden className="text-muted">
            {shown ? '▾' : '▸'}
          </span>
          <span className="shrink-0">{label}</span>
          {!shown && summary ? (
            <span aria-hidden className="min-w-0 truncate font-normal text-muted">
              · {summary}
            </span>
          ) : null}
        </button>
      </legend>
      {shown ? <div id={id}>{children}</div> : null}
    </fieldset>
  );
}

export interface Choice<Value extends string> {
  value: Value;
  label: string;
  /** One line on what choosing it means. */
  hint?: string;
}

/**
 * A choice among a few options, each explained in a line: radio buttons drawn as
 * cards. Options may come in groups with a heading of their own.
 */
export function ChoiceCards<Value extends string>({
  label,
  value,
  groups,
  onChange,
  disabled = false,
  hint,
}: {
  label: string;
  /** Empty: nothing chosen. */
  value: Value | '';
  groups: readonly { title?: string; options: readonly Choice<Value>[] }[];
  onChange: (value: Value) => void;
  /** Not to be chosen now; `hint` says why. */
  disabled?: boolean;
  hint?: string;
}) {
  const name = useId();
  const chosen = groups.flatMap((group) => group.options).find((option) => option.value === value);
  return (
    <Foldable label={label} disabled={disabled} summary={disabled ? hint : chosen?.label}>
      <div className="space-y-3">
        {groups.map((group, index) => (
          <div key={group.title ?? index}>
            {group.title ? (
              <p aria-hidden className="mb-1 text-xs font-semibold tracking-wide text-muted uppercase">
                {group.title}
              </p>
            ) : null}
            <div className="grid gap-2 sm:grid-cols-2">
              {group.options.map((option) => {
                const checked = option.value === value;
                return (
                  <Radio
                    key={option.value}
                    name={name}
                    value={option.value}
                    checked={checked}
                    onChange={() => onChange(option.value)}
                    label={option.label}
                    hint={option.hint}
                    className={cn(
                      'rounded-xl border p-3',
                      checked ? 'border-brand bg-brand-soft' : 'border-line',
                      !disabled && !checked && 'hover:bg-sunken',
                    )}
                  />
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </Foldable>
  );
}

/**
 * Things to add, as cards that say what each one is. A card is named by its label
 * alone; its line of explanation is its description.
 */
export function AddCards({
  label,
  actions,
}: {
  label: string;
  actions: readonly { key: string; label: string; hint?: string; onClick: () => void }[];
}) {
  const id = useId();
  return (
    <div>
      <p className="mb-1.5 text-sm text-muted">{label}</p>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {actions.map((action) => (
          <button
            key={action.key}
            type="button"
            aria-label={action.label}
            aria-describedby={action.hint ? `${id}-${action.key}` : undefined}
            onClick={action.onClick}
            className="rounded-xl border border-dashed border-line px-3 py-2 text-left hover:border-brand hover:bg-brand-soft"
          >
            <span aria-hidden className="block text-sm font-semibold text-brand">
              + {action.label}
            </span>
            {action.hint ? (
              <span id={`${id}-${action.key}`} className="block text-xs text-muted">
                {action.hint}
              </span>
            ) : null}
          </button>
        ))}
      </div>
    </div>
  );
}

interface JsonFieldProps {
  label: string;
  value: unknown;
  onChange: (value: unknown) => void;
  hint?: string;
  rows?: number;
}

const pretty = (value: unknown) => JSON.stringify(value, null, 2) ?? '';

function parse(text: string): { ok: true; value: unknown } | { ok: false; message: string } {
  try {
    return { ok: true, value: JSON.parse(text) };
  } catch (error) {
    return { ok: false, message: error instanceof Error ? error.message : String(error) };
  }
}

/**
 * Edits a piece of a draft as JSON: music data and exercise settings, whose shapes
 * are too varied for forms. Only text that parses is passed on; while it does not,
 * the draft keeps the last valid value and the editor refuses to save.
 */
export function JsonField({ label, value, onChange, hint, rows = 6 }: JsonFieldProps) {
  const { t } = useTranslation('admin');
  const id = useId();
  const report = useReportValidity();
  const current = pretty(value);
  const [state, setState] = useState({ text: current, shown: current });

  // The value was replaced from outside (a template was applied, the draft reloaded):
  // show it, unless it is simply what the text in the box already says.
  if (state.shown !== current) {
    const typed = parse(state.text);
    const same = typed.ok && pretty(typed.value) === current;
    setState({ text: same ? state.text : current, shown: current });
  }

  const parsed = parse(state.text);
  const error = parsed.ok ? null : parsed.message;

  useEffect(() => {
    report(id, error === null);
    return () => report(id, true);
  }, [report, id, error]);

  return (
    <div>
      <TextArea
        id={id}
        label={label}
        hint={hint}
        value={state.text}
        rows={rows}
        spellCheck={false}
        monospace
        invalid={error !== null}
        onChange={(event) => {
          const text = event.target.value;
          setState((previous) => ({ ...previous, text }));
          const next = parse(text);
          if (next.ok) onChange(next.value);
        }}
      />
      {error ? (
        <p role="alert" className="mt-1 text-xs text-bad">
          {t('status.invalidJson', { message: error })}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Which items of a list are unfolded, by position: at first the first one alone. Only
 * unfolded items are drawn in full, so a long list stays short; the author opens what
 * they work on. Reordering changes positions: `reset` then folds everything, rather than
 * unfold the wrong item.
 */
export function useFolding(first: readonly number[] = [0]) {
  const [open, setOpen] = useState<ReadonlySet<number>>(() => new Set(first));
  return {
    isOpen: (index: number) => open.has(index),
    toggle: (index: number) =>
      setOpen((current) => {
        const next = new Set(current);
        if (!next.delete(index)) next.add(index);
        return next;
      }),
    only: (index: number) => setOpen(new Set([index])),
    reset: () => setOpen(new Set()),
  };
}

/** Move up, move down and remove: the controls of an item in an ordered list. */
export function ItemControls({
  name,
  index,
  count,
  onMove,
  onRemove,
}: {
  /** What the item is called, for the buttons' accessible names. */
  name: string;
  index: number;
  count: number;
  onMove: (delta: number) => void;
  onRemove?: () => void;
}) {
  const { t } = useTranslation('admin');
  const button =
    'inline-flex size-8 items-center justify-center rounded-lg border border-line bg-surface text-sm hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40';
  return (
    <span className="flex shrink-0 gap-1">
      <button
        type="button"
        className={button}
        disabled={index === 0}
        aria-label={t('actions.up', { name })}
        title={t('actions.up', { name })}
        onClick={() => onMove(-1)}
      >
        ↑
      </button>
      <button
        type="button"
        className={button}
        disabled={index === count - 1}
        aria-label={t('actions.down', { name })}
        title={t('actions.down', { name })}
        onClick={() => onMove(1)}
      >
        ↓
      </button>
      {onRemove ? (
        <button
          type="button"
          className={cn(button, 'text-bad')}
          aria-label={t('actions.remove', { name })}
          title={t('actions.remove', { name })}
          onClick={onRemove}
        >
          ✕
        </button>
      ) : null}
    </span>
  );
}
