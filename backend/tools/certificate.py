import logging
import httpx
import re
from typing import Any, Dict
from backend.tools.base import BaseTool

logger = logging.getLogger(__name__)

class CertificateTool(BaseTool):
    """
    Tool to verify candidate certificates and professional credentials against registries or URL lookups.
    """
    name: str = "CertificateTool"
    description: str = "Validates professional credentials and certifications (e.g. AWS, GCP, Scrum Alliance) using verification IDs or links."

    async def run(self, cert_id: str, provider: str, verification_url: str = "", certified_name: str = "", *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """
        Queries certification verification endpoints or links.
        """
        logger.info(f"CertificateTool verifying cert {cert_id} for provider {provider}")
        
        if verification_url:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
                }
                async with httpx.AsyncClient() as client:
                    res = await client.get(verification_url, headers=headers, timeout=10.0, follow_redirects=True)
                    res.raise_for_status()
                    html = res.text
                    
                clean_text = re.sub(r"<[^>]+>", " ", html)
                
                name_matched = True
                if certified_name:
                    name_matched = certified_name.lower() in clean_text.lower()
                    
                id_matched = cert_id.lower() in clean_text.lower() if cert_id else True
                status = "valid" if (name_matched and id_matched) else "mismatched"
                
                return {
                    "certification_id": cert_id,
                    "provider": provider,
                    "verification_url": verification_url,
                    "validation_status": status,
                    "page_verified": True,
                    "name_match": name_matched,
                    "id_match": id_matched
                }
            except Exception as e:
                logger.error(f"CertificateTool: Failed to fetch verification URL '{verification_url}': {e}")
                return {
                    "certification_id": cert_id,
                    "provider": provider,
                    "verification_url": verification_url,
                    "validation_status": "unverified",
                    "error": str(e),
                    "page_verified": False
                }
                
        return {
            "certification_id": cert_id,
            "provider": provider,
            "verification_url": verification_url,
            "validation_status": "unverified",
            "page_verified": False,
            "name_match": False if certified_name else None,
            "id_match": False if cert_id else None,
            "error": "No verification URL was provided; certificate was not checked against a real source."
        }
