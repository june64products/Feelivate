import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { ArrowRight, Check, Loader2, Lock, RotateCcw } from 'lucide-react';
import { guestStart, guestChat, guestSessionDetail, GuestLimitError, type ChatResponse, type SetupQuestion } from '../../api';
import { readGuest, writeGuest, clearGuest, type GuestState } from '../../lib/guest';
import { track } from '../../lib/track';
import { useWindowSize } from '../../hooks/useWindowSize';
import { SIGNUP_PATH } from './BrandNav';

/*
 * The hero's goal box, and everything that happens after it — before sign-up.
 *
 * The visitor types a goal, the real mentor asks its four questions, the
 * visitor answers in one form, and a real draft plan comes back. Theme and the
 * first two days are readable; the rest is blurred behind one button that
 * leads to sign-up. The whole thread moves into the account on sign-up
 * (lib/guest.ts), so nothing typed here is typed twice.
 */

const clash = "'Clash Display', 'Inter', system-ui, sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

/** Where a sign-up from this box lands: the sign-up form, with the plan waiting. */
export const GUEST_SIGNUP_PATH = `${SIGNUP_PATH}&from=guest`;

// Suggestions by audience. The ad's utm_content picks the set; everyone else
// gets the mix. They are placeholders and chips only — never sent on their own.
const AUDIENCE: Record<string, { placeholder: string; chips: string[] }> = {
    default: {
        placeholder: 'e.g. Run 5K without stopping by the end of January',
        chips: ['Run 5K without stopping', 'Study 2 focused hours a day', 'Learn one song on guitar this month', 'Ship my side project', 'In bed by 11, every night'],
    },
    students: { placeholder: 'e.g. Finish the full syllabus before finals, 3 hours a day', chips: ['3 focused study hours a day', 'Finish the syllabus before finals', 'Stop cramming the night before', 'Solve 20 problems daily'] },
    exam: { placeholder: 'e.g. Clear the prelims — 4 hours of revision every day', chips: ['4 hours of revision daily', 'One mock test every Sunday', 'Finish current affairs daily', 'Revise instead of starting new books'] },
    pro: { placeholder: 'e.g. Learn SQL after work, 45 minutes a night', chips: ['45 minutes of learning after work', 'Finish the certification this month', 'Gym before office, 4 days a week', 'Stop working past 8pm'] },
    fitness: { placeholder: 'e.g. Run 5K without stopping by the end of January', chips: ['Run 5K without stopping', 'Gym 4 days a week, no skipping', 'Lose 3 kg in a month, properly', '10,000 steps every day'] },
    skills: { placeholder: 'e.g. Play one full song on guitar in 30 days', chips: ['One full song on guitar in a month', 'Speak basic Spanish in 8 weeks', 'Finish the Python course', 'Draw 20 minutes a day'] },
    founders: { placeholder: 'e.g. Ship the MVP and talk to 10 users this month', chips: ['Talk to 10 users this month', 'Ship the MVP in 3 weeks', 'Post every day for 30 days', 'Two deep-work blocks a day'] },
    habits: { placeholder: 'e.g. Wake at 6 and read 20 pages every morning', chips: ['Wake at 6, every day', 'Read 20 pages a morning', 'No phone for the first hour', 'Meditate 10 minutes daily'] },
};

type Stage = 'idle' | 'thinking' | 'questions' | 'chat' | 'plan' | 'limit';

interface Msg {
    role: 'user' | 'assistant';
    content: string;
}

interface PlanDay { day: string; action: string }
interface Plan { week_number?: number; theme: string; win_condition?: string; days: PlanDay[] }

/** The thread is read, not rendered as markdown: strip the few marks the model uses. */
const plain = (s: string) => (s || '').replace(/\*\*(.+?)\*\*/g, '$1').replace(/^#+\s*/gm, '').trim();

/** How many free-form turns a guest gets before the answer is "sign up". */
const MAX_GUEST_TURNS = 6;

export default function GuestStart() {
    const { isMobile } = useWindowSize();
    const navigate = useNavigate();
    const { search } = useLocation();

    const audience = (() => {
        const utm = new URLSearchParams(search).get('utm_content') || '';
        const key = Object.keys(AUDIENCE).find((k) => k !== 'default' && utm.toLowerCase().includes(k));
        return AUDIENCE[key || 'default'];
    })();

    const [goal, setGoal] = useState('');
    const [stage, setStage] = useState<Stage>('idle');
    const [messages, setMessages] = useState<Msg[]>([]);
    const [questions, setQuestions] = useState<SetupQuestion[]>([]);
    const [answers, setAnswers] = useState<string[]>([]);
    const [reply, setReply] = useState('');
    const [plan, setPlan] = useState<Plan | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [turns, setTurns] = useState(0);
    const guestRef = useRef<GuestState | null>(null);
    const endRef = useRef<HTMLDivElement>(null);
    const restored = useRef(false);

    // Back from the sign-up page, or a reload: pick the thread up where it was.
    useEffect(() => {
        if (restored.current) return;
        restored.current = true;
        const g = readGuest();
        if (!g || !g.sessionId) return;
        guestRef.current = g;
        guestSessionDetail(g.token, g.sessionId)
            .then((d) => {
                const msgs: Msg[] = (d.messages || [])
                    .filter((m) => m.role === 'user' || m.role === 'assistant')
                    .map((m) => ({ role: m.role as Msg['role'], content: m.content }));
                if (!msgs.length) return;
                setGoal(g.goal || '');
                setMessages(msgs);
                setTurns(msgs.filter((m) => m.role === 'user').length);
                if (d.phase === 'planning' && d.plan) {
                    setPlan(d.plan);
                    setStage('plan');
                } else if (d.phase === 'active' || d.phase === 'completed') {
                    // Locked from inside an account; nothing left to preview here.
                    clearGuest();
                    guestRef.current = null;
                } else {
                    setStage('chat');
                }
            })
            .catch(() => {
                clearGuest();
                guestRef.current = null;
            });
    }, []);

    useEffect(() => {
        if (stage !== 'idle') endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, [messages.length, stage, busy]);

    const applyResponse = (res: ChatResponse) => {
        const g = guestRef.current;
        if (g && !g.sessionId && res.session_id) {
            g.sessionId = res.session_id;
            writeGuest(g);
        }
        const text = res.blocked
            ? `${res.blocked.headline}\n\n${res.blocked.body}`
            : res.safety
                ? `${plain(res.reply)}\n\n${res.safety.headline}\n${res.safety.body}\n${res.safety.resources.map((r) => `• ${r.name}: ${r.contact}`).join('\n')}`
                : plain(res.reply);
        if (text) setMessages((prev) => [...prev, { role: 'assistant', content: text }]);

        if (res.plan && res.plan.days?.length) {
            setPlan(res.plan);
            setStage('plan');
            if (g) { g.planTheme = res.plan.theme || null; writeGuest(g); }
            track('guest_plan', { week: res.plan.week_number ?? 1 });
        } else if (res.questions && res.questions.length > 0) {
            setQuestions(res.questions);
            setAnswers(res.questions.map(() => ''));
            setStage('questions');
        } else {
            setStage('chat');
        }
    };

    const send = async (text: string) => {
        const g = guestRef.current;
        if (!g) return;
        setError('');
        setBusy(true);
        setMessages((prev) => [...prev, { role: 'user', content: text }]);
        setTurns((n) => n + 1);
        try {
            const res = await guestChat(g.token, g.userId, text, g.sessionId);
            applyResponse(res);
        } catch (e) {
            setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.');
            setMessages((prev) => prev.slice(0, -1));
            setTurns((n) => Math.max(0, n - 1));
        } finally {
            setBusy(false);
        }
    };

    const startGoal = async () => {
        const text = goal.trim();
        if (!text || busy) return;
        track('start_free', { where: 'hero_goal' });
        track('guest_start');
        setError('');
        setBusy(true);
        setStage('thinking');
        setMessages([{ role: 'user', content: text }]);
        setTurns(1);
        try {
            const started = await guestStart();
            const g: GuestState = { token: started.access_token, userId: started.user_id, sessionId: null, goal: text, planTheme: null, createdAt: Date.now() };
            guestRef.current = g;
            writeGuest(g);
            const res = await guestChat(g.token, g.userId, text, null);
            applyResponse(res);
        } catch (e) {
            if (e instanceof GuestLimitError) {
                setError(e.message);
                setStage('limit');
            } else {
                setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.');
                setStage('idle');
                setMessages([]);
            }
        } finally {
            setBusy(false);
        }
    };

    const essential = Math.min(3, questions.length);
    const canBuild = answers.slice(0, essential).every((a) => a.trim());

    const submitAnswers = () => {
        if (!canBuild || busy) return;
        const lines = questions
            .map((q, i) => ({ q, a: answers[i].trim() }))
            .filter(({ a }) => a)
            .map(({ q, a }) => `${q.label}\n→ ${a}`);
        setStage('thinking');
        send(`Setup answers:\n\n${lines.join('\n\n')}\n\nI start today.\n\nThat's everything — build my plan.`);
    };

    const sendReply = () => {
        const text = reply.trim();
        if (!text || busy) return;
        setReply('');
        setStage('thinking');
        send(text);
    };

    const startOver = () => {
        clearGuest();
        guestRef.current = null;
        setGoal('');
        setStage('idle');
        setMessages([]);
        setQuestions([]);
        setAnswers([]);
        setPlan(null);
        setError('');
        setTurns(0);
    };

    const goSignUp = (where: string) => {
        track('start_free', { where });
        navigate(GUEST_SIGNUP_PATH);
    };

    // ── styles ──
    const card: React.CSSProperties = {
        background: 'var(--card-bg)', border: '1px solid var(--border-medium)', borderRadius: '18px',
        boxShadow: 'var(--shadow-md)', overflow: 'hidden', fontFamily: satoshi, width: '100%', maxWidth: '560px', minWidth: 0,
        boxSizing: 'border-box',
    };
    const primaryBtn: React.CSSProperties = {
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
        background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)', border: 'none',
        padding: '14px 22px', borderRadius: '4px', fontSize: '14px', fontWeight: 700, fontFamily: satoshi,
        letterSpacing: '0.02em', textTransform: 'uppercase', cursor: 'pointer', minHeight: '48px', width: '100%',
    };
    const textarea: React.CSSProperties = {
        width: '100%', boxSizing: 'border-box', resize: 'none', border: '1px solid var(--border-medium)',
        borderRadius: '12px', background: 'var(--input-bg)', color: 'var(--text-primary)', padding: '12px 14px',
        // 16px so iPhones do not zoom the page when the box gets focus.
        fontSize: '16px', lineHeight: 1.5, fontFamily: satoshi, outline: 'none',
    };
    const fine: React.CSSProperties = { fontSize: '12px', color: 'var(--text-muted)', lineHeight: 1.55, fontFamily: satoshi, margin: 0 };

    const Bubble = ({ m }: { m: Msg }) => {
        const user = m.role === 'user';
        // The answers were typed into the form a moment ago; echoing the whole
        // composed message back would bury the plan. One line stands for it.
        const isAnswers = user && m.content.startsWith('Setup answers:');
        const answerCount = isAnswers ? (m.content.match(/^→ /gm) || []).length : 0;
        return (
            <div style={{ display: 'flex', justifyContent: user ? 'flex-end' : 'flex-start' }}>
                <div style={{
                    maxWidth: '88%', padding: isAnswers ? '8px 14px' : '10px 14px', fontSize: isAnswers ? '13px' : '14px', lineHeight: 1.6, whiteSpace: 'pre-wrap', wordBreak: 'break-word',
                    borderRadius: user ? '16px 16px 4px 16px' : '16px 16px 16px 4px',
                    background: user ? 'var(--btn-primary-bg)' : 'var(--bg-surface)',
                    color: user ? 'var(--btn-primary-text)' : 'var(--text-primary)',
                    border: user ? 'none' : '1px solid var(--border-subtle)',
                    display: 'flex', alignItems: 'center', gap: '8px',
                }}>
                    {isAnswers ? <><Check size={13} /> {answerCount || questions.length || 4} answers sent — build my week</> : m.content}
                </div>
            </div>
        );
    };

    // ── idle: the goal box ──
    if (stage === 'idle') {
        return (
            <div style={card} data-guest-start="idle">
                <div style={{ padding: isMobile ? '18px 16px 16px' : '22px 22px 20px' }}>
                    <label htmlFor="guest-goal" style={{ display: 'block', fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '8px', fontFamily: satoshi }}>
                        What do you want to change?
                    </label>
                    <textarea
                        id="guest-goal"
                        value={goal}
                        onChange={(e) => setGoal(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); startGoal(); } }}
                        placeholder={audience.placeholder}
                        rows={isMobile ? 3 : 2}
                        maxLength={600}
                        style={textarea}
                        onFocus={(e) => { e.currentTarget.style.borderColor = 'var(--accent-primary)'; }}
                        onBlur={(e) => { e.currentTarget.style.borderColor = 'var(--border-medium)'; }}
                    />
                    <div style={{ display: 'flex', gap: '8px', overflowX: 'auto', margin: '10px -2px 14px', padding: '2px', scrollbarWidth: 'none' }}>
                        {audience.chips.map((c) => (
                            <button
                                key={c}
                                type="button"
                                onClick={() => setGoal(c)}
                                style={{
                                    flexShrink: 0, border: '1px solid var(--border-medium)', background: 'transparent', color: 'var(--text-secondary)',
                                    borderRadius: '100px', padding: '7px 12px', fontSize: '12.5px', fontWeight: 600, fontFamily: satoshi, cursor: 'pointer', whiteSpace: 'nowrap',
                                }}
                            >
                                {c}
                            </button>
                        ))}
                    </div>
                    {error && <p style={{ ...fine, color: '#dc2626', marginBottom: '10px' }}>{error}</p>}
                    <button type="button" onClick={startGoal} disabled={!goal.trim() || busy} style={{ ...primaryBtn, opacity: goal.trim() ? 1 : 0.55, cursor: goal.trim() ? 'pointer' : 'not-allowed' }}>
                        Build my week free <ArrowRight size={15} />
                    </button>
                    <p style={{ ...fine, marginTop: '10px' }}>
                        No account needed to see your plan. Your answers are used only to build it. By continuing you agree to the{' '}
                        <Link to="/terms" style={{ color: 'inherit' }}>Terms</Link> and <Link to="/privacy" style={{ color: 'inherit' }}>Privacy Policy</Link>.
                    </p>
                </div>
            </div>
        );
    }

    // ── limit: the daily quota (only when the server has it switched on) ──
    if (stage === 'limit') {
        return (
            <div style={card} data-guest-start="limit">
                <div style={{ padding: isMobile ? '18px 16px' : '22px' }}>
                    <p style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-primary)', margin: '0 0 6px', fontFamily: clash }}>Today's free plans on this device are used up.</p>
                    <p style={{ ...fine, fontSize: '13.5px', color: 'var(--text-secondary)', marginBottom: '14px' }}>{error}</p>
                    <button type="button" onClick={() => { track('start_free', { where: 'guest_limit' }); navigate(SIGNUP_PATH); }} style={primaryBtn}>
                        Create my free account <ArrowRight size={15} />
                    </button>
                </div>
            </div>
        );
    }

    // ── the thread: thinking / questions / chat / plan ──
    const visibleDays = 2;
    return (
        <div style={card} data-guest-start={stage}>
            {/* Header */}
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 16px', borderBottom: '1px solid var(--border-subtle)', background: 'var(--bg-surface)' }}>
                <div style={{ width: '28px', height: '28px', borderRadius: '8px', background: 'var(--btn-primary-bg)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                    <img src="/logo_2_backup.png" alt="" style={{ width: '16px', height: '16px', objectFit: 'contain', filter: 'var(--logo-filter)' }} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', fontFamily: satoshi }}>Your accountability partner</div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', fontFamily: satoshi, display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#2fa36b', display: 'inline-block' }} />
                        {busy ? 'thinking…' : 'the real thing, no account yet'}
                    </div>
                </div>
                <button type="button" onClick={startOver} title="Start over with a different goal" aria-label="Start over" style={{ border: 'none', background: 'transparent', color: 'var(--text-muted)', cursor: 'pointer', padding: '6px', display: 'flex' }}>
                    <RotateCcw size={14} />
                </button>
            </div>

            {/* No inner scroll pane: the page scrolls as one document, so the
                phone keyboard cannot leave the thread half-scrolled inside a box. */}
            <div style={{ padding: isMobile ? '14px 14px 16px' : '18px 18px 20px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {messages.map((m, i) => <Bubble key={i} m={m} />)}

                {busy && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--text-muted)', fontSize: '13px', fontFamily: satoshi }}>
                        <Loader2 size={14} style={{ animation: 'fv-guest-spin 1s linear infinite' }} />
                        {stage === 'thinking' && messages.length <= 1 ? 'Reading your goal…' : questions.length && stage === 'thinking' ? 'Building your week…' : 'Thinking…'}
                    </div>
                )}

                {/* The setup questions, as one form, inside the thread */}
                {stage === 'questions' && !busy && (
                    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} style={{ border: '1px solid var(--border-subtle)', borderRadius: '14px', padding: '14px', background: 'var(--bg-surface)' }}>
                        <p style={{ fontSize: '12px', fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--text-muted)', margin: '0 0 10px', fontFamily: satoshi }}>
                            {questions.length} quick questions
                        </p>
                        {questions.map((q, i) => (
                            <div key={q.id ?? i} style={{ marginBottom: '12px' }}>
                                <label style={{ display: 'block', fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '6px', lineHeight: 1.45, fontFamily: satoshi }}>{q.label}</label>
                                <textarea
                                    value={answers[i]}
                                    onChange={(e) => { const next = [...answers]; next[i] = e.target.value; setAnswers(next); }}
                                    placeholder={q.placeholder || (i >= essential ? 'Optional, but it makes the plan better' : '')}
                                    rows={2}
                                    maxLength={500}
                                    style={{ ...textarea, fontSize: isMobile ? '16px' : '14px', padding: '10px 12px' }}
                                    onFocus={(e) => { e.currentTarget.style.borderColor = 'var(--accent-primary)'; }}
                                    onBlur={(e) => { e.currentTarget.style.borderColor = 'var(--border-medium)'; }}
                                />
                            </div>
                        ))}
                        <button type="button" onClick={submitAnswers} disabled={!canBuild} style={{ ...primaryBtn, opacity: canBuild ? 1 : 0.55, cursor: canBuild ? 'pointer' : 'not-allowed' }}>
                            Build my week <ArrowRight size={15} />
                        </button>
                        {!canBuild && <p style={{ ...fine, textAlign: 'center', marginTop: '8px' }}>Answer the first {essential} so the plan fits you — no guessing.</p>}
                    </motion.div>
                )}

                {/* The draft: theme and two days in the clear, the rest behind sign-up */}
                {stage === 'plan' && plan && (
                    <motion.div data-guest-plan initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45 }} style={{ border: '1px solid var(--border-medium)', borderRadius: '14px', overflow: 'hidden', background: 'var(--bg-surface)', position: 'relative' }}>
                        <div style={{ padding: '14px 16px 12px', borderBottom: '1px solid var(--border-subtle)' }}>
                            <div style={{ fontSize: '10px', fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--text-muted)', fontFamily: satoshi, marginBottom: '4px' }}>Week {plan.week_number ?? 1} · your draft</div>
                            <div style={{ fontSize: '20px', fontWeight: 700, color: 'var(--text-primary)', fontFamily: clash, letterSpacing: '-0.02em', lineHeight: 1.15 }}>{plan.theme}</div>
                            {plan.win_condition?.trim() && (
                                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', fontStyle: 'italic', fontFamily: "'Georgia', 'Times New Roman', serif", marginTop: '4px' }}>Win: {plan.win_condition}</div>
                            )}
                        </div>
                        <div>
                            {plan.days.map((d, i) => {
                                const hidden = i >= visibleDays;
                                return (
                                    <div
                                        key={i}
                                        aria-hidden={hidden || undefined}
                                        style={{
                                            display: 'flex', gap: '12px', padding: '11px 16px', borderBottom: i < plan.days.length - 1 ? '1px solid var(--border-subtle)' : 'none',
                                            filter: hidden ? 'blur(6px)' : 'none', opacity: hidden ? 0.7 : 1, userSelect: hidden ? 'none' : 'auto', pointerEvents: hidden ? 'none' : 'auto',
                                        }}
                                    >
                                        <div style={{ minWidth: '92px', fontSize: '11.5px', fontWeight: 700, color: 'var(--text-primary)', fontFamily: clash, letterSpacing: '0.04em', textTransform: 'uppercase', paddingTop: '2px' }}>{d.day}</div>
                                        <div style={{ flex: 1, fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55, fontFamily: satoshi }}>{hidden ? 'Hidden until you create your account — one task, timed for your day.' : d.action}</div>
                                    </div>
                                );
                            })}
                        </div>
                        {/* The way in, over the blurred days */}
                        <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, padding: '70px 16px 16px', background: 'linear-gradient(180deg, rgba(0,0,0,0) 0%, var(--bg-surface) 38%)' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                                <Lock size={14} style={{ color: 'var(--accent-warm)' }} />
                                <span style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-primary)', fontFamily: clash, letterSpacing: '-0.01em' }}>
                                    {Math.max(0, plan.days.length - visibleDays)} more days are ready.
                                </span>
                            </div>
                            <p style={{ ...fine, fontSize: '13px', color: 'var(--text-secondary)', marginBottom: '12px' }}>
                                Create a free account to see the whole week and lock it. This plan and this chat move with you.
                            </p>
                            <button type="button" onClick={() => goSignUp('guest_plan')} style={primaryBtn}>
                                Sign up free — see my week <ArrowRight size={15} />
                            </button>
                            <p style={{ ...fine, textAlign: 'center', marginTop: '8px' }}>Google or email · 20 seconds · no card</p>
                        </div>
                    </motion.div>
                )}

                {/* Free-form reply when the mentor talked instead of asking the form */}
                {stage === 'chat' && !busy && (
                    turns < MAX_GUEST_TURNS ? (
                        <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-end' }}>
                            <textarea
                                value={reply}
                                onChange={(e) => setReply(e.target.value)}
                                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendReply(); } }}
                                placeholder="Reply…"
                                rows={1}
                                maxLength={600}
                                style={{ ...textarea, flex: 1, fontSize: isMobile ? '16px' : '14px', padding: '11px 12px' }}
                            />
                            <button type="button" onClick={sendReply} disabled={!reply.trim()} aria-label="Send" style={{ ...primaryBtn, width: '46px', minHeight: '44px', padding: 0, opacity: reply.trim() ? 1 : 0.55 }}>
                                <ArrowRight size={16} />
                            </button>
                        </div>
                    ) : (
                        <div style={{ border: '1px solid var(--border-subtle)', borderRadius: '14px', padding: '14px', background: 'var(--bg-surface)' }}>
                            <p style={{ ...fine, fontSize: '13.5px', color: 'var(--text-secondary)', marginBottom: '10px' }}>This conversation continues inside your account — everything here comes with you.</p>
                            <button type="button" onClick={() => goSignUp('guest_chat')} style={primaryBtn}>Create my free account <ArrowRight size={15} /></button>
                        </div>
                    )
                )}

                <AnimatePresence>
                    {error && (
                        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} style={{ ...fine, color: '#dc2626' }}>
                            {error}{' '}
                            {stage === 'thinking' && <button type="button" onClick={startOver} style={{ border: 'none', background: 'none', color: 'inherit', textDecoration: 'underline', cursor: 'pointer', fontFamily: satoshi, padding: 0 }}>Start over</button>}
                        </motion.p>
                    )}
                </AnimatePresence>
                <div ref={endRef} />
            </div>
            <style>{`@keyframes fv-guest-spin { to { transform: rotate(360deg); } }`}</style>
        </div>
    );
}
