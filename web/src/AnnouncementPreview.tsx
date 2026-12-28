import { useTexts } from './language.js';
import { platformName } from './names.js';
import Marked from './ui/Marked.js';

const attached = { pt: 'Anexo', en: 'Attachment' };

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
  const label = useTexts(attached);
  return (
    <div className="previews">
      {platforms.map((platform) => (
        <figure key={platform}>
          <figcaption>{platformName(platform)}</figcaption>
          {attachment && (
            <small>
              {label}: {attachment}
            </small>
          )}
          <p>
            <Marked text={text} strikes={platform === 'whatsapp'} />
          </p>
        </figure>
      ))}
    </div>
  );
}
