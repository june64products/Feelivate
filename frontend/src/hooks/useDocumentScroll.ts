import { useLayoutEffect } from 'react';

/**
 * Let this page scroll as a normal document instead of inside a 100vh pane.
 *
 * The app shell sets `body { overflow: hidden }` and scrolls its own panes.
 * The site pages (home, sign-in, the marketing and legal pages) used to copy
 * that with a `height: 100vh; overflow-y: auto` root, which breaks on
 * iPhones: focusing a field makes Safari scroll the *window* to reveal it,
 * and once the keyboard closes the page is left shifted with nothing the
 * user can scroll back. With the class on `<html>` (see index.css) the body
 * scrolls, the page root is just `min-height: 100vh`, and the keyboard
 * behaves like it does on any website.
 *
 * Also sets the scroll position on mount: to the element named in the URL
 * hash when there is one (links such as /privacy#cookies), otherwise to the
 * top — with one shared document scroll, a route change would otherwise open
 * the next page where the last one was.
 */
export function useDocumentScroll() {
    useLayoutEffect(() => {
        const root = document.documentElement;
        root.classList.add('site-scroll');
        const hash = window.location.hash.replace(/^#/, '');
        let timer: number | undefined;
        if (hash) {
            // The target renders with the page; give it a frame to exist.
            timer = window.setTimeout(() => {
                document.getElementById(decodeURIComponent(hash))?.scrollIntoView({ block: 'start' });
            }, 50);
        } else {
            window.scrollTo(0, 0);
        }
        return () => {
            if (timer) window.clearTimeout(timer);
            root.classList.remove('site-scroll');
        };
    }, []);
}
