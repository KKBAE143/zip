from docx import Document
from docx.shared import Inches
import os
import logging
from sqlalchemy.orm import Session
from app.models.document import ExportPart, DocumentConfig
from app.core.config import settings

logger = logging.getLogger(__name__)

def generate_all_docx_parts(document_id: str, job_id: str, cleaned_data: list, config: DocumentConfig, db: Session):
    """
    Generates Microsoft Word (.docx) files from the cleaned content blocks.
    Saves the files to local storage and creates ExportPart DB records.
    """
    try:
        if not cleaned_data:
            raise ValueError("No cleaned data available for DOCX generation.")
            
        # Simplified Export Planning for MVP: 
        # Create one ExportPart for every N pages (configurable limit)
        max_pages = config.max_pages_per_file
        
        parts = []
        current_part = []
        current_page_count = 0
        part_number = 1
        
        for item in cleaned_data:
            current_part.append(item)
            current_page_count += 1
            
            if current_page_count >= max_pages:
                parts.append((part_number, current_part))
                part_number += 1
                current_part = []
                current_page_count = 0
                
        if current_part:
            parts.append((part_number, current_part))
            
        export_parts_records = []
            
        for part_num, content_blocks in parts:
            doc = Document()
            
            # Simple title
            doc.add_heading(f"{config.book_title} - Part {part_num}", 0)
            
            # For MVP, assume simple text paragraphs
            for block in content_blocks:
                doc.add_paragraph(block["cleaned_text"])
                
            # Ensure output directory exists
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
            
            # Save the file
            filename = f"{document_id}_part_{part_num}.docx"
            file_path = os.path.join(settings.OUTPUT_DIR, filename)
            doc.save(file_path)
            
            # Create ExportPart record
            export_part = ExportPart(
                job_id=job_id,
                part_number=part_num,
                local_docx_path=file_path,
                chapter_start=1, # Simplified for MVP
                chapter_end=1
            )
            db.add(export_part)
            db.commit()
            db.refresh(export_part)
            export_parts_records.append(export_part)
            
        logger.info(f"Successfully generated {len(parts)} DOCX parts for document {document_id}")
        return export_parts_records
        
    except Exception as e:
        logger.error(f"Error generating DOCX parts: {e}")
        db.rollback()
        raise e
