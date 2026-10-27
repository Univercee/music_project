import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useBlocker } from 'react-router';

import { useConfirm } from '@/shared/ui/confirm';
import { errorCode, errorDetails } from '@/shared/api/errors';
import type { EditorProblem, SaveOut } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { Button } from '@/shared/ui/Button';
import { Alert } from '@/shared/ui/primitives';

import { sameContent } from './draft';
import { ValidityProvider } from './EditorContext';
import { LanguageBar } from './fields';

/** What a save request resolves to: RTK Query's mutation result. */
export type SaveResult = { data: SaveOut } | { error: unknown };

interface EditorFrameProps<Draft> {
  heading: ReactNode;
  /** The version to start from: the server's, or a template for a new document. */
  source: Draft;
  /** A reason the draft cannot be sent yet, known without asking the server. */
  blocked?: (draft: Draft) => string | null;
  /** Send the draft. A dry run only checks it. */
  save: (draft: Draft, dryRun: boolean) => Promise<SaveResult>;
  /** Called after the draft has really been saved, with what the server answered. */
  onSaved?: (draft: Draft, result: SaveOut) => void;
  /**
   * The outcome of the save that created this document. It happened on another page,
   * which is gone, so it is reported here as if it had been made here.
   */
  created?: SaveOut;
  /** Fetch the server's version again, discarding local changes. */
  onReload?: () => void;
  toolbar?: ReactNode;
  children: (draft: Draft, change: (draft: Draft) => void) => ReactNode;
}

interface Report {
  tone: 'ok' | 'bad';
  message: string;
  problems: EditorProblem[];
  /** Someone else saved this document meanwhile. */
  conflict: boolean;
}

function problemsOf(error: unknown): EditorProblem[] {
  const details = errorDetails(error) as { problems?: EditorProblem[] } | undefined;
  return Array.isArray(details?.problems) ? details.problems : [];
}

/**
 * Holds a draft while it is edited and talks to the server about it.
 *
 * The draft is local state. It starts as `source` and is replaced whenever a newer
 * `source` arrives, which is what happens after a save. Problems the server finds
 * are listed with the place of each one. Leaving with unsaved changes asks first.
 */
export function EditorFrame<Draft>({
  heading,
  source,
  blocked,
  save,
  onSaved,
  created,
  onReload,
  toolbar,
  children,
}: EditorFrameProps<Draft>) {
  const { t } = useTranslation('admin');
  const [state, setState] = useState({ draft: source, source });
  if (state.source !== source) setState({ draft: source, source });
  const { draft } = state;

  const [invalidFields, setInvalidFields] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState<'save' | 'check' | null>(null);
  const [report, setReport] = useState<Report | null>(() =>
    created
      ? { tone: 'ok', message: t('status.saved'), problems: created.problems, conflict: false }
      : null,
  );
  // Set by a successful save, so that moving on from it is not treated as abandoning work.
  const [saved, setSaved] = useState<{ draft: Draft; result: SaveOut } | null>(null);

  const dirty = !sameContent(draft, source);
  const reason = blocked?.(draft) ?? null;
  const sendable = invalidFields.size === 0 && reason === null && busy === null;

  const reportValidity = useCallback((fieldId: string, valid: boolean) => {
    setInvalidFields((current) => {
      if (current.has(fieldId) !== valid) return current;
      const next = new Set(current);
      if (valid) next.delete(fieldId);
      else next.add(fieldId);
      return next;
    });
  }, []);

  const change = (next: Draft) => {
    setState((current) => ({ ...current, draft: next }));
    setSaved(null);
  };

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'save');
    // What was reported before is about an earlier version of the draft.
    setReport(null);
    const result = await save(draft, dryRun);
    setBusy(null);
    if ('data' in result) {
      setReport({
        tone: 'ok',
        message: t(dryRun ? 'status.checked' : 'status.saved'),
        problems: result.data.problems,
        conflict: false,
      });
      if (!dryRun) setSaved({ draft, result: result.data });
      return;
    }
    const code = errorCode(result.error) ?? 'failed';
    setReport({
      tone: 'bad',
      message: t(`status.${code}`, { defaultValue: t('status.failed') }),
      problems: problemsOf(result.error),
      conflict: code === 'content_changed',
    });
  };

  // Leaving with unsaved changes asks first. The router consults the guard at the
  // moment of a navigation, so it reads a ref: one that the first effect below has
  // already updated by the time the last one moves on from a save.
  const guarded = dirty && saved === null;
  const guard = useRef(guarded);
  useEffect(() => {
    guard.current = guarded;
  }, [guarded]);
  const blocker = useBlocker(useCallback(() => guard.current, []));
  const [ask, question] = useConfirm();
  const leaving = blocker.state === 'blocked';
  useEffect(() => {
    if (!leaving) return;
    ask({
      title: t('status.confirmLeave'),
      confirmLabel: t('status.leave'),
      onConfirm: () => blocker.proceed?.(),
      onCancel: () => blocker.reset?.(),
    });
    // Asked once for each time the way out is blocked, not for each new identity of
    // what the router hands over.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [leaving]);
  useEffect(() => {
    if (saved !== null) onSaved?.(saved.draft, saved.result);
    // Only a new save should trigger this, not a new callback identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [saved]);
  useEffect(() => {
    if (!guarded) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [guarded]);

  return (
    <ValidityProvider value={reportValidity}>
      {question}
      <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <h1 className="text-2xl font-bold tracking-tight">{heading}</h1>
        {toolbar}
      </header>
      <LanguageBar draft={draft} />

      {children(draft, change)}

      <div className="sticky bottom-0 z-10 mt-6 space-y-3 border-t border-line bg-canvas/95 py-4 backdrop-blur">
        {report ? (
          <Alert tone={report.tone} live title={report.message}>
            {report.conflict && onReload ? (
              <Button size="sm" variant="secondary" className="mt-2" onClick={onReload}>
                {t('actions.reload')}
              </Button>
            ) : null}
            <ProblemList problems={report.problems} />
          </Alert>
        ) : null}
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void send(false)} disabled={!sendable || !dirty}>
            {busy === 'save' ? t('actions.saving') : t('actions.save')}
          </Button>
          {/* Saving checks too: this is for trying a draft out without storing it. */}
          <Button variant="ghost" onClick={() => void send(true)} disabled={!sendable}>
            {t('actions.check')}
          </Button>
          <span
            role="status"
            className={cn('text-sm', dirty ? 'text-warn' : 'text-muted')}
            data-testid="draft-state"
          >
            {invalidFields.size > 0
              ? t('status.fixJson')
              : (reason ?? t(dirty ? 'status.unsaved' : 'status.clean'))}
          </span>
        </div>
      </div>
    </ValidityProvider>
  );
}

function ProblemList({ problems }: { problems: EditorProblem[] }) {
  const { t } = useTranslation('admin');
  if (problems.length === 0) return null;
  return (
    <ul className="mt-2 space-y-1">
      {problems.map((problem, index) => (
        <li key={index} className="flex gap-2">
          <span
            className={cn(
              'shrink-0 font-semibold',
              problem.severity === 'error' ? 'text-bad' : 'text-warn',
            )}
          >
            {t(`problems.${problem.severity}`)}
          </span>
          <span>
            <code className="text-xs">{problem.where}</code>: {problem.message}
          </span>
        </li>
      ))}
    </ul>
  );
}
