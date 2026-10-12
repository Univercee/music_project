import { describe, expect, it } from 'vitest';

import { checkOf, lastPart, NO_COURSE, pageOf, standsAlone, studioOf, testOf } from './address';

describe('addresses of content', () => {
  const course = 'anna/solfeggio';
  const lesson = 'anna/solfeggio/intervals';
  const alone = `anna/${NO_COURSE}/intervals`;

  it('are the paths of their pages', () => {
    expect(pageOf(course)).toBe('/anna/solfeggio');
    expect(pageOf(lesson)).toBe('/anna/solfeggio/intervals');
    expect(pageOf(alone)).toBe('/anna/-/intervals');
    expect(testOf(lesson)).toBe('/anna/solfeggio/intervals/test');
    expect(testOf(alone)).toBe('/anna/-/intervals/test');
  });

  it('put a topic under its course, since a lesson can have the same name', () => {
    expect(checkOf('anna/solfeggio/intervals')).toBe('/anna/solfeggio/topics/intervals/check');
  });

  it('are edited under /studio, at the same address', () => {
    expect(studioOf(course)).toBe('/studio/anna/solfeggio');
    expect(studioOf(alone)).toBe('/studio/anna/-/intervals');
  });

  it('end with the name the thing has inside its course', () => {
    expect([course, lesson, alone].map(lastPart)).toEqual(['solfeggio', 'intervals', 'intervals']);
  });

  it('tell a lesson that stands alone by the dash where its course would be', () => {
    expect(standsAlone(alone)).toBe(true);
    expect(standsAlone(lesson)).toBe(false);
  });
});
