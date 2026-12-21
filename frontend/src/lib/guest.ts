/**
 * Try-before-signup — the browser side of POST /guest/start and /guest/claim.
 *
 * A visitor who types a goal on the home page gets a temporary guest token so
 * the real mentor can ask its questions and build a real plan before any
 * account exists. That token and the guest's session live here, under keys
 * that are deliberately NOT the app's own (`access_token`, `user_id`), so a
 * guest is never mistaken for a signed-in user anywhere in the app.
 *
 * Creating an account (email or Google) calls `claimHandoff`, which moves the
 * guest's session into the new account, makes it the active session and leaves
 * a one-shot marker the workspace reads to skip the tutorial and spotlight
 * "Let's go" / "Tweak" on the plan that was just built.
 */
import { claimGuest } from '../api';

const GUEST_KEY = 'feelivate_guest';
const HANDOFF_PREFIX = 'feelivate_handoff_';
/** Matches GUEST_TOKEN_HOURS on the server. */
const GUEST_TTL_MS = 24 * 60 * 60 * 1000;

export interface GuestState {
    token: string;
    userId: string;
    /** Set once the first message has been sent. */
    sessionId: string | null;
    /** The goal as typed — shown back on the sign-up page. */
    goal: string;
    /** Theme of the draft plan, once one exists. */
    planTheme: string | null;
    createdAt: number;
}

export function readGuest(): GuestState | null {
    try {
        const raw = localStorage.getItem(GUEST_KEY);
        if (!raw) return null;
        const g = JSON.parse(raw) as GuestState;
        if (!g || typeof g.token !== 'string' || typeof g.userId !== 'string') return null;
        if (Date.now() - (g.createdAt || 0) > GUEST_TTL_MS) {
            localStorage.removeItem(GUEST_KEY);
            return null;
        }
        return g;
    } catch {
        return null;
    }
}

export function writeGuest(g: GuestState) {
    try {
        localStorage.setItem(GUEST_KEY, JSON.stringify(g));
    } catch {
        /* storage unavailable — the preview still works for this page load */
    }
}

export function clearGuest() {
    try {
        localStorage.removeItem(GUEST_KEY);
    } catch {
        /* nothing to clear */
    }
}

/**
 * Called right after an account is created or signed into. Moves the guest's
 * goal, chat and draft plan into that account. Returns true when there was a
 * plan to claim and it is now the active session; false when there was no
 * guest, or the claim failed — in which case the caller runs the normal
 * first-visit flow (tutorial and all), exactly as before this feature.
 */
export async function claimHandoff(userId: string): Promise<boolean> {
    const g = readGuest();
    if (!g || !g.sessionId) return false;
    try {
        const res = await claimGuest(g.token);
        const sid = res.active_session_id || g.sessionId;
        if (!sid) {
            clearGuest();
            return false;
        }
        localStorage.setItem('active_session_id', sid);
        localStorage.setItem(HANDOFF_PREFIX + userId, sid);
        clearGuest();
        return true;
    } catch {
        // Expired or already claimed: nothing to carry over, so the normal
        // sign-up path runs. The guest state is dropped either way.
        clearGuest();
        return false;
    }
}

/** The session a just-claimed plan lives in, if this user has one waiting. */
export function peekHandoff(userId: string | null | undefined): string | null {
    if (!userId) return null;
    try {
        return localStorage.getItem(HANDOFF_PREFIX + userId);
    } catch {
        return null;
    }
}

/** The spotlight has been seen (Let's go or Tweak was pressed). */
export function clearHandoff(userId: string | null | undefined) {
    if (!userId) return;
    try {
        localStorage.removeItem(HANDOFF_PREFIX + userId);
    } catch {
        /* nothing to clear */
    }
}
