import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type Session } from './api';
import { Pill, ago, fmtClock, fmtMoney, fmtTime, statusPill, verdictPill } from './ui';

type Show = (msg: string, bad?: boolean) => void;

function usePoll<T>(fn: () => Promise<T>, ms: number, deps: any[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState('');
  const load = useCallback(async () => { try { setData(await fn()); setErr(''); } catch (e: any) { setErr(e.message); } }, deps); // eslint-disable-line
  useEffect(() => { load(); const id = setInterval(load, ms); return () => clearInterval(id); }, [load, ms]);
  return { data, err, reload: load };
}

// ── Today ─────────────────────────────────────────────────────────────────────

export function Today({ health, session, show, onRefresh, go }: { health: any; session: Session; show: Show; onRefresh: () => void; go: (t: any) => void }) {
  const { data: n, reload } = usePoll(() => api.today(), 20000);
  const { data: props, reload: reloadProps } = usePoll(() => api.proposals('proposed'), 20000);
  const { data: brief } = usePoll(() => api.brief(), 60000);
  const { data: st } = usePoll(() => api.settings(), 60000);
  if (!n) return <p className="muted">Loading…</p>;
  const cur = n.currency;
  const m = n.money, r = n.results, t = n.tracking;
  const trackKind = t.result === 'ok' ? 'ok' : t.result === 'warning' || t.result === 'no_data' ? 'warn' : 'bad';
  const decide = async (id: number, yes: boolean) => {
    try { yes ? await api.approve(id) : await api.reject(id); show(yes ? `#${id} approved — runner started (${health?.runner_mode})` : `#${id} rejected`); reloadProps(); reload(); onRefresh(); }
    catch (e: any) { show(e.message, true); }
  };
  const env = st?.env || {};
  const checks = [
    { ok: !!env.MK_DATABASE_URL, what: 'Agents’ own database + file storage (Supabase)', how: 'MK_DATABASE_URL, SUPABASE_URL and SUPABASE_SERVICE_KEY on the server. Until then the agents write into the product’s database.' },
    { ok: !!env.META_READ_TOKEN, what: 'Meta read token + ad account id', how: 'Settings → env on the server (META_READ_TOKEN, META_AD_ACCOUNT_ID). Until then: no ad numbers.' },
    { ok: !!env.ANTHROPIC_API_KEY, what: 'Model key (Claude)', how: 'MK_ANTHROPIC_API_KEY on the server. Without it the agents still run; reports come from the template.' },
    { ok: !!env.RESEND_API_KEY && !!(st?.settings?.report_emails), what: 'Report emails', how: 'Settings → report_emails. The daily page goes there at 07:30.' },
    { ok: !!brief?.brief?.approved_at, what: 'App brief approved', how: 'Settings → Brief → Approve. The planner and runner refuse ad text outside the allowed claims until then.' },
    { ok: !!st?.app?.handover_done && !!env.META_WRITE_TOKEN, what: 'Live changes (handover + write token)', how: 'Only after the agency stops editing ads. Until then every approved change is a dry run.', warn: true },
  ];
  return (
    <>
      <div className="grid g4">
        <div className="card"><h3>Spent yesterday</h3><div className="kpi">{fmtMoney(m.spent_yesterday, cur)}<small>limit {fmtMoney(m.daily_cap, cur)}</small></div><div className="sub">{fmtMoney(m.spent_week, cur)} this week · {fmtMoney(m.spent_month, cur)} this month (limit {fmtMoney(m.monthly_cap, cur)})</div></div>
        <div className="card"><h3>Real sign-ups</h3><div className="kpi">{r.signups_yesterday}<small>yesterday</small></div><div className="sub">{r.signups_week} this week · {r.from_ads_week} from ads · {r.first_plans_week} locked a week</div></div>
        <div className="card"><h3>Cost per ad sign-up</h3><div className="kpi">{r.cost_per_signup_week !== null ? fmtMoney(r.cost_per_signup_week, cur) : '—'}<small>target {fmtMoney(r.target_cost, cur)}</small></div><div className="sub">this week · per locked week: {r.cost_per_plan_week !== null ? fmtMoney(r.cost_per_plan_week, cur) : '—'}</div></div>
        <div className="card"><h3>Tracking</h3><div className="kpi"><Pill kind={trackKind as any}>{t.result.replace('_', ' ')}</Pill></div><div className="sub">Meta {t.meta} · app {t.app} · {t.note}</div></div>
      </div>

      <div className="section">
        <h2>Needs your yes <span className="hint">{props?.proposals?.length || 0} waiting · {health?.runner_mode === 'live' ? 'changes go to Meta' : 'dry run: the runner only logs what it would do'}</span></h2>
        {!props?.proposals?.length && <div className="card empty">Nothing waiting. The manager proposes changes after the 07:20 run when an ad crosses a rule.</div>}
        <div className="grid g2">
          {props?.proposals?.map((p: any) => (
            <div className="prop" key={p.id}>
              <div className="kind">#{p.id} · {p.type.replace('_', ' ')}</div>
              <div className="why">{p.reason}</div>
              <div className="meta">proposed by {p.proposed_by} · expires {fmtTime(p.expires_at)}</div>
              <div className="acts">
                <button className="btn ok sm" disabled={!session.approver} onClick={() => decide(p.id, true)}>Approve</button>
                <button className="ghost sm" disabled={!session.approver} onClick={() => decide(p.id, false)}>Reject</button>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="section">
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <h2 style={{ margin: 0 }}>Ads this week <span className="hint">7 days · the app's sign-ups are the true count</span></h2>
          {session.approver && n.meta_configured && <button className="ghost sm" onClick={async () => { try { await api.refresh(); show('Fetching from Meta — collector → checker → analyst (about a minute)'); setTimeout(() => { reload(); onRefresh(); }, 20000); } catch (e: any) { show(e.message, true); } }}>Refresh from Meta</button>}
        </div>
        <div className="card tablewrap">
          {!n.ads.length ? <div className="empty">{n.meta_configured ? 'No ad results in memory yet — press Refresh from Meta (the collector also runs every day at 06:30).' : 'No ad results: the Meta read token is not set yet. Sign-ups are still counted.'}</div> : (
            <table><thead><tr><th>Ad</th><th className="num">Spent</th><th className="num">Sign-ups</th><th className="num">Meta says</th><th className="num">Each</th><th>Verdict</th></tr></thead>
              <tbody>{n.ads.map((a: any) => (
                <tr key={a.meta_ad_id}><td><b>{a.name}</b><div className="muted" style={{ fontSize: 12 }}>{a.verdict_reason}</div></td><td className="num">{fmtMoney(a.spend, cur)}</td><td className="num">{a.signups}</td><td className="num">{a.meta_signups}</td><td className="num">{a.cost_per_signup ? fmtMoney(a.cost_per_signup, cur) : '—'}</td><td>{verdictPill(a.verdict)}</td></tr>
              ))}</tbody></table>
          )}
        </div>
      </div>

      <div className="grid g2 section">
        <div className="card">
          <h3>Where sign-ups came from · 14 days</h3>
          {!n.sources?.length ? <div className="empty">No sign-ups in the last 14 days.</div> : (
            <table><thead><tr><th>Source</th><th className="num">Sign-ups</th><th className="num">Locked a week</th></tr></thead>
              <tbody>{n.sources.map((s: any) => <tr key={s.source}><td>{s.source}</td><td className="num">{s.signups}</td><td className="num">{s.first_plans}</td></tr>)}</tbody></table>
          )}
        </div>
        <div className="card">
          <h3>Setup</h3>
          {checks.map((c) => (
            <div className="check" key={c.what}><span className={`s ${c.ok ? 'ok' : c.warn ? 'warn' : 'bad'}`} /><div className="what"><div>{c.what}</div>{!c.ok && <div className="how">{c.how}</div>}</div></div>
          ))}
          <div className="row" style={{ marginTop: 10 }}>
            <button className="ghost sm" onClick={() => go('Settings')}>Open settings</button>
            <button className="ghost sm" onClick={() => go('Agents')}>Watch the agents</button>
          </div>
          <div className="muted" style={{ fontSize: 12, marginTop: 10 }}>Next runs: daily {fmtTime(n.next_runs?.daily)} · weekly {fmtTime(n.next_runs?.weekly)}</div>
        </div>
      </div>
    </>
  );
}

// ── Agents (live) ─────────────────────────────────────────────────────────────

export function Agents({ session, show }: { session: Session; show: Show }) {
  const { data: ag, reload } = usePoll(() => api.agents(), 4000);
  const [events, setEvents] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [running, setRunning] = useState<string[]>([]);
  const last = useRef(0);
  const feedRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const a = await api.activity(last.current);
        if (!alive) return;
        if (a.events.length) {
          setEvents((prev) => [...prev, ...a.events].slice(-400));
          last.current = a.events[a.events.length - 1].id;
          setTimeout(() => { feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: 'smooth' }); }, 50);
        }
        setRuns(a.runs); setRunning(a.running);
      } catch { /* ignore */ }
    };
    tick();
    const id = setInterval(tick, 3000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const run = async (name: string) => {
    try { await api.run(name); show(`${name} started`); setTimeout(reload, 800); } catch (e: any) { show(e.message, true); }
  };
  return (
    <>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h2 style={{ margin: 0 }}>The team <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>live · {ag?.runner_mode === 'live' ? 'LIVE mode' : 'dry-run mode'}</span></h2>
        <div className="row">
          <button className="btn sm" disabled={!session.approver || running.includes('daily')} onClick={() => run('daily')}>Run the daily cycle now</button>
          <button className="ghost sm" disabled={!session.approver || running.includes('weekly')} onClick={() => run('weekly')}>Run the weekly cycle</button>
        </div>
      </div>
      {[['ads', 'Ads department · spends money only after a yes'], ['posting', 'Posting department · one new video a day, posted after a yes'], ['shared', 'Shared · ideas and the weekly test']].map(([dept, label]) => (
        <div key={dept}>
          <div className="dept">{label}</div>
          <div className="grid g4">
            {ag?.agents?.filter((a: any) => a.dept === dept).map((a: any) => {
              const live = a.running || running.includes(a.name);
              return (
                <div className="card agent" key={a.name}>
                  <div className="name"><span className={`dot ${live ? 'live' : a.last?.status || ''}`} />{a.title}</div>
                  <div className="sub" style={{ marginTop: 0 }}>{a.does}</div>
                  <div className="muted" style={{ fontSize: 12 }}>{a.when}</div>
                  <div style={{ fontSize: 12.5 }}>
                    {live ? <Pill kind="live">running now</Pill> : a.last ? <>{statusPill(a.last.status)} <span className="muted">{ago(a.last.ended_at || a.last.started_at)}</span></> : <Pill kind="mute">never ran</Pill>}
                  </div>
                  {a.last?.summary && <div style={{ fontSize: 12.5 }}>{a.last.summary}</div>}
                  {a.last?.error && <div style={{ fontSize: 12, color: 'var(--bad)' }}>{a.last.error}</div>}
                  {a.last?.cost > 0 && <div className="muted" style={{ fontSize: 11.5 }}>{a.last.model} · {a.last.tokens_in + a.last.tokens_out} tokens · ${a.last.cost.toFixed(4)}</div>}
                  {a.name !== 'runner' && <button className="ghost sm" style={{ alignSelf: 'flex-start' }} disabled={!session.approver || live} onClick={() => run(a.name)}>Run now</button>}
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <div className="section grid g2">
        <div>
          <h2 style={{ fontSize: 16, margin: '0 0 10px' }}>What is happening <span className="hint" style={{ fontSize: 12.5, color: 'var(--ink-3)', fontWeight: 500 }}>every step, as it happens</span></h2>
          <div className="feed" ref={feedRef}>
            {!events.length && <div className="empty">No activity yet. Press “Run the daily cycle now” to watch the team work.</div>}
            {events.map((e) => (
              <div className={`ev ${e.level}`} key={e.id}>
                <div className="t">{fmtClock(e.ts)}</div>
                <div className="a">{e.agent}</div>
                <div><div className="m">{e.message}</div>{e.data && <div className="d">{JSON.stringify(e.data)}</div>}</div>
              </div>
            ))}
          </div>
        </div>
        <div>
          <h2 style={{ fontSize: 16, margin: '0 0 10px' }}>Recent runs</h2>
          <div className="card tablewrap" style={{ padding: 0 }}>
            <table><thead><tr><th>When</th><th>Agent</th><th>Status</th><th>Summary</th></tr></thead>
              <tbody>{[...runs].reverse().slice(0, 30).map((r) => (
                <tr key={r.id}><td style={{ whiteSpace: 'nowrap' }}>{fmtTime(r.started_at)}</td><td>{r.agent}<div className="muted" style={{ fontSize: 11 }}>{r.trigger}</div></td><td>{statusPill(r.status)}</td><td style={{ fontSize: 12.5 }}>{r.summary || r.error || '—'}</td></tr>
              ))}</tbody></table>
          </div>
        </div>
      </div>
    </>
  );
}

// ── Approvals ─────────────────────────────────────────────────────────────────

export function Approvals({ session, show, onChange }: { session: Session; show: Show; onChange: () => void }) {
  const { data, reload } = usePoll(() => api.proposals(), 8000);
  const decide = async (id: number, yes: boolean) => {
    try { yes ? await api.approve(id) : await api.reject(id); show(yes ? `#${id} approved` : `#${id} rejected`); reload(); onChange(); } catch (e: any) { show(e.message, true); }
  };
  const open = data?.proposals?.filter((p: any) => p.status === 'proposed') || [];
  const rest = data?.proposals?.filter((p: any) => p.status !== 'proposed') || [];
  const Life = ({ p }: { p: any }) => (
    <div className="meta">
      {p.proposed_by} · {fmtTime(p.created_at)}
      {p.decided_by && <> → {p.status === 'rejected' ? 'rejected' : 'approved'} by {p.decided_by} {fmtTime(p.decided_at)}</>}
      {p.executed_at && <> → {p.status} {fmtTime(p.executed_at)}</>}
      {p.error && <div style={{ color: 'var(--bad)' }}>{p.error}</div>}
      {p.meta_reply?.dry_run && <div>Dry run — would do: <code>{JSON.stringify(p.meta_reply.would)}</code></div>}
    </div>
  );
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Needs a yes <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>Every ad change is one request. Nothing moves without one.</span></h2>
      {!open.length && <div className="card empty">Nothing waiting.</div>}
      <div className="grid g2">
        {open.map((p: any) => (
          <div className="prop" key={p.id}>
            <div className="kind">#{p.id} · {p.type.replace('_', ' ')}</div>
            <div className="why">{p.reason}</div>
            <details><summary style={{ fontSize: 12.5 }}>Evidence</summary><pre style={{ fontSize: 11.5, whiteSpace: 'pre-wrap' }}>{JSON.stringify(p.payload, null, 1)}</pre></details>
            <div className="meta">expires {fmtTime(p.expires_at)}</div>
            <div className="acts">
              <button className="btn ok sm" disabled={!session.approver} onClick={() => decide(p.id, true)}>Approve</button>
              <button className="ghost sm" disabled={!session.approver} onClick={() => decide(p.id, false)}>Reject</button>
            </div>
          </div>
        ))}
      </div>
      <div className="section">
        <h2>History</h2>
        {!rest.length && <div className="card empty">No decisions yet.</div>}
        <div className="grid g2">{rest.map((p: any) => (
          <div className="prop" key={p.id}><div className="row" style={{ justifyContent: 'space-between' }}><div className="kind">#{p.id} · {p.type.replace('_', ' ')}</div>{statusPill(p.status)}</div><div className="why">{p.reason}</div><Life p={p} /></div>
        ))}</div>
      </div>
    </>
  );
}

// ── Ads ───────────────────────────────────────────────────────────────────────

export function Ads() {
  const { data } = usePoll(() => api.ads(), 30000);
  if (!data) return <p className="muted">Loading…</p>;
  const t = data.tracking;
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Ads · last 7 days</h2>
      {t && <div className="card" style={{ marginBottom: 12 }}><b>Tracking {t.date}:</b> {statusPill(t.result)} <span className="muted">Meta {t.meta} · app {t.app} · {t.days} day(s) · {t.note}</span></div>}
      <div className="card tablewrap">
        {!data.ads.length ? <div className="empty">No ads in memory yet.</div> : (
          <table><thead><tr><th>Ad</th><th>Status</th><th className="num">Budget/day</th><th className="num">Spent</th><th className="num">Impr.</th><th className="num">Clicks</th><th className="num">Sign-ups</th><th className="num">Meta</th><th className="num">Locked</th><th className="num">Each</th><th>Verdict</th></tr></thead>
            <tbody>{data.ads.map((a: any) => (
              <tr key={a.meta_ad_id}><td><b>{a.name}</b><div className="muted" style={{ fontSize: 11.5 }}>{a.meta_ad_id}</div></td><td>{a.status}</td><td className="num">{a.daily_budget ? fmtMoney(a.daily_budget) : '—'}</td><td className="num">{fmtMoney(a.spend)}</td><td className="num">{a.impressions}</td><td className="num">{a.link_clicks || a.clicks}</td><td className="num">{a.signups}</td><td className="num">{a.meta_signups}</td><td className="num">{a.first_plans}</td><td className="num">{a.cost_per_signup ? fmtMoney(a.cost_per_signup) : '—'}</td><td>{verdictPill(a.verdict)}<div className="muted" style={{ fontSize: 11.5 }}>{a.verdict_reason}</div></td></tr>
            ))}</tbody></table>
        )}
      </div>
    </>
  );
}

// ── Tests ─────────────────────────────────────────────────────────────────────

export function Tests({ session, show }: { session: Session; show: Show }) {
  const { data, reload } = usePoll(() => api.experiments(), 30000);
  const upd = async (id: number, body: any) => { try { await api.experimentUpdate(id, body); reload(); } catch (e: any) { show(e.message, true); } };
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Tests <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>one thing changed per test, seven days, then a verdict</span></h2>
      {!data?.experiments?.length && <div className="card empty">No tests yet. The planner proposes one every Monday (or press Run now on the Agents screen).</div>}
      <div className="grid g2">{data?.experiments?.map((e: any) => (
        <div className="prop" key={e.id}>
          <div className="row" style={{ justifyContent: 'space-between' }}><div className="kind">#{e.id} · {e.thing_changed}</div>{statusPill(e.status)} {e.verdict && statusPill(e.verdict)}</div>
          <div className="why">{e.idea}</div>
          {e.hypothesis && <div className="meta">{e.hypothesis}</div>}
          <div className="meta">{e.start_date ? `started ${e.start_date}` : 'not started'}{e.end_date ? ` · ended ${e.end_date}` : ''}</div>
          {e.lesson && <div style={{ fontSize: 13 }}><b>Lesson:</b> {e.lesson}</div>}
          {session.approver && (
            <div className="acts" style={{ flexWrap: 'wrap' }}>
              {e.status === 'running' && <>
                <button className="btn ok sm" onClick={() => upd(e.id, { status: 'done', verdict: 'winner' })}>Winner</button>
                <button className="btn bad sm" onClick={() => upd(e.id, { status: 'done', verdict: 'loser' })}>Loser</button>
                <button className="ghost sm" onClick={() => upd(e.id, { status: 'done', verdict: 'inconclusive' })}>Inconclusive</button>
              </>}
              {e.status === 'proposed' && <button className="ghost sm" onClick={() => upd(e.id, { status: 'cancelled' })}>Cancel</button>}
              <button className="ghost sm" onClick={() => { const l = prompt('Lesson (one line):', e.lesson || ''); if (l !== null) upd(e.id, { lesson: l }); }}>Lesson</button>
            </div>
          )}
        </div>
      ))}</div>
    </>
  );
}

// ── Ideas ─────────────────────────────────────────────────────────────────────

export function Ideas({ session, show }: { session: Session; show: Show }) {
  const { data, reload } = usePoll(() => api.ideas(), 30000);
  const set = async (id: number, s: string) => { try { await api.ideaUpdate(id, s); reload(); } catch (e: any) { show(e.message, true); } };
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Ideas from others <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>always with a source · the scout reads public pages on Mondays</span></h2>
      {!data?.ideas?.length && <div className="card empty">No ideas yet.</div>}
      <div className="grid g2">{data?.ideas?.map((i: any) => (
        <div className="prop" key={i.id}>
          <div className="row" style={{ justifyContent: 'space-between' }}><a href={i.source_url} target="_blank" rel="noreferrer" style={{ fontSize: 12.5 }}>{i.source_url.replace(/^https?:\/\//, '').slice(0, 50)}</a>{statusPill(i.status)}</div>
          <div className="why">{i.pattern}</div>
          {i.how_we_use_it && <div className="meta"><b>For us:</b> {i.how_we_use_it}</div>}
          {session.approver && i.status === 'new' && <div className="acts"><button className="btn sm" onClick={() => set(i.id, 'picked')}>Pick</button><button className="ghost sm" onClick={() => set(i.id, 'dismissed')}>Dismiss</button></div>}
        </div>
      ))}</div>
    </>
  );
}

// ── Creatives ─────────────────────────────────────────────────────────────────

export function Creatives({ session, show }: { session: Session; show: Show }) {
  const { data, reload } = usePoll(() => api.creatives(), 30000);
  const [add, setAdd] = useState({ name: '', audience: 'students', angle: '', hook: '', file_url: '', length_sec: '' });
  const save = async (id: number, body: any) => { try { await api.creativeUpdate(id, body); reload(); show('Saved'); } catch (e: any) { show(e.message, true); } };
  const create = async () => {
    try { await api.creativeAdd({ ...add, length_sec: add.length_sec ? +add.length_sec : null, rights_ok: true }); setAdd({ name: '', audience: 'students', angle: '', hook: '', file_url: '', length_sec: '' }); reload(); show('Creative registered'); } catch (e: any) { show(e.message, true); }
  };
  const dl = (c: any) => {
    const blob = new Blob([JSON.stringify(c.brief, null, 2)], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `brief-${c.id}.json`; a.click();
  };
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Creatives <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>briefs render on the Mac: <code>python agents/tools/video/render_brief.py brief-ID.json</code></span></h2>
      <div className="grid g2">{data?.creatives?.map((c: any) => (
        <div className="prop" key={c.id}>
          <div className="row" style={{ justifyContent: 'space-between' }}><div className="kind">#{c.id} · {c.audience || '—'} · {c.type}</div>{statusPill(c.status)} {c.rights_ok ? <Pill kind="ok">rights ok</Pill> : <Pill kind="warn">rights?</Pill>}</div>
          <div className="why"><b>{c.name}</b></div>
          {c.hook && <div className="meta">Hook: {c.hook}</div>}
          {c.brief?.ad && <div className="meta">Ad text: “{c.brief.ad.primary_text}” · headline “{c.brief.ad.headline}”</div>}
          {c.file_url && <div className="meta">File: <code>{c.file_url}</code>{c.length_sec ? ` · ${c.length_sec}s` : ''}</div>}
          <div className="acts" style={{ flexWrap: 'wrap' }}>
            {c.brief && <button className="ghost sm" onClick={() => dl(c)}>Download brief</button>}
            {session.approver && c.status !== 'in_use' && <button className="ghost sm" onClick={() => { const u = prompt('Rendered file: a URL or a path on the server', c.file_url || ''); if (u) save(c.id, { file_url: u, status: 'ready' }); }}>Mark rendered</button>}
            {session.approver && !c.rights_ok && <button className="btn sm" onClick={() => save(c.id, { rights_ok: true })}>We own the rights</button>}
            {session.approver && c.status !== 'retired' && <button className="ghost sm" onClick={() => save(c.id, { status: 'retired' })}>Retire</button>}
          </div>
        </div>
      ))}</div>
      {session.approver && (
        <div className="section card">
          <h3>Register an existing video</h3>
          <div className="form">
            <label>Name<input value={add.name} onChange={(e) => setAdd({ ...add, name: e.target.value })} placeholder="students · Day one, every Monday" /></label>
            <label>Audience<select value={add.audience} onChange={(e) => setAdd({ ...add, audience: e.target.value })}>{['students', 'pro', 'fitness', 'skills', 'founders', 'habits', 'exam', 'general'].map((a) => <option key={a}>{a}</option>)}</select></label>
            <label>Angle<input value={add.angle} onChange={(e) => setAdd({ ...add, angle: e.target.value })} placeholder="locked plan" /></label>
            <label>Hook (first 3 seconds)<input value={add.hook} onChange={(e) => setAdd({ ...add, hook: e.target.value })} /></label>
            <label>File URL or path<input value={add.file_url} onChange={(e) => setAdd({ ...add, file_url: e.target.value })} placeholder="https://… or /data/videos/feelivate-students-9x16.mp4" /></label>
            <label>Length (s)<input value={add.length_sec} onChange={(e) => setAdd({ ...add, length_sec: e.target.value })} placeholder="52" /></label>
          </div>
          <button className="btn sm" style={{ marginTop: 10 }} onClick={create} disabled={!add.name}>Add</button>
        </div>
      )}
    </>
  );
}

// ── Posting: drop videos, set a time, say yes ─────────────────────────────────

function toLocalInput(iso?: string | null) {
  if (!iso) return '';
  const d = new Date(iso); const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
function nextSlot(hour = 19, dayOffset = 0) {
  const d = new Date(); d.setDate(d.getDate() + dayOffset); d.setHours(hour, 0, 0, 0);
  if (dayOffset === 0 && d.getTime() < Date.now() + 10 * 60 * 1000) d.setDate(d.getDate() + 1);
  return toLocalInput(d.toISOString());
}

function Channels() {
  const { data: ch, reload } = usePoll(() => api.channels(), 600000);
  const [busy, setBusy] = useState(false);
  if (!ch) return null;
  if (!ch.ok) return <div className="card section"><b>Your channels:</b> <Pill kind="bad">{ch.reason}</Pill></div>;
  const pg = ch.page || {}, ig = ch.instagram || {};
  const thumb = (src: string | undefined, href: string | undefined, line: string, title?: string) => (
    <a key={href || line} href={href} target="_blank" rel="noreferrer" title={title || ''} style={{ textDecoration: 'none', color: 'inherit', width: 72 }}>
      {src ? <img src={src} alt="" style={{ width: 72, height: 90, objectFit: 'cover', borderRadius: 8, border: '1px solid var(--line)', display: 'block' }} />
        : <div style={{ width: 72, height: 90, borderRadius: 8, border: '1px solid var(--line)', background: 'var(--bg-2, #f4f4f4)', fontSize: 10, padding: 6, overflow: 'hidden' }}>{title?.slice(0, 60)}</div>}
      <div className="muted" style={{ fontSize: 11, marginTop: 3, textAlign: 'center' }}>{line}</div>
    </a>
  );
  return (
    <div className="card section">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h3 style={{ margin: 0 }}>Your channels <span className="muted" style={{ fontWeight: 500, fontSize: 12 }}>live from Meta · {new Date(ch.fetched_at).toLocaleTimeString()}</span></h3>
        <button className="ghost sm" disabled={busy} onClick={async () => { setBusy(true); try { await api.channels(true); reload(); } finally { setBusy(false); } }}>Refresh</button>
      </div>
      <div className="grid g2" style={{ marginTop: 10 }}>
        <div>
          <b>Facebook · {pg.name || '—'}</b>
          <div className="muted" style={{ fontSize: 12.5 }}>{pg.followers_count ?? pg.fan_count ?? 0} followers · {pg.fan_count ?? 0} likes{pg.link && <> · <a href={pg.link} target="_blank" rel="noreferrer">open</a></>}</div>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
            {(ch.facebook_recent || []).length ? ch.facebook_recent.map((p: any) => thumb(p.full_picture, p.permalink_url, `♥ ${p.likes ?? 0}${p.comments != null ? ` · ${p.comments} 💬` : ''}`, p.message || new Date(p.created_time).toLocaleDateString())) : <span className="muted" style={{ fontSize: 12.5 }}>No posts on the Page yet{ch.facebook_recent_error ? ` (${ch.facebook_recent_error})` : ''}.</span>}
          </div>
        </div>
        <div>
          <b>Instagram · @{ig.username || '—'}</b>
          <div className="muted" style={{ fontSize: 12.5 }}>{ig.followers_count ?? 0} followers · {ig.media_count ?? 0} posts{ig.username && <> · <a href={`https://www.instagram.com/${ig.username}/`} target="_blank" rel="noreferrer">open</a></>}</div>
          <div className="row" style={{ gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
            {(ch.instagram_recent || []).length ? ch.instagram_recent.map((p: any) => thumb(p.thumbnail_url || p.media_url, p.permalink, `♥ ${p.like_count ?? 0} · ${p.comments_count ?? 0} 💬`, p.caption || p.media_type)) : <span className="muted" style={{ fontSize: 12.5 }}>No posts on Instagram yet{ch.instagram_recent_error ? ` (${ch.instagram_recent_error})` : ''}.</span>}
          </div>
        </div>
      </div>
    </div>
  );
}

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
function dayKey(d: Date) { const p = (n: number) => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; }

/** The calendar: every scheduled video/image, by day, time editable. It grows as you upload more. */
function Calendar({ posts, approver, busy, onMove, onCancel, onPostNow }: { posts: any[]; approver: boolean; busy: boolean; onMove: (cid: number, iso: string) => void; onCancel: (cid: number) => void; onPostNow: (cid: number) => void }) {
  const [edit, setEdit] = useState<Record<number, string>>({});
  const groups: Record<number, any[]> = {};
  for (const p of posts) if ((p.status === 'scheduled' || p.status === 'drafted' || p.status === 'rendered') && p.scheduled_at) (groups[p.creative_id] ||= []).push(p);
  const items = Object.values(groups).map((ps) => ({ cid: ps[0].creative_id, c: ps[0].creative, ps, when: new Date(ps[0].scheduled_at), proposed: ps[0].status !== 'scheduled' })).sort((a, b) => a.when.getTime() - b.when.getTime());
  const byDay: Record<string, typeof items> = {};
  for (const it of items) (byDay[dayKey(it.when)] ||= []).push(it);
  const days: Date[] = []; const d0 = new Date(); d0.setHours(0, 0, 0, 0);
  const last = items.length ? Math.max(13, Math.ceil((items[items.length - 1].when.getTime() - d0.getTime()) / 86400000)) : 13;
  for (let i = 0; i <= last; i++) { const d = new Date(d0); d.setDate(d0.getDate() + i); days.push(d); }
  const fmtLabel = (f: string) => ({ reel: 'Reel', video: 'Video', image: 'Image', carousel: 'Carousel', story: 'Story' } as Record<string, string>)[f] || f;
  return (
    <div className="card section">
      <h3 style={{ margin: 0 }}>Calendar <span className="muted" style={{ fontWeight: 500, fontSize: 12 }}>{items.filter((i) => !i.proposed).length} scheduled · {items.filter((i) => i.proposed).length} proposed (dashed, waiting for your OK) · both platforms go at the same moment · your local time</span></h3>
      {!items.length && <p className="muted" style={{ fontSize: 13 }}>Nothing scheduled. Upload files above and give them a time, or a plan.</p>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 8, marginTop: 10 }}>
        {days.map((d) => {
          const k = dayKey(d); const its = byDay[k] || []; const isToday = k === dayKey(new Date());
          return (
            <div key={k} style={{ border: `1px solid ${isToday ? 'var(--ink)' : 'var(--line)'}`, borderRadius: 10, padding: 8, minHeight: 72, background: its.length ? 'var(--bg)' : 'transparent' }}>
              <div style={{ fontSize: 12, fontWeight: 700 }}>{DAY_NAMES[d.getDay()]} {d.getDate()}/{d.getMonth() + 1}{isToday ? <span className="muted" style={{ fontWeight: 500 }}> · today</span> : ''}</div>
              {its.map((it) => {
                const first = it.c?.items?.[0]; const isImg = (first?.kind || (it.c?.type === 'video' ? 'video' : 'image')) === 'image';
                const val = edit[it.cid] ?? toLocalInput(it.when.toISOString());
                const changed = val !== toLocalInput(it.when.toISOString());
                const cover = it.c?.brief?.cover_url;
                return (
                  <div key={it.cid} style={{ marginTop: 6, padding: 6, border: it.proposed ? '1px dashed var(--ink-3)' : '1px solid var(--line)', borderRadius: 8, fontSize: 12, opacity: it.proposed ? 0.85 : 1 }}>
                    <div className="row" style={{ gap: 6, alignItems: 'center' }}>
                      {it.c?.file_url ? (isImg || cover ? <img src={cover || it.c.file_url} alt="" style={{ width: 28, height: 36, objectFit: 'cover', borderRadius: 5 }} /> : <video src={it.c.file_url} muted preload="metadata" style={{ width: 28, height: 36, objectFit: 'cover', borderRadius: 5 }} />) : null}
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 96 }} title={it.c?.name}>{it.c?.name}</div>
                        <div className="muted">{it.when.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} · {fmtLabel(it.ps[0].format)} · {it.ps.map((p: any) => p.platform === 'instagram' ? 'IG' : 'FB').join('+')}{it.proposed ? ' · waiting for OK' : ''}</div>
                      </div>
                    </div>
                    {approver && !it.proposed && (
                      <div style={{ marginTop: 6 }}>
                        <input type="datetime-local" value={val} onChange={(e) => setEdit({ ...edit, [it.cid]: e.target.value })} style={{ width: '100%', padding: 4, border: '1px solid var(--line-2)', borderRadius: 6, fontSize: 11.5 }} />
                        <div className="row" style={{ gap: 4, marginTop: 4, flexWrap: 'wrap' }}>
                          {changed && <button className="btn sm" style={{ padding: '2px 8px', fontSize: 11.5 }} disabled={busy} onClick={() => { onMove(it.cid, new Date(val).toISOString()); setEdit(({ [it.cid]: _, ...rest }) => rest); }}>Move</button>}
                          <button className="ghost sm" style={{ padding: '2px 8px', fontSize: 11.5 }} disabled={busy} onClick={() => { if (confirm('Post this now on both platforms?')) onPostNow(it.cid); }}>Now</button>
                          <button className="ghost sm" style={{ padding: '2px 8px', fontSize: 11.5, color: 'var(--bad)' }} disabled={busy} onClick={() => { if (confirm('Take this off the calendar?')) onCancel(it.cid); }}>Cancel</button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Cover frames of a reel: the model's pick is marked; tap another to change it. */
function CoverStrip({ c, approver, busy, onPick }: { c: any; approver: boolean; busy: boolean; onPick: (url: string) => void }) {
  const covers: any[] = c?.brief?.covers || [];
  if (!covers.length) return null;
  const chosen = c.brief.cover_url;
  return (
    <div style={{ marginTop: 8 }}>
      <div className="muted" style={{ fontSize: 11.5 }}>Cover · {c.brief.cover_by === 'owner' ? 'you chose' : c.brief.cover_by === 'model' ? 'AI chose' : 'auto'}{c.brief.cover_why ? ` — ${c.brief.cover_why}` : ''} · tap another to change</div>
      <div className="row" style={{ gap: 4, marginTop: 4, flexWrap: 'wrap' }}>
        {covers.map((f: any, i: number) => (
          <img key={i} src={f.url} alt="" title={`${f.t}s`} onClick={() => approver && !busy && f.url !== chosen && onPick(f.url)}
            style={{ width: 44, height: 78, objectFit: 'cover', borderRadius: 6, cursor: approver ? 'pointer' : 'default', border: f.url === chosen ? '2px solid var(--ink)' : '1px solid var(--line)', opacity: f.url === chosen ? 1 : 0.75 }} />
        ))}
      </div>
    </div>
  );
}

/** Everything prepared by the AI since the last OK: one look, one button. */
type SaveArgs = { caption: string; hashtags: string; fbCaption: string };

/** New uploads: one card per file, the AI's caption right under it — editable — plus keywords,
 *  cover and time. One "Looks good" for all of them. */
function Review({ groups, approver, busy, publishMode, onPropose, onConfirm, onCover, onSave, onRemove, onNow, onSchedule }: {
  groups: any[][]; approver: boolean; busy: boolean; publishMode: string;
  onPropose: (cid: number, iso: string | null) => void; onConfirm: () => void; onCover: (cid: number, url: string) => void;
  onSave: (ps: any[], v: SaveArgs) => Promise<any>; onRemove: (cid: number) => void;
  onNow: (cid: number) => void; onSchedule: (cid: number, iso: string) => void;
}) {
  const [edit, setEdit] = useState<Record<number, string>>({});
  const [cap, setCap] = useState<Record<number, string>>({});      // by post id
  const [kw, setKw] = useState<Record<number, string>>({});        // by creative id
  const [fbOwn, setFbOwn] = useState<Record<number, boolean>>({});  // "Facebook caption differs"
  const preparing = groups.filter((ps) => ps[0].creative?.brief?.preparing).length;
  const ready = groups.length - preparing;
  const fmtLabel = (f: string) => ({ reel: 'Reel', video: 'Video', image: 'Image', carousel: 'Carousel', story: 'Story · 24 h' } as Record<string, string>)[f] || f;
  const inp: any = { width: '100%', padding: '8px 10px', border: '1px solid var(--line-2)', borderRadius: 8, fontSize: 13, fontFamily: 'inherit', lineHeight: 1.45 };
  return (
    <div className="card section" style={{ border: '2px solid var(--ink)' }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h3 style={{ margin: 0 }}>New uploads <span className="muted" style={{ fontWeight: 500, fontSize: 12 }}>{ready} ready{preparing ? ` · ${preparing} being written` : ''} · nothing goes out until you press the button</span></h3>
        {approver && groups.length > 1 && <button className="btn ok sm" disabled={busy || !ready} onClick={() => { if (confirm(`All ${ready} at once? Each goes to its own time — future ones to the calendar, the rest right now (${publishMode}).`)) onConfirm(); }}>All {ready} at once — publish / schedule</button>}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 12, marginTop: 10 }}>
        {groups.map((ps) => {
          const c = ps[0].creative; const prep = !!c?.brief?.preparing;
          const ig = ps.find((x: any) => x.platform === 'instagram') || ps[0];
          const fb = ps.find((x: any) => x.platform === 'facebook');
          const story = ig.format === 'story';
          const first = c?.items?.[0]; const isImg = (first?.kind || (c?.type === 'video' ? 'video' : 'image')) === 'image';
          const val = edit[c.id] ?? toLocalInput(ig.scheduled_at) ?? '';
          const changed = val !== (toLocalInput(ig.scheduled_at) ?? '');
          const capVal = cap[ig.id] ?? ig.caption ?? '';
          const kwVal = kw[c.id] ?? ig.hashtags ?? '';
          const differs = fbOwn[c.id] ?? (!!fb && fb.caption !== ig.caption && !!fb.caption);
          const fbVal = fb ? (cap[fb.id] ?? fb.caption ?? '') : '';
          const dirty = capVal !== (ig.caption ?? '') || kwVal !== (ig.hashtags ?? '') || (!!fb && (differs ? fbVal : capVal) !== (fb.caption ?? ''));
          const save = () => { if (dirty && !busy) onSave(ps, { caption: capVal, hashtags: kwVal, fbCaption: differs ? fbVal : capVal }).then(() => { setCap(({ [ig.id]: _a, ...r1 }) => { if (fb) { const { [fb.id]: _b, ...r2 } = r1 as any; return r2; } return r1; }); setKw(({ [c.id]: _k, ...rest }) => rest); }); };
          return (
            <div key={c.id} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: 10, fontSize: 12.5 }}>
              <div style={{ position: 'relative' }}>
                {c?.file_url ? (isImg || c.brief?.cover_url
                  ? <img src={c.brief?.cover_url || c.file_url} alt="" style={{ width: '100%', maxHeight: 240, objectFit: 'contain', background: '#111', borderRadius: 9, display: 'block' }} />
                  : <video src={c.file_url} muted controls preload="metadata" style={{ width: '100%', maxHeight: 240, background: '#111', borderRadius: 9, display: 'block' }} />) : null}
                <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>{c?.name} · {fmtLabel(ig.format)} · {ps.map((x: any) => x.platform === 'instagram' ? 'Instagram' : 'Facebook').join(' + ')}{c?.audience && c.audience !== 'auto' ? ` · for ${c.audience}` : ''}</div>
              </div>
              {!prep && <CoverStrip c={c} approver={approver} busy={busy} onPick={(url) => onCover(c.id, url)} />}
              {prep ? (
                <div style={{ marginTop: 8 }}>
                  <label style={{ fontSize: 12, fontWeight: 700 }}>Caption</label>
                  <textarea disabled rows={4} style={{ ...inp, marginTop: 4, opacity: 0.7 }} value="" placeholder={`AI is reading the ${c?.type === 'video' ? 'video' : 'image'} and writing the caption and keywords…`} />
                  <div style={{ marginTop: 6 }}><Pill kind="warn">writing…</Pill></div>
                </div>
              ) : story ? (
                <div className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>Story — no caption. Visible for 24 hours.</div>
              ) : (
                <div style={{ marginTop: 8 }}>
                  {c.brief?.seen && <div className="muted" style={{ fontSize: 11.5, fontStyle: 'italic', marginBottom: 4 }}>AI saw: {c.brief.seen}</div>}
                  <label style={{ fontSize: 12, fontWeight: 700 }}>Caption{fb && differs ? ' · Instagram' : ''}</label>
                  <textarea rows={6} disabled={!approver} value={capVal} onChange={(e) => setCap({ ...cap, [ig.id]: e.target.value })} onBlur={save} style={{ ...inp, marginTop: 4 }} />
                  {fb && (
                    <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11.5, marginTop: 4 }} className="muted">
                      <input type="checkbox" checked={differs} disabled={!approver} onChange={(e) => setFbOwn({ ...fbOwn, [c.id]: e.target.checked })} style={{ width: 'auto' }} /> Different caption for Facebook
                    </label>
                  )}
                  {fb && differs && <textarea rows={5} disabled={!approver} value={fbVal} onChange={(e) => setCap({ ...cap, [fb.id]: e.target.value })} onBlur={save} style={{ ...inp, marginTop: 4 }} placeholder="Facebook caption" />}
                  <label style={{ fontSize: 12, fontWeight: 700, display: 'block', marginTop: 8 }}>[ Keywords ] <span className="muted" style={{ fontWeight: 400 }}>— search phrases in square brackets, posted on the line under the caption (hashtags are already in the caption’s last line)</span></label>
                  <input value={kwVal} disabled={!approver} onChange={(e) => setKw({ ...kw, [c.id]: e.target.value })} onBlur={save} style={{ ...inp, marginTop: 4, border: '1px dashed var(--line-2)' }} />
                  {dirty && <div style={{ marginTop: 6 }}><button className="btn sm" disabled={busy} onClick={save}>Save</button> <span className="muted" style={{ fontSize: 11.5 }}>(also saves when you click away)</span></div>}
                </div>
              )}
              {!prep && approver && (() => {
                const future = val && new Date(val).getTime() > Date.now() + 60 * 1000;
                return (
                  <div style={{ marginTop: 10, borderTop: '1px solid var(--line)', paddingTop: 8 }}>
                    <div style={{ fontSize: 12, fontWeight: 700 }}>When</div>
                    <div className="row" style={{ gap: 6, marginTop: 4, flexWrap: 'wrap', alignItems: 'center' }}>
                      <button className="btn ok sm" disabled={busy || dirty} title={dirty ? 'Save the caption first (click outside the box)' : ''} onClick={() => { if (confirm(`Post "${c?.name}" now on ${ps.map((x: any) => x.platform).join(' + ')}?`)) onNow(c.id); }}>Post now</button>
                      <span className="muted" style={{ fontSize: 12 }}>or</span>
                      <input type="datetime-local" value={val} onChange={(e) => setEdit({ ...edit, [c.id]: e.target.value })} onBlur={() => { if (changed) { onPropose(c.id, val ? new Date(val).toISOString() : null); setEdit(({ [c.id]: _, ...rest }) => rest); } }} style={{ padding: 5, border: '1px solid var(--line-2)', borderRadius: 6, fontSize: 12 }} />
                      <button className="btn sm" disabled={busy || dirty || !future} title={!future ? 'Pick a time in the future first' : ''} onClick={() => onSchedule(c.id, new Date(val).toISOString())}>Schedule{future ? ` for ${new Date(val).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}` : ''}</button>
                      <button className="ghost sm" style={{ color: 'var(--bad)', marginLeft: 'auto' }} disabled={busy} onClick={() => { if (confirm('Remove this upload?')) onRemove(c.id); }}>Remove</button>
                    </div>
                    <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>{future ? 'Pick a time and press Schedule, or Post now.' : 'No future time set → Post now. Pick a date-time to schedule it instead.'} The green button at the top does all cards at once.</div>
                  </div>
                );
              })()}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function Posting({ session, show, onChange }: { session: Session; show: Show; onChange: () => void }) {
  const { data, reload } = usePoll(() => api.posts(), 6000);
  const [caps, setCaps] = useState<Record<number, string>>({});
  const [when, setWhen] = useState<Record<number, string>>({});
  const [page, setPage] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const note = '';            // the AI reads the file itself; no note to type
  const audience = 'auto';    // inferred by the AI from the picture
  const [kind, setKind] = useState<'feed' | 'story'>('feed');
  const [carousel, setCarousel] = useState<'auto' | '0'>('0');   // several images → one post each by default
  const [where, setWhere] = useState<'instagram,facebook' | 'instagram' | 'facebook'>('instagram,facebook');
  const [tags, setTags] = useState<Record<number, string>>({});
  const [showCal, setShowCal] = useState(false);
  const [pct, setPct] = useState<number | null>(null);
  const [bulkStart, setBulkStart] = useState(nextSlot(19));
  const [bulkEvery, setBulkEvery] = useState(24);
  if (!data) return <p className="muted">Loading…</p>;
  const byCreative: Record<number, any[]> = {};
  for (const p of data.posts) (byCreative[p.creative_id] ||= []).push(p);
  const groups = Object.values(byCreative).sort((a, b) => b[0].creative_id - a[0].creative_id);
  const waiting = data.posts.filter((p: any) => ['drafted', 'rendered'].includes(p.status)).length;
  const waitingGroups = groups.filter((ps) => ps.some((p: any) => ['drafted', 'rendered'].includes(p.status))).length;
  const scheduled = data.posts.filter((p: any) => p.status === 'scheduled').length;
  const act = async (fn: () => Promise<any>, msg: string) => { setBusy(true); try { await fn(); show(msg); reload(); onChange(); } catch (e: any) { show(e.message, true); } finally { setBusy(false); } };
  const startUpload = async (fs: File[]) => {
    const imgs = fs.filter((f) => f.type.startsWith('image/')).length;
    const vids = fs.filter((f) => f.type.startsWith('video/')).length;
    const n = kind === 'story' ? fs.length : vids + (imgs >= 2 && carousel === 'auto' ? 1 : imgs);
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const plan = n <= 1
      ? { platforms: where, perDay: 0, start: null, now: true }
      : { platforms: where, perDay: 1, start: today.toISOString() };
    setBusy(true); setPct(0);
    try {
      await api.upload(fs, note, audience, kind, carousel, plan, setPct);
      show(`${n} post${n === 1 ? '' : 's'} uploaded — the AI is reading ${n === 1 ? 'it' : 'them'} and writing the caption${n === 1 ? '' : 's'}…`);
      reload(); onChange();
    } catch (e: any) { show(e.message, true); } finally { setBusy(false); setPct(null); }
  };
  const saveGroup = async (ps: any[], v: SaveArgs) => {
    try {
      await Promise.all(ps.map((p: any) => api.postEdit(p.id, p.platform === 'facebook' ? v.fbCaption : v.caption, v.hashtags)));
      show('Saved'); reload();
    } catch (e: any) { show(e.message, true); }
  };
  const move = (cid: number, iso: string | null) => act(() => api.creativeSchedule(cid, iso), iso ? `Moved to ${new Date(iso).toLocaleString()}` : `Posting now (${data.publish_mode})`);
  const cancel = (cid: number) => act(() => api.unpublish(cid), 'Taken off the calendar');
  const reviewGroups = groups.filter((ps) => ps.some((p: any) => ['drafted', 'rendered'].includes(p.status)) && ps[0].creative?.status !== 'retired');
  // removed uploads (every post cancelled or deleted, nothing live) disappear instead of lingering as "rejected"
  const gone = (ps: any[]) => ps.every((p: any) => ['rejected', 'deleted'].includes(p.status));
  const historyGroups = groups.filter((ps) => !reviewGroups.includes(ps) && !gone(ps));
  const confirmAll = () => act(async () => { const o = await api.confirm(); show(`${o.scheduled.length} on the calendar · ${o.publishing.length} posting now${o.skipped.length ? ` · ${o.skipped.length} skipped (${o.skipped.map((s: any) => s.why).join(', ')})` : ''}`); if (o.scheduled.length) setShowCal(true); }, 'Done');
  const fmtLabel = (f: string) => ({ reel: 'Reel', video: 'Video', image: 'Image', carousel: 'Carousel', story: 'Story · 24 h' } as Record<string, string>)[f] || f;
  const approveAt = (p: any, now: boolean) => {
    const w = when[p.id] ?? '';
    const iso = now || !w ? null : new Date(w).toISOString();
    return act(() => api.postApprove(p.id, caps[p.id], iso, tags[p.id]), now || !iso ? `Posting now (${data.publish_mode})` : `Scheduled for ${new Date(iso).toLocaleString()}`);
  };
  return (
    <>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h2 style={{ margin: 0 }}>Posting <span className="hint" style={{ fontSize: 13, color: 'var(--ink-3)', fontWeight: 500 }}>{waiting} waiting for your yes · {scheduled} scheduled · {data.publish_mode === 'live' ? 'posts go to Meta' : 'dry run: nothing is posted yet'}</span></h2>
        <div className="row" style={{ gap: 6 }}>
          <button className={showCal ? 'btn sm' : 'ghost sm'} onClick={() => setShowCal(!showCal)}>Calendar ({scheduled})</button>
          {session.approver && scheduled > 0 && <button className="btn sm" disabled={busy} onClick={() => { if (confirm(`Publish all ${scheduled} scheduled post(s) right now?`)) act(() => api.publishAll(), `Publishing ${scheduled} post(s) now (${data.publish_mode})`); }}>Publish all scheduled now</button>}
          {session.approver && <button className="ghost sm" disabled={busy} onClick={() => act(async () => { const d = await api.digest(); show(d.sent_to ? `Digest mailed to ${d.sent_to}` : 'Digest written (set report_emails in Settings to receive it by mail)'); }, 'Digest sent')}>Send today’s mail now</button>}
          <button className="ghost sm" onClick={async () => setPage(await api.pageStatus())}>Test Page/Instagram</button>
        </div>
      </div>
      {page && <div className="card" style={{ marginTop: 10 }}>{page.ok ? <Pill kind="ok">connected · {page.page?.name}{page.instagram ? ` · @${page.instagram.username}` : ''}</Pill> : <Pill kind="bad">{page.reason}</Pill>}</div>}

      {data.page_configured && <Channels />}

      {reviewGroups.length > 0 && <Review groups={reviewGroups} approver={!!session.approver} busy={busy} publishMode={data.publish_mode} onPropose={(cid, iso) => act(() => api.propose(cid, iso), iso ? `Proposed ${new Date(iso).toLocaleString()}` : 'Will go right after your OK')} onConfirm={confirmAll} onCover={(cid, url) => act(() => api.coverSet(cid, url), 'Cover changed')} onSave={saveGroup} onRemove={cancel}
        onNow={(cid) => act(() => api.creativeSchedule(cid, null), `Posting now (${data.publish_mode})`)}
        onSchedule={(cid, iso) => act(async () => { await api.creativeSchedule(cid, iso); setShowCal(true); }, `Scheduled for ${new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} — see the calendar`)} />}

      {showCal && <Calendar posts={data.posts} approver={!!session.approver} busy={busy} onMove={(cid, iso) => move(cid, iso)} onCancel={cancel} onPostNow={(cid) => move(cid, null)} />}

      {session.approver && (
        <div className="card section">
          <h3>Drop videos or images here</h3>
          <div className="row" style={{ gap: 12, flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <label style={{ fontSize: 12.5 }}>Post as<br /><select value={kind} onChange={(e) => setKind(e.target.value as any)} style={{ padding: 8, border: '1px solid var(--line-2)', borderRadius: 8 }}>
              <option value="feed">Feed (video → Reel, image → post)</option>
              <option value="story">Story (24 hours)</option>
            </select></label>
            <label style={{ fontSize: 12.5 }}>Where<br /><select value={where} onChange={(e) => setWhere(e.target.value as any)} style={{ padding: 8, border: '1px solid var(--line-2)', borderRadius: 8 }}>
              <option value="instagram,facebook">Instagram + Facebook</option>
              <option value="instagram">Instagram only</option>
              <option value="facebook">Facebook only</option>
            </select></label>
            {kind === 'feed' && <label style={{ fontSize: 12.5 }}>Several images<br /><select value={carousel} onChange={(e) => setCarousel(e.target.value as any)} style={{ padding: 8, border: '1px solid var(--line-2)', borderRadius: 8 }}>
              <option value="0">One post each, own caption</option>
              <option value="auto">One carousel (swipe)</option>
            </select></label>}
            <label style={{ fontSize: 12.5, flex: 1, minWidth: 220 }}>Files — upload starts as soon as you pick them<br />
              <input type="file" accept="video/*,image/*" multiple disabled={busy} onChange={(e) => { const fs = Array.from(e.target.files || []); e.target.value = ''; if (fs.length) startUpload(fs); }} style={{ padding: 8, width: '100%' }} />
            </label>
            {pct !== null && <Pill kind="warn">uploading {pct}%</Pill>}
          </div>
          <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>Each file gets its own card below with the caption the AI wrote from what it saw, the keywords, a cover for reels and a proposed time (one file: right away; several: one a day at 19:00, free slots only). Edit anything, then press “Looks good” once.</p>
        </div>
      )}

      {session.approver && waitingGroups > 1 && (
        <div className="card section">
          <h3>Schedule everything waiting</h3>
          <div className="row">
            <label style={{ fontSize: 12.5 }}>First post<br /><input type="datetime-local" value={bulkStart} onChange={(e) => setBulkStart(e.target.value)} style={{ padding: 8, border: '1px solid var(--line-2)', borderRadius: 8 }} /></label>
            <label style={{ fontSize: 12.5 }}>then every<br /><select value={bulkEvery} onChange={(e) => setBulkEvery(+e.target.value)} style={{ padding: 8, border: '1px solid var(--line-2)', borderRadius: 8 }}>{[12, 24, 48, 72].map((h) => <option key={h} value={h}>{h === 24 ? '1 day' : h === 48 ? '2 days' : h === 72 ? '3 days' : '12 hours'}</option>)}</select></label>
            <button className="btn sm" disabled={busy} onClick={() => act(() => api.bulkSchedule(new Date(bulkStart).toISOString(), bulkEvery), 'Scheduled — one post per slot, in upload order')}>Schedule {waitingGroups} post(s)</button>
          </div>
          <p className="muted" style={{ fontSize: 12, marginTop: 8 }}>Both platforms post at the same slot. Captions as drafted; edit any one below first if you want.</p>
        </div>
      )}

      {!groups.length && <div className="card empty" style={{ marginTop: 12 }}>Nothing yet. Drop a video or an image above.</div>}
      {historyGroups.length > 0 && <h3 style={{ margin: '16px 0 6px' }}>Scheduled and posted</h3>}
      {historyGroups.map((ps) => {
        const c = ps[0].creative;
        const ready = c?.status === 'ready' || c?.status === 'in_use';
        const items: any[] = c?.items || [];
        const firstIsImage = (items[0]?.kind || (c?.type === 'video' ? 'video' : 'image')) === 'image';
        return (
          <div className="card section postcard" key={c?.id || ps[0].id}>
            <div>
              {ready && c.file_url ? (firstIsImage
                ? <img className="video" src={c.file_url} alt="" style={{ objectFit: 'contain', aspectRatio: ps[0].format === 'story' ? '9 / 16' : '4 / 5' }} />
                : <video className="video" src={c.file_url} poster={c.brief?.cover_url || undefined} controls playsInline preload="metadata" />) : (
                <div className="video" style={{ display: 'grid', placeItems: 'center', color: '#bbb', fontSize: 13, padding: 16, textAlign: 'center' }}>No file yet</div>
              )}
              {items.length > 1 && (
                <div className="row" style={{ gap: 4, marginTop: 6, flexWrap: 'wrap' }}>
                  {items.map((it: any, i: number) => it.kind === 'image'
                    ? <img key={i} src={it.url} alt="" style={{ width: 44, height: 55, objectFit: 'cover', borderRadius: 6, border: '1px solid var(--line)' }} />
                    : <video key={i} src={it.url} muted preload="metadata" style={{ width: 44, height: 55, objectFit: 'cover', borderRadius: 6, border: '1px solid var(--line)' }} />)}
                </div>
              )}
              <div className="muted" style={{ fontSize: 12, marginTop: 8 }}>{fmtLabel(ps[0].format)}{items.length > 1 ? ` · ${items.length} files` : ''} · {c?.audience}{c?.length_sec ? ` · ${Math.round(c.length_sec)}s` : ''} · uploaded {ps[0].date}</div>
              {c?.brief?.preparing && <div style={{ marginTop: 6 }}><Pill kind="warn">preparing…</Pill></div>}
              {c?.brief?.seen && <div className="muted" style={{ fontSize: 11.5, marginTop: 6, fontStyle: 'italic' }}>AI saw: {c.brief.seen}</div>}
              <CoverStrip c={c} approver={!!session.approver && ps.every((p: any) => !['published', 'publishing'].includes(p.status))} busy={busy} onPick={(url) => act(() => api.coverSet(c.id, url), 'Cover changed')} />
              {session.approver && c?.status !== 'retired' && ps.some((p: any) => ['published', 'publishing', 'scheduled', 'drafted', 'rendered', 'approved'].includes(p.status)) && (
                <button className="ghost sm" style={{ marginTop: 6, color: 'var(--bad)' }} disabled={busy} onClick={() => {
                  if (!confirm('Remove everywhere? Scheduled posts are cancelled and what we posted on Facebook is deleted. Instagram does not allow deleting through the API — those posts are listed for you to delete in the app.')) return;
                  act(async () => { const o = await api.unpublish(c.id); show(`${o.cancelled.length} cancelled · ${o.deleted.length} deleted on Facebook${o.manual.length ? ` · ${o.manual.length} to delete by hand on Instagram` : ''}${o.failed.length ? ` · ${o.failed.length} failed` : ''}`); }, 'Removed');
                }}>Remove everywhere</button>
              )}
              {session.approver && c?.brief?.media_id && c?.status !== 'retired' && ps.every((p: any) => !['published', 'publishing'].includes(p.status)) && (
                <button className="ghost sm" style={{ marginTop: 6 }} disabled={busy} onClick={() => { if (confirm('Delete this file and its posts?')) act(() => api.mediaDelete(c.brief.media_id), 'Deleted'); }}>Delete file</button>
              )}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div><div style={{ fontWeight: 800, fontSize: 15 }}>{c?.name}</div>{c?.hook && <div className="muted" style={{ fontSize: 12.5 }}>{c.hook}</div>}</div>
              {ps.map((p: any) => {
                const editable = ['drafted', 'rendered', 'scheduled', 'failed', 'blocked', 'simulated'].includes(p.status) && session.approver;
                return (
                  <div key={p.id} style={{ borderTop: '1px solid var(--line)', paddingTop: 10 }}>
                    <div className="row" style={{ justifyContent: 'space-between' }}>
                      <b style={{ textTransform: 'capitalize' }}>{p.platform} <span className="muted" style={{ fontWeight: 500, fontSize: 12, textTransform: 'none' }}>· {fmtLabel(p.format)}</span></b>
                      <span>{statusPill(p.status)}{p.scheduled_at && p.status === 'scheduled' && <span className="muted" style={{ fontSize: 12 }}> · {new Date(p.scheduled_at).toLocaleString()}</span>}{p.permalink && <> <a href={p.permalink} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>open</a></>}</span>
                    </div>
                    {p.format === 'story' ? <div className="muted" style={{ fontSize: 12.5 }}>Stories carry no caption. Visible for 24 hours.</div>
                      : editable ? <>
                        <textarea className="caption" value={caps[p.id] ?? p.caption} onChange={(e) => setCaps({ ...caps, [p.id]: e.target.value })} />
                        <label style={{ display: 'block', fontSize: 12, marginTop: 6 }}>[ Keywords ] (search phrases under the caption — picked for reach, edit freely)
                          <input value={tags[p.id] ?? p.hashtags ?? ''} onChange={(e) => setTags({ ...tags, [p.id]: e.target.value })} style={{ width: '100%', padding: '7px 9px', border: '1px dashed var(--line-2)', borderRadius: 8, fontSize: 12.5, fontFamily: 'inherit' }} />
                        </label>
                      </> : <div style={{ fontSize: 13.5, whiteSpace: 'pre-wrap' }}>{p.caption}{p.hashtags ? <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{p.hashtags}</div> : null}</div>}
                    {p.error && <div style={{ fontSize: 12.5, color: 'var(--bad)' }}>{p.error}</div>}
                    {p.meta_reply?.dry_run && <div className="muted" style={{ fontSize: 12 }}>Dry run — would post: <code>{JSON.stringify(p.meta_reply.would)}</code></div>}
                    {editable && (
                      <div className="row" style={{ marginTop: 8 }}>
                        <input type="datetime-local" value={when[p.id] ?? toLocalInput(p.scheduled_at) ?? ''} onChange={(e) => setWhen({ ...when, [p.id]: e.target.value })} style={{ padding: 7, border: '1px solid var(--line-2)', borderRadius: 8, fontSize: 13 }} />
                        <button className="btn ok sm" disabled={busy || !ready} onClick={() => approveAt(p, false)}>{(when[p.id] ?? toLocalInput(p.scheduled_at)) ? 'Approve & schedule' : 'Approve'}</button>
                        <button className="ghost sm" disabled={busy || !ready} onClick={() => approveAt(p, true)}>Post now</button>
                        <button className="ghost sm" disabled={busy} onClick={() => act(() => api.postEdit(p.id, caps[p.id] ?? p.caption, tags[p.id] ?? p.hashtags ?? ''), 'Caption and keywords saved')}>Save</button>
                        {p.status !== 'rejected' && <button className="ghost sm" disabled={busy} onClick={() => act(() => api.postReject(p.id), 'Rejected')}>Reject</button>}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
}

// ── Reports ───────────────────────────────────────────────────────────────────

export function Reports() {
  const { data } = usePoll(() => api.reports(), 60000);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => { if (data?.reports?.length && open === null) setOpen(data.reports[0].id); }, [data, open]);
  const cur = data?.reports?.find((r: any) => r.id === open);
  return (
    <>
      <h2 style={{ margin: '0 0 10px' }}>Reports</h2>
      {!data?.reports?.length && <div className="card empty">No report yet. The first one is written at 07:20 tomorrow, or press “Run the daily cycle now”.</div>}
      <div className="grid" style={{ gridTemplateColumns: '220px 1fr' }}>
        <div className="card" style={{ padding: 6 }}>
          {data?.reports?.map((r: any) => (
            <button key={r.id} className="ghost sm" style={{ display: 'block', width: '100%', textAlign: 'left', border: 'none', background: r.id === open ? 'rgba(18,18,18,.06)' : 'transparent', marginBottom: 2 }} onClick={() => setOpen(r.id)}>
              {r.date} <span className="muted">{r.kind}</span>{r.sent_at && <span className="muted"> · emailed</span>}
            </button>
          ))}
        </div>
        <div>{cur && <pre className="report">{cur.text}</pre>}</div>
      </div>
    </>
  );
}

// ── Settings + Brief ─────────────────────────────────────────────────────────

export function Settings({ session, show, onChange }: { session: Session; show: Show; onChange: () => void }) {
  const { data, reload } = usePoll(() => api.settings(), 60000);
  const { data: brief, reload: reloadBrief } = usePoll(() => api.brief(), 60000);
  const [app, setApp] = useState<any>(null);
  const [vals, setVals] = useState<Record<string, any>>({});
  const [llm, setLlm] = useState<any>(null);
  const [meta, setMeta] = useState<any>(null);
  useEffect(() => { if (data) { setApp(data.app); setVals(data.settings); } }, [data]);
  if (!data || !app) return <p className="muted">Loading…</p>;
  const ro = !session.approver;
  const saveSetting = async (k: string) => { try { await api.settingSet(k, vals[k]); show(`${k} saved`); reload(); onChange(); } catch (e: any) { show(e.message, true); } };
  const saveApp = async () => { try { await api.appSet(app); show('App settings saved'); reload(); onChange(); } catch (e: any) { show(e.message, true); } };
  const num = ['daily_cap', 'monthly_cap', 'target_cost', 'pause_multiple', 'winner_min_signups', 'winner_cost_margin', 'raise_step', 'tracking_ok_pct', 'tracking_warn_pct', 'tracking_low_volume', 'proposal_ttl_hours'];
  const text = ['approvers', 'report_emails', 'competitors', 'llm_model', 'llm_model_pro', 'post_platforms', 'post_hashtags', 'post_slots', 'post_digest_time'];
  const Field = ({ k }: { k: string }) => (
    <label>{k.replace(/_/g, ' ')}
      <div className="row" style={{ gap: 6 }}>
        <input style={{ flex: 1, padding: '8px 10px', border: '1px solid var(--line-2)', borderRadius: 8 }} value={vals[k] ?? ''} disabled={ro} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
        <button className="ghost sm" disabled={ro} onClick={() => saveSetting(k)}>Save</button>
      </div>
    </label>
  );
  return (
    <>
      <div className="grid g2">
        <div className="card">
          <h3>Server (read-only here)</h3>
          {Object.entries(data.env).map(([k, v]) => <div className="check" key={k}><span className={`s ${v === true || (typeof v === 'string' && v !== 'dry' && v !== '' && v !== 'false') ? 'ok' : v === 'dry' ? 'warn' : 'bad'}`} /><div className="what"><code>{k}</code> <span className="muted">{String(v)}</span></div></div>)}
          <div className="row" style={{ marginTop: 10 }}>
            <button className="ghost sm" onClick={async () => setLlm(await api.llmStatus())}>Test model</button>
            <button className="ghost sm" onClick={async () => setMeta(await api.metaStatus())}>Test Meta read</button>
          </div>
          {llm && <div className="sub">Model: {llm.ok ? <Pill kind="ok">ok · {llm.model}{llm.model_pro && llm.model_pro !== llm.model ? ` · weekly plan: ${llm.model_pro}` : ''}</Pill> : <Pill kind="bad">{llm.reason}{llm.model ? ` (${llm.model})` : ''}</Pill>}</div>}
          {llm?.available && <p className="muted" style={{ fontSize: 12, marginTop: 6 }}>
            This key can use: {(llm.available.models || []).join(', ') || 'none listed'}.
            <code>claude-opus-5</code> is the default (best quality); type another id from this list in llm_model to change it.
          </p>}
          {meta && <div className="sub">Meta: {meta.ok ? <Pill kind="ok">ok · {meta.account?.name} · {meta.account?.currency} · {meta.account?.timezone_name}</Pill> : <Pill kind="bad">{meta.reason}</Pill>}</div>}
          <p className="muted" style={{ fontSize: 12, marginTop: 10 }}>Env vars live on Northflank: MK_DATABASE_URL + SUPABASE_URL + SUPABASE_SERVICE_KEY (the agents’ own Supabase), MK_DASHBOARD_PASSPHRASE, MK_ANTHROPIC_API_KEY (or ANTHROPIC_API_KEY), META_READ_TOKEN, META_AD_ACCOUNT_ID, META_WRITE_TOKEN (later), MK_RUNNER_MODE=dry|live, RESEND_API_KEY.</p>
        </div>
        <div className="card">
          <h3>The ad account</h3>
          <div className="form">
            <label>Meta ad account id<input value={app.meta_ad_account_id || ''} disabled={ro} onChange={(e) => setApp({ ...app, meta_ad_account_id: e.target.value })} placeholder="act_1234567890" /></label>
            <label>Pixel id<input value={app.meta_pixel_id || ''} disabled={ro} onChange={(e) => setApp({ ...app, meta_pixel_id: e.target.value })} placeholder="2089045301797063" /></label>
            <label>Facebook Page id<input value={app.meta_page_id || ''} disabled={ro} onChange={(e) => setApp({ ...app, meta_page_id: e.target.value })} /></label>
            <label>Account time zone<input value={app.time_zone || ''} disabled={ro} onChange={(e) => setApp({ ...app, time_zone: e.target.value })} placeholder="Asia/Kolkata" /></label>
            <label>First country<input value={app.country || ''} disabled={ro} onChange={(e) => setApp({ ...app, country: e.target.value })} placeholder="IN" /></label>
            <label>Currency<input value={app.currency || ''} disabled={ro} onChange={(e) => setApp({ ...app, currency: e.target.value })} placeholder="INR" /></label>
            <label className="full" style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}><input type="checkbox" checked={!!app.handover_done} disabled={ro} onChange={(e) => setApp({ ...app, handover_done: e.target.checked })} style={{ width: 'auto' }} /> The outside agency has handed over — no one else edits these ads</label>
          </div>
          <button className="btn sm" style={{ marginTop: 10 }} disabled={ro} onClick={saveApp}>Save</button>
        </div>
      </div>
      <div className="section grid g2">
        <div className="card"><h3>Money and rules</h3><div className="form" style={{ gridTemplateColumns: '1fr' }}>{num.map((k) => <Field k={k} key={k} />)}</div></div>
        <div className="card"><h3>People, emails, sources, model</h3><div className="form" style={{ gridTemplateColumns: '1fr' }}>{text.map((k) => <Field k={k} key={k} />)}</div>
          <p className="muted" style={{ fontSize: 12 }}>Comma-separated. Only the approvers can say yes. The report goes to report_emails at 07:30 account time.</p>
          <label style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 8, fontSize: 13 }}>
            <input type="checkbox" checked={!!vals.auto_publish} disabled={ro} onChange={(e) => { setVals({ ...vals, auto_publish: e.target.checked }); api.settingSet('auto_publish', e.target.checked).then(() => { show(`auto_publish ${e.target.checked ? 'ON' : 'OFF'}`); reload(); }).catch((er: any) => show(er.message, true)); }} />
            Auto-publish: post each day's video without waiting for a yes (switch on only once you trust the last two weeks)
          </label></div>
      </div>
      <div className="section card">
        <div className="row" style={{ justifyContent: 'space-between' }}>
          <h3 style={{ margin: 0 }}>App brief · v{brief?.brief?.version} {brief?.brief?.approved_at ? <Pill kind="ok">approved by {brief.brief.approved_by}</Pill> : <Pill kind="warn">awaiting approval</Pill>}</h3>
          {!brief?.brief?.approved_at && <button className="btn sm" disabled={ro} onClick={async () => { try { await api.briefApprove(); show('Brief approved'); reloadBrief(); onChange(); } catch (e: any) { show(e.message, true); } }}>Approve this brief</button>}
        </div>
        <p className="muted" style={{ fontSize: 12.5 }}>What the agents may say. The planner writes only inside the allowed claims; the runner blocks ad text with banned words.</p>
        <details><summary>Allowed claims ({brief?.brief?.allowed_claims?.length || 0}) · banned words ({brief?.brief?.banned_claims?.length || 0})</summary>
          <ul>{brief?.brief?.allowed_claims?.map((c: string) => <li key={c}>{c}</li>)}</ul>
          <p><b>Banned:</b> {brief?.brief?.banned_claims?.join(', ')}</p>
        </details>
        <details><summary>Full brief</summary><pre className="report" style={{ marginTop: 8 }}>{brief?.brief?.body}</pre></details>
      </div>
    </>
  );
}
