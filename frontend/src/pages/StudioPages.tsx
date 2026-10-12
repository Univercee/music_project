/**
 * The studio: `/studio` and below. Loaded on demand, for teachers only.
 *
 * This is the way in for the router, which loads all of it as one chunk; the pages
 * themselves are in `studio/`.
 */
export {
  CourseLayout,
  CoursePage,
  LessonPage,
  NewLessonPage,
  NewTopicPage,
  TopicPage,
} from './studio/CoursePages';
export { NewStandaloneLessonPage, StandaloneLessonPage } from './studio/StandaloneLessonPages';
export { StudioPage } from './studio/StudioPage';
