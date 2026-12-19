import { useEffect, useRef, type ReactNode } from 'react';

/**
 * A row's "More" menu (Documents). A plain <details> only closes when its own button is clicked again, so a menu
 * stayed open after clicking elsewhere (19 Dec 2026). This one also closes on a click or tap outside it, on Escape
 * (focus goes back to its button), and once one of its items is chosen. Opening one menu closes any other.
 */
export function RowMenu({ label = 'More', ariaLabel, children }: { label?: string; ariaLabel?: string; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const menu = ref.current;
    if (!menu) return;
    const close = () => { menu.open = false; };
    const outside = (e: PointerEvent) => { if (menu.open && !menu.contains(e.target as Node)) close(); };
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && menu.open) { close(); menu.querySelector('summary')?.focus(); }
    };
    // An item chosen: close after its own click handler has run.
    const chosen = (e: MouseEvent) => {
      if ((e.target as HTMLElement).closest('.row-menu-list button:not(:disabled)')) close();
    };
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    menu.addEventListener('click', chosen);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
      menu.removeEventListener('click', chosen);
    };
  }, []);

  return (
    <details className="row-menu" ref={ref}>
      <summary className="secondary-button" aria-label={ariaLabel}>{label}</summary>
      <div className="row-menu-list">{children}</div>
    </details>
  );
}
