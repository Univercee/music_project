/**
 * The static front page: one per language (site/index.html, built by site/plugin.ts).
 * It is not the application: nothing here asks the API. Links lead into the application
 * through the gateway (/learn, /login, /register).
 */
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/unbounded/400.css';
import '@fontsource/unbounded/600.css';
import '@fontsource/unbounded/800.css';

import { initDepth } from './depth';
import { drawCardGlyphs } from './glyphs';
import { must, reduce } from './motion';
import { initPage } from './page';
import { initPiano } from './piano';
import { askConsent } from './consent';
import { greet, rememberLanguageChoices } from './session';

greet();
rememberLanguageChoices();
askConsent();
initPage();
drawCardGlyphs();
void document.fonts.ready.then(drawCardGlyphs);
initDepth();
initPiano();

// The 3D scene is most of the page's weight: it comes once the page is on screen.
const canvas = must<HTMLCanvasElement>('#scene');
const loadScene = () => void import('./scene').then(({ startScene }) => startScene(canvas, reduce));
if ('requestIdleCallback' in window) requestIdleCallback(loadScene, { timeout: 1500 });
else setTimeout(loadScene, 200);
