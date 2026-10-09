// Downloads the piano samples the audio engine uses into public/samples/piano.
//
//   node scripts/fetch-piano-samples.mjs
//
// The samples are optional: without them the app plays a built-in synthesizer.
// One sample every minor third is enough, the sampler pitch-shifts to the notes
// in between. Keep this list in step with SAMPLE_NOTES in src/music/audio/toneEngine.ts.
//
// Source: Salamander Grand Piano by Alexander Holm, as hosted by the Tone.js project.
// See public/samples/piano/NOTICE.md for the licence and attribution.

import { mkdir, stat, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const SOURCE = 'https://tonejs.github.io/audio/salamander/';
const TARGET = fileURLToPath(new URL('../public/samples/piano/', import.meta.url));
const NOTES = [
  'A1', 'C2', 'Ds2', 'Fs2', 'A2', 'C3', 'Ds3', 'Fs3', 'A3',
  'C4', 'Ds4', 'Fs4', 'A4', 'C5', 'Ds5', 'Fs5', 'A5', 'C6', 'Ds6', 'Fs6', 'A6',
]; // prettier-ignore

await mkdir(TARGET, { recursive: true });

let downloaded = 0;
let bytes = 0;
for (const note of NOTES) {
  const file = `${TARGET}${note}.mp3`;
  const existing = await stat(file).catch(() => null);
  if (existing?.size) {
    bytes += existing.size;
    continue;
  }
  const response = await fetch(`${SOURCE}${note}.mp3`);
  if (!response.ok) throw new Error(`${note}.mp3: HTTP ${response.status}`);
  const data = Buffer.from(await response.arrayBuffer());
  await writeFile(file, data);
  downloaded += 1;
  bytes += data.length;
}

console.log(
  `${NOTES.length} samples in ${TARGET} (${(bytes / 1024 / 1024).toFixed(2)} MB), ` +
    `${downloaded} downloaded now`,
);
