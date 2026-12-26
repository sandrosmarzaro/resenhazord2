import createClient from 'openapi-fetch';
import type { paths } from './schema.js';

export const apiOrigin = import.meta.env.VITE_API_ORIGIN || window.location.origin;

export const api = createClient<paths>({ baseUrl: apiOrigin, credentials: 'include' });
