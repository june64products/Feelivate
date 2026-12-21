import Seo from './Seo';
import BrandNav from './BrandNav';
import SiteFooter from './SiteFooter';
import { useDocumentScroll } from '../../hooks/useDocumentScroll';

type Props = {
  seo: React.ComponentProps<typeof Seo>;
  children: React.ReactNode;
};

/** Standard marketing-page wrapper: sticky nav + content + footer. */
export default function PageShell({ seo, children }: Props) {
  // Marketing and legal pages scroll as a document (see hooks/useDocumentScroll):
  // a 100vh pane under a hidden-overflow body left iPhones stuck after the keyboard.
  useDocumentScroll();
  return (
    <div style={{ background: 'var(--bg-primary)', color: 'var(--text-primary)', minHeight: '100vh', overflowX: 'hidden' }}>
      <Seo {...seo} />
      <BrandNav />
      <main>{children}</main>
      <SiteFooter />
    </div>
  );
}
