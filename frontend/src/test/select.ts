/**
 * The kit's Select is a button with a list of its own, not the system's <select>:
 * it is chosen from the way a person does, by opening it and pressing an option.
 */
import { within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';

/** Open the Select (a combobox) and press the option of this name. */
export async function choose(user: UserEvent, combobox: HTMLElement, option: string | RegExp): Promise<void> {
  await user.click(combobox);
  const list = document.getElementById(combobox.getAttribute('aria-controls') ?? '');
  if (!list) throw new Error(`${combobox.getAttribute('aria-label') ?? 'the select'} opened no list`);
  await user.click(within(list).getByRole('option', { name: option }));
}

/** The names of the options of a Select, in order: it is opened to read them, then closed. */
export async function optionsOf(user: UserEvent, combobox: HTMLElement): Promise<string[]> {
  await user.click(combobox);
  const list = document.getElementById(combobox.getAttribute('aria-controls') ?? '');
  const names = list ? within(list).getAllByRole('option').map((option) => option.textContent ?? '') : [];
  await user.keyboard('{Escape}');
  return names;
}
