/**
 * Tone.js adapter for the audio port. Loaded on demand, after the first user
 * gesture: browsers refuse to start audio earlier, and pages without sound never
 * download the library.
 */
import * as Tone from 'tone';

import type { AudioSpec } from '@/shared/api/types';

import { quarterSeconds, specBeats, type AudioEngine, type Playback, type PlayOptions } from './engine';

/** Scheduling a little ahead gives the audio thread time to start exactly on time. */
const LEAD_SECONDS = 0.12;
const TAIL_SECONDS = 0.6;
const CLICK_SECONDS = 0.05;

/** Piano samples every minor third; the sampler pitch-shifts to the notes in between. */
const SAMPLE_BASE_URL = '/samples/piano/';
const SAMPLE_NOTES = [
  'A1', 'C2', 'D#2', 'F#2', 'A2', 'C3', 'D#3', 'F#3', 'A3',
  'C4', 'D#4', 'F#4', 'A4', 'C5', 'D#5', 'F#5', 'A5', 'C6', 'D#6', 'F#6', 'A6',
]; // prettier-ignore

/** "C##4" -> "Cx4": Tone writes a double sharp as x. */
function toToneNote(pitch: string): string {
  return pitch.replace('##', 'x');
}

interface Voices {
  notes(pitches: string[], seconds: number, time: number): void;
  click(time: number, accent: boolean): void;
  clap(time: number): void;
  dispose(): void;
}

class ToneEngine implements AudioEngine {
  private readonly output = new Tone.Gain(1).toDestination();
  private readonly active = new Set<Playback>();
  private samples: Tone.ToneAudioBuffers | null = null;
  /** Long-lived instruments for single notes (piano keys). */
  private preview: { voices: Voices; sampled: boolean } | null = null;

  constructor() {
    this.loadSamples();
  }

  private get context(): AudioContext {
    return Tone.getContext().rawContext as AudioContext;
  }

  /** Samples are optional. Until they load, or if they are absent, a synth plays. */
  private loadSamples(): void {
    const urls = Object.fromEntries(
      SAMPLE_NOTES.map((note) => [note, `${note.replace('#', 's')}.mp3`]),
    );
    const buffers = new Tone.ToneAudioBuffers({
      urls,
      baseUrl: SAMPLE_BASE_URL,
      onload: () => {
        this.samples = buffers;
      },
      onerror: () => {
        this.samples = null;
      },
    });
  }

  /**
   * A fresh set of instruments per playback. Sounds scheduled in the future can
   * only be cancelled by disposing their instrument, so each playback owns its own.
   */
  private createVoices(): Voices {
    const samples = this.samples;
    let pitched: Tone.Sampler | Tone.PolySynth;
    if (samples) {
      const urls = Object.fromEntries(
        SAMPLE_NOTES.map((note) => [note, samples.get(note)] as const),
      );
      pitched = new Tone.Sampler({ urls, release: 0.8 });
    } else {
      pitched = new Tone.PolySynth(Tone.Synth, {
        oscillator: { type: 'triangle8' },
        envelope: { attack: 0.006, decay: 0.35, sustain: 0.3, release: 0.7 },
        volume: -8,
      });
    }
    const metronome = new Tone.Synth({
      oscillator: { type: 'sine' },
      envelope: { attack: 0.001, decay: 0.04, sustain: 0, release: 0.02 },
      volume: -10,
    });
    const clap = new Tone.MembraneSynth({
      pitchDecay: 0.006,
      octaves: 1.5,
      envelope: { attack: 0.001, decay: 0.11, sustain: 0, release: 0.04 },
      volume: -4,
    });
    for (const node of [pitched, metronome, clap]) node.connect(this.output);
    return {
      notes: (pitches, seconds, time) =>
        pitched.triggerAttackRelease(pitches.map(toToneNote), seconds, time),
      click: (time, accent) =>
        metronome.triggerAttackRelease(accent ? 'C7' : 'G6', CLICK_SECONDS, time),
      clap: (time) => clap.triggerAttackRelease('A4', 0.08, time),
      dispose: () => {
        for (const node of [pitched, metronome, clap]) node.dispose();
      },
    };
  }

  play(spec: AudioSpec, options: PlayOptions = {}): Playback {
    const voices = this.createVoices();
    const quarter = quarterSeconds(spec.tempo);
    const beat = spec.beat * quarter;
    const first = this.context.currentTime + LEAD_SECONDS;
    const startTime = first + spec.countInBeats * beat;
    const lengthBeats = Math.max(specBeats(spec), options.totalBeats ?? 0);
    const endTime = startTime + lengthBeats * quarter;

    for (let index = 0; index < spec.countInBeats; index += 1) {
      voices.click(first + index * beat, index === 0);
    }
    if (options.metronome) {
      for (let time = startTime; time < endTime - 1e-6; time += beat) {
        voices.click(time, false);
      }
    }
    for (const event of spec.events) {
      const time = startTime + event.at * quarter;
      if (spec.timbre === 'click' || !event.notes?.length) voices.clap(time);
      else voices.notes(event.notes, event.dur * quarter * 0.96, time);
    }

    let finish: () => void = () => undefined;
    const done = new Promise<void>((resolve) => {
      finish = resolve;
    });
    const timer = window.setTimeout(
      () => playback.stop(),
      (endTime - this.context.currentTime + TAIL_SECONDS) * 1000,
    );
    const playback: Playback = {
      startTime,
      endTime,
      done,
      stop: () => {
        if (!this.active.delete(playback)) return;
        window.clearTimeout(timer);
        voices.dispose();
        finish();
      },
    };
    this.active.add(playback);
    return playback;
  }

  playNotes(pitches: string[], seconds = 0.7): void {
    const sampled = this.samples !== null;
    if (!this.preview || this.preview.sampled !== sampled) {
      // Switch from the synth to the piano as soon as its samples have arrived.
      this.preview?.voices.dispose();
      this.preview = { voices: this.createVoices(), sampled };
    }
    this.preview.voices.notes(pitches, seconds, this.context.currentTime + 0.01);
  }

  now(): number {
    return this.context.currentTime;
  }

  heardAt(event: { timeStamp: number }): number {
    const context = this.context;
    const stamp = context.getOutputTimestamp?.();
    if (stamp?.performanceTime && stamp.contextTime !== undefined) {
      // The sample at `contextTime` left the speakers at `performanceTime`.
      return stamp.contextTime + (event.timeStamp - stamp.performanceTime) / 1000;
    }
    const sinceEvent = (performance.now() - event.timeStamp) / 1000;
    return context.currentTime - sinceEvent - (context.outputLatency || context.baseLatency || 0);
  }

  setVolume(volume: number): void {
    this.output.gain.value = Math.min(1, Math.max(0, volume));
  }

  stopAll(): void {
    for (const playback of [...this.active]) playback.stop();
  }
}

/** Must be called from a user gesture, which is what unlocks audio in the browser. */
export async function createToneEngine(): Promise<AudioEngine> {
  await Tone.start();
  return new ToneEngine();
}
