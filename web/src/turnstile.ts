type Options = {
  sitekey: string;
  appearance: 'interaction-only';
  callback: (token: string) => void;
  'error-callback': () => void;
};

declare global {
  interface Window {
    turnstile?: {
      render: (box: HTMLElement, options: Options) => string;
      remove: (id: string) => void;
    };
  }
}

const SCRIPT = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

const load = () =>
  new Promise<NonNullable<Window['turnstile']>>((resolve, reject) => {
    if (window.turnstile) {
      resolve(window.turnstile);
      return;
    }
    const script = document.createElement('script');
    script.src = SCRIPT;
    script.onload = () => {
      if (window.turnstile) resolve(window.turnstile);
      else reject(new Error('Turnstile is missing'));
    };
    script.onerror = () => {
      reject(new Error('Turnstile did not load'));
    };
    document.head.append(script);
  });

/** Cloudflare's check. It shows itself in the page only when it needs a click. */
export async function passCheck(
  place: (box: HTMLElement) => void,
  sitekey: string,
): Promise<string> {
  const turnstile = await load();
  const box = document.createElement('div');
  place(box);
  let widget = '';
  try {
    return await new Promise<string>((resolve, reject) => {
      widget = turnstile.render(box, {
        sitekey,
        appearance: 'interaction-only',
        callback: resolve,
        'error-callback': () => {
          reject(new Error('Turnstile failed'));
        },
      });
    });
  } finally {
    turnstile.remove(widget);
    box.remove();
  }
}
