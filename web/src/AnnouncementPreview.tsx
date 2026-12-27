import { platformName } from './names.js';
import Marked from './ui/Marked.js';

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
          <p>
            <Marked text={text} strikes={platform === 'whatsapp'} />
          </p>
        </figure>
      ))}
    </div>
  );
}
