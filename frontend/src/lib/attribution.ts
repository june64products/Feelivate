/**
 * First-touch attribution: which ad (or link) brought this visitor.
 *
 * On the first page view we keep the UTM values from the address — Meta fills
 * utm_content with {{ad.id}} on our ads — in localStorage, and send them with
 * sign-up, Google sign-in and guest claim. The server keeps only the ad id and
 * the labels against the user id (app/agency/attribution.py); nothing here is
 * personal. First touch wins: a later visit without UTMs does not overwrite it.
 */

export interface Attribution {
    utm_source?: string;
    utm_medium?: string;
    utm_campaign?: string;
    utm_content?: string;
    landing_path?: string;
    ts?: string;
}

const KEY = 'feelivate_attribution';
const FIELDS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content'] as const;

/** Call once on app load. Stores the UTMs of this visit if none were stored before. */
export function captureAttribution(): void {
    try {
        if (localStorage.getItem(KEY)) return;
        const q = new URLSearchParams(window.location.search);
        const a: Attribution = {};
        let any = false;
        for (const f of FIELDS) {
            const v = q.get(f);
            if (v) { a[f] = v.slice(0, 200); any = true; }
        }
        // fbclid alone means a Meta click without UTMs; record the source at least
        if (!any && q.get('fbclid')) { a.utm_source = 'meta'; any = true; }
        if (!any) return;
        a.landing_path = window.location.pathname.slice(0, 200);
        a.ts = new Date().toISOString();
        localStorage.setItem(KEY, JSON.stringify(a));
    } catch {
        /* storage blocked: the sign-up is simply unattributed */
    }
}

export function getAttribution(): Attribution | undefined {
    try {
        const raw = localStorage.getItem(KEY);
        if (!raw) return undefined;
        const a = JSON.parse(raw) as Attribution;
        return a && typeof a === 'object' ? a : undefined;
    } catch {
        return undefined;
    }
}
