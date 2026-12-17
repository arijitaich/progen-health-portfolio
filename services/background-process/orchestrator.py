"""
Main Orchestrator Service for Background Data Fetching
Coordinates all data services to fetch 20 years of environmental data
for all ZIP codes in the database
"""

import asyncio
import logging
import sys
import os
from datetime import datetime, date
from typing import List, Dict, Optional
import uuid
import json
import time

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db_schema import create_all_tables, get_all_zip_codes, get_connection, DB_PATH
from climate_fetcher import fetch_climate_for_zips
from pollution_fetcher import fetch_pollution_for_zips
from water_fetcher import fetch_water_for_zips

# Configure logging with file and console output
LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

log_filename = datetime.now().strftime("fetch_run_%Y%m%d_%H%M%S.log")
log_filepath = os.path.join(LOG_DIR, log_filename)

# Create formatters and handlers
file_formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
console_formatter = logging.Formatter(
    '%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%H:%M:%S'
)

# File handler - detailed logging
file_handler = logging.FileHandler(log_filepath, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(file_formatter)

# Console handler - summary logging
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(console_formatter)

# Root logger setup
logging.basicConfig(
    level=logging.DEBUG,
    handlers=[file_handler, console_handler]
)

logger = logging.getLogger("Orchestrator")


class DataFetchOrchestrator:
    """
    Orchestrates the fetching of environmental data from all services
    - Climate data (Open-Meteo Historical Weather)
    - Air pollution data (Open-Meteo CAMS + EPA Model)
    - Water quality data (EPA Model)
    
    Smart fetching: Only fetches months not already in database
    """
    
    def __init__(self, start_year: int = 2005, batch_size: int = 100):
        self.start_year = start_year
        self.batch_size = batch_size
        self.run_id = str(uuid.uuid4())[:8]
        self.started_at = None
        self.results = {}
        
    def log_run_start(self, total_zips: int, data_types: List[str]):
        """Log the start of a fetch run"""
        conn = get_connection()
        cursor = conn.cursor()
        
        for data_type in data_types:
            cursor.execute("""
                INSERT INTO fetch_run_log (
                    run_id, data_type, started_at, total_zips, status
                ) VALUES (?, ?, ?, ?, 'running')
            """, (self.run_id, data_type, datetime.now(), total_zips))
        
        conn.commit()
        conn.close()
    
    def log_run_complete(self, data_type: str, results: Dict):
        """Log the completion of a data type fetch"""
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE fetch_run_log SET
                completed_at = ?,
                processed_zips = ?,
                total_records_fetched = ?,
                total_records_inserted = ?,
                errors_count = ?,
                status = ?,
                error_log = ?
            WHERE run_id = ? AND data_type = ?
        """, (
            datetime.now(),
            results.get("processed_zips", 0),
            results.get("total_months_fetched", 0),
            results.get("total_records_inserted", 0),
            len(results.get("errors", [])),
            "completed" if not results.get("errors") else "completed_with_errors",
            json.dumps(results.get("errors", [])[:100]) if results.get("errors") else None,
            self.run_id,
            data_type
        ))
        
        conn.commit()
        conn.close()
    
    async def run_climate_fetch(self, zip_codes: List[str]) -> Dict:
        """Run climate data fetch for all ZIP codes"""
        logger.info("=" * 70)
        logger.info("CLIMATE DATA FETCH - Starting")
        logger.info(f"ZIP codes to process: {len(zip_codes)}")
        logger.info(f"Date range: {self.start_year}-01 to present")
        logger.info("=" * 70)
        
        start_time = time.time()
        
        try:
            results = await fetch_climate_for_zips(
                zip_codes, 
                start_year=self.start_year,
                batch_size=self.batch_size
            )
            
            elapsed = time.time() - start_time
            logger.info(f"CLIMATE FETCH COMPLETE in {elapsed:.1f}s")
            logger.info(f"  Processed: {results['processed_zips']}/{results['total_zips']} ZIPs")
            logger.info(f"  Records inserted: {results['total_records_inserted']}")
            logger.info(f"  Errors: {len(results.get('errors', []))}")
            
            self.log_run_complete("climate", results)
            return results
            
        except Exception as e:
            logger.error(f"Climate fetch failed: {e}")
            return {"error": str(e), "processed_zips": 0, "total_records_inserted": 0}
    
    async def run_pollution_fetch(self, zip_codes: List[str]) -> Dict:
        """Run air pollution data fetch for all ZIP codes"""
        logger.info("=" * 70)
        logger.info("AIR POLLUTION DATA FETCH - Starting")
        logger.info(f"ZIP codes to process: {len(zip_codes)}")
        logger.info(f"Date range: {self.start_year}-01 to present")
        logger.info("  2022+: Open-Meteo CAMS (real data)")
        logger.info("  Pre-2022: EPA Regional Model (estimated)")
        logger.info("=" * 70)
        
        start_time = time.time()
        
        try:
            results = await fetch_pollution_for_zips(
                zip_codes,
                start_year=self.start_year,
                batch_size=self.batch_size
            )
            
            elapsed = time.time() - start_time
            logger.info(f"POLLUTION FETCH COMPLETE in {elapsed:.1f}s")
            logger.info(f"  Processed: {results['processed_zips']}/{results['total_zips']} ZIPs")
            logger.info(f"  Records inserted: {results['total_records_inserted']}")
            logger.info(f"  Errors: {len(results.get('errors', []))}")
            
            self.log_run_complete("pollution", results)
            return results
            
        except Exception as e:
            logger.error(f"Pollution fetch failed: {e}")
            return {"error": str(e), "processed_zips": 0, "total_records_inserted": 0}
    
    async def run_water_fetch(self, zip_codes: List[str]) -> Dict:
        """Run water quality data fetch for all ZIP codes"""
        logger.info("=" * 70)
        logger.info("WATER QUALITY DATA FETCH - Starting")
        logger.info(f"ZIP codes to process: {len(zip_codes)}")
        logger.info(f"Date range: {self.start_year}-01 to present")
        logger.info("  Data source: EPA Regional Model")
        logger.info("=" * 70)
        
        start_time = time.time()
        
        try:
            results = await fetch_water_for_zips(
                zip_codes,
                start_year=self.start_year,
                batch_size=self.batch_size
            )
            
            elapsed = time.time() - start_time
            logger.info(f"WATER FETCH COMPLETE in {elapsed:.1f}s")
            logger.info(f"  Processed: {results['processed_zips']}/{results['total_zips']} ZIPs")
            logger.info(f"  Records inserted: {results['total_records_inserted']}")
            logger.info(f"  Errors: {len(results.get('errors', []))}")
            
            self.log_run_complete("water", results)
            return results
            
        except Exception as e:
            logger.error(f"Water fetch failed: {e}")
            return {"error": str(e), "processed_zips": 0, "total_records_inserted": 0}
    
    async def run_all(self, 
                      zip_codes: Optional[List[str]] = None,
                      skip_climate: bool = False,
                      skip_pollution: bool = False,
                      skip_water: bool = False) -> Dict:
        """
        Run all data fetchers
        
        Args:
            zip_codes: List of ZIP codes to process. If None, fetches all from DB.
            skip_climate: Skip climate data fetch
            skip_pollution: Skip pollution data fetch
            skip_water: Skip water data fetch
        """
        self.started_at = datetime.now()
        
        logger.info("=" * 70)
        logger.info("PROGEN HEALTH - ENVIRONMENTAL DATA FETCH SERVICE")
        logger.info("=" * 70)
        logger.info(f"Run ID: {self.run_id}")
        logger.info(f"Started: {self.started_at}")
        logger.info(f"Database: {DB_PATH}")
        logger.info(f"Log file: {log_filepath}")
        logger.info("")
        
        # Initialize database tables
        logger.info("Initializing database schema...")
        create_all_tables()
        
        # Get ZIP codes
        if zip_codes is None:
            logger.info("Fetching all ZIP codes from database...")
            zip_codes = get_all_zip_codes()
        
        total_zips = len(zip_codes)
        logger.info(f"Total ZIP codes to process: {total_zips}")
        
        # Calculate expected records
        today = date.today()
        months_per_zip = (today.year - self.start_year) * 12 + today.month
        expected_records = total_zips * months_per_zip
        logger.info(f"Maximum records per data type: {expected_records:,} ({months_per_zip} months × {total_zips} ZIPs)")
        logger.info("")
        
        # Log run start
        data_types = []
        if not skip_climate: data_types.append("climate")
        if not skip_pollution: data_types.append("pollution")
        if not skip_water: data_types.append("water")
        
        self.log_run_start(total_zips, data_types)
        
        # Run fetchers sequentially
        results = {
            "run_id": self.run_id,
            "started_at": self.started_at.isoformat(),
            "total_zips": total_zips,
            "data_types": {}
        }
        
        if not skip_climate:
            results["data_types"]["climate"] = await self.run_climate_fetch(zip_codes)
        
        if not skip_pollution:
            results["data_types"]["pollution"] = await self.run_pollution_fetch(zip_codes)
        
        if not skip_water:
            results["data_types"]["water"] = await self.run_water_fetch(zip_codes)
        
        # Final summary
        completed_at = datetime.now()
        elapsed = (completed_at - self.started_at).total_seconds()
        
        total_inserted = sum(
            r.get("total_records_inserted", 0) 
            for r in results["data_types"].values()
        )
        total_errors = sum(
            len(r.get("errors", [])) 
            for r in results["data_types"].values()
        )
        
        logger.info("")
        logger.info("=" * 70)
        logger.info("FETCH RUN COMPLETE")
        logger.info("=" * 70)
        logger.info(f"Run ID: {self.run_id}")
        logger.info(f"Duration: {elapsed:.1f} seconds ({elapsed/60:.1f} minutes)")
        logger.info(f"Total records inserted: {total_inserted:,}")
        logger.info(f"Total errors: {total_errors}")
        logger.info("")
        
        for dtype, dresults in results["data_types"].items():
            logger.info(f"  {dtype.upper()}:")
            logger.info(f"    Processed: {dresults.get('processed_zips', 0)} ZIPs")
            logger.info(f"    Inserted: {dresults.get('total_records_inserted', 0):,} records")
            logger.info(f"    Errors: {len(dresults.get('errors', []))}")
        
        logger.info("")
        logger.info(f"Log saved to: {log_filepath}")
        logger.info("=" * 70)
        
        results["completed_at"] = completed_at.isoformat()
        results["elapsed_seconds"] = elapsed
        results["total_records_inserted"] = total_inserted
        results["total_errors"] = total_errors
        
        return results


def print_database_stats():
    """Print current database statistics"""
    conn = get_connection()
    cursor = conn.cursor()
    
    print("\n" + "=" * 60)
    print("DATABASE STATISTICS")
    print("=" * 60)
    
    tables = [
        ("climate_monthly_data", "Climate"),
        ("pollution_monthly_data", "Air Pollution"),
        ("water_monthly_data", "Water Quality"),
    ]
    
    for table, name in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            
            cursor.execute(f"SELECT COUNT(DISTINCT zip_code) FROM {table}")
            zips = cursor.fetchone()[0]
            
            cursor.execute(f"SELECT MIN(year), MAX(year) FROM {table}")
            years = cursor.fetchone()
            
            print(f"\n{name}:")
            print(f"  Total records: {count:,}")
            print(f"  ZIP codes: {zips:,}")
            if years[0]:
                print(f"  Year range: {years[0]} - {years[1]}")
        except Exception as e:
            print(f"\n{name}: Table not found or error: {e}")
    
    conn.close()
    print("\n" + "=" * 60)


async def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="ProGen Health Environmental Data Fetch Service")
    parser.add_argument("--start-year", type=int, default=2005, help="Start year for data fetch (default: 2005)")
    parser.add_argument("--batch-size", type=int, default=100, help="Batch size for processing (default: 100)")
    parser.add_argument("--zip-codes", nargs="*", help="Specific ZIP codes to process (default: all)")
    parser.add_argument("--skip-climate", action="store_true", help="Skip climate data fetch")
    parser.add_argument("--skip-pollution", action="store_true", help="Skip pollution data fetch")
    parser.add_argument("--skip-water", action="store_true", help="Skip water data fetch")
    parser.add_argument("--stats-only", action="store_true", help="Only show database statistics")
    parser.add_argument("--limit", type=int, help="Limit number of ZIP codes to process")
    
    args = parser.parse_args()
    
    if args.stats_only:
        print_database_stats()
        return
    
    orchestrator = DataFetchOrchestrator(
        start_year=args.start_year,
        batch_size=args.batch_size
    )
    
    zip_codes = args.zip_codes
    if args.limit and not zip_codes:
        all_zips = get_all_zip_codes()
        zip_codes = all_zips[:args.limit]
    
    results = await orchestrator.run_all(
        zip_codes=zip_codes,
        skip_climate=args.skip_climate,
        skip_pollution=args.skip_pollution,
        skip_water=args.skip_water
    )
    
    # Save results to JSON
    results_file = os.path.join(LOG_DIR, f"results_{orchestrator.run_id}.json")
    with open(results_file, "w") as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"\nResults saved to: {results_file}")
    
    # Show final stats
    print_database_stats()


if __name__ == "__main__":
    asyncio.run(main())
