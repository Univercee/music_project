import type { Meta, StoryObj } from '@storybook/react-vite';

import { Button } from '../Button';
import { Chip } from '../Chip';

import { DataTable, type DataColumn } from './DataTable';

interface Account {
  id: string;
  name: string;
  email: string;
  role: 'Ученик' | 'Учитель' | 'Администратор';
  blocked?: string;
}

const ACCOUNTS: Account[] = [
  { id: '1', name: 'Анна Каренина', email: 'anna@example.com', role: 'Ученик' },
  { id: '2', name: 'Борис Годунов', email: 'boris@example.com', role: 'Учитель', blocked: 'Спам в названиях уроков.' },
  { id: '3', name: 'Вера Засулич', email: 'vera@example.com', role: 'Администратор' },
];

const COLUMNS: DataColumn<Account>[] = [
  { id: 'name', header: 'Учётная запись', primary: true, cell: (row) => row.name },
  { id: 'email', header: 'Почта', cell: (row) => row.email },
  { id: 'role', header: 'Роль', cell: (row) => <Chip tone={row.role === 'Администратор' ? 'warning' : 'locked'}>{row.role}</Chip> },
  {
    id: 'action',
    header: 'Действие',
    align: 'end',
    width: '10rem',
    cell: () => (
      <Button variant="secondary" size="sm">
        Открыть
      </Button>
    ),
  },
];

// A generic component: the stories fix the row type.
const AccountsTable = DataTable<Account>;

const meta = {
  title: 'Components/DataTable',
  component: AccountsTable,
  args: {
    caption: 'Учётные записи',
    columns: COLUMNS,
    rows: ACCOUNTS,
    rowKey: (row: Account) => row.id,
  },
} satisfies Meta<typeof AccountsTable>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Dense: Story = { args: { dense: true, showCaption: true } };

/** What a row has to say beyond its columns goes under it, across the table. */
export const WithDetail: Story = {
  args: {
    detail: (row: Account) => (row.blocked ? <span>Заблокирован: {row.blocked}</span> : null),
  },
};

export const Empty: Story = { args: { rows: [], empty: 'Никого не нашлось.' } };

/** Narrower than its columns: the table scrolls inside its frame, the page does not. */
export const Narrow: Story = {
  globals: { device: 'mobile' },
  decorators: [
    (Story) => (
      <div style={{ maxWidth: 360 }}>
        <Story />
      </div>
    ),
  ],
};
