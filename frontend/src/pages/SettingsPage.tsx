import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { LanguageSwitcher } from '@/features/settings/LanguageSwitcher';
import { LatencyCalibration } from '@/features/settings/LatencyCalibration';
import {
  noteNamingChanged,
  selectSettings,
  termHintsChanged,
  volumeChanged,
} from '@/features/settings/settingsSlice';
import { MyTeachers } from '@/features/teaching/MyTeachers';
import { LEARNERS } from '@/shared/lib/roles';
import type { NoteNaming } from '@/music/i18n/format';
import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { useBecomeTeacherMutation } from '@/shared/api/endpoints';
import { selectUser } from '@/shared/api/sessionSlice';
import { useAppDispatch } from '@/shared/lib/hooks';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, PageTitle, Toggle } from '@/shared/ui/primitives';

const NAMING_OPTIONS: (NoteNaming | 'auto')[] = ['auto', 'letters', 'solfege'];

export function SettingsPage() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const settings = useSelector(selectSettings);
  const user = useSelector(selectUser);
  const formatter = useMusicFormatter();
  const [becomeTeacher, teacherState] = useBecomeTeacherMutation();

  return (
    <>
      <PageTitle subtitle={user ? `${user.displayName} · ${user.email}` : null}>
        {t('settings.title')}
      </PageTitle>
      <div className="space-y-6">
        {user ? (
          <Card className="space-y-3">
            <h2 className="text-lg font-semibold">{t('settings.account.title')}</h2>
            <p>
              {t('settings.account.role', { role: t(`roles.${user.role}`) })}
            </p>
            {/* What the addresses of everything the account publishes start with. */}
            <p className="text-sm text-muted">
              {t('settings.account.handle', { handle: user.handle })}
            </p>
            {/* The one change of role an account makes by itself. */}
            {user.role !== 'student' ? null : (
              <>
                <p className="text-sm text-muted">{t('settings.account.teacherHelp')}</p>
                <Button
                  variant="secondary"
                  disabled={teacherState.isLoading}
                  onClick={() => void becomeTeacher()}
                >
                  {t('settings.account.becomeTeacher')}
                </Button>
                {teacherState.isError ? (
                  <Alert tone="bad" live>
                    {t('errors.unknown')}
                  </Alert>
                ) : null}
              </>
            )}
          </Card>
        ) : null}

        {/* Teachers of one's own are for those who learn. */}
        {user && LEARNERS.includes(user.role) ? <MyTeachers /> : null}

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.language')}</h2>
          <LanguageSwitcher size="md" />
        </Card>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.naming.title')}</h2>
          <p className="text-sm text-muted">{t('settings.naming.help')}</p>
          <div role="radiogroup" aria-label={t('settings.naming.title')} className="space-y-2">
            {NAMING_OPTIONS.map((option) => (
              <label key={option} className="flex items-center gap-3">
                <input
                  type="radio"
                  name="note-naming"
                  checked={(settings.noteNaming ?? 'auto') === option}
                  onChange={() => dispatch(noteNamingChanged(option === 'auto' ? null : option))}
                  className="size-4 accent-brand"
                />
                <span>{t(`settings.naming.${option}`)}</span>
              </label>
            ))}
          </div>
          <p className="text-sm text-muted">
            {t('settings.naming.example', {
              notes: ['C4', 'F#4', 'Bb4'].map((note) => formatter.note(note)).join(', '),
            })}
          </p>
        </Card>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.terms.title')}</h2>
          <Toggle
            label={t('settings.terms.label')}
            description={t('settings.terms.help')}
            checked={settings.termHints}
            onChange={(on) => dispatch(termHintsChanged(on))}
          />
        </Card>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.volume')}</h2>
          <input
            type="range"
            min={0}
            max={100}
            step={5}
            value={Math.round(settings.volume * 100)}
            onChange={(event) => dispatch(volumeChanged(Number(event.target.value) / 100))}
            aria-label={t('settings.volume')}
            className="w-full max-w-sm accent-brand"
          />
        </Card>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.latency.title')}</h2>
          <LatencyCalibration />
        </Card>
      </div>
    </>
  );
}
