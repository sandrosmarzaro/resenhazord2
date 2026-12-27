import type { ReactNode } from 'react';

const marks = /(\*[^*\n]+\*|(?<![a-zA-Z0-9])_[^_\n]+_(?![a-zA-Z0-9])|~[^~\n]+~)/;

const styled = (part: string, strikes: boolean, index: number): ReactNode => {
  // The even parts are what the marks separate.
  if (index % 2 === 0) return part;
  // One mark can hold another, like *bold* in the middle of an _italic_.
  const inside = <Marked text={part.slice(1, -1)} strikes={strikes} />;
  if (part.startsWith('*')) return <strong key={index}>{inside}</strong>;
  if (part.startsWith('_')) return <em key={index}>{inside}</em>;
  return strikes ? <del key={index}>{inside}</del> : part;
};

/** A message's marks as the chats show them. Only WhatsApp strikes with one ~. */
export default function Marked({ text, strikes = false }: { text: string; strikes?: boolean }) {
  return text.split(marks).map((part, index) => styled(part, strikes, index));
}
