/** The page that shows the kit: it shows all of it, and its device switch works. */
import { readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';

import { ICON_NAMES } from '../components/Icon';

import { App } from './App';

const width = (value: number) => {
  Object.defineProperty(window, 'innerWidth', { configurable: true, value });
  window.dispatchEvent(new Event('resize'));
};
afterEach(() => width(1024));

describe('the showcase', () => {
  it('has a block for every component folder of the kit', () => {
    width(1440);
    render(<App />);
    const folders = readdirSync(resolve(dirname(fileURLToPath(import.meta.url)), '../components'), { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name);
    expect(folders.length).toBeGreaterThanOrEqual(16);
    const headings = screen.getAllByRole('heading', { level: 3 }).map((heading) => heading.textContent ?? '');
    // A component added to the kit without a block here fails this test by name.
    expect(folders.filter((name) => !headings.some((heading) => heading.split(' · ').includes(name)))).toEqual([]);
  });

  it('shows the foundations and every icon', () => {
    width(1440);
    render(<App />);
    for (const title of ['Цвет', 'Типографика', 'Отступы', 'Скругления', 'Тени и фокус', 'Полосы прокрутки', 'Элементы форм', 'Брейкпоинты и сетка']) {
      expect(screen.getByRole('heading', { level: 3, name: title })).toBeInTheDocument();
    }
    const icons = within(screen.getByRole('region', { name: /Иконки/ }));
    expect(icons.getAllByRole('listitem')).toHaveLength(ICON_NAMES.length);
  });

  it('follows the window until a device is chosen, then pins it', async () => {
    width(1440);
    render(<App />);
    const pinned = () => document.querySelector('#components')!.parentElement!;
    const frame = () => document.querySelector('#screen [data-device]') as HTMLElement;
    expect(pinned()).toHaveAttribute('data-device', 'desktop');

    width(390);
    expect(await screen.findByText(/mobile · 390 px/)).toBeInTheDocument();
    expect(pinned()).toHaveAttribute('data-device', 'mobile');
    // By the window: the frame is as wide as the window lets it be.
    expect(frame().style.width).toBe('100%');
    // A phone gets the bottom navigation; nothing else does.
    expect(within(frame()).getByRole('navigation', { name: 'Разделы' })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('radio', { name: 'Tablet' }));
    expect(pinned()).toHaveAttribute('data-device', 'tablet');
    expect(frame()).toHaveAttribute('data-device', 'tablet');
    // Chosen by hand: the frame has the device's own width, whatever the window.
    expect(frame().style.width).toBe('768px');
    expect(within(frame()).queryByRole('navigation', { name: 'Разделы' })).not.toBeInTheDocument();
    width(1440);
    expect(pinned()).toHaveAttribute('data-device', 'tablet');
  });

  it('is live: its samples respond', async () => {
    width(1440);
    render(<App />);
    const components = within(screen.getByRole('region', { name: /Компоненты/ }));
    await userEvent.click(components.getAllByRole('radio', { name: 'Гармония' })[0]!);
    expect(components.getByText('Выбрано: Гармония')).toBeInTheDocument();
    const toggle = components.getByRole('switch', { name: 'Гармонический дубль' });
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-checked', 'true');
    await userEvent.click(components.getAllByRole('button', { name: 'Голосовой ввод' })[0]!);
    expect(components.getByText(/микрофон нажат 1 раз/)).toBeInTheDocument();
  });
});
