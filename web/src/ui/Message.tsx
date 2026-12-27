import type { ReactNode } from 'react';
import { useTitle } from '../useTitle.js';
import Icon from './Icon.js';
import type { IconName } from './icons.js';
import Window from './Window.js';

/** A small window in the middle of the screen, with one thing to say. */
export default function Message({
  title,
  icon,
  children,
}: {
  title: string;
  icon: IconName;
  children: ReactNode;
}) {
  useTitle(`${title} | Resenhazord`);
  return (
    <Window title={title} icon={icon} className="message">
      <div className="message-body">
        <Icon name={icon} size={48} />
        <div>{children}</div>
      </div>
    </Window>
  );
}
