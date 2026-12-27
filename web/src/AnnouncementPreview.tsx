import type { ReactNode } from 'react';
import { platformName } from './names.js';

const marks = /(\*[^*\n]+\*|(?<![a-zA-Z0-9])_[^_\n]+_(?![a-zA-Z0-9])|~[^~\n]+~)/;

const styled = (part: string, platform: string, index: number): ReactNode => {
  // The even parts are what the marks separate.
  if (index % 2 === 0) return part;
  const inside = part.slice(1, -1);
  if (part.startsWith('*')) return <strong key={index}>{inside}</strong>;
  if (part.startsWith('_')) return <em key={index}>{inside}</em>;
  // Only WhatsApp strikes with one ~. The others show it as it was typed.
  return platform === 'whatsapp' ? <del key={index}>{inside}</del> : part;
};

/** An announcement as each platform shows it. */
export default function AnnouncementPreview({
  text,
  attachment,
  platforms,
}: {
  text: string;
  /** Its file name. */
  attachment?: string | null;
  platforms: string[];
}) {
  return (
    <div className="previews">
      {platforms.map((platform) => (
        <figure key={platform}>
          <figcaption>{platformName(platform)}</figcaption>
          {attachment && <small>Anexo: {attachment}</small>}
          <p>{text.split(marks).map((part, index) => styled(part, platform, index))}</p>
        </figure>
      ))}
    </div>
  );
}
