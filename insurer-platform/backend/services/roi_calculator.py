"""
ProGen Health Adherence Platform - ROI Calculator Service
Calculate cost savings and return on investment from adherence improvements
"""
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class CostAssumptions:
    """Healthcare cost assumptions by condition"""
    # Diabetes
    diabetes_hospitalization_rate_nonadherent: float = 0.13  # 13%
    diabetes_hospitalization_rate_adherent: float = 0.06     # 6%
    diabetes_hospitalization_cost: float = 15000
    diabetes_er_rate_nonadherent: float = 0.25
    diabetes_er_rate_adherent: float = 0.12
    diabetes_er_cost: float = 2000
    diabetes_complication_rate_nonadherent: float = 0.08
    diabetes_complication_rate_adherent: float = 0.03
    diabetes_complication_cost: float = 25000
    
    # Hypertension
    hypertension_cardiac_rate_nonadherent: float = 0.08
    hypertension_cardiac_rate_adherent: float = 0.03
    hypertension_cardiac_cost: float = 50000
    hypertension_stroke_rate_nonadherent: float = 0.05
    hypertension_stroke_rate_adherent: float = 0.02
    hypertension_stroke_cost: float = 75000
    hypertension_er_rate_nonadherent: float = 0.15
    hypertension_er_rate_adherent: float = 0.08
    hypertension_er_cost: float = 1500
    
    # Cholesterol
    cholesterol_cardiac_rate_nonadherent: float = 0.06
    cholesterol_cardiac_rate_adherent: float = 0.025
    cholesterol_cardiac_cost: float = 50000
    cholesterol_hospitalization_rate_nonadherent: float = 0.05
    cholesterol_hospitalization_rate_adherent: float = 0.02
    cholesterol_hospitalization_cost: float = 20000


class ROICalculator:
    """
    Calculate ROI from medication adherence improvements
    
    Key formulas:
    - Events Prevented = Members Converted × (Non-adherent Rate - Adherent Rate)
    - Cost Savings = Events Prevented × Event Cost
    - ROI = (Total Savings - Program Cost) / Program Cost × 100
    """
    
    def __init__(self, custom_assumptions: CostAssumptions = None):
        self.assumptions = custom_assumptions or CostAssumptions()
    
    def calculate_diabetes_savings(
        self,
        members_converted: int,
        annual: bool = True
    ) -> Dict[str, Any]:
        """Calculate savings from converting non-adherent diabetes patients to adherent"""
        a = self.assumptions
        
        # Hospitalizations prevented
        hosp_rate_diff = a.diabetes_hospitalization_rate_nonadherent - a.diabetes_hospitalization_rate_adherent
        hosp_prevented = members_converted * hosp_rate_diff
        hosp_savings = hosp_prevented * a.diabetes_hospitalization_cost
        
        # ER visits prevented
        er_rate_diff = a.diabetes_er_rate_nonadherent - a.diabetes_er_rate_adherent
        er_prevented = members_converted * er_rate_diff
        er_savings = er_prevented * a.diabetes_er_cost
        
        # Complications prevented
        comp_rate_diff = a.diabetes_complication_rate_nonadherent - a.diabetes_complication_rate_adherent
        comp_prevented = members_converted * comp_rate_diff
        comp_savings = comp_prevented * a.diabetes_complication_cost
        
        total_savings = hosp_savings + er_savings + comp_savings
        
        return {
            "condition": "Diabetes",
            "members_converted": members_converted,
            "events_prevented": {
                "hospitalizations": round(hosp_prevented, 1),
                "er_visits": round(er_prevented, 1),
                "complications": round(comp_prevented, 1)
            },
            "savings_breakdown": {
                "hospitalization_savings": round(hosp_savings),
                "er_savings": round(er_savings),
                "complication_savings": round(comp_savings)
            },
            "total_savings": round(total_savings),
            "savings_per_member_converted": round(total_savings / members_converted) if members_converted > 0 else 0,
            "period": "annual" if annual else "custom"
        }
    
    def calculate_hypertension_savings(
        self,
        members_converted: int,
        annual: bool = True
    ) -> Dict[str, Any]:
        """Calculate savings from converting non-adherent hypertension patients"""
        a = self.assumptions
        
        # Cardiac events prevented
        cardiac_rate_diff = a.hypertension_cardiac_rate_nonadherent - a.hypertension_cardiac_rate_adherent
        cardiac_prevented = members_converted * cardiac_rate_diff
        cardiac_savings = cardiac_prevented * a.hypertension_cardiac_cost
        
        # Strokes prevented
        stroke_rate_diff = a.hypertension_stroke_rate_nonadherent - a.hypertension_stroke_rate_adherent
        stroke_prevented = members_converted * stroke_rate_diff
        stroke_savings = stroke_prevented * a.hypertension_stroke_cost
        
        # ER visits prevented
        er_rate_diff = a.hypertension_er_rate_nonadherent - a.hypertension_er_rate_adherent
        er_prevented = members_converted * er_rate_diff
        er_savings = er_prevented * a.hypertension_er_cost
        
        total_savings = cardiac_savings + stroke_savings + er_savings
        
        return {
            "condition": "Hypertension",
            "members_converted": members_converted,
            "events_prevented": {
                "cardiac_events": round(cardiac_prevented, 1),
                "strokes": round(stroke_prevented, 1),
                "er_visits": round(er_prevented, 1)
            },
            "savings_breakdown": {
                "cardiac_savings": round(cardiac_savings),
                "stroke_savings": round(stroke_savings),
                "er_savings": round(er_savings)
            },
            "total_savings": round(total_savings),
            "savings_per_member_converted": round(total_savings / members_converted) if members_converted > 0 else 0,
            "period": "annual" if annual else "custom"
        }
    
    def calculate_cholesterol_savings(
        self,
        members_converted: int,
        annual: bool = True
    ) -> Dict[str, Any]:
        """Calculate savings from converting non-adherent cholesterol patients"""
        a = self.assumptions
        
        # Cardiac events prevented
        cardiac_rate_diff = a.cholesterol_cardiac_rate_nonadherent - a.cholesterol_cardiac_rate_adherent
        cardiac_prevented = members_converted * cardiac_rate_diff
        cardiac_savings = cardiac_prevented * a.cholesterol_cardiac_cost
        
        # Hospitalizations prevented
        hosp_rate_diff = a.cholesterol_hospitalization_rate_nonadherent - a.cholesterol_hospitalization_rate_adherent
        hosp_prevented = members_converted * hosp_rate_diff
        hosp_savings = hosp_prevented * a.cholesterol_hospitalization_cost
        
        total_savings = cardiac_savings + hosp_savings
        
        return {
            "condition": "Cholesterol",
            "members_converted": members_converted,
            "events_prevented": {
                "cardiac_events": round(cardiac_prevented, 1),
                "hospitalizations": round(hosp_prevented, 1)
            },
            "savings_breakdown": {
                "cardiac_savings": round(cardiac_savings),
                "hospitalization_savings": round(hosp_savings)
            },
            "total_savings": round(total_savings),
            "savings_per_member_converted": round(total_savings / members_converted) if members_converted > 0 else 0,
            "period": "annual" if annual else "custom"
        }
    
    def calculate_comprehensive_roi(
        self,
        diabetes_members_converted: int = 0,
        hypertension_members_converted: int = 0,
        cholesterol_members_converted: int = 0,
        program_cost: float = 500000,  # Default $500K annual investment
        intervention_cost_per_member: float = 50.0
    ) -> Dict[str, Any]:
        """
        Calculate comprehensive ROI across all conditions
        
        This is THE ROI CALCULATOR that justifies the $500K investment
        """
        # Calculate savings by condition
        diabetes = self.calculate_diabetes_savings(diabetes_members_converted) if diabetes_members_converted > 0 else None
        hypertension = self.calculate_hypertension_savings(hypertension_members_converted) if hypertension_members_converted > 0 else None
        cholesterol = self.calculate_cholesterol_savings(cholesterol_members_converted) if cholesterol_members_converted > 0 else None
        
        # Total savings
        total_medical_savings = 0
        if diabetes:
            total_medical_savings += diabetes["total_savings"]
        if hypertension:
            total_medical_savings += hypertension["total_savings"]
        if cholesterol:
            total_medical_savings += cholesterol["total_savings"]
        
        # Total members and intervention costs
        total_members_converted = diabetes_members_converted + hypertension_members_converted + cholesterol_members_converted
        total_intervention_cost = total_members_converted * intervention_cost_per_member
        
        # Total program cost
        total_cost = program_cost + total_intervention_cost
        
        # Net savings and ROI
        net_savings = total_medical_savings - total_cost
        roi_percentage = ((total_medical_savings - total_cost) / total_cost) * 100 if total_cost > 0 else 0
        roi_multiple = total_medical_savings / total_cost if total_cost > 0 else 0
        
        # Break-even analysis
        savings_per_member = total_medical_savings / total_members_converted if total_members_converted > 0 else 0
        break_even_members = int(total_cost / savings_per_member) if savings_per_member > 0 else 0
        
        return {
            "summary": {
                "total_members_converted": total_members_converted,
                "total_medical_savings": round(total_medical_savings),
                "program_cost": round(program_cost),
                "intervention_cost": round(total_intervention_cost),
                "total_cost": round(total_cost),
                "net_savings": round(net_savings),
                "roi_percentage": round(roi_percentage, 1),
                "roi_multiple": round(roi_multiple, 2),
                "profitable": net_savings > 0
            },
            "by_condition": {
                "diabetes": diabetes,
                "hypertension": hypertension,
                "cholesterol": cholesterol
            },
            "break_even": {
                "members_needed": break_even_members,
                "savings_per_member": round(savings_per_member),
                "current_vs_needed": f"{total_members_converted} converted vs {break_even_members} needed"
            },
            "stars_impact": self._estimate_stars_impact(
                diabetes_members_converted,
                hypertension_members_converted,
                cholesterol_members_converted
            ),
            "calculated_at": datetime.now().isoformat()
        }
    
    def project_savings_scenarios(
        self,
        total_members: int,
        current_adherence_rate: float,
        target_adherence_rates: List[float] = [82, 85, 88, 90]
    ) -> Dict[str, Any]:
        """
        Project savings under different improvement scenarios
        """
        scenarios = []
        
        for target_rate in target_adherence_rates:
            if target_rate <= current_adherence_rate:
                continue
            
            rate_improvement = target_rate - current_adherence_rate
            members_to_convert = int(total_members * (rate_improvement / 100))
            
            # Assume even split across conditions for simplicity
            per_condition = members_to_convert // 3
            
            roi = self.calculate_comprehensive_roi(
                diabetes_members_converted=per_condition,
                hypertension_members_converted=per_condition,
                cholesterol_members_converted=per_condition
            )
            
            scenarios.append({
                "target_rate": target_rate,
                "rate_improvement": round(rate_improvement, 1),
                "members_to_convert": members_to_convert,
                "projected_savings": roi["summary"]["total_medical_savings"],
                "projected_roi": roi["summary"]["roi_percentage"],
                "roi_multiple": roi["summary"]["roi_multiple"]
            })
        
        return {
            "current_state": {
                "total_members": total_members,
                "current_adherence_rate": current_adherence_rate,
                "non_adherent_members": int(total_members * (100 - current_adherence_rate) / 100)
            },
            "scenarios": scenarios,
            "recommendation": self._get_scenario_recommendation(scenarios)
        }
    
    def calculate_stars_bonus_value(
        self,
        total_members: int,
        current_stars: float,
        projected_stars: float
    ) -> Dict[str, Any]:
        """
        Calculate the value of Stars rating improvement
        
        CMS Stars bonus payments are approximately:
        - 4 Star: 5% quality bonus
        - 5 Star: 5% quality bonus + marketing advantages
        """
        # Approximate PMPM values
        avg_pmpm_revenue = 1200  # Average MA PMPM
        quality_bonus_rate = 0.05  # 5% for 4+ stars
        
        annual_revenue = total_members * avg_pmpm_revenue * 12
        
        current_bonus = annual_revenue * quality_bonus_rate if current_stars >= 4 else 0
        projected_bonus = annual_revenue * quality_bonus_rate if projected_stars >= 4 else 0
        
        bonus_gain = projected_bonus - current_bonus
        
        return {
            "total_members": total_members,
            "annual_revenue_estimate": round(annual_revenue),
            "current_stars": current_stars,
            "projected_stars": projected_stars,
            "stars_improvement": round(projected_stars - current_stars, 1),
            "current_annual_bonus": round(current_bonus),
            "projected_annual_bonus": round(projected_bonus),
            "annual_bonus_gain": round(bonus_gain),
            "note": "4+ Star rating provides 5% quality bonus payment from CMS"
        }
    
    def _estimate_stars_impact(
        self,
        diabetes_conversions: int,
        hypertension_conversions: int,
        cholesterol_conversions: int
    ) -> Dict[str, Any]:
        """Estimate impact on Stars rating from member conversions"""
        total_conversions = diabetes_conversions + hypertension_conversions + cholesterol_conversions
        
        # Rough estimate: 500 conversions = ~0.5 star improvement
        estimated_star_impact = total_conversions / 1000
        
        return {
            "total_conversions": total_conversions,
            "estimated_star_impact": f"+{round(estimated_star_impact, 2)} stars",
            "medication_adherence_weight": "Triple weighted in CMS Stars",
            "note": "Actual impact depends on baseline and measure mix"
        }
    
    def _get_scenario_recommendation(self, scenarios: List[Dict]) -> str:
        """Generate recommendation based on scenarios"""
        if not scenarios:
            return "No improvement scenarios available"
        
        # Find best ROI scenario
        best_roi = max(scenarios, key=lambda x: x["roi_multiple"])
        
        if best_roi["roi_multiple"] >= 3:
            return f"Strong opportunity: Target {best_roi['target_rate']}% adherence for {best_roi['roi_multiple']}x ROI"
        elif best_roi["roi_multiple"] >= 2:
            return f"Good opportunity: Target {best_roi['target_rate']}% adherence for {best_roi['roi_multiple']}x ROI"
        elif best_roi["roi_multiple"] >= 1:
            return f"Moderate opportunity: Focus on high-impact interventions"
        else:
            return "Consider targeted approach for specific high-risk segments"


# Industry benchmark ROI data
INDUSTRY_ROI_BENCHMARKS = {
    "average_roi_multiple": 3.0,
    "top_quartile_roi": 5.0,
    "bottom_quartile_roi": 1.5,
    "average_savings_per_adherent_member": {
        "diabetes": 4700,
        "hypertension": 3200,
        "cholesterol": 2100
    },
    "source": "NCQA/PQA Industry Studies 2024"
}
