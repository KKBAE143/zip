import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from app.core.database import SessionLocal
from app.models.document import Document, DocumentStatus, Job, JobStatus

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pipeline")
_active_jobs: set[str] = set()
_lock = threading.Lock()


def _run_pipeline_job(document_id: str, job_id: str) -> None:
    from app.services.manuscript_pipeline import run_pipeline

    db = SessionLocal()
    try:
        run_pipeline(document_id, job_id, db)
    except Exception as exc:
        logger.exception("Pipeline failed for document %s job %s: %s", document_id, job_id, exc)
        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            job = db.query(Job).filter(Job.id == job_id).first()
            if document:
                document.status = DocumentStatus.failed
                document.error_log = str(exc)
            if job:
                job.status = JobStatus.failed
                job.error_log = str(exc)
            db.commit()
        except Exception:
            logger.exception("Failed to update error state for document %s", document_id)
    finally:
        db.close()
        with _lock:
            _active_jobs.discard(document_id)


def submit_pipeline_job(document_id: str, job_id: str) -> bool:
    with _lock:
        if document_id in _active_jobs:
            logger.warning("Pipeline job for document %s is already running; skipping duplicate submission", document_id)
            return False
        _active_jobs.add(document_id)

    _executor.submit(_run_pipeline_job, document_id, job_id)
    logger.info("Submitted pipeline job for document %s job %s", document_id, job_id)
    return True


def _run_rerun_chunk_job(document_id: str, chunk_id: str, stage_key: str) -> None:
    from app.services.manuscript_pipeline import rerun_chunk

    db = SessionLocal()
    try:
        rerun_chunk(document_id, chunk_id, db, stage_key)
    except Exception as exc:
        logger.exception("Rerun chunk failed for document %s chunk %s: %s", document_id, chunk_id, exc)
    finally:
        db.close()


def submit_rerun_chunk_job(document_id: str, chunk_id: str, stage_key: str = "extract") -> None:
    _executor.submit(_run_rerun_chunk_job, document_id, chunk_id, stage_key)
    logger.info("Submitted rerun chunk job for document %s chunk %s stage %s", document_id, chunk_id, stage_key)
