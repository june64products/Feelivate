import { useLocation } from 'react-router-dom';
import FeedbackModal from './FeedbackModal';
import FeedbackTab from './FeedbackTab';

/**
 * Mounts the side tab and the form once, above every route — but only inside
 * the app. On the marketing pages a floating "Feedback" tab sat over the demo
 * and covered the one button a new visitor needs; members are the people with
 * something to say, so the tab lives at /app only.
 */
export default function FeedbackLayer() {
    const { pathname } = useLocation();
    if (!pathname.startsWith('/app')) return null;
    return (
        <>
            <FeedbackTab />
            <FeedbackModal />
        </>
    );
}
