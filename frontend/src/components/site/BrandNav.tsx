import { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import PillNav from '../PillNav';
import { useWindowSize } from '../../hooks/useWindowSize';
import { track } from '../../lib/track';

const clash = "'Clash Display', 'Inter', system-ui, sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

// Single source of truth for the site's primary navigation links.
// No "Pricing" tab: the product is free, and a pricing tab reads as a paywall
// to someone who has not read a word yet. No "Blog" tab until there are
// articles to read — an empty page makes the whole product look unfinished.
export const NAV_LINKS = [
  { label: 'Features', to: '/features' },
  { label: 'About', to: '/about' },
  { label: 'Contact', to: '/contact' },
];

/** Where "Start free" goes: the sign-up form, not the sign-in form. */
export const SIGNUP_PATH = '/login?mode=signup';
export const SIGNIN_PATH = '/login';

type Props = {
  /**
   * 'sticky'   — solid translucent bar, in normal flow (marketing pages)
   * 'floating' — fixed + transparent, sits over a full-bleed hero (story/landing)
   * 'fixed'    — fixed + solid, edge-to-edge (login) so its margins match the
   *              floating hero nav instead of being inset by the scrollbar
   */
  variant?: 'sticky' | 'floating' | 'fixed';
};

/**
 * The one navbar used across every page: theme-aware logo + animated PillNav
 * + Sign in + Start Free CTA. On phones the CTA also lives in a bar fixed to
 * the bottom of the screen, so it never scrolls away.
 */
export default function BrandNav({ variant = 'sticky' }: Props) {
  const { isMobile, isTablet } = useWindowSize();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);

  const floating = variant === 'floating';
  const isFixed = variant === 'floating' || variant === 'fixed';
  const activeLabel = NAV_LINKS.find((l) => l.to === pathname)?.label;
  const onAuthPage = pathname.startsWith('/login');

  const ctaStyle: React.CSSProperties = {
    background: 'var(--btn-primary-bg)',
    color: 'var(--btn-primary-text)',
    padding: isTablet ? '9px 14px' : '9px 18px',
    whiteSpace: 'nowrap',
    borderRadius: '100px',
    fontSize: '13px',
    fontWeight: 700,
    fontFamily: satoshi,
    textDecoration: 'none',
    textTransform: 'uppercase',
    letterSpacing: '0.03em',
    transition: 'opacity 160ms ease',
    pointerEvents: 'auto',
  };
  const signInStyle: React.CSSProperties = {
    color: 'var(--text-primary)',
    fontSize: '13.5px',
    fontWeight: 700,
    fontFamily: satoshi,
    textDecoration: 'none',
    whiteSpace: 'nowrap',
    padding: '9px 6px',
    pointerEvents: 'auto',
  };

  return (
    <>
    <nav
      style={{
        position: isFixed ? 'fixed' : 'sticky',
        top: 0,
        left: 0,
        right: 0,
        zIndex: 100,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: isMobile ? '0 20px' : isTablet ? '0 24px' : '0 40px',
        height: isMobile ? '60px' : '76px',
        background: floating ? 'transparent' : 'color-mix(in srgb, var(--bg-primary) 82%, transparent)',
        backdropFilter: floating ? 'none' : 'blur(12px)',
        WebkitBackdropFilter: floating ? 'none' : 'blur(12px)',
        borderBottom: floating ? 'none' : '1px solid var(--border-subtle)',
        pointerEvents: floating ? 'none' : 'auto',
      }}
    >
      {/* Brand — logo in a rounded square: black chip on light theme, white on
          dark theme (--accent-primary), with the mark recoloured via --logo-filter. */}
      <Link
        to="/"
        style={{ display: 'flex', alignItems: 'center', gap: '11px', textDecoration: 'none', pointerEvents: 'auto' }}
      >
        <div
          style={{
            width: '38px', height: '38px', borderRadius: '10px',
            background: 'var(--accent-primary)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            overflow: 'hidden', flexShrink: 0,
          }}
        >
          <img
            src="/logo_2_backup.png"
            alt="Feelivate"
            style={{ width: '26px', height: '26px', objectFit: 'contain', filter: 'var(--logo-filter)' }}
          />
        </div>
        <span style={{ fontWeight: 700, fontSize: '18px', letterSpacing: '-0.01em', color: 'var(--text-primary)', fontFamily: clash }}>
          Feelivate
        </span>
      </Link>

      {/* Right cluster */}
      <div style={{ display: 'flex', alignItems: 'center', gap: isMobile ? '10px' : isTablet ? '12px' : '18px', marginLeft: '16px', pointerEvents: 'auto' }}>
        {!isMobile && (
          <PillNav
            items={NAV_LINKS.map((l) => ({ label: l.label, onClick: () => navigate(l.to) }))}
            activeLabel={activeLabel}
            baseColor="var(--text-primary)"
            pillColor="var(--bg-primary)"
            pillTextColor="var(--text-primary)"
            hoveredTextColor="var(--bg-primary)"
            fontFamily={satoshi}
            ease="power3.out"
          />
        )}

        {!isMobile ? (
          <>
            {/* Existing members have their own door; "Start free" is for new ones. */}
            {!onAuthPage && <Link to={SIGNIN_PATH} style={signInStyle}>Sign in</Link>}
            <Link
              to={SIGNUP_PATH}
              style={ctaStyle}
              onClick={() => track('start_free', { where: 'nav' })}
              onMouseEnter={(e) => (e.currentTarget.style.opacity = '0.85')}
              onMouseLeave={(e) => (e.currentTarget.style.opacity = '1')}
            >
              Start Free
            </Link>
          </>
        ) : (
          <>
            {!onAuthPage && <Link to={SIGNUP_PATH} onClick={() => track('start_free', { where: 'nav' })} style={{ ...ctaStyle, padding: '8px 14px', fontSize: '12px' }}>Start Free</Link>}
            <button
              onClick={() => setOpen((v) => !v)}
              aria-label="Toggle menu"
              style={{
                background: 'var(--glass-hover)',
                border: '1px solid var(--border-medium)',
                borderRadius: '8px',
                padding: '9px',
                color: 'var(--text-primary)',
                display: 'flex',
                cursor: 'pointer',
                pointerEvents: 'auto',
              }}
            >
              {open ? <X size={18} /> : <Menu size={18} />}
            </button>
          </>
        )}
      </div>

      {/* Mobile dropdown */}
      {isMobile && open && (
        <div
          style={{
            position: 'absolute',
            top: '60px',
            left: 0,
            right: 0,
            background: 'var(--bg-primary)',
            borderBottom: '1px solid var(--border-medium)',
            padding: '12px 20px 22px',
            display: 'flex',
            flexDirection: 'column',
            gap: '2px',
            boxShadow: 'var(--shadow-xl)',
            pointerEvents: 'auto',
          }}
        >
          {NAV_LINKS.map((l) => (
            <Link
              key={l.to}
              to={l.to}
              onClick={() => setOpen(false)}
              style={{
                padding: '13px 0',
                fontSize: '15px',
                fontWeight: 600,
                fontFamily: satoshi,
                textDecoration: 'none',
                color: pathname === l.to ? 'var(--text-primary)' : 'var(--text-secondary)',
              }}
            >
              {l.label}
            </Link>
          ))}
          <Link to={SIGNIN_PATH} onClick={() => setOpen(false)} style={{ padding: '13px 0', fontSize: '15px', fontWeight: 600, fontFamily: satoshi, textDecoration: 'none', color: 'var(--text-secondary)' }}>
            Sign in
          </Link>
          <Link to={SIGNUP_PATH} onClick={() => { setOpen(false); track('start_free', { where: 'menu' }); }} style={{ ...ctaStyle, marginTop: '10px', textAlign: 'center', padding: '13px 18px' }}>
            Start Free
          </Link>
        </div>
      )}
    </nav>

    {/* Phone: the main action never scrolls out of reach. */}
    {isMobile && !onAuthPage && !floating && (
      <div
        style={{
          position: 'fixed', left: 0, right: 0, bottom: 0, zIndex: 99,
          padding: '10px 16px calc(10px + env(safe-area-inset-bottom))',
          background: 'color-mix(in srgb, var(--bg-primary) 88%, transparent)',
          backdropFilter: 'blur(12px)', WebkitBackdropFilter: 'blur(12px)',
          borderTop: '1px solid var(--border-subtle)',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px',
        }}
      >
        <span style={{ fontSize: '12px', color: 'var(--text-secondary)', fontFamily: satoshi, fontWeight: 600 }}>Free · no card</span>
        <Link to={SIGNUP_PATH} onClick={() => track('start_free', { where: 'bar' })} style={{ ...ctaStyle, padding: '12px 22px', fontSize: '13px' }}>Build my first week</Link>
      </div>
    )}
    </>
  );
}
