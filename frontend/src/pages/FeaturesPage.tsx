import { useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import PageShell from '../components/site/PageShell';
import { PageHero, PrimaryCta, clash, satoshi } from '../components/site/ui';
import { SITE_URL } from '../components/site/Seo';
import Clip from '../components/site/Clip';
import { useWindowSize } from '../hooks/useWindowSize';

type Group = { act: string; title: string; blurb: string; clip: { src: string; poster: string; label: string }; points: [string, string][] };

/*
 * Three steps, each shown before it is explained: a real clip of the app on
 * one side, three short points on the other. The weekly lock leads, because
 * it is the thing a habit app does not have.
 */
const GROUPS: Group[] = [
  {
    act: 'Step 01',
    title: 'Plan it, then lock it',
    blurb: 'Say the goal in your own words. Four quick questions later you have a 7-day plan built around your time. Tweak it in a line. Then commit: the week is locked, and it cannot quietly get easier on Wednesday.',
    clip: { src: '/videos/02-plan-lock.mp4', poster: '/videos/02-plan-lock.jpg', label: 'The weekly plan appears, is tweaked in one line, and is locked' },
    points: [
      ['A 7-day plan from a chat', 'No templates. Your goal, your hours, your starting point.'],
      ['Change it before you commit', 'One line to your partner reshapes the week.'],
      ['The weekly lock', 'Once you commit, the plan holds. Skipping shows; it does not reset the goal.'],
    ],
  },
  {
    act: 'Step 02',
    title: 'Do it, one day at a time',
    blurb: "Today's exact task lands in your inbox at your hour. One tap in the email marks it done; the streak only grows on days you actually did the thing. At night, sixty seconds on how it went.",
    clip: { src: '/videos/03-day-one.mp4', poster: '/videos/03-day-one.jpg', label: "Day one: today's task, done in a tap, then a sixty-second voice note" },
    points: [
      ['Daily task email', 'What to do today and how to start, in your timezone.'],
      ['Streak and check-in', 'A tap a day. The number means something because it is only real days.'],
      ['Evening voice note', 'Talk, do not type. Your partner keeps it for Sunday.'],
    ],
  },
  {
    act: 'Step 03',
    title: 'Sunday: the honest read',
    blurb: 'What you did against what you said. Wins, dips, the pattern, and your own words from the week read back to you. Compared with last week from week two; the next week is planned from it.',
    clip: { src: '/videos/05-report.mp4', poster: '/videos/05-report.jpg', label: 'The Sunday report: at a glance and how each evening felt' },
    points: [
      ['The Sunday report', 'Five sections, no spin. Days done, mood, the pattern, next week.'],
      ['Your words, read back', 'The evening notes become the review. Nothing invented.'],
      ['A partner that remembers', 'Every chat and every week carries forward. You never re-explain.'],
    ],
  },
];

const FEATURE_FAQS = [
  { q: 'Can I change my plan after it locks?', a: "You cannot quietly make a locked week easier, but you can talk to your partner to shape the next one. The lock protects your commitment; it does not trap you." },
  { q: 'How do the daily task emails work?', a: "Each day you get one email with that day's exact task and how to start, at the time and timezone you choose. One tap in the email marks it done. Change the time or pause any time." },
  { q: 'Do I have to talk to it?', a: 'No. Type or send a voice note. Your partner reads either.' },
  { q: 'What happens if I miss a day?', a: 'Your streak starts with one shield, so a single slip is covered quietly. After that a missed day shows as missed and the streak reflects it. The Sunday report says so plainly, and the next week is planned around what actually happened.' },
  { q: 'Is my voice and emotion data private?', a: 'Yes. Notes and emotion logs are used only to write your report and shape your plan. Sensitive fields are redacted from our logs by default.' },
  { q: 'Does it sync with my calendar?', a: "Yes. Connect Google Calendar and each day's task appears there with a reminder, so the plan lives where you already look." },
];

export default function FeaturesPage() {
  const { isMobile } = useWindowSize();
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const jsonLd = [
    {
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: SITE_URL + '/' },
        { '@type': 'ListItem', position: 2, name: 'Features', item: SITE_URL + '/features' },
      ],
    },
    {
      '@context': 'https://schema.org',
      '@type': 'FAQPage',
      mainEntity: FEATURE_FAQS.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })),
    },
  ];

  return (
    <PageShell
      seo={{
        title: 'Features: a locked 7-day plan, one task a day, an honest Sunday | Feelivate',
        description: 'Plan it with your AI accountability partner, lock the week, get one task a day by email, and read an honest report every Sunday.',
        path: '/features',
        jsonLd,
      }}
    >
      <PageHero
        kicker="Features"
        title="Plan it. Lock it. Do it. Read it back."
        subtitle="Three steps, shown on the real product. The weekly lock is the part a habit app does not have."
        isMobile={isMobile}
      />

      {GROUPS.map((group, gi) => (
        <section key={group.title} style={{ padding: isMobile ? '44px 20px' : '72px 48px', borderBottom: '1px solid var(--border-subtle)' }}>
          <div style={{ maxWidth: '1040px', margin: '0 auto', display: 'grid', gridTemplateColumns: isMobile ? '1fr' : gi % 2 ? '320px 1fr' : '1fr 320px', gap: isMobile ? '26px' : '56px', alignItems: 'center' }}>
            <div style={{ order: isMobile ? 0 : gi % 2 ? 1 : 0 }}>
              <span style={{ fontSize: '11px', fontWeight: 700, letterSpacing: '0.15em', textTransform: 'uppercase', color: 'var(--accent-warm-text)', fontFamily: satoshi }}>{group.act}</span>
              <h2 style={{ fontSize: isMobile ? '28px' : '38px', fontWeight: 700, letterSpacing: '-0.01em', lineHeight: 1.08, fontFamily: clash, margin: '12px 0 12px' }}>{group.title}</h2>
              <p style={{ fontSize: '15px', color: 'var(--text-secondary)', lineHeight: 1.65, fontFamily: satoshi, fontWeight: 500, marginBottom: '22px' }}>{group.blurb}</p>
              <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {group.points.map(([t, d]) => (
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
            <div style={{ maxWidth: isMobile ? '300px' : '320px', margin: '0 auto', width: '100%' }}>
              <Clip src={group.clip.src} poster={group.clip.poster} label={group.clip.label} />
            </div>
          </div>
        </section>
      ))}

      {/* FAQ */}
      <section style={{ padding: isMobile ? '48px 20px' : '72px 48px', borderBottom: '1px solid var(--border-subtle)' }}>
        <div style={{ maxWidth: '760px', margin: '0 auto' }}>
          <h2 style={{ fontSize: isMobile ? '26px' : '34px', fontWeight: 700, letterSpacing: '-0.01em', fontFamily: clash, textAlign: 'center', marginBottom: '28px' }}>Six questions</h2>
          <div style={{ border: '1px solid var(--border-medium)', borderRadius: '2px', overflow: 'hidden' }}>
            {FEATURE_FAQS.map((f, i) => (
              <div key={f.q} style={{ borderTop: i === 0 ? 'none' : '1px solid var(--border-subtle)' }}>
                <button onClick={() => setOpenFaq(openFaq === i ? null : i)} aria-expanded={openFaq === i} style={{ width: '100%', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '16px', padding: '18px 20px', minHeight: '56px', background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', color: 'var(--text-primary)' }}>
                  <span style={{ fontSize: '15px', fontWeight: 700, fontFamily: clash, letterSpacing: '-0.01em' }}>{f.q}</span>
                  <ChevronDown size={18} style={{ flexShrink: 0, transform: openFaq === i ? 'rotate(180deg)' : 'none', transition: 'transform 200ms ease', color: 'var(--text-secondary)' }} />
                </button>
                {openFaq === i && <p style={{ padding: '0 20px 18px', fontSize: '14px', color: 'var(--text-secondary)', lineHeight: 1.65, fontFamily: satoshi, fontWeight: 500 }}>{f.a}</p>}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section style={{ padding: isMobile ? '56px 20px 72px' : '80px 48px 100px', textAlign: 'center' }}>
        <h2 style={{ fontSize: isMobile ? '28px' : '40px', fontWeight: 700, letterSpacing: '-0.01em', fontFamily: clash, marginBottom: '12px', lineHeight: 1.06 }}>See it work on your goal</h2>
        <p style={{ fontSize: '15px', color: 'var(--text-secondary)', fontFamily: satoshi, fontWeight: 500, marginBottom: '28px' }}>Free in early access. Your first plan is one chat away.</p>
        <PrimaryCta to="/login?mode=signup">Build my first week free</PrimaryCta>
      </section>
    </PageShell>
  );
}
