import { useState } from 'react';
import type { components } from './api/schema.js';
import { useTexts } from './language.js';
import { platformName } from './names.js';

type Body = components['schemas']['PersonBody'];

const platforms = ['whatsapp', 'discord', 'telegram'] as const satisfies Body['platform'][];

const texts = {
  pt: { where: 'Onde', phone: 'Número, com DDI e DDD', id: 'ID do usuário' },
  en: { where: 'Where', phone: 'Number, with the country and area codes', id: 'User ID' },
};

/** Someone on one platform, by the number or the id that names them there. */
export default function PersonFields({ busy }: { busy: boolean }) {
  const say = useTexts(texts);
  const [platform, setPlatform] = useState<Body['platform']>('whatsapp');
  const phone = platform === 'whatsapp';
  return (
    <>
      <label>
        {say.where}
        <select
          name="platform"
          disabled={busy}
          value={platform}
          onChange={(event) => setPlatform(event.target.value as Body['platform'])}
        >
          {platforms.map((key) => (
            <option key={key} value={key}>
              {platformName(key)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {phone ? say.phone : say.id}
        <input
          name="id"
          required
          maxLength={64}
          disabled={busy}
          inputMode={phone ? 'tel' : 'numeric'}
          placeholder={phone ? '+55 27 99999-9999' : '123456789'}
        />
      </label>
    </>
  );
}

export const personIn = (form: HTMLFormElement) => {
  const fields = new FormData(form);
  return { platform: fields.get('platform'), id: fields.get('id') } as Body;
};
