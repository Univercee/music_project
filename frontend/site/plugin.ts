/**
 * The static site: site/index.html made into a page per language, /en/, /ru/, /zh/.
 *
 * Vite builds the template like any page (its script and styles become hashed assets);
 * this plugin then writes it out once per language, with the texts of
 * site/i18n/<language>.json, and drops the template itself. The dev server serves the
 * same pages at the same addresses. A key the dictionary lacks, or a placeholder left
 * in a page, fails the build: no page goes out half written.
 *
 * In a page, `{{key}}` is the text escaped, `{{{key}}}` as it is (the dictionaries are
 * ours, and some texts carry <em>, <b>, <kbd>).
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import type { Plugin } from 'vite';

import { LOCALE_NAMES, LOCALES, type Locale } from '../src/shared/lib/locales.ts';

/** Where the template lands in the build, relative to the root: it is not served from there. */
const TEMPLATE_OUT = 'site/index.html';

export interface SiteOptions {
  /** This folder (site/), as the configuration finds it: the configuration is bundled elsewhere. */
  dir: string;
  /** The product's name (APP_NAME, given to the build as VITE_APP_NAME). */
  appName: string;
}

type Dictionary = { [key: string]: string | Dictionary };

const escape = (text: string) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function dictionary(dir: string, locale: Locale): Dictionary {
  return JSON.parse(readFileSync(resolve(dir, 'i18n', `${locale}.json`), 'utf8')) as Dictionary;
}

function lookup(words: Dictionary, path: string, locale: Locale): string {
  let node: string | Dictionary | undefined = words;
  for (const part of path.split('.')) node = typeof node === 'object' ? node[part] : undefined;
  if (typeof node !== 'string') throw new Error(`site/i18n/${locale}.json has no "${path}"`);
  return node;
}

/** A language's short label: its code, or its own name where the code means little (中文). */
const shortName = (locale: Locale) => (locale === 'zh' ? LOCALE_NAMES[locale] : locale.toUpperCase());

/** What the plugin writes itself, beside the dictionary's texts. */
function generated(locale: Locale, appName: string): Record<string, string> {
  return {
    lang: locale,
    app: appName,
    year: String(new Date().getFullYear()),
    alternates: [
      ...LOCALES.map((other) => `<link rel="alternate" hreflang="${other}" href="/${other}/" />`),
      '<link rel="alternate" hreflang="x-default" href="/" />',
    ].join('\n    '),
    languageLinks: LOCALES.map(
      (other) =>
        `<a href="/${other}/" hreflang="${other}" lang="${other}" title="${escape(LOCALE_NAMES[other])}"${
          other === locale ? ' aria-current="page"' : ''
        }>${escape(shortName(other))}</a>`,
    ).join(''),
    languageChips: LOCALES.map((other) => `<span lang="${other}">${escape(LOCALE_NAMES[other])}</span>`).join(''),
    // A face for each language, then music on the faces that are left.
    cubeFaces: [...LOCALES.map((other) => escape(shortName(other))), '♪', '𝄞', '']
      .slice(0, 6)
      .map((face, i) => `<div class="face${i % 2 ? ' olive' : ''}">${face}</div>`)
      .join(''),
  };
}

/** A page of the site in one language, from the built (or served) template. */
export function render(template: string, locale: Locale, { dir, appName }: SiteOptions): string {
  const words = dictionary(dir, locale);
  const own = generated(locale, appName);
  const value = (key: string) => (key in own ? (own[key] as string) : lookup(words, key, locale));
  const page = template
    // The comment at the top of the template is for its readers, not the page's.
    .replace(/<!--[\s\S]*?-->\s*/, '')
    .replace(/\{\{\{\s*([\w.]+)\s*\}\}\}/g, (_, key: string) => value(key))
    .replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, key: string) => escape(value(key)))
    // Texts name the product and the year themselves ("© {{year}} {{app}}").
    .replace(/\{\{\s*(app|year)\s*\}\}/g, (_, key: string) => escape(own[key] as string));
  const left = page.match(/\{\{[^}]*\}\}/);
  if (left) throw new Error(`the ${locale} page still has ${left[0]}`);
  return page;
}

export function staticSite(options: SiteOptions): Plugin {
  const template = resolve(options.dir, 'index.html');
  return {
    name: 'easymusic-static-site',

    // The pages are written per language; the template itself is not served. After Vite's
    // own plugins: the HTML of the pages is written by one of them, in this same hook.
    generateBundle: {
      order: 'post',
      handler(_, bundle) {
        const built = bundle[TEMPLATE_OUT];
        if (!built || built.type !== 'asset') throw new Error(`the build has no ${TEMPLATE_OUT}`);
        const html = String(built.source);
        delete bundle[TEMPLATE_OUT];
        for (const locale of LOCALES) {
          this.emitFile({ type: 'asset', fileName: `${locale}/index.html`, source: render(html, locale, options) });
        }
      },
    },

    configureServer(server) {
      const languages = new RegExp(`^/(${LOCALES.join('|')})(/(index\\.html)?)?(\\?.*)?$`);
      server.middlewares.use((request, response, next) => {
        const found = languages.exec(request.url ?? '');
        if (!found) return next();
        const locale = found[1] as Locale;
        if (!found[2]) {
          response.statusCode = 301;
          response.setHeader('Location', `/${locale}/`);
          response.end();
          return;
        }
        void server
          .transformIndexHtml(`/${locale}/`, readFileSync(template, 'utf8'))
          .then((html) => {
            response.setHeader('Content-Type', 'text/html; charset=utf-8');
            response.setHeader('Cache-Control', 'no-cache');
            response.end(render(html, locale, options));
          })
          .catch(next);
      });
    },
  };
}
