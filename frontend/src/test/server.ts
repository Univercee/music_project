/**
 * The API, played by the test: a table of routes in place of `fetch`.
 *
 * A route is what the server answers: a value (sent as JSON; `null` is an empty
 * 204), a `Response` (see `refuse`), or a function of the request's body and
 * address that returns either. Every request is recorded, in order, as the tests
 * read them: `"PUT /teaching/grants/me/-/solo"`, with the query when there is one.
 */
import { vi } from 'vitest';

export type Route = unknown | ((body: unknown, url: URL) => unknown);

export interface Call {
  key: string;
  body: unknown;
  /** The confirmation a change to another account carries (X-Confirm-Token), when it does. */
  confirm?: string;
}

/** Install the routes; returns the list the requests are recorded in. */
export function serve(routes: Record<string, Route>, missing = 'not_found'): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const key = `${request.method} ${url.pathname.replace('/api/v1', '')}`;
      const body = request.method === 'GET' ? null : await request.clone().json().catch(() => null);
      const confirm = request.headers.get('X-Confirm-Token');
      calls.push(confirm ? { key: key + url.search, body, confirm } : { key: key + url.search, body });
      const route = routes[key];
      if (route === undefined) {
        return Response.json({ error: { code: missing, message: '' } }, { status: 404 });
      }
      const answer: unknown =
        typeof route === 'function'
          ? await (route as (body: unknown, url: URL) => unknown)(body, url)
          : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

/** The server saying no, in its one error shape. */
export const refuse = (status: number, code: string, details?: unknown) =>
  Response.json({ error: { code, message: code, details } }, { status });
