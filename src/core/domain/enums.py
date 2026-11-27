from enum import Enum


class ProjectStatus(str, Enum):
    CREATED = "created"
    INGESTED = "ingested"
    TRANSCRIBED = "transcribed"
    ANALYZED = "analyzed"
    REVIEWED = "reviewed"
    RENDERED = "rendered"
    FAILED = "failed"


class InputType(str, Enum):
    YOUTUBE_URL = "youtube_url"
    LOCAL_FILE = "local_file"


class CandidateStatus(str, Enum):
    SUGGESTED = "suggested"
    APPROVED = "approved"
    REJECTED = "rejected"
    RENDERED = "rendered"


class RenderStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class OutputFormat(str, Enum):
    VERTICAL_9_16 = "9:16"
    HORIZONTAL_16_9 = "16:9"
