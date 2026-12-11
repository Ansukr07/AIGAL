export type SkeletonLayout = 'overview' | 'list' | 'documents' | 'cards' | 'form' | 'thread';

export function skeletonLayout(page: string): SkeletonLayout {
  if (page === 'Overview' || page === 'Home') return 'overview';
  if (page === 'Documents') return 'documents';
  if (page === 'Lawyer directory' || page === 'Find a lawyer') return 'cards';
  if (page === 'Profile' || page === 'Settings' || page === 'Help' || page === 'Memo' || page === 'Do I need a lawyer?' || page === 'Understand' || page === 'Saved matter') return 'form';
  if (page === 'Research' || page === 'Ask a question' || page === 'Self-help') return 'thread';
  return 'list';
}

function Bone({ className = '' }: { className?: string }) {
  return <span className={'bone ' + className} />;
}

function Rows({ count }: { count: number }) {
  return <div className="skeleton-rows">{Array.from({ length: count }, (_, index) => <span className="skeleton-row" key={index}><Bone className="bone-icon" /><span><Bone className="bone-line" /><Bone className="bone-line short" /></span></span>)}</div>;
}

export default function PageSkeleton({ tone, layout, label = 'Loading this page' }: { tone: 'dark' | 'light'; layout: SkeletonLayout; label?: string }) {
  return <div className={'page-skeleton ' + tone} role="status" aria-live="polite" aria-busy="true">
    <span className="sr-only">{label}</span>
    {layout === 'overview' && <div className="skeleton-overview">
      <div className="skeleton-heading"><span><Bone className="bone-title" /><Bone className="bone-line" /></span><Bone className="bone-button" /></div>
      <div className="skeleton-split"><section className="skeleton-card tall"><Bone className="bone-kicker" /><Bone className="bone-title" /><Bone className="bone-line" /><Bone className="bone-block" /></section><section className="skeleton-card"><Bone className="bone-kicker" /><Bone className="bone-title" /><Bone className="bone-line" /><Bone className="bone-block" /></section></div>
      <div className="skeleton-stats"><span className="skeleton-card" /><span className="skeleton-card" /><span className="skeleton-card" /></div>
      <div className="skeleton-split"><section className="skeleton-card"><Rows count={4} /></section><section className="skeleton-card"><Rows count={3} /></section></div>
    </div>}
    {layout === 'list' && <div className="skeleton-stack">
      <div className="skeleton-heading"><span><Bone className="bone-title" /><Bone className="bone-line" /></span><Bone className="bone-button" /></div>
      <section className="skeleton-card"><Rows count={6} /></section>
    </div>}
    {layout === 'documents' && <div className="skeleton-stack">
      <div className="skeleton-heading"><span><Bone className="bone-title" /><Bone className="bone-line" /></span><Bone className="bone-button" /></div>
      <section className="skeleton-card drop"><Bone className="bone-title" /><Bone className="bone-line" /><Bone className="bone-button" /></section>
      <section className="skeleton-card"><Rows count={4} /></section>
    </div>}
    {layout === 'cards' && <div className="skeleton-stack">
      <div className="skeleton-heading"><span><Bone className="bone-title" /><Bone className="bone-line" /></span></div>
      <div className="skeleton-stats">{[0, 1, 2].map(item => <section className="skeleton-card card" key={item}><Bone className="bone-avatar" /><Bone className="bone-title" /><Bone className="bone-line" /><Bone className="bone-line short" /></section>)}</div>
    </div>}
    {layout === 'form' && <div className="skeleton-stack narrow">
      <div className="skeleton-heading"><span><Bone className="bone-title" /><Bone className="bone-line" /></span></div>
      <section className="skeleton-card"><Bone className="bone-line" /><Bone className="bone-field" /><Bone className="bone-line" /><Bone className="bone-field" /><Bone className="bone-line" /><Bone className="bone-field" /><Bone className="bone-button" /></section>
    </div>}
    {layout === 'thread' && <div className="skeleton-thread">
      <Bone className="bone-mark" />
      <Bone className="bone-title wide" />
      <Bone className="bone-line" />
      <div className="skeleton-stats">{[0, 1, 2].map(item => <section className="skeleton-card card" key={item}><Bone className="bone-line" /><Bone className="bone-line short" /></section>)}</div>
    </div>}
  </div>;
}
