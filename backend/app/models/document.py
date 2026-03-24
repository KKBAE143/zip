import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class SplitMode(str, enum.Enum):
    pages = "pages"
    chapters = "chapters"
    hybrid = "hybrid"


class DocumentStatus(str, enum.Enum):
    uploaded = "UPLOADED"
    inspected = "INSPECTED"
    planned = "PLANNED"
    queued = "QUEUED"
    processing = "PROCESSING"
    parts_ready = "PARTS_READY"
    merge_ready = "MERGE_READY"
    merged = "MERGED"
    archived = "ARCHIVED"
    ready = "READY"
    failed = "FAILED"


class JobStatus(str, enum.Enum):
    pending = "PENDING"
    in_progress = "IN_PROGRESS"
    completed = "COMPLETED"
    failed = "FAILED"


class PartStatus(str, enum.Enum):
    pending = "PENDING"
    generated = "GENERATED"
    failed = "FAILED"


class ChunkStatus(str, enum.Enum):
    pending = "PENDING"
    queued = "QUEUED"
    processing = "PROCESSING"
    completed = "COMPLETED"
    failed = "FAILED"
    cancelled = "CANCELLED"


class ArtifactType(str, enum.Enum):
    source_pdf = "SOURCE_PDF"
    chunk_text = "CHUNK_TEXT"
    cleaned_text = "CLEANED_TEXT"
    manifest = "MANIFEST"
    docx_part = "DOCX_PART"
    merged_docx = "MERGED_DOCX"
    appendix = "APPENDIX"
    log = "LOG"


class MergeStatus(str, enum.Enum):
    pending = "PENDING"
    completed = "COMPLETED"
    failed = "FAILED"


class ChunkStageStatus(str, enum.Enum):
    pending = "PENDING"
    processing = "PROCESSING"
    completed = "COMPLETED"
    failed = "FAILED"


class Document(Base):
    __tablename__ = "documents"

    id = Column(String, primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String, index=True, nullable=False, default="anonymous")
    filename = Column(String, nullable=False)
    local_storage_path = Column(String, nullable=False)
    storage_root = Column(String, nullable=True)
    page_count = Column(Integer, nullable=True)
    status = Column(Enum(DocumentStatus), default=DocumentStatus.uploaded, nullable=False)
    manifest_path = Column(String, nullable=True)
    merged_docx_path = Column(String, nullable=True)
    error_log = Column(Text, nullable=True)
    finalize_in_progress = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    config = relationship("DocumentConfig", back_populates="document", uselist=False, cascade="all, delete-orphan")
    jobs = relationship("Job", back_populates="document", cascade="all, delete-orphan", order_by="Job.created_at.desc()")
    parts = relationship("ExportPart", back_populates="document", cascade="all, delete-orphan", order_by="ExportPart.part_number.asc()")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan", order_by="Chunk.chunk_index.asc()")
    artifacts = relationship("Artifact", back_populates="document", cascade="all, delete-orphan", order_by="Artifact.created_at.asc()")
    events = relationship("ProjectEventLog", back_populates="document", cascade="all, delete-orphan", order_by="ProjectEventLog.created_at.asc()")
    merge_jobs = relationship("MergeJob", back_populates="document", cascade="all, delete-orphan", order_by="MergeJob.created_at.desc()")


class DocumentConfig(Base):
    __tablename__ = "document_configs"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, nullable=False)
    book_title = Column(String, nullable=False, default="Untitled Manuscript")
    split_mode = Column(Enum(SplitMode), default=SplitMode.pages, nullable=False)
    pages_per_docx = Column(Integer, default=200, nullable=False)
    start_page = Column(Integer, default=1, nullable=False)
    end_page = Column(Integer, default=10000, nullable=False)
    keep_page_markers = Column(Boolean, default=True, nullable=False)
    generate_appendix_reference = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="config")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    stage = Column(Integer, default=1, nullable=False)
    stage_key = Column(String, default="queued", nullable=False)
    stage_name = Column(String, default="Queued", nullable=False)
    progress_percent = Column(Float, default=0.0, nullable=False)
    progress_message = Column(String, nullable=True)
    status = Column(Enum(JobStatus), default=JobStatus.pending, nullable=False)
    celery_task_id = Column(String, nullable=True)
    error_log = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    document = relationship("Document", back_populates="jobs")
    export_parts = relationship("ExportPart", back_populates="job", cascade="all, delete-orphan", order_by="ExportPart.part_number.asc()")


class ExportPart(Base):
    __tablename__ = "export_parts"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(String, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    part_number = Column(Integer, nullable=False)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    page_count = Column(Integer, nullable=True)
    local_docx_path = Column(String, nullable=False)
    filename = Column(String, nullable=False)
    status = Column(Enum(PartStatus), default=PartStatus.generated, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="parts")
    job = relationship("Job", back_populates="export_parts")


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    page_start = Column(Integer, nullable=False)
    page_end = Column(Integer, nullable=False)
    page_count = Column(Integer, nullable=False)
    status = Column(Enum(ChunkStatus), default=ChunkStatus.pending, nullable=False)
    current_stage = Column(String, default="planned", nullable=False)
    retry_count = Column(Integer, default=0, nullable=False)
    progress_percent = Column(Float, default=0.0, nullable=False)
    error_log = Column(Text, nullable=True)
    raw_text_path = Column(String, nullable=True)
    cleaned_text_path = Column(String, nullable=True)
    output_part_path = Column(String, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="chunks")
    stage_runs = relationship("ChunkStageRun", back_populates="chunk", cascade="all, delete-orphan", order_by="ChunkStageRun.created_at.asc()")


class Artifact(Base):
    __tablename__ = "artifacts"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id = Column(String, ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True, index=True)
    artifact_type = Column(Enum(ArtifactType), nullable=False)
    label = Column(String, nullable=False)
    path = Column(String, nullable=False)
    size_bytes = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="artifacts")


class ProjectEventLog(Base):
    __tablename__ = "project_event_logs"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(String, default="INFO", nullable=False)
    event_type = Column(String, default="system", nullable=False)
    message = Column(Text, nullable=False)
    stage_key = Column(String, nullable=True)
    chunk_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    document = relationship("Document", back_populates="events")


class MergeJob(Base):
    __tablename__ = "merge_jobs"

    id = Column(String, primary_key=True, default=generate_uuid)
    document_id = Column(String, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(Enum(MergeStatus), default=MergeStatus.pending, nullable=False)
    output_path = Column(String, nullable=True)
    part_count = Column(Integer, default=0, nullable=False)
    validation_report = Column(Text, nullable=True)
    error_log = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    document = relationship("Document", back_populates="merge_jobs")


class ChunkStageRun(Base):
    __tablename__ = "chunk_stage_runs"

    id = Column(String, primary_key=True, default=generate_uuid)
    chunk_id = Column(String, ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    stage_key = Column(String, nullable=False)
    stage_name = Column(String, nullable=False)
    status = Column(Enum(ChunkStageStatus), default=ChunkStageStatus.pending, nullable=False)
    message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    chunk = relationship("Chunk", back_populates="stage_runs")
