import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { LOCALES } from '../src/shared/lib/locales';

import { render } from './plugin';

// Tests run from frontend/ (and in a browser-like environment, where import.meta.url is no file).
const dir = resolve(process.cwd(), 'site');
const template = readFileSync(`${dir}/index.html`, 'utf8');
const page = (locale: (typeof LOCALES)[number]) => render(template, locale, { dir, appName: 'EasyMusic' });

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
    const known = new RegExp(`^href="/((${LOCALES.join('|')})/(privacy/)?|learn|login|register|site/site\\.css|favicon\\.svg)?"$`);
    for (const href of html.match(/href="\/[^"#]*"/g) ?? []) expect(href).toMatch(known);
  });

  it('says that public lessons need no account, in every language', () => {
    expect(page('ru')).toContain('без регистрации');
    expect(page('en')).toContain('no account');
    expect(page('zh')).toContain('无需注册');
  });

  it('offers "without an account" only to whoever has none, and another way to the others', () => {
    const noAccount = { en: 'without an account', ru: 'без регистрации', zh: '无需注册' } as const;
    for (const locale of LOCALES) {
      const links = page(locale).match(/<a [^>]*>[\s\S]*?<\/a>/g) ?? [];
      const offers = links.filter((link) => link.includes(noAccount[locale]));
      expect(offers.length, locale).toBeGreaterThan(0);
      for (const offer of offers) expect(offer, locale).toMatch(/^<a [^>]*data-visitor/);
      // Each place that offers it to a visitor has a link for whoever signed in (site/session.ts).
      const members = links.filter((link) => /^<a [^>]*data-member/.test(link));
      expect(members.length, locale).toBeGreaterThanOrEqual(offers.length);
    }
  });

  it('has every text in every language', () => {
    const russian = keys(words('ru')).sort();
    for (const locale of LOCALES) expect(keys(words(locale)).sort(), locale).toEqual(russian);
  });

  it('escapes texts unless the template asks for them as they are', () => {
    // The lead is escaped ({{hero.lead}}); the title's second line keeps its <em>.
    const html = page('en');
    expect(html).toContain('<span class="line"><em>hear music</em></span>');
    expect(html).toContain('<title>EasyMusic — solfeggio online</title>');
  });

  it('asks the gateway for what the server says of it, and keeps its own texts if it says nothing', () => {
    const html = page('ru');
    expect(html).toContain('<!--# include virtual="/_seo/meta" stub="meta" -->');
    expect(html).toContain('<!--# include virtual="/_seo/head" stub="links" -->');
    expect(html).toMatch(/<!--# block name="meta" --><title>[^<]+<\/title>/);
    expect(html).toContain('<meta property="og:locale" content="ru_RU" />');
  });

  it('asks about cookies only from a hidden banner, and links to the policy', () => {
    const html = page('en');
    expect(html).toMatch(/<section class="consent" data-consent hidden/);
    expect(html).toContain('<a href="/en/privacy/">Privacy</a>');
  });
});

describe('the privacy policy', () => {
  const privacy = readFileSync(`${dir}/privacy.html`, 'utf8');
  const policy = (locale: (typeof LOCALES)[number]) => render(privacy, locale, { dir, appName: 'EasyMusic' });

  it.each(LOCALES)('is written out whole in %s', (locale) => {
    const html = policy(locale);
    expect(html).not.toMatch(/\{\{/);
    expect(html).toContain(`<html lang="${locale}">`);
    expect(html).toContain(`<link rel="canonical" href="/${locale}/privacy/" />`);
    for (const other of LOCALES) expect(html).toContain(`href="/${other}/privacy/" hreflang="${other}"`);
    expect(html).toContain('data-consent-reset');
  });

  it('names the counter and the product', () => {
    expect(policy('ru')).toContain('Яндекс Метрика');
    expect(policy('en')).toContain('What data EasyMusic collects');
  });
});
