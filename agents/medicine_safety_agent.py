"""Agent 5: Medicine Safety Agent.

Critical Medical Safety Rules:
- Detects possible duplicate medicines.
- Checks trusted drug label info via MedicineDatabaseService (openFDA).
- NEVER diagnoses, NEVER prescribes, NEVER suggests changing/stopping dosage.
- NEVER fabricates interaction information.
- Clearly states when reliable information could not be verified.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from database.db import DatabaseManager
from services.medicine_database_service import MedicineDatabaseService
from utils.logger import get_logger

logger = get_logger("agents.safety")

_SAFETY_DISCLAIMER = (
    "Advisory Notice: These checks are informational only and do NOT replace "
    "advice from a qualified pharmacist or doctor. Do not change or stop any "
    "medication without consulting your doctor."
)


class MedicineSafetyAgent:
    """Checks duplicate medicines and retrieves trusted label warnings without fabricating data."""

    def __init__(
        self,
        db: DatabaseManager,
        medicine_db_service: Optional[MedicineDatabaseService] = None,
    ) -> None:
        self.db = db
        self.medicine_db = medicine_db_service or MedicineDatabaseService()

    def run_safety_check(self, patient_id: int) -> Dict[str, Any]:
        """Run duplicate detection and external trusted-source lookups for active medicines."""
        medicines = self.db.get_medicines_for_patient(patient_id, active_only=True)
        return self.check_medicine_list(medicines)

    def check_medicine_list(self, medicines: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze a list of medicine dicts (with 'name' and optional 'dosage')."""
        names = [str(m.get("name", "")).strip() for m in medicines if str(m.get("name", "")).strip()]
        if not names:
            return {
                "ok": True,
                "checked_count": 0,
                "duplicates": [],
                "potential_interactions": [],
                "label_checks": [],
                "unverified_medicines": [],
                "disclaimer": _SAFETY_DISCLAIMER,
            }

        # 1. Local duplicate detection (deterministic)
        duplicates = self.medicine_db.check_duplicate_names(names)

        # 2. Trusted external label lookup per unique normalized medicine name
        unique_by_norm: Dict[str, str] = {}
        for name in names:
            norm = self.medicine_db.normalize_name(name)
            if norm and norm not in unique_by_norm:
                unique_by_norm[norm] = name

        label_checks: List[Dict[str, Any]] = []
        unverified_medicines: List[str] = []

        for norm, display_name in unique_by_norm.items():
            info = self.medicine_db.lookup_drug_label(display_name)
            info["normalized_name"] = norm
            label_checks.append(info)
            if not info.get("verified"):
                unverified_medicines.append(display_name)

        # 3. Cross-reference drug_interactions text strictly against other listed medicines
        #    (Only report explicit textual mentions from the trusted openFDA label — never guess!)
        potential_interactions: List[Dict[str, Any]] = []
        seen_pairs = set()
        for src_info in label_checks:
            if not src_info.get("verified"):
                continue
            inter_text = (src_info.get("drug_interactions_text") or "").lower()
            if not inter_text:
                continue
            src_norm = src_info["normalized_name"]
            for other_norm, other_display in unique_by_norm.items():
                if other_norm == src_norm or len(other_norm) < 4:
                    continue
                pair_key = tuple(sorted([src_norm, other_norm]))
                if pair_key in seen_pairs:
                    continue
                if other_norm in inter_text:
                    seen_pairs.add(pair_key)
                    potential_interactions.append(
                        {
                            "medicine_a": src_info["medicine_name"],
                            "medicine_b": other_display,
                            "source": src_info["source"],
                            "evidence_note": (
                                f"The openFDA label for {src_info['medicine_name']} explicitly "
                                f"mentions '{other_display}' in its Drug Interactions section. "
                                "Please review this with your pharmacist or doctor."
                            ),
                        }
                    )

        return {
            "ok": True,
            "checked_count": len(names),
            "duplicates": duplicates,
            "potential_interactions": potential_interactions,
            "label_checks": label_checks,
            "unverified_medicines": unverified_medicines,
            "disclaimer": _SAFETY_DISCLAIMER,
        }
