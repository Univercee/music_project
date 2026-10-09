/**
 * Remembers whether this browser may hold a session, so that startup does not ask
 * the server to restore one that cannot exist.
 *
 * The refresh token is an httpOnly cookie, invisible to scripts by design. This
 * flag carries no secret: it only records that a sign-in happened here.
 */
const KEY = 'fml:signed-in';

export function mayHaveSession(): boolean {
  try {
    return localStorage.getItem(KEY) === '1';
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
}
