import { useEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';

/**
 * A short, silent clip of the real product.
 *
 * Built for visitors arriving from an ad on a phone: the poster (a small JPEG)
 * is all that loads with the page. The video file is requested only when the
 * clip scrolls within 200px of the viewport, plays while it is on screen,
 * pauses when it leaves, and loops. No controls, no sound, nothing to tap.
 */
export default function Clip({
    src, poster, label, priority = false, radius = 18, style,
}: {
    /** /videos/<name>.mp4 — H.264, 540×960, no audio track. */
    src: string;
    /** /videos/<name>.jpg — the first frame. */
    poster: string;
    /** What the clip shows, for screen readers. */
    label: string;
    /** The hero clip starts fetching at once; everything else waits to be seen. */
    priority?: boolean;
    radius?: number;
    style?: CSSProperties;
}) {
    const ref = useRef<HTMLVideoElement>(null);
    const [near, setNear] = useState(priority);

    useEffect(() => {
        const el = ref.current;
        if (!el) return;
        if (!('IntersectionObserver' in window)) { setNear(true); return; }
        const io = new IntersectionObserver(([entry]) => {
            if (entry.isIntersecting) {
                setNear(true);
                el.play().catch(() => { /* autoplay can be refused; the poster stays */ });
            } else {
                el.pause();
            }
        }, { rootMargin: '200px 0px' });
        io.observe(el);
        return () => io.disconnect();
    }, []);

    useEffect(() => {
        if (near) ref.current?.play().catch(() => { /* see above */ });
    }, [near]);

    return (
        <div style={{ position: 'relative', aspectRatio: '9 / 16', borderRadius: radius, overflow: 'hidden', background: '#0f0f0f', boxShadow: 'var(--shadow-xl)', ...style }}>
            <video
                ref={ref}
                src={near ? src : undefined}
                poster={poster}
                muted
                loop
                playsInline
                autoPlay={near}
                preload={priority ? 'metadata' : 'none'}
                aria-label={label}
                style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
            />
        </div>
    );
}
