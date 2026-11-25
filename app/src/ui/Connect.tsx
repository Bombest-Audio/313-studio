export function Connect(props: { supported: boolean; starting?: boolean; onConnect: () => void; onVirtual: () => void; onSimulator?: () => void }) {
  return (
    <div class="connect">
      <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
      <h1 style={{ fontSize: '48px', lineHeight: 1.05 }}>Make your 313 Box sound like you.</h1>
      <ol>
        <li>Use the USB-C data cable to plug the box into the Chromebook.</li>
        <li>The cable turns the box on. Wait for the pad grid after the <b>313</b> animation.</li>
        <li>Press <b>Connect my box</b>, pick <b>313 Box</b> in Chrome's list, then <b>Connect</b>.</li>
      </ol>
      {props.supported ? (
        <button class="btn primary" style={{ height: '56px', fontSize: '18px' }} disabled={props.starting} onClick={props.onConnect}>Connect my box</button>
      ) : (
        <p class="hint">This browser can't talk to the box. Open 313 Studio in Chrome on the Chromebook.</p>
      )}
      {props.onSimulator && <button class="btn" disabled={props.starting} onClick={props.onSimulator}>Connect to the pretend box (developer)</button>}
      <button class="btn" disabled={props.starting} onClick={props.onVirtual}>
        {props.starting ? 'Starting the virtual box...' : 'No box right now? Use the virtual box'}
      </button>
      {props.starting && <p class="hint" role="status">The first time can take up to a minute.</p>}
      <p><a href="/lessons/index.html" target="_blank" rel="noopener">Lessons (opens a new tab)</a></p>
      <p class="hint">Chrome asks before it connects. Nothing to install, no account.</p>
    </div>
  );
}
