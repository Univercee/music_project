import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';

import { useOpenDevSessionMutation } from '@/shared/api/endpoints';
import { partHere } from '@/shared/lib/site';
import { ApiError } from '@/shared/ui/ApiError';
import { Alert, Card, PageTitle, Spinner } from '@/shared/ui/primitives';
import { Icon, type IconName } from '@/shared/ui/shell';

interface Tool {
  id: string;
  /** Where the gateway serves it, at the host of the developers. */
  path: string;
  icon: IconName;
  /** Served by the application itself, so it is there at one address too. */
  always?: boolean;
}

/** What a developer reads. Each is behind the gateway's check of who is asking. */
export const TOOLS: Tool[] = [
  { id: 'grafana', path: '/grafana/', icon: 'overview' },
  { id: 'prometheus', path: '/prometheus/', icon: 'timer' },
  { id: 'alertmanager', path: '/alertmanager/', icon: 'verified' },
  { id: 'docs', path: '/docs/', icon: 'library' },
  { id: 'storybook', path: '/storybook/', icon: 'palette' },
  { id: 'api', path: '/api/docs', icon: 'tune', always: true },
];

/**
 * `/portal`: the way to the tools of those who run the installation.
 *
 * The tools are not pages of the application: they are let through by the gateway,
 * which asks for a cookie of this host. Opening this page asks the server for that
 * cookie, for an account that may have it; the links work once it is set.
 */
export function PortalPage() {
  const { t } = useTranslation(['portal', 'common']);
  const [open, session] = useOpenDevSessionMutation();
  // At one address there is no gateway in front of the tools, and nothing to open.
  const served = partHere() !== null;

  useEffect(() => {
    if (served) void open();
  }, [open, served]);

  const tools = TOOLS.filter((tool) => served || tool.always);
  const ready = !served || session.isSuccess;

  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      {served ? null : <Alert>{t('oneAddress')}</Alert>}
      <ApiError error={session.error} />
      {served && session.isLoading ? <Spinner label={t('common:loading')} /> : null}
      {ready ? (
        <ul className="mt-4 grid gap-4 sm:grid-cols-2">
          {tools.map((tool) => (
            <li key={tool.id}>
              <a href={tool.path} className="block h-full rounded-3xl hover:shadow-md">
                <Card className="flex h-full items-start gap-4">
                  <Icon name={tool.icon} size={24} />
                  <span>
                    <span className="block font-semibold">{t(`tools.${tool.id}.name`)}</span>
                    <span className="block text-sm text-muted">{t(`tools.${tool.id}.about`)}</span>
                  </span>
                </Card>
              </a>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}
