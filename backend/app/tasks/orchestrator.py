from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.models.document import Document, DocumentStatus, Job, JobStatus
from app.services.manuscript_pipeline import finalize_pipeline, initialize_pipeline_fanout, process_single_chunk


@celery_app.task(bind=True)
def start_document_pipeline(self, document_id: str, job_id: str):
    db = SessionLocal()
    try:
        chunk_ids = initialize_pipeline_fanout(document_id, job_id, db)
        for chunk_id in chunk_ids:
            process_chunk_task.delay(document_id, job_id, chunk_id)
        return {"status": "queued", "document_id": document_id, "job_id": job_id, "chunk_count": len(chunk_ids)}
    except Exception as exc:
        document = db.query(Document).filter(Document.id == document_id).first()
        job = db.query(Job).filter(Job.id == job_id).first()
        if document:
            document.status = DocumentStatus.failed
            document.error_log = str(exc)
        if job:
            job.status = JobStatus.failed
            job.error_log = str(exc)
        db.commit()
        raise exc
    finally:
        db.close()


@celery_app.task(bind=True)
def process_chunk_task(self, document_id: str, job_id: str, chunk_id: str):
    db = SessionLocal()
    try:
        result = process_single_chunk(document_id, chunk_id, db)
        finalize_pipeline_task.delay(document_id, job_id)
        return result
    except Exception as exc:
        job = db.query(Job).filter(Job.id == job_id).first()
        if job:
            job.status = JobStatus.failed
            job.error_log = str(exc)
            db.commit()
        raise exc
    finally:
        db.close()


@celery_app.task(bind=True)
def finalize_pipeline_task(self, document_id: str, job_id: str):
    db = SessionLocal()
    try:
        return finalize_pipeline(document_id, job_id, db)
    except Exception as exc:
        job = db.query(Job).filter(Job.id == job_id).first()
        document = db.query(Document).filter(Document.id == document_id).first()
        if job:
            job.status = JobStatus.failed
            job.error_log = str(exc)
        if document:
            document.status = DocumentStatus.failed
            document.error_log = str(exc)
        db.commit()
        raise exc
    finally:
        db.close()
