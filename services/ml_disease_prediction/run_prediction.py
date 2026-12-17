"""
Disease Outbreak Prediction CLI

Command-line interface for training models and generating predictions.

Usage:
    python run_prediction.py train --years 2015-2024 --sample 1000
    python run_prediction.py predict --zip 10001 --months 3
    python run_prediction.py report --zips 10001,10002,10003
    python run_prediction.py high-risk --month 2025-06 --threshold 75
"""
import os
import sys
import argparse
import json
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from ml_disease_prediction import DiseasePredictionService


def get_db_path():
    """Get database path."""
    return os.path.abspath(os.path.join(
        os.path.dirname(__file__), '..', '..',
        'insurer-platform', 'progen_adherence.db'
    ))


def train_models(args):
    """Train disease prediction models."""
    print("=" * 80)
    print("  DISEASE OUTBREAK PREDICTION - MODEL TRAINING")
    print("=" * 80)
    
    db_path = get_db_path()
    service = DiseasePredictionService(db_path)
    
    # Parse year range
    if args.years:
        start_year, end_year = map(int, args.years.split('-'))
    else:
        start_year, end_year = 2015, 2024
    
    print(f"\nConfiguration:")
    print(f"  Database: {db_path}")
    print(f"  Training Period: {start_year} - {end_year}")
    print(f"  Sample ZIP codes: {args.sample or 'All'}")
    
    # Train
    results = service.train_models(
        start_year=start_year,
        end_year=end_year,
        sample_zip_count=args.sample,
        save_models=True
    )
    
    service.close()
    
    print("\n" + "=" * 80)
    print("  TRAINING COMPLETE")
    print("=" * 80)
    print(f"\nModels trained for: {', '.join(results['models'].keys())}")
    print(f"Training samples: {results['training_samples']:,}")


def predict_risk(args):
    """Predict disease risk for ZIP codes."""
    print("=" * 80)
    print("  DISEASE OUTBREAK PREDICTION - RISK PREDICTION")
    print("=" * 80)
    
    db_path = get_db_path()
    service = DiseasePredictionService(db_path)
    
    # Parse ZIP codes
    zip_codes = args.zip.split(',')
    
    print(f"\nPredicting for: {', '.join(zip_codes)}")
    print(f"Months ahead: {args.months}")
    
    # Get predictions
    predictions = service.predict_next_months(zip_codes, args.months)
    
    if len(predictions) == 0:
        print("No predictions available. Ensure models are trained.")
        return
    
    # Display results
    print("\n" + "-" * 80)
    for zip_code in zip_codes:
        zip_pred = predictions[predictions['zip_code'] == zip_code]
        print(f"\nZIP {zip_code}:")
        
        for category in service.disease_categories:
            cat_pred = zip_pred[zip_pred['disease_category'] == category]
            if len(cat_pred) > 0:
                avg_risk = cat_pred['risk_score'].mean()
                max_risk = cat_pred['risk_score'].max()
                print(f"  {category:20} - Avg: {avg_risk:5.1f}, Max: {max_risk:5.1f}")
    
    service.close()


def generate_report(args):
    """Generate insurer risk report."""
    print("=" * 80)
    print("  DISEASE OUTBREAK PREDICTION - INSURER REPORT")
    print("=" * 80)
    
    db_path = get_db_path()
    service = DiseasePredictionService(db_path)
    
    # Parse ZIP codes
    zip_codes = args.zips.split(',')
    
    print(f"\nGenerating report for {len(zip_codes)} ZIP codes...")
    
    report = service.generate_insurer_report(zip_codes, months_ahead=3)
    
    # Pretty print report
    print("\n" + "=" * 80)
    print("  RISK REPORT")
    print("=" * 80)
    
    print(f"\nGenerated: {report['generated_at']}")
    print(f"ZIP Codes Analyzed: {report['zip_codes_analyzed']}")
    
    summary = report['risk_summary']
    print(f"\nOverall Risk Summary:")
    print(f"  Average Risk Score: {summary.get('average_risk', 0):.1f}")
    print(f"  Maximum Risk Score: {summary.get('max_risk', 0):.1f}")
    print(f"  Critical Risk Areas: {summary.get('critical_count', 0)}")
    print(f"  High Risk Areas: {summary.get('high_count', 0)}")
    
    if report['high_risk_alerts']:
        print(f"\n⚠️  HIGH RISK ALERTS ({len(report['high_risk_alerts'])}):")
        for alert in report['high_risk_alerts'][:10]:
            print(f"  - ZIP {alert['zip_code']}: {alert['disease_category']} "
                  f"(Risk: {alert['risk_score']}, Confidence: {alert['confidence']}%)")
    
    if report['recommendations']:
        print(f"\n📋 RECOMMENDATIONS:")
        for rec in report['recommendations']:
            print(f"  • {rec}")
    
    # Save full report to JSON
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        print(f"\nFull report saved to: {args.output}")
    
    service.close()


def find_high_risk(args):
    """Find high-risk ZIP codes."""
    print("=" * 80)
    print("  DISEASE OUTBREAK PREDICTION - HIGH RISK AREAS")
    print("=" * 80)
    
    db_path = get_db_path()
    service = DiseasePredictionService(db_path)
    
    # Parse month
    if args.month:
        year, month = map(int, args.month.split('-'))
    else:
        today = datetime.now()
        year, month = today.year, today.month
    
    print(f"\nSearching for high-risk areas...")
    print(f"Target month: {year}-{month:02d}")
    print(f"Risk threshold: {args.threshold}")
    
    high_risk = service.get_high_risk_zips(
        target_year=year,
        target_month=month,
        risk_threshold=args.threshold,
        category=args.category,
        top_n=args.top
    )
    
    if len(high_risk) == 0:
        print("No high-risk areas found with current threshold.")
        return
    
    print(f"\n🔴 TOP {len(high_risk)} HIGH-RISK AREAS:")
    print("-" * 80)
    print(f"{'Rank':<5} {'ZIP':<8} {'Category':<18} {'Risk':<8} {'Confidence':<12}")
    print("-" * 80)
    
    for i, (_, row) in enumerate(high_risk.iterrows(), 1):
        print(f"{i:<5} {row['zip_code']:<8} {row['disease_category']:<18} "
              f"{row['risk_score']:<8.1f} {row.get('confidence', 75):<12.1f}%")
    
    service.close()


def show_profile(args):
    """Show detailed risk profile for a ZIP code."""
    print("=" * 80)
    print("  DISEASE OUTBREAK PREDICTION - ZIP PROFILE")
    print("=" * 80)
    
    db_path = get_db_path()
    service = DiseasePredictionService(db_path)
    
    profile = service.get_zip_risk_profile(args.zip)
    
    demo = profile['demographics']
    print(f"\n📍 ZIP CODE: {args.zip}")
    print(f"   {demo.get('city', 'Unknown')}, {demo.get('state', 'Unknown')}")
    print(f"   Population: {demo.get('population', 'N/A'):,}")
    print(f"   Median Income: ${demo.get('median_income', 0):,}")
    
    env = profile['environmental_factors']
    print(f"\n🌡️  Current Environmental Conditions:")
    print(f"   Temperature: {env.get('temperature', 'N/A')}°C")
    print(f"   Precipitation: {env.get('precipitation', 'N/A')}mm")
    print(f"   Air Quality Index: {env.get('aqi', 'N/A')}")
    print(f"   PM2.5: {env.get('pm25', 'N/A')} µg/m³")
    
    print(f"\n⚠️  Current Disease Risks:")
    for cat, risk in profile['current_risks'].items():
        bar = "█" * int(risk['risk_score'] / 5)
        print(f"   {cat:<18} {bar} {risk['risk_score']:.1f} ({risk['category']})")
    
    print(f"\n📈 6-Month Risk Forecast:")
    for cat, predictions in profile['predicted_risks'].items():
        if predictions:
            trend = [f"{p['risk_score']:.0f}" for p in predictions]
            print(f"   {cat:<18} → {' → '.join(trend)}")
    
    service.close()


def main():
    parser = argparse.ArgumentParser(
        description='Disease Outbreak Prediction System',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  Train models:
    python run_prediction.py train --years 2015-2024 --sample 1000
    
  Predict for specific ZIPs:
    python run_prediction.py predict --zip 10001,90210 --months 3
    
  Generate insurer report:
    python run_prediction.py report --zips 10001,10002,10003 --output report.json
    
  Find high-risk areas:
    python run_prediction.py high-risk --month 2025-06 --threshold 75 --top 50
    
  View ZIP profile:
    python run_prediction.py profile --zip 10001
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command to run')
    
    # Train command
    train_parser = subparsers.add_parser('train', help='Train prediction models')
    train_parser.add_argument('--years', type=str, default='2015-2024',
                              help='Year range for training (e.g., 2015-2024)')
    train_parser.add_argument('--sample', type=int, default=None,
                              help='Number of ZIP codes to sample (default: all)')
    
    # Predict command
    predict_parser = subparsers.add_parser('predict', help='Predict risk for ZIP codes')
    predict_parser.add_argument('--zip', type=str, required=True,
                                help='Comma-separated ZIP codes')
    predict_parser.add_argument('--months', type=int, default=3,
                                help='Months ahead to predict')
    
    # Report command
    report_parser = subparsers.add_parser('report', help='Generate insurer risk report')
    report_parser.add_argument('--zips', type=str, required=True,
                               help='Comma-separated ZIP codes')
    report_parser.add_argument('--output', type=str, default=None,
                               help='Output file for JSON report')
    
    # High-risk command
    high_risk_parser = subparsers.add_parser('high-risk', help='Find high-risk areas')
    high_risk_parser.add_argument('--month', type=str, default=None,
                                   help='Target month (YYYY-MM)')
    high_risk_parser.add_argument('--threshold', type=float, default=75,
                                   help='Minimum risk score')
    high_risk_parser.add_argument('--category', type=str, default=None,
                                   help='Disease category filter')
    high_risk_parser.add_argument('--top', type=int, default=100,
                                   help='Number of results')
    
    # Profile command
    profile_parser = subparsers.add_parser('profile', help='Show ZIP code risk profile')
    profile_parser.add_argument('--zip', type=str, required=True,
                                help='ZIP code to analyze')
    
    args = parser.parse_args()
    
    if args.command == 'train':
        train_models(args)
    elif args.command == 'predict':
        predict_risk(args)
    elif args.command == 'report':
        generate_report(args)
    elif args.command == 'high-risk':
        find_high_risk(args)
    elif args.command == 'profile':
        show_profile(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
