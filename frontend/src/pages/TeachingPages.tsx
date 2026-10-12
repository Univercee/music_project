import { useTranslation } from 'react-i18next';
import { Link, NavLink, useParams } from 'react-router';

import { Inbox, InboxResult } from '@/features/submissions/Inbox';
import { StudentsPanel } from '@/features/teaching/StudentsPanel';
import {
  useAcceptInviteMutation,
  useListInboxQuery,
  usePreviewInviteQuery,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, PageTitle, Spinner } from '@/shared/ui/primitives';

const tab = ({ isActive }: { isActive: boolean }) =>
  cn(
    'rounded-lg px-3 py-2 text-sm font-medium',
    isActive ? 'bg-brand-soft text-brand' : 'text-muted hover:text-ink',
  );

/** The two sides of teaching: the people, and the results they sent. */
function TeachingTabs() {
  const { t } = useTranslation('teaching');
  const lang = useContentLocale();
  const waiting = useListInboxQuery({ lang }).data?.unreviewed ?? 0;
  return (
    <nav aria-label={t('tabs.label')} className="mb-6 flex gap-1">
      <NavLink to="/teaching" end className={tab}>
        {t('tabs.students')}
      </NavLink>
      <NavLink to="/teaching/inbox" className={tab}>
        {t('tabs.inbox')}
        {waiting > 0 ? (
          <span
            className="ml-2 rounded-full bg-brand px-2 py-0.5 text-xs font-bold text-on-brand"
            aria-label={t('inbox.waiting', { count: waiting })}
          >
            {waiting}
          </span>
        ) : null}
      </NavLink>
    </nav>
  );
}

/** `/teaching`, for teachers: invitations and the students who accepted them. */
export function TeachingPage() {
  const { t } = useTranslation('teaching');
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <TeachingTabs />
      <StudentsPanel />
    </>
  );
}

/** `/teaching/inbox`: the results students sent, and those that came by themselves. */
export function InboxPage() {
  const { t } = useTranslation('teaching');
  return (
    <>
      <PageTitle subtitle={t('inbox.subtitle')}>{t('inbox.title')}</PageTitle>
      <TeachingTabs />
      <Inbox />
    </>
  );
}

/** `/teaching/inbox/:submissionId`: one received result with every answer. */
export function InboxResultPage() {
  const { t } = useTranslation('teaching');
  const { submissionId = '' } = useParams();
  return (
    <>
      <p className="mb-4">
        <Link to="/teaching/inbox" className="text-sm font-medium text-brand hover:underline">
          ← {t('inbox.title')}
        </Link>
      </p>
      <InboxResult id={submissionId} />
    </>
  );
}

/** `/join/:code`: where an invitation link leads. Says whose it is, then joins. */
export function JoinPage() {
  const { t } = useTranslation(['teaching', 'common']);
  const { code = '' } = useParams();
  const preview = usePreviewInviteQuery(code);
  const [accept, accepting] = useAcceptInviteMutation();
  const name = preview.data?.teacher.name ?? accepting.data?.name ?? '';
  const joined = preview.data?.joined || accepting.isSuccess;
  // Once joined, the invitation is spent and no longer answers: that is not a failure.
  const failure = joined ? undefined : (preview.error ?? accepting.error);

  return (
    <Card className="mx-auto max-w-md space-y-4">
      <h1 className="text-2xl font-bold">{t('join.title')}</h1>
      {failure ? (
        <Alert tone="bad" live>
          {t(`common:errors.${errorCode(failure) ?? 'unknown'}`, {
            defaultValue: t('common:errors.unknown'),
          })}
        </Alert>
      ) : !preview.data ? (
        <Spinner label={t('common:loading')} />
      ) : joined ? (
        <Alert tone="ok" live>
          {t('join.joined', { name })}
        </Alert>
      ) : (
        <>
          <p>{t('join.from', { name })}</p>
          <p className="text-sm text-muted">{t('join.what')}</p>
          <Button size="lg" disabled={accepting.isLoading} onClick={() => void accept(code)}>
            {t('join.accept')}
          </Button>
        </>
      )}
      <p>
        <Link to="/" className="font-medium text-brand hover:underline">
          {t('join.toHub')}
        </Link>
      </p>
    </Card>
  );
}
