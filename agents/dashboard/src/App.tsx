import { useCallback, useEffect, useState } from 'react';
import { api, getSession, setSession, type Session } from './api';
import { Confirm, useToast } from './ui';
import { Today, Agents, Approvals, Ads, Tests, Ideas, Creatives, Reports, Settings, Posting } from './screens';
// Bundled, so the logo shows wherever the dashboard is mounted.
import logo from './logo.png';

// Two departments share one team screen: Ads (money, approvals, tests) and Posting (today's video, the feed).
const GROUPS: { label: string; tabs: readonly string[] }[] = [
  { label: '', tabs: ['Today', 'Agents'] },
  { label: 'Ads', tabs: ['Approvals', 'Ads', 'Tests'] },
  { label: 'Posting', tabs: ['Posting', 'Creatives'] },
  { label: '', tabs: ['Ideas', 'Reports', 'Settings'] },
];
const TABS = ['Today', 'Agents', 'Approvals', 'Ads', 'Tests', 'Posting', 'Creatives', 'Ideas', 'Reports', 'Settings'] as const;
type Tab = typeof TABS[number];

export default function App() {
  const [session, setSess] = useState<Session | null>(() => getSession());
  const [tab, setTab] = useState<Tab>(() => (localStorage.getItem('agents_tab') as Tab) || 'Today');
  const [health, setHealth] = useState<any>(null);
  const [pending, setPending] = useState(0);
  const [postsWaiting, setPostsWaiting] = useState(0);
  const [stopArm, setStopArm] = useState(false);
  const { toast, show } = useToast();

  useEffect(() => { localStorage.setItem('agents_tab', tab); }, [tab]);
  useEffect(() => {
    const out = () => setSess(null);
    window.addEventListener('agents:logout', out);
    return () => window.removeEventListener('agents:logout', out);
  }, []);

  const refreshHealth = useCallback(async () => {
    try { setHealth(await api.health()); } catch { /* offline */ }
    if (getSession()) {
      try { const p = await api.proposals('proposed'); setPending(p.proposals.length); } catch { /* ignore */ }
      try { const p = await api.posts(); setPostsWaiting(p.posts.filter((x: any) => x.status === 'rendered').length); } catch { /* ignore */ }
    }
  }, []);
  useEffect(() => { refreshHealth(); const id = setInterval(refreshHealth, 15000); return () => clearInterval(id); }, [refreshHealth, session]);

  if (!session) return <Login onDone={(s) => { setSession(s); setSess(s); }} locked={health?.dashboard_locked} />;

  const stopAll = async () => {
    setStopArm(false);
    try {
      const r = await api.stop();
      show(`Stop switch ON · ${r.pauses.length} pause request(s) sent to the runner (${r.runner_mode} mode)`);
      refreshHealth();
    } catch (e: any) { show(e.message, true); }
  };
  const clearStop = async () => {
    try { await api.stopClear(); show('Stop switch cleared'); refreshHealth(); } catch (e: any) { show(e.message, true); }
  };

  return (
    <>
      <header className="top">
        <div className="brand"><img src={logo} alt="Feelivate" />Feelivate · Marketing agents</div>
        <nav className="tabs">
          {GROUPS.map((g, gi) => (
            <span key={gi} className="group">
              {g.label && <span className="glabel">{g.label}</span>}
              {g.tabs.map((t) => (
                <button key={t} className={t === tab ? 'on' : ''} onClick={() => setTab(t as Tab)}>
                  {t}
                  {t === 'Approvals' && pending > 0 && <span className="n">{pending}</span>}
                  {t === 'Posting' && postsWaiting > 0 && <span className="n">{postsWaiting}</span>}
                </button>
              ))}
            </span>
          ))}
        </nav>
        <div className="spacer" />
        <span className="who">{health?.runner_mode === 'live' ? <b style={{ color: '#7ee2a8' }}>LIVE</b> : <b>DRY RUN</b>} · <b>{session.name}</b>{session.approver ? '' : ' (view only)'}</span>
        {health?.kill_switch
          ? <button className="stop armed" onClick={clearStop} title="Stop switch is ON. Click to clear.">ADS STOPPED · clear</button>
          : <button className="stop" onClick={() => setStopArm(true)} disabled={!session.approver}>STOP ALL ADS</button>}
        <button className="ghost sm" style={{ color: '#ddd', borderColor: '#444' }} onClick={() => { setSession(null); setSess(null); }}>Sign out</button>
      </header>
      <main className="wrap">
        {tab === 'Today' && <Today health={health} session={session} show={show} onRefresh={refreshHealth} go={setTab} />}
        {tab === 'Agents' && <Agents session={session} show={show} />}
        {tab === 'Approvals' && <Approvals session={session} show={show} onChange={refreshHealth} />}
        {tab === 'Ads' && <Ads />}
        {tab === 'Tests' && <Tests session={session} show={show} />}
        {tab === 'Posting' && <Posting session={session} show={show} onChange={refreshHealth} />}
        {tab === 'Ideas' && <Ideas session={session} show={show} />}
        {tab === 'Creatives' && <Creatives session={session} show={show} />}
        {tab === 'Reports' && <Reports />}
        {tab === 'Settings' && <Settings session={session} show={show} onChange={refreshHealth} />}
      </main>
      {stopArm && (
        <Confirm
          title="Stop all ads?"
          danger
          yes="Yes, stop everything"
          onNo={() => setStopArm(false)}
          onYes={stopAll}
          body={<>Every active ad gets a pause request approved in your name and the runner pauses it now. Nothing else can change while the stop switch is on. This counts as your yes.</>}
        />
      )}
      {toast && <div className={`toast ${toast.bad ? 'bad' : ''}`}>{toast.msg}</div>}
    </>
  );
}

function Login({ onDone, locked }: { onDone: (s: Session) => void; locked?: boolean }) {
  const [name, setName] = useState(localStorage.getItem('agents_name') || '');
  const [pw, setPw] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const go = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr('');
    try {
      const r = await api.login(pw, name);
      localStorage.setItem('agents_name', r.name);
      onDone({ key: pw, name: r.name, approver: r.approver });
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="login">
      <form className="card" onSubmit={go}>
        <img src={logo} alt="" style={{ width: 40, height: 40, borderRadius: 10, marginBottom: 10 }} />
        <h1>Feelivate · Marketing agents</h1>
        <p>Sign in to see what the team is doing and to say yes or no.</p>
        {locked && <p style={{ color: 'var(--bad)' }}>The dashboard is locked until MK_DASHBOARD_PASSPHRASE is set on the server.</p>}
        <div className="form" style={{ gridTemplateColumns: '1fr' }}>
          <label>Your name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Aman" required /></label>
          <label>Passphrase<input type="password" value={pw} onChange={(e) => setPw(e.target.value)} required /></label>
        </div>
        {err && <p style={{ color: 'var(--bad)', margin: '10px 0 0' }}>{err}</p>}
        <button className="btn" style={{ width: '100%', marginTop: 14 }} disabled={busy}>Sign in</button>
      </form>
    </div>
  );
}
