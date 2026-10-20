import type { SettingsState } from '@/features/settings/settingsSlice';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  answerQueued,
  flushRequested,
  persistableOutbox,
  positionQueued,
  selectAnswerDelivery,
} from '@/features/outbox/outboxSlice';
import { attemptsApi } from '@/shared/api/endpoints';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type { Answer, AttemptOut } from '@/shared/api/types';

import { createStore, type AppStore } from './store';

const answerA: Answer = { kind: 'choice', selected: ['a'] };
const answerB: Answer = { kind: 'choice', selected: ['b'] };

const attempt: AttemptOut = {
  id: 'a1',
  kind: 'practice',
  targetId: 'lesson/step',
  status: 'in_progress',
  feedback: 'immediate',
  passScore: 1,
  score: null,
  passed: null,
  startedAt: '2026-01-01T00:00:00Z',
  finishedAt: null,
  items: [0, 1].map((index) => ({
    index,
    result: null,
    exercise: {
      type: 'theory-choice',
      prompt: { text: 'Q', params: {} },
      response: { kind: 'choice', multiple: false, options: [{ id: 'a' }, { id: 'b' }] },
    },
  })),
};

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

const graded = (itemIndex: number, answer: Answer) =>
  json({ itemIndex, result: { answer, tries: 1, revealed: true, score: 1, correct: true } });

interface Call {
  url: string;
  method: string;
  key: string | null;
  auth: string | null;
  body: unknown;
}

describe('outbox delivery', () => {
  let store: AppStore;
  let calls: Call[];
  let respond: (call: Call) => Response | Promise<Response>;

  const item = (index: number) =>
    attemptsApi.endpoints.getAttempt.select({ id: 'a1', lang: 'en' })(store.getState()).data?.items[index];
  const delivery = (index: number) => selectAnswerDelivery(store.getState(), 'a1', index);
  const queue = () => store.getState().outbox.items;
  const answer = (itemIndex: number, value: Answer) =>
    store.dispatch(answerQueued({ attemptId: 'a1', itemIndex, answer: value, lang: 'en' }));

  beforeEach(async () => {
    calls = [];
    respond = (call) => graded((call.body as { itemIndex: number }).itemIndex, answerA);
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        const call: Call = {
          url: new URL(request.url).pathname,
          method: request.method,
          key: request.headers.get('Idempotency-Key'),
          auth: request.headers.get('Authorization'),
          body: request.method === 'GET' ? null : await request.clone().json(),
        };
        calls.push(call);
        return respond(call);
      }),
    );
    store = createStore(undefined);
    store.dispatch(
      sessionStarted({
        accessToken: 'token',
        expiresIn: 900,
        user: {
          id: 'u',
          email: 'a@b.c',
          displayName: 'A',
          handle: 'a-account',
          locale: 'en',
          role: 'student',
          permissions: [],
          settings: {},
          secondFactor: false,
          secondFactorRequired: false,
        },
      }),
    );
    await store.dispatch(attemptsApi.util.upsertQueryData('getAttempt', { id: 'a1', lang: 'en' }, attempt));
  });

  afterEach(() => vi.unstubAllGlobals());

  it('delivers an answer and puts the grade where the UI reads it', async () => {
    answer(0, answerA);
    expect(delivery(0).sending).toBe(true);

    await vi.waitFor(() => expect(queue()).toHaveLength(0));
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({
      url: '/api/v1/attempts/a1/answers',
      method: 'POST',
      auth: 'Bearer token',
      body: { itemIndex: 0, answer: answerA },
    });
    expect(calls[0]!.key).toBeTruthy();
    expect(item(0)?.result).toMatchObject({ correct: true, revealed: true });
    expect(delivery(0)).toEqual({ sending: false, waiting: false, rejected: undefined });
  });

  it('keeps an answer when the network fails and resends it under the same key', async () => {
    respond = () => Promise.reject(new TypeError('Failed to fetch'));
    answer(0, answerA);
    await vi.waitFor(() => expect(delivery(0).waiting).toBe(true));
    expect(queue()).toHaveLength(1);
    expect(item(0)?.result).toBeNull();

    respond = () => graded(0, answerA);
    store.dispatch(flushRequested()); // what the browser's "online" event triggers
    await vi.waitFor(() => expect(queue()).toHaveLength(0));
    expect(calls).toHaveLength(2);
    // Same key on both deliveries: the server treats the second as a repeat, not a new answer.
    expect(calls[1]!.key).toBe(calls[0]!.key);
    expect(item(0)?.result).toMatchObject({ correct: true });
  });

  it('treats a server outage like a network failure', async () => {
    respond = () => json({ error: { code: 'http_error', message: 'bad gateway' } }, 502);
    answer(0, answerA);
    await vi.waitFor(() => expect(delivery(0).waiting).toBe(true));
    expect(queue()).toHaveLength(1);
  });

  it('delivers in the order the answers were given', async () => {
    respond = () => Promise.reject(new TypeError('offline'));
    answer(0, answerA);
    await vi.waitFor(() => expect(delivery(0).waiting).toBe(true));
    answer(1, answerB);
    await vi.waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(2));
    calls.length = 0;

    respond = (call) => graded((call.body as { itemIndex: number }).itemIndex, answerA);
    store.dispatch(flushRequested());
    await vi.waitFor(() => expect(queue()).toHaveLength(0));
    expect(calls.map((call) => (call.body as { itemIndex: number }).itemIndex)).toEqual([0, 1]);
  });

  it('gives up on an answer the server refuses, and reports why', async () => {
    respond = () => json({ error: { code: 'already_answered', message: 'no' } }, 409);
    answer(0, answerA);
    await vi.waitFor(() => expect(delivery(0).rejected).toBe('already_answered'));
    expect(queue()).toHaveLength(0);

    // A new answer to the same exercise clears the old refusal.
    respond = () => graded(0, answerB);
    answer(0, answerB);
    expect(delivery(0).rejected).toBeUndefined();
    await vi.waitFor(() => expect(queue()).toHaveLength(0));
  });

  it('replaces an unsent answer with a newer one to the same exercise', async () => {
    respond = () => Promise.reject(new TypeError('offline'));
    answer(0, answerA);
    await vi.waitFor(() => expect(delivery(0).waiting).toBe(true));
    answer(0, answerB);
    await vi.waitFor(() => expect(delivery(0).waiting).toBe(true));

    const pending = queue();
    expect(pending).toHaveLength(1);
    expect(pending[0]).toMatchObject({ kind: 'answer', answer: answerB });
  });

  it('sends only the furthest lesson position', async () => {
    respond = () => Promise.reject(new TypeError('offline'));
    store.dispatch(positionQueued({ lessonId: 'anna/c1/l1', stepIndex: 1 }));
    await vi.waitFor(() => expect(queue()[0]?.status).toBe('waiting'));
    store.dispatch(positionQueued({ lessonId: 'anna/c1/l1', stepIndex: 4 }));
    store.dispatch(positionQueued({ lessonId: 'anna/c1/l1', stepIndex: 2 }));
    expect(queue()).toHaveLength(1);
    expect(queue()[0]).toMatchObject({ kind: 'position', stepIndex: 4 });

    calls.length = 0;
    respond = () => new Response(null, { status: 204 });
    store.dispatch(flushRequested());
    await vi.waitFor(() => expect(queue()).toHaveLength(0));
    expect(calls).toEqual([
      expect.objectContaining({
        // The address of the lesson is the path.
        url: '/api/v1/progress/anna/c1/l1/position',
        method: 'PUT',
        body: { stepIndex: 4 },
      }),
    ]);
  });

  it('does not send anything while signed out', async () => {
    const anonymous = createStore(undefined);
    anonymous.dispatch(answerQueued({ attemptId: 'a1', itemIndex: 0, answer: answerA, lang: 'en' }));
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(calls).toHaveLength(0);
    expect(anonymous.getState().outbox.items).toHaveLength(1);
  });
});

describe('what is persisted', () => {
  it('restores preferences and queued work, with in-flight items back in line', () => {
    const store = createStore({
      // As saved before the switch for terms existed: without it.
      settings: { noteNaming: 'solfege', volume: 0.3, latencyOffsetMs: 120 } as SettingsState,
      outbox: {
        items: [{ id: 'k', kind: 'position', lessonId: 'l', stepIndex: 2, status: 'queued' }],
        failures: {},
      },
    });
    expect(store.getState().settings).toEqual({
      noteNaming: 'solfege',
      volume: 0.3,
      latencyOffsetMs: 120,
      // What a device that never chose gets: terms marked and explained.
      termHints: true,
    });
    expect(store.getState().outbox.items).toHaveLength(1);
    // The session is never restored from storage.
    expect(store.getState().session).toEqual({ status: 'unknown', accessToken: null, user: null });

    const persisted = persistableOutbox({
      items: [{ id: 'k', kind: 'position', lessonId: 'l', stepIndex: 2, status: 'sending' }],
      failures: { 'a:0': 'x' },
    });
    expect(persisted).toEqual({
      items: [{ id: 'k', kind: 'position', lessonId: 'l', stepIndex: 2, status: 'queued' }],
      failures: {},
    });
  });
});
