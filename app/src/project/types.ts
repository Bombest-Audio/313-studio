// project.json, as the app sees it. Mirror of firmware/CIRCUITPY/lib/box/project.py and docs/project-format.md.
export type Wave = 'sine' | 'triangle' | 'square' | 'saw' | 'noise' | 'clip' | 'kit';

export interface Layer {
  wave: Exclude<Wave, 'clip' | 'kit'>;
  pitch: number;
  decay_ms: number;
  volume: number;
}

export interface SoundRecipe {
  wave: Wave;
  pitch: number;                                   // Hz. For wave "kit": the drum's root_hz plays it as made
  drop?: { octaves: number; ms: number } | null;  // start this many octaves up, fall to pitch over ms
  attack_ms?: number;
  decay_ms: number;                                // for wave "kit": LENGTH, which can only make the drum shorter
  tone_hz?: number;                                // low-pass cutoff, 0 = off
  resonance?: number;
  volume: number;                                  // 0..1
  fx?: number;                                     // effect send 0..1
  layer?: Layer | null;
  choke?: string | null;                           // sounds in one choke group cut each other off
  clip?: string | null;                            // file in /sounds on the box, for wave "clip"
  kit?: string;                                    // for wave "kit": a voice in firmware/CIRCUITPY/sounds/kit/kit.json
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
  brief?: Brief;                                   // app data: team id, community card and pitch lines; the box ignores it
}

export const STEPS = 16;
export const PAD_COUNT = 16;
