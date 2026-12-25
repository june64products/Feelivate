import { lazy, Suspense, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { captureAttribution } from './lib/attribution';
import HomePage from './pages/HomePage';
import { BLOG_ADMIN_PATH } from './components/blog/adminPath';
import { FeedbackProvider } from './components/feedback/FeedbackContext';
import FeedbackLayer from './components/feedback/FeedbackLayer';
import CookieBar from './components/legal/CookieBar';
import { FEEDBACK_INBOX_PATH } from './components/feedback/inboxPath';
import { useTheme } from './hooks/useTheme';

// Only the home page ships in the first bundle: a visitor from an ad gets the
// marketing page and nothing of the workspace, the editor or the sign-in form
// until they ask for it. Each route below is its own chunk.
const FeaturesPage = lazy(() => import('./pages/FeaturesPage'));
const PricingPage = lazy(() => import('./pages/PricingPage'));
const AboutPage = lazy(() => import('./pages/AboutPage'));
const ContactPage = lazy(() => import('./pages/ContactPage'));
const BlogPage = lazy(() => import('./pages/BlogPage'));
const PrivacyPage = lazy(() => import('./pages/PrivacyPage'));
const TermsPage = lazy(() => import('./pages/TermsPage'));
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'));
const LandingPage = lazy(() => import('./pages/LandingPage'));
const WorkspacePage = lazy(() => import('./pages/WorkspacePage'));
const LoginPage = lazy(() => import('./pages/LoginPage'));
const AuthCallbackPage = lazy(() => import('./pages/AuthCallbackPage'));
const GoogleCallbackPage = lazy(() => import('./pages/GoogleCallbackPage'));
const FeedbackAdminPage = lazy(() => import('./pages/FeedbackAdminPage'));
const BlogAdminPage = lazy(() => import('./pages/BlogAdminPage'));

const blank = <div style={{ minHeight: '100vh', background: 'var(--bg-primary)' }} />;

function App() {
  // Initialize theme system — auto-detects system preference
  useTheme();
  // Remember which ad or link brought this visitor (first touch, UTMs only).
  useEffect(() => { captureAttribution(); }, []);

  return (
    <Router>
      {/* Feedback lives above every route; the layer itself only renders inside /app. */}
      <FeedbackProvider>
      <Suspense fallback={blank}>
      <Routes>
        {/* Marketing home. Logged-in users are redirected to /app inside HomePage. */}
        <Route path="/" element={<HomePage />} />
        <Route path="/features" element={<FeaturesPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/blog" element={<BlogPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/terms" element={<TermsPage />} />
        {/* The storytelling page is parked: it still had empty "Screenshot here"
            boxes. Anyone holding the link lands on the home page. */}
        <Route path="/story" element={<Navigate to="/" replace />} />
        <Route path="/landing" element={<LandingPage />} />
        <Route path="/app" element={<WorkspacePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/auth-callback" element={<AuthCallbackPage />} />
        <Route path="/google-callback" element={<GoogleCallbackPage />} />
        {/* Unlisted: the feedback inbox, opened with a passphrase. */}
        <Route path={FEEDBACK_INBOX_PATH} element={<FeedbackAdminPage />} />
        {/* Unlisted: the blog editor. Articles themselves (/blog/<slug>) are served by the API as HTML. */}
        <Route path={BLOG_ADMIN_PATH} element={<BlogAdminPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
      </Suspense>
      <FeedbackLayer />
      {/* Asked once, on any page: may the Meta Pixel run. Nothing else needs consent. */}
      <CookieBar />
      </FeedbackProvider>
    </Router>
  );
}

export default App;
