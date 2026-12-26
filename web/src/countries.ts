const countries = new Intl.DisplayNames('pt-BR', { type: 'region', fallback: 'none' });

// Cloudflare also answers codes that aren't countries, such as T1 for Tor and XX for unknown.
const nameOf = (code: string) => (/^[A-Z]{2}$/.test(code) ? countries.of(code) : undefined);

// A flag is its country's two letters, each moved to the regional indicators.
const REGIONAL_INDICATORS = 0x1f1e6 - 'A'.charCodeAt(0);
const flag = (code: string) =>
  String.fromCodePoint(...[...code].map((letter) => letter.charCodeAt(0) + REGIONAL_INDICATORS));

export function countryName(code: string) {
  const name = nameOf(code);
  return name ? `${flag(code)} ${name}` : code;
}

// For what ends in its country, such as "São Paulo, BR".
export function withFlag(place: string) {
  const code = place.split(', ').at(-1)!;
  return nameOf(code) ? `${flag(code)} ${place}` : place;
}
