/**
 * Key signatures: which notes a key raises or lowers. The editor uses it to spell
 * a note placed on the staff the way the key reads it (F in G major is F sharp).
 */

/** Sharps appear in this order, flats in the reverse one. */
const ORDER_OF_SHARPS = 'FCGDAEB';

/** Number of sharps (positive) or flats (negative) in each key signature. */
const SIGNATURE: Record<string, number> = {
  C: 0, G: 1, D: 2, A: 3, E: 4, B: 5, 'F#': 6, 'C#': 7,
  F: -1, Bb: -2, Eb: -3, Ab: -4, Db: -5, Gb: -6, Cb: -7,
  Am: 0, Em: 1, Bm: 2, 'F#m': 3, 'C#m': 4, 'G#m': 5, 'D#m': 6, 'A#m': 7,
  Dm: -1, Gm: -2, Cm: -3, Fm: -4, Bbm: -5, Ebm: -6, Abm: -7,
}; // prettier-ignore

/** Every key an author can choose, majors first, by growing number of signs. */
export const KEY_SIGNATURES: readonly string[] = Object.keys(SIGNATURE);

/** Sharps (positive) or flats (negative) of a key; an unknown key has none. */
export function signatureOf(key: string): number {
  return SIGNATURE[key] ?? 0;
}

/** The alteration a key gives each letter: `{ F: 1 }` in G major, `{ B: -1 }` in F major. */
export function keyAlterations(key: string): Record<string, number> {
  const count = signatureOf(key);
  const letters =
    count >= 0
      ? ORDER_OF_SHARPS.slice(0, count)
      : [...ORDER_OF_SHARPS].reverse().join('').slice(0, -count);
  return Object.fromEntries([...letters].map((letter) => [letter, Math.sign(count)]));
}
