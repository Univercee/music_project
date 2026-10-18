/** Every component: what it renders, what it tells assistive technology, what it does. */
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import * as kit from '../index';

import { Alert } from './Alert';
import { BottomTabBar } from './BottomTabBar';
import { Button, buttonClassName } from './Button';
import { Card } from './Card';
import { Checkbox, Radio } from './Checkbox';
import { Chip } from './Chip';
import { ConfirmDialog } from './ConfirmDialog';
import { DataTable } from './DataTable';
import { Footer } from './Footer';
import { Icon, ICON_NAMES } from './Icon';
import { IconButton } from './IconButton';
import { LessonCard } from './LessonCard';
import { Meter, Progress } from './Progress';
import { ResonatorCard } from './ResonatorCard';
import { ScaleDegree } from './ScaleDegree';
import { SearchField } from './SearchField';
import { SegmentedControl } from './SegmentedControl';
import { Select } from './Select';
import { SideNav } from './SideNav';
import { Slider } from './Slider';
import { Spinner } from './Spinner';
import { TextArea } from './TextArea';
import { TextField } from './TextField';
import { ToolTile } from './ToolTile';
import { TopBar } from './TopBar';
import { Toggle } from './Toggle';
import { needlePosition, Tuner } from './Tuner';

describe('the public surface', () => {
  it('exports every component of the kit', () => {
    const names = ['Checkbox', 'Radio', 'TextArea', 'ConfirmDialog', 'DataTable', 'Footer', 'SideNav', 'Slider', 'Select', 'Alert', 'Spinner', 'TextField', 'BottomTabBar', 'Button', 'Card', 'Chip', 'Icon', 'IconButton', 'LessonCard', 'Meter', 'Progress', 'ResonatorCard', 'ScaleDegree', 'SearchField', 'SegmentedControl', 'ToolTile', 'TopBar', 'Toggle', 'Tuner'];
    for (const name of names) expect(kit, name).toHaveProperty(name);
    expect(kit.DEVICES).toEqual(['desktop', 'tablet', 'mobile']);
  });
});

describe('Icon', () => {
  it('draws every glyph', () => {
    expect(ICON_NAMES.length).toBeGreaterThanOrEqual(40);
    for (const name of ICON_NAMES) {
      const { container, unmount } = render(<Icon name={name} />);
      const svg = container.querySelector('svg')!;
      expect(svg.getAttribute('data-icon')).toBe(name);
      expect(svg.childElementCount, name).toBeGreaterThan(0);
      unmount();
    }
  });

  it('is decoration unless it is given a name', () => {
    const { container } = render(<Icon name="mic" />);
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
    render(<Icon name="mic" label="Microphone" size={32} />);
    const named = screen.getByRole('img', { name: 'Microphone' });
    expect(named).toHaveAttribute('width', '32');
    expect(named).not.toHaveAttribute('aria-hidden');
  });
});

describe('Button', () => {
  it('is a button that does not submit forms, with its label and icon', async () => {
    const onClick = vi.fn();
    const { container } = render(
      <Button icon="play-circle" onClick={onClick}>
        Start
      </Button>,
    );
    const button = screen.getByRole('button', { name: 'Start' });
    expect(button).toHaveAttribute('type', 'button');
    expect(button).toHaveAttribute('data-variant', 'primary');
    expect(container.querySelector('[data-icon="play-circle"]')).toBeInTheDocument();
    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledOnce();
  });

  it('says so when it is a toggle that is on, and only then', () => {
    render(
      <>
        <Button>Plain</Button>
        <Button variant="secondary" pressed>
          Listening
        </Button>
      </>,
    );
    expect(screen.getByRole('button', { name: 'Plain' })).not.toHaveAttribute('aria-pressed');
    expect(screen.getByRole('button', { name: 'Listening' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('does nothing while disabled', async () => {
    const onClick = vi.fn();
    render(
      <Button variant="ghost" disabled onClick={onClick}>
        Off
      </Button>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Off' }));
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe('Button sizes and the text variant', () => {
  it('marks the variant, whatever the size', () => {
    render(
      <Button variant="text" size="sm">
        Resend
      </Button>,
    );
    expect(screen.getByRole('button', { name: 'Resend' })).toHaveAttribute('data-variant', 'text');
  });
});

describe('a link drawn as a button', () => {
  it('gets exactly the classes the button has', () => {
    render(
      <>
        <Button variant="ghost" size="sm">
          Button
        </Button>
        <a href="#x" className={buttonClassName({ variant: 'ghost', size: 'sm' })}>
          Link
        </a>
      </>,
    );
    expect(screen.getByRole('link', { name: 'Link' }).className).toBe(screen.getByRole('button', { name: 'Button' }).className);
    expect(buttonClassName()).toBe(buttonClassName({ variant: 'primary', size: 'md' }));
  });
});

describe('Alert', () => {
  it('says its title and its text, and keeps quiet unless it is live', () => {
    const { rerender } = render(
      <Alert tone="danger" title="Failed">
        Try again.
      </Alert>,
    );
    expect(screen.getByText('Failed')).toBeVisible();
    expect(screen.getByText('Try again.').closest('[data-tone]')).toHaveAttribute('data-tone', 'danger');
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    rerender(<Alert live>Saved.</Alert>);
    expect(screen.getByRole('status')).toHaveTextContent('Saved.');
    expect(screen.getByRole('status')).toHaveAttribute('data-tone', 'info');
  });
});

describe('Spinner', () => {
  it('is a status that says what is being waited for', () => {
    render(<Spinner label="Loading the lesson" />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading the lesson');
  });
});

describe('TextField', () => {
  it('is named by its label and described by its hint', async () => {
    const onChange = vi.fn();
    render(<TextField label="Password" type="password" hint="At least 10 characters." onChange={onChange} />);
    const field = screen.getByLabelText('Password');
    expect(field).toHaveAttribute('type', 'password');
    expect(field).toHaveAccessibleDescription('At least 10 characters.');
    await userEvent.type(field, 'x');
    expect(onChange).toHaveBeenCalled();
  });

  it('keeps an id it is given, and has no description without a hint', () => {
    render(<TextField label="E-mail" id="mail" />);
    const field = screen.getByLabelText('E-mail');
    expect(field).toHaveAttribute('id', 'mail');
    expect(field).not.toHaveAttribute('aria-describedby');
  });
});

describe('IconButton', () => {
  it('is named by its label, since it shows no text', async () => {
    const onClick = vi.fn();
    render(<IconButton icon="play" label="Play" variant="primary" onClick={onClick} />);
    const button = screen.getByRole('button', { name: 'Play' });
    expect(button).toHaveAttribute('title', 'Play');
    await userEvent.click(button);
    expect(onClick).toHaveBeenCalledOnce();
  });
});

describe('Chip', () => {
  it('carries its meaning in text, whatever the tone', () => {
    render(
      <Chip tone="locked" icon="lock">
        Locked
      </Chip>,
    );
    const chip = screen.getByText('Locked');
    expect(chip).toHaveAttribute('data-tone', 'locked');
    expect(chip.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });
});

describe('SearchField', () => {
  it('is a named search box that reports what is typed', async () => {
    const onChange = vi.fn();
    render(<SearchField label="Scales" placeholder="Find a scale" onChange={onChange} />);
    const box = screen.getByRole('searchbox', { name: 'Scales' });
    await userEvent.type(box, 'G');
    expect(onChange).toHaveBeenCalled();
    expect(box).toHaveValue('G');
    // No voice handler: no microphone to press.
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('offers voice input when it can be handled, and nothing when disabled', async () => {
    const onVoice = vi.fn();
    const { rerender } = render(<SearchField label="Scales" onVoice={onVoice} voiceLabel="Speak" />);
    await userEvent.click(screen.getByRole('button', { name: 'Speak' }));
    expect(onVoice).toHaveBeenCalledOnce();
    rerender(<SearchField label="Scales" onVoice={onVoice} voiceLabel="Speak" disabled />);
    expect(screen.getByRole('searchbox', { name: 'Scales' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Speak' })).toBeDisabled();
  });
});

describe('Toggle', () => {
  function Setting() {
    const [on, setOn] = useState(false);
    return <Toggle label="Harmonic double" description="Adds a third" checked={on} onChange={setOn} />;
  }

  it('is a switch named by its label and described by its note', async () => {
    render(<Setting />);
    const toggle = screen.getByRole('switch', { name: 'Harmonic double' });
    expect(toggle).toHaveAccessibleDescription('Adds a third');
    expect(toggle).toHaveAttribute('aria-checked', 'false');
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-checked', 'true');
    toggle.focus();
    await userEvent.keyboard(' ');
    expect(toggle).toHaveAttribute('aria-checked', 'false');
  });

  it('does not change while disabled', async () => {
    const onChange = vi.fn();
    render(<Toggle label="Recording" checked={false} onChange={onChange} disabled />);
    await userEvent.click(screen.getByRole('switch', { name: 'Recording' }));
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe('SegmentedControl', () => {
  const options = [
    { value: 'melody', label: 'Melody' },
    { value: 'harmony', label: 'Harmony' },
    { value: 'dictation', label: 'Dictation' },
  ] as const;
  function Modes() {
    const [mode, setMode] = useState<(typeof options)[number]['value']>('melody');
    return <SegmentedControl label="Mode" options={options} value={mode} onChange={setMode} />;
  }

  it('is a radio group with one choice', async () => {
    render(<Modes />);
    const group = within(screen.getByRole('radiogroup', { name: 'Mode' }));
    expect(group.getAllByRole('radio')).toHaveLength(3);
    expect(group.getByRole('radio', { name: 'Melody' })).toBeChecked();
    await userEvent.click(group.getByRole('radio', { name: 'Dictation' }));
    expect(group.getByRole('radio', { name: 'Dictation' })).toBeChecked();
    expect(group.getByRole('radio', { name: 'Melody' })).not.toBeChecked();
  });

  it('is one stop for Tab, and the arrows move the choice, round the ends', async () => {
    render(<Modes />);
    const radio = (name: string) => screen.getByRole('radio', { name });
    expect(radio('Melody')).toHaveAttribute('tabindex', '0');
    expect(radio('Harmony')).toHaveAttribute('tabindex', '-1');
    await userEvent.tab();
    expect(radio('Melody')).toHaveFocus();
    await userEvent.keyboard('{ArrowRight}');
    expect(radio('Harmony')).toBeChecked();
    expect(radio('Harmony')).toHaveFocus();
    await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(radio('Dictation')).toBeChecked();
    await userEvent.keyboard('{ArrowDown}');
    expect(radio('Melody')).toBeChecked();
  });
});

describe('Select', () => {
  const languages = [
    { value: 'en', label: 'English', lang: 'en' },
    { value: 'ru', label: 'Русский', lang: 'ru' },
    { value: 'zh', label: '中文', lang: 'zh' },
  ] as const;
  type Language = (typeof languages)[number]['value'];
  const onChange = vi.fn<(value: Language) => void>();
  function Languages({ initial = 'en' as Language }) {
    const [value, setValue] = useState<Language>(initial);
    return (
      <Select
        label="Language"
        options={languages}
        value={value}
        onChange={(next) => {
          onChange(next);
          setValue(next);
        }}
      />
    );
  }

  it('is a closed combobox that shows the choice', () => {
    render(<Languages initial="ru" />);
    const box = screen.getByRole('combobox', { name: 'Language' });
    expect(box).toHaveTextContent('Русский');
    expect(box).toHaveAttribute('aria-expanded', 'false');
    expect(box).toHaveAttribute('aria-haspopup', 'listbox');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('opens a list of its own and takes a click on an option', async () => {
    onChange.mockClear();
    render(<Languages />);
    const box = screen.getByRole('combobox', { name: 'Language' });
    await userEvent.click(box);
    expect(box).toHaveAttribute('aria-expanded', 'true');
    const list = within(screen.getByRole('listbox', { name: 'Language' }));
    expect(list.getAllByRole('option').map((option) => option.textContent)).toEqual(['English', 'Русский', '中文']);
    expect(list.getByRole('option', { name: 'English' })).toHaveAttribute('aria-selected', 'true');
    expect(list.getByRole('option', { name: '中文' })).toHaveAttribute('lang', 'zh');

    await userEvent.click(list.getByRole('option', { name: 'Русский' }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith('ru');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(box).toHaveTextContent('Русский');
  });

  it('is worked from the keyboard: arrows move, Enter chooses, Escape gives up', async () => {
    onChange.mockClear();
    render(<Languages />);
    const box = screen.getByRole('combobox', { name: 'Language' });
    await userEvent.tab();
    expect(box).toHaveFocus();
    await userEvent.keyboard('{ArrowDown}');
    const active = () => document.getElementById(box.getAttribute('aria-activedescendant') ?? '');
    expect(active()).toHaveTextContent('English');
    await userEvent.keyboard('{ArrowDown}{ArrowDown}{ArrowDown}');
    expect(active()).toHaveTextContent('中文');
    await userEvent.keyboard('{Home}{ArrowDown}');
    expect(active()).toHaveTextContent('Русский');

    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();

    await userEvent.keyboard('{Enter}{End}{Enter}');
    expect(onChange).toHaveBeenCalledExactlyOnceWith('zh');
    expect(box).toHaveFocus();
  });

  it('keeps Escape to itself, so that what it sits in stays open', async () => {
    const onOuterEscape = vi.fn();
    render(
      <div onKeyDown={(event) => event.key === 'Escape' && onOuterEscape()}>
        <Languages />
      </div>,
    );
    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    await userEvent.keyboard('{Escape}');
    expect(onOuterEscape).not.toHaveBeenCalled();
    await userEvent.keyboard('{Escape}');
    expect(onOuterEscape).toHaveBeenCalledOnce();
  });

  it('closes on a press outside, and does not report the choice it already has', async () => {
    onChange.mockClear();
    render(
      <>
        <Languages />
        <p>Elsewhere</p>
      </>,
    );
    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    await userEvent.click(screen.getByText('Elsewhere'));
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    await userEvent.click(screen.getByRole('option', { name: 'English' }));
    expect(onChange).not.toHaveBeenCalled();
  });

  it('does not open while disabled', async () => {
    render(<Select label="Language" options={languages} value="en" onChange={() => undefined} disabled />);
    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });
});

describe('ScaleDegree', () => {
  it('shows the degree and its syllable, and says which one is chosen', async () => {
    const onClick = vi.fn();
    render(
      <>
        <ScaleDegree degree="I" syllable="Do" state="tonic" />
        <ScaleDegree degree="V" syllable="Sol" state="sung" onClick={onClick} />
      </>,
    );
    expect(screen.getByRole('button', { name: 'I Do' })).toHaveAttribute('aria-pressed', 'true');
    const fifth = screen.getByRole('button', { name: 'V Sol' });
    expect(fifth).toHaveAttribute('aria-pressed', 'false');
    expect(fifth).toHaveAttribute('data-state', 'sung');
    await userEvent.click(fifth);
    expect(onClick).toHaveBeenCalledOnce();
  });
});

describe('Progress and Meter', () => {
  it('reports its value, kept between 0 and 100', () => {
    const { rerender } = render(<Progress label="Lesson" value={35.4} />);
    const bar = screen.getByRole('progressbar', { name: 'Lesson' });
    expect(bar).toHaveAttribute('aria-valuenow', '35');
    expect(bar.firstElementChild).toHaveStyle({ width: '35.4%' });
    rerender(<Progress label="Lesson" value={140} />);
    expect(bar).toHaveAttribute('aria-valuenow', '100');
    rerender(<Progress label="Lesson" value={-5} />);
    expect(bar).toHaveAttribute('aria-valuenow', '0');
    rerender(<Progress label="Lesson" value={Number.NaN} />);
    expect(bar).toHaveAttribute('aria-valuenow', '0');
  });

  it('writes the number beside the bar, so that colour is never the only carrier', () => {
    render(<Meter label="Intervals up" value={94} tone="lavender" />);
    expect(screen.getByText('94%')).toBeVisible();
    expect(screen.getByRole('progressbar', { name: 'Intervals up' })).toHaveAttribute('aria-valuenow', '94');
  });
});

describe('Card', () => {
  it('is a plain container in one of three tones', () => {
    render(
      <Card tone="inverse" data-testid="card">
        Inside
      </Card>,
    );
    expect(screen.getByTestId('card')).toHaveAttribute('data-tone', 'inverse');
    expect(screen.getByTestId('card')).toHaveTextContent('Inside');
  });

  it('stacks its children unless told that they space themselves', () => {
    const { rerender } = render(<Card data-testid="card">Inside</Card>);
    const stacked = screen.getByTestId('card').className;
    rerender(
      <Card data-testid="card" layout="plain">
        Inside
      </Card>,
    );
    expect(screen.getByTestId('card').className).not.toBe(stacked);
  });
});

describe('TextField', () => {
  it('shows a password on request, and hides it again', async () => {
    render(<TextField label="Password" type="password" defaultValue="secret" showPasswordLabel="Show" hidePasswordLabel="Hide" />);
    const field = screen.getByLabelText('Password');
    expect(field).toHaveAttribute('type', 'password');
    await userEvent.click(screen.getByRole('button', { name: 'Show' }));
    expect(field).toHaveAttribute('type', 'text');
    expect(screen.getByRole('button', { name: 'Hide' })).toHaveAttribute('aria-pressed', 'true');
    await userEvent.click(screen.getByRole('button', { name: 'Hide' }));
    expect(field).toHaveAttribute('type', 'password');
  });

  it('has no such button when it is not a password', () => {
    render(<TextField label="E-mail" type="email" />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('says that what is typed is wrong, and may be named without showing its name', () => {
    render(<TextField label="Title (RU)" hideLabel invalid hint="Required" />);
    const field = screen.getByLabelText('Title (RU)');
    expect(field).toHaveAttribute('aria-invalid', 'true');
    expect(field).toHaveAccessibleDescription('Required');
    expect(screen.getByText('Title (RU)').className).toMatch(/hiddenLabel/);
  });
});

describe('TextArea', () => {
  it('says that what is written is wrong', () => {
    render(<TextArea label="JSON" invalid monospace />);
    expect(screen.getByLabelText('JSON')).toHaveAttribute('aria-invalid', 'true');
  });
});

describe('Slider', () => {
  it('is a named range that says its value, and gives numbers', () => {
    const onChange = vi.fn();
    render(<Slider label="Volume" value={40} step={5} format={(value) => `${value} %`} onChange={onChange} />);
    const slider = screen.getByRole('slider', { name: 'Volume' });
    expect(slider).toHaveValue('40');
    expect(slider).toHaveAttribute('aria-valuetext', '40 %');
    expect(screen.getByText('40 %')).toBeInTheDocument();
    // jsdom does not move a range with the arrows (a browser does): the value is set as they would.
    fireEvent.change(slider, { target: { value: '45' } });
    expect(onChange).toHaveBeenCalledWith(45);
  });
});

describe('Footer', () => {
  it('says whose the product is and leads from the logo to the front page', () => {
    render(<Footer brand="Kit" brandHref="https://example.com/" brandLabel="Kit, the front page" note="© 2026 Kit" />);
    const footer = screen.getByRole('contentinfo');
    expect(within(footer).getByRole('link', { name: 'Kit, the front page' })).toHaveAttribute('href', 'https://example.com/');
    expect(within(footer).getByText('© 2026 Kit')).toBeInTheDocument();
    expect(within(footer).queryByRole('navigation')).not.toBeInTheDocument();
  });

  it('lists the pages it is given, and lets the application route them', async () => {
    const onNavigate = vi.fn();
    const links = [
      { id: 'help', label: 'Help', href: '/help' },
      { id: 'terms', label: 'Terms', href: '/glossary' },
    ];
    render(<Footer brand="Kit" links={links} onNavigate={onNavigate} navLabel="Footer" actions={<button type="button">Report a problem</button>} />);
    const nav = within(screen.getByRole('navigation', { name: 'Footer' }));
    expect(nav.getByRole('link', { name: 'Terms' })).toHaveAttribute('href', '/glossary');
    await userEvent.click(nav.getByRole('link', { name: 'Help' }));
    expect(onNavigate).toHaveBeenCalledWith('help');
    expect(screen.getByRole('button', { name: 'Report a problem' })).toBeInTheDocument();
    // Without a link to follow, the logo is only the name.
    expect(screen.queryByRole('link', { name: /Kit/ })).not.toBeInTheDocument();
  });
});

describe('TopBar', () => {
  const links = [
    { id: 'overview', label: 'Overview' },
    { id: 'scales', label: 'Scales' },
    { id: 'dictation', label: 'Dictation', href: '/dictation' },
  ];

  it('is a header with a named navigation that marks the current section', async () => {
    const onNavigate = vi.fn();
    render(<TopBar brand="Harmonic Solfeggio" links={links} activeId="scales" onNavigate={onNavigate} navLabel="Main" pitch="A4 = 440 Hz" />);
    const nav = within(screen.getByRole('navigation', { name: 'Main' }));
    expect(nav.getAllByRole('link')).toHaveLength(3);
    expect(nav.getByRole('link', { name: 'Scales' })).toHaveAttribute('aria-current', 'page');
    expect(nav.getByRole('link', { name: 'Overview' })).not.toHaveAttribute('aria-current');
    expect(nav.getByRole('link', { name: 'Dictation' })).toHaveAttribute('href', '/dictation');
    expect(screen.getByText('A4 = 440 Hz')).toBeInTheDocument();
    await userEvent.click(nav.getByRole('link', { name: 'Overview' }));
    expect(onNavigate).toHaveBeenCalledWith('overview');
  });

  it('shows the settings button only when there is something for it to do', async () => {
    const onMenu = vi.fn();
    const onAccount = vi.fn();
    const { rerender } = render(<TopBar brand="Kit" links={links} activeId="overview" accountLabel="Profile" onAccount={onAccount} />);
    expect(screen.queryByRole('button', { name: 'Settings' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Profile' }));
    expect(onAccount).toHaveBeenCalledOnce();
    rerender(<TopBar brand="Kit" links={links} activeId="overview" onMenu={onMenu} menuLabel="Tune" />);
    await userEvent.click(screen.getByRole('button', { name: 'Tune' }));
    expect(onMenu).toHaveBeenCalledOnce();
  });

  it('has a place for the application\'s own controls', () => {
    render(<TopBar brand="Kit" links={links} activeId="overview" actions={<button type="button">Sign out</button>} />);
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
  });

  it('has no avatar when there is no account to show', () => {
    render(<TopBar brand="Kit" links={[]} activeId="" account={false} actions={<button type="button">English</button>} />);
    expect(screen.queryByRole('button', { name: 'Account' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'English' })).toBeInTheDocument();
  });

  it('says whether its menus are open, and shows the menu icon it is given', () => {
    const { container } = render(<TopBar brand="Kit" links={links} activeId="overview" onMenu={() => undefined} menuLabel="More" menuIcon="menu" menuOpen accountOpen={false} />);
    expect(screen.getByRole('button', { name: 'More' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('button', { name: 'Account' })).toHaveAttribute('aria-expanded', 'false');
    expect(container.querySelector('[data-icon="menu"]')).toBeInTheDocument();
  });

  it('has no navigation at all when there are no sections to go to', () => {
    render(<TopBar brand="Kit" links={[]} activeId="" />);
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    expect(screen.getAllByText('Kit').length).toBeGreaterThan(0);
  });

  it('leaves links alone when nobody handles navigation', () => {
    render(<TopBar brand="Kit" links={links} activeId="overview" />);
    expect(screen.getByRole('link', { name: 'Scales' })).toHaveAttribute('href', '#scales');
  });

  it('leads from the logo to the front page when it is given one', () => {
    const { rerender } = render(<TopBar brand="Kit" links={[]} activeId="" />);
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    rerender(<TopBar brand="Kit" brandHref="https://example.com/" brandLabel="Kit, the front page" links={[]} activeId="" />);
    // The logo on a desktop and the section that stands in for it on a phone.
    const home = screen.getAllByRole('link', { name: 'Kit, the front page' });
    expect(home).toHaveLength(2);
    for (const link of home) expect(link).toHaveAttribute('href', 'https://example.com/');
  });
});

describe('TopBar without links', () => {
  it('names the section it is given, for a page whose navigation is beside it', () => {
    render(<TopBar brand="Kit" links={[]} activeId="" title="Moderation" />);
    expect(screen.getByText('Moderation')).toBeInTheDocument();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
  });
});

describe('Checkbox and Radio', () => {
  it('are the controls of the browser, named by their label and what it says under it', async () => {
    const onChange = vi.fn();
    render(<Checkbox label="Archive" hint="Withdraw it from everyone." onChange={onChange} />);
    const box = screen.getByRole('checkbox', { name: /Archive/ });
    expect(box).toHaveAccessibleName(/^Archive\s*Withdraw it from everyone\.$/);
    // The whole line is the target, not the box alone.
    await userEvent.click(screen.getByText('Withdraw it from everyone.'));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(box).toBeChecked();
  });

  it('leave a disabled choice alone', async () => {
    const onChange = vi.fn();
    render(<Checkbox label="Archive" disabled onChange={onChange} />);
    await userEvent.click(screen.getByText('Archive'));
    expect(onChange).not.toHaveBeenCalled();
  });

  it('pick one of a group that shares a name', async () => {
    render(
      <>
        <Radio name="v" label="Private" defaultChecked />
        <Radio name="v" label="Public" />
      </>,
    );
    await userEvent.click(screen.getByRole('radio', { name: 'Public' }));
    expect(screen.getByRole('radio', { name: 'Public' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'Private' })).not.toBeChecked();
  });
});

describe('TextArea', () => {
  it('is a text box named by its label and described by its hint', async () => {
    const onChange = vi.fn();
    render(<TextArea label="Reason" hint="The moderator reads it." rows={4} onChange={onChange} />);
    const field = screen.getByRole('textbox', { name: 'Reason' });
    expect(field).toHaveAccessibleDescription('The moderator reads it.');
    expect(field).toHaveAttribute('rows', '4');
    await userEvent.type(field, 'Spam');
    expect(field).toHaveValue('Spam');
    expect(onChange).toHaveBeenCalled();
  });
});

describe('ConfirmDialog', () => {
  function Asked({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>
          Remove
        </button>
        <ConfirmDialog
          open={open}
          title="Remove Anna?"
          confirmLabel="Remove her"
          cancelLabel="Cancel"
          onConfirm={() => {
            onConfirm();
            setOpen(false);
          }}
          onCancel={() => {
            onCancel();
            setOpen(false);
          }}
        >
          She loses access.
        </ConfirmDialog>
      </>
    );
  }
  const ask = async () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<Asked onConfirm={onConfirm} onCancel={onCancel} />);
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Remove' }));
    return { onConfirm, onCancel, dialog: screen.getByRole('alertdialog', { name: 'Remove Anna?' }) };
  };

  it('asks over the page, starting on the way out, and says what follows', async () => {
    const { dialog } = await ask();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog).toHaveAccessibleDescription('She loses access.');
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toHaveFocus();
  });

  it('does it on yes, and gives the focus back', async () => {
    const { onConfirm, onCancel, dialog } = await ask();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Remove her' }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onCancel).not.toHaveBeenCalled();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Remove' })).toHaveFocus();
  });

  it('takes Escape and a press beside it for no', async () => {
    const first = await ask();
    await userEvent.keyboard('{Escape}');
    expect(first.onCancel).toHaveBeenCalledTimes(1);
    expect(first.onConfirm).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Remove' }));
    await userEvent.click(screen.getByRole('alertdialog').parentElement!);
    expect(first.onCancel).toHaveBeenCalledTimes(2);
  });

  it('keeps Tab inside', async () => {
    const { dialog } = await ask();
    await userEvent.tab();
    expect(within(dialog).getByRole('button', { name: 'Remove her' })).toHaveFocus();
    await userEvent.tab();
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toHaveFocus();
    await userEvent.tab({ shift: true });
    expect(within(dialog).getByRole('button', { name: 'Remove her' })).toHaveFocus();
  });
});

describe('SideNav', () => {
  const items = [
    { id: 'accounts', label: 'Accounts', icon: 'lock' as const },
    { id: 'cases', label: 'Moderation', icon: 'verified' as const, badge: '3' },
  ];

  it('is a named navigation: a list of links, the current one marked', async () => {
    const onSelect = vi.fn();
    render(<SideNav label="Panel" heading="Administrator" footer="v1" items={items} activeId="cases" onSelect={onSelect} />);
    const nav = within(screen.getByRole('navigation', { name: 'Panel' }));
    expect(nav.getAllByRole('listitem')).toHaveLength(2);
    expect(nav.getByRole('link', { name: /Moderation/ })).toHaveAttribute('aria-current', 'page');
    expect(nav.getByRole('link', { name: 'Accounts' })).not.toHaveAttribute('aria-current');
    expect(nav.getByText('Administrator')).toBeVisible();
    expect(nav.getByText('3')).toBeVisible();
    expect(nav.getByText('v1')).toBeVisible();
    await userEvent.click(nav.getByRole('link', { name: 'Accounts' }));
    expect(onSelect).toHaveBeenCalledWith('accounts');
  });

  it('leaves links to the browser when nobody handles them', () => {
    render(<SideNav items={[{ ...items[0]!, href: '/access' }, items[1]!]} activeId="" />);
    expect(screen.getByRole('link', { name: 'Accounts' })).toHaveAttribute('href', '/access');
    expect(screen.getByRole('link', { name: /Moderation/ })).toHaveAttribute('href', '#cases');
  });
});

describe('DataTable', () => {
  interface Row {
    id: string;
    name: string;
    email: string;
    note?: string;
  }
  const rows: Row[] = [
    { id: 'a', name: 'Anna', email: 'anna@example.com' },
    { id: 'b', name: 'Boris', email: 'boris@example.com', note: 'Blocked for spam' },
  ];
  const columns = [
    { id: 'name', header: 'Account', primary: true, cell: (row: Row) => row.name },
    { id: 'email', header: 'E-mail', cell: (row: Row) => row.email },
    { id: 'n', header: 'Count', align: 'end' as const, width: '6rem', cell: () => 1 },
  ];

  it('is a table with its name, column headers and a header for each row', () => {
    render(<DataTable caption="Accounts" columns={columns} rows={rows} rowKey={(row) => row.id} />);
    const table = within(screen.getByRole('table', { name: 'Accounts' }));
    expect(table.getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual(['Account', 'E-mail', 'Count']);
    expect(table.getAllByRole('rowheader').map((cell) => cell.textContent)).toEqual(['Anna', 'Boris']);
    expect(table.getByRole('row', { name: /Anna anna@example.com 1/ })).toBeInTheDocument();
    expect(table.getByRole('columnheader', { name: 'Count' }).style.width).toBe('6rem');
  });

  it('scrolls inside a region that the keyboard can reach', () => {
    render(<DataTable caption="Accounts" columns={columns} rows={rows} rowKey={(row) => row.id} />);
    expect(screen.getByRole('region', { name: 'Accounts' })).toHaveAttribute('tabindex', '0');
  });

  it('puts what a row has more to say under it, across all columns', () => {
    render(<DataTable caption="Accounts" columns={columns} rows={rows} rowKey={(row) => row.id} detail={(row) => row.note ?? null} />);
    const detail = screen.getByText('Blocked for spam');
    expect(detail).toHaveAttribute('colspan', '3');
    // One row for Anna, two for Boris, and the header.
    expect(screen.getAllByRole('row')).toHaveLength(4);
  });

  it('says so when there is nothing to list', () => {
    render(<DataTable caption="Accounts" columns={columns} rows={[]} rowKey={(row: Row) => row.id} empty="Nobody matches." />);
    expect(screen.getByRole('cell', { name: 'Nobody matches.' })).toHaveAttribute('colspan', '3');
  });
});

describe('BottomTabBar', () => {
  it('is a navigation whose current tab is marked', async () => {
    const onSelect = vi.fn();
    render(
      <BottomTabBar
        label="Sections"
        activeId="player"
        onSelect={onSelect}
        items={[
          { id: 'overview', label: 'Overview', icon: 'overview' },
          { id: 'player', label: 'Player', icon: 'player' },
        ]}
      />,
    );
    const nav = within(screen.getByRole('navigation', { name: 'Sections' }));
    expect(nav.getByRole('link', { name: 'Player' })).toHaveAttribute('aria-current', 'page');
    await userEvent.click(nav.getByRole('link', { name: 'Overview' }));
    expect(onSelect).toHaveBeenCalledWith('overview');
  });
});

describe('LessonCard', () => {
  it('shows the lesson, its progress and the way in', async () => {
    const onAction = vi.fn();
    render(<LessonCard tag="Lesson 14" duration="12 min" title="Circle of fifths" description="Leading tones." progress={82.4} progressLabel="Progress" actionLabel="Continue" onAction={onAction} headingLevel={2} />);
    expect(screen.getByRole('heading', { level: 2, name: 'Circle of fifths' })).toBeVisible();
    expect(screen.getByText('Lesson 14')).toBeVisible();
    expect(screen.getByText('12 min')).toBeVisible();
    expect(screen.getByText('82%')).toBeVisible();
    expect(screen.getByRole('progressbar', { name: 'Progress' })).toHaveAttribute('aria-valuenow', '82');
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(onAction).toHaveBeenCalledOnce();
  });

  it('shows no progress for a lesson that has none', () => {
    render(<LessonCard tag="Lesson 1" title="Staff" actionLabel="Start" />);
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Staff' })).toBeVisible();
  });
});

describe('ToolTile', () => {
  it('is a button when it opens something, and plain content when it does not', async () => {
    const onOpen = vi.fn();
    const { rerender } = render(<ToolTile icon="metronome" title="Metronome" value="120 BPM" meta="4/4" onOpen={onOpen} />);
    await userEvent.click(screen.getByRole('button', { name: /Metronome/ }));
    expect(onOpen).toHaveBeenCalledOnce();
    rerender(<ToolTile icon="metronome" title="Metronome" value="120 BPM" tone="olive" />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByText('120 BPM')).toBeVisible();
  });
});

describe('ResonatorCard', () => {
  it('shows the sound, its setting and the action', async () => {
    const onAction = vi.fn();
    render(<ResonatorCard tag="Resonator" title="Pure tone 528 Hz" description="At rest." parameter={{ label: 'Sine 1.0', value: '-12 dB' }} actionLabel="Play" onAction={onAction} />);
    expect(screen.getByRole('heading', { name: 'Pure tone 528 Hz' })).toBeVisible();
    expect(screen.getByText('Sine 1.0')).toBeVisible();
    expect(screen.getByText('-12 dB')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Play' }));
    expect(onAction).toHaveBeenCalledOnce();
  });
});

describe('Tuner', () => {
  it('places the needle by the deviation, and keeps it on the scale', () => {
    expect(needlePosition(0)).toBe(0.5);
    expect(needlePosition(-50)).toBe(0);
    expect(needlePosition(50)).toBe(1);
    expect(needlePosition(25)).toBe(0.75);
    expect(needlePosition(400)).toBe(1);
    expect(needlePosition(-400)).toBe(0);
    expect(needlePosition(Number.NaN)).toBe(0.5);
  });

  it('is a meter that says the deviation and the verdict in words', () => {
    render(<Tuner title="Tuner" note="G4 • 392.2 Hz" cents={1.8} deviationLabel="Deviation:" status="Pure unison" />);
    const meter = screen.getByRole('meter', { name: 'Tuner' });
    expect(meter).toHaveAttribute('aria-valuemin', '-50');
    expect(meter).toHaveAttribute('aria-valuemax', '50');
    expect(meter).toHaveAttribute('aria-valuenow', '1.8');
    expect(meter).toHaveAttribute('aria-valuetext', '+1.8 cent, Pure unison');
    expect(screen.getByText('+1.8 cent')).toBeVisible();
    expect(screen.getByText('G4 • 392.2 Hz')).toBeVisible();
    expect(screen.getByRole('heading', { level: 3, name: 'Tuner' })).toBeVisible();
  });

  it('writes a flat note without a plus, and bounds what it reports', () => {
    render(<Tuner title="Tuner" note="A4" cents={-72.25} deviationLabel="Deviation:" />);
    expect(screen.getByText('-72.3 cent')).toBeVisible();
    expect(screen.getByRole('meter')).toHaveAttribute('aria-valuenow', '-50');
  });

  it('lets a reference pitch be chosen, and shows the calibration line', async () => {
    const onReferenceChange = vi.fn();
    render(<Tuner title="Tuner" note="A4" cents={0} deviationLabel="Deviation:" references={['432 Hz', '440 Hz']} activeReference="440 Hz" onReferenceChange={onReferenceChange} referencesLabel="Reference" calibration="Calibrated" />);
    const group = within(screen.getByRole('group', { name: 'Reference' }));
    expect(group.getByRole('button', { name: '440 Hz' })).toHaveAttribute('aria-pressed', 'true');
    await userEvent.click(group.getByRole('button', { name: '432 Hz' }));
    expect(onReferenceChange).toHaveBeenCalledWith('432 Hz');
    expect(screen.getByText('Calibrated')).toBeVisible();
  });

  it('has no footer when there is nothing to put in it', () => {
    render(<Tuner title="Tuner" note="A4" cents={0} deviationLabel="Deviation:" />);
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
  });
});
