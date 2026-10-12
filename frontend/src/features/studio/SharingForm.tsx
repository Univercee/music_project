import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { AccessPanel } from '@/features/teaching/AccessPanel';
import {
  useGetGrantsQuery,
  useListStudentsQuery,
  useSetGrantsMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { Publication, PublicationIn } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Card } from '@/shared/ui/primitives';

import { PublicationPanel, type PublicationChoice } from './PublicationPanel';

interface SharingFormProps {
  kind: 'course' | 'lesson';
  /** The address of the course, or of the lesson that stands alone. */
  id: string;
  publication: Publication;
  /** Ask the server to change what is given; resolves when it has answered. */
  publish: (change: PublicationIn) => Promise<unknown>;
}

/** What the author has changed on screen and not saved. Absent: as the server has it. */
type Draft = Partial<PublicationChoice & { studentIds: string[] }>;

type Outcome = { status: 'idle' | 'saving' | 'saved' } | { status: 'failed'; message: string };

const failed = (result: unknown): result is { error: unknown } =>
  typeof result === 'object' && result !== null && 'error' in result;

const sameSet = (one: string[], other: string[]) =>
  one.length === other.length && one.every((item) => other.includes(item));

/**
 * Who can see a course or a standalone lesson, and which students may open it
 * while it is private. The author sets all of it on screen, and nothing reaches
 * anybody until they save: a tick or a switch made by mistake changes nothing.
 */
export function SharingForm({ kind, id, publication, publish }: SharingFormProps) {
  const { t } = useTranslation(['admin', 'common']);
  const students = useListStudentsQuery();
  const grants = useGetGrantsQuery({ kind, id });
  const [setGrants] = useSetGrantsMutation();
  const [draft, setDraft] = useState<Draft>({});
  const [outcome, setOutcome] = useState<Outcome>({ status: 'idle' });

  const saved = {
    visibility: publication.visibility,
    archived: publication.archived,
    studentIds: grants.data?.studentIds ?? [],
  };
  const current = { ...saved, ...draft };
  const visibilityChanged = current.visibility !== saved.visibility;
  const archivedChanged = current.archived !== saved.archived;
  // Access is a matter of private content: what is public is open to everyone.
  const grantsChanged =
    current.visibility === 'private' && !sameSet(current.studentIds, saved.studentIds);
  const dirty = visibilityChanged || archivedChanged || grantsChanged;
  const saving = outcome.status === 'saving';

  const change = (next: Draft) => {
    setDraft({ ...draft, ...next });
    setOutcome({ status: 'idle' });
  };

  const save = async () => {
    setOutcome({ status: 'saving' });
    if (visibilityChanged || archivedChanged) {
      const body: PublicationIn = {};
      if (visibilityChanged) body.visibility = current.visibility;
      if (archivedChanged) body.archived = current.archived;
      if (failed(await publish(body))) {
        setOutcome({ status: 'failed', message: t('publication.failed') });
        return;
      }
    }
    if (grantsChanged) {
      const result = await setGrants({ kind, id, studentIds: current.studentIds });
      if (failed(result)) {
        const code = errorCode(result.error) ?? 'unknown';
        setOutcome({
          status: 'failed',
          message: t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') }),
        });
        return;
      }
    }
    // The draft stays: it now says what the server says, so nothing is left to save.
    setOutcome({ status: 'saved' });
  };

  return (
    <Card className="space-y-4" role="region" aria-label={t('publication.title')}>
      <h2 className="text-lg font-semibold">{t('publication.title')}</h2>
      <PublicationPanel
        publication={publication}
        value={{ visibility: current.visibility, archived: current.archived }}
        onChange={change}
        disabled={saving}
      />
      {current.visibility === 'private' && students.data && grants.data ? (
        <AccessPanel
          students={students.data}
          value={current.studentIds}
          onChange={(studentIds) => change({ studentIds })}
          disabled={saving}
        />
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={!dirty || saving} onClick={() => void save()}>
          {t('publication.save')}
        </Button>
        {dirty ? (
          <Button
            variant="ghost"
            disabled={saving}
            onClick={() => {
              setDraft({});
              setOutcome({ status: 'idle' });
            }}
          >
            {t('publication.cancel')}
          </Button>
        ) : null}
        <p role="status" className="text-sm text-muted">
          {dirty && !saving
            ? t('publication.unsaved')
            : outcome.status === 'saved'
              ? t('publication.saved')
              : null}
        </p>
      </div>
      {outcome.status === 'failed' ? (
        <Alert tone="bad" live>
          {outcome.message}
        </Alert>
      ) : null}
    </Card>
  );
}
