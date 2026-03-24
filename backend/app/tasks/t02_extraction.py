import fitz # PyMuPDF
import logging
from sqlalchemy.orm import Session
from app.models.document import Document

logger = logging.getLogger(__name__)

def extract_pages(document_id: str, db: Session):
    """
    Extracts text and metadata from a PDF file using PyMuPDF.
    Returns a list of page text objects.
    """
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValueError(f"Document {document_id} not found")
            
        file_path = doc.local_storage_path
        logger.info(f"Opening PDF for extraction: {file_path}")
        
        pdf_doc = fitz.open(file_path)
        page_count = len(pdf_doc)
        
        # Update page count
        doc.page_count = page_count
        db.commit()
        
        extracted_data = []
        for i in range(page_count):
            page = pdf_doc.load_page(i)
            text = page.get_text()
            # For MVP, just simple text extraction. 
            # V2 will need layout parsing, image extraction, etc.
            extracted_data.append({
                "page_number": i + 1,
                "text": text
            })
            
        pdf_doc.close()
        return extracted_data
        
    except Exception as e:
        logger.error(f"Error extracting PDF: {e}")
        raise e
