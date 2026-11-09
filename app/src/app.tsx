// 313 Studio shell: connection, project state, and the panels. Panels live in src/ui/.
import { useEffect, useRef, useState } from 'preact/hooks';
import { BoxConnection, serialSupported } from './serial/connection';
import type { BoxMessage } from './serial/link';
import { saveFiles } from './serial/rawRepl';
import { setPath, starter, STARTER_MY_BOX } from './project/starter';
import type { Project } from './project/types';
import { VirtualBox } from './audio/virtualBox';
import { explain, type FriendlyError } from './errors/friendly';
import { load, store } from './storage';
import { Connect } from './ui/Connect';
import { LiveBox, type Live } from './ui/LiveBox';
import { Sounds } from './ui/Sounds';
import { Beat } from './ui/Beat';
import { Code } from './ui/Code';

type Panel = 'play' | 'sounds' | 'beat' | 'code';
const PANELS: [Panel, string][] = [['play', 'Play'], ['sounds', 'Sounds'], ['beat', 'Beat'], ['code', 'Code']];

const virtualBox = new VirtualBox();

export function App() {
  const [conn, setConn] = useState<BoxConnection | null>(null);
  const [virtual, setVirtual] = useState(false);
  const [hello, setHello] = useState<{ engine: string; project: string } | null>(null);
  const [project, setProject] = useState<Project>(() => load('project', starter()));
  const [code, setCode] = useState<string>(() => load('my_box', STARTER_MY_BOX));
  const [panel, setPanel] = useState<Panel>('play');
  const [consoleText, setConsoleText] = useState('');
  const [error, setError] = useState<FriendlyError & { traceback: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [live, setLive] = useState<Live>({ lit: [], knobs: [0, 0, 0], tilt: [0, 0], prox: 0, light: 0, last: '', step: -1 });
  const projectRef = useRef(project);
  projectRef.current = project;

  useEffect(() => store('project', project), [project]);
  useEffect(() => store('my_box', code), [code]);

  function onMessage(m: BoxMessage) {
    if ('hello' in m) setHello({ engine: m.hello.engine, project: m.hello.project });
    else if ('ev' in m && m.ev === 'pad') {
      const name = projectRef.current.pads[m.n] ?? 'empty';
      setLive((l) => ({ ...l, lit: m.on ? [...l.lit, m.n] : l.lit.filter((n) => n !== m.n), last: m.on ? `Pad ${m.n + 1} · ${name}` : l.last }));
    } else if ('ev' in m && m.ev === 'key') setLive((l) => ({ ...l, last: m.on ? `${m.name} key` : l.last }));
    else if ('ev' in m && m.ev === 'swipe') setLive((l) => ({ ...l, last: `Swipe ${m.dir}` }));
    else if ('ev' in m && m.ev === 'shake') setLive((l) => ({ ...l, last: 'Shake' }));
    else if ('s' in m) setLive((l) => ({ ...l, knobs: m.s.knobs, tilt: m.s.tilt, prox: m.s.prox, light: m.s.light }));
    else if ('step' in m) setLive((l) => ({ ...l, step: m.step }));
    else if ('err' in m) {
      setError({ ...explain(m.err.text), traceback: m.err.text });
      setConsoleText((t) => t + m.err.text + '\n');
    } else if ('log' in m) setConsoleText((t) => t + m.log + '\n');
  }

  async function connect() {
    try {
      const c = await BoxConnection.request();
      c.onMessage = onMessage;
      c.onConsole = (text) => setConsoleText((t) => (t + text).slice(-20000));
      c.onClose = () => {
        setConn(null);
        setHello(null);
      };
      setConn(c);
      setVirtual(false);
      await c.send({ cmd: 'hello' });
      await c.send({ cmd: 'watch', on: true });
    } catch (e) {
      if ((e as Error).name !== 'NotFoundError') alert((e as Error).message);   // NotFoundError = picker cancelled
    }
  }

  function change(path: string, value: unknown) {
    try {
      setProject((p) => setPath(p, path, value));
      conn?.send({ set: path, v: value });
    } catch (e) {
      console.warn(e);
    }
  }

  function playSound(name: string, where: 'box' | 'here' = conn ? 'box' : 'here') {
    if (where === 'box' && conn) conn.send({ cmd: 'play', sound: name });
    else virtualBox.play(project.sounds[name]);
  }

  async function writeToBox(files: { path: string; data: string }[], label: string) {
    if (!conn) return;
    setBusy(label);
    setError(null);
    try {
      await saveFiles(conn, files);
      setConsoleText((t) => t + `\n--- ${label}: done, box restarting ---\n`);
    } catch (e) {
      setConsoleText((t) => t + `\n--- ${label} failed: ${(e as Error).message} ---\n`);
    } finally {
      setBusy(null);
      setTimeout(() => conn.send({ cmd: 'watch', on: true }), 2500);
    }
  }

  const saveAll = () =>
    writeToBox([{ path: '/project.json', data: JSON.stringify(project, null, 1) }, { path: '/my_box.py', data: code }], 'Save to box');
  const runCode = () => writeToBox([{ path: '/my_box.py', data: code }], 'Run');

  if (!conn && !virtual) return <Connect supported={serialSupported()} onConnect={connect} onVirtual={() => setVirtual(true)} />;

  return (
    <div class="shell">
      <header class="top">
        <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
        <strong>{project.name}</strong>
        <span class="spacer" />
        {conn ? (
          <span class="pill ok"><span class="dot" />Box connected{hello ? ` · engine ${hello.engine}` : ''}</span>
        ) : (
          <button class="pill off" onClick={connect}><span class="dot" />Virtual box · connect a real one</button>
        )}
        <button class="btn primary" disabled={!conn || !!busy} onClick={saveAll}>{busy ?? 'Save to box'}</button>
      </header>
      <div class="body">
        <nav class="nav" aria-label="Panels">
          {PANELS.map(([id, label]) => (
            <button key={id} aria-current={panel === id ? 'page' : undefined} onClick={() => setPanel(id)}>{label}</button>
          ))}
        </nav>
        <main>
          {panel === 'play' && <LiveBox project={project} live={live} onPad={(n) => project.pads[n] && playSound(project.pads[n]!)} />}
          {panel === 'sounds' && <Sounds project={project} onChange={change} onPlay={playSound} connected={!!conn} />}
          {panel === 'beat' && <Beat project={project} step={live.step} onChange={change}
            onTransport={(a) => (conn ? conn.send({ cmd: 'beat', action: a }) : undefined)} />}
          {panel === 'code' && <Code project={project} code={code} onCode={setCode} onRun={runCode} busy={busy}
            connected={!!conn} consoleText={consoleText} error={error} onClearError={() => setError(null)} />}
        </main>
      </div>
    </div>
  );
}
