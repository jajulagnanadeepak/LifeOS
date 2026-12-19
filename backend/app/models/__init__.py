"""Import every model so Alembic autogenerate and metadata.create_all see them."""

from app.models.activity import AuditLog, Notification, NotificationDelivery
from app.models.ai import AIConversation, AIMessage
from app.models.auth import PasswordResetToken, RefreshToken
from app.models.automation import Automation, AutomationRun, BriefingDismissal, RestoreJob
from app.models.finance import Budget, FinanceCategory, Subscription
from app.models.knowledge import Bookmark, Document, DocumentText, KnowledgeChunk
from app.models.learning import (
    Interview,
    InterviewQuestion,
    JobApplication,
    LearningGoal,
    PracticeRecord,
    QuestionPracticeLog,
    Resume,
    Skill,
    StudyPlan,
    StudySession,
)
from app.models.planning import CalendarEvent
from app.models.productivity import Expense, FocusSession, Note, Project, Reminder, Task, Transaction
from app.models.user import User, UserPreferences, UserSettings

__all__ = [
    "AIConversation",
    "AIMessage",
    "AuditLog",
    "Automation",
    "AutomationRun",
    "Bookmark",
    "BriefingDismissal",
    "Budget",
    "CalendarEvent",
    "Document",
    "DocumentText",
    "Expense",
    "FinanceCategory",
    "FocusSession",
    "Interview",
    "InterviewQuestion",
    "JobApplication",
    "KnowledgeChunk",
    "LearningGoal",
    "Note",
    "Notification",
    "NotificationDelivery",
    "PasswordResetToken",
    "PracticeRecord",
    "Project",
    "QuestionPracticeLog",
    "RefreshToken",
    "Reminder",
    "RestoreJob",
    "Resume",
    "Skill",
    "StudyPlan",
    "StudySession",
    "Subscription",
    "Task",
    "Transaction",
    "User",
    "UserPreferences",
    "UserSettings",
]
