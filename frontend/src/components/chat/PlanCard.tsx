import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Check, Calendar, ChevronDown, ChevronUp, ArrowRight, AlertTriangle, CircleHelp } from 'lucide-react';
import { useWindowSize } from '../../hooks/useWindowSize';
import ConfirmDialog from '../workspace/ConfirmDialog';
import { requestHowTo } from '../mission/HowToModal';
import { isRestAction } from '../mission/missionTheme';
import { projectedWeekWindow, daysBetween, formatDay, localISODate, windowFrom } from '../../lib/weekWindow';
import { useExpandableDay, CLAMP_CHARS } from '../../lib/useExpandableDay';
import StartDatePicker from '../mission/StartDatePicker';

const clashDisplay = "'Clash Display', 'Inter', sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

/** A plan left unlocked longer than this is worth a second look before it starts. */
const STALE_AFTER_DAYS = 7;

interface PlanDay {
    day: string;
    action: string;
}

interface PlanData {
    week_number: number;
    week_label: string;
    theme: string;
    win_condition: string;
    days: PlanDay[];
    /** Stamped by the backend when the plan was built. Absent on older plans. */
    generated_date?: string;
    /** YYYY-MM-DD: the day this week begins — stamped on a draft once the user has chosen it. */
    start_date?: string;
}

interface PlanCardProps {
    plan: PlanData;
    /** `startDate` is the ISO day the user chose for the week to begin. */
    onApprove: (startDate: string) => void;
    onRequestChange: (feedback: string) => void;
    isApproved: boolean;
    /** First plan of the session — it may start short on purpose (see Week 0). */
    isFirstPlan?: boolean;
    /**
     * The plan was drafted on the home page before the account existed and has
     * just landed here (lib/guest.ts). The tutorial is skipped for it, so the
     * two buttons explain themselves once: a callout with an arrow, and a
     * pulse on the buttons, until one of them is pressed.
     */
    spotlight?: boolean;
    onSpotlightDismiss?: () => void;
}

export default function PlanCard({ plan, onApprove, onRequestChange, isApproved, isFirstPlan = false, spotlight = false, onSpotlightDismiss }: PlanCardProps) {
    const [isCollapsed, setIsCollapsed] = useState(false);
    const [approveAnimation, setApproveAnimation] = useState(false);
    const [showConfirm, setShowConfirm] = useState(false);
    const { isMobile } = useWindowSize();
    const { openDay, setOpenDay, openRef } = useExpandableDay();

    // Where this week lands if locked right now, and how long the plan has been
    // sitting unlocked. The week starts on the lock day, so a plan built weeks
    // ago is about to be stretched over a completely different set of dates.
    const today = localISODate();
    const defaultWindow = projectedWeekWindow(today, isFirstPlan);
    const planAge = plan.generated_date ? daysBetween(plan.generated_date, today) : 0;
    const isStale = planAge >= STALE_AFTER_DAYS;

    // When the week begins. A first week drafted after "when do you start?"
    // carries that day on the plan and keeps it; otherwise the lock day (or
    // the roll-forward Monday), which the user may push out to get ready first.
    const chosenStart: string | null =
        typeof plan.start_date === 'string' && plan.start_date >= today && !isApproved ? plan.start_date : null;
    // projectedWeekWindow already rolls a late-week lock to Monday for a later
    // week and deliberately keeps a first plan on its own day (short Week 0);
    // rolling again here undid that for first plans started on a weekend.
    const [startDate, setStartDate] = useState<string>(chosenStart ?? defaultWindow.start);
    const [tweakOpen, setTweakOpen] = useState(false);
    const [tweakText, setTweakText] = useState('');
    const window_ = windowFrom(startDate);
    const lead = daysBetween(today, startDate);

    const windowLine = lead > 0
        ? `This week starts ${formatDay(window_.start)} (${lead === 1 ? 'tomorrow' : `in ${lead} days`}) and runs to ${formatDay(window_.end)} — ${window_.dayCount} days. Nothing is due before then; the journal opens on ${formatDay(window_.start)}.`
        : `This week runs ${formatDay(window_.start)} → ${formatDay(window_.end)} — ${window_.dayCount} days. Days before today won't appear in your journal.`;

    const handleRebuild = () => {
        setShowConfirm(false);
        onRequestChange(
            `it was built ${planAge} days ago and is out of date — please rebuild Week ${plan.week_number} from scratch for ${window_.dayCount} days starting ${window_.start}, based on where I am now.`
        );
    };

    const handleApprove = () => {
        setApproveAnimation(true);
        setTimeout(() => {
            setIsCollapsed(true);
            onApprove(startDate);
        }, 600);
    };

    // Tweak sends what the user typed — never a canned line. The old button
    // fired "I want to change something in this plan" on its own, the mentor
    // asked "what?", and the person had to find the chat box; the most engaged
    // early user gave up right there.
    const sendTweak = () => {
        const text = tweakText.trim();
        if (!text) return;
        onRequestChange(text);
        setTweakText('');
        setTweakOpen(false);
    };

    // Collapsed pill at top — click to expand
    if (isCollapsed || isApproved) {
        return (
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                onClick={() => setIsCollapsed(!isCollapsed)}
                style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '10px',
                    padding: '10px 18px',
                    background: 'var(--btn-primary-bg)',
                    border: 'none',
                    borderRadius: '100px',
                    cursor: 'pointer',
                    transition: 'all 0.2s',
                    margin: '12px 0',
                }}
            >
                <div style={{
                    width: '22px', height: '22px', borderRadius: '50%',
                    background: 'rgba(255,255,255,0.1)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                    <Calendar size={11} style={{ color: 'var(--btn-primary-text)' }} />
                </div>
                <span style={{
                    flex: 1, fontSize: '12px', fontWeight: 700,
                    color: 'var(--btn-primary-text)',
                    fontFamily: satoshi,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                }}>
                    Week {plan.week_number} Active — {plan.week_label}
                </span>
                {isApproved && !isCollapsed ? (
                    <ChevronUp size={14} style={{ color: 'rgba(255,255,255,0.5)' }} />
                ) : (
                    <ChevronDown size={14} style={{ color: 'rgba(255,255,255,0.5)' }} />
                )}
            </motion.div>
        );
    }

    // Full plan card — Swiss Tabular Layout
    return (
        <>
        <motion.div
            className={approveAnimation ? 'plan-float-up' : 'plan-slide-in'}
            style={{
                background: 'var(--card-bg)',
                border: '1px solid var(--modal-border)',
                borderRadius: '16px',
                overflow: 'hidden',
                margin: '16px 0',
                boxShadow: 'var(--shadow-md)',
                position: 'relative',
            }}
        >
            {/* Header */}
            <div style={{
                padding: '20px 24px 16px',
                borderBottom: '1px solid var(--border-subtle)',
            }}>
                <div style={{
                    fontSize: '10px', fontWeight: 700, color: 'var(--text-muted)',
                    letterSpacing: '0.12em', textTransform: 'uppercase',
                    fontFamily: satoshi, marginBottom: '6px',
                }}>
                    Week {plan.week_number}
                </div>
                <div style={{
                    fontSize: '22px', fontWeight: 700, color: 'var(--text-primary)',
                    fontFamily: clashDisplay, letterSpacing: '-0.03em',
                    lineHeight: 1.1, marginBottom: '8px',
                }}>
                    {plan.theme}
                </div>
                {/* Older plans were stored without these, and a bare "Win:" with
                    nothing after it reads as a broken card. */}
                {plan.win_condition?.trim() && (
                    <div style={{
                        fontSize: '13px', color: 'var(--text-secondary)',
                        fontStyle: 'italic',
                        fontFamily: "'Georgia', 'Times New Roman', serif",
                        lineHeight: 1.4,
                    }}>
                        Win: {plan.win_condition}
                    </div>
                )}
            </div>

            {/* Days — tabular, and any long day opens out in place. Same
                behaviour as the week drawer, so a day reads the same whether
                you meet it in chat or reopen it from an old session. */}
            <div style={{ padding: '4px 0' }}>
                {plan.days.map((day, idx) => {
                    const action = String(day.action ?? '');
                    const isLong = action.length > CLAMP_CHARS;
                    const isOpen = openDay === idx;

                    return (
                        <motion.div
                            key={idx}
                            ref={isOpen ? openRef : undefined}
                            layout
                            transition={{ type: 'spring', stiffness: 380, damping: 32, mass: 0.7 }}
                            onClick={() => { if (isLong) setOpenDay(isOpen ? null : idx); }}
                            style={{
                                display: 'flex',
                                flexDirection: (isMobile || isOpen) ? 'column' : 'row',
                                gap: (isMobile || isOpen) ? '8px' : '0',
                                padding: isOpen ? '18px 22px' : isMobile ? '16px 20px' : '14px 24px',
                                borderBottom: idx < plan.days.length - 1
                                    ? '1px solid var(--border-subtle)'
                                    : 'none',
                                cursor: isLong ? 'pointer' : 'default',
                                position: 'relative',
                                zIndex: isOpen ? 2 : 1,
                                background: isOpen
                                    ? 'var(--bg-surface)'
                                    : idx % 2 === 1 ? 'var(--glass-surface)' : 'transparent',
                                boxShadow: isOpen ? 'var(--shadow-lg)' : 'none',
                                borderRadius: isOpen ? '12px' : 0,
                                margin: isOpen ? '6px' : 0,
                            }}
                        >
                            <motion.div layout="position" style={{
                                fontSize: '12px',
                                fontWeight: 700,
                                color: isOpen ? 'var(--accent-warm)' : 'var(--text-primary)',
                                fontFamily: clashDisplay,
                                letterSpacing: '0.04em',
                                textTransform: 'uppercase',
                                minWidth: (isMobile || isOpen) ? undefined : '110px',
                                flexShrink: 0,
                                paddingTop: '2px',
                            }}>
                                {day.day}
                            </motion.div>

                            <motion.div layout="position" style={{
                                flex: 1,
                                minWidth: 0,
                                fontSize: isOpen ? '14px' : '13px',
                                color: isOpen ? 'var(--text-primary)' : 'var(--text-secondary)',
                                lineHeight: isOpen ? 1.75 : 1.6,
                                fontFamily: satoshi,
                                fontWeight: 400,
                                wordBreak: 'break-word',
                                ...(isOpen || !isLong ? {} : {
                                    display: '-webkit-box',
                                    WebkitLineClamp: 2,
                                    WebkitBoxOrient: 'vertical' as const,
                                    overflow: 'hidden',
                                }),
                            }}>
                                {action}
                            </motion.div>

                            <motion.div layout="position" style={{
                                display: 'flex', flexDirection: (isMobile || isOpen) ? 'row' : 'column',
                                alignItems: (isMobile || isOpen) ? 'center' : 'flex-end', gap: (isMobile || isOpen) ? '14px' : '6px',
                                flexShrink: 0, alignSelf: 'flex-start',
                            }}>
                                {isLong && (
                                    <span style={{
                                        fontSize: '10px', fontWeight: 700, letterSpacing: '0.08em',
                                        textTransform: 'uppercase', fontFamily: satoshi,
                                        color: 'var(--accent-warm)', whiteSpace: 'nowrap',
                                    }}>
                                        {isOpen ? 'Show less' : 'See more'}
                                    </span>
                                )}
                                {/* A guide for this day. Stops the row from toggling open underneath. */}
                                {!isRestAction(action) && action.length >= 8 && (
                                    <button
                                        type="button"
                                        onClick={(e) => { e.stopPropagation(); requestHowTo({ day: String(day.day ?? ''), action }); }}
                                        style={{
                                            display: 'inline-flex', alignItems: 'center', gap: '5px',
                                            fontSize: '10px', fontWeight: 700, letterSpacing: '0.06em',
                                            textTransform: 'uppercase', fontFamily: satoshi,
                                            color: 'var(--text-secondary)', background: 'transparent',
                                            border: '1px solid var(--border-subtle)', borderRadius: '100px',
                                            padding: '5px 9px', cursor: 'pointer', whiteSpace: 'nowrap',
                                        }}
                                    >
                                        <CircleHelp size={11} />
                                        How do I do this?
                                    </button>
                                )}
                            </motion.div>
                        </motion.div>
                    );
                })}
            </div>

            {/* When the week begins — the one choice that keeps people from
                never locking at all because "from today" felt too soon. Already
                answered with the setup questions? Then it's one line, not the
                whole picker again. */}
            {chosenStart ? (
                <div style={{ padding: '14px 24px 4px', borderTop: '1px solid var(--border-subtle)' }}>
                    <span style={{ fontSize: '12.5px', color: 'var(--text-secondary)', fontFamily: satoshi }}>
                        <strong style={{ color: 'var(--text-primary)' }}>{lead > 0 ? `Starts ${formatDay(window_.start)}` : 'Starts today'}</strong>
                        {' '}and runs to {formatDay(window_.end)} — {window_.dayCount} day{window_.dayCount === 1 ? '' : 's'}, a task on each.
                    </span>
                </div>
            ) : (
                <StartDatePicker isFirstPlan={isFirstPlan} value={startDate} onChange={setStartDate} />
            )}

            {/* What the two buttons do — shown once, for a plan that arrived
                from the home page without the tutorial. */}
            {spotlight && (
                <motion.div
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.5, duration: 0.4 }}
                    style={{ padding: '14px 24px 0', borderTop: '1px solid var(--border-subtle)' }}
                >
                    <div style={{
                        position: 'relative', borderRadius: '12px', padding: '12px 14px',
                        background: 'rgba(217,119,87,0.10)', border: '1px solid rgba(217,119,87,0.35)',
                        fontFamily: satoshi, fontSize: '13px', lineHeight: 1.55, color: 'var(--text-primary)',
                    }}>
                        <div style={{ fontSize: '10px', fontWeight: 800, letterSpacing: '0.12em', textTransform: 'uppercase', color: 'var(--accent-warm)', marginBottom: '6px' }}>
                            Your week, from the chat you just had
                        </div>
                        <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                            <ArrowRight size={13} style={{ marginTop: '3px', flexShrink: 0, color: 'var(--accent-warm)' }} />
                            <span><strong>Let's go</strong> locks the week: one task a day, no changes until Sunday.</span>
                        </div>
                        <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start', marginTop: '4px' }}>
                            <ArrowRight size={13} style={{ marginTop: '3px', flexShrink: 0, color: 'var(--accent-warm)' }} />
                            <span><strong>Tweak</strong> changes anything first — say it in one line.</span>
                        </div>
                        {/* The arrow down to the buttons */}
                        <div aria-hidden className="fv-spot-tip" style={{
                            position: 'absolute', left: '28px', bottom: '-9px', width: '16px', height: '16px',
                            borderRight: '1px solid rgba(217,119,87,0.35)', borderBottom: '1px solid rgba(217,119,87,0.35)',
                            transform: 'rotate(45deg)',
                        }} />
                    </div>
                    <style>{`
                        @keyframes fv-spot { 0% { box-shadow: 0 0 0 0 rgba(217,119,87,0.55); } 70% { box-shadow: 0 0 0 10px rgba(217,119,87,0); } 100% { box-shadow: 0 0 0 0 rgba(217,119,87,0); } }
                        .fv-spot { animation: fv-spot 1.6s ease-out infinite; }
                        /* The callout is a 10% accent wash over the card; the pointer is that wash, flattened, per theme. */
                        .fv-spot-tip { background: #fae8e0; }
                        [data-theme="dark"] .fv-spot-tip { background: #312622; }
                        @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .fv-spot-tip { background: #312622; } }
                    `}</style>
                </motion.div>
            )}

            {/* Actions — Swiss pill buttons */}
            <div data-tour="plan-actions" style={{
                padding: spotlight ? '18px 24px 20px' : '12px 24px 20px',
                borderTop: spotlight ? 'none' : '1px solid var(--border-subtle)',
                display: 'flex',
                flexDirection: isMobile ? 'column' : 'row',
                gap: '10px',
            }}>
                <button
                    data-tour="lets-go"
                    className={spotlight ? 'fv-spot' : undefined}
                    onClick={() => { onSpotlightDismiss?.(); setShowConfirm(true); }}
                    style={{
                        flex: 1,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: '8px',
                        padding: '12px 20px',
                        borderRadius: '100px',
                        border: 'none',
                        background: 'var(--btn-primary-bg)',
                        color: 'var(--btn-primary-text)',
                        fontSize: '12px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        transition: 'opacity 0.15s',
                        fontFamily: satoshi,
                        letterSpacing: '0.06em',
                        textTransform: 'uppercase',
                    }}
                    onMouseEnter={e => { e.currentTarget.style.opacity = '0.85'; }}
                    onMouseLeave={e => { e.currentTarget.style.opacity = '1'; }}
                >
                    <ArrowRight size={14} />
                    {lead > 0 ? `Lock it — start ${formatDay(startDate).split(',')[0]}` : "Let's go"}
                </button>
                <button
                    data-tour="tweak"
                    className={spotlight ? 'fv-spot' : undefined}
                    onClick={() => { onSpotlightDismiss?.(); setTweakOpen(o => !o); }}
                    style={{
                        padding: '12px 20px',
                        borderRadius: '100px',
                        border: '1px solid var(--accent-primary)',
                        background: tweakOpen ? 'var(--btn-primary-bg)' : 'transparent',
                        color: tweakOpen ? 'var(--btn-primary-text)' : 'var(--text-primary)',
                        fontSize: '12px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        transition: 'all 0.15s',
                        fontFamily: satoshi,
                        letterSpacing: '0.06em',
                        textTransform: 'uppercase',
                    }}
                    onMouseEnter={e => { e.currentTarget.style.background = 'var(--btn-primary-bg)'; e.currentTarget.style.color = 'var(--btn-primary-text)'; }}
                    onMouseLeave={e => { e.currentTarget.style.background = 'transparent'; e.currentTarget.style.color = 'var(--text-primary)'; }}
                >
                    Tweak
                </button>
            </div>

            {/* Tweak composer — say what should change, then send */}
            {tweakOpen && (
                <div style={{ padding: '0 24px 20px' }}>
                    <p style={{ margin: '0 0 8px', fontSize: '12.5px', fontWeight: 600, color: 'var(--text-secondary)', fontFamily: satoshi }}>
                        What should change? One line is enough.
                    </p>
                    <textarea
                        autoFocus
                        value={tweakText}
                        onChange={e => setTweakText(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendTweak(); } }}
                        placeholder="e.g. make Wednesday lighter, or move everything to evenings"
                        rows={2}
                        style={{
                            width: '100%', boxSizing: 'border-box', resize: 'vertical',
                            padding: '12px 14px', borderRadius: '12px',
                            border: '1px solid var(--border-medium)', background: 'var(--bg-input, var(--bg-surface))',
                            color: 'var(--text-primary)', fontSize: '14px', lineHeight: 1.5, fontFamily: satoshi, outline: 'none',
                        }}
                    />
                    <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end', marginTop: '10px' }}>
                        <button
                            onClick={() => { setTweakOpen(false); setTweakText(''); }}
                            style={{ padding: '10px 16px', borderRadius: '100px', border: '1px solid var(--border-medium)', background: 'transparent', color: 'var(--text-secondary)', fontSize: '12px', fontWeight: 700, cursor: 'pointer', fontFamily: satoshi, letterSpacing: '0.04em', textTransform: 'uppercase' }}
                        >
                            Cancel
                        </button>
                        <button
                            onClick={sendTweak}
                            disabled={!tweakText.trim()}
                            style={{ padding: '10px 18px', borderRadius: '100px', border: 'none', background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)', fontSize: '12px', fontWeight: 700, cursor: tweakText.trim() ? 'pointer' : 'not-allowed', opacity: tweakText.trim() ? 1 : 0.5, fontFamily: satoshi, letterSpacing: '0.04em', textTransform: 'uppercase' }}
                        >
                            Send to mentor
                        </button>
                    </div>
                </div>
            )}

            {/* Approve animation overlay */}
            <AnimatePresence>
                {approveAnimation && (
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        style={{
                            position: 'absolute',
                            inset: 0,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            background: 'var(--glass-hover)',
                            borderRadius: '16px',
                            backdropFilter: 'blur(4px)',
                        }}
                    >
                        <motion.div
                            initial={{ scale: 0 }}
                            animate={{ scale: [0, 1.3, 1] }}
                            transition={{ duration: 0.5, ease: 'easeOut' }}
                        >
                            <Check size={48} style={{ color: 'var(--text-primary)' }} />
                        </motion.div>
                    </motion.div>
                )}
            </AnimatePresence>
        </motion.div>

        {showConfirm && !isStale && (
            <ConfirmDialog
                title="Commit to this week?"
                message={`Once you commit, this week's plan is set until the week wraps — no mid-week renegotiation, that's what makes it work. Next week always adapts to how this one goes. ${windowLine}`}
                confirmLabel="I'm committing to this"
                cancelLabel="Not yet"
                onConfirm={() => { setShowConfirm(false); handleApprove(); }}
                onCancel={() => setShowConfirm(false)}
            />
        )}

        {/* A plan that sat unlocked for a while is about to be locked onto a
            completely different set of dates than it was written for — say so,
            and offer to rebuild it instead of silently starting it. */}
        {showConfirm && isStale && (
            <div
                onClick={() => setShowConfirm(false)}
                style={{
                    position: 'fixed', inset: 0,
                    background: 'var(--modal-overlay)', backdropFilter: 'blur(8px)',
                    zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center',
                    padding: '20px',
                }}
            >
                <motion.div
                    onClick={e => e.stopPropagation()}
                    initial={{ scale: 0.92, opacity: 0, y: 16 }}
                    animate={{ scale: 1, opacity: 1, y: 0 }}
                    transition={{ type: 'spring', stiffness: 300, damping: 24 }}
                    style={{
                        width: '100%', maxWidth: '430px',
                        background: 'var(--bg-surface)',
                        border: '1px solid var(--modal-border)',
                        borderRadius: '20px', padding: '26px',
                        boxShadow: 'var(--shadow-lg)', fontFamily: satoshi,
                    }}
                >
                    <div style={{
                        width: '38px', height: '38px', borderRadius: '11px',
                        background: 'rgba(217,119,87,0.10)', display: 'flex',
                        alignItems: 'center', justifyContent: 'center', marginBottom: '14px',
                    }}>
                        <AlertTriangle size={17} style={{ color: 'var(--accent-warm)' }} />
                    </div>

                    <h3 style={{
                        fontSize: '17px', fontWeight: 700, color: 'var(--text-primary)',
                        margin: '0 0 8px', fontFamily: clashDisplay, letterSpacing: '-0.01em',
                    }}>
                        This plan is {planAge} days old
                    </h3>
                    <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.6, margin: '0 0 10px' }}>
                        You built Week {plan.week_number} on {formatDay(plan.generated_date!)} and haven't locked it yet.
                        A week starts the day you lock it, so this one would begin now, not back then.
                    </p>
                    <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.6, margin: '0 0 22px' }}>
                        {windowLine}
                    </p>

                    <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', gap: '10px', justifyContent: 'flex-end' }}>
                        <button
                            onClick={() => setShowConfirm(false)}
                            style={{
                                padding: '9px 18px', borderRadius: '100px',
                                border: '1px solid var(--border-medium)', background: 'transparent',
                                color: 'var(--text-secondary)', fontSize: '12px', fontWeight: 700,
                                cursor: 'pointer', fontFamily: satoshi,
                                letterSpacing: '0.04em', textTransform: 'uppercase',
                            }}
                        >
                            Not yet
                        </button>
                        <button
                            onClick={handleRebuild}
                            style={{
                                padding: '9px 18px', borderRadius: '100px',
                                border: '1px solid var(--accent-primary)', background: 'transparent',
                                color: 'var(--text-primary)', fontSize: '12px', fontWeight: 700,
                                cursor: 'pointer', fontFamily: satoshi,
                                letterSpacing: '0.04em', textTransform: 'uppercase',
                            }}
                        >
                            Build a fresh plan
                        </button>
                        <motion.button
                            whileHover={{ scale: 1.02 }}
                            whileTap={{ scale: 0.97 }}
                            onClick={() => { setShowConfirm(false); handleApprove(); }}
                            style={{
                                padding: '9px 18px', borderRadius: '100px', border: 'none',
                                background: 'var(--btn-primary-bg)', color: 'var(--btn-primary-text)',
                                fontSize: '12px', fontWeight: 700, cursor: 'pointer',
                                fontFamily: satoshi, letterSpacing: '0.04em', textTransform: 'uppercase',
                            }}
                        >
                            Start it today
                        </motion.button>
                    </div>
                </motion.div>
            </div>
        )}
        </>
    );
}
