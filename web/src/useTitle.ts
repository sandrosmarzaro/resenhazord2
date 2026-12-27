import { useEffect } from 'react';

export const HOME_TITLE = 'Resenhazord: bot para WhatsApp, Discord e Telegram';

/** The tab says which screen it is on. The home's name is also in index.html, for crawlers. */
export function useTitle(title: string) {
  useEffect(() => {
    document.title = title;
  }, [title]);
}
