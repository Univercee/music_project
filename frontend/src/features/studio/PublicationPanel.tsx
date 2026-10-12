import { useTranslation } from 'react-i18next';

import type { Publication } from '@/shared/api/types';
import { Alert, Checkbox, Radio } from '@/shared/ui/primitives';

/** What the author chooses here: who sees it, and whether it is withdrawn. */
export interface PublicationChoice {
  visibility: Publication['visibility'];
  archived: boolean;
}

interface PublicationPanelProps {
  /** As the server has it: what everybody else sees right now. */
  publication: Publication;
  /** As the author has set it on screen. It is theirs to save or to drop. */
  value: PublicationChoice;
  onChange: (value: PublicationChoice) => void;
  disabled?: boolean;
}

const VISIBILITIES = ['private', 'public'] as const;

/**
 * Who can see a course or a standalone lesson: private or public, in the hub or
 * withdrawn from it. It only holds a choice: nothing is sent from here, see
 * `SharingForm`.
 */
export function PublicationPanel({ publication, value, onChange, disabled }: PublicationPanelProps) {
  const { t } = useTranslation('admin');

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">
        {t('publication.now')}{' '}
        <span className="font-medium text-ink" data-testid="visibility">
          {t(`publication.${publication.visibility}`)}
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

      <fieldset disabled={disabled} className="space-y-2">
        <legend className="mb-2 text-sm font-medium">{t('publication.choose')}</legend>
        {VISIBILITIES.map((visibility) => (
          <Radio
            key={visibility}
            name="visibility"
            checked={value.visibility === visibility}
            onChange={() => onChange({ ...value, visibility })}
            label={t(`publication.${visibility}`)}
            hint={t(`publication.${visibility}Hint`)}
          />
        ))}
        <Checkbox
          checked={value.archived}
          onChange={(event) => onChange({ ...value, archived: event.target.checked })}
          label={t('publication.archiveLabel')}
        />
      </fieldset>
    </div>
  );
}
