/**
 * Remembers whether this browser may hold a session, so that startup does not ask
 * the server to restore one that cannot exist.
 *
 * The refresh token is an httpOnly cookie, invisible to scripts by design. This
 * flag carries no secret: it only records that a sign-in happened here.
 *
 * It is kept in two places. Local storage belongs to one host. When the parts of
 * the installation have hosts of their own, the session cookie is for all of them
 * (one sign-in at the front), so the flag must be too: a cookie of the whole
 * domain, which a page of any host can read. Without it a host nobody signed in at
 * would not try, and would send a signed-in person back to the sign-in form.
 */
import { baseDomain } from '@/shared/lib/site';

const KEY = 'fml:signed-in';
const COOKIE = 'fml_signed_in';
// As long as a refresh token lives: a flag that outlives it only costs one request.
const COOKIE_SECONDS = 30 * 86_400;

const hasCookie = () => document.cookie.split('; ').includes(`${COOKIE}=1`);

export function mayHaveSession(): boolean {
  try {
    return localStorage.getItem(KEY) === '1' || hasCookie();
  } catch {
    return true; // storage unavailable: ask the server
  }
}

export function rememberSession(signedIn: boolean): void {
  try {
    if (signedIn) localStorage.setItem(KEY, '1');
    else localStorage.removeItem(KEY);
  } catch {
    // Without storage the app simply asks the server on every start.
  }
  const domain = baseDomain();
  if (domain) {
    const age = signedIn ? COOKIE_SECONDS : 0;
    document.cookie = `${COOKIE}=1; Domain=${domain}; Path=/; Max-Age=${age}; SameSite=Lax`;
  }
}
