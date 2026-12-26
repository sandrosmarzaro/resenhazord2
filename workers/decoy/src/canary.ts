export interface CanaryKeys {
  // Unset until the owner makes the token, and then every probe gets the 404.
  CANARY_KEY_ID?: string;
  CANARY_SECRET?: string;
}

/** A fake .env whose only credentials tell the owner when someone tries them. */
export function canaryFile(path: string, keys: CanaryKeys): string | undefined {
  if (!path.startsWith('/.env') || !keys.CANARY_KEY_ID || !keys.CANARY_SECRET) return undefined;
  return `APP_ENV=production
APP_DEBUG=false
DB_CONNECTION=sqlite
AWS_ACCESS_KEY_ID=${keys.CANARY_KEY_ID}
AWS_SECRET_ACCESS_KEY=${keys.CANARY_SECRET}
AWS_DEFAULT_REGION=us-east-1
BACKUP_PATH=/backup/
`;
}
