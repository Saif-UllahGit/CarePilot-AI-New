"""Trusted medicine information lookup service (openFDA public API).

CRITICAL MEDICAL SAFETY POLICY:
- NEVER fabricates drug interactions or safety claims.
- Only reports information retrieved from a trusted external source (openFDA drug labels).
- Clearly marks information as 'could not be verified' when offline, rate-limited,
  or not found in the source database.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import requests

from utils.helpers import get_env
from utils.logger import get_logger

logger = get_logger("services.medicine_db")

_OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"


class MedicineDatabaseService:
    """Queries openFDA drug labeling API with strict non-fabrication guarantees."""

    def __init__(
        self,
        enabled: Optional[bool] = None,
        api_key: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> None:
        if enabled is None:
            self.enabled = get_env("OPENFDA_ENABLED", "true").lower() in {"1", "true", "yes"}
        else:
            self.enabled = enabled
        self.api_key = (api_key if api_key is not None else get_env("OPENFDA_API_KEY")).strip()
        self.timeout = int(timeout_seconds or get_env("OPENFDA_TIMEOUT_SECONDS", "8") or 8)
        self._cache: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def normalize_name(name: str) -> str:
        """Normalize a medicine name for comparison (strip strength/punctuation)."""
        cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|tablet|tab|cap|capsule)s?\b", "", (name or "").lower())
        cleaned = re.sub(r"[^a-z0-9\s\-]", " ", cleaned)
        return " ".join(cleaned.split())

    def lookup_drug_label(self, medicine_name: str) -> Dict[str, Any]:
        """Retrieve drug interaction & warning excerpts from openFDA label data.

        Returns:
            dict with keys:
              verified, medicine_name, generic_name, brand_name,
              drug_interactions_text, warnings_text, source, note
        """
        norm = self.normalize_name(medicine_name)
        if not norm:
            return {
                "verified": False,
                "medicine_name": medicine_name,
                "generic_name": "",
                "brand_name": "",
                "drug_interactions_text": "",
                "warnings_text": "",
                "source": "none",
                "note": "Empty medicine name; safety information could not be verified.",
            }

        if norm in self._cache:
            return self._cache[norm]

        if not self.enabled:
            return {
                "verified": False,
                "medicine_name": medicine_name,
                "generic_name": "",
                "brand_name": "",
                "drug_interactions_text": "",
                "warnings_text": "",
                "source": "disabled",
                "note": (
                    "External medicine lookup (openFDA) is disabled. "
                    "Safety information could not be verified — please consult a pharmacist or doctor."
                ),
            }

        query_term = norm.replace('"', "")
        params: Dict[str, Any] = {
            "search": f'openfda.generic_name:"{query_term}" OR openfda.brand_name:"{query_term}"',
            "limit": 1,
        }
        if self.api_key:
            params["api_key"] = self.api_key

        try:
            resp = requests.get(_OPENFDA_LABEL_URL, params=params, timeout=self.timeout)
            if resp.status_code == 404:
                result = {
                    "verified": False,
                    "medicine_name": medicine_name,
                    "generic_name": "",
                    "brand_name": "",
                    "drug_interactions_text": "",
                    "warnings_text": "",
                    "source": "openFDA",
                    "note": (
                        f"'{medicine_name}' was not found in the openFDA drug label database. "
                        "This could be a local brand name or non-US formulation. "
                        "Please verify safety and interactions with your pharmacist or doctor."
                    ),
                }
                self._cache[norm] = result
                return result

            resp.raise_for_status()
            payload = resp.json()
            results = payload.get("results") or []
            if not results:
                return {
                    "verified": False,
                    "medicine_name": medicine_name,
                    "generic_name": "",
                    "brand_name": "",
                    "drug_interactions_text": "",
                    "warnings_text": "",
                    "source": "openFDA",
                    "note": "No matching label data returned. Could not verify interactions.",
                }

            entry = results[0]
            openfda_meta = entry.get("openfda") or {}
            generic = ", ".join(openfda_meta.get("generic_name", [])[:2])
            brand = ", ".join(openfda_meta.get("brand_name", [])[:2])
            interactions = " ".join(entry.get("drug_interactions", [])).strip()
            warnings = " ".join(
                entry.get("warnings", []) or entry.get("warnings_and_cautions", [])
            ).strip()

            result = {
                "verified": True,
                "medicine_name": medicine_name,
                "generic_name": generic,
                "brand_name": brand,
                "drug_interactions_text": interactions[:1800],
                "warnings_text": warnings[:1200],
                "source": "openFDA Drug Labeling API (https://open.fda.gov)",
                "note": "Informational FDA label excerpt only. Always consult a qualified pharmacist or doctor.",
            }
            self._cache[norm] = result
            return result

        except requests.RequestException as exc:
            logger.warning("openFDA lookup unavailable for '%s': %s", medicine_name, exc)
            return {
                "verified": False,
                "medicine_name": medicine_name,
                "generic_name": "",
                "brand_name": "",
                "drug_interactions_text": "",
                "warnings_text": "",
                "source": "openFDA_unavailable",
                "note": (
                    "Trusted medicine information source (openFDA) could not be reached right now. "
                    "Interactions could NOT be verified automatically. Please consult a pharmacist or doctor."
                ),
            }

    def check_duplicate_names(self, medicine_names: List[str]) -> List[Dict[str, Any]]:
        """Detect exact or normalized duplicate medicine entries (pure local Python logic)."""
        seen: Dict[str, List[str]] = {}
        for raw_name in medicine_names:
            norm = self.normalize_name(raw_name)
            if not norm:
                continue
            seen.setdefault(norm, []).append(raw_name.strip())

        duplicates: List[Dict[str, Any]] = []
        for norm, originals in seen.items():
            if len(originals) > 1:
                duplicates.append(
                    {
                        "normalized_name": norm,
                        "entries": originals,
                        "count": len(originals),
                        "warning": (
                            f"Possible duplicate medicine detected: {', '.join(originals)}. "
                            "Please confirm with your doctor or pharmacist before taking both."
                        ),
                    }
                )
        return duplicates
