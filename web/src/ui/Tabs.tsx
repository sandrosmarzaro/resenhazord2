import { useId, type KeyboardEvent, type ReactNode } from 'react';

export default function Tabs<Key extends string>({
  label,
  tabs,
  current,
  onChange,
  children,
}: {
  label: string;
  tabs: Record<Key, string>;
  current: Key;
  onChange: (key: Key) => void;
  children: ReactNode;
}) {
  const id = useId();
  const keys = Object.keys(tabs) as Key[];

  const walk = (event: KeyboardEvent<HTMLElement>) => {
    const at = keys.indexOf(current);
    const around: Record<string, Key | undefined> = {
      ArrowLeft: keys.at(at - 1),
      ArrowRight: keys[at + 1] ?? keys[0],
    };
    const next = around[event.key];
    if (!next) return;
    onChange(next);
    document.getElementById(`${id}${next}`)?.focus();
  };
  return (
    <div>
      <div className="tabs" role="tablist" aria-label={label} onKeyDown={walk}>
        {keys.map((key) => (
          <button
            key={key}
            id={`${id}${key}`}
            type="button"
            role="tab"
            aria-selected={key === current}
            aria-controls={`${id}panel`}
            tabIndex={key === current ? 0 : -1}
            onClick={() => onChange(key)}
          >
            {tabs[key]}
          </button>
        ))}
      </div>
      <div id={`${id}panel`} className="sheet" role="tabpanel" aria-labelledby={`${id}${current}`}>
        {children}
      </div>
    </div>
  );
}
