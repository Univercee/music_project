/** The forms of the content editor: a lesson with its steps, a topic, the course. */
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type {
  DraftBlock,
  DraftCourse,
  DraftLesson,
  DraftStep,
  DraftTheoryStep,
  DraftTopic,
} from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { linkButton } from '@/shared/ui/Button';
import { Card } from '@/shared/ui/primitives';

import { BlockEditor } from './BlockEditor';
import { clone, freshId, moved, replaced, SLUG, textIn, without } from './draft';
import { useEditorEnv } from './EditorContext';
import {
  AddCards,
  ItemControls,
  LocalizedField,
  MoreSettings,
  Select,
  TextInput,
} from './fields';
import { AssessmentEditor, ItemEditor } from './ItemEditor';

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="space-y-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </Card>
  );
}

/**
 * Where a new topic or lesson will be found. Nobody types it: it is made from the
 * title when the thing is first saved, and is the same ever after, since learners'
 * progress and every link refer to it. Said before the first save only.
 */
function AddressNote({ isNew }: { isNew: boolean }) {
  const { t } = useTranslation('admin');
  return isNew ? <p className="text-sm text-muted">{t('fields.addressNew')}</p> : null;
}

// ------------------------------------------------------------------------- steps

interface StepEditorProps {
  step: DraftStep;
  onChange: (step: DraftStep) => void;
}

function TheoryBlocks({
  step,
  onChange,
}: {
  step: DraftTheoryStep;
  onChange: (step: DraftTheoryStep) => void;
}) {
  const { t } = useTranslation('admin');
  const { templates } = useEditorEnv();
  const blocks = step.blocks;
  const setBlocks = (next: DraftBlock[]) => onChange({ ...step, blocks: next });

  return (
    <div className="space-y-3">
      {blocks.map((block, index) => {
        const name = t('blocks.block', { number: index + 1, type: t(`blocks.${block.type}`) });
        return (
          <div key={index} className="rounded-xl border border-line p-4">
            <div className="mb-3 flex items-center justify-between gap-3">
              <h4 className="text-sm font-semibold">{name}</h4>
              <ItemControls
                name={name}
                index={index}
                count={blocks.length}
                onMove={(delta) => setBlocks(moved(blocks, index, delta))}
                onRemove={blocks.length > 1 ? () => setBlocks(without(blocks, index)) : undefined}
              />
            </div>
            <BlockEditor
              block={block}
              onChange={(next) => setBlocks(replaced(blocks, index, next))}
            />
          </div>
        );
      })}
      <AddCards
        label={t('blocks.add')}
        actions={Object.keys(templates.blocks).map((type) => ({
          key: type,
          label: t(`blocks.${type}`),
          hint: t(`blocks.hints.${type}`, { defaultValue: '' }) || undefined,
          onClick: () => setBlocks([...blocks, clone(templates.blocks[type]) as DraftBlock]),
        }))}
      />
    </div>
  );
}

function StepEditor({ step, onChange }: StepEditorProps) {
  const { t } = useTranslation('admin');
  const validId = SLUG.test(step.id);
  return (
    <div className="space-y-4">
      <LocalizedField
        label={t('fields.title')}
        value={step.title}
        onChange={(title) => onChange({ ...step, title })}
      />
      {step.kind === 'theory' ? (
        <TheoryBlocks step={step} onChange={onChange} />
      ) : (
        <ItemEditor item={step} onChange={onChange} />
      )}
      {/* A wrong id is the one thing here that needs the author: then it is shown. */}
      <MoreSettings summary={t('more.stepId', { id: step.id })} open={!validId}>
        <TextInput
          label={t('fields.stepId')}
          hint={t('fields.stepIdHint')}
          value={step.id}
          invalid={!validId}
          onChange={(id) => onChange({ ...step, id: id.trim().toLowerCase() })}
          className="max-w-sm"
        />
      </MoreSettings>
    </div>
  );
}

// ------------------------------------------------------------------------ lesson

interface FormProps<Draft> {
  draft: Draft;
  onChange: (draft: Draft) => void;
  isNew: boolean;
}

export function LessonForm({ draft, onChange, isNew }: FormProps<DraftLesson>) {
  const { t } = useTranslation('admin');
  const { templates } = useEditorEnv();
  const locale = useContentLocale();
  const steps = draft.steps;
  const setSteps = (next: DraftStep[]) => onChange({ ...draft, steps: next });
  // Which steps are unfolded, by position. Only those are rendered: a lesson has
  // many steps with many fields each, and an author works on one at a time.
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set());
  const toggle = (index: number) =>
    setOpen((current) => {
      const next = new Set(current);
      if (!next.delete(index)) next.add(index);
      return next;
    });

  const addStep = (kind: 'theory' | 'practice') => {
    const template = kind === 'theory' ? templates.theoryStep : templates.practiceStep;
    const id = freshId('step', steps.map((step) => step.id)); // prettier-ignore
    setSteps([...steps, { ...clone(template), id } as DraftStep]);
    setOpen(new Set([steps.length])); // show the new step, ready to be filled in
  };
  /** Reordering changes positions, so fold everything rather than unfold the wrong step. */
  const rearrange = (next: DraftStep[]) => {
    setSteps(next);
    setOpen(new Set());
  };

  return (
    <div className="space-y-6">
      <Section title={t('sections.lesson')}>
        <LocalizedField
          label={t('fields.title')}
          value={draft.title}
          onChange={(title) => onChange({ ...draft, title })}
        />
        <AddressNote isNew={isNew} />
        <LocalizedField
          label={t('fields.description')}
          value={draft.description}
          onChange={(description) => onChange({ ...draft, description })}
        />
      </Section>

      <Section title={t('sections.steps')}>
        {steps.map((step, index) => {
          const kind = t(`steps.${step.kind}`);
          const title = textIn(step.title?.$t, locale, step.id);
          const name = t('steps.step', { number: index + 1 });
          const unfolded = open.has(index);
          return (
            <div key={index} data-step={step.id} className="rounded-xl border border-line">
              <div className="flex items-center justify-between gap-3 p-4">
                <button
                  type="button"
                  aria-expanded={unfolded}
                  onClick={() => toggle(index)}
                  className="min-w-0 flex-1 text-left"
                >
                  <span aria-hidden className="mr-2 text-muted">
                    {unfolded ? '▾' : '▸'}
                  </span>
                  <span className="font-semibold">{name}.</span> <span>{title}</span>{' '}
                  <span className="text-sm text-muted">({kind})</span>
                </button>
                <ItemControls
                  name={name}
                  index={index}
                  count={steps.length}
                  onMove={(delta) => rearrange(moved(steps, index, delta))}
                  onRemove={steps.length > 1 ? () => rearrange(without(steps, index)) : undefined}
                />
              </div>
              {unfolded ? (
                <div className="border-t border-line p-4">
                  <StepEditor
                    step={step}
                    onChange={(next) => setSteps(replaced(steps, index, next))}
                  />
                </div>
              ) : null}
            </div>
          );
        })}
        <AddCards
          label={t('steps.add')}
          actions={[
            { key: 'theory', label: t('steps.addTheory'), hint: t('steps.theoryHint'), onClick: () => addStep('theory') },
            { key: 'practice', label: t('steps.addPractice'), hint: t('steps.practiceHint'), onClick: () => addStep('practice') },
          ]}
        />
      </Section>

      <Section title={t('sections.test')}>
        <AssessmentEditor
          assessment={draft.test}
          onChange={(test) => onChange({ ...draft, test })}
          includeLabel={t('fields.includeLessonPractice')}
          includeHint={t('fields.includeLessonPracticeHint')}
        />
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------- order lists

interface OrderListProps {
  ids: string[];
  /** Display name of each id; ids without one are shown as they are. */
  titles: Record<string, string>;
  onChange: (ids: string[]) => void;
  empty: string;
}

/** Reorders things that exist elsewhere (lessons of a topic, topics of the course). */
function OrderList({ ids, titles, onChange, empty }: OrderListProps) {
  if (ids.length === 0) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <ol className="space-y-2">
      {ids.map((id, index) => (
        <li
          key={id}
          className="flex items-center justify-between gap-3 rounded-xl border border-line px-4 py-2"
        >
          <span className="min-w-0">
            <span className="font-medium">{titles[id] ?? id}</span>{' '}
            <span className="text-xs text-muted">{id}</span>
          </span>
          <ItemControls
            name={titles[id] ?? id}
            index={index}
            count={ids.length}
            onMove={(delta) => onChange(moved(ids, index, delta))}
          />
        </li>
      ))}
    </ol>
  );
}

// ------------------------------------------------------------------------- topic

export function TopicForm({
  draft,
  onChange,
  isNew,
  lessonTitles,
  addLesson,
}: FormProps<DraftTopic> & {
  lessonTitles: Record<string, string>;
  /** Where a new lesson of this topic is written. Absent: the topic is not saved yet. */
  addLesson?: string;
}) {
  const { t } = useTranslation('admin');
  return (
    <div className="space-y-6">
      <Section title={t('sections.topic')}>
        <LocalizedField
          label={t('fields.title')}
          value={draft.title}
          onChange={(title) => onChange({ ...draft, title })}
        />
        <AddressNote isNew={isNew} />
        <LocalizedField
          label={t('fields.description')}
          value={draft.description}
          onChange={(description) => onChange({ ...draft, description })}
        />
      </Section>

      <Section title={t('sections.lessonOrder')}>
        <OrderList
          ids={draft.lessons ?? []}
          titles={lessonTitles}
          empty={t('tree.noLessons')}
          onChange={(lessons) => onChange({ ...draft, lessons })}
        />
        {addLesson ? (
          <Link to={addLesson} className={linkButton('secondary', 'sm')}>
            {t('tree.addLesson')}
          </Link>
        ) : null}
      </Section>

      <Section title={t('sections.check')}>
        <AssessmentEditor
          assessment={draft.check}
          onChange={(check) => onChange({ ...draft, check })}
          includeLabel={t('fields.includeTopicPractice')}
          includeHint={t('fields.includeTopicPracticeHint')}
        />
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------------ course

const UNLOCK = ['sequential', 'free'] as const;

export function CourseForm({
  draft,
  onChange,
  topicTitles,
}: Omit<FormProps<DraftCourse>, 'isNew'> & { topicTitles: Record<string, string> }) {
  const { t } = useTranslation('admin');
  return (
    <div className="space-y-6">
      <Section title={t('sections.course')}>
        <LocalizedField
          label={t('fields.title')}
          value={draft.title}
          onChange={(title) => onChange({ ...draft, title })}
        />
        <Select
          label={t('fields.unlock')}
          value={draft.unlock ?? 'sequential'}
          options={UNLOCK.map((value) => ({ value, label: t(`unlock.${value}`) }))}
          onChange={(unlock) => onChange({ ...draft, unlock })}
          className="max-w-xl"
        />
      </Section>
      <Section title={t('sections.topicOrder')}>
        <OrderList
          ids={draft.topics ?? []}
          titles={topicTitles}
          empty={t('tree.noTopics')}
          onChange={(topics) => onChange({ ...draft, topics })}
        />
      </Section>
    </div>
  );
}
