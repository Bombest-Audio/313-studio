// Turning a CircuitPython traceback into one plain-English sentence for students, plus the line to highlight.
// Keep the known-names lists in step with docs/box-api.md.

export interface FriendlyError {
  line: number | null;
  kind: string;          // AttributeError, NameError, ...
  raw: string;           // the last line of the traceback
  message: string;       // what we show
  fix?: { from: string; to: string };   // a one-click fix when we're confident
}

export const KNOWN: Record<string, string[]> = {
  Beat: ['tempo', 'swing', 'playing', 'step', 'current', 'patterns', 'play', 'stop', 'toggle_play', 'next_pattern',
    'prev_pattern', 'select', 'queue', 'add_empty', 'step_ms', 'sounds_at', 'toggle', 'set_step', 'is_on', 'clear', 'randomize'],
  Sound: ['pitch', 'note', 'decay', 'attack', 'tone', 'volume', 'fx', 'wave', 'play', 'stop', 'tweak'],
  Sounds: ['make', 'names'],
  Screen: ['text', 'number', 'clear'],
  Motion: ['tilt_x', 'tilt_y', 'shaking'],
  Hand: ['distance', 'light', 'colour', 'color'],
  Knobs: ['one', 'two', 'three', 'tone', 'decay', 'fx'],
  Effects: ['set', 'drive', 'lofi', 'echo', 'repeats', 'time'],
  Pads: ['sound', 'assign', 'pressed'],
  Midi: ['note_on', 'note_off', 'cc'],
  Addons: ['names'],
  Touch: ['touched'],
  Distance: ['mm'],
  Weather: ['temp_c', 'humidity'],
  Gamepad: ['buttons', 'stick'],
  Heart: ['ir'],
  Nfc: ['tag'],
  Music: ['key', 'scale'],
  module: ['beat', 'sounds', 'pads', 'knobs', 'effects', 'motion', 'hand', 'screen', 'midi', 'addons', 'music', 'note', 'on_pad', 'on_step',
    'on_release', 'on_key', 'on_swipe', 'on_shake', 'on_tap', 'on_start', 'every'],
};

/** Words a call can take by name: box.sounds.make("bass", like="pluck", note="C3") and sound.tweak(bright=1). */
export const KEYWORDS = ['like', 'note', 'up', 'bright', 'punch', 'length', 'space', 'fat', 'grit', 'motion', 'octave', 'louder'];

const FRIENDLY_OBJECT: Record<string, string> = {
  Beat: 'the beat', Sound: 'a sound', Sounds: 'the sounds', Screen: 'the screen', Motion: 'the motion sensor', Hand: 'the hand sensor',
  Knobs: 'the knobs', Effects: 'the effects', Pads: 'the pads', Midi: 'MIDI', Music: 'the music', Addons: 'the add-ons',
  Touch: 'the touch add-on', Distance: 'the distance add-on', Weather: 'the weather add-on',
  Gamepad: 'the gamepad add-on', Heart: 'the pulse add-on', Nfc: 'the NFC add-on', module: 'box',
};

export function editDistance(a: string, b: string): number {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}

export function closest(word: string, options: string[]): string | null {
  let best: string | null = null;
  let bestD = Infinity;
  for (const o of options) {
    const dist = editDistance(word, o);
    if (dist < bestD) [best, bestD] = [o, dist];
  }
  return best !== null && bestD <= Math.max(2, Math.floor(word.length / 3)) ? best : null;
}

export function errorLine(traceback: string, file = 'my_box.py'): number | null {
  const re = new RegExp(`File "[^"]*${file.replace('.', '\\.')}", line (\\d+)`, 'g');
  let m: RegExpExecArray | null;
  let line: number | null = null;
  while ((m = re.exec(traceback))) line = Number(m[1]);
  return line;
}

export function explain(traceback: string): FriendlyError {
  const lines = traceback.trim().split('\n').map((l) => l.trim()).filter(Boolean);
  const raw = lines[lines.length - 1] ?? traceback;
  const line = errorLine(traceback);
  const at = line ? `Line ${line}: ` : '';
  const [kind, ...restParts] = raw.split(':');
  const rest = restParts.join(':').trim();

  if (kind === 'AttributeError') {
    // CPython: "'Beat' object has no attribute 'tempoo'"   CircuitPython: "'Beat' object has no attribute 'tempoo'"
    const m = rest.match(/'(\w+)' object has no attribute '(\w+)'/) ?? rest.match(/'(module)' object has no attribute '(\w+)'/);
    if (m) {
      const [, type, attr] = m;
      const guess = closest(attr, KNOWN[type] ?? []);
      const who = FRIENDLY_OBJECT[type] ?? `a ${type}`;
      return {
        line, kind, raw,
        message: `${at}${capital(who)} ${who.endsWith('s') ? 'have' : 'has'} no setting called ${attr}.` + (guess ? ` Did you mean ${guess}?` : ''),
        fix: guess ? { from: attr, to: guess } : undefined,
      };
    }
    // The box's own words (lib/box/api.py): "effects has no setting called ehco. Try one of: set, drive, lofi"
    const custom = rest.match(/^(a )?(\w+) has no setting called (\w+)\. Try one of: (.+)$/);
    if (custom) {
      const [, one, thing, attr, names] = custom;
      const who = one ? `A ${thing} has` : `The ${thing} ${thing.endsWith('s') ? 'have' : 'has'}`;
      const guess = closest(attr, names.split(', '));
      return {
        line, kind, raw,
        message: `${at}${who} no setting called ${attr}. ${guess ? `Did you mean ${guess}?` : `Try one of: ${names}`}`,
        fix: guess ? { from: attr, to: guess } : undefined,
      };
    }
    if (/has no setting called \w+/.test(rest)) return { line, kind, raw, message: `${at}${rest}` };
  }
  if (kind === 'NameError') {
    const m = rest.match(/name '(\w+)'/);
    const name = m?.[1] ?? 'that name';
    const guess = m ? closest(name, ['box', 'True', 'False', 'None', 'print', 'range', 'len']) : null;
    return {
      line, kind, raw,
      message: `${at}Python doesn't know ${name}.` + (guess ? ` Did you mean ${guess}?` : ' Check the spelling, or set it before you use it.'),
      fix: guess ? { from: name, to: guess } : undefined,
    };
  }
  if (kind === 'IndentationError')
    return { line, kind, raw, message: `${at}The spacing at the start of this line is off. Lines inside a def or if move in by 4 spaces.` };
  if (kind === 'SyntaxError')
    return { line, kind, raw, message: `${at}Python can't read this line. Look for a missing colon at the end, or a bracket or quote that isn't closed.` };
  if (kind === 'KeyError')
    return { line, kind, raw, message: `${at}${rest.replace(/^['"]|['"]$/g, '') || 'That name is not in the list.'}` };
  if (kind === 'TypeError') {
    // CPython: "make() got an unexpected keyword argument 'lik'"   CircuitPython: "unexpected keyword argument 'lik'"
    const word = rest.match(/unexpected keyword argument '(\w+)'/)?.[1];
    if (word) {
      const guess = closest(word, KEYWORDS);
      return {
        line, kind, raw,
        message: `${at}${word} is not a word this call takes.` + (guess ? ` Did you mean ${guess}?` : ` Try one of: ${KEYWORDS.join(', ')}.`),
        fix: guess ? { from: word, to: guess } : undefined,
      };
    }
  }
  if (kind === 'TypeError')
    return { line, kind, raw, message: `${at}Something got the wrong kind of value (${rest}). Check numbers vs words, and the brackets on function calls.` };
  if (kind === 'ValueError') {
    // The box's own words (lib/box/notes.py): "tweak: there is no move called brigt. Did you mean bright? Moves: ..."
    // and (lib/box/project.py) 'like "pluk" is not a preset. Did you mean "pluck"?'
    const move = rest.match(/there is no move called (\w+)\. Did you mean (\w+)\?/);
    const preset = rest.match(/"(\w+)" is not a preset\. Did you mean "(\w+)"\?/);
    const [, wrong, guess] = move ?? preset ?? [];
    if (wrong && guess)
      return {
        line, kind, raw,
        message: `${at}There is no ${move ? 'move' : 'preset'} called ${wrong}. Did you mean ${guess}?`,
        fix: { from: wrong, to: guess },
      };
  }
  if (kind === 'ValueError')
    return { line, kind, raw, message: `${at}That value isn't allowed here (${rest}).` };
  if (kind === 'ZeroDivisionError')
    return { line, kind, raw, message: `${at}This divides by zero. Check the number after the /.` };
  return { line, kind: kind || 'Error', raw, message: `${at}${raw}` };
}

function capital(s: string) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
