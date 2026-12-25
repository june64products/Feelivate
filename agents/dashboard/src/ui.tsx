import { useEffect, useState } from 'react';

export function fmtMoney(v: number | null | undefined, cur = 'INR') {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const sym = cur === 'INR' ? '₹' : cur === 'USD' ? '$' : cur === 'GBP' ? '£' : cur === 'EUR' ? '€' : cur + ' ';
  return sym + Math.round(v).toLocaleString('en-IN');
}
export function fmtTime(iso?: string | null) {
  if (!iso) return '—';
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z');
  return d.toLocaleString(undefined, { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}
export function fmtClock(iso?: string | null) {
  if (!iso) return '';
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z');
  return d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}
export function ago(iso?: string | null) {
  if (!iso) return 'never';
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z').getTime();
  const s = Math.max(0, Math.round((Date.now() - d) / 1000));
  if (s < 60) return `${s}s ago`; if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`; return `${Math.round(s / 86400)} d ago`;
}

export function Pill({ kind, children }: { kind: 'ok' | 'warn' | 'bad' | 'info' | 'mute' | 'live'; children: React.ReactNode }) {
  return <span className={`pill ${kind}`}>{children}</span>;
}
export function verdictPill(v?: string | null) {
  if (v === 'working') return <Pill kind="ok">working</Pill>;
  if (v === 'not_working') return <Pill kind="bad">not working</Pill>;
  return <Pill kind="mute">too early</Pill>;
}
export function statusPill(s?: string | null) {
  const map: Record<string, 'ok' | 'warn' | 'bad' | 'info' | 'mute' | 'live'> = {
    ok: 'ok', done: 'ok', approved: 'info', proposed: 'warn', running: 'live', checking: 'live', simulated: 'info',
    rejected: 'mute', expired: 'mute', blocked: 'bad', failed: 'bad', skipped: 'warn', broken: 'bad', warning: 'warn',
    no_data: 'mute', no_token: 'bad', ready: 'ok', in_use: 'info', brief: 'warn', rendering: 'live', retired: 'mute',
    new: 'info', picked: 'ok', dismissed: 'mute', winner: 'ok', loser: 'bad', inconclusive: 'mute', cancelled: 'mute',
  };
  return <Pill kind={map[s || ''] || 'mute'}>{(s || '—').replace('_', ' ')}</Pill>;
}

export function useToast() {
  const [t, setT] = useState<{ msg: string; bad?: boolean } | null>(null);
  useEffect(() => { if (!t) return; const id = setTimeout(() => setT(null), 3800); return () => clearTimeout(id); }, [t]);
  return { toast: t, show: (msg: string, bad = false) => setT({ msg, bad }) };
}

export function Confirm({ title, body, onYes, onNo, yes = 'Yes, do it', danger = false }: { title: string; body: React.ReactNode; onYes: () => void; onNo: () => void; yes?: string; danger?: boolean }) {
  return (
    <div className="modal-bg" onClick={onNo}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        <div style={{ color: 'var(--ink-2)', marginBottom: 16 }}>{body}</div>
        <div className="row" style={{ justifyContent: 'flex-end' }}>
          <button className="ghost" onClick={onNo}>Cancel</button>
          <button className={`btn ${danger ? 'bad' : ''}`} onClick={onYes}>{yes}</button>
        </div>
      </div>
    </div>
  );
}
