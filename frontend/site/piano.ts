/**
 * The keyboard to try: played with the mouse, a finger or the computer's keys. What is
 * played sounds (a small synthesiser, no samples to download), flies up from the key,
 * appears on the staff above, and makes the 3D staff behind the page quiver.
 */
import { gsap, must } from './motion';

/** Played notes, for whoever listens (the 3D scene): `detail.midi`. */
export const NOTE_EVENT = 'easymusic:note';

const SOLFEGE = ['Do', 'Re', 'Mi', 'Fa', 'Sol', 'La', 'Si'];
const WHITE_SEMITONES = [0, 2, 4, 5, 7, 9, 11];
const WHITE_KEYS = ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', "'"];
const BLACK_KEYS = ['w', 'e', 't', 'y', 'u', 'o', 'p', ']'];
const LETTER_OF_SEMITONE = [0, 0, 1, 1, 2, 3, 3, 4, 4, 5, 5, 6];
const IS_SHARP = [0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0];
const FLYING = ['♪', '♫', '♩', '♬'];

export function initPiano(): void {
  const keys = must('.keys');
  const stage = must('.stage');
  const staffNotes = must('.mini-staff .notes');
  const byKey = new Map<string, HTMLElement>();
  let octaves = 0;

  const build = () => {
    const wanted = innerWidth < 700 ? 1 : 2;
    if (wanted === octaves) return;
    octaves = wanted;
    keys.replaceChildren();
    byKey.clear();
    const whites: { midi: number; letter: number }[] = [];
    for (let o = 0; o < octaves; o++) {
      for (let i = 0; i < 7; i++) whites.push({ midi: 60 + o * 12 + (WHITE_SEMITONES[i] ?? 0), letter: i });
    }
    whites.push({ midi: 60 + octaves * 12, letter: 0 });
    const n = whites.length;
    keys.style.setProperty('--n', String(n));
    whites.forEach((white, index) => {
      const key = keyButton('wk', white.midi, SOLFEGE[white.letter] ?? '');
      const name = document.createElement('span');
      name.className = 'sol';
      name.textContent = SOLFEGE[white.letter] ?? '';
      key.prepend(name);
      bind(key, WHITE_KEYS[index]);
      keys.appendChild(key);
    });
    let black = 0;
    whites.forEach((white, index) => {
      // No black key after E and B, nor after the last key.
      if (index === n - 1 || white.letter === 2 || white.letter === 6) return;
      const key = keyButton('bk', white.midi + 1, `${SOLFEGE[white.letter] ?? ''}♯`);
      key.style.left = `${((index + 1) / n) * 100}%`;
      bind(key, BLACK_KEYS[black++]);
      keys.appendChild(key);
    });
  };

  const keyButton = (kind: 'wk' | 'bk', midi: number, label: string) => {
    const key = document.createElement('button');
    key.type = 'button';
    key.className = kind;
    key.dataset.midi = String(midi);
    key.setAttribute('aria-label', label);
    return key;
  };

  const bind = (key: HTMLElement, letter: string | undefined) => {
    if (!letter) return;
    const kbd = document.createElement('kbd');
    kbd.textContent = letter.toUpperCase();
    key.appendChild(kbd);
    byKey.set(letter, key);
  };

  const fly = (key: HTMLElement, midi: number) => {
    const stageBox = stage.getBoundingClientRect();
    const keyBox = key.getBoundingClientRect();
    const note = document.createElement('span');
    note.className = 'fly';
    note.textContent = FLYING[Math.floor(Math.random() * FLYING.length)] ?? '♪';
    note.style.color = `hsl(${255 - ((midi - 60) / 24) * 165} 70% 80%)`;
    note.style.left = `${keyBox.left - stageBox.left + keyBox.width / 2}px`;
    note.style.top = `${keyBox.top - stageBox.top}px`;
    note.style.setProperty('--dx', `${(Math.random() - 0.5) * 120}px`);
    note.style.setProperty('--r', `${(Math.random() - 0.5) * 60}deg`);
    note.addEventListener('animationend', () => note.remove());
    stage.appendChild(note);
  };

  // A note head on the little treble staff: its bottom line (E4) at y = 78, a half-space 6 px.
  const write = (midi: number) => {
    const semitone = midi % 12;
    const step = (LETTER_OF_SEMITONE[semitone] ?? 0) + (Math.floor(midi / 12) - 1) * 7;
    const halfSpace = 6;
    const note = document.createElement('div');
    note.className = 'sn';
    note.style.top = `${78 - (step - 30) * halfSpace}px`;
    note.appendChild(document.createElement('b'));
    const stem = document.createElement('s');
    stem.className = step < 34 ? 'up' : 'down';
    note.appendChild(stem);
    if (IS_SHARP[semitone]) {
      const sharp = document.createElement('em');
      sharp.textContent = '♯';
      note.appendChild(sharp);
    }
    const ledgers = [
      ...Array.from({ length: Math.max(0, Math.floor((28 - step) / 2) + 1) }, (_, i) => 28 - i * 2),
      ...Array.from({ length: Math.max(0, Math.floor((step - 40) / 2) + 1) }, (_, i) => 40 + i * 2),
    ];
    for (const line of ledgers) {
      const ledger = document.createElement('u');
      ledger.style.top = `${(step - line) * halfSpace}px`;
      note.appendChild(ledger);
    }
    staffNotes.appendChild(note);
    gsap.from(must('b', note), { scale: 0, duration: 0.5, ease: 'back.out(3)' });
    gsap.fromTo(note, { x: 0 }, { x: -(staffNotes.clientWidth - 40), duration: 6, ease: 'none', onComplete: () => note.remove() });
  };

  const press = (key: HTMLElement | null | undefined) => {
    if (!key || key.classList.contains('on')) return;
    key.classList.add('on');
    const midi = Number(key.dataset.midi);
    play(midi);
    fly(key, midi);
    write(midi);
    window.dispatchEvent(new CustomEvent(NOTE_EVENT, { detail: { midi } }));
  };
  const release = (key: HTMLElement | null | undefined) => key?.classList.remove('on');
  const keyAt = (target: EventTarget | null) => (target instanceof Element ? target.closest<HTMLElement>('.wk, .bk') : null);

  build();
  addEventListener('resize', build);

  let pointerDown = false;
  keys.addEventListener('pointerdown', (event) => {
    const key = keyAt(event.target);
    if (!key) return;
    pointerDown = true;
    // Slide across the keys: the pointer is not held by the first one.
    keys.releasePointerCapture?.(event.pointerId);
    press(key);
  });
  keys.addEventListener('pointerover', (event) => {
    if (pointerDown) press(keyAt(event.target));
  });
  keys.addEventListener('pointerout', (event) => release(keyAt(event.target)));
  addEventListener('pointerup', () => {
    pointerDown = false;
    for (const key of keys.querySelectorAll<HTMLElement>('.on')) release(key);
  });
  addEventListener('keydown', (event) => {
    if (event.repeat || event.metaKey || event.ctrlKey || event.altKey) return;
    const key = byKey.get(event.key.toLowerCase());
    if (key) {
      event.preventDefault();
      press(key);
    }
  });
  addEventListener('keyup', (event) => release(byKey.get(event.key.toLowerCase())));
}

// A few partials through a closing low-pass, and a feedback delay for some room.
let context: AudioContext | null = null;
let master: GainNode | null = null;

function audio(): { ctx: AudioContext; out: GainNode } {
  if (!context || !master) {
    context = new AudioContext();
    const compressor = context.createDynamicsCompressor();
    master = context.createGain();
    master.gain.value = 0.55;
    const delay = context.createDelay();
    delay.delayTime.value = 0.28;
    const feedback = context.createGain();
    feedback.gain.value = 0.28;
    const wet = context.createGain();
    wet.gain.value = 0.3;
    master.connect(compressor);
    master.connect(delay);
    delay.connect(feedback);
    feedback.connect(delay);
    delay.connect(wet);
    wet.connect(compressor);
    compressor.connect(context.destination);
  }
  if (context.state === 'suspended') void context.resume();
  return { ctx: context, out: master };
}

function play(midi: number): void {
  const { ctx, out } = audio();
  const frequency = 440 * Math.pow(2, (midi - 69) / 12);
  const t = ctx.currentTime;
  const envelope = ctx.createGain();
  envelope.gain.setValueAtTime(0.0001, t);
  envelope.gain.exponentialRampToValueAtTime(0.5, t + 0.008);
  envelope.gain.exponentialRampToValueAtTime(0.16, t + 0.3);
  envelope.gain.exponentialRampToValueAtTime(0.0001, t + 2.4);
  const lowpass = ctx.createBiquadFilter();
  lowpass.type = 'lowpass';
  lowpass.frequency.setValueAtTime(Math.min(frequency * 10, 12000), t);
  lowpass.frequency.exponentialRampToValueAtTime(frequency * 2.5, t + 1.2);
  lowpass.connect(envelope);
  envelope.connect(out);
  const partials: [number, number, OscillatorType][] = [
    [1, 0.6, 'triangle'],
    [2, 0.25, 'sine'],
    [3, 0.1, 'sine'],
    [4, 0.05, 'sine'],
  ];
  for (const [multiple, gain, type] of partials) {
    const oscillator = ctx.createOscillator();
    oscillator.type = type;
    oscillator.frequency.value = frequency * multiple;
    oscillator.detune.value = (Math.random() - 0.5) * 6;
    const level = ctx.createGain();
    level.gain.value = gain;
    oscillator.connect(level);
    level.connect(lowpass);
    oscillator.start(t);
    oscillator.stop(t + 2.5);
  }
}
