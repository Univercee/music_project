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
export type AttemptSummary = Schemas['AttemptSummaryOut'];
export type HistoryPage = Schemas['HistoryPageOut'];

export type CourseOut = Schemas['CourseOut'];
export type CatalogItem = Schemas['CatalogItemOut'];
export type CatalogPage = Schemas['CatalogPageOut'];
export type TopicOut = Schemas['TopicOut'];
export type LessonSummary = Schemas['LessonSummary'];
export type LessonOut = Schemas['LessonOut'];
export type TheoryStep = Schemas['TheoryStepOut'];
export type Block = TheoryStep['blocks'][number];

export type ProgressOut = Schemas['ProgressOut'];
export type LessonProgress = Schemas['LessonProgressOut'];
export type TopicProgress = Schemas['TopicProgressOut'];

export type Glossary = Schemas['Glossary'];
/** Without `roles`: the role as a list, kept by the API for clients of the previous release. */
export type UserOut = Omit<Schemas['UserOut'], 'roles'>;
export type UserPatch = Schemas['UserPatch'];
export type SessionOut = Omit<Schemas['SessionOut'], 'user'> & { user: UserOut };
export type RegisteredOut = Schemas['RegisteredOut'];
export type VerificationOut = Schemas['VerificationOut'];
export type VerifyEmailIn = Schemas['VerifyEmailIn'];
export type VerifiedOut = { session: SessionOut | null };
export type Role = UserOut['role'];
export type Permission = UserOut['permissions'][number];
export type AccountOut = Schemas['AccountOut'];
export type AccountPageOut = Schemas['AccountPageOut'];
export type AccountIn = Schemas['AccountIn'];
export type AssignableRole = AccountIn['role'];
export type AuditEventOut = Schemas['AuditEventOut'];
export type AuditPageOut = Schemas['AuditPageOut'];
export type ConfirmIn = Schemas['ConfirmIn'];
export type ConfirmedOut = Schemas['ConfirmedOut'];
export type PasswordChangeIn = Schemas['PasswordChangeIn'];
export type PasswordResetConfirmIn = Schemas['PasswordResetConfirmIn'];
export type SecondFactorSetupOut = Schemas['SecondFactorSetupOut'];
export type RecoveryCodesOut = Schemas['RecoveryCodesOut'];
export type RegisterIn = Schemas['RegisterIn'];
export type HandleOut = Schemas['HandleOut'];
export type LoginIn = Schemas['LoginIn'];
export type GuestIn = Schemas['GuestIn'];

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
export type StandaloneLessonOut = Schemas['StandaloneLessonOut'];
export type Publication = Schemas['PublicationOut'];
export type PublicationIn = Schemas['PublicationIn'];
export type StudioOut = Schemas['StudioOut'];
export type StudioItem = Schemas['StudioItemOut'];
export type NewCourseIn = Schemas['NewCourseIn'];
export type ExerciseTypes = Schemas['ExerciseTypesOut'];
export type PreviewIn = Schemas['PreviewIn'];
export type PreviewOut = Schemas['PreviewOut'];

// ---- teaching: invitations, students and teachers, shared content
export type Invite = Schemas['InviteOut'];
export type InvitePreview = Schemas['InvitePreviewOut'];
export type Student = Schemas['StudentOut'];
export type Teacher = Schemas['TeacherOut'];
export type Grants = Schemas['GrantsOut'];

// ---- results sent to teachers
export type AttemptSubmissions = Schemas['AttemptSubmissionsOut'];
export type Sent = Schemas['SentOut'];
export type InboxItem = Schemas['InboxItemOut'];
export type InboxPage = Schemas['InboxPageOut'];
export type InboxDetail = Schemas['InboxDetailOut'];
export type ReviewIn = Schemas['ReviewIn'];

// ---- the documentation inside the application
export type HelpIndex = Schemas['HelpIndexOut'];
export type HelpArticle = Schemas['ArticleOut'];
export type SeoSettings = Schemas['SeoSettingsOut'];
export type SeoSettingsIn = Schemas['SeoSettingsIn'];
export type HelpArticleIn = Schemas['ArticleIn'];
export type HelpAudience = HelpArticle['audience'];

// ---- moderation (admins)
export type ModerationCase = Schemas['CaseOut'];
export type CasePage = Schemas['CasePageOut'];
export type CaseIn = Schemas['CaseIn'];
export type ModerationTargetKind = CaseIn['targetKind'];

export type FeedbackIn = Schemas['FeedbackIn'];
export type FeedbackKind = FeedbackIn['kind'];
export type FeedbackSent = Schemas['FeedbackSentOut'];
export type FeedbackItem = Schemas['FeedbackItemOut'];
export type FeedbackPage = Schemas['FeedbackPageOut'];
export type ModeratedUser = Schemas['ModeratedUserOut'];
export type ModeratedUserPage = Schemas['ModeratedUserPageOut'];
