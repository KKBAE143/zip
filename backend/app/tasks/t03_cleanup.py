import os
import json
import logging
from google import genai
from google.genai import types
from app.core.config import settings

logger = logging.getLogger(__name__)

def clean_document_noise(extracted_data: list):
    """
    Uses Gemini API (Free Tier) to clean up OCR noise, headers, footers.
    Processes pages in batches to respect rate limits.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        logger.warning("GEMINI_API_KEY not set. Skipping AI cleanup and returning raw text.")
        # If no API key, just return the raw text (fallback mode)
        return [{"page_number": page["page_number"], "cleaned_text": page["text"], "content_type": "paragraph"} for page in extracted_data]
        
    try:
        client = genai.Client(api_key=api_key)
        
        cleaned_data = []
        
        # In a real scenario, we'd batch this heavily. 
        # For MVP, we process a small sample or do simple prompt
        for page in extracted_data[:10]: # Limit to first 10 pages for MVP test
            raw_text = page["text"]
            if not raw_text.strip():
                continue
                
            prompt = f"""
            You are an academic manuscript transcription assistant. Your input is raw, noisy OCR text extracted from a PDF.
            Your ONLY job is to output the exact same text, but clean.
            1. Fix words broken by hyphenation across lines.
            2. Remove isolated page numbers, running headers, or publisher watermarks.
            3. Format lists with standard Markdown dashes.
            4. DO NOT summarize, rephrase, or alter the academic vocabulary.
            5. Output ONLY the cleaned text, nothing else. No introductions or explanations.
            
            Raw Text:
            {raw_text}
            """
            
            response = client.models.generate_content(
                model='gemini-2.5-flash', # Use flash for speed/cost
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.1, # Low temperature for fidelity
                )
            )
            
            cleaned_text = response.text if response.text else raw_text
            
            cleaned_data.append({
                "page_number": page["page_number"],
                "cleaned_text": cleaned_text,
                "content_type": "paragraph" # Simple classification for MVP
            })
            
        return cleaned_data
        
    except Exception as e:
        logger.error(f"Error during AI cleanup: {e}")
        # Fallback to raw text
        return [{"page_number": page["page_number"], "cleaned_text": page["text"], "content_type": "paragraph"} for page in extracted_data]
