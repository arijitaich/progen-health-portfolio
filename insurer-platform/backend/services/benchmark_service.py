"""
ProGen Health Adherence Platform - Benchmark Service
Industry Intelligence Engine - Provides real-time benchmarks using public CMS/HEDIS data and Gemini AI
"""
# Optional Gemini AI import for live intelligence features
try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    types = None
    GENAI_AVAILABLE = False

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from decimal import Decimal
import json
import logging
import hashlib
import asyncio

logger = logging.getLogger(__name__)


class BenchmarkService:
    """
    Industry Intelligence Engine - The MOAT
    Provides real-time benchmarks using public CMS/HEDIS data and Gemini AI web search.
    """
    
    # ========== STATIC BENCHMARK DATA (Updated Annually) ==========
    
    # HEDIS 2024 National Benchmarks
    HEDIS_2024_BENCHMARKS = {
        "MAD": {  # Medication Adherence - Diabetes
            "measure_name": "Diabetes Medication Adherence",
            "national_mean": 79.2,
            "10th_percentile": 68.5,
            "25th_percentile": 74.2,
            "50th_percentile": 79.8,
            "75th_percentile": 84.1,
            "90th_percentile": 88.3,
            "medicaid_mean": 72.5,
            "medicare_mean": 80.1,
            "commercial_mean": 76.8
        },
        "MAH": {  # Medication Adherence - Hypertension  
            "measure_name": "Hypertension Medication Adherence",
            "national_mean": 81.5,
            "10th_percentile": 72.1,
            "25th_percentile": 77.3,
            "50th_percentile": 82.0,
            "75th_percentile": 86.2,
            "90th_percentile": 90.1,
            "medicaid_mean": 75.0,
            "medicare_mean": 82.8,
            "commercial_mean": 79.2
        },
        "MAC": {  # Medication Adherence - Cholesterol
            "measure_name": "Cholesterol Medication Adherence",
            "national_mean": 78.8,
            "10th_percentile": 67.9,
            "25th_percentile": 73.5,
            "50th_percentile": 79.2,
            "75th_percentile": 84.0,
            "90th_percentile": 88.0,
            "medicaid_mean": 71.2,
            "medicare_mean": 79.5,
            "commercial_mean": 75.8
        }
    }
    
    # CMS Stars 2025 Thresholds
    STARS_THRESHOLDS_2025 = {
        "MAD": {
            "1_star": 0,
            "2_star": 66,
            "3_star": 74,
            "4_star": 80,
            "5_star": 86
        },
        "MAH": {
            "1_star": 0,
            "2_star": 68,
            "3_star": 76,
            "4_star": 82,
            "5_star": 88
        },
        "MAC": {
            "1_star": 0,
            "2_star": 66,
            "3_star": 74,
            "4_star": 80,
            "5_star": 86
        }
    }
    
    # State-Level Adjustments (relative to national mean)
    STATE_ADJUSTMENTS = {
        "CA": {"adjustment": 1.02, "ranking": 12},
        "TX": {"adjustment": 0.97, "ranking": 35},
        "FL": {"adjustment": 0.98, "ranking": 28},
        "NY": {"adjustment": 1.01, "ranking": 18},
        "PA": {"adjustment": 1.00, "ranking": 22},
        "IL": {"adjustment": 0.99, "ranking": 25},
        "OH": {"adjustment": 0.98, "ranking": 30},
        "GA": {"adjustment": 0.96, "ranking": 38},
        "NC": {"adjustment": 0.97, "ranking": 33},
        "MI": {"adjustment": 0.99, "ranking": 27},
        "NJ": {"adjustment": 1.03, "ranking": 8},
        "VA": {"adjustment": 1.01, "ranking": 15},
        "WA": {"adjustment": 1.04, "ranking": 5},
        "AZ": {"adjustment": 0.98, "ranking": 31},
        "MA": {"adjustment": 1.05, "ranking": 3},
        "TN": {"adjustment": 0.95, "ranking": 42},
        "IN": {"adjustment": 0.97, "ranking": 36},
        "MO": {"adjustment": 0.96, "ranking": 39},
        "MD": {"adjustment": 1.02, "ranking": 10},
        "WI": {"adjustment": 1.01, "ranking": 16},
        "CO": {"adjustment": 1.03, "ranking": 7},
        "MN": {"adjustment": 1.06, "ranking": 2},
        "SC": {"adjustment": 0.94, "ranking": 44},
        "AL": {"adjustment": 0.93, "ranking": 47},
        "LA": {"adjustment": 0.92, "ranking": 49},
        "KY": {"adjustment": 0.94, "ranking": 45},
        "OR": {"adjustment": 1.02, "ranking": 11},
        "OK": {"adjustment": 0.93, "ranking": 48},
        "CT": {"adjustment": 1.04, "ranking": 6},
        "UT": {"adjustment": 1.05, "ranking": 4},
        "IA": {"adjustment": 1.02, "ranking": 9},
        "NV": {"adjustment": 0.96, "ranking": 40},
        "AR": {"adjustment": 0.92, "ranking": 50},
        "MS": {"adjustment": 0.91, "ranking": 51},
        "KS": {"adjustment": 0.99, "ranking": 26},
        "NM": {"adjustment": 0.95, "ranking": 43},
        "NE": {"adjustment": 1.01, "ranking": 17},
        "WV": {"adjustment": 0.93, "ranking": 46},
        "ID": {"adjustment": 1.00, "ranking": 21},
        "HI": {"adjustment": 1.07, "ranking": 1},
        "NH": {"adjustment": 1.03, "ranking": 8},
        "ME": {"adjustment": 1.00, "ranking": 20},
        "MT": {"adjustment": 0.99, "ranking": 24},
        "RI": {"adjustment": 1.01, "ranking": 14},
        "DE": {"adjustment": 1.00, "ranking": 19},
        "SD": {"adjustment": 1.00, "ranking": 23},
        "ND": {"adjustment": 1.01, "ranking": 13},
        "AK": {"adjustment": 0.97, "ranking": 34},
        "VT": {"adjustment": 1.02, "ranking": 9},
        "WY": {"adjustment": 0.98, "ranking": 29},
        "DC": {"adjustment": 0.99, "ranking": 32}
    }
    
    # Plan Type Characteristics
    PLAN_TYPE_DATA = {
        "Medicare Advantage": {
            "typical_diabetes_pdc": 80.1,
            "typical_hypertension_pdc": 82.8,
            "typical_cholesterol_pdc": 79.5,
            "population_description": "65+, higher chronic disease prevalence",
            "key_challenges": ["Polypharmacy", "Fixed income cost concerns", "Cognitive decline"],
            "effective_interventions": ["90-day supply", "Mail order", "MTM programs"]
        },
        "Medicaid": {
            "typical_diabetes_pdc": 72.5,
            "typical_hypertension_pdc": 75.0,
            "typical_cholesterol_pdc": 71.2,
            "population_description": "Low-income, high SDOH barriers",
            "key_challenges": ["Transportation", "Housing instability", "Food insecurity"],
            "effective_interventions": ["PAP enrollment", "Community health workers", "Text reminders"]
        },
        "Commercial": {
            "typical_diabetes_pdc": 76.8,
            "typical_hypertension_pdc": 79.2,
            "typical_cholesterol_pdc": 75.8,
            "population_description": "Working age, employer-sponsored",
            "key_challenges": ["High deductibles", "Job changes", "Time constraints"],
            "effective_interventions": ["Digital engagement", "Pharmacy sync", "Employer incentives"]
        }
    }
    
    # Intervention Effectiveness Data (from industry research)
    INTERVENTION_EFFECTIVENESS = {
        "sms_reminder": {
            "name": "SMS Reminders",
            "avg_response_rate": 0.23,
            "avg_pdc_lift": 2.1,
            "cost_per_member": 0.50,
            "best_for": ["Low-risk", "Tech-savvy", "Younger populations"]
        },
        "pharmacist_call": {
            "name": "Pharmacist Outreach Call",
            "avg_response_rate": 0.47,
            "avg_pdc_lift": 5.3,
            "cost_per_member": 15.00,
            "best_for": ["High-risk", "Complex regimens", "Elderly"]
        },
        "mail_order_conversion": {
            "name": "Mail Order Pharmacy Conversion",
            "avg_response_rate": 0.62,
            "avg_pdc_lift": 8.7,
            "cost_per_member": 5.00,
            "best_for": ["Rural", "Transportation barriers", "Stable medications"]
        },
        "pap_enrollment": {
            "name": "Patient Assistance Program Enrollment",
            "avg_response_rate": 0.71,
            "avg_pdc_lift": 12.4,
            "cost_per_member": 25.00,
            "best_for": ["Cost barrier", "Uninsured/underinsured", "High-cost medications"]
        },
        "90_day_supply": {
            "name": "90-Day Supply Conversion",
            "avg_response_rate": 0.58,
            "avg_pdc_lift": 6.2,
            "cost_per_member": 2.00,
            "best_for": ["Stable medications", "Adherent members", "Chronic conditions"]
        },
        "med_sync": {
            "name": "Medication Synchronization",
            "avg_response_rate": 0.54,
            "avg_pdc_lift": 7.8,
            "cost_per_member": 8.00,
            "best_for": ["Multiple medications", "Polypharmacy", "Organized patients"]
        }
    }
    
    def __init__(self, gemini_api_key: str = None):
        self.gemini_api_key = gemini_api_key
        self.client = None
        if gemini_api_key and GENAI_AVAILABLE:
            try:
                self.client = genai.Client(api_key=gemini_api_key)
                self.model_name = "gemini-2.5-flash"
            except Exception as e:
                logger.warning(f"Could not initialize Gemini client: {e}")
        elif gemini_api_key and not GENAI_AVAILABLE:
            logger.warning("google-genai package not installed. Live intelligence features disabled.")
        
        self._cache: Dict[str, tuple] = {}
        self._cache_ttl = timedelta(hours=24)
        
        # ProGen Network Data (grows with clients - THE MOAT)
        self._network_data = {
            "client_count": 0,
            "total_members": 0,
            "aggregated_benchmarks": {},
            "intervention_outcomes": []
        }
    
    # ========== PUBLIC API METHODS ==========
    
    async def get_national_benchmarks(self) -> Dict[str, Any]:
        """Get national HEDIS benchmarks with all context"""
        return {
            "source": "NCQA HEDIS 2024 + CMS Stars 2025",
            "last_official_update": "2024-12-01",
            "measures": self.HEDIS_2024_BENCHMARKS,
            "stars_thresholds": self.STARS_THRESHOLDS_2025,
            "adherence_threshold": 80,
            "notes": {
                "pdc_definition": "Proportion of Days Covered - % of days with medication available",
                "adherent_threshold": "PDC >= 80% is considered adherent",
                "measurement_period": "Rolling 12 months"
            }
        }
    
    async def get_state_benchmarks(self, state_code: str) -> Dict[str, Any]:
        """Get state-specific benchmarks"""
        state_code = state_code.upper()
        state_data = self.STATE_ADJUSTMENTS.get(state_code, {"adjustment": 1.0, "ranking": 26})
        
        # Calculate state-adjusted benchmarks
        state_benchmarks = {}
        for measure, data in self.HEDIS_2024_BENCHMARKS.items():
            state_benchmarks[measure] = {
                "measure_name": data["measure_name"],
                "state_mean": round(data["national_mean"] * state_data["adjustment"], 1),
                "national_mean": data["national_mean"],
                "vs_national": "above" if state_data["adjustment"] > 1 else "below" if state_data["adjustment"] < 1 else "at",
                "state_ranking": state_data["ranking"],
                "percentiles": {
                    "25th": round(data["25th_percentile"] * state_data["adjustment"], 1),
                    "50th": round(data["50th_percentile"] * state_data["adjustment"], 1),
                    "75th": round(data["75th_percentile"] * state_data["adjustment"], 1),
                }
            }
        
        # Try to get AI-enhanced insights
        ai_insights = None
        if self.client:
            ai_insights = await self._get_state_ai_insights(state_code)
        
        return {
            "state": state_code,
            "state_ranking": f"{state_data['ranking']}/51",
            "performance_vs_national": "above" if state_data["adjustment"] > 1 else "below",
            "adjustment_factor": state_data["adjustment"],
            "benchmarks": state_benchmarks,
            "ai_insights": ai_insights,
            "generated_at": datetime.now().isoformat()
        }
    
    async def get_plan_type_benchmarks(self, plan_type: str) -> Dict[str, Any]:
        """Get benchmarks specific to plan type"""
        # Normalize plan type
        plan_type_normalized = self._normalize_plan_type(plan_type)
        plan_data = self.PLAN_TYPE_DATA.get(plan_type_normalized, self.PLAN_TYPE_DATA["Commercial"])
        
        return {
            "plan_type": plan_type_normalized,
            "benchmarks": {
                "MAD": plan_data["typical_diabetes_pdc"],
                "MAH": plan_data["typical_hypertension_pdc"],
                "MAC": plan_data["typical_cholesterol_pdc"]
            },
            "population": plan_data["population_description"],
            "key_challenges": plan_data["key_challenges"],
            "effective_interventions": plan_data["effective_interventions"],
            "all_plan_types": {
                pt: {
                    "diabetes_pdc": d["typical_diabetes_pdc"],
                    "hypertension_pdc": d["typical_hypertension_pdc"],
                    "cholesterol_pdc": d["typical_cholesterol_pdc"]
                }
                for pt, d in self.PLAN_TYPE_DATA.items()
            }
        }
    
    async def compare_to_benchmarks(
        self,
        client_metrics: Dict[str, float],
        plan_type: str,
        state: str,
        member_count: int
    ) -> Dict[str, Any]:
        """
        THE MONEY FEATURE: Compare client performance to all benchmarks
        Returns comprehensive gap analysis with actionable recommendations
        """
        national = self.HEDIS_2024_BENCHMARKS
        stars = self.STARS_THRESHOLDS_2025
        state_data = self.STATE_ADJUSTMENTS.get(state.upper(), {"adjustment": 1.0})
        plan_data = self.PLAN_TYPE_DATA.get(self._normalize_plan_type(plan_type), self.PLAN_TYPE_DATA["Commercial"])
        
        gap_analysis = {}
        
        measure_mapping = {
            "diabetes_pdc": "MAD",
            "hypertension_pdc": "MAH",
            "cholesterol_pdc": "MAC"
        }
        
        for metric_name, client_value in client_metrics.items():
            measure_key = measure_mapping.get(metric_name)
            if not measure_key or measure_key not in national:
                continue
            
            nat_data = national[measure_key]
            star_data = stars[measure_key]
            
            # Calculate percentile ranking
            percentile = self._calculate_percentile(client_value, nat_data)
            
            # Calculate current star rating
            current_stars = self._calculate_star_rating(client_value, star_data)
            
            # Calculate gaps
            gap_to_4_star = max(0, star_data["4_star"] - client_value)
            gap_to_5_star = max(0, star_data["5_star"] - client_value)
            
            # Members needed to convert for 4-star
            members_for_4_star = int((gap_to_4_star / 100) * member_count) if gap_to_4_star > 0 else 0
            
            # State comparison
            state_mean = nat_data["national_mean"] * state_data["adjustment"]
            
            gap_analysis[metric_name] = {
                "measure_code": measure_key,
                "measure_name": nat_data["measure_name"],
                "client_value": client_value,
                "national_mean": nat_data["national_mean"],
                "state_mean": round(state_mean, 1),
                "plan_type_mean": plan_data[f"typical_{metric_name.replace('_pdc', '')}_pdc"] if f"typical_{metric_name.replace('_pdc', '')}_pdc" in str(plan_data) else nat_data["national_mean"],
                "gap_vs_national": round(client_value - nat_data["national_mean"], 1),
                "gap_vs_state": round(client_value - state_mean, 1),
                "percentile_rank": percentile,
                "current_star_rating": current_stars,
                "gap_to_4_star": round(gap_to_4_star, 1),
                "gap_to_5_star": round(gap_to_5_star, 1),
                "members_to_convert_for_4_star": members_for_4_star,
                "status": "above_average" if client_value >= nat_data["national_mean"] else "below_average",
                "quartile": self._get_quartile(percentile)
            }
        
        # Overall assessment
        overall = self._calculate_overall_assessment(gap_analysis, member_count)
        
        # Generate recommendations
        recommendations = await self._generate_recommendations(gap_analysis, plan_type, state)
        
        # Network comparison (THE EXCLUSIVE MOAT)
        network_comparison = self._get_network_comparison(client_metrics)
        
        return {
            "client_metrics": client_metrics,
            "plan_type": plan_type,
            "state": state,
            "member_count": member_count,
            "gap_analysis": gap_analysis,
            "overall_assessment": overall,
            "recommendations": recommendations,
            "network_comparison": network_comparison,
            "benchmark_sources": [
                "NCQA HEDIS 2024",
                "CMS Stars 2025 Cut Points",
                "State Health Rankings 2024",
                "ProGen Network Data" if network_comparison else None
            ],
            "generated_at": datetime.now().isoformat()
        }
    
    async def get_intervention_effectiveness(self) -> Dict[str, Any]:
        """Get intervention effectiveness benchmarks"""
        return {
            "source": "Industry research + ProGen network outcomes",
            "interventions": self.INTERVENTION_EFFECTIVENESS,
            "recommendations_by_barrier": {
                "cost": ["pap_enrollment", "90_day_supply"],
                "access": ["mail_order_conversion", "med_sync"],
                "forgetfulness": ["sms_reminder", "med_sync"],
                "complexity": ["pharmacist_call", "med_sync"],
                "distrust": ["pharmacist_call"]
            },
            "network_outcomes": self._network_data.get("intervention_outcomes", [])
        }
    
    async def get_stars_thresholds(self) -> Dict[str, Any]:
        """Get current CMS Stars thresholds with context"""
        return {
            "year": 2025,
            "source": "CMS Medicare Advantage Stars Program",
            "thresholds": self.STARS_THRESHOLDS_2025,
            "bonus_impact": {
                "4_star_bonus": "5% quality bonus payment",
                "5_star_bonus": "5% quality bonus + double enrollment period",
                "estimated_value_per_star": "$300-500 PMPY"
            },
            "measure_weights": {
                "MAD": "Triple weighted (Part D)",
                "MAH": "Triple weighted (Part D)",
                "MAC": "Triple weighted (Part D)"
            },
            "notes": "Medication adherence measures are among the highest-weighted in Stars"
        }
    
    # ========== NETWORK DATA MANAGEMENT (THE MOAT) ==========
    
    def add_client_to_network(self, client_id: str, metrics: Dict[str, float], member_count: int):
        """Add anonymized client data to network benchmarks"""
        self._network_data["client_count"] += 1
        self._network_data["total_members"] += member_count
        
        # Aggregate benchmarks (weighted by member count)
        for metric, value in metrics.items():
            if metric not in self._network_data["aggregated_benchmarks"]:
                self._network_data["aggregated_benchmarks"][metric] = {
                    "total_weighted": 0,
                    "total_members": 0
                }
            
            self._network_data["aggregated_benchmarks"][metric]["total_weighted"] += value * member_count
            self._network_data["aggregated_benchmarks"][metric]["total_members"] += member_count
        
        logger.info(f"Added client {client_id} to network. Total clients: {self._network_data['client_count']}")
    
    def record_intervention_outcome(self, intervention_type: str, success: bool, pdc_change: float):
        """Record intervention outcome for network learning"""
        self._network_data["intervention_outcomes"].append({
            "type": intervention_type,
            "success": success,
            "pdc_change": pdc_change,
            "timestamp": datetime.now().isoformat()
        })
    
    # ========== PRIVATE HELPER METHODS ==========
    
    def _normalize_plan_type(self, plan_type: str) -> str:
        """Normalize plan type to standard categories"""
        plan_type_lower = plan_type.lower()
        if "medicare" in plan_type_lower or "ma" in plan_type_lower:
            return "Medicare Advantage"
        elif "medicaid" in plan_type_lower:
            return "Medicaid"
        else:
            return "Commercial"
    
    def _calculate_percentile(self, value: float, benchmark_data: Dict) -> int:
        """Calculate percentile ranking"""
        if value >= benchmark_data["90th_percentile"]:
            return 90
        elif value >= benchmark_data["75th_percentile"]:
            return 75
        elif value >= benchmark_data["50th_percentile"]:
            return 50
        elif value >= benchmark_data["25th_percentile"]:
            return 25
        else:
            return 10
    
    def _calculate_star_rating(self, value: float, thresholds: Dict) -> int:
        """Calculate CMS Stars rating"""
        if value >= thresholds["5_star"]:
            return 5
        elif value >= thresholds["4_star"]:
            return 4
        elif value >= thresholds["3_star"]:
            return 3
        elif value >= thresholds["2_star"]:
            return 2
        else:
            return 1
    
    def _get_quartile(self, percentile: int) -> str:
        """Get quartile label from percentile"""
        if percentile >= 75:
            return "Top Quartile"
        elif percentile >= 50:
            return "Second Quartile"
        elif percentile >= 25:
            return "Third Quartile"
        else:
            return "Bottom Quartile"
    
    def _calculate_overall_assessment(self, gap_analysis: Dict, member_count: int) -> Dict:
        """Calculate overall assessment from gap analysis"""
        measures_above = sum(1 for g in gap_analysis.values() if g["status"] == "above_average")
        measures_below = sum(1 for g in gap_analysis.values() if g["status"] == "below_average")
        total_members_to_convert = sum(g["members_to_convert_for_4_star"] for g in gap_analysis.values())
        
        # Calculate potential stars impact
        avg_gap = sum(g["gap_to_4_star"] for g in gap_analysis.values()) / len(gap_analysis) if gap_analysis else 0
        
        if avg_gap == 0:
            stars_impact = "Already at 4+ Stars on medication adherence"
        elif avg_gap <= 3:
            stars_impact = "+0.5 to +1.0 Stars potential (close to thresholds)"
        elif avg_gap <= 6:
            stars_impact = "+0.25 to +0.5 Stars potential with focused effort"
        else:
            stars_impact = "Significant improvement needed across multiple measures"
        
        return {
            "measures_above_average": measures_above,
            "measures_below_average": measures_below,
            "total_measures": len(gap_analysis),
            "total_members_to_convert": total_members_to_convert,
            "conversion_rate_needed": round((total_members_to_convert / member_count) * 100, 1) if member_count > 0 else 0,
            "stars_impact_potential": stars_impact,
            "overall_performance": "Strong" if measures_above > measures_below else "Needs Improvement"
        }
    
    async def _generate_recommendations(self, gap_analysis: Dict, plan_type: str, state: str) -> List[Dict]:
        """Generate prioritized recommendations based on gaps"""
        recommendations = []
        
        for measure, gap in gap_analysis.items():
            if gap["gap_to_4_star"] <= 0:
                continue
            
            rec = {
                "measure": measure,
                "measure_name": gap["measure_name"],
                "priority": "HIGH" if gap["gap_to_4_star"] > 5 else "MEDIUM" if gap["gap_to_4_star"] > 2 else "LOW",
                "current_value": gap["client_value"],
                "target_value": gap["client_value"] + gap["gap_to_4_star"],
                "gap_to_close": gap["gap_to_4_star"],
                "members_to_convert": gap["members_to_convert_for_4_star"],
                "suggested_interventions": [],
                "expected_roi": None
            }
            
            # Suggest interventions based on gap size and plan type
            plan_data = self.PLAN_TYPE_DATA.get(self._normalize_plan_type(plan_type), {})
            effective_interventions = plan_data.get("effective_interventions", [])
            
            if gap["gap_to_4_star"] > 5:
                # Large gap - need high-impact interventions
                rec["suggested_interventions"] = [
                    {
                        "name": "Patient Assistance Program Enrollment",
                        "expected_lift": "12.4%",
                        "cost_per_member": "$25",
                        "priority": "Immediate"
                    },
                    {
                        "name": "Mail Order Pharmacy Conversion",
                        "expected_lift": "8.7%",
                        "cost_per_member": "$5",
                        "priority": "High"
                    },
                    {
                        "name": "Pharmacist MTM Calls",
                        "expected_lift": "5.3%",
                        "cost_per_member": "$15",
                        "priority": "High"
                    }
                ]
            elif gap["gap_to_4_star"] > 2:
                # Medium gap
                rec["suggested_interventions"] = [
                    {
                        "name": "90-Day Supply Conversion",
                        "expected_lift": "6.2%",
                        "cost_per_member": "$2",
                        "priority": "High"
                    },
                    {
                        "name": "Medication Synchronization",
                        "expected_lift": "7.8%",
                        "cost_per_member": "$8",
                        "priority": "Medium"
                    }
                ]
            else:
                # Small gap
                rec["suggested_interventions"] = [
                    {
                        "name": "SMS Reminders",
                        "expected_lift": "2.1%",
                        "cost_per_member": "$0.50",
                        "priority": "Medium"
                    },
                    {
                        "name": "Refill Reminder Calls",
                        "expected_lift": "3.5%",
                        "cost_per_member": "$3",
                        "priority": "Medium"
                    }
                ]
            
            recommendations.append(rec)
        
        # Sort by priority
        priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        recommendations.sort(key=lambda x: priority_order.get(x["priority"], 3))
        
        return recommendations
    
    def _get_network_comparison(self, client_metrics: Dict) -> Optional[Dict]:
        """Get comparison to ProGen network (EXCLUSIVE DATA)"""
        if self._network_data["client_count"] < 3:
            return None
        
        network_benchmarks = {}
        for metric, data in self._network_data["aggregated_benchmarks"].items():
            if data["total_members"] > 0:
                network_benchmarks[metric] = round(
                    data["total_weighted"] / data["total_members"], 1
                )
        
        comparisons = {}
        for metric, client_value in client_metrics.items():
            if metric in network_benchmarks:
                network_value = network_benchmarks[metric]
                comparisons[metric] = {
                    "client_value": client_value,
                    "network_average": network_value,
                    "vs_network": round(client_value - network_value, 1),
                    "status": "above_network" if client_value > network_value else "below_network"
                }
        
        return {
            "network_size": self._network_data["client_count"],
            "total_members_in_network": self._network_data["total_members"],
            "network_benchmarks": network_benchmarks,
            "client_comparison": comparisons,
            "note": "EXCLUSIVE: This benchmark data is based on ProGen client network and not available elsewhere"
        }
    
    async def _get_state_ai_insights(self, state_code: str) -> Optional[Dict]:
        """Get AI-enhanced state insights using Gemini"""
        if not self.client:
            return None
        
        try:
            prompt = f"""
            Provide brief, factual insights about medication adherence in {state_code}:
            1. Any notable state health initiatives for medication adherence
            2. Key SDOH factors affecting adherence in this state
            3. Medicaid expansion status and impact
            
            Keep response concise (under 200 words). Focus on facts that would help a health plan improve member adherence.
            """
            
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    max_output_tokens=1024
                )
            )
            
            return {
                "insights": response.text,
                "generated_at": datetime.now().isoformat()
            }
        except Exception as e:
            logger.warning(f"Could not get AI insights for {state_code}: {e}")
            return None


# Create singleton instance
_benchmark_service: Optional[BenchmarkService] = None

def get_benchmark_service(gemini_api_key: str = None) -> BenchmarkService:
    """Get or create benchmark service instance"""
    global _benchmark_service
    if _benchmark_service is None:
        _benchmark_service = BenchmarkService(gemini_api_key)
    return _benchmark_service
