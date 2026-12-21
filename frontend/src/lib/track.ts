/**
 * The handful of moments that tell us whether a visitor became a user.
 * Names are what the Vercel Analytics dashboard shows; keep them stable.
 *
 *   start_free     — a "Start free" button was clicked (where: nav | bar | hero | price | final | page)
 *   signup         — account created (method: email | google)
 *   login          — returning sign-in (method)
 *   plan_built     — the mentor produced a week plan
 *   plan_committed — the user locked a week (the real "activation")
 *   guest_start    — a visitor typed a goal on the home page (no account yet)
 *   guest_plan     — the home page built that visitor a real draft plan
 *
 * Never send emails, names or message text — counts only.
 */
import { track as vercelTrack } from '@vercel/analytics';

type Props = Record<string, string | number | boolean>;

type Event = 'start_free' | 'signup' | 'login' | 'plan_built' | 'plan_committed' | 'guest_start' | 'guest_plan';

// The same moments go to the Meta pixel (loaded in index.html), so ads can be
// optimised for sign-ups instead of clicks. Standard event names where Meta
// has one, custom names otherwise. Still counts only, never personal data.
const META: Partial<Record<Event, [name: string, custom: boolean]>> = {
    start_free: ['StartFree', true],
    signup: ['CompleteRegistration', false],
    plan_built: ['PlanBuilt', true],
    plan_committed: ['PlanLocked', true],
    guest_start: ['GuestStart', true],
    guest_plan: ['GuestPlanBuilt', true],
};

export function track(event: Event, props: Props = {}) {
    try {
        vercelTrack(event, props);
    } catch {
        /* analytics must never break the app */
    }
    try {
        const fbq = (window as unknown as { fbq?: (...args: unknown[]) => void }).fbq;
        const m = META[event];
        if (fbq && m) fbq(m[1] ? 'trackCustom' : 'track', m[0], props);
    } catch {
        /* the pixel is optional */
    }
}
