import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { afterEach } from 'vitest';

import access from '../../public/locales/en/access.json';
import admin from '../../public/locales/en/admin.json';
import common from '../../public/locales/en/common.json';
import exercises from '../../public/locales/en/exercises.json';
import feedback from '../../public/locales/en/feedback.json';
import help from '../../public/locales/en/help.json';
import history from '../../public/locales/en/history.json';
import moderation from '../../public/locales/en/moderation.json';
import music from '../../public/locales/en/music.json';
import portal from '../../public/locales/en/portal.json';
import seo from '../../public/locales/en/seo.json';
import teaching from '../../public/locales/en/teaching.json';

// The real English translations, loaded synchronously instead of over HTTP.
void i18n.use(initReactI18next).init({
  lng: 'en',
  fallbackLng: 'en',
  ns: ['common', 'exercises', 'music', 'admin', 'access', 'moderation', 'teaching', 'history', 'help', 'portal', 'feedback', 'seo'],
  defaultNS: 'common',
  resources: {
    en: { common, exercises, music, admin, access, moderation, teaching, history, help, portal, feedback, seo },
  },
  interpolation: { escapeValue: false },
});

// jsdom does no layout: every element is 0 pixels wide. Components that size
// themselves to their container need some width to draw at all.
Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get: () => 600 });

afterEach(() => {
  cleanup();
  localStorage.clear();
});
