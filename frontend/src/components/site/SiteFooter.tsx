import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useWindowSize } from '../../hooks/useWindowSize';

const clash = "'Clash Display', 'Inter', system-ui, sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

// Theme-aware translucent shades built on --text-primary.
const tp = (pct: number) => `color-mix(in srgb, var(--text-primary) ${pct}%, transparent)`;
const dim = tp(72);
const dimmer = tp(55);

function Col({ heading, links, isMobile }: { heading: string; links: { label: string; to: string }[]; isMobile: boolean }) {
  return (
    <div>
      <h4 style={{ fontSize: '11px', fontWeight: 700, color: dimmer, letterSpacing: '0.12em', textTransform: 'uppercase', marginBottom: '12px', fontFamily: satoshi }}>
        {heading}
      </h4>
      {links.map((l) => (
        <Link
          key={l.to}
          to={l.to}
          // On a phone each link is a 44px-tall target, not a 21px line of text.
          style={{ display: 'flex', alignItems: 'center', minHeight: isMobile ? '44px' : '30px', fontSize: '13.5px', color: dim, textDecoration: 'none', fontFamily: satoshi, fontWeight: 500, transition: 'color 150ms ease' }}
          onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--text-primary)')}
          onMouseLeave={(e) => (e.currentTarget.style.color = dim)}
        >
          {l.label}
        </Link>
      ))}
    </div>
  );
}

/** The one footer, used on every page including sign-in. */
export default function SiteFooter() {
  const { isMobile } = useWindowSize();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);

  return (
    <footer style={{ background: 'var(--bg-secondary)', padding: isMobile ? '40px 24px 28px' : '56px 48px 32px', borderTop: '1px solid var(--border-subtle)' }}>
      <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr 1fr' : '1.4fr 1fr 1fr 1fr 1.3fr', gap: '32px', maxWidth: '1200px', margin: '0 auto 40px' }}>
        {/* Brand */}
        <div style={{ gridColumn: isMobile ? '1 / -1' : 'auto' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
            <div style={{ width: '34px', height: '34px', borderRadius: '9px', background: 'var(--accent-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'hidden', flexShrink: 0 }}>
              <img src="/logo_2_backup.png" alt="Feelivate logo" style={{ width: '24px', height: '24px', objectFit: 'contain', filter: 'var(--logo-filter)' }} />
            </div>
            <span style={{ fontWeight: 700, fontSize: '16px', color: 'var(--text-primary)', fontFamily: clash, letterSpacing: '-0.01em' }}>Feelivate</span>
          </div>
          <p style={{ fontSize: '13px', color: dim, lineHeight: 1.65, fontFamily: satoshi, fontWeight: 500, marginBottom: '16px', maxWidth: '260px' }}>
            AI accountability partner. One goal, a locked 7-day plan, one task a day.
          </p>
          <p style={{ fontSize: '11px', color: dimmer, fontFamily: satoshi, fontWeight: 500, letterSpacing: '0.05em' }}>
            By <span style={{ fontWeight: 700, color: dim, letterSpacing: '0.08em' }}>JUNE64</span>
          </p>
        </div>

        {/* Blog stays out of the footer until there are articles to read. */}
        <Col isMobile={isMobile} heading="Product" links={[{ label: 'Features', to: '/features' }, { label: 'Start free', to: '/login?mode=signup' }, { label: 'Sign in', to: '/login' }]} />
        <Col isMobile={isMobile} heading="Company" links={[{ label: 'About', to: '/about' }, { label: 'Contact', to: '/contact' }]} />
        <Col isMobile={isMobile} heading="Legal" links={[{ label: 'Privacy Policy', to: '/privacy' }, { label: 'Terms of Service', to: '/terms' }]} />

        {/* Contact + Newsletter */}
        <div style={{ gridColumn: isMobile ? '1 / -1' : 'auto' }}>
          <h4 style={{ fontSize: '11px', fontWeight: 700, color: dimmer, letterSpacing: '0.12em', textTransform: 'uppercase', marginBottom: '12px', fontFamily: satoshi }}>Contact</h4>
          <a href="mailto:info@june64.com" style={{ display: 'flex', alignItems: 'center', minHeight: isMobile ? '44px' : '30px', fontSize: '13.5px', color: dim, textDecoration: 'none', fontFamily: satoshi, fontWeight: 500 }}>info@june64.com</a>
          <p style={{ fontSize: '13.5px', color: dim, marginBottom: '14px', fontFamily: satoshi, fontWeight: 500 }}>London, UK</p>

          {/* Newsletter */}
          {sent ? (
            <p style={{ fontSize: '12.5px', color: dim, fontFamily: satoshi, fontWeight: 500 }}>Thanks — you're on the list.</p>
          ) : (
            <form
              onSubmit={(e) => { e.preventDefault(); if (email.trim()) setSent(true); }}
              style={{ display: 'flex', gap: '8px', maxWidth: '260px' }}
            >
              <label style={{ flex: 1, minWidth: 0 }}>
                <span style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)' }}>Email for updates</span>
                <input
                  type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Your email"
                  style={{ width: '100%', boxSizing: 'border-box', background: 'var(--glass-hover)', border: '1px solid var(--border-medium)', borderRadius: '4px', padding: '11px', color: 'var(--text-primary)', fontSize: '13px', fontFamily: satoshi, outline: 'none' }}
                />
              </label>
              <button type="submit" style={{ background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)', border: 'none', borderRadius: '4px', padding: '0 14px', minHeight: '44px', fontSize: '12px', fontWeight: 700, fontFamily: satoshi, cursor: 'pointer' }}>
                Join
              </button>
            </form>
          )}
        </div>
      </div>

      {/* Bottom bar */}
      <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', maxWidth: '1200px', margin: '0 auto', flexWrap: 'wrap', gap: '8px' }}>
        <p style={{ fontSize: '12px', color: dimmer, fontFamily: satoshi, fontWeight: 500 }}>© 2026 Feelivate. All rights reserved.</p>
        <p style={{ fontSize: '12px', color: dimmer, fontFamily: satoshi, fontWeight: 500 }}>
          A product of <span style={{ fontWeight: 700, color: dim }}>JUNE64</span>
        </p>
      </div>
    </footer>
  );
}
