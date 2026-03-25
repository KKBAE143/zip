import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import fitz
from docx import Document as DocxDocument
from docxcompose.composer import Composer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import (
    Artifact,
    ArtifactType,
    Chunk,
    ChunkStageRun,
    ChunkStageStatus,
    ChunkStatus,
    Document,
    DocumentConfig,
    DocumentStatus,
    ExportPart,
    Job,
    JobStatus,
    MergeJob,
    MergeStatus,
    PartStatus,
    ProjectEventLog,
    SplitMode,
)

ROOT_DIR = Path(settings.PROJECT_ROOT)
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from pdf_to_clean_docx import (  # noqa: E402
    PageRecord,
    build_docx_part,
    clean_page_text,
    content_items_to_dict,
    content_items_to_plain_text,
    extract_page_rich,
    write_manifest,
)


STAGES = [
    (1, "queued", "Queued"),
    (2, "inspect", "Inspecting PDF"),
    (3, "plan", "Planning Chunks"),
    (4, "extract", "Extracting Pages"),
    (5, "clean_pass_1", "Cleanup Pass 1"),
    (6, "clean_pass_2", "Cleanup Pass 2"),
    (7, "final_normalize", "Final Normalize"),
    (8, "part_generate", "Generating DOCX Parts"),
    (9, "appendix_extract", "Appendix Extraction"),
    (10, "merge_prep", "Merge Preparation"),
    (11, "completed", "Completed"),
]


def get_project_dir(document_id: str) -> Path:
    project_dir = Path(settings.PROJECTS_DIR) / document_id
    project_dir.mkdir(parents=True, exist_ok=True)
    return project_dir


def get_outputs_dir(document_id: str) -> Path:
    output_dir = get_project_dir(document_id) / "parts"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def get_chunks_dir(document_id: str) -> Path:
    path = get_project_dir(document_id) / "chunks"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_manifests_dir(document_id: str) -> Path:
    path = get_project_dir(document_id) / "manifests"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_logs_dir(document_id: str) -> Path:
    path = get_project_dir(document_id) / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_merge_dir(document_id: str) -> Path:
    path = get_project_dir(document_id) / "merge"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_appendix_path(document_id: str) -> Path:
    return get_merge_dir(document_id) / "appendix_reference.docx"


def log_event(db: Session, document_id: str, message: str, *, level: str = "INFO", event_type: str = "pipeline", stage_key: Optional[str] = None, chunk_id: Optional[str] = None) -> None:
    db.add(
        ProjectEventLog(
            document_id=document_id,
            level=level,
            event_type=event_type,
            message=message,
            stage_key=stage_key,
            chunk_id=chunk_id,
        )
    )
    db.commit()


def register_artifact(db: Session, document_id: str, artifact_type: ArtifactType, label: str, path: Path, chunk_id: Optional[str] = None) -> Artifact:
    artifact = Artifact(
        document_id=document_id,
        chunk_id=chunk_id,
        artifact_type=artifact_type,
        label=label,
        path=str(path),
        size_bytes=path.stat().st_size if path.exists() else None,
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact


def create_chunk_stage_run(db: Session, chunk: Chunk, stage_key: str, stage_name: str, *, status: ChunkStageStatus = ChunkStageStatus.processing, message: Optional[str] = None) -> ChunkStageRun:
    stage_run = ChunkStageRun(
        chunk_id=chunk.id,
        stage_key=stage_key,
        stage_name=stage_name,
        status=status,
        message=message,
        retry_count=chunk.retry_count or 0,
        started_at=datetime.utcnow(),
    )
    db.add(stage_run)
    db.commit()
    db.refresh(stage_run)
    return stage_run


def finish_chunk_stage_run(db: Session, stage_run: ChunkStageRun, *, status: ChunkStageStatus, message: Optional[str] = None) -> None:
    stage_run.status = status
    stage_run.message = message or stage_run.message
    stage_run.finished_at = datetime.utcnow()
    db.commit()


def inspect_pdf(file_path: str) -> Dict[str, Any]:
    pdf = fitz.open(file_path)
    try:
        metadata = pdf.metadata or {}
        return {
            "page_count": len(pdf),
            "title": metadata.get("title") or "",
            "author": metadata.get("author") or "",
            "subject": metadata.get("subject") or "",
        }
    finally:
        pdf.close()


def update_job(
    db: Session,
    job: Job,
    *,
    stage: int,
    stage_key: str,
    stage_name: str,
    progress: float,
    message: Optional[str] = None,
    status: Optional[JobStatus] = None,
) -> None:
    job.stage = stage
    job.stage_key = stage_key
    job.stage_name = stage_name
    job.progress_percent = max(0.0, min(progress, 100.0))
    job.progress_message = message
    if status is not None:
        job.status = status
    db.commit()


def run_pipeline(document_id: str, job_id: str, db: Session) -> Dict[str, Any]:
    document = db.query(Document).filter(Document.id == document_id).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    config = db.query(DocumentConfig).filter(DocumentConfig.document_id == document_id).first()

    if not document or not job or not config:
        raise ValueError("Document, job, or config not found")

    project_dir = get_project_dir(document_id)
    outputs_dir = get_outputs_dir(document_id)
    chunks_dir = get_chunks_dir(document_id)
    manifests_dir = get_manifests_dir(document_id)
    logs_dir = get_logs_dir(document_id)
    get_merge_dir(document_id)
    document.storage_root = str(project_dir)
    document.status = DocumentStatus.processing
    job.status = JobStatus.in_progress
    db.commit()
    log_event(db, document_id, f"Job {job_id} started", stage_key="queued")

    update_job(db, job, stage=2, stage_key="inspect", stage_name="Inspecting PDF", progress=5.0, message="Reading PDF metadata")

    pdf = fitz.open(document.local_storage_path)
    total_pages = len(pdf)
    document.page_count = total_pages
    document.status = DocumentStatus.inspected
    db.commit()
    log_event(db, document_id, f"PDF inspected: {total_pages} pages", stage_key="inspect")

    start_page = max(1, config.start_page)
    end_page = min(total_pages, config.end_page)

    update_job(db, job, stage=3, stage_key="plan", stage_name="Planning Chunks", progress=10.0, message=f"Planning chunks for pages {start_page}-{end_page}")

    for existing in db.query(ExportPart).filter(ExportPart.document_id == document_id).all():
        db.delete(existing)
    for existing in db.query(Chunk).filter(Chunk.document_id == document_id).all():
        db.delete(existing)
    for existing in db.query(Artifact).filter(Artifact.document_id == document_id).all():
        db.delete(existing)
    for existing in db.query(ProjectEventLog).filter(ProjectEventLog.document_id == document_id).all():
        db.delete(existing)
    db.commit()
    log_event(db, document_id, "Chunk planning started", stage_key="plan")

    chunk_ranges = []
    if config.split_mode in (SplitMode.chapters, SplitMode.hybrid):
        from app.services.chapter_detector import check_table_safety, detect_chapter_boundaries, group_chapters_into_chunks

        boundaries = detect_chapter_boundaries(pdf, start_page, end_page)
        chapter_boundary_pages = {b.page for b in boundaries}
        chapter_groups = group_chapters_into_chunks(boundaries, start_page, end_page, config.pages_per_docx)
        split_points = [grp[0] for grp in chapter_groups[1:]]
        intra_splits = [sp for sp in split_points if sp not in chapter_boundary_pages]
        adjusted_intra = check_table_safety(pdf, intra_splits, chapter_boundary_pages)
        intra_map = dict(zip(intra_splits, adjusted_intra))
        adjusted_splits = [intra_map.get(sp, sp) for sp in split_points]
        if len(adjusted_splits) == len(chapter_groups) - 1:
            rebuilt = []
            for i, (cs, ce, ct) in enumerate(chapter_groups):
                if i == 0:
                    new_start = cs
                else:
                    new_start = adjusted_splits[i - 1]
                if i < len(chapter_groups) - 1:
                    new_end = adjusted_splits[i] - 1
                else:
                    new_end = ce
                new_start = max(new_start, start_page)
                new_end = min(new_end, end_page)
                if new_start <= new_end:
                    rebuilt.append((new_start, new_end, ct))
            chapter_groups = rebuilt
        chunk_index = 1
        for ch_start, ch_end, ch_title in chapter_groups:
            if ch_start > ch_end or ch_start > end_page:
                continue
            chunk = Chunk(
                document_id=document_id,
                chunk_index=chunk_index,
                page_start=ch_start,
                page_end=ch_end,
                page_count=ch_end - ch_start + 1,
                status=ChunkStatus.queued,
                current_stage="planned",
                chapter_title=ch_title or None,
            )
            db.add(chunk)
            db.commit()
            db.refresh(chunk)
            chunk_ranges.append(chunk)
            chunk_index += 1
    else:
        page_cursor = start_page
        chunk_index = 1
        while page_cursor <= end_page:
            chunk_end = min(end_page, page_cursor + config.pages_per_docx - 1)
            chunk = Chunk(
                document_id=document_id,
                chunk_index=chunk_index,
                page_start=page_cursor,
                page_end=chunk_end,
                page_count=chunk_end - page_cursor + 1,
                status=ChunkStatus.queued,
                current_stage="planned",
            )
            db.add(chunk)
            db.commit()
            db.refresh(chunk)
            chunk_ranges.append(chunk)
            chunk_index += 1
            page_cursor = chunk_end + 1

    document.status = DocumentStatus.planned
    db.commit()
    log_event(db, document_id, f"Planned {len(chunk_ranges)} chunks", stage_key="plan")

    page_records = []
    created_parts = []

    total_to_process = max(1, end_page - start_page + 1)

    for chunk in chunk_ranges:
        chunk.status = ChunkStatus.processing
        chunk.current_stage = "extract"
        chunk.started_at = datetime.utcnow()
        db.commit()
        log_event(db, document_id, f"Processing chunk {chunk.chunk_index} ({chunk.page_start}-{chunk.page_end})", stage_key="extract", chunk_id=chunk.id)
        extract_run = create_chunk_stage_run(db, chunk, "extract", "Extract Pages", message="Reading PDF pages")

        raw_lines = []
        cleaned_pages = []
        rich_pages = []
        for source_page in range(chunk.page_start, chunk.page_end + 1):
            raw_text = pdf[source_page - 1].get_text("text")
            raw_lines.append(f"===== PAGE {source_page} =====\n{raw_text}")
            items = extract_page_rich(pdf[source_page - 1])
            plain = content_items_to_plain_text(items)
            cleaned = clean_page_text(raw_text)
            keep = bool(plain.strip()) or bool(cleaned.strip())
            page_records.append(PageRecord(source_page=source_page, cleaned_char_count=len(plain), kept=keep))
            if keep:
                cleaned_pages.append((source_page, cleaned))
                rich_pages.append((source_page, items))

        raw_path = chunks_dir / f"chunk_{chunk.chunk_index:04d}_raw.txt"
        raw_path.write_text("\n\n".join(raw_lines), encoding="utf-8")
        chunk.raw_text_path = str(raw_path)
        register_artifact(db, document_id, ArtifactType.chunk_text, f"Chunk {chunk.chunk_index} raw text", raw_path, chunk.id)
        finish_chunk_stage_run(db, extract_run, status=ChunkStageStatus.completed, message="Raw extraction complete")

        update_job(
            db,
            job,
            stage=5,
            stage_key="clean_pass_1",
            stage_name="Cleanup Pass 1",
            progress=15.0 + ((chunk.chunk_index - 1) / max(1, len(chunk_ranges))) * 60.0,
            message=f"Cleanup pass 1 for chunk {chunk.chunk_index}/{len(chunk_ranges)}",
        )
        chunk.current_stage = "clean_pass_1"
        db.commit()
        clean1_run = create_chunk_stage_run(db, chunk, "clean_pass_1", "Cleanup Pass 1", message="Applying deterministic cleanup rules")

        cleaned_text = "\n\n".join(f"===== PAGE {page} =====\n{text}" for page, text in cleaned_pages)
        cleaned_path = chunks_dir / f"chunk_{chunk.chunk_index:04d}_cleaned.txt"
        cleaned_path.write_text(cleaned_text, encoding="utf-8")
        chunk.cleaned_text_path = str(cleaned_path)
        register_artifact(db, document_id, ArtifactType.cleaned_text, f"Chunk {chunk.chunk_index} cleaned text", cleaned_path, chunk.id)

        rich_data = [
            {"page": page, "items": content_items_to_dict(items)}
            for page, items in rich_pages
        ]
        rich_path = chunks_dir / f"chunk_{chunk.chunk_index:04d}_rich.json"
        rich_path.write_text(json.dumps(rich_data, ensure_ascii=False, indent=2), encoding="utf-8")
        register_artifact(db, document_id, ArtifactType.cleaned_text, f"Chunk {chunk.chunk_index} rich content JSON", rich_path, chunk.id)

        finish_chunk_stage_run(db, clean1_run, status=ChunkStageStatus.completed, message="Chunk text cleaned")

        chunk.current_stage = "clean_pass_2"
        db.commit()
        clean2_run = create_chunk_stage_run(db, chunk, "clean_pass_2", "Cleanup Pass 2", message="Second cleanup checkpoint")
        finish_chunk_stage_run(db, clean2_run, status=ChunkStageStatus.completed, message="Second cleanup pass complete")

        chunk.current_stage = "final_normalize"
        db.commit()
        normalize_run = create_chunk_stage_run(db, chunk, "final_normalize", "Final Normalize", message="Normalizing chunk output")
        finish_chunk_stage_run(db, normalize_run, status=ChunkStageStatus.completed, message="Normalization complete")

        update_job(
            db,
            job,
            stage=8,
            stage_key="part_generate",
            stage_name="Generating DOCX Parts",
            progress=25.0 + (chunk.chunk_index / max(1, len(chunk_ranges))) * 60.0,
            message=f"Generating DOCX part for chunk {chunk.chunk_index}/{len(chunk_ranges)}",
        )
        chunk.current_stage = "part_generate"
        db.commit()
        part_run = create_chunk_stage_run(db, chunk, "part_generate", "Generate DOCX Part", message="Building DOCX for chunk")

        export_part = _flush_part(
            db,
            document,
            job,
            outputs_dir,
            rich_pages if rich_pages else cleaned_pages,
            chunk.chunk_index,
            config.keep_page_markers,
        )
        created_parts.append(export_part)
        _assign_part_numbers(page_records, cleaned_pages, chunk.chunk_index)
        chunk.output_part_path = export_part.local_docx_path
        chunk.progress_percent = 100.0
        chunk.status = ChunkStatus.completed
        chunk.current_stage = "completed"
        chunk.finished_at = datetime.utcnow()
        db.commit()
        finish_chunk_stage_run(db, part_run, status=ChunkStageStatus.completed, message="DOCX part generated")
        log_event(db, document_id, f"Chunk {chunk.chunk_index} completed", stage_key="part_generate", chunk_id=chunk.id)

    pdf.close()

    update_job(db, job, stage=9, stage_key="appendix_extract", stage_name="Appendix Extraction", progress=92.0, message="Scanning parts for appendix/reference sections")
    appendix_path = extract_appendix_reference(document_id, db)

    update_job(db, job, stage=10, stage_key="merge_prep", stage_name="Merge Preparation", progress=95.0, message="Writing manifest and indexing outputs")
    manifest_path = manifests_dir / "manifest.json"
    write_manifest(
        records=page_records,
        output_dir=manifests_dir,
        input_pdf=document.filename,
        start_page=start_page,
        end_page=end_page,
        pages_per_docx=config.pages_per_docx,
    )
    document.manifest_path = str(manifest_path)
    register_artifact(db, document_id, ArtifactType.manifest, "Manifest JSON", manifest_path)
    if appendix_path is not None:
        register_artifact(db, document_id, ArtifactType.appendix, "Appendix Reference", appendix_path)

    from app.services.manuscript_assembler import create_export_profile_defaults
    create_export_profile_defaults(db, document, config)

    document.status = DocumentStatus.merge_ready
    document.error_log = None
    job.status = JobStatus.completed
    job.completed_at = datetime.utcnow()
    log_path = logs_dir / f"job_{job.id}.log"
    log_path.write_text("\n".join(event.message for event in db.query(ProjectEventLog).filter(ProjectEventLog.document_id == document_id).order_by(ProjectEventLog.created_at.asc()).all()), encoding="utf-8")
    register_artifact(db, document_id, ArtifactType.log, "Pipeline log", log_path)
    update_job(db, job, stage=11, stage_key="completed", stage_name="Completed", progress=100.0, message=f"Generated {len(created_parts)} DOCX parts", status=JobStatus.completed)
    db.commit()

    return {
        "document_id": document_id,
        "job_id": job_id,
        "page_count": total_pages,
        "parts_generated": len(created_parts),
        "manifest_path": str(manifest_path),
        "appendix_path": str(appendix_path) if appendix_path else None,
    }


def _assign_part_numbers(records: list[PageRecord], part_pages: list[tuple[int, str]], part_number: int) -> None:
    page_numbers = {page for page, _ in part_pages}
    for record in records:
        if record.source_page in page_numbers:
            record.part_number = part_number


def _flush_part(
    db: Session,
    document: Document,
    job: Job,
    outputs_dir: Path,
    part_pages: list[tuple[int, Any]],
    part_number: int,
    keep_page_markers: bool,
) -> ExportPart:
    output_path = outputs_dir / f"textbook_part_{part_number:02d}.docx"
    build_docx_part(
        part_number=part_number,
        part_pages=part_pages,
        output_path=output_path,
        keep_page_markers=keep_page_markers,
    )
    export_part = ExportPart(
        document_id=document.id,
        job_id=job.id,
        part_number=part_number,
        page_start=part_pages[0][0],
        page_end=part_pages[-1][0],
        page_count=len(part_pages),
        local_docx_path=str(output_path),
        filename=output_path.name,
        status=PartStatus.generated,
    )
    db.add(export_part)
    db.commit()
    db.refresh(export_part)
    register_artifact(db, document.id, ArtifactType.docx_part, f"DOCX part {part_number}", output_path)
    return export_part


def build_manifest_summary(document: Document) -> Optional[Dict[str, Any]]:
    if not document.manifest_path:
        return None
    manifest_path = Path(document.manifest_path)
    if not manifest_path.exists():
        return None
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = data.get("page_records", [])
    kept = [record for record in records if record.get("kept")]
    return {
        "input_pdf": data.get("input_pdf"),
        "start_page": data.get("start_page"),
        "end_page": data.get("end_page"),
        "pages_per_docx": data.get("pages_per_docx"),
        "total_records": len(records),
        "kept_pages": len(kept),
        "dropped_pages": len(records) - len(kept),
    }


def merge_document_parts(document: Document, parts: list[ExportPart]) -> Path:
    if not parts:
        raise ValueError("No parts available to merge")

    parts = sorted(parts, key=lambda item: item.part_number)
    master = DocxDocument(parts[0].local_docx_path)
    composer = Composer(master)
    for part in parts[1:]:
        composer.append(DocxDocument(part.local_docx_path))

    appendix_path = get_appendix_path(document.id)
    if appendix_path.exists():
        composer.append(DocxDocument(str(appendix_path)))

    merge_dir = get_merge_dir(document.id)
    merged_path = merge_dir / f"{Path(document.filename).stem}_merged.docx"
    composer.save(str(merged_path))
    return merged_path


def _build_front_matter_docx(profile, output_path: Path) -> None:
    """Create a front matter DOCX page from ExportProfile fields."""
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = DocxDocument()

    if profile.book_title:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(profile.book_title)
        run.bold = True
        run.font.size = Pt(24)

    if profile.subtitle:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(profile.subtitle)
        run.font.size = Pt(16)

    doc.add_paragraph()

    if profile.author:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(profile.author)
        run.font.size = Pt(14)

    if profile.institution:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(profile.institution)
        run.font.size = Pt(12)

    doc.add_page_break()

    if profile.copyright_text:
        p = doc.add_paragraph()
        run = p.add_run(profile.copyright_text)
        run.font.size = Pt(10)
        doc.add_page_break()

    doc.save(str(output_path))


def merge_parts_ordered(document: Document, parts: list[ExportPart], profile=None) -> Path:
    """Merge ExportPart DOCX files in caller-supplied order, preserving formatting.
    If a profile with book_title or author is provided, a front matter page is prepended."""
    if not parts:
        raise ValueError("No parts provided to merge")

    merge_dir = get_merge_dir(document.id)

    has_front_matter = profile and any([
        getattr(profile, "book_title", None),
        getattr(profile, "subtitle", None),
        getattr(profile, "author", None),
        getattr(profile, "institution", None),
        getattr(profile, "copyright_text", None),
    ])
    if has_front_matter:
        front_matter_path = merge_dir / f"{document.id}_front_matter.docx"
        _build_front_matter_docx(profile, front_matter_path)
        master = DocxDocument(str(front_matter_path))
        composer = Composer(master)
        for part in parts:
            composer.append(DocxDocument(part.local_docx_path))
    else:
        master = DocxDocument(parts[0].local_docx_path)
        composer = Composer(master)
        for part in parts[1:]:
            composer.append(DocxDocument(part.local_docx_path))

    merged_path = merge_dir / f"{Path(document.filename).stem}_merged.docx"
    composer.save(str(merged_path))
    return merged_path


def validate_merge(document: Document, parts: list[ExportPart], chunks: list[Chunk]) -> Dict[str, Any]:
    missing_chunks = [chunk.chunk_index for chunk in chunks if chunk.status != ChunkStatus.completed]
    missing_parts = [chunk.chunk_index for chunk in chunks if chunk.status == ChunkStatus.completed and not chunk.output_part_path]
    return {
        "ok": not missing_chunks and not missing_parts and bool(parts),
        "missing_chunks": missing_chunks,
        "missing_parts": missing_parts,
        "part_count": len(parts),
        "chunk_count": len(chunks),
        "status": document.status.value if hasattr(document.status, "value") else str(document.status),
    }


def build_system_health(db: Session) -> Dict[str, Any]:
    documents = db.query(Document).all()
    chunks = db.query(Chunk).all()
    failed = [doc for doc in documents if getattr(doc.status, "value", doc.status) == "FAILED"]
    storage_root = Path(settings.PROJECTS_DIR)
    total_bytes = 0
    if storage_root.exists():
        for root, _, files in os.walk(storage_root):
            for name in files:
                try:
                    total_bytes += (Path(root) / name).stat().st_size
                except OSError:
                    pass
    return {
        "project_count": len(documents),
        "processing_count": sum(1 for doc in documents if getattr(doc.status, "value", doc.status) == "PROCESSING"),
        "failed_count": len(failed),
        "ready_count": sum(1 for doc in documents if getattr(doc.status, "value", doc.status) in {"READY", "MERGE_READY", "MERGED"}),
        "chunk_count": len(chunks),
        "failed_chunks": sum(1 for chunk in chunks if getattr(chunk.status, "value", chunk.status) == "FAILED"),
        "storage_bytes": total_bytes,
    }


def rerun_chunk(document_id: str, chunk_id: str, db: Session, stage_key: str = "extract") -> Dict[str, Any]:
    document = db.query(Document).filter(Document.id == document_id).first()
    chunk = db.query(Chunk).filter(Chunk.id == chunk_id, Chunk.document_id == document_id).first()
    config = db.query(DocumentConfig).filter(DocumentConfig.document_id == document_id).first()
    if not document or not chunk or not config:
        raise ValueError("Document, chunk, or config not found")

    outputs_dir = get_outputs_dir(document_id)
    chunks_dir = get_chunks_dir(document_id)
    pdf = fitz.open(document.local_storage_path)
    try:
        chunk.retry_count = (chunk.retry_count or 0) + 1
        chunk.status = ChunkStatus.processing
        chunk.current_stage = stage_key
        chunk.progress_percent = 5.0
        chunk.error_log = None
        chunk.started_at = datetime.utcnow()
        db.commit()
        log_event(db, document_id, f"Rerunning chunk {chunk.chunk_index} from stage {stage_key}", stage_key=stage_key, chunk_id=chunk.id)

        cleaned_pages = []
        if stage_key == "part_generate" and chunk.cleaned_text_path and Path(chunk.cleaned_text_path).exists():
            blocks = Path(chunk.cleaned_text_path).read_text(encoding="utf-8", errors="ignore").split("===== PAGE ")
            for block in blocks:
                block = block.strip()
                if not block:
                    continue
                newline_idx = block.find("\n")
                page_num = int(block[:newline_idx].strip())
                cleaned_pages.append((page_num, block[newline_idx + 1 :].strip()))
        else:
            rerun_extract = create_chunk_stage_run(db, chunk, "extract", "Extract Pages", message="Rerun extraction")
            raw_lines = []
            for source_page in range(chunk.page_start, chunk.page_end + 1):
                raw_text = pdf[source_page - 1].get_text("text")
                raw_lines.append(f"===== PAGE {source_page} =====\n{raw_text}")
                cleaned = clean_page_text(raw_text)
                if cleaned.strip():
                    cleaned_pages.append((source_page, cleaned))

            raw_path = chunks_dir / f"chunk_{chunk.chunk_index:04d}_raw.txt"
            raw_path.write_text("\n\n".join(raw_lines), encoding="utf-8")
            chunk.raw_text_path = str(raw_path)
            finish_chunk_stage_run(db, rerun_extract, status=ChunkStageStatus.completed, message="Rerun extraction complete")
            chunk.current_stage = "clean_pass_1"
            chunk.progress_percent = 45.0
            db.commit()
            rerun_clean = create_chunk_stage_run(db, chunk, "clean_pass_1", "Cleanup Pass 1", message="Rerun cleanup")

            cleaned_path = chunks_dir / f"chunk_{chunk.chunk_index:04d}_cleaned.txt"
            cleaned_path.write_text("\n\n".join(f"===== PAGE {p} =====\n{text}" for p, text in cleaned_pages), encoding="utf-8")
            chunk.cleaned_text_path = str(cleaned_path)
            finish_chunk_stage_run(db, rerun_clean, status=ChunkStageStatus.completed, message="Rerun cleanup complete")

        chunk.current_stage = "part_generate"
        chunk.progress_percent = 70.0
        db.commit()
        rerun_part = create_chunk_stage_run(db, chunk, "part_generate", "Generate DOCX Part", message="Rerun DOCX generation")

        existing_part = db.query(ExportPart).filter(ExportPart.document_id == document_id, ExportPart.part_number == chunk.chunk_index).first()
        output_path = outputs_dir / f"textbook_part_{chunk.chunk_index:02d}.docx"
        build_docx_part(chunk.chunk_index, cleaned_pages, output_path, config.keep_page_markers)
        if existing_part:
            existing_part.page_start = cleaned_pages[0][0] if cleaned_pages else chunk.page_start
            existing_part.page_end = cleaned_pages[-1][0] if cleaned_pages else chunk.page_end
            existing_part.page_count = len(cleaned_pages)
            existing_part.local_docx_path = str(output_path)
            existing_part.filename = output_path.name
            existing_part.status = PartStatus.generated
        else:
            db.add(
                ExportPart(
                    document_id=document.id,
                    job_id=document.jobs[0].id if document.jobs else str(uuid.uuid4()),
                    part_number=chunk.chunk_index,
                    page_start=cleaned_pages[0][0] if cleaned_pages else chunk.page_start,
                    page_end=cleaned_pages[-1][0] if cleaned_pages else chunk.page_end,
                    page_count=len(cleaned_pages),
                    local_docx_path=str(output_path),
                    filename=output_path.name,
                    status=PartStatus.generated,
                )
            )
        chunk.output_part_path = str(output_path)
        chunk.status = ChunkStatus.completed
        chunk.current_stage = "completed"
        chunk.progress_percent = 100.0
        chunk.finished_at = datetime.utcnow()
        db.commit()
        finish_chunk_stage_run(db, rerun_part, status=ChunkStageStatus.completed, message="Rerun DOCX generation complete")
        log_event(db, document_id, f"Chunk {chunk.chunk_index} rerun completed", stage_key="part_generate", chunk_id=chunk.id)
        return {"status": "success", "chunk_id": chunk.id}
    finally:
        pdf.close()


def extract_appendix_reference(document_id: str, db: Session) -> Optional[Path]:
    headings = ("GLOSSARY", "HOUSEHOLD MEASURES", "CONVERSION CHART", "KCAL EQUIVALENCE", "REFERENCE INDEX")
    parts = db.query(ExportPart).filter(ExportPart.document_id == document_id).order_by(ExportPart.part_number.asc()).all()
    if not parts:
        return None

    appendix_doc = DocxDocument()
    in_appendix = False
    found_any = False
    for part in parts:
        if not Path(part.local_docx_path).exists():
            continue
        doc = DocxDocument(part.local_docx_path)
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            if any(text.upper().startswith(heading) for heading in headings):
                in_appendix = True
            if in_appendix:
                appendix_doc.add_paragraph(text)
                found_any = True

    if not found_any:
        return None

    appendix_path = get_appendix_path(document_id)
    appendix_doc.save(str(appendix_path))
    return appendix_path


def initialize_pipeline_fanout(document_id: str, job_id: str, db: Session) -> list[str]:
    document = db.query(Document).filter(Document.id == document_id).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    config = db.query(DocumentConfig).filter(DocumentConfig.document_id == document_id).first()
    if not document or not job or not config:
        raise ValueError("Document, job, or config not found")

    project_dir = get_project_dir(document_id)
    get_outputs_dir(document_id)
    get_chunks_dir(document_id)
    get_manifests_dir(document_id)
    get_logs_dir(document_id)
    get_merge_dir(document_id)

    document.storage_root = str(project_dir)
    document.status = DocumentStatus.processing
    job.status = JobStatus.in_progress
    db.commit()

    update_job(db, job, stage=2, stage_key="inspect", stage_name="Inspecting PDF", progress=5.0, message="Reading PDF metadata")
    meta = inspect_pdf(document.local_storage_path)
    document.page_count = int(meta["page_count"])
    document.status = DocumentStatus.inspected
    db.commit()
    log_event(db, document_id, f"PDF inspected: {document.page_count} pages", stage_key="inspect")

    start_page = max(1, int(config.start_page))
    end_page = min(int(document.page_count or 0), int(config.end_page))
    update_job(db, job, stage=3, stage_key="plan", stage_name="Planning Chunks", progress=10.0, message=f"Planning chunks for pages {start_page}-{end_page}")

    for existing in db.query(ExportPart).filter(ExportPart.document_id == document_id).all():
        db.delete(existing)
    for existing in db.query(Chunk).filter(Chunk.document_id == document_id).all():
        db.delete(existing)
    for existing in db.query(Artifact).filter(Artifact.document_id == document_id).all():
        db.delete(existing)
    db.commit()

    chunk_ids: list[str] = []
    page_cursor = start_page
    chunk_index = 1
    while page_cursor <= end_page:
        chunk_end = min(end_page, page_cursor + int(config.pages_per_docx) - 1)
        chunk = Chunk(
            document_id=document_id,
            chunk_index=chunk_index,
            page_start=page_cursor,
            page_end=chunk_end,
            page_count=chunk_end - page_cursor + 1,
            status=ChunkStatus.queued,
            current_stage="planned",
        )
        db.add(chunk)
        db.commit()
        db.refresh(chunk)
        chunk_ids.append(chunk.id)
        chunk_index += 1
        page_cursor = chunk_end + 1

    document.status = DocumentStatus.planned
    db.commit()
    log_event(db, document_id, f"Planned {len(chunk_ids)} chunks", stage_key="plan")
    return chunk_ids


def process_single_chunk(document_id: str, chunk_id: str, db: Session) -> Dict[str, Any]:
    document = db.query(Document).filter(Document.id == document_id).first()
    chunk = db.query(Chunk).filter(Chunk.id == chunk_id, Chunk.document_id == document_id).first()
    config = db.query(DocumentConfig).filter(DocumentConfig.document_id == document_id).first()
    job = db.query(Job).filter(Job.document_id == document_id).order_by(Job.created_at.desc()).first()
    if not document or not chunk or not config or not job:
        raise ValueError("Document, chunk, config, or job not found")

    outputs_dir = get_outputs_dir(document_id)
    chunks_dir = get_chunks_dir(document_id)
    total_chunks = max(1, db.query(Chunk).filter(Chunk.document_id == document_id).count())

    pdf = fitz.open(document.local_storage_path)
    try:
        chunk.status = ChunkStatus.processing
        chunk.current_stage = "extract"
        chunk.started_at = datetime.utcnow()
        db.commit()
        log_event(db, document_id, f"Processing chunk {chunk.chunk_index} ({chunk.page_start}-{chunk.page_end})", stage_key="extract", chunk_id=chunk.id)
        extract_run = create_chunk_stage_run(db, chunk, "extract", "Extract Pages", message="Reading PDF pages")

        raw_lines = []
        cleaned_pages = []
        for source_page in range(int(chunk.page_start), int(chunk.page_end) + 1):
            raw_text = pdf[source_page - 1].get_text("text")
            raw_lines.append(f"===== PAGE {source_page} =====\n{raw_text}")
            cleaned = clean_page_text(raw_text)
            if cleaned.strip():
                cleaned_pages.append((source_page, cleaned))

        raw_path = chunks_dir / f"chunk_{int(chunk.chunk_index):04d}_raw.txt"
        raw_path.write_text("\n\n".join(raw_lines), encoding="utf-8")
        chunk.raw_text_path = str(raw_path)
        register_artifact(db, document_id, ArtifactType.chunk_text, f"Chunk {chunk.chunk_index} raw text", raw_path, chunk.id)
        finish_chunk_stage_run(db, extract_run, status=ChunkStageStatus.completed, message="Raw extraction complete")

        update_job(db, job, stage=5, stage_key="clean_pass_1", stage_name="Cleanup Pass 1", progress=15.0 + ((int(chunk.chunk_index) - 1) / total_chunks) * 60.0, message=f"Cleanup pass 1 for chunk {chunk.chunk_index}/{total_chunks}")
        chunk.current_stage = "clean_pass_1"
        db.commit()
        clean1_run = create_chunk_stage_run(db, chunk, "clean_pass_1", "Cleanup Pass 1", message="Applying deterministic cleanup rules")

        cleaned_text = "\n\n".join(f"===== PAGE {page} =====\n{text}" for page, text in cleaned_pages)
        cleaned_path = chunks_dir / f"chunk_{int(chunk.chunk_index):04d}_cleaned.txt"
        cleaned_path.write_text(cleaned_text, encoding="utf-8")
        chunk.cleaned_text_path = str(cleaned_path)
        register_artifact(db, document_id, ArtifactType.cleaned_text, f"Chunk {chunk.chunk_index} cleaned text", cleaned_path, chunk.id)
        finish_chunk_stage_run(db, clean1_run, status=ChunkStageStatus.completed, message="Chunk text cleaned")

        chunk.current_stage = "clean_pass_2"
        db.commit()
        clean2_run = create_chunk_stage_run(db, chunk, "clean_pass_2", "Cleanup Pass 2", message="Second cleanup checkpoint")
        finish_chunk_stage_run(db, clean2_run, status=ChunkStageStatus.completed, message="Second cleanup pass complete")

        chunk.current_stage = "final_normalize"
        db.commit()
        normalize_run = create_chunk_stage_run(db, chunk, "final_normalize", "Final Normalize", message="Normalizing chunk output")
        finish_chunk_stage_run(db, normalize_run, status=ChunkStageStatus.completed, message="Normalization complete")

        update_job(db, job, stage=8, stage_key="part_generate", stage_name="Generating DOCX Parts", progress=25.0 + (int(chunk.chunk_index) / total_chunks) * 60.0, message=f"Generating DOCX part for chunk {chunk.chunk_index}/{total_chunks}")
        chunk.current_stage = "part_generate"
        db.commit()
        part_run = create_chunk_stage_run(db, chunk, "part_generate", "Generate DOCX Part", message="Building DOCX for chunk")

        export_part = db.query(ExportPart).filter(ExportPart.document_id == document_id, ExportPart.part_number == int(chunk.chunk_index)).first()
        output_path = outputs_dir / f"textbook_part_{int(chunk.chunk_index):02d}.docx"
        build_docx_part(int(chunk.chunk_index), cleaned_pages, output_path, bool(config.keep_page_markers))
        if export_part:
            export_part.page_start = cleaned_pages[0][0] if cleaned_pages else int(chunk.page_start)
            export_part.page_end = cleaned_pages[-1][0] if cleaned_pages else int(chunk.page_end)
            export_part.page_count = len(cleaned_pages)
            export_part.local_docx_path = str(output_path)
            export_part.filename = output_path.name
            export_part.status = PartStatus.generated
        else:
            db.add(ExportPart(document_id=document_id, job_id=job.id, part_number=int(chunk.chunk_index), page_start=cleaned_pages[0][0] if cleaned_pages else int(chunk.page_start), page_end=cleaned_pages[-1][0] if cleaned_pages else int(chunk.page_end), page_count=len(cleaned_pages), local_docx_path=str(output_path), filename=output_path.name, status=PartStatus.generated))
        db.commit()
        register_artifact(db, document_id, ArtifactType.docx_part, f"DOCX part {chunk.chunk_index}", output_path)

        chunk.output_part_path = str(output_path)
        chunk.progress_percent = 100.0
        chunk.status = ChunkStatus.completed
        chunk.current_stage = "completed"
        chunk.finished_at = datetime.utcnow()
        db.commit()
        finish_chunk_stage_run(db, part_run, status=ChunkStageStatus.completed, message="DOCX part generated")
        log_event(db, document_id, f"Chunk {chunk.chunk_index} completed", stage_key="part_generate", chunk_id=chunk.id)
        return {"status": "success", "chunk_id": chunk.id}
    except Exception as exc:
        chunk.status = ChunkStatus.failed
        chunk.error_log = str(exc)
        chunk.finished_at = datetime.utcnow()
        db.commit()
        log_event(db, document_id, f"Chunk {chunk.chunk_index} failed: {exc}", level="ERROR", stage_key=chunk.current_stage, chunk_id=chunk.id)
        raise
    finally:
        pdf.close()


def finalize_pipeline(document_id: str, job_id: str, db: Session) -> Dict[str, Any]:
    document = db.query(Document).filter(Document.id == document_id).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    config = db.query(DocumentConfig).filter(DocumentConfig.document_id == document_id).first()
    if not document or not job or not config:
        raise ValueError("Document, job, or config not found")

    if bool(document.finalize_in_progress):
        return {"status": "skipped", "message": "Finalize already running"}

    chunks = db.query(Chunk).filter(Chunk.document_id == document_id).order_by(Chunk.chunk_index.asc()).all()
    if not chunks or any(chunk.status != ChunkStatus.completed for chunk in chunks):
        return {"status": "waiting", "message": "Chunks still pending"}

    if getattr(job.status, "value", job.status) == "COMPLETED" and document.manifest_path:
        return {"status": "already_completed", "message": "Pipeline already finalized"}

    document.finalize_in_progress = True
    db.commit()

    manifests_dir = get_manifests_dir(document_id)
    logs_dir = get_logs_dir(document_id)
    try:
        update_job(db, job, stage=9, stage_key="appendix_extract", stage_name="Appendix Extraction", progress=92.0, message="Scanning parts for appendix/reference sections")
        appendix_path = extract_appendix_reference(document_id, db)

        update_job(db, job, stage=10, stage_key="merge_prep", stage_name="Merge Preparation", progress=95.0, message="Writing manifest and indexing outputs")

        pdf = fitz.open(document.local_storage_path)
        try:
            start_page = max(1, int(config.start_page))
            end_page = min(len(pdf), int(config.end_page))
            records: list[PageRecord] = []
            for page_number in range(start_page, end_page + 1):
                cleaned = clean_page_text(pdf[page_number - 1].get_text("text"))
                part_number = None
                for chunk in chunks:
                    if int(chunk.page_start) <= page_number <= int(chunk.page_end):
                        part_number = int(chunk.chunk_index)
                        break
                record = PageRecord(source_page=page_number, cleaned_char_count=len(cleaned), kept=bool(cleaned.strip()), part_number=part_number)
                records.append(record)
        finally:
            pdf.close()

        manifest_path = manifests_dir / "manifest.json"
        write_manifest(records=records, output_dir=manifests_dir, input_pdf=document.filename, start_page=max(1, int(config.start_page)), end_page=min(int(document.page_count or 0), int(config.end_page)), pages_per_docx=int(config.pages_per_docx))
        document.manifest_path = str(manifest_path)
        register_artifact(db, document_id, ArtifactType.manifest, "Manifest JSON", manifest_path)
        if appendix_path is not None:
            register_artifact(db, document_id, ArtifactType.appendix, "Appendix Reference", appendix_path)

        log_path = logs_dir / f"job_{job.id}.log"
        log_path.write_text("\n".join(event.message for event in db.query(ProjectEventLog).filter(ProjectEventLog.document_id == document_id).order_by(ProjectEventLog.created_at.asc()).all()), encoding="utf-8")
        register_artifact(db, document_id, ArtifactType.log, "Pipeline log", log_path)

        document.status = DocumentStatus.merge_ready
        document.error_log = None
        job.status = JobStatus.completed
        job.completed_at = datetime.utcnow()
        update_job(db, job, stage=11, stage_key="completed", stage_name="Completed", progress=100.0, message=f"Generated {len(chunks)} DOCX parts", status=JobStatus.completed)
        log_event(db, document_id, "Pipeline finalized and ready for merge", stage_key="completed")
        db.commit()
        return {"status": "success", "parts_generated": len(chunks), "manifest_path": str(manifest_path)}
    finally:
        document.finalize_in_progress = False
        db.commit()
