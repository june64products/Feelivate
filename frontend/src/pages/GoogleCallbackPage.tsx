import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Loader2, X } from 'lucide-react';
import { googleLoginCallback, API_BASE_URL } from '../api';
import { startOnboarding, completeOnboarding } from '../lib/onboarding';
import { claimHandoff } from '../lib/guest';
import { track } from '../lib/track';

const clash = "'Clash Display', 'Inter', system-ui, sans-serif";
const satoshi = "'Satoshi', 'Inter', system-ui, sans-serif";

// Handles the redirect back from Google Sign-In (the LOGIN flow).
// Google sends ?code=... here; we swap it for a Feelivate JWT and go to /app.
const GoogleCallbackPage: React.FC = () => {
    const [searchParams] = useSearchParams();
    const navigate = useNavigate();
    const [status, setStatus] = useState<'loading' | 'error'>('loading');
    const [message, setMessage] = useState('Signing you in with Google…');
    const ran = useRef(false);

    useEffect(() => {
        // The auth code is single-use — guard against a double exchange.
        if (ran.current) return;
        ran.current = true;

        const code = searchParams.get('code');
        const error = searchParams.get('error');

        // The Android app signs in through this same page — Google will only
        // send the code to an address on feelivate.com. The app's requests
        // carry a marker on the state; for those, hand the code to the API,
        // which returns the session to the app. Nothing else here runs.
        const state = searchParams.get('state');
        if (state && state.startsWith('m.')) {
            const q = new URLSearchParams({ state });
            if (code) q.set('code', code);
            if (error) q.set('error', error);
            setMessage('Returning to the Feelivate app…');
            window.location.replace(`${API_BASE_URL}/auth/google/mobile/callback?${q.toString()}`);
            return;
        }

        if (error || !code) {
            setStatus('error');
            setMessage('Google sign-in was cancelled or failed.');
            return;
        }

        googleLoginCallback(code)
            .then(async (res) => {
                localStorage.setItem('user_id', res.user_id);
                localStorage.setItem('user_name', res.name || 'there');
                // A plan drafted on the home page moves into this account and
                // is the first screen; the walkthrough is skipped for it. With
                // nothing to claim, a new account gets the walkthrough as before.
                const claimed = await claimHandoff(res.user_id);
                if (claimed) completeOnboarding(res.user_id);
                else if (res.is_new_user) startOnboarding(res.user_id);
                track(res.is_new_user ? 'signup' : 'login', { method: 'google', ...(claimed ? { from: 'guest' } : {}) });
                navigate('/app', { replace: true });
            })
            .catch((err) => {
                console.error(err);
                setStatus('error');
                setMessage(err.message || 'Google sign-in failed. Please try again.');
            });
    }, [searchParams, navigate]);

    return (
        <div style={{ minHeight: '100vh', background: '#0a0a0a', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '24px', backdropFilter: 'blur(6px)' }}>
            <motion.div
                initial={{ opacity: 0, scale: 0.94, y: 16 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ type: 'spring', stiffness: 280, damping: 24 }}
                style={{
                    width: '100%', maxWidth: '420px',
                    background: '#161616',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: '20px',
                    padding: '38px 30px',
                    textAlign: 'center',
                    boxShadow: '0 32px 80px rgba(0,0,0,0.6)',
                }}
            >
                <div style={{
                    width: '56px', height: '56px', borderRadius: '16px',
                    background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 22px',
                }}>
                    {status === 'loading'
                        ? <Loader2 size={24} style={{ color: '#d97757', animation: 'fv-spin 1s linear infinite' }} />
                        : <X size={24} style={{ color: '#d97757' }} />}
                </div>

                <h2 style={{ fontSize: '23px', fontWeight: 700, letterSpacing: '-0.01em', color: '#f5f5f5', marginBottom: '10px', fontFamily: clash }}>
                    {status === 'error' ? 'Sign-in failed' : 'Signing you in'}
                </h2>
                <p style={{ fontSize: '13.5px', color: 'rgba(245,245,245,0.6)', lineHeight: 1.6, fontFamily: satoshi, fontWeight: 500, wordBreak: 'break-word' }}>
                    {message}
                </p>

                {status === 'error' && (
                    <button
                        onClick={() => navigate('/login', { replace: true })}
                        style={{
                            marginTop: '26px', width: '100%', padding: '13px',
                            background: '#f2f2f2', color: '#111', fontWeight: 700,
                            borderRadius: '12px', cursor: 'pointer', border: 'none',
                            fontSize: '14px', fontFamily: satoshi, letterSpacing: '0.01em',
                            transition: 'opacity 180ms ease',
                        }}
                        onMouseEnter={(e) => (e.currentTarget.style.opacity = '0.85')}
                        onMouseLeave={(e) => (e.currentTarget.style.opacity = '1')}
                    >
                        Back to Login
                    </button>
                )}
            </motion.div>
            <style>{`@keyframes fv-spin { to { transform: rotate(360deg); } }`}</style>
        </div>
    );
};

export default GoogleCallbackPage;
