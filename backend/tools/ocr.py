import os
import logging
from typing import Any, Dict
from backend.tools.base import BaseTool
from backend.config import settings

logger = logging.getLogger(__name__)

class OCRTool(BaseTool):
    """
    Tool to run Optical Character Recognition (OCR) on image files (PNG, JPG, scanned PDFs).
    """
    name: str = "OCRTool"
    description: str = "Runs OCR processing on images of certificates and portfolios using Gemini Multimodal capability."

    async def run(self, image_path: str, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """
        Executes OCR engine on the given image.
        """
        logger.info(f"OCRTool running on image: {image_path}")
        
        if not os.path.exists(image_path):
            return {
                "image_path": image_path,
                "detected_text": "",
                "confidence": 0.0,
                "success": False,
                "status": "missing_file",
                "error": "Image file not found."
            }

        api_key = settings.gemini_keys[0] if settings.gemini_keys else ""
        if api_key:
            try:
                import google.generativeai as genai
                import asyncio
                
                genai.configure(api_key=api_key)
                
                def _call():
                    from PIL import Image
                    img = Image.open(image_path)
                    model = genai.GenerativeModel(settings.GEMINI_MODEL_NAME)
                    prompt = "Perform OCR on this image. Extract all text exactly. If it is a certificate, extract the Certificate ID, Provider, Issue Date, and Recipient Name."
                    response = model.generate_content([prompt, img])
                    return response.text

                detected_text = await asyncio.to_thread(_call)
                return {
                    "image_path": image_path,
                    "detected_text": detected_text,
                    "confidence": 0.95,
                    "success": True,
                    "status": "executed_successfully",
                    "provider": "gemini"
                }
            except Exception as e:
                logger.error(f"OCRTool: Gemini OCR failed: {e}")
                return {
                    "image_path": image_path,
                    "detected_text": "",
                    "confidence": 0.0,
                    "success": False,
                    "status": "executed_failed",
                    "provider": "gemini",
                    "error": str(e)
                }
                
        return {
            "image_path": image_path,
            "detected_text": "",
            "confidence": 0.0,
            "success": False,
            "status": "missing_credentials",
            "error": "No Gemini API key configured for OCR."
        }
