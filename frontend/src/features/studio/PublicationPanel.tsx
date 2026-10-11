import { useTranslation } from 'react-i18next';

import type { Publication, PublicationIn } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Card } from '@/shared/ui/primitives';

interface PublicationPanelProps {
  publication: Publication;
  /** Ask the server to change what is given; resolves when it has answered. */
  onChange: (change: PublicationIn) => Promise<{ error?: unknown } | unknown>;
  busy: boolean;
  failed: boolean;
}

/**
 * Who can see a course or a standalone lesson: private or public, in the hub or
 * withdrawn from it. Only the author sees and uses this.
 */
export function PublicationPanel({ publication, onChange, busy, failed }: PublicationPanelProps) {
  const { t } = useTranslation('admin');
  const isPublic = publication.visibility === 'public';

  return (
    <Card className="space-y-3" aria-label={t('publication.title')} role="region">
      <h2 className="text-lg font-semibold">{t('publication.title')}</h2>
      <p>
        <span className="font-medium" data-testid="visibility">
          {t(isPublic ? 'publication.public' : 'publication.private')}
        </span>
        <span className="block text-sm text-muted">
          {t(isPublic ? 'publication.publicHint' : 'publication.privateHint')}
        </span>
      </p>

      {publication.moderationState === 'blocked' ? (
        <Alert tone="bad" title={t('publication.blocked')}>
          {publication.moderationNote ? (
            <p className="mb-1">
              {t('publication.blockedReason', { reason: publication.moderationNote })}
            </p>
          ) : null}
          {t('publication.blockedHint')}
        </Alert>
      ) : null}
      {publication.moderationState === 'under_review' ? (
        <Alert tone="warn">{t('publication.underReview')}</Alert>
      ) : null}
      {publication.archived ? (
        <Alert tone="warn" title={t('publication.archived')}>
          {t('publication.archivedHint')}
        </Alert>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button
          variant={isPublic ? 'secondary' : 'primary'}
          disabled={busy}
          onClick={() => void onChange({ visibility: isPublic ? 'private' : 'public' })}
        >
          {t(isPublic ? 'publication.makePrivate' : 'publication.makePublic')}
        </Button>
        <Button
          variant="secondary"
          disabled={busy}
          onClick={() => void onChange({ archived: !publication.archived })}
        >
          {t(publication.archived ? 'publication.unarchive' : 'publication.archive')}
        </Button>
      </div>
      {failed ? (
        <Alert tone="bad" live>
          {t('publication.failed')}
        </Alert>
      ) : null}
    </Card>
  );
}
