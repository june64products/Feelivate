import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useWindowSize } from '../../hooks/useWindowSize';

/**
 * The one cookie question Feelivate has to ask.
 *
 * Everything the site stores by itself is strictly necessary (sign-in token,
 * open goal, theme) and exempt from consent. The one exception is the Meta
 * Pixel, which measures our ads: it sets a cookie and reports the visit to
 * Meta, so it is loaded only after the visitor says yes here (index.html
 * holds the loader; `feelivate_consent_ads` remembers the answer). Our own
 * page analytics are cookieless and are not gated.
 *
 * The bar can be reopened from the Privacy Policy page by dispatching the
 * `feelivate:cookie-choices` event, so the choice is reversible.
 */

export const ADS_CONSENT_KEY = 'feelivate_consent_ads';
export const COOKIE_CHOICES_EVENT = 'feelivate:cookie-choices';

const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

function readChoice(): '1' | '0' | null {
    try {
        const v = localStorage.getItem(ADS_CONSENT_KEY);
        return v === '1' || v === '0' ? v : null;
    } catch {
        return null;
    }
}

export function adsConsentGiven(): boolean {
    return readChoice() === '1';
}

export default function CookieBar() {
    const { isMobile } = useWindowSize();
    const [open, setOpen] = useState<boolean>(() => readChoice() === null);

    useEffect(() => {
        const reopen = () => setOpen(true);
        window.addEventListener(COOKIE_CHOICES_EVENT, reopen);
        return () => window.removeEventListener(COOKIE_CHOICES_EVENT, reopen);
    }, []);

    const decide = (allow: boolean) => {
        try {
            localStorage.setItem(ADS_CONSENT_KEY, allow ? '1' : '0');
        } catch {
            /* storage blocked: the bar simply shows again next time */
        }
        if (allow) {
            const px = (window as unknown as { __fvPixel?: { load: () => void } }).__fvPixel;
            try { px?.load(); } catch { /* the pixel is optional */ }
        }
        setOpen(false);
    };

    if (!open) return null;

    const btn: React.CSSProperties = {
        padding: '10px 16px', borderRadius: '100px', fontSize: '13px', fontWeight: 700, fontFamily: satoshi,
        cursor: 'pointer', letterSpacing: '0.02em', minHeight: '40px', whiteSpace: 'nowrap',
    };

    return (
        <div
            role="dialog"
            aria-label="Cookie choice"
            style={{
                position: 'fixed', left: isMobile ? '10px' : '20px', right: isMobile ? '10px' : 'auto', bottom: isMobile ? '10px' : '20px',
                zIndex: 130, maxWidth: isMobile ? undefined : '440px',
                background: 'var(--bg-surface)', color: 'var(--text-primary)', border: '1px solid var(--border-medium)',
                borderRadius: '14px', boxShadow: 'var(--shadow-lg)', padding: '14px 16px', fontFamily: satoshi,
            }}
        >
            <p style={{ margin: '0 0 10px', fontSize: '13px', lineHeight: 1.55, color: 'var(--text-secondary)' }}>
                <strong style={{ color: 'var(--text-primary)' }}>One cookie question.</strong>{' '}
                May we use the Meta Pixel to measure our ads? It sets a cookie and tells Meta you visited. Our own page analytics are cookieless and run either way.{' '}
                <Link to="/privacy#analytics-and-advertising" style={{ color: 'var(--text-primary)' }}>Details</Link>
            </p>
            <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
                <button type="button" onClick={() => decide(false)} style={{ ...btn, background: 'transparent', color: 'var(--text-primary)', border: '1px solid var(--border-medium)' }}>
                    No thanks
                </button>
                <button type="button" onClick={() => decide(true)} style={{ ...btn, background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)', border: 'none' }}>
                    Allow
                </button>
            </div>
        </div>
    );
}
