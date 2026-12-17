"""
Monthly Disease Forecast - All Diseases, All Months
Generates a comprehensive forecast table for insurers
"""

import sys
import argparse
from datetime import datetime
from population_estimates import PopulationEstimatesService


def generate_monthly_forecast(zip_code: str, year: int):
    """Generate monthly predictions for all diseases"""
    
    service = PopulationEstimatesService(zip_code=zip_code)
    
    if not service.models:
        print(f"No trained models found for ZIP {zip_code}")
        print("Run: python on_demand_training.py {zip_code} --years 20")
        return
    
    # Get census data
    census = service.get_census_data(zip_code)
    population = census['total_population'] if census else 0
    
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    diseases = sorted(service.models.keys())
    
    # ===== PREDICTED CASES TABLE =====
    print("\n" + "=" * 160)
    print(f"  PREDICTED DISEASE CASES BY MONTH - ZIP {zip_code} - {year}")
    print("=" * 160)
    print(f"\nPopulation: {population:,}")
    print()
    
    # Header
    header = f"{'Disease':<35}" + "".join([f'{m:>10}' for m in months]) + f"{'ANNUAL':>12}"
    print(header)
    print("-" * 160)
    
    # Store all predictions
    all_predictions = {}
    
    for disease in diseases:
        row = f'{disease[:34]:<35}'
        annual_total = 0
        monthly_cases = []
        
        for month in range(1, 13):
            est = service.generate_estimate(disease, zip_code, year, month)
            cases = est.predicted_cases if est else 0
            annual_total += cases
            monthly_cases.append(cases)
            row += f'{cases:>10.1f}'
        
        row += f'{annual_total:>12.1f}'
        print(row)
        
        all_predictions[disease] = {
            'monthly_cases': monthly_cases,
            'annual_cases': annual_total
        }
    
    print("-" * 160)
    
    # Monthly totals
    row = f"{'TOTAL ALL DISEASES':<35}"
    monthly_totals = []
    for month_idx in range(12):
        total = sum(all_predictions[d]['monthly_cases'][month_idx] for d in diseases)
        monthly_totals.append(total)
        row += f'{total:>10.1f}'
    row += f'{sum(monthly_totals):>12.1f}'
    print(row)
    print("-" * 160)
    
    # ===== INCIDENCE RATES TABLE =====
    print("\n" + "=" * 160)
    print(f"  INCIDENCE RATES PER 100,000 POPULATION BY MONTH - ZIP {zip_code} - {year}")
    print("=" * 160)
    print()
    print(header)
    print("-" * 160)
    
    for disease in diseases:
        row = f'{disease[:34]:<35}'
        annual_rate = 0
        
        for month in range(1, 13):
            est = service.generate_estimate(disease, zip_code, year, month)
            rate = est.incidence_rate_per_100k if est else 0
            annual_rate += rate
            row += f'{rate:>10.2f}'
        
        row += f'{annual_rate:>12.2f}'
        print(row)
    
    print("-" * 160)
    
    # ===== RISK LEVELS TABLE =====
    print("\n" + "=" * 160)
    print(f"  RISK LEVELS BY MONTH - ZIP {zip_code} - {year}")
    print("=" * 160)
    print()
    
    # Risk level abbreviations
    risk_abbrev = {'Low': 'LOW', 'Moderate': 'MOD', 'High': 'HIGH', 'Very High': 'V.HI'}
    
    header = f"{'Disease':<35}" + "".join([f'{m:>10}' for m in months])
    print(header)
    print("-" * 160)
    
    for disease in diseases:
        row = f'{disease[:34]:<35}'
        
        for month in range(1, 13):
            est = service.generate_estimate(disease, zip_code, year, month)
            risk = risk_abbrev.get(est.risk_level, '---') if est else '---'
            row += f'{risk:>10}'
        
        print(row)
    
    print("-" * 160)
    
    # ===== SEASONAL PATTERNS =====
    print("\n" + "=" * 100)
    print(f"  SEASONAL PATTERNS & PEAK MONTHS")
    print("=" * 100)
    print()
    print(f"{'Disease':<35} {'Peak Month':<12} {'Peak Cases':>12} {'Low Month':<12} {'Low Cases':>12}")
    print("-" * 100)
    
    for disease in diseases:
        monthly = all_predictions[disease]['monthly_cases']
        peak_idx = monthly.index(max(monthly))
        low_idx = monthly.index(min(monthly))
        
        print(f"{disease[:34]:<35} {months[peak_idx]:<12} {monthly[peak_idx]:>12.1f} {months[low_idx]:<12} {monthly[low_idx]:>12.1f}")
    
    print("-" * 100)
    
    # ===== SUMMARY STATS =====
    print("\n" + "=" * 100)
    print(f"  ANNUAL SUMMARY - ZIP {zip_code}")
    print("=" * 100)
    print()
    print(f"  Total Population:              {population:>12,}")
    print(f"  Total Predicted Cases (Year):  {sum(monthly_totals):>12.1f}")
    print(f"  Total Rate per 100K (Year):    {(sum(monthly_totals)/population)*100000:>12.2f}")
    print(f"  Average Cases per Month:       {sum(monthly_totals)/12:>12.1f}")
    print(f"  Diseases Tracked:              {len(diseases):>12}")
    print()
    
    # Highest risk months
    peak_month_idx = monthly_totals.index(max(monthly_totals))
    low_month_idx = monthly_totals.index(min(monthly_totals))
    print(f"  Highest Risk Month:            {months[peak_month_idx]:>12} ({monthly_totals[peak_month_idx]:.1f} cases)")
    print(f"  Lowest Risk Month:             {months[low_month_idx]:>12} ({monthly_totals[low_month_idx]:.1f} cases)")
    print()


def main():
    parser = argparse.ArgumentParser(description='Generate monthly disease forecast')
    parser.add_argument('zip_code', help='ZIP code to analyze')
    parser.add_argument('--year', type=int, default=datetime.now().year + 1, help='Year for forecast (default: next year)')
    
    args = parser.parse_args()
    generate_monthly_forecast(args.zip_code, args.year)


if __name__ == '__main__':
    main()
