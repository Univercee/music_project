import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { LOCALES } from '../src/shared/lib/locales';

import { render } from './plugin';

// Tests run from frontend/ (and in a browser-like environment, where import.meta.url is no file).
const dir = resolve(process.cwd(), 'site');
const template = readFileSync(`${dir}/index.html`, 'utf8');
const page = (locale: (typeof LOCALES)[number]) => render(template, locale, { dir, appName: 'ProjectMusic' });

type Words = { [key: string]: string | Words };
const keys = (words: Words, prefix = ''): string[] =>
  Object.entries(words).flatMap(([key, value]) => (typeof value === 'string' ? [`${prefix}${key}`] : keys(value, `${prefix}${key}.`)));
const words = (locale: string) => JSON.parse(readFileSync(`${dir}/i18n/${locale}.json`, 'utf8')) as Words;

describe('the static front page', () => {
  it.each(LOCALES)('is written out whole in %s', (locale) => {
    const html = page(locale);
    expect(html).not.toMatch(/\{\{/);
    expect(html).toContain(`<html lang="${locale}">`);
    expect(html).toContain(`<link rel="canonical" href="/${locale}/" />`);
    for (const other of LOCALES) expect(html).toContain(`hreflang="${other}" href="/${other}/"`);
    expect(html).toContain('hreflang="x-default" href="/"');
    // The language of this page is the current one among the links to the others.
    expect(html).toMatch(new RegExp(`href="/${locale}/" hreflang="${locale}"[^>]*aria-current="page"`));
    expect(html).not.toMatch(/lorem|ipsum/i);
    // It leads into the application only through the addresses the gateway knows.
    const known = new RegExp(`^href="/((${LOCALES.join('|')})/|learn|login|register|site/site\\.css|favicon\\.svg)?"$`);
    for (const href of html.match(/href="\/[^"#]*"/g) ?? []) expect(href).toMatch(known);
  });

  it('says that public lessons need no account, in every language', () => {
    expect(page('ru')).toContain('без регистрации');
    expect(page('en')).toContain('no account');
    expect(page('zh')).toContain('无需注册');
  });

  it('has every text in every language', () => {
    const russian = keys(words('ru')).sort();
    for (const locale of LOCALES) expect(keys(words(locale)).sort(), locale).toEqual(russian);
  });

  it('escapes texts unless the template asks for them as they are', () => {
    // The lead is escaped ({{hero.lead}}); the title's second line keeps its <em>.
    const html = page('en');
    expect(html).toContain('<span class="line"><em>hear music</em></span>');
    expect(html).toContain('<title>ProjectMusic — solfeggio online</title>');
  });
});
