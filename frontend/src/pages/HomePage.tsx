import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Check, ChevronDown } from 'lucide-react';
import Seo, { SITE_URL } from '../components/site/Seo';
import BrandNav, { SIGNUP_PATH } from '../components/site/BrandNav';
import SiteFooter from '../components/site/SiteFooter';
import Testimonials from '../components/site/Testimonials';
import Clip from '../components/site/Clip';
import GuestStart from '../components/site/GuestStart';
import { AmbientGlow, LiveKicker, Rise, Words } from '../components/site/HeroMotion';
import { useWindowSize } from '../hooks/useWindowSize';
import { useDocumentScroll } from '../hooks/useDocumentScroll';
import { track } from '../lib/track';

// Hero choreography, seconds from mount.
const HERO_T = { kicker: 0.05, headline: 0.15, body: 0.5, box: 0.6, note: 0.9, clip: 0.4 };

const clash = "'Clash Display', 'Inter', system-ui, sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

/*
 * The page in the order a new visitor needs it: what you get and the product
 * itself, proof, how it works once, what's included (the weekly lock first),
 * the price, six questions, the button. One example person throughout — Rohan,
 * learning guitar — so every number on the page is the same person's week.
 * The clips are the real app, recorded from his account.
 */

// Short product clips: the real interface, one example account, no sound.
const DEMO = [
  { src: '/videos/02-plan-lock.mp4', poster: '/videos/02-plan-lock.jpg', title: 'It builds the week. You lock it.', desc: 'Seven days, one task each. Tweak it in a line; then it stays put.' },
  { src: '/videos/03-day-one.mp4', poster: '/videos/03-day-one.jpg', title: 'One task a day.', desc: 'Done in a tap. Sixty seconds at night on how it went.' },
  { src: '/videos/04-week.mp4', poster: '/videos/04-week.jpg', title: 'Day two to day seven.', desc: 'The streak is real: it only grows when you show up.' },
];

const STEPS = [
  { n: '01', title: 'Say the goal in your own words', desc: 'No forms. Four quick questions, and your accountability partner builds a 7-day plan around your time and your starting point.' },
  { n: '02', title: 'Lock the week', desc: "Once you commit, the week is set. One task lands in your inbox each day at your hour; one tap in the email marks it done." },
  { n: '03', title: 'Sunday: the honest read', desc: 'What you did against what you said, in your own words from the evening notes. The next week is planned from it.' },
];

const INCLUDED = [
  ['The weekly lock', 'Commit once, then the plan cannot quietly get easier mid-week.'],
  ['Daily task email', "Today's exact task, at your time, in your timezone, with how to start."],
  ['Streaks and check-ins', 'A tap a day. The streak only reflects days you actually did the thing.'],
  ['The Sunday report', 'Wins, dips and the pattern, compared with last week. No spin.'],
  ['Evening voice note', 'Sixty seconds on how it went. Your partner reads it back to you on Sunday.'],
  ['A partner that remembers', 'Every chat, every week. You never re-explain yourself.'],
];

const FAQS = [
  { q: 'What is Feelivate?', a: 'An AI accountability partner. You tell it one goal, it builds a 7-day plan with you, locks it, emails you one task a day, and on Sunday reads your week back to you in plain words.' },
  { q: 'How much does it cost?', a: 'Nothing while it is in early access. The full product, not a trial: no credit card, no card on file, no automatic billing.' },
  { q: 'Will I be charged later?', a: "No surprise charges. There is no billing today and no card to charge. If paid plans ever launch, founding members will be told well in advance." },
  { q: 'What happens if I miss a day?', a: 'Your streak starts with one shield, so a single slip is covered quietly. After that a missed day shows as missed, the streak reflects it, and the Sunday report says so plainly. A missed day is information, not a verdict: the next week is planned around what actually happened.' },
  { q: 'Is my voice and emotion data private?', a: 'Yes. Evening notes and emotion logs are used only to write your report and shape your plan. Sensitive fields are redacted from our logs by default, and nothing is shared or sold.' },
  { q: 'How is it different from a habit app?', a: 'A habit app logs what you did. Feelivate builds the plan first, locks it, follows up every day, and compares what you did with what you said. Streaks keep you going; the report tells you the truth.' },
];

function Kicker({ children, color = 'var(--text-muted)' }: { children: React.ReactNode; color?: string }) {
  return (
    <span style={{ fontSize: '11px', fontWeight: 700, letterSpacing: '0.15em', textTransform: 'uppercase', color, fontFamily: satoshi }}>
      {children}
    </span>
  );
}

function PrimaryCta({ children = 'Build my first week free', to = SIGNUP_PATH, where }: { children?: React.ReactNode; to?: string; where: string }) {
  return (
    <Link to={to} onClick={() => track('start_free', { where })} style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)', padding: '15px 26px', borderRadius: '4px', fontSize: '14px', fontWeight: 700, fontFamily: satoshi, letterSpacing: '0.02em', textTransform: 'uppercase', textDecoration: 'none', minHeight: '44px' }}>
      {children} <ArrowRight size={15} />
    </Link>
  );
}

const h2 = (isMobile: boolean, size = 40): React.CSSProperties => ({
  fontSize: isMobile ? `${Math.round(size * 0.7)}px` : `${size}px`, fontWeight: 700, letterSpacing: '-0.01em', lineHeight: 1.08, margin: '14px 0 14px', fontFamily: clash,
});
const body: React.CSSProperties = { fontSize: '15px', color: 'var(--text-secondary)', lineHeight: 1.65, fontFamily: satoshi, fontWeight: 500 };

export default function HomePage() {
  const { isMobile } = useWindowSize();
  const navigate = useNavigate();
  const [openFaq, setOpenFaq] = useState<number | null>(0);
  // The page scrolls as a document, not inside a pane (phone keyboards).
  useDocumentScroll();

  // Logged-in users go straight to the app.
  useEffect(() => {
    if (typeof window !== 'undefined' && localStorage.getItem('access_token') && localStorage.getItem('user_id')) {
      navigate('/app', { replace: true });
    }
  }, [navigate]);

  const pad = isMobile ? '56px 20px' : '88px 48px';
  const maxW = '1080px';

  const jsonLd = [
    {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: 'Feelivate',
      applicationCategory: 'LifestyleApplication',
      operatingSystem: 'Web',
      description: 'AI accountability partner that turns one goal into a locked 7-day action plan with daily task emails, streaks, an honest weekly report and voice check-ins.',
      url: SITE_URL + '/',
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD', description: 'Free while in early access' },
    },
    {
      '@context': 'https://schema.org',
      '@type': 'FAQPage',
      mainEntity: FAQS.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })),
    },
  ];

  const scrollToHow = (e: React.MouseEvent) => {
    e.preventDefault();
    document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  // The first minute with the product: say the goal, four questions. Real UI, Rohan's account.
  const heroClip = (
    <Rise delay={HERO_T.clip} y={24}>
      <div style={{ maxWidth: isMobile ? '260px' : '340px', margin: isMobile ? '36px auto 0' : '0 auto' }}>
        <Clip src="/videos/01-say-it.mp4" poster="/videos/01-say-it.jpg" label="Typing a goal into Feelivate; the partner asks four quick questions" priority radius={isMobile ? 22 : 28} />
      </div>
    </Rise>
  );

  return (
    <div style={{ background: 'var(--bg-primary)', color: 'var(--text-primary)', minHeight: '100vh', overflowX: 'hidden', paddingBottom: isMobile ? '72px' : 0 }}>
      <Seo
        title="AI Accountability Partner For Goals That Actually Stick"
        description="Goals were never your problem. Follow-through was. Tell Feelivate one goal: it builds your 7-day plan, locks it, and emails you one task a day. Free in early access."
        path="/"
        jsonLd={jsonLd}
      />
      <BrandNav />

      {/* 1 · Headline, then the product itself: type a goal, get a real plan, before any account.
             On a phone the goal box sits right under the headline and the clip moves below it. */}
      <header style={{ position: 'relative', padding: isMobile ? '28px 20px 44px' : '64px 48px 72px', borderBottom: '1px solid var(--border-subtle)', overflow: 'hidden' }}>
        <AmbientGlow />
        {/* minmax(0, …) tracks + minWidth 0: the goal box holds a horizontally scrolling
            chip row, and a plain 1fr track would widen to fit it on a phone. */}
        <div style={{ position: 'relative', zIndex: 1, maxWidth: '1140px', margin: '0 auto', display: 'grid', gridTemplateColumns: isMobile ? 'minmax(0, 1fr)' : 'minmax(0, 1.15fr) minmax(0, 0.85fr)', gap: isMobile ? '0' : '56px', alignItems: 'start' }}>
          <div style={{ minWidth: 0 }}>
            <Rise delay={HERO_T.kicker} y={10}>
              <LiveKicker>AI accountability partner</LiveKicker>
            </Rise>
            <Words
              text="Goals were never your problem. Follow-through was."
              accent="Follow-through"
              delay={HERO_T.headline}
              style={{ fontSize: isMobile ? '32px' : '54px', fontWeight: 700, letterSpacing: '-0.01em', lineHeight: 1.04, margin: '14px 0 12px', fontFamily: clash }}
            />
            <Rise delay={HERO_T.body}>
              <p style={{ ...body, fontSize: isMobile ? '15px' : '17px', marginBottom: isMobile ? '16px' : '22px', maxWidth: '520px' }}>
                Type one goal. Your partner asks four questions and builds your 7-day plan, right here, before you sign up.
              </p>
            </Rise>
            <Rise delay={HERO_T.box} y={14}>
              <GuestStart />
            </Rise>
            <Rise delay={HERO_T.note} y={8}>
              <p style={{ marginTop: '14px', fontSize: '13.5px', color: 'var(--text-secondary)', fontFamily: satoshi, fontWeight: 700 }}>
                Free in early access. No credit card.{' '}
                <a href="#how-it-works" onClick={scrollToHow} style={{ color: 'var(--text-primary)', fontWeight: 700 }}>See how it works</a>
              </p>
            </Rise>
          </div>

          {heroClip}
        </div>
      </header>

      {/* 2 · The product, three more moments */}
      <section style={{ padding: pad, borderBottom: '1px solid var(--border-subtle)' }}>
        <div style={{ maxWidth: maxW, margin: '0 auto' }}>
          <div style={{ textAlign: 'center', marginBottom: isMobile ? '22px' : '36px' }}>
            <Kicker>The real thing</Kicker>
            <h2 style={{ ...h2(isMobile), maxWidth: '640px', marginLeft: 'auto', marginRight: 'auto' }}>This is a week with Feelivate.</h2>
            <p style={{ ...body, maxWidth: '520px', margin: '0 auto' }}>Recorded from a real account: Rohan, learning guitar. Nothing staged.</p>
          </div>
          <div style={{
            display: isMobile ? 'flex' : 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: isMobile ? '14px' : '24px',
            overflowX: isMobile ? 'auto' : 'visible', scrollSnapType: isMobile ? 'x mandatory' : undefined,
            margin: isMobile ? '0 -20px' : 0, padding: isMobile ? '0 20px 8px' : 0,
          }}>
            {DEMO.map((d) => (
              <div key={d.src} style={{ flex: isMobile ? '0 0 78%' : undefined, scrollSnapAlign: 'center' }}>
                <Clip src={d.src} poster={d.poster} label={d.title} />
                <h3 style={{ fontSize: '16px', fontWeight: 700, fontFamily: clash, letterSpacing: '-0.01em', margin: '14px 0 4px' }}>{d.title}</h3>
                <p style={{ ...body, fontSize: '13.5px' }}>{d.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 3 · Proof before the explanation */}
      <Testimonials />

      {/* 4 · How it works, once */}
      <section id="how-it-works" style={{ padding: pad, borderBottom: '1px solid var(--border-subtle)', scrollMarginTop: '80px' }}>
        <div style={{ maxWidth: maxW, margin: '0 auto' }}>
          <Kicker>How it works</Kicker>
          <h2 style={{ ...h2(isMobile), maxWidth: '620px' }}>One goal in. One task a day out. One honest read every Sunday.</h2>
          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : 'repeat(3, 1fr)', gap: '18px', marginTop: '28px' }}>
            {STEPS.map((s) => (
              <div key={s.n} style={{ padding: '24px 22px', border: '1px solid var(--border-medium)', borderRadius: '4px' }}>
                <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--accent-warm-text)', fontFamily: satoshi, letterSpacing: '0.1em', marginBottom: '10px' }}>{s.n}</div>
                <h3 style={{ fontSize: '17px', fontWeight: 700, fontFamily: clash, letterSpacing: '-0.01em', marginBottom: '8px' }}>{s.title}</h3>
                <p style={{ ...body, fontSize: '13.5px' }}>{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 5 · What you get, the weekly lock first, and the Sunday report on screen */}
      <section style={{ padding: pad, borderBottom: '1px solid var(--border-subtle)' }}>
        <div style={{ maxWidth: maxW, margin: '0 auto', display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: isMobile ? '32px' : '56px', alignItems: 'center' }}>
          <div>
            <Kicker>What you get</Kicker>
            <h2 style={h2(isMobile)}>A locked week, and a Sunday that tells the truth.</h2>
            <ul style={{ listStyle: 'none', margin: '24px 0 0', padding: 0, display: 'flex', flexDirection: 'column', gap: '14px' }}>
              {INCLUDED.map(([t, d]) => (
                <li key={t} style={{ display: 'flex', gap: '12px', alignItems: 'flex-start' }}>
                  <Check size={16} style={{ flexShrink: 0, marginTop: '3px', color: 'var(--accent-warm-text)' }} />
                  <span style={{ fontFamily: satoshi }}>
                    <b style={{ fontSize: '14.5px', fontWeight: 700, color: 'var(--text-primary)' }}>{t}</b>
                    <span style={{ display: 'block', fontSize: '13.5px', color: 'var(--text-secondary)', lineHeight: 1.55, fontWeight: 500 }}>{d}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: isMobile ? '12px' : '18px' }}>
            <div>
              <Clip src="/videos/05-report.mp4" poster="/videos/05-report.jpg" label="The Sunday report: at a glance, and how each evening felt" />
              <p style={{ ...body, fontSize: '12.5px', margin: '10px 2px 0' }}>Sunday: the numbers, compared with last week.</p>
            </div>
            <div>
              <Clip src="/videos/06-report-words.mp4" poster="/videos/06-report-words.jpg" label="The Sunday report: your own words read back, next week, and day by day" />
              <p style={{ ...body, fontSize: '12.5px', margin: '10px 2px 0' }}>Your own words, read back. Then next week.</p>
            </div>
          </div>
        </div>
      </section>

      {/* 6 · The price */}
      <section style={{ padding: pad, borderBottom: '1px solid var(--border-subtle)' }}>
        <div style={{ maxWidth: maxW, margin: '0 auto', display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: isMobile ? '28px' : '56px', alignItems: 'center' }}>
          <div>
            <Kicker>What it costs</Kicker>
            <h2 style={h2(isMobile)}>Free while in early access.</h2>
            <p style={body}>
              The full product, as founding members get it. Not a trial, not a limited tier. No credit card to start, no card on file, no automatic billing.
            </p>
          </div>
          <div style={{ border: '1px solid var(--border-medium)', borderRadius: '4px', padding: isMobile ? '26px 22px' : '32px 30px', background: 'var(--card-bg)' }}>
            <Kicker color="var(--accent-warm-text)">Founding member</Kicker>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '10px', margin: '12px 0 8px', flexWrap: 'wrap' }}>
              <span style={{ fontSize: isMobile ? '44px' : '52px', fontWeight: 700, fontFamily: clash, letterSpacing: '-0.01em', lineHeight: 1 }}>Free</span>
              <span style={{ fontSize: '14px', color: 'var(--text-secondary)', fontFamily: satoshi, fontWeight: 500 }}>everything unlocked</span>
            </div>
            <p style={{ ...body, fontSize: '13.5px', marginBottom: '22px' }}>Plan, lock, daily email, streaks, voice notes, the Sunday report, calendar sync.</p>
            <PrimaryCta where="price" />
          </div>
        </div>
      </section>

      {/* 7 · Six questions */}
      <section style={{ padding: pad, borderBottom: '1px solid var(--border-subtle)' }}>
        <div style={{ maxWidth: '760px', margin: '0 auto' }}>
          <div style={{ textAlign: 'center', marginBottom: '32px' }}>
            <Kicker>Questions</Kicker>
            <h2 style={h2(isMobile)}>The six people ask first</h2>
          </div>
          <div style={{ border: '1px solid var(--border-medium)', borderRadius: '2px', overflow: 'hidden' }}>
            {FAQS.map((f, i) => (
              <div key={f.q} style={{ borderTop: i === 0 ? 'none' : '1px solid var(--border-subtle)' }}>
                <button
                  onClick={() => setOpenFaq(openFaq === i ? null : i)}
                  aria-expanded={openFaq === i}
                  style={{ width: '100%', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '16px', padding: '18px 22px', minHeight: '56px', background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', color: 'var(--text-primary)' }}
                >
                  <span style={{ fontSize: '15.5px', fontWeight: 700, fontFamily: clash, letterSpacing: '-0.01em' }}>{f.q}</span>
                  <ChevronDown size={18} style={{ flexShrink: 0, transform: openFaq === i ? 'rotate(180deg)' : 'none', transition: 'transform 200ms ease', color: 'var(--text-secondary)' }} />
                </button>
                {openFaq === i && (
                  <p style={{ ...body, padding: '0 22px 20px', fontSize: '14px' }}>{f.a}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 8 · The last thing on the page is the action */}
      <section style={{ padding: isMobile ? '64px 20px' : '100px 48px', textAlign: 'center' }}>
        <div style={{ maxWidth: '620px', margin: '0 auto' }}>
          <h2 style={{ ...h2(isMobile, 48), marginBottom: '16px' }}>Your first week is one chat away.</h2>
          <p style={{ ...body, marginBottom: '28px' }}>Free in early access. Say the goal; your partner builds the plan.</p>
          <PrimaryCta where="final" />
        </div>
      </section>

      <SiteFooter />
    </div>
  );
}
