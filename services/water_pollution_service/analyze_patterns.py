"""
Water Quality Pattern Analysis
Analyzes water quality data for health correlations and seasonal patterns.
"""

import json
import sys
import os
from typing import Dict, List, Any, Optional
from datetime import datetime
from collections import defaultdict


def load_water_data(zip_code: str) -> Optional[Dict]:
    """Load water quality data for a ZIP code"""
    filename = f"water_data_{zip_code}.json"
    
    if not os.path.exists(filename):
        print(f"[Error] No water data found for ZIP {zip_code}")
        print(f"        Run: python water_service.py {zip_code}")
        return None
    
    with open(filename, 'r') as f:
        return json.load(f)


def analyze_seasonal_patterns(records: List[Dict]) -> Dict[str, Any]:
    """Analyze seasonal variations in water quality"""
    
    seasonal_data = {
        "spring": {"wqi": [], "turbidity": [], "nitrate": [], "do": []},  # Mar-May
        "summer": {"wqi": [], "turbidity": [], "nitrate": [], "do": []},  # Jun-Aug
        "fall": {"wqi": [], "turbidity": [], "nitrate": [], "do": []},    # Sep-Nov
        "winter": {"wqi": [], "turbidity": [], "nitrate": [], "do": []}   # Dec-Feb
    }
    
    for record in records:
        month = record.get("month")
        if not month:
            continue
        
        if month in [3, 4, 5]:
            season = "spring"
        elif month in [6, 7, 8]:
            season = "summer"
        elif month in [9, 10, 11]:
            season = "fall"
        else:
            season = "winter"
        
        if record.get("water_quality_index"):
            seasonal_data[season]["wqi"].append(record["water_quality_index"])
        if record.get("turbidity"):
            seasonal_data[season]["turbidity"].append(record["turbidity"])
        if record.get("nitrate"):
            seasonal_data[season]["nitrate"].append(record["nitrate"])
        if record.get("dissolved_oxygen"):
            seasonal_data[season]["do"].append(record["dissolved_oxygen"])
    
    # Calculate seasonal averages
    seasonal_summary = {}
    for season, data in seasonal_data.items():
        seasonal_summary[season] = {
            "avg_wqi": round(sum(data["wqi"]) / len(data["wqi"]), 1) if data["wqi"] else None,
            "avg_turbidity": round(sum(data["turbidity"]) / len(data["turbidity"]), 1) if data["turbidity"] else None,
            "avg_nitrate": round(sum(data["nitrate"]) / len(data["nitrate"]), 2) if data["nitrate"] else None,
            "avg_dissolved_oxygen": round(sum(data["do"]) / len(data["do"]), 1) if data["do"] else None,
            "record_count": len(data["wqi"])
        }
    
    # Identify seasonal risks
    risks = []
    
    # Spring runoff effects
    if seasonal_summary["spring"]["avg_turbidity"] and seasonal_summary["winter"]["avg_turbidity"]:
        if seasonal_summary["spring"]["avg_turbidity"] > seasonal_summary["winter"]["avg_turbidity"] * 1.3:
            risks.append({
                "season": "spring",
                "issue": "High turbidity from runoff",
                "impact": "Increased sediment, potential pathogen transport",
                "health_concern": "May affect treatment efficiency"
            })
    
    # Summer low oxygen
    if seasonal_summary["summer"]["avg_dissolved_oxygen"] and seasonal_summary["winter"]["avg_dissolved_oxygen"]:
        if seasonal_summary["summer"]["avg_dissolved_oxygen"] < seasonal_summary["winter"]["avg_dissolved_oxygen"] * 0.85:
            risks.append({
                "season": "summer",
                "issue": "Reduced dissolved oxygen",
                "impact": "Higher temperatures reduce oxygen capacity",
                "health_concern": "May indicate algal blooms, treatment challenges"
            })
    
    return {
        "seasonal_averages": seasonal_summary,
        "seasonal_risks": risks,
        "worst_season_wqi": min(seasonal_summary.items(), key=lambda x: x[1]["avg_wqi"] or 100)[0] if any(s["avg_wqi"] for s in seasonal_summary.values()) else None
    }


def analyze_contamination_events(records: List[Dict]) -> Dict[str, Any]:
    """Identify potential contamination events"""
    events = []
    
    # EPA Maximum Contaminant Levels
    mcl = {
        "lead": 15,       # ppb
        "arsenic": 10,    # ppb
        "nitrate": 10,    # mg/L
        "turbidity": 4,   # NTU (treatment technique)
        "mercury": 2      # ppb
    }
    
    for record in records:
        exceedances = []
        
        if record.get("lead") and record["lead"] > mcl["lead"]:
            exceedances.append(("lead", record["lead"], mcl["lead"], "ppb"))
        
        if record.get("arsenic") and record["arsenic"] > mcl["arsenic"]:
            exceedances.append(("arsenic", record["arsenic"], mcl["arsenic"], "ppb"))
        
        if record.get("nitrate") and record["nitrate"] > mcl["nitrate"]:
            exceedances.append(("nitrate", record["nitrate"], mcl["nitrate"], "mg/L"))
        
        if record.get("turbidity") and record["turbidity"] > mcl["turbidity"]:
            exceedances.append(("turbidity", record["turbidity"], mcl["turbidity"], "NTU"))
        
        if exceedances:
            events.append({
                "year": record.get("year"),
                "month": record.get("month"),
                "exceedances": [
                    {
                        "contaminant": e[0],
                        "value": e[1],
                        "limit": e[2],
                        "unit": e[3],
                        "exceedance_pct": round((e[1] / e[2] - 1) * 100, 1)
                    }
                    for e in exceedances
                ],
                "data_quality": record.get("data_quality")
            })
    
    # Summarize
    contaminant_counts = defaultdict(int)
    for event in events:
        for exc in event["exceedances"]:
            contaminant_counts[exc["contaminant"]] += 1
    
    return {
        "total_exceedance_events": len(events),
        "events_by_contaminant": dict(contaminant_counts),
        "recent_events": events[-10:] if events else [],
        "exceedance_rate": round(len(events) / len(records) * 100, 1) if records else 0
    }


def healthcare_water_insights(records: List[Dict], seasonal: Dict, contamination: Dict) -> Dict[str, Any]:
    """Generate healthcare-relevant insights from water quality data"""
    
    insights = {
        "vulnerable_populations": [],
        "disease_correlations": [],
        "intervention_recommendations": []
    }
    
    # Check for lead exposure risks
    lead_vals = [r.get("lead") for r in records if r.get("lead")]
    if lead_vals:
        avg_lead = sum(lead_vals) / len(lead_vals)
        max_lead = max(lead_vals)
        
        if max_lead > 10:
            insights["vulnerable_populations"].append({
                "group": "Children under 6",
                "risk": "Lead exposure",
                "concern": "Lead affects cognitive development",
                "lead_avg_ppb": round(avg_lead, 1),
                "lead_max_ppb": round(max_lead, 1)
            })
            insights["vulnerable_populations"].append({
                "group": "Pregnant women",
                "risk": "Lead exposure",
                "concern": "Lead crosses placental barrier",
                "lead_avg_ppb": round(avg_lead, 1)
            })
            insights["disease_correlations"].append({
                "condition": "Developmental delays",
                "mechanism": "Lead neurotoxicity",
                "recommendation": "Screen children for elevated blood lead levels"
            })
    
    # Check for nitrate risks
    nitrate_vals = [r.get("nitrate") for r in records if r.get("nitrate")]
    if nitrate_vals:
        avg_nitrate = sum(nitrate_vals) / len(nitrate_vals)
        max_nitrate = max(nitrate_vals)
        
        if max_nitrate > 5:
            insights["vulnerable_populations"].append({
                "group": "Infants under 6 months",
                "risk": "Nitrate exposure",
                "concern": "Risk of methemoglobinemia (blue baby syndrome)",
                "nitrate_avg_mg_L": round(avg_nitrate, 2),
                "nitrate_max_mg_L": round(max_nitrate, 2)
            })
            
            if max_nitrate > 10:
                insights["intervention_recommendations"].append({
                    "priority": "HIGH",
                    "action": "Alert families with infants about nitrate levels",
                    "reason": f"Maximum nitrate ({max_nitrate:.1f} mg/L) exceeds EPA MCL"
                })
    
    # Arsenic cancer risk
    arsenic_vals = [r.get("arsenic") for r in records if r.get("arsenic")]
    if arsenic_vals:
        avg_arsenic = sum(arsenic_vals) / len(arsenic_vals)
        if avg_arsenic > 5:
            insights["disease_correlations"].append({
                "condition": "Cancer risk (bladder, lung, skin)",
                "mechanism": "Chronic arsenic exposure",
                "risk_level": "elevated" if avg_arsenic > 10 else "moderate",
                "recommendation": "Long-term health monitoring for chronically exposed populations"
            })
    
    # Seasonal health impacts
    seasonal_risks = seasonal.get("seasonal_risks", [])
    for risk in seasonal_risks:
        if risk["season"] == "summer":
            insights["disease_correlations"].append({
                "condition": "Gastrointestinal illness",
                "mechanism": "Summer conditions favor bacterial growth",
                "season": "summer",
                "recommendation": "Enhanced monitoring during warm months"
            })
    
    # Check overall water quality
    wqi_vals = [r.get("water_quality_index") for r in records if r.get("water_quality_index")]
    if wqi_vals:
        avg_wqi = sum(wqi_vals) / len(wqi_vals)
        
        if avg_wqi < 50:
            insights["intervention_recommendations"].append({
                "priority": "HIGH",
                "action": "Public health advisory on water quality",
                "reason": f"Poor overall water quality (WQI: {avg_wqi:.1f})"
            })
        elif avg_wqi < 70:
            insights["intervention_recommendations"].append({
                "priority": "MODERATE",
                "action": "Monitor vulnerable populations more closely",
                "reason": f"Fair water quality (WQI: {avg_wqi:.1f})"
            })
    
    # Contamination frequency insights
    exceedance_rate = contamination.get("exceedance_rate", 0)
    if exceedance_rate > 10:
        insights["intervention_recommendations"].append({
            "priority": "HIGH",
            "action": "Coordinate with water utility on treatment improvements",
            "reason": f"High exceedance rate ({exceedance_rate:.1f}%)"
        })
    
    return insights


def analyze_long_term_trends(records: List[Dict]) -> Dict[str, Any]:
    """Analyze long-term trends in water quality"""
    
    # Group by year
    by_year = defaultdict(list)
    for r in records:
        by_year[r.get("year")].append(r)
    
    years = sorted(by_year.keys())
    if len(years) < 5:
        return {"note": "Insufficient data for trend analysis"}
    
    annual_metrics = {}
    for year in years:
        year_records = by_year[year]
        
        wqi = [r.get("water_quality_index") for r in year_records if r.get("water_quality_index")]
        nitrate = [r.get("nitrate") for r in year_records if r.get("nitrate")]
        lead = [r.get("lead") for r in year_records if r.get("lead")]
        
        annual_metrics[year] = {
            "avg_wqi": round(sum(wqi) / len(wqi), 1) if wqi else None,
            "avg_nitrate": round(sum(nitrate) / len(nitrate), 2) if nitrate else None,
            "avg_lead": round(sum(lead) / len(lead), 1) if lead else None
        }
    
    # Calculate trends
    trends = {}
    
    for metric in ["avg_wqi", "avg_nitrate", "avg_lead"]:
        values = [(y, annual_metrics[y][metric]) for y in years if annual_metrics[y][metric] is not None]
        
        if len(values) >= 5:
            first_half = [v[1] for v in values[:len(values)//2]]
            second_half = [v[1] for v in values[len(values)//2:]]
            
            first_avg = sum(first_half) / len(first_half)
            second_avg = sum(second_half) / len(second_half)
            
            change_pct = ((second_avg - first_avg) / first_avg) * 100 if first_avg else 0
            
            if metric == "avg_wqi":
                trend_dir = "improving" if change_pct > 5 else "declining" if change_pct < -5 else "stable"
            else:
                trend_dir = "improving" if change_pct < -5 else "worsening" if change_pct > 5 else "stable"
            
            trends[metric] = {
                "direction": trend_dir,
                "change_percent": round(change_pct, 1),
                "first_period_avg": round(first_avg, 2),
                "recent_period_avg": round(second_avg, 2)
            }
    
    return {
        "annual_metrics": annual_metrics,
        "trends": trends,
        "data_span_years": len(years)
    }


def print_analysis_report(zip_code: str, data: Dict):
    """Print a formatted analysis report"""
    
    records = data.get("water_quality_records", [])
    
    if not records:
        print(f"No water quality records found for ZIP {zip_code}")
        return
    
    print(f"\n{'='*70}")
    print(f"💧 WATER QUALITY ANALYSIS REPORT - ZIP {zip_code}")
    print(f"{'='*70}")
    
    location = data.get("location", {})
    print(f"\n📍 Location: {location.get('city')}, {location.get('state')}")
    
    period = data.get("period", {})
    print(f"📅 Period: {period.get('start_year')} - {period.get('end_year')}")
    print(f"📊 Records: {len(records)}")
    
    # Data sources
    print(f"\n📡 DATA SOURCES:")
    sources = data.get("sources_status", {})
    for source, status in sources.items():
        emoji = "✅" if status.get("status") == "success" else "❌"
        print(f"   {emoji} {source}: {status.get('records', 0)} records ({status.get('data_type', 'unknown')})")
    
    # Seasonal analysis
    print(f"\n🌡️ SEASONAL PATTERNS:")
    seasonal = analyze_seasonal_patterns(records)
    for season, metrics in seasonal["seasonal_averages"].items():
        if metrics["avg_wqi"]:
            print(f"   {season.capitalize():8} - WQI: {metrics['avg_wqi']:5.1f}, Turbidity: {metrics['avg_turbidity'] or 'N/A':5}, DO: {metrics['avg_dissolved_oxygen'] or 'N/A'} mg/L")
    
    if seasonal.get("seasonal_risks"):
        print(f"\n   ⚠️ Seasonal Risks:")
        for risk in seasonal["seasonal_risks"]:
            print(f"      • {risk['season'].capitalize()}: {risk['issue']}")
            print(f"        Impact: {risk['impact']}")
    
    # Contamination analysis
    print(f"\n🧪 CONTAMINATION ANALYSIS:")
    contamination = analyze_contamination_events(records)
    print(f"   Total exceedance events: {contamination['total_exceedance_events']}")
    print(f"   Exceedance rate: {contamination['exceedance_rate']:.1f}%")
    
    if contamination.get("events_by_contaminant"):
        print(f"   By contaminant:")
        for cont, count in contamination["events_by_contaminant"].items():
            print(f"      • {cont.capitalize()}: {count} events")
    
    # Long-term trends
    print(f"\n📈 LONG-TERM TRENDS:")
    trends = analyze_long_term_trends(records)
    
    if "trends" in trends:
        for metric, trend_data in trends["trends"].items():
            metric_name = metric.replace("avg_", "").replace("_", " ").title()
            emoji = "↗️" if "improving" in trend_data["direction"] else "↘️" if "worsening" in trend_data["direction"] or "declining" in trend_data["direction"] else "➡️"
            print(f"   {emoji} {metric_name}: {trend_data['direction']} ({trend_data['change_percent']:+.1f}%)")
    
    # Healthcare insights
    print(f"\n🏥 HEALTHCARE INSIGHTS:")
    insights = healthcare_water_insights(records, seasonal, contamination)
    
    if insights.get("vulnerable_populations"):
        print(f"\n   👥 Vulnerable Populations at Risk:")
        for pop in insights["vulnerable_populations"]:
            print(f"      • {pop['group']}: {pop['risk']}")
            print(f"        {pop['concern']}")
    
    if insights.get("disease_correlations"):
        print(f"\n   🔬 Disease Correlations:")
        for disease in insights["disease_correlations"]:
            print(f"      • {disease['condition']}")
            print(f"        Mechanism: {disease['mechanism']}")
    
    if insights.get("intervention_recommendations"):
        print(f"\n   📋 Intervention Recommendations:")
        for rec in insights["intervention_recommendations"]:
            priority_emoji = "🔴" if rec["priority"] == "HIGH" else "🟡" if rec["priority"] == "MODERATE" else "🟢"
            print(f"      {priority_emoji} [{rec['priority']}] {rec['action']}")
            print(f"         Reason: {rec['reason']}")
    
    print(f"\n{'='*70}")


def main():
    """Main analysis entry point"""
    zip_code = "10001"
    
    if len(sys.argv) > 1:
        zip_code = sys.argv[1]
    
    print(f"\n🔍 Loading water quality data for ZIP {zip_code}...")
    
    data = load_water_data(zip_code)
    
    if data:
        print_analysis_report(zip_code, data)
        
        # Save analysis results
        records = data.get("water_quality_records", [])
        if records:
            seasonal = analyze_seasonal_patterns(records)
            contamination = analyze_contamination_events(records)
            trends = analyze_long_term_trends(records)
            insights = healthcare_water_insights(records, seasonal, contamination)
            
            analysis = {
                "zip_code": zip_code,
                "analysis_date": datetime.now().isoformat(),
                "seasonal_patterns": seasonal,
                "contamination_analysis": contamination,
                "long_term_trends": trends,
                "healthcare_insights": insights
            }
            
            analysis_file = f"water_analysis_{zip_code}.json"
            with open(analysis_file, 'w') as f:
                json.dump(analysis, f, indent=2)
            
            print(f"\n📁 Full analysis saved to: {analysis_file}")


if __name__ == "__main__":
    main()
