/**
 * Friendly names for the generated API types. Nothing is declared by hand here:
 * the backend's Pydantic models are the source of truth (`pnpm gen:api`).
 */
import type { components } from './generated/schema';

type Schemas = components['schemas'];

export type Score = Schemas['Score'];
export type ScoreNote = Schemas['ScoreNote'];
export type RhythmValue = Schemas['RhythmValue'];
export type Duration = RhythmValue['dur'];
export type AudioSpec = Schemas['AudioSpec'];

export type PublicExercise = Schemas['PublicExercise'];
export type Stimulus = Schemas['NotationStimulus'] | Schemas['AudioStimulus'];
export type ChoiceResponseSpec = Schemas['ChoiceResponse'];
export type StaffResponseSpec = Schemas['StaffResponse'];
export type KeyboardResponseSpec = Schemas['KeyboardResponse'];
export type TapResponseSpec = Schemas['TapResponse'];
export type RhythmBuilderResponseSpec = Schemas['RhythmBuilderResponse'];
export type ResponseSpec = PublicExercise['response'];

export type ChoiceAnswer = Schemas['ChoiceAnswer'];
export type NotesAnswer = Schemas['NotesAnswer'];
export type OnsetsAnswer = Schemas['OnsetsAnswer'];
export type RhythmAnswer = Schemas['RhythmAnswer'];
export type Answer = Schemas['AnswerIn']['answer'];
export type ItemResult = Schemas['ItemResult'];

export type AttemptOut = Schemas['AttemptOut'];
export type AttemptItem = Schemas['AttemptItemOut'];
export type AttemptKind = AttemptOut['kind'];
export type AnswerOut = Schemas['AnswerOut'];

export type CourseOut = Schemas['CourseOut'];
export type TopicOut = Schemas['TopicOut'];
export type LessonSummary = Schemas['LessonSummary'];
export type LessonOut = Schemas['LessonOut'];
export type StepOut = LessonOut['steps'][number];
export type TheoryStep = Schemas['TheoryStepOut'];
export type PracticeStep = Schemas['PracticeStepOut'];
export type Block = TheoryStep['blocks'][number];

export type ProgressOut = Schemas['ProgressOut'];
export type LessonProgress = Schemas['LessonProgressOut'];
export type TopicProgress = Schemas['TopicProgressOut'];

export type Glossary = Schemas['Glossary'];
export type UserOut = Schemas['UserOut'];
export type UserPatch = Schemas['UserPatch'];
export type SessionOut = Schemas['SessionOut'];
export type SetupOut = Schemas['SetupOut'];
export type RegisterIn = Schemas['RegisterIn'];
export type LoginIn = Schemas['LoginIn'];

// ---- content editor (admins). A draft is a content document with its texts inlined.
export type LocalizedText = Schemas['LocalizedText'];
export type DraftCourse = Schemas['DraftCourse'];
export type DraftTopic = Schemas['DraftTopic'];
export type DraftLesson = Schemas['DraftLesson'];
export type DraftStep = DraftLesson['steps'][number];
export type DraftTheoryStep = Schemas['DraftTheoryStep'];
export type DraftPracticeStep = Schemas['DraftPracticeStep'];
export type DraftBlock = DraftTheoryStep['blocks'][number];
export type DraftAssessment = Schemas['DraftAssessment'];
export type DraftItemSource = Schemas['DraftItemSource'];
export type ContentTree = Schemas['ContentTreeOut'];
export type TopicNode = Schemas['TopicNode'];
export type EditorTemplates = Schemas['TemplatesOut'];
export type EditorProblem = Schemas['ProblemOut'];
export type SaveOut = Schemas['SaveOut'];
export type CourseDraftOut = Schemas['CourseDraftOut'];
export type TopicDraftOut = Schemas['TopicDraftOut'];
export type LessonDraftOut = Schemas['LessonDraftOut'];
