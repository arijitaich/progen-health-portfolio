"""
ProGen Health Adherence Platform - PDC Calculator Service
Proportion of Days Covered calculation engine for medication adherence
"""
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, date, timedelta
from dataclasses import dataclass
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


@dataclass
class PharmacyClaim:
    """Represents a single pharmacy claim"""
    member_id: str
    ndc_code: str
    drug_name: str
    fill_date: date
    days_supply: int
    quantity: Optional[float] = None
    therapeutic_class: Optional[str] = None
    prescriber_npi: Optional[str] = None
    pharmacy_npi: Optional[str] = None


# ========== DRUG CLASS MAPPINGS (HEDIS Compliant) ==========

# MAD - Medication Adherence for Diabetes
DIABETES_DRUG_CLASSES = {
    "biguanides": ["metformin"],
    "sulfonylureas": ["glipizide", "glyburide", "glimepiride"],
    "dpp4_inhibitors": ["sitagliptin", "saxagliptin", "linagliptin", "alogliptin"],
    "glp1_agonists": ["liraglutide", "semaglutide", "dulaglutide", "exenatide", "tirzepatide"],
    "sglt2_inhibitors": ["empagliflozin", "dapagliflozin", "canagliflozin", "ertugliflozin"],
    "thiazolidinediones": ["pioglitazone", "rosiglitazone"],
    "meglitinides": ["repaglinide", "nateglinide"],
    "alpha_glucosidase_inhibitors": ["acarbose", "miglitol"]
}

# MAH - Medication Adherence for Hypertension (RAS Antagonists)
HYPERTENSION_DRUG_CLASSES = {
    "ace_inhibitors": ["lisinopril", "enalapril", "ramipril", "benazepril", "captopril", "fosinopril", "quinapril", "perindopril", "trandolapril", "moexipril"],
    "arbs": ["losartan", "valsartan", "olmesartan", "irbesartan", "candesartan", "telmisartan", "azilsartan", "eprosartan"],
    "direct_renin_inhibitors": ["aliskiren"]
}

# MAC - Medication Adherence for Cholesterol
CHOLESTEROL_DRUG_CLASSES = {
    "statins": ["atorvastatin", "simvastatin", "rosuvastatin", "pravastatin", "lovastatin", "fluvastatin", "pitavastatin"]
}

# Combined mapping for quick lookup
ALL_DRUG_CLASSES = {
    "MAD": DIABETES_DRUG_CLASSES,
    "MAH": HYPERTENSION_DRUG_CLASSES,
    "MAC": CHOLESTEROL_DRUG_CLASSES
}


class PDCCalculator:
    """
    HEDIS-Compliant PDC (Proportion of Days Covered) Calculator
    
    PDC = (Number of Days Covered) / (Number of Days in Measurement Period) × 100
    
    Key Rules:
    - Measurement period: Rolling 12 months or specified period
    - Member must have ≥2 fills to be included in measure
    - Overlapping supplies are pushed forward (stockpiling adjustment)
    - PDC ≥ 80% = Adherent
    """
    
    def __init__(self):
        self.adherence_threshold = 80.0  # PDC >= 80% is adherent
    
    def calculate_member_pdc(
        self,
        claims: List[PharmacyClaim],
        measure_type: str,  # "MAD", "MAH", "MAC"
        measurement_start: date,
        measurement_end: date
    ) -> Optional[Dict[str, Any]]:
        """
        Calculate PDC for a single member for a specific measure type
        
        Returns None if member doesn't qualify (< 2 fills)
        """
        # Filter claims for the measure type
        relevant_claims = self._filter_claims_by_measure(claims, measure_type)
        
        if len(relevant_claims) < 2:
            # Member doesn't qualify - need at least 2 fills
            return None
        
        # Sort claims by fill date
        relevant_claims.sort(key=lambda x: x.fill_date)
        
        # Check if first fill is within measurement period
        first_fill = relevant_claims[0]
        if first_fill.fill_date < measurement_start or first_fill.fill_date > measurement_end:
            return None
        
        # Calculate the actual measurement period (from first fill to end)
        actual_start = first_fill.fill_date
        days_in_period = (measurement_end - actual_start).days + 1
        
        if days_in_period < 90:
            # Need at least 90 days for meaningful PDC
            return None
        
        # Calculate days covered with overlap adjustment
        days_covered = self._calculate_days_covered(
            relevant_claims, 
            actual_start, 
            measurement_end
        )
        
        # Calculate PDC
        pdc = (days_covered / days_in_period) * 100
        pdc = min(pdc, 100.0)  # Cap at 100%
        
        return {
            "member_id": claims[0].member_id,
            "measure_type": measure_type,
            "measurement_period_start": actual_start.isoformat(),
            "measurement_period_end": measurement_end.isoformat(),
            "days_in_period": days_in_period,
            "days_covered": days_covered,
            "pdc_score": round(pdc, 2),
            "is_adherent": pdc >= self.adherence_threshold,
            "fill_count": len(relevant_claims),
            "drugs_used": list(set(c.drug_name for c in relevant_claims)),
            "gap_days": days_in_period - days_covered,
            "largest_gap": self._find_largest_gap(relevant_claims, actual_start, measurement_end)
        }
    
    def calculate_population_pdc(
        self,
        all_claims: List[PharmacyClaim],
        measure_type: str,
        measurement_start: date,
        measurement_end: date
    ) -> Dict[str, Any]:
        """
        Calculate PDC statistics for an entire population
        """
        # Group claims by member
        claims_by_member: Dict[str, List[PharmacyClaim]] = defaultdict(list)
        for claim in all_claims:
            claims_by_member[claim.member_id].append(claim)
        
        # Calculate PDC for each member
        member_results = []
        adherent_count = 0
        total_pdc = 0
        
        for member_id, member_claims in claims_by_member.items():
            result = self.calculate_member_pdc(
                member_claims, 
                measure_type,
                measurement_start,
                measurement_end
            )
            
            if result:
                member_results.append(result)
                total_pdc += result["pdc_score"]
                if result["is_adherent"]:
                    adherent_count += 1
        
        if not member_results:
            return {
                "measure_type": measure_type,
                "eligible_members": 0,
                "error": "No members qualified for this measure"
            }
        
        eligible_members = len(member_results)
        avg_pdc = total_pdc / eligible_members
        adherence_rate = (adherent_count / eligible_members) * 100
        
        # Calculate distribution
        distribution = self._calculate_distribution(member_results)
        
        # Find gap opportunities
        gap_opportunities = self._identify_gap_opportunities(member_results)
        
        return {
            "measure_type": measure_type,
            "measure_name": self._get_measure_name(measure_type),
            "measurement_period": {
                "start": measurement_start.isoformat(),
                "end": measurement_end.isoformat()
            },
            "eligible_members": eligible_members,
            "adherent_members": adherent_count,
            "non_adherent_members": eligible_members - adherent_count,
            "adherence_rate": round(adherence_rate, 2),
            "average_pdc": round(avg_pdc, 2),
            "distribution": distribution,
            "gap_opportunities": gap_opportunities,
            "members_at_risk": [r for r in member_results if 70 <= r["pdc_score"] < 80],
            "members_close_to_threshold": [r for r in member_results if 75 <= r["pdc_score"] < 80]
        }
    
    def calculate_all_measures(
        self,
        all_claims: List[PharmacyClaim],
        measurement_start: date,
        measurement_end: date
    ) -> Dict[str, Any]:
        """
        Calculate PDC for all three HEDIS medication adherence measures
        """
        results = {}
        
        for measure_type in ["MAD", "MAH", "MAC"]:
            results[measure_type] = self.calculate_population_pdc(
                all_claims,
                measure_type,
                measurement_start,
                measurement_end
            )
        
        # Calculate combined statistics
        total_eligible = sum(r.get("eligible_members", 0) for r in results.values())
        total_adherent = sum(r.get("adherent_members", 0) for r in results.values())
        
        return {
            "measures": results,
            "summary": {
                "total_eligible_member_measures": total_eligible,
                "total_adherent_member_measures": total_adherent,
                "overall_adherence_rate": round((total_adherent / total_eligible) * 100, 2) if total_eligible > 0 else 0,
                "measurement_period": {
                    "start": measurement_start.isoformat(),
                    "end": measurement_end.isoformat()
                }
            },
            "calculated_at": datetime.now().isoformat()
        }
    
    def identify_intervention_targets(
        self,
        member_results: List[Dict],
        target_pdc: float = 80.0
    ) -> Dict[str, Any]:
        """
        Identify members who could be converted to adherent with intervention
        """
        targets = {
            "immediate": [],  # PDC 75-79.9% - Small nudge needed
            "short_term": [],  # PDC 65-74.9% - Moderate intervention
            "intensive": [],   # PDC 50-64.9% - Intensive support needed
            "challenging": []  # PDC < 50% - Major barriers
        }
        
        for result in member_results:
            if result["is_adherent"]:
                continue
            
            pdc = result["pdc_score"]
            gap_to_target = target_pdc - pdc
            
            target_info = {
                "member_id": result["member_id"],
                "current_pdc": pdc,
                "gap_to_target": round(gap_to_target, 1),
                "gap_days": result["gap_days"],
                "largest_gap": result["largest_gap"],
                "fill_count": result["fill_count"]
            }
            
            if pdc >= 75:
                targets["immediate"].append(target_info)
            elif pdc >= 65:
                targets["short_term"].append(target_info)
            elif pdc >= 50:
                targets["intensive"].append(target_info)
            else:
                targets["challenging"].append(target_info)
        
        # Calculate conversion potential
        conversion_potential = {
            "immediate": {
                "count": len(targets["immediate"]),
                "intervention": "SMS reminders, refill alerts",
                "expected_conversion_rate": "60-70%",
                "pdc_lift": "3-5%"
            },
            "short_term": {
                "count": len(targets["short_term"]),
                "intervention": "Pharmacist calls, medication sync",
                "expected_conversion_rate": "40-50%",
                "pdc_lift": "8-12%"
            },
            "intensive": {
                "count": len(targets["intensive"]),
                "intervention": "MTM program, PAP enrollment",
                "expected_conversion_rate": "25-35%",
                "pdc_lift": "15-25%"
            },
            "challenging": {
                "count": len(targets["challenging"]),
                "intervention": "Care coordination, barrier assessment",
                "expected_conversion_rate": "10-20%",
                "pdc_lift": "20-35%"
            }
        }
        
        return {
            "targets": targets,
            "conversion_potential": conversion_potential,
            "total_non_adherent": sum(len(t) for t in targets.values()),
            "quick_wins": len(targets["immediate"]),
            "summary": f"{len(targets['immediate'])} members within 5% of adherence threshold"
        }
    
    # ========== PRIVATE HELPER METHODS ==========
    
    def _filter_claims_by_measure(
        self, 
        claims: List[PharmacyClaim], 
        measure_type: str
    ) -> List[PharmacyClaim]:
        """Filter claims to only those relevant for the measure type"""
        drug_classes = ALL_DRUG_CLASSES.get(measure_type, {})
        relevant_drugs = []
        for drug_list in drug_classes.values():
            relevant_drugs.extend(drug_list)
        
        filtered = []
        for claim in claims:
            drug_name_lower = (claim.drug_name or "").lower()
            for drug in relevant_drugs:
                if drug.lower() in drug_name_lower:
                    filtered.append(claim)
                    break
        
        return filtered
    
    def _calculate_days_covered(
        self,
        claims: List[PharmacyClaim],
        start_date: date,
        end_date: date
    ) -> int:
        """
        Calculate total days covered with overlap adjustment
        Uses the "shift" method - overlapping supplies are pushed forward
        """
        # Create a coverage array
        total_days = (end_date - start_date).days + 1
        covered = [False] * total_days
        
        # Track the next available day for each fill (for stockpiling adjustment)
        next_available = start_date
        
        for claim in sorted(claims, key=lambda x: x.fill_date):
            # The fill starts either on fill_date or next_available, whichever is later
            fill_start = max(claim.fill_date, next_available)
            
            if fill_start > end_date:
                continue
            
            # Mark days as covered
            for i in range(claim.days_supply):
                day = fill_start + timedelta(days=i)
                if day > end_date:
                    break
                
                day_index = (day - start_date).days
                if 0 <= day_index < total_days:
                    covered[day_index] = True
            
            # Update next available day
            next_available = fill_start + timedelta(days=claim.days_supply)
        
        return sum(covered)
    
    def _find_largest_gap(
        self,
        claims: List[PharmacyClaim],
        start_date: date,
        end_date: date
    ) -> Dict[str, Any]:
        """Find the largest gap in medication coverage"""
        # Build coverage map
        total_days = (end_date - start_date).days + 1
        covered = [False] * total_days
        next_available = start_date
        
        for claim in sorted(claims, key=lambda x: x.fill_date):
            fill_start = max(claim.fill_date, next_available)
            if fill_start > end_date:
                continue
            
            for i in range(claim.days_supply):
                day = fill_start + timedelta(days=i)
                if day > end_date:
                    break
                day_index = (day - start_date).days
                if 0 <= day_index < total_days:
                    covered[day_index] = True
            
            next_available = fill_start + timedelta(days=claim.days_supply)
        
        # Find largest gap
        largest_gap = 0
        current_gap = 0
        gap_start = None
        largest_gap_start = None
        
        for i, is_covered in enumerate(covered):
            if not is_covered:
                if current_gap == 0:
                    gap_start = start_date + timedelta(days=i)
                current_gap += 1
            else:
                if current_gap > largest_gap:
                    largest_gap = current_gap
                    largest_gap_start = gap_start
                current_gap = 0
        
        # Check final gap
        if current_gap > largest_gap:
            largest_gap = current_gap
            largest_gap_start = gap_start
        
        return {
            "days": largest_gap,
            "start_date": largest_gap_start.isoformat() if largest_gap_start else None
        }
    
    def _calculate_distribution(self, member_results: List[Dict]) -> Dict[str, int]:
        """Calculate PDC distribution buckets"""
        distribution = {
            "90_100": 0,
            "80_89": 0,
            "70_79": 0,
            "60_69": 0,
            "50_59": 0,
            "below_50": 0
        }
        
        for result in member_results:
            pdc = result["pdc_score"]
            if pdc >= 90:
                distribution["90_100"] += 1
            elif pdc >= 80:
                distribution["80_89"] += 1
            elif pdc >= 70:
                distribution["70_79"] += 1
            elif pdc >= 60:
                distribution["60_69"] += 1
            elif pdc >= 50:
                distribution["50_59"] += 1
            else:
                distribution["below_50"] += 1
        
        return distribution
    
    def _identify_gap_opportunities(self, member_results: List[Dict]) -> Dict[str, Any]:
        """Identify opportunities to close gaps"""
        close_to_threshold = [r for r in member_results if 75 <= r["pdc_score"] < 80]
        
        return {
            "members_within_5pct": len(close_to_threshold),
            "potential_conversions": len(close_to_threshold),
            "impact_on_rate": round((len(close_to_threshold) / len(member_results)) * 100, 1) if member_results else 0,
            "recommended_action": "Target these members with SMS reminders and refill alerts"
        }
    
    def _get_measure_name(self, measure_type: str) -> str:
        """Get full measure name"""
        names = {
            "MAD": "Medication Adherence for Diabetes Medications",
            "MAH": "Medication Adherence for Hypertension (RAS Antagonists)",
            "MAC": "Medication Adherence for Cholesterol (Statins)"
        }
        return names.get(measure_type, measure_type)


# Helper functions for parsing claims data

def parse_claims_from_csv(csv_data: List[Dict], column_mapping: Dict[str, str] = None) -> List[PharmacyClaim]:
    """
    Parse claims from CSV data with flexible column mapping
    
    Default expected columns:
    - member_id
    - ndc_code
    - drug_name
    - fill_date (YYYY-MM-DD or MM/DD/YYYY)
    - days_supply
    """
    default_mapping = {
        "member_id": "member_id",
        "ndc_code": "ndc_code",
        "drug_name": "drug_name",
        "fill_date": "fill_date",
        "days_supply": "days_supply",
        "quantity": "quantity",
        "therapeutic_class": "therapeutic_class"
    }
    
    mapping = {**default_mapping, **(column_mapping or {})}
    claims = []
    
    for row in csv_data:
        try:
            # Parse fill date
            fill_date_str = row.get(mapping["fill_date"], "")
            if "/" in fill_date_str:
                fill_date = datetime.strptime(fill_date_str, "%m/%d/%Y").date()
            else:
                fill_date = datetime.strptime(fill_date_str, "%Y-%m-%d").date()
            
            claim = PharmacyClaim(
                member_id=str(row.get(mapping["member_id"], "")),
                ndc_code=str(row.get(mapping["ndc_code"], "")),
                drug_name=str(row.get(mapping["drug_name"], "")),
                fill_date=fill_date,
                days_supply=int(row.get(mapping["days_supply"], 30)),
                quantity=float(row.get(mapping["quantity"], 0)) if row.get(mapping["quantity"]) else None,
                therapeutic_class=row.get(mapping["therapeutic_class"])
            )
            claims.append(claim)
        except Exception as e:
            logger.warning(f"Error parsing claim row: {e}")
            continue
    
    return claims
