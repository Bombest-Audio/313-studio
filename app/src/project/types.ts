// project.json, as the app sees it. Mirror of firmware/CIRCUITPY/lib/box/project.py and docs/project-format.md.
export type Wave = 'sine' | 'triangle' | 'square' | 'saw' | 'pulse' | 'noise' | 'clip' | 'kit'
  | 'warm' | 'dirty' | 'organ' | 'chip_tri' | 'pulse12';

/** A chord one hit plays (lib/box/voicing.py CHORDS). */
export type Chord = '5' | 'maj' | 'min' | 'sus4' | 'maj7' | 'min7' | 'min9';
/** A wobble's rate: part of a bar (in time with the beat) or Hz. */
export type WobbleRate = '1/1' | '1/2' | '1/4' | '1/8' | '1/8t' | '1/16' | number;

/** How tone_hz filters a synth wave: "low" keeps what is under it (the default), "high" what is over it, "band" what is near it. */
export type FilterMode = 'low' | 'high' | 'band';

export interface Layer {
  wave: Exclude<Wave, 'clip' | 'kit'>;
  pitch: number;                                   // Hz. With semis set, the box works it out from the main note instead
  semis?: number;                                  // -24..24 half steps from the main note, so the layer stays in tune
  decay_ms: number;
  volume: number;
}

export interface SoundRecipe {
  wave: Wave;
  pitch: number;                                   // Hz. For wave "kit": the drum's root_hz plays it as made
  note?: string;                                   // "C3", "F#2", "Bb4" (A4 = 440 Hz). When set it wins over pitch
  like?: string;                                   // the preset it was made from (docs/presets.json): its fields are the base
  drop?: { octaves: number; ms: number } | null;  // start this many octaves up (-4..6; below 0: start lower and rise), reach pitch over ms
  attack_ms?: number;
  decay_ms: number;                                // for wave "kit": LENGTH, which can only make the drum shorter
  tone_hz?: number;                                // filter cutoff, 0 = off
  filter?: FilterMode;                             // synth waves only. Missing: "low"
  resonance?: number;                              // at most 2 on a synth wave
  hold?: boolean;                                  // a pad press holds the note at full level until the pad is let go
  release_ms?: number;                             // 5..3000, default 150: the fade after a held note is let go
  volume: number;                                  // 0..1
  fx?: number;                                     // effect send 0..1
  layer?: Layer | null;
  choke?: string | null;                           // sounds in one choke group cut each other off
  clip?: string | null;                            // file in /sounds on the box, for wave "clip"
  kit?: string;                                    // for wave "kit": a voice in firmware/CIRCUITPY/sounds/kit/kit.json
  sweep?: { octaves: number; ms: number } | null;  // the cutoff starts octaves (-4..4) from tone_hz and reaches it in ms
  wobble?: { rate: WobbleRate; octaves: number } | null;   // the cutoff moves up and down octaves (0..4); wins over sweep
  vibrato?: { rate_hz: number; cents: number; delay_ms: number } | null;   // pitch wobble, fading in after delay_ms
  chord?: Chord | null;                            // one hit plays the chord (1 voice per note)
  voices?: number;                                 // 1..3 unison copies, detune_cents apart
  detune_cents?: number;                           // 0..40
  glide_ms?: number;                               // 0..1000: slide from the last note; the sound plays one note at a time
  ring_ratio?: number;                             // 0, or 0.25..16: times a sine at ratio x pitch (bell, metal)
}

export interface Mapping {
  target: string;                                  // "selected.tone_hz", "sounds.bass.pitch", "fx.echo.mix", "none"
  min: number;
  max: number;
}

export type Action = 'none' | 'tempo_up' | 'tempo_down' | 'next_pattern' | 'prev_pattern' | 'randomize' | 'clear' | 'toggle_play';

import type { Brief } from './brief';

export interface Project {
  format: 1;
  name: string;
  personality: 'beat_machine' | 'melodic_synth' | 'effects_box' | 'pocket_synth' | 'midi_controller' | 'rhythm_game' | 'addon_mod' | 'toolkit' | string;
  volume: number;
  demo_lock?: boolean;                             // only pads and PLAY work, so a demo can't be changed by accident
  sounds: Record<string, SoundRecipe>;
  pads: (string | null)[];                         // 16 entries, 0 = bottom-left, left to right, then up a row
  beat: {
    tempo: number;                                 // 60..180
    swing: number;                                 // 0..0.6
    current: number;
    chain: number[];
    patterns: Record<string, string>[];            // sound -> 16 chars of 'x' / '.'
  };
  knobs: { tone: Mapping; decay: Mapping; fx: Mapping };
  moves: { when: 'live' | 'always'; tilt_x: Mapping; tilt_y: Mapping; shake: Action; tap: Action };
  hand: {
    swipe_up: Action; swipe_down: Action; swipe_left: Action; swipe_right: Action;
    distance: Mapping; colour: 'none' | 'pick_kit';
  };
  fx: { echo: { mix: number; time_ms: number; feedback: number }; crush: number; drive: number };
  screen: { boot_text: string; logo: number[] | null; play_view: 'grid' | 'sound' | 'bpm' | 'message' };
  midi: { enabled: boolean; channel: number; pad_notes: number[]; knob_cc: number[] };
  music?: { key: string; scale: string };          // the key code asks for notes in (box.music); default A minor_pent
  brief?: Brief;                                   // app data: team id, community card and pitch lines; the box ignores it
}

export const STEPS = 16;
export const PAD_COUNT = 16;
