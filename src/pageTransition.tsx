import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { flushSync } from 'react-dom';

type StartViewTransition = (callback: () => void) => { finished: Promise<void> };

let transitions = 0;

function holdTransition() {
  transitions += 1;
  document.documentElement.classList.add('vt-hold');
}

function releaseTransition() {
  transitions = Math.max(0, transitions - 1);
  if (transitions === 0) document.documentElement.classList.remove('vt-hold');
}

export function withPageTransition(update: () => void) {
  const start = (document as Document & { startViewTransition?: StartViewTransition }).startViewTransition;
  if (!start || transitions > 0 || document.readyState !== 'complete') {
    update();
    return;
  }
  holdTransition();
  try {
    const transition = start.call(document, () => {
      flushSync(update);
    });
    transition.finished.finally(releaseTransition);
  } catch {
    releaseTransition();
    update();
  }
}

export function PageSheet({ signature, children }: { signature: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const previous = useRef<string | null>(null);
  useLayoutEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (previous.current === null || previous.current === signature) {
      previous.current = signature;
      return;
    }
    previous.current = signature;
    if (document.documentElement.classList.contains('vt-hold')) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    node.getAnimations().forEach(animation => animation.cancel());
    const animation = node.animate(
      reduce
        ? [{ opacity: 0 }, { opacity: 1 }]
        : [{ opacity: 0, transform: 'translateY(16px)' }, { opacity: 1, transform: 'none' }],
      { duration: reduce ? 160 : 420, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' },
    );
    animation.onfinish = () => animation.cancel();
  }, [signature]);
  return <div className="page-sheet" ref={ref}>{children}</div>;
}
