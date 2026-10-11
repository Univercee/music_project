import { describe, expect, it } from 'vitest';

import { isPlayCountsState, playCountsReducer, played, playKey } from './playCountsSlice';

describe('play counts', () => {
  it('count each play of a fragment separately', () => {
    let state = playCountsReducer(undefined, played(playKey('a', 0, 0)));
    state = playCountsReducer(state, played(playKey('a', 0, 0)));
    state = playCountsReducer(state, played(playKey('a', 1, 0)));
    expect(state.counts).toEqual({ 'a:0:0': 2, 'a:1:0': 1 });
  });

  it('drop the oldest entries instead of growing without bound', () => {
    let state = playCountsReducer(undefined, { type: 'init' });
    for (let index = 0; index < 450; index += 1) {
      state = playCountsReducer(state, played(playKey(`a${index}`, 0, 0)));
    }
    const keys = Object.keys(state.counts);
    expect(keys).toHaveLength(400);
    expect(keys[0]).toBe('a50:0:0');
    expect(keys.at(-1)).toBe('a449:0:0');
  });

  it('recognise their stored shape', () => {
    expect(isPlayCountsState({ counts: { 'a:0:0': 1 } })).toBe(true);
    expect(isPlayCountsState({ counts: { 'a:0:0': 'many' } })).toBe(false);
    expect(isPlayCountsState({})).toBe(false);
    expect(isPlayCountsState(null)).toBe(false);
  });
});
