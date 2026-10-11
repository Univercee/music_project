import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { Provider } from 'react-redux';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { LanguageSwitcher } from '@/features/settings/LanguageSwitcher';
import { LOCALE_STORAGE_KEY } from '@/shared/lib/locale';

import { createStore } from './store';

afterEach(async () => {
  vi.unstubAllGlobals();
  localStorage.removeItem(LOCALE_STORAGE_KEY);
  await i18n.changeLanguage('en');
});

describe('the language switcher', () => {
  it('lists every language under its own name and switches to the one chosen', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({})));
    render(
      <Provider store={createStore(undefined)}>
        <LanguageSwitcher />
      </Provider>,
    );
    const box = screen.getByRole('combobox', { name: 'Language' });
    expect(box).toHaveTextContent('English');

    await userEvent.click(box);
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['English', 'Русский', '中文']);
    expect(screen.getByRole('option', { name: 'Русский' })).toHaveAttribute('lang', 'ru');

    await userEvent.click(screen.getByRole('option', { name: 'Русский' }));
    expect(i18n.language).toBe('ru');
    // The choice is the device's own from now on.
    expect(localStorage.getItem(LOCALE_STORAGE_KEY)).toBe('ru');
  });
});
