import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';

import { FeedbackForm } from '@/features/feedback/FeedbackForm';
import { FeedbackInbox } from '@/features/feedback/FeedbackInbox';
import { isOwnUrl } from '@/shared/lib/site';
import { PageTitle } from '@/shared/ui/primitives';

/**
 * `/feedback`, at every host and for anybody: a message to the team. `?from=` is the
 * page the writer came from (the foot of every page links here with it): it is sent
 * with the message, and is the way back. Only an address of the installation is taken.
 */
export function FeedbackPage() {
  const { t } = useTranslation('feedback');
  const [params] = useSearchParams();
  const asked = params.get('from') ?? '';
  const from = asked && isOwnUrl(asked) ? asked : '';
  return (
    <>
      <PageTitle subtitle={t('lead')}>{t('title')}</PageTitle>
      <FeedbackForm page={from} />
      {from ? (
        <p className="mt-6">
          <a href={from} className="text-sm font-medium text-brand hover:underline">
            {t('back')}
          </a>
        </p>
      ) : null}
    </>
  );
}

/** `/feedback/inbox`, at admin., for admins and root: what people wrote. */
export function FeedbackInboxPage() {
  const { t } = useTranslation('feedback');
  return (
    <>
      <PageTitle subtitle={t('inbox.lead')}>{t('inbox.title')}</PageTitle>
      <FeedbackInbox />
    </>
  );
}
