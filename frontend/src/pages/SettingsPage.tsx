import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { LanguageSwitcher } from '@/features/settings/LanguageSwitcher';
import { LatencyCalibration } from '@/features/settings/LatencyCalibration';
import { Security } from '@/features/settings/Security';
import {
  noteNamingChanged,
  selectSettings,
  termHintsChanged,
  volumeChanged,
} from '@/features/settings/settingsSlice';
import { MyTeachers } from '@/features/teaching/MyTeachers';
import { STUDENTS } from '@/shared/lib/roles';
import type { NoteNaming } from '@/music/i18n/format';
import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { selectRole, selectUser } from '@/shared/api/sessionSlice';
import { useAppDispatch } from '@/shared/lib/hooks';
import { Card, PageTitle, Radio, Slider, Toggle } from '@/shared/ui/primitives';

const NAMING_OPTIONS: (NoteNaming | 'auto')[] = ['auto', 'letters', 'solfege'];

export function SettingsPage() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const settings = useSelector(selectSettings);
  const user = useSelector(selectUser);
  const role = useSelector(selectRole);
  const formatter = useMusicFormatter();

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
          </Card>
        ) : null}

        <Security />

        {/* Only a student has teachers of their own. */}
        {role && STUDENTS.includes(role) ? <MyTeachers /> : null}

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.language')}</h2>
          <LanguageSwitcher size="md" />
        </Card>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">{t('settings.naming.title')}</h2>
          <p className="text-sm text-muted">{t('settings.naming.help')}</p>
          <div role="radiogroup" aria-label={t('settings.naming.title')} className="space-y-2">
            {NAMING_OPTIONS.map((option) => (
              <Radio
                key={option}
                name="note-naming"
                checked={(settings.noteNaming ?? 'auto') === option}
                onChange={() => dispatch(noteNamingChanged(option === 'auto' ? null : option))}
                label={t(`settings.naming.${option}`)}
              />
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
          <Slider
            label={t('settings.volume')}
            hideLabel
            min={0}
            max={100}
            step={5}
            value={Math.round(settings.volume * 100)}
            format={(percent) => `${percent} %`}
            onChange={(percent) => dispatch(volumeChanged(percent / 100))}
            className="w-full max-w-sm"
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
