"""
ProGen Health Adherence Platform - Stars Optimizer Service
HEDIS/Stars tracking and optimization engine
"""
from typing import Dict, List, Optional, Any
from datetime import datetime, date
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class MeasurePerformance:
    """Track performance for a single measure"""
    measure_code: str
    measure_name: str
    current_rate: float
    target_rate: float
    gap: float
    members_needed_to_convert: int
    current_star_rating: int
    potential_star_rating: int


class StarsOptimizer:
    """
    CMS Stars Rating Optimizer for Medication Adherence Measures
    
    Focuses on the three triple-weighted medication adherence measures:
    - D08: Medication Adherence for Diabetes Medications (MAD)
    - D09: Medication Adherence for Hypertension (RAS Antagonists) (MAH)
    - D10: Medication Adherence for Cholesterol (Statins) (MAC)
    """
    
    # CMS Stars 2025 Cut Points
    STARS_CUT_POINTS = {
        "MAD": {
            "measure_id": "D08",
            "measure_name": "Medication Adherence for Diabetes Medications",
            "weight": 3,  # Triple weighted
            "cut_points": {
                1: 0,
                2: 66,
                3: 74,
                4: 80,
                5: 86
            }
        },
        "MAH": {
            "measure_id": "D09",
            "measure_name": "Medication Adherence for Hypertension (RAS Antagonists)",
            "weight": 3,
            "cut_points": {
                1: 0,
                2: 68,
                3: 76,
                4: 82,
                5: 88
            }
        },
        "MAC": {
            "measure_id": "D10",
            "measure_name": "Medication Adherence for Cholesterol (Statins)",
            "weight": 3,
            "cut_points": {
                1: 0,
                2: 66,
                3: 74,
                4: 80,
                5: 86
            }
        }
    }
    
    # Historical cut point trends (for projection)
    CUT_POINT_TRENDS = {
        "MAD": {"2023": 79, "2024": 80, "2025": 80, "projected_2026": 81},
        "MAH": {"2023": 81, "2024": 82, "2025": 82, "projected_2026": 83},
        "MAC": {"2023": 79, "2024": 80, "2025": 80, "projected_2026": 81}
    }
    
    def __init__(self):
        pass
    
    def analyze_measure_performance(
        self,
        measure_code: str,
        current_rate: float,
        eligible_members: int
    ) -> Dict[str, Any]:
        """
        Analyze performance for a single measure
        """
        if measure_code not in self.STARS_CUT_POINTS:
            raise ValueError(f"Invalid measure code: {measure_code}")
        
        measure = self.STARS_CUT_POINTS[measure_code]
        cut_points = measure["cut_points"]
        
        # Determine current star rating
        current_stars = self._get_star_rating(current_rate, cut_points)
        
        # Calculate gaps to each threshold
        gaps = {}
        for star_level in [4, 5]:
            threshold = cut_points[star_level]
            gap = max(0, threshold - current_rate)
            members_needed = int((gap / 100) * eligible_members) if gap > 0 else 0
            gaps[f"to_{star_level}_star"] = {
                "threshold": threshold,
                "current_gap": round(gap, 2),
                "members_to_convert": members_needed,
                "achievable": gap <= 10  # Consider achievable if within 10 points
            }
        
        # Next threshold analysis
        next_threshold = None
        next_star = current_stars + 1
        if next_star <= 5:
            next_threshold = cut_points[next_star]
        
        return {
            "measure_code": measure_code,
            "measure_id": measure["measure_id"],
            "measure_name": measure["measure_name"],
            "weight": measure["weight"],
            "current_rate": current_rate,
            "eligible_members": eligible_members,
            "current_star_rating": current_stars,
            "star_gaps": gaps,
            "next_threshold": next_threshold,
            "gap_to_next": round(next_threshold - current_rate, 2) if next_threshold else 0,
            "members_to_next_star": int(((next_threshold - current_rate) / 100) * eligible_members) if next_threshold and next_threshold > current_rate else 0,
            "trend": self.CUT_POINT_TRENDS.get(measure_code, {}),
            "risk_assessment": self._assess_threshold_risk(current_rate, cut_points, current_stars)
        }
    
    def analyze_all_measures(
        self,
        diabetes_rate: float,
        diabetes_members: int,
        hypertension_rate: float,
        hypertension_members: int,
        cholesterol_rate: float,
        cholesterol_members: int
    ) -> Dict[str, Any]:
        """
        Comprehensive analysis of all three medication adherence measures
        """
        measures = {
            "MAD": self.analyze_measure_performance("MAD", diabetes_rate, diabetes_members),
            "MAH": self.analyze_measure_performance("MAH", hypertension_rate, hypertension_members),
            "MAC": self.analyze_measure_performance("MAC", cholesterol_rate, cholesterol_members)
        }
        
        # Calculate weighted score contribution
        total_weight = sum(m["weight"] for m in measures.values())
        weighted_score = sum(
            m["current_star_rating"] * m["weight"] 
            for m in measures.values()
        ) / total_weight
        
        # Identify priority measures
        priorities = self._identify_priorities(measures)
        
        # Calculate overall stars impact
        stars_potential = self._calculate_stars_potential(measures)
        
        return {
            "measures": measures,
            "summary": {
                "weighted_average_stars": round(weighted_score, 2),
                "total_eligible_members": diabetes_members + hypertension_members + cholesterol_members,
                "measures_at_4_star": sum(1 for m in measures.values() if m["current_star_rating"] >= 4),
                "measures_at_5_star": sum(1 for m in measures.values() if m["current_star_rating"] >= 5),
                "measures_below_4_star": sum(1 for m in measures.values() if m["current_star_rating"] < 4)
            },
            "priorities": priorities,
            "stars_potential": stars_potential,
            "recommendations": self._generate_measure_recommendations(measures),
            "calculated_at": datetime.now().isoformat()
        }
    
    def create_improvement_plan(
        self,
        measures_analysis: Dict[str, Any],
        target_overall_stars: float = 4.0,
        budget: float = 500000
    ) -> Dict[str, Any]:
        """
        Create an improvement plan to reach target Stars rating
        """
        measures = measures_analysis.get("measures", {})
        
        # Identify measures below target
        below_target = []
        for code, data in measures.items():
            if data["current_star_rating"] < 4:
                below_target.append({
                    "measure_code": code,
                    "measure_name": data["measure_name"],
                    "current_rate": data["current_rate"],
                    "gap_to_4_star": data["star_gaps"]["to_4_star"]["current_gap"],
                    "members_needed": data["star_gaps"]["to_4_star"]["members_to_convert"],
                    "priority_score": self._calculate_priority_score(data)
                })
        
        # Sort by priority (impact vs. effort)
        below_target.sort(key=lambda x: x["priority_score"], reverse=True)
        
        # Create phased plan
        phases = self._create_phased_plan(below_target, budget)
        
        # Calculate expected impact
        expected_impact = self._calculate_expected_impact(phases)
        
        return {
            "current_state": {
                "weighted_stars": measures_analysis["summary"]["weighted_average_stars"],
                "measures_at_4_star": measures_analysis["summary"]["measures_at_4_star"],
                "measures_below_4_star": measures_analysis["summary"]["measures_below_4_star"]
            },
            "target_state": {
                "target_stars": target_overall_stars,
                "budget": budget
            },
            "gap_analysis": below_target,
            "improvement_phases": phases,
            "expected_impact": expected_impact,
            "timeline": self._create_timeline(phases),
            "kpis": self._define_kpis(measures_analysis, phases)
        }
    
    def simulate_improvement(
        self,
        measure_code: str,
        current_rate: float,
        eligible_members: int,
        intervention_type: str,
        target_members: int
    ) -> Dict[str, Any]:
        """
        Simulate the impact of an intervention on a measure
        """
        # Intervention effectiveness estimates
        intervention_effectiveness = {
            "sms_reminder": {"response_rate": 0.23, "pdc_lift": 2.1},
            "pharmacist_call": {"response_rate": 0.47, "pdc_lift": 5.3},
            "mail_order": {"response_rate": 0.62, "pdc_lift": 8.7},
            "pap_enrollment": {"response_rate": 0.71, "pdc_lift": 12.4},
            "med_sync": {"response_rate": 0.54, "pdc_lift": 7.8},
            "90_day_supply": {"response_rate": 0.58, "pdc_lift": 6.2}
        }
        
        if intervention_type not in intervention_effectiveness:
            intervention_type = "sms_reminder"
        
        effectiveness = intervention_effectiveness[intervention_type]
        
        # Calculate expected conversions
        expected_responders = int(target_members * effectiveness["response_rate"])
        
        # Calculate new rate
        # Simplified: assume responders move from non-adherent to adherent
        non_adherent_before = int(eligible_members * (100 - current_rate) / 100)
        conversions = min(expected_responders, non_adherent_before)
        
        new_adherent = int(eligible_members * current_rate / 100) + conversions
        new_rate = (new_adherent / eligible_members) * 100
        
        # Get star ratings
        measure = self.STARS_CUT_POINTS.get(measure_code, self.STARS_CUT_POINTS["MAD"])
        old_stars = self._get_star_rating(current_rate, measure["cut_points"])
        new_stars = self._get_star_rating(new_rate, measure["cut_points"])
        
        return {
            "measure_code": measure_code,
            "intervention": intervention_type,
            "target_members": target_members,
            "expected_responders": expected_responders,
            "expected_conversions": conversions,
            "before": {
                "rate": round(current_rate, 2),
                "star_rating": old_stars
            },
            "after": {
                "rate": round(new_rate, 2),
                "star_rating": new_stars,
                "rate_improvement": round(new_rate - current_rate, 2)
            },
            "star_improvement": new_stars - old_stars,
            "effectiveness_used": effectiveness
        }
    
    def generate_member_worklist(
        self,
        measure_code: str,
        member_pdc_data: List[Dict],
        target_count: int = 100
    ) -> Dict[str, Any]:
        """
        Generate a prioritized worklist of members to target
        """
        # Filter to non-adherent members
        non_adherent = [m for m in member_pdc_data if m.get("pdc_score", 0) < 80]
        
        # Score each member for intervention priority
        scored_members = []
        for member in non_adherent:
            pdc = member.get("pdc_score", 0)
            score = self._calculate_member_priority_score(pdc, member)
            scored_members.append({
                **member,
                "priority_score": score,
                "gap_to_adherent": round(80 - pdc, 1),
                "intervention_difficulty": "easy" if pdc >= 75 else "moderate" if pdc >= 65 else "challenging"
            })
        
        # Sort by priority
        scored_members.sort(key=lambda x: x["priority_score"], reverse=True)
        
        # Take top N
        worklist = scored_members[:target_count]
        
        # Categorize
        easy_wins = [m for m in worklist if m["intervention_difficulty"] == "easy"]
        moderate = [m for m in worklist if m["intervention_difficulty"] == "moderate"]
        challenging = [m for m in worklist if m["intervention_difficulty"] == "challenging"]
        
        return {
            "measure_code": measure_code,
            "total_non_adherent": len(non_adherent),
            "worklist_size": len(worklist),
            "worklist": worklist,
            "breakdown": {
                "easy_wins": {
                    "count": len(easy_wins),
                    "members": easy_wins[:20],  # First 20
                    "recommended_intervention": "SMS reminders, refill alerts"
                },
                "moderate": {
                    "count": len(moderate),
                    "members": moderate[:20],
                    "recommended_intervention": "Pharmacist calls, medication sync"
                },
                "challenging": {
                    "count": len(challenging),
                    "members": challenging[:20],
                    "recommended_intervention": "Care coordination, barrier assessment"
                }
            },
            "expected_conversions": {
                "easy_wins": int(len(easy_wins) * 0.65),
                "moderate": int(len(moderate) * 0.40),
                "challenging": int(len(challenging) * 0.20)
            }
        }
    
    # ========== PRIVATE HELPER METHODS ==========
    
    def _get_star_rating(self, rate: float, cut_points: Dict[int, float]) -> int:
        """Determine star rating from rate"""
        for stars in [5, 4, 3, 2, 1]:
            if rate >= cut_points[stars]:
                return stars
        return 1
    
    def _assess_threshold_risk(
        self,
        current_rate: float,
        cut_points: Dict[int, float],
        current_stars: int
    ) -> Dict[str, Any]:
        """Assess risk of dropping below current threshold"""
        if current_stars <= 1:
            return {"risk_level": "N/A", "buffer": 0}
        
        threshold = cut_points[current_stars]
        buffer = current_rate - threshold
        
        if buffer < 1:
            risk = "HIGH"
        elif buffer < 3:
            risk = "MEDIUM"
        else:
            risk = "LOW"
        
        return {
            "risk_level": risk,
            "buffer_to_current_threshold": round(buffer, 2),
            "current_threshold": threshold,
            "recommendation": "Monitor closely" if risk == "HIGH" else "Maintain performance" if risk == "MEDIUM" else "On track"
        }
    
    def _identify_priorities(self, measures: Dict[str, Any]) -> List[Dict]:
        """Identify priority measures for improvement"""
        priorities = []
        
        for code, data in measures.items():
            priority = {
                "measure_code": code,
                "measure_name": data["measure_name"],
                "current_stars": data["current_star_rating"],
                "gap_to_4_star": data["star_gaps"]["to_4_star"]["current_gap"],
                "members_to_convert": data["star_gaps"]["to_4_star"]["members_to_convert"],
                "priority_level": None,
                "reason": None
            }
            
            if data["current_star_rating"] < 4:
                if data["star_gaps"]["to_4_star"]["current_gap"] <= 5:
                    priority["priority_level"] = "HIGH"
                    priority["reason"] = "Close to 4-star threshold - quick win opportunity"
                elif data["star_gaps"]["to_4_star"]["current_gap"] <= 10:
                    priority["priority_level"] = "MEDIUM"
                    priority["reason"] = "Achievable with focused intervention"
                else:
                    priority["priority_level"] = "LOWER"
                    priority["reason"] = "Significant gap - long-term focus"
            else:
                priority["priority_level"] = "MAINTAIN"
                priority["reason"] = "Already at 4+ stars - maintain performance"
            
            priorities.append(priority)
        
        # Sort by priority level
        priority_order = {"HIGH": 0, "MEDIUM": 1, "LOWER": 2, "MAINTAIN": 3}
        priorities.sort(key=lambda x: priority_order.get(x["priority_level"], 4))
        
        return priorities
    
    def _calculate_stars_potential(self, measures: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate potential Stars improvement"""
        current_weighted = sum(
            m["current_star_rating"] * m["weight"] 
            for m in measures.values()
        ) / sum(m["weight"] for m in measures.values())
        
        # Calculate potential if all reach 4 stars
        potential_4_star = sum(
            max(m["current_star_rating"], 4) * m["weight"]
            for m in measures.values()
        ) / sum(m["weight"] for m in measures.values())
        
        # Calculate potential if all reach 5 stars
        potential_5_star = 5.0
        
        return {
            "current_weighted_stars": round(current_weighted, 2),
            "potential_if_all_4_star": round(potential_4_star, 2),
            "potential_if_all_5_star": potential_5_star,
            "improvement_opportunity": round(potential_4_star - current_weighted, 2)
        }
    
    def _generate_measure_recommendations(self, measures: Dict[str, Any]) -> List[Dict]:
        """Generate recommendations for each measure"""
        recommendations = []
        
        for code, data in measures.items():
            rec = {
                "measure_code": code,
                "current_rate": data["current_rate"],
                "current_stars": data["current_star_rating"],
                "action": None,
                "target": None,
                "expected_impact": None
            }
            
            if data["current_star_rating"] >= 5:
                rec["action"] = "MAINTAIN"
                rec["target"] = f"Keep rate above {data['star_gaps']['to_5_star']['threshold']}%"
                rec["expected_impact"] = "Preserve 5-star performance"
            elif data["current_star_rating"] >= 4:
                rec["action"] = "IMPROVE to 5-star"
                rec["target"] = f"Increase to {data['star_gaps']['to_5_star']['threshold']}%"
                rec["expected_impact"] = f"Convert {data['star_gaps']['to_5_star']['members_to_convert']} members"
            else:
                rec["action"] = "PRIORITY - Reach 4-star"
                rec["target"] = f"Increase to {data['star_gaps']['to_4_star']['threshold']}%"
                rec["expected_impact"] = f"Convert {data['star_gaps']['to_4_star']['members_to_convert']} members"
            
            recommendations.append(rec)
        
        return recommendations
    
    def _calculate_priority_score(self, measure_data: Dict) -> float:
        """Calculate priority score for a measure (higher = more priority)"""
        gap = measure_data["star_gaps"]["to_4_star"]["current_gap"]
        members = measure_data["star_gaps"]["to_4_star"]["members_to_convert"]
        
        # Higher priority for smaller gaps (easier wins)
        gap_score = max(0, 20 - gap) / 20
        
        # Higher priority for measures with more members (bigger impact)
        member_score = min(members, 1000) / 1000
        
        return gap_score * 0.7 + member_score * 0.3
    
    def _create_phased_plan(self, gaps: List[Dict], budget: float) -> List[Dict]:
        """Create a phased improvement plan"""
        phases = []
        remaining_budget = budget
        
        # Phase 1: Quick wins (high priority, small gaps)
        phase1_measures = [g for g in gaps if g["gap_to_4_star"] <= 5]
        if phase1_measures:
            phase1_cost = sum(g["members_needed"] * 25 for g in phase1_measures)  # $25 per member
            phases.append({
                "phase": 1,
                "name": "Quick Wins",
                "duration": "0-3 months",
                "measures": phase1_measures,
                "total_members_to_target": sum(g["members_needed"] for g in phase1_measures),
                "estimated_cost": min(phase1_cost, remaining_budget * 0.3),
                "interventions": ["SMS reminders", "Refill alerts", "90-day supply conversion"],
                "expected_outcome": "Reach 4-star on measures within 5% of threshold"
            })
            remaining_budget -= phases[-1]["estimated_cost"]
        
        # Phase 2: Medium-term improvements
        phase2_measures = [g for g in gaps if 5 < g["gap_to_4_star"] <= 10]
        if phase2_measures:
            phase2_cost = sum(g["members_needed"] * 50 for g in phase2_measures)
            phases.append({
                "phase": 2,
                "name": "Focused Interventions",
                "duration": "3-6 months",
                "measures": phase2_measures,
                "total_members_to_target": sum(g["members_needed"] for g in phase2_measures),
                "estimated_cost": min(phase2_cost, remaining_budget * 0.5),
                "interventions": ["Pharmacist MTM calls", "Medication synchronization", "Mail order conversion"],
                "expected_outcome": "Reach 4-star on measures within 10% of threshold"
            })
            remaining_budget -= phases[-1]["estimated_cost"]
        
        # Phase 3: Intensive programs
        phase3_measures = [g for g in gaps if g["gap_to_4_star"] > 10]
        if phase3_measures:
            phases.append({
                "phase": 3,
                "name": "Intensive Programs",
                "duration": "6-12 months",
                "measures": phase3_measures,
                "total_members_to_target": sum(g["members_needed"] for g in phase3_measures),
                "estimated_cost": remaining_budget,
                "interventions": ["Care coordination", "PAP enrollment", "Barrier assessment", "Home visits"],
                "expected_outcome": "Significant improvement on challenging measures"
            })
        
        return phases
    
    def _calculate_expected_impact(self, phases: List[Dict]) -> Dict[str, Any]:
        """Calculate expected impact from improvement plan"""
        total_members = sum(p["total_members_to_target"] for p in phases)
        total_cost = sum(p["estimated_cost"] for p in phases)
        
        # Estimate conversions by phase
        expected_conversions = 0
        for phase in phases:
            if phase["phase"] == 1:
                expected_conversions += phase["total_members_to_target"] * 0.65
            elif phase["phase"] == 2:
                expected_conversions += phase["total_members_to_target"] * 0.45
            else:
                expected_conversions += phase["total_members_to_target"] * 0.25
        
        return {
            "total_members_targeted": total_members,
            "total_investment": round(total_cost),
            "expected_conversions": int(expected_conversions),
            "conversion_rate": round((expected_conversions / total_members) * 100, 1) if total_members > 0 else 0,
            "cost_per_conversion": round(total_cost / expected_conversions) if expected_conversions > 0 else 0
        }
    
    def _create_timeline(self, phases: List[Dict]) -> List[Dict]:
        """Create timeline milestones"""
        timeline = []
        
        for phase in phases:
            timeline.append({
                "phase": phase["phase"],
                "name": phase["name"],
                "duration": phase["duration"],
                "key_activities": phase["interventions"][:3],
                "milestone": f"Convert {int(phase['total_members_to_target'] * 0.5)} members"
            })
        
        return timeline
    
    def _define_kpis(self, measures_analysis: Dict, phases: List[Dict]) -> List[Dict]:
        """Define KPIs for tracking progress"""
        return [
            {
                "kpi": "Adherence Rate by Measure",
                "frequency": "Weekly",
                "target": "4-star threshold for each measure",
                "current": {m: d["current_rate"] for m, d in measures_analysis.get("measures", {}).items()}
            },
            {
                "kpi": "Members Converted",
                "frequency": "Weekly",
                "target": sum(p["total_members_to_target"] for p in phases),
                "tracking": "Cumulative count of members reaching 80% PDC"
            },
            {
                "kpi": "Intervention Response Rate",
                "frequency": "Monthly",
                "target": "50% response rate",
                "tracking": "Members responding to outreach / total contacted"
            },
            {
                "kpi": "Cost per Conversion",
                "frequency": "Monthly",
                "target": "$100 or less",
                "tracking": "Total intervention spend / members converted"
            }
        ]
    
    def _calculate_member_priority_score(self, pdc: float, member: Dict) -> float:
        """Calculate priority score for an individual member"""
        # Higher score = higher priority for intervention
        
        # Base score from how close to threshold
        if pdc >= 75:
            pdc_score = 100  # Very close to adherent
        elif pdc >= 70:
            pdc_score = 80
        elif pdc >= 65:
            pdc_score = 60
        elif pdc >= 50:
            pdc_score = 40
        else:
            pdc_score = 20
        
        # Bonus for members with more fills (engaged but inconsistent)
        fill_bonus = min(member.get("fill_count", 0) * 5, 20)
        
        return pdc_score + fill_bonus
