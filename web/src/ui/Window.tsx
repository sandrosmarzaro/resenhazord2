import { useId, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import Icon from './Icon.js';
import type { IconName } from './icons.js';
import { useDrag } from './useDrag.js';

type Size = 'normal' | 'maximized' | 'minimized';

export default function Window({
  title,
  icon,
  children,
  heading: Heading = 'h1',
  status = [],
  className = '',
  id: anchor,
  desktop,
}: {
  title: string;
  icon: IconName;
  children: ReactNode;
  heading?: 'h1' | 'h2' | 'strong';
  status?: ReactNode[];
  className?: string;
  id?: string;
  /** Set when it shares the desktop with others: it can be dragged, raised and dismissed. */
  desktop?: { front: boolean; raise: () => void; dismiss: () => void };
}) {
  const id = useId();
  const [size, setSize] = useState<Size>('normal');
  const { translate, handlers } = useDrag(desktop !== undefined && size !== 'maximized');
  const toggle = (other: Size) => setSize(size === other ? 'normal' : other);
  const back = desktop && !desktop.front ? 'back' : '';
  return (
    <section
      id={anchor}
      className={`window ${size} ${back} ${className}`}
      aria-labelledby={id}
      style={size === 'maximized' ? undefined : { translate }}
      onPointerDown={desktop?.raise}
      onFocus={desktop?.raise}
    >
      <header className="title-bar" {...handlers}>
        <Icon name={icon} size={18} />
        <Heading id={id}>{title}</Heading>
        <div className="controls">
          <button
            type="button"
            className="minimize"
            aria-label="Minimizar"
            aria-pressed={size === 'minimized'}
            onClick={() => toggle('minimized')}
          />
          <button
            type="button"
            className="maximize"
            aria-label="Maximizar"
            aria-pressed={size === 'maximized'}
            onClick={() => toggle('maximized')}
          />
          {desktop ? (
            <button type="button" className="close" aria-label="Fechar" onClick={desktop.dismiss} />
          ) : (
            <Link className="close" aria-label="Fechar" to="/" />
          )}
        </div>
      </header>
      <div className="content" hidden={size === 'minimized'}>
        {children}
        {status.length > 0 && (
          <footer className="status-bar">
            {status.map((part, index) => (
              <span key={index}>{part}</span>
            ))}
          </footer>
        )}
      </div>
    </section>
  );
}
