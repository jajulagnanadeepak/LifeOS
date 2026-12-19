/** Resource hooks for every Phase 2 collection. */
import { makeResource } from "@/lib/resource";
import type {
  Automation,
  Bookmark,
  CalendarEvent,
  Conversation,
  DocumentItem,
  Interview,
  InterviewQuestion,
  JobApplication,
  LearningGoal,
  Note,
  PracticeRecord,
  Project,
  Resume,
  Skill,
  StudyPlan,
  StudySession,
  Subscription,
  Task,
  Transaction,
} from "@/types/api";

export const tasksRes = makeResource<Task>("/tasks", "tasks", { label: "Task", related: [["projects"], ["calendar"]] });
export const projectsRes = makeResource<Project>("/projects", "projects", { label: "Project", list: "array" });
export const eventsRes = makeResource<CalendarEvent>("/events", "events", { label: "Event", related: [["calendar"]] });
export const notesRes = makeResource<Note>("/notes", "notes", { label: "Note" });
export const bookmarksRes = makeResource<Bookmark>("/bookmarks", "bookmarks", { label: "Bookmark" });
export const documentsRes = makeResource<DocumentItem>("/documents", "documents", { label: "Document", related: [["document-storage"]] });
export const skillsRes = makeResource<Skill>("/learning/skills", "skills", { label: "Skill", related: [["learning-overview"]] });
export const goalsRes = makeResource<LearningGoal>("/learning/goals", "goals", { label: "Goal", related: [["learning-overview"]] });
export const plansRes = makeResource<StudyPlan>("/learning/plans", "plans", { label: "Study plan", list: "array", related: [["sessions"], ["learning-overview"]] });
export const sessionsRes = makeResource<StudySession>("/learning/sessions", "sessions", { label: "Study session", related: [["plans"], ["learning-overview"]] });
export const practiceRes = makeResource<PracticeRecord>("/learning/practice", "practice", { label: "Practice record", related: [["learning-overview"]] });
export const resumesRes = makeResource<Resume>("/career/resumes", "resumes", { label: "Resume" });
export const applicationsRes = makeResource<JobApplication>("/career/applications", "applications", { label: "Application", related: [["career-overview"]] });
export const interviewsRes = makeResource<Interview>("/career/interviews", "interviews", { label: "Interview", related: [["career-overview"]] });
export const questionsRes = makeResource<InterviewQuestion>("/career/questions", "questions", { label: "Question", related: [["career-overview"]] });
export const transactionsRes = makeResource<Transaction>("/finance/transactions", "transactions", { label: "Transaction", related: [["finance"], ["expenses"]] });
export const subscriptionsRes = makeResource<Subscription>("/finance/subscriptions", "subscriptions", { label: "Subscription", related: [["finance"]] });
export const automationsRes = makeResource<Automation>("/automations", "automations", { label: "Automation", list: "array" });
export const conversationsRes = makeResource<Conversation>("/ai/conversations", "conversations", { label: "Conversation", list: "array" });
