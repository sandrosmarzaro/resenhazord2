import { useEffect, useId, useRef, type ReactNode } from 'react';
import { useTexts } from '../language.js';
import Icon from './Icon.js';

const texts = {
  pt: { close: 'Fechar', cancel: 'Cancelar' },
  en: { close: 'Close', cancel: 'Cancel' },
};

/** The box that stops everything to say what went wrong, or to ask before what can't be undone. */
export default function Dialog({
  title,
  children,
  accept,
  onClose,
}: {
  title: string;
  children: ReactNode;
  /** What it asks about. Without it there is only an OK. */
  accept?: { label: string; run: () => void };
  onClose: () => void;
}) {
  const say = useTexts(texts);
  const id = useId();
  const box = useRef<HTMLDialogElement>(null);
  const close = () => box.current?.close();
  const safe = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    box.current?.showModal();
    // The browser would pick the first button, which is the one that closes.
    safe.current?.focus();
  }, []);
  return (
    <dialog
      ref={box}
      className="window dialog"
      role="alertdialog"
      aria-labelledby={`${id}title`}
      aria-describedby={`${id}text`}
      onClose={onClose}
    >
      <header className="title-bar">
        <strong id={`${id}title`}>{title}</strong>
        <div className="controls">
          <button type="button" className="close" aria-label={say.close} onClick={close} />
        </div>
      </header>
      <div className="message-body">
        <Icon name={accept ? 'warning' : 'error'} size={40} />
        <p id={`${id}text`}>{children}</p>
      </div>
      <div className="buttons">
        {accept && (
          <button
            type="button"
            onClick={() => {
              accept.run();
              close();
            }}
          >
            {accept.label}
          </button>
        )}
        <button ref={safe} type="button" onClick={close}>
          {accept ? say.cancel : 'OK'}
        </button>
      </div>
    </dialog>
  );
}
