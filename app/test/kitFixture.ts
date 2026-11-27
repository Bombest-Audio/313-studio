// A kit.json in the shape firmware/CIRCUITPY/sounds/kit/kit.json has (docs/project-format.md), with made-up numbers,
// so the tests do not change when the kit is re-baked. Notes are left out: the app never reads them.
const voice = (root_hz: number, length_ms: number, choke: string | null = null) => ({ root_hz, length_ms, choke, level: 1, notes: [] });

export const KIT_JSON = {
  version: 1,
  rate: 22050,
  tables: {},
  voices: {
    kick: voice(50, 500), snare: voice(180, 300), clap: voice(1000, 400),
    hat_closed: voice(8000, 80, 'hats'), hat_open: voice(8000, 600, 'hats'), cymbal: voice(5000, 1500),
    tom_low: voice(90, 400), tom_mid: voice(130, 350), tom_high: voice(175, 300),
    conga_low: voice(175, 250), conga_mid: voice(260, 220), conga_high: voice(350, 200),
    rim: voice(1700, 60), clave: voice(2500, 120), cowbell: voice(540, 400), maracas: voice(9000, 90),
  },
};

/** The drums the kit contract names, in pad order. */
export const CONTRACT_DRUMS = Object.keys(KIT_JSON.voices);
