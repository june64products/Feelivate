// The dashboard talks to /agency/api on the same origin. The passphrase and the
// signed-in name travel as headers; only approvers may change anything.

// Relative to where the dashboard is served: /api standalone, /agency/api inside the product.
const BASE = (import.meta.env.VITE_AGENTS_API as string | undefined) || new URL('api', document.baseURI).pathname.replace(/\/$/, '');

export interface Session { key: string; name: string; approver: boolean }

const SKEY = 'agents_session';

export function getSession(): Session | null {
  try { const r = localStorage.getItem(SKEY); return r ? JSON.parse(r) : null; } catch { return null; }
}
export function setSession(s: Session | null) {
  try { s ? localStorage.setItem(SKEY, JSON.stringify(s)) : localStorage.removeItem(SKEY); } catch { /* ignore */ }
}

export class ApiError extends Error { status: number; constructor(status: number, msg: string) { super(msg); this.status = status; } }

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const s = getSession();
  const headers: Record<string, string> = { 'Content-Type': 'application/json', ...(init.headers as Record<string, string> || {}) };
  if (s) { headers['X-Agents-Key'] = s.key; headers['X-Agents-Name'] = s.name; }
  const r = await fetch(BASE + path, { ...init, headers });
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail || j); } catch { /* keep */ }
    if (r.status === 401) { setSession(null); window.dispatchEvent(new Event('agents:logout')); }
    throw new ApiError(r.status, msg);
  }
  return r.json();
}

export const api = {
  health: () => req<any>('/health'),
  login: (passphrase: string, name: string) => req<{ ok: boolean; name: string; approver: boolean }>('/login', { method: 'POST', body: JSON.stringify({ passphrase, name }) }),
  today: () => req<any>('/today'),
  agents: () => req<any>('/agents'),
  activity: (sinceId: number) => req<any>(`/activity?since_id=${sinceId}`),
  run: (name: string) => req<any>(`/agents/${name}/run`, { method: 'POST' }),
  proposals: (status?: string) => req<any>('/proposals' + (status ? `?status=${status}` : '')),
  approve: (id: number) => req<any>(`/proposals/${id}/approve`, { method: 'POST', body: '{}' }),
  reject: (id: number, note?: string) => req<any>(`/proposals/${id}/reject`, { method: 'POST', body: JSON.stringify({ note }) }),
  stop: () => req<any>('/stop', { method: 'POST', body: JSON.stringify({ confirm: true }) }),
  stopClear: () => req<any>('/stop/clear', { method: 'POST', body: '{}' }),
  ads: () => req<any>('/ads'),
  experiments: () => req<any>('/experiments'),
  experimentUpdate: (id: number, body: any) => req<any>(`/experiments/${id}`, { method: 'POST', body: JSON.stringify(body) }),
  ideas: () => req<any>('/ideas'),
  ideaUpdate: (id: number, status: string) => req<any>(`/ideas/${id}`, { method: 'POST', body: JSON.stringify({ status }) }),
  creatives: () => req<any>('/creatives'),
  creativeAdd: (body: any) => req<any>('/creatives', { method: 'POST', body: JSON.stringify(body) }),
  creativeUpdate: (id: number, body: any) => req<any>(`/creatives/${id}`, { method: 'POST', body: JSON.stringify(body) }),
  reports: () => req<any>('/reports'),
  posts: () => req<any>('/posts'),
  postApprove: (id: number, caption?: string, scheduledAt?: string | null, hashtags?: string) => req<any>(`/posts/${id}/approve`, { method: 'POST', body: JSON.stringify({ caption, hashtags, scheduled_at: scheduledAt || null }) }),
  publishAll: () => req<any>('/posts/publish-all', { method: 'POST', body: '{}' }),
  unpublish: (creativeId: number) => req<any>(`/creatives/${creativeId}/unpublish`, { method: 'POST', body: '{}' }),
  creativeSchedule: (creativeId: number, iso: string | null) => req<any>(`/creatives/${creativeId}/schedule`, { method: 'POST', body: JSON.stringify({ scheduled_at: iso }) }),
  propose: (creativeId: number, iso: string | null) => req<any>(`/creatives/${creativeId}/propose`, { method: 'POST', body: JSON.stringify({ scheduled_at: iso }) }),
  coverSet: (creativeId: number, url: string) => req<any>(`/creatives/${creativeId}/cover`, { method: 'POST', body: JSON.stringify({ url }) }),
  confirm: (creativeIds?: number[]) => req<any>('/posts/confirm', { method: 'POST', body: JSON.stringify({ creative_ids: creativeIds || null }) }),
  digest: () => req<any>('/agents/digest/run', { method: 'POST' }),
  bulkSchedule: (start: string, everyHours: number) => req<any>('/posts/bulk-schedule', { method: 'POST', body: JSON.stringify({ start, every_hours: everyHours }) }),
  mediaDelete: (id: string) => req<any>(`/media/${id}`, { method: 'DELETE' }),
  upload: (files: File[], note: string, audience: string, kind: 'feed' | 'story', carousel: 'auto' | '0',
           plan: { platforms: string; perDay: number; start: string | null; at?: string | null; now?: boolean }, onProgress?: (pct: number) => void) => new Promise<any>((resolve, reject) => {
    const s = getSession(); const fd = new FormData();
    files.forEach((f) => fd.append('files', f, f.name)); fd.append('note', note); fd.append('audience', audience);
    fd.append('kind', kind); fd.append('carousel', carousel);
    fd.append('platforms', plan.platforms); fd.append('per_day', String(plan.perDay)); fd.append('start', plan.start || '');
    fd.append('at', plan.at || ''); fd.append('now', plan.now ? '1' : '0');
    const x = new XMLHttpRequest(); x.open('POST', BASE + '/media');
    if (s) { x.setRequestHeader('X-Agents-Key', s.key); x.setRequestHeader('X-Agents-Name', s.name); }
    x.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100)); };
    x.onload = () => { try { const j = JSON.parse(x.responseText); if (x.status >= 400) reject(new ApiError(x.status, typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail))); else resolve(j); } catch { reject(new ApiError(x.status, x.statusText)); } };
    x.onerror = () => reject(new ApiError(0, 'Upload failed (network)'));
    x.send(fd);
  }),
  postReject: (id: number, note?: string) => req<any>(`/posts/${id}/reject`, { method: 'POST', body: JSON.stringify({ caption: note }) }),
  postEdit: (id: number, caption: string, hashtags?: string) => req<any>(`/posts/${id}`, { method: 'POST', body: JSON.stringify({ caption, hashtags }) }),
  pageStatus: () => req<any>('/page-status'),
  channels: (fresh = false) => req<any>('/channels' + (fresh ? '?fresh=1' : '')),
  refresh: () => req<any>('/agents/refresh/run', { method: 'POST' }),
  settings: () => req<any>('/settings'),
  settingSet: (key: string, value: any) => req<any>('/settings', { method: 'POST', body: JSON.stringify({ key, value }) }),
  appSet: (body: any) => req<any>('/app', { method: 'POST', body: JSON.stringify(body) }),
  brief: () => req<any>('/brief'),
  briefApprove: () => req<any>('/brief/approve', { method: 'POST', body: '{}' }),
  briefEdit: (body: any) => req<any>('/brief', { method: 'POST', body: JSON.stringify(body) }),
  llmStatus: () => req<any>('/llm-status'),
  metaStatus: () => req<any>('/meta-status'),
};
