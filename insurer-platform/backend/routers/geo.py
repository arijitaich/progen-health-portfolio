"""
ProGen Health Adherence Platform - Geospatial Router
Google Maps Platform integration for location intelligence
"""
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
import httpx
import os
import json
import sqlite3
from math import radians, sin, cos, sqrt, atan2

from auth import get_current_active_user
from models import User
from config import settings

router = APIRouter(prefix="/api/geo", tags=["Geospatial"])

# Path to the main database with Census data - use absolute path relative to this file
CENSUS_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "progen_adherence.db")

# Google Maps API Key from settings
GOOGLE_MAPS_API_KEY = settings.google_maps_api_key


class GeoLocation(BaseModel):
    lat: float
    lng: float
    address: Optional[str] = None


class PlaceResult(BaseModel):
    place_id: str
    name: str
    address: str
    lat: float
    lng: float
    rating: Optional[float] = None
    total_ratings: Optional[int] = None
    types: List[str] = []
    is_open: Optional[bool] = None
    distance_meters: Optional[int] = None
    distance_text: Optional[str] = None
    duration_seconds: Optional[int] = None
    duration_text: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None


class DistanceResult(BaseModel):
    origin: str
    destination: str
    distance_meters: int
    distance_text: str
    duration_seconds: int
    duration_text: str
    mode: str


class GeoAnalysisRequest(BaseModel):
    zip_code: str
    patient_address: Optional[str] = None
    search_radius_miles: float = 10.0
    include_pharmacies: bool = True
    include_hospitals: bool = True
    include_urgent_care: bool = True
    include_grocery: bool = True  # Enable grocery search by default for food access detection
    travel_mode: str = "driving"  # driving, walking, transit


class GeoAnalysisResponse(BaseModel):
    center: GeoLocation
    pharmacies: List[PlaceResult] = []
    hospitals: List[PlaceResult] = []
    urgent_care: List[PlaceResult] = []
    grocery_stores: List[PlaceResult] = []
    nearest_pharmacy: Optional[PlaceResult] = None
    nearest_hospital: Optional[PlaceResult] = None
    nearest_grocery: Optional[PlaceResult] = None  # For food desert detection
    access_score: float = 0.0
    access_level: str = "unknown"
    barriers: List[str] = []
    map_bounds: Dict[str, float] = {}
    travel_mode: str = "driving"


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in meters"""
    R = 6371000  # Earth's radius in meters
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c


@router.get("/geocode")
async def geocode_address(
    address: str = Query(..., description="Address or ZIP code to geocode"),
    current_user: User = Depends(get_current_active_user)
) -> GeoLocation:
    """
    Convert an address or ZIP code to lat/lng coordinates using Google Geocoding API
    """
    if not GOOGLE_MAPS_API_KEY:
        raise HTTPException(status_code=503, detail="Google Maps API key not configured")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={
                    "address": address,
                    "key": GOOGLE_MAPS_API_KEY
                }
            )
            data = response.json()
            
            # Check for API errors
            status = data.get("status", "")
            if status == "REQUEST_DENIED":
                print(f"[GEO] Geocoding denied: {data.get('error_message', 'Unknown error')}")
                raise HTTPException(status_code=503, detail=f"Google Geocoding API error: {data.get('error_message', 'Request denied')}")
            
            if status != "OK" or not data.get("results"):
                raise HTTPException(status_code=404, detail=f"Location not found: {address}")
            
            result = data["results"][0]
            location = result["geometry"]["location"]
            
            print(f"[GEO] Geocoded '{address}' -> {location['lat']}, {location['lng']}")
            
            return GeoLocation(
                lat=location["lat"],
                lng=location["lng"],
                address=result.get("formatted_address")
            )
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="Google Geocoding API timeout")
        except HTTPException:
            raise
        except Exception as e:
            print(f"[GEO] Geocoding error: {e}")
            raise HTTPException(status_code=500, detail=f"Geocoding failed: {str(e)}")


async def fallback_geocode(address: str) -> GeoLocation:
    """Fallback geocoding using approximate ZIP code centers"""
    # Common ZIP code approximate coordinates (expandable)
    zip_coords = {
        "10001": (40.7484, -73.9967),  # NYC Manhattan
        "10002": (40.7157, -73.9863),
        "90210": (34.0901, -118.4065),  # Beverly Hills
        "77441": (29.7752, -95.8102),  # Fulshear TX
        "30301": (33.7490, -84.3880),  # Atlanta
        "60601": (41.8819, -87.6278),  # Chicago
        "98101": (47.6062, -122.3321),  # Seattle
        "33101": (25.7617, -80.1918),  # Miami
        "02101": (42.3601, -71.0589),  # Boston
    }
    
    # Extract ZIP if it's part of a larger address
    zip_code = ''.join(filter(str.isdigit, address))[:5]
    
    if zip_code in zip_coords:
        lat, lng = zip_coords[zip_code]
        return GeoLocation(lat=lat, lng=lng, address=f"{zip_code}, USA")
    
    # Default to geographic center of continental US
    return GeoLocation(lat=39.8283, lng=-98.5795, address=address)


@router.get("/places/nearby")
async def find_nearby_places(
    lat: float = Query(..., description="Latitude"),
    lng: float = Query(..., description="Longitude"),
    place_type: str = Query("pharmacy", description="Type of place to search"),
    radius_meters: int = Query(16093, description="Search radius in meters (default 10 miles)"),
    current_user: User = Depends(get_current_active_user)
) -> List[PlaceResult]:
    """
    Find nearby places of a specific type using Google Places API
    """
    if not GOOGLE_MAPS_API_KEY:
        return await fallback_nearby_places(lat, lng, place_type, radius_meters)
    
    # Keywords to validate healthcare facilities
    HEALTHCARE_VALIDATORS = {
        "pharmacy": {
            "required_types": ["pharmacy", "drugstore", "health"],
            "name_keywords": ["pharmacy", "drug", "rx", "cvs", "walgreens", "rite aid", "medication", "prescription", "apothecary"],
            "exclude_keywords": ["veterinary", "pet", "animal", "beauty", "spa"]
        },
        "hospital": {
            "required_types": ["hospital", "health"],
            "name_keywords": ["hospital", "medical center", "health system", "healthcare", "clinic", "memorial", "regional medical"],
            "exclude_keywords": ["veterinary", "pet", "animal", "dental only"]
        },
        "urgent_care": {
            "required_types": ["health", "doctor", "hospital", "physiotherapist"],
            "name_keywords": ["urgent care", "emergency", "immediate care", "walk-in clinic", "express care", "minuteclinic", "carenow", "fastmed", "medexpress", "concentra", "md now", "patient first"],
            "exclude_keywords": ["veterinary", "pet", "animal", "postal", "post office", "courthouse", "court house", "cement", "lafarge", "construction", "industrial", "manufacturing"]
        },
        "supermarket": {
            "required_types": ["supermarket", "grocery_or_supermarket", "food"],
            "name_keywords": ["grocery", "supermarket", "market", "foods", "fresh"],
            "exclude_keywords": ["gas", "convenience"]
        }
    }
    
    def is_valid_healthcare_facility(place: dict, place_type: str) -> bool:
        """Validate that a place is actually a healthcare facility"""
        validator = HEALTHCARE_VALIDATORS.get(place_type)
        if not validator:
            return True
        
        name = place.get("name", "").lower()
        types = [t.lower() for t in place.get("types", [])]
        
        # Check for exclusion keywords first (high priority)
        for exclude in validator["exclude_keywords"]:
            if exclude in name:
                return False
        
        # Check if any required type matches
        has_valid_type = any(req_type in ' '.join(types) for req_type in validator["required_types"])
        
        # Check if name contains healthcare keywords
        has_valid_name = any(keyword in name for keyword in validator["name_keywords"])
        
        # For urgent_care, be more strict - must have valid name OR valid type
        if place_type == "urgent_care":
            return has_valid_name or (has_valid_type and "health" in ' '.join(types))
        
        # For others, either valid type or valid name is okay
        return has_valid_type or has_valid_name
    
    all_results = []
    next_page_token = None
    max_pages = 3  # Google allows up to 3 pages (60 results max)
    
    # Google Places API valid types mapping
    # See: https://developers.google.com/maps/documentation/places/web-service/supported_types
    GOOGLE_TYPE_MAPPING = {
        "pharmacy": {"type": "pharmacy", "keyword": None},
        "hospital": {"type": "hospital", "keyword": None},
        "urgent_care": {"type": "doctor", "keyword": "urgent care OR walk-in clinic OR immediate care"},
        "supermarket": {"type": "supermarket", "keyword": None}
    }
    
    type_config = GOOGLE_TYPE_MAPPING.get(place_type, {"type": place_type, "keyword": None})
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        next_page_token = None
        for page in range(max_pages):
            params = {
                "location": f"{lat},{lng}",
                "radius": radius_meters,
                "type": type_config["type"],
                "key": GOOGLE_MAPS_API_KEY
            }
            
            # Add keyword for better results
            if type_config["keyword"]:
                params["keyword"] = type_config["keyword"]
            
            # Add page token for subsequent requests
            if next_page_token:
                params["pagetoken"] = next_page_token
                # Google requires a short delay before using next_page_token
                import asyncio
                await asyncio.sleep(2.0)  # Google recommends 2 second delay
            
            try:
                response = await client.get(
                    "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
                    params=params
                )
                data = response.json()
                
                # Check for API errors
                status = data.get("status", "")
                if status == "REQUEST_DENIED":
                    print(f"[GEO] Google API denied: {data.get('error_message', 'Unknown error')}")
                    # Don't fall back, return empty - let user know API issue
                    raise HTTPException(status_code=503, detail=f"Google Places API error: {data.get('error_message', 'Request denied')}")
                elif status == "INVALID_REQUEST":
                    print(f"[GEO] Invalid request: {data.get('error_message', 'Unknown error')}")
                    break
                elif status not in ["OK", "ZERO_RESULTS"]:
                    print(f"[GEO] Unexpected status: {status}")
                
                # Process all results from this page with validation
                for place in data.get("results", []):
                    # Validate this is actually the type of facility we want
                    if not is_valid_healthcare_facility(place, place_type):
                        continue
                    
                    loc = place.get("geometry", {}).get("location", {})
                    distance = haversine_distance(lat, lng, loc.get("lat", 0), loc.get("lng", 0))
                    
                    # Check for duplicate place_ids
                    place_id = place.get("place_id", "")
                    if any(r.place_id == place_id for r in all_results):
                        continue
                    
                    all_results.append(PlaceResult(
                        place_id=place_id,
                        name=place.get("name", ""),
                        address=place.get("vicinity", ""),
                        lat=loc.get("lat", 0),
                        lng=loc.get("lng", 0),
                        rating=place.get("rating"),
                        total_ratings=place.get("user_ratings_total"),
                        types=place.get("types", []),
                        is_open=place.get("opening_hours", {}).get("open_now"),
                        distance_meters=int(distance),
                        distance_text=f"{distance/1609.34:.1f} mi"
                    ))
                
                # Check if there are more pages
                next_page_token = data.get("next_page_token")
                if not next_page_token:
                    break
                    
            except httpx.TimeoutException:
                print(f"[GEO] Timeout calling Google Places API")
                break
            except Exception as e:
                print(f"[GEO] Error calling Google Places API: {e}")
                break
        
        # Sort by distance
        all_results.sort(key=lambda x: x.distance_meters or 999999)
        return all_results


async def fallback_nearby_places(lat: float, lng: float, place_type: str, radius_meters: int) -> List[PlaceResult]:
    """Generate simulated nearby places for demo purposes with realistic density based on location"""
    import random
    import math
    
    # Healthcare-specific place names (no generic businesses)
    place_names = {
        "pharmacy": ["CVS Pharmacy", "Walgreens", "Rite Aid", "Walmart Pharmacy", "Costco Pharmacy", 
                     "Kroger Pharmacy", "HEB Pharmacy", "Target Pharmacy", "Randalls Pharmacy", 
                     "Good Neighbor Pharmacy", "Medicine Shoppe", "Rite-Value Pharmacy", 
                     "Community Pharmacy", "Family Pharmacy", "Express Scripts Pharmacy"],
        "hospital": ["Memorial Hospital", "St. Mary's Medical Center", "Regional Medical Center", 
                     "Community Hospital", "University Hospital", "Methodist Hospital", 
                     "Baptist Medical Center", "General Hospital", "County Hospital"],
        "urgent_care": ["CareNow Urgent Care", "MinuteClinic", "FastMed Urgent Care", 
                        "MedExpress Urgent Care", "NextCare Urgent Care", "Concentra Urgent Care", 
                        "GoHealth Urgent Care", "AFC Urgent Care", "Patient First", 
                        "MD Now Urgent Care", "Physicians Immediate Care"],
        "supermarket": ["Whole Foods", "Trader Joe's", "Safeway", "Kroger", "Publix", 
                        "HEB", "Randalls", "Sprouts", "Albertsons", "Piggly Wiggly"]
    }
    
    # Known rural/low-density ZIP code lat/lng ranges (Louisiana delta, rural TX, etc.)
    # These areas have very limited healthcare access
    RURAL_REGIONS = [
        # Louisiana Delta (Plaquemines Parish area)
        {"lat_range": (29.0, 30.0), "lng_range": (-90.5, -89.0), "density_factor": 0.15},
        # Rural West Texas
        {"lat_range": (29.5, 32.0), "lng_range": (-104.0, -100.0), "density_factor": 0.2},
        # Rural Montana
        {"lat_range": (45.0, 49.0), "lng_range": (-116.0, -104.0), "density_factor": 0.15},
        # Appalachian rural
        {"lat_range": (36.0, 39.0), "lng_range": (-84.0, -80.0), "density_factor": 0.3},
    ]
    
    # Determine if this is a rural area
    density_factor = 1.0  # Default: urban/suburban
    for region in RURAL_REGIONS:
        if (region["lat_range"][0] <= lat <= region["lat_range"][1] and 
            region["lng_range"][0] <= lng <= region["lng_range"][1]):
            density_factor = region["density_factor"]
            break
    
    # Use lat/lng variation to estimate urban vs rural (more negative lng in US = often more rural)
    # Also use population proxy: closer to round lat/lng = likely more populated (near cities)
    lat_decimal = abs(lat - round(lat))
    lng_decimal = abs(lng - round(lng))
    location_sparseness = (lat_decimal + lng_decimal) / 2  # Higher = more "remote"
    
    if location_sparseness > 0.35:  # Likely rural if far from city center coordinates
        density_factor = min(density_factor, 0.4)
    
    names = place_names.get(place_type, ["Healthcare Facility"])
    results = []
    
    # Use lat/lng to seed for consistent results per location
    seed_value = int(abs(lat * 1000) + abs(lng * 1000)) % 1000
    random.seed(seed_value + hash(place_type) % 100)
    
    # Base density ranges (for urban areas)
    base_density_ranges = {
        "pharmacy": (6, 15),
        "hospital": (2, 5),
        "urgent_care": (3, 8),
        "supermarket": (4, 12)
    }
    
    # Apply density factor for rural areas
    min_base, max_base = base_density_ranges.get(place_type, (3, 8))
    min_places = max(1, int(min_base * density_factor))
    max_places = max(1, int(max_base * density_factor))
    num_places = random.randint(min_places, max_places)
    
    # For very rural areas, some facility types may not exist at all
    if density_factor < 0.25:
        if place_type == "urgent_care" and random.random() < 0.6:
            num_places = 0  # 60% chance no urgent care in very rural areas
        elif place_type == "hospital" and random.random() < 0.3:
            num_places = max(1, num_places)  # Usually at least 1 hospital, but far away
    
    # For rural areas, facilities are further away
    min_distance = 500 if density_factor >= 0.5 else 3000  # Rural facilities start 3km+ away
    max_distance_factor = 1.0 if density_factor >= 0.5 else 2.5  # Rural facilities spread further
    
    used_names = set()
    for i in range(num_places):
        # Random distance and angle - rural areas have facilities further out
        distance = random.uniform(min_distance, radius_meters * max_distance_factor)
        distance = min(distance, radius_meters)  # Cap at search radius
        angle = random.uniform(0, 2 * math.pi)
        
        # Calculate new lat/lng
        delta_lat = (distance / 111320) * math.cos(angle)
        delta_lng = (distance / (111320 * math.cos(math.radians(lat)))) * math.sin(angle)
        
        new_lat = lat + delta_lat
        new_lng = lng + delta_lng
        
        # Pick unique name
        available_names = [n for n in names if n not in used_names]
        if not available_names:
            available_names = names
        name = random.choice(available_names)
        used_names.add(name)
        
        # Street names appropriate for healthcare locations
        street_names = ['Main St', 'Medical Center Dr', 'Health Blvd', 'Hospital Dr', 
                        'Care Lane', 'Wellness Way', 'Oak Ave', 'Highway 1', 'State Road 23']
        
        results.append(PlaceResult(
            place_id=f"demo_{place_type}_{i}_{seed_value}",
            name=name,
            address=f"{random.randint(100, 9999)} {random.choice(street_names)}",
            lat=new_lat,
            lng=new_lng,
            rating=round(random.uniform(3.5, 5.0), 1),
            total_ratings=random.randint(20, 300),
            types=[place_type, "health", "point_of_interest"],
            is_open=random.choice([True, True, True, False]),
            distance_meters=int(distance),
            distance_text=f"{distance/1609.34:.1f} mi"
        ))
    
    # Reset random seed
    random.seed()
    
    results.sort(key=lambda x: x.distance_meters or 999999)
    return results


@router.get("/distance")
async def calculate_distance(
    origin_lat: float = Query(...),
    origin_lng: float = Query(...),
    dest_lat: float = Query(...),
    dest_lng: float = Query(...),
    mode: str = Query("driving", description="Travel mode: driving, walking, transit, bicycling"),
    current_user: User = Depends(get_current_active_user)
) -> DistanceResult:
    """
    Calculate travel distance and time between two points
    """
    if not GOOGLE_MAPS_API_KEY:
        return await fallback_distance(origin_lat, origin_lng, dest_lat, dest_lng, mode)
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://maps.googleapis.com/maps/api/distancematrix/json",
            params={
                "origins": f"{origin_lat},{origin_lng}",
                "destinations": f"{dest_lat},{dest_lng}",
                "mode": mode,
                "key": GOOGLE_MAPS_API_KEY
            }
        )
        data = response.json()
        
        if data.get("status") != "OK":
            raise HTTPException(status_code=400, detail="Distance calculation failed")
        
        element = data["rows"][0]["elements"][0]
        
        if element.get("status") != "OK":
            raise HTTPException(status_code=400, detail="Route not found")
        
        return DistanceResult(
            origin=data["origin_addresses"][0],
            destination=data["destination_addresses"][0],
            distance_meters=element["distance"]["value"],
            distance_text=element["distance"]["text"],
            duration_seconds=element["duration"]["value"],
            duration_text=element["duration"]["text"],
            mode=mode
        )


async def fallback_distance(origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float, mode: str) -> DistanceResult:
    """Calculate approximate distance without Google API"""
    print(f"[GEO] fallback_distance called with mode='{mode}'")
    distance = haversine_distance(origin_lat, origin_lng, dest_lat, dest_lng)
    
    # Approximate travel times by mode
    speeds = {
        "driving": 40 * 1609.34 / 3600,  # 40 mph in m/s = 17.88
        "walking": 3 * 1609.34 / 3600,   # 3 mph = 1.34
        "transit": 20 * 1609.34 / 3600,  # 20 mph average = 8.94
        "bicycling": 12 * 1609.34 / 3600  # 12 mph = 5.36
    }
    
    speed = speeds.get(mode, speeds["driving"])
    print(f"[GEO]   -> Distance: {distance:.0f}m, Speed for '{mode}': {speed:.2f} m/s")
    duration_seconds = int(distance / speed)
    print(f"[GEO]   -> Duration: {duration_seconds}s = {duration_seconds//60} min")
    
    # Format distance
    if distance >= 1609.34:
        distance_text = f"{distance/1609.34:.1f} mi"
    else:
        distance_text = f"{distance:.0f} m"
    
    # Format duration
    if duration_seconds >= 3600:
        hours = duration_seconds // 3600
        mins = (duration_seconds % 3600) // 60
        duration_text = f"{hours} hr {mins} min"
    else:
        duration_text = f"{duration_seconds // 60} min"
    
    return DistanceResult(
        origin=f"{origin_lat:.4f}, {origin_lng:.4f}",
        destination=f"{dest_lat:.4f}, {dest_lng:.4f}",
        distance_meters=int(distance),
        distance_text=distance_text,
        duration_seconds=duration_seconds,
        duration_text=duration_text,
        mode=mode
    )


@router.post("/analyze")
async def analyze_healthcare_access(
    request: GeoAnalysisRequest,
    current_user: User = Depends(get_current_active_user)
) -> GeoAnalysisResponse:
    """
    Comprehensive healthcare access analysis for a location
    Returns nearby facilities, travel times, and access barriers
    """
    print(f"[GEO] ====== ANALYZE REQUEST ======")
    print(f"[GEO] ZIP: {request.zip_code}, Mode: {request.travel_mode}, Radius: {request.search_radius_miles}mi")
    print(f"[GEO] API Key present: {bool(GOOGLE_MAPS_API_KEY)}")
    
    # Geocode the location
    address = request.patient_address or request.zip_code
    center = await geocode_address(address, current_user)
    
    radius_meters = int(request.search_radius_miles * 1609.34)
    
    # Find nearby facilities
    pharmacies = []
    hospitals = []
    urgent_care = []
    grocery_stores = []
    
    if request.include_pharmacies:
        pharmacies = await find_nearby_places(center.lat, center.lng, "pharmacy", radius_meters, current_user)
    
    if request.include_hospitals:
        hospitals = await find_nearby_places(center.lat, center.lng, "hospital", radius_meters, current_user)
    
    if request.include_urgent_care:
        urgent_care = await find_nearby_places(center.lat, center.lng, "urgent_care", radius_meters, current_user)
    
    if request.include_grocery:
        grocery_stores = await find_nearby_places(center.lat, center.lng, "supermarket", radius_meters, current_user)
    
    # Helper function for fallback time calculation
    async def apply_fallback_time(facility: PlaceResult, center_loc: GeoLocation, mode: str):
        distance_result = await fallback_distance(center_loc.lat, center_loc.lng, facility.lat, facility.lng, mode)
        facility.duration_seconds = distance_result.duration_seconds
        facility.duration_text = distance_result.duration_text
    
    # Calculate travel times using BATCHED Distance Matrix API call
    all_facilities = pharmacies + hospitals + urgent_care + grocery_stores
    
    if all_facilities and GOOGLE_MAPS_API_KEY:
        # Google Distance Matrix allows up to 25 destinations per request
        batch_size = 25
        
        for i in range(0, len(all_facilities), batch_size):
            batch = all_facilities[i:i + batch_size]
            destinations = "|".join([f"{f.lat},{f.lng}" for f in batch])
            
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    response = await client.get(
                        "https://maps.googleapis.com/maps/api/distancematrix/json",
                        params={
                            "origins": f"{center.lat},{center.lng}",
                            "destinations": destinations,
                            "mode": request.travel_mode,
                            "key": GOOGLE_MAPS_API_KEY
                        }
                    )
                    data = response.json()
                    
                    print(f"[GEO] Batch Distance Matrix: {len(batch)} facilities, status={data.get('status')}, mode={request.travel_mode}")
                    
                    if data.get("status") == "OK":
                        elements = data["rows"][0]["elements"]
                        for j, element in enumerate(elements):
                            if element.get("status") == "OK":
                                batch[j].duration_seconds = element["duration"]["value"]
                                batch[j].duration_text = element["duration"]["text"]
                                print(f"[GEO]   {batch[j].name}: {batch[j].duration_text}")
                            else:
                                # Use fallback for this specific facility
                                print(f"[GEO]   {batch[j].name}: {element.get('status')} - using fallback")
                                await apply_fallback_time(batch[j], center, request.travel_mode)
                    else:
                        print(f"[GEO] Batch API error: {data.get('error_message', 'Unknown')} - using fallback for all")
                        for facility in batch:
                            await apply_fallback_time(facility, center, request.travel_mode)
                            
            except Exception as e:
                print(f"[GEO] Batch Distance Matrix error: {e} - using fallback")
                for facility in batch:
                    await apply_fallback_time(facility, center, request.travel_mode)
    else:
        # No API key or no facilities - use fallback for all
        print(f"[GEO] No API key or no facilities - using fallback calculations")
        for facility in all_facilities:
            await apply_fallback_time(facility, center, request.travel_mode)
    
    # Get nearest facilities (already sorted by distance)
    nearest_pharmacy = pharmacies[0] if pharmacies else None
    nearest_hospital = hospitals[0] if hospitals else None
    nearest_grocery = grocery_stores[0] if grocery_stores else None
    
    # Calculate access score and identify barriers (now includes grocery)
    access_score, access_level, barriers = calculate_access_metrics(
        pharmacies, hospitals, urgent_care, grocery_stores,
        nearest_pharmacy, nearest_hospital, nearest_grocery, request.travel_mode
    )
    
    # Calculate map bounds
    all_points = [(center.lat, center.lng)]
    for place in pharmacies + hospitals + urgent_care + grocery_stores:
        all_points.append((place.lat, place.lng))
    
    lats = [p[0] for p in all_points]
    lngs = [p[1] for p in all_points]
    
    map_bounds = {
        "north": max(lats) + 0.01,
        "south": min(lats) - 0.01,
        "east": max(lngs) + 0.01,
        "west": min(lngs) - 0.01
    }
    
    return GeoAnalysisResponse(
        center=center,
        pharmacies=pharmacies,
        hospitals=hospitals,
        urgent_care=urgent_care,
        grocery_stores=grocery_stores,
        nearest_pharmacy=nearest_pharmacy,
        nearest_hospital=nearest_hospital,
        nearest_grocery=nearest_grocery,
        access_score=access_score,
        access_level=access_level,
        barriers=barriers,
        map_bounds=map_bounds,
        travel_mode=request.travel_mode
    )


def calculate_access_metrics(
    pharmacies: List[PlaceResult],
    hospitals: List[PlaceResult],
    urgent_care: List[PlaceResult],
    grocery_stores: List[PlaceResult],
    nearest_pharmacy: Optional[PlaceResult],
    nearest_hospital: Optional[PlaceResult],
    nearest_grocery: Optional[PlaceResult],
    travel_mode: str
) -> tuple:
    """Calculate healthcare access score and identify barriers based on travel mode"""
    
    score = 100.0
    barriers = []
    
    # Define acceptable thresholds by travel mode (in meters and seconds)
    # These are evidence-based thresholds for healthcare access
    THRESHOLDS = {
        "driving": {
            "pharmacy_far": 8047,      # 5 miles - concerning
            "pharmacy_very_far": 16093, # 10 miles - poor access
            "hospital_far": 16093,     # 10 miles
            "hospital_very_far": 32186, # 20 miles
            "grocery_far": 8047,       # 5 miles - food desert threshold
            "grocery_very_far": 16093, # 10 miles - severe food desert
            "time_acceptable": 1800,    # 30 minutes
            "time_concerning": 3600,    # 60 minutes
        },
        "transit": {
            "pharmacy_far": 4828,      # 3 miles - harder by transit
            "pharmacy_very_far": 8047,  # 5 miles
            "hospital_far": 8047,      # 5 miles
            "hospital_very_far": 16093, # 10 miles
            "grocery_far": 3219,       # 2 miles by transit
            "grocery_very_far": 6437,  # 4 miles
            "time_acceptable": 2700,    # 45 minutes
            "time_concerning": 5400,    # 90 minutes
        },
        "walking": {
            "pharmacy_far": 1609,      # 1 mile - reasonable walk
            "pharmacy_very_far": 3219,  # 2 miles - long walk
            "hospital_far": 3219,      # 2 miles
            "hospital_very_far": 4828,  # 3 miles
            "grocery_far": 1609,       # 1 mile - USDA food desert definition
            "grocery_very_far": 3219,  # 2 miles
            "time_acceptable": 1200,    # 20 minutes
            "time_concerning": 2400,    # 40 minutes
        }
    }
    
    thresholds = THRESHOLDS.get(travel_mode, THRESHOLDS["driving"])
    mode_label = {"driving": "drive", "transit": "public transit", "walking": "walk"}.get(travel_mode, travel_mode)
    
    # Pharmacy access (35% weight)
    if not pharmacies:
        score -= 35
        barriers.append("No pharmacies within search radius")
    elif nearest_pharmacy:
        # Distance-based penalties
        if nearest_pharmacy.distance_meters > thresholds["pharmacy_very_far"]:
            score -= 30
            barriers.append(f"Nearest pharmacy is {nearest_pharmacy.distance_text} away - very limited access")
        elif nearest_pharmacy.distance_meters > thresholds["pharmacy_far"]:
            score -= 20
            barriers.append(f"Nearest pharmacy is {nearest_pharmacy.distance_text} away")
        elif nearest_pharmacy.distance_meters > thresholds["pharmacy_far"] * 0.6:  # Moderate distance
            score -= 10
            barriers.append(f"Limited pharmacy access ({nearest_pharmacy.distance_text})")
        
        # Time-based penalties (critical for walking/transit)
        if nearest_pharmacy.duration_seconds:
            if nearest_pharmacy.duration_seconds > thresholds["time_concerning"]:
                score -= 15
                barriers.append(f"Pharmacy travel time: {nearest_pharmacy.duration_text} by {mode_label} - significant barrier")
            elif nearest_pharmacy.duration_seconds > thresholds["time_acceptable"]:
                score -= 8
                barriers.append(f"Pharmacy travel time: {nearest_pharmacy.duration_text} by {mode_label}")
    
    # Hospital access (25% weight)
    if not hospitals:
        score -= 25
        barriers.append("No hospitals within search radius")
    elif nearest_hospital:
        if nearest_hospital.distance_meters > thresholds["hospital_very_far"]:
            score -= 20
            barriers.append(f"Nearest hospital is {nearest_hospital.distance_text} away - emergency access concern")
        elif nearest_hospital.distance_meters > thresholds["hospital_far"]:
            score -= 12
            barriers.append(f"Nearest hospital is {nearest_hospital.distance_text} away")
        
        # Hospital time-based penalties
        if nearest_hospital.duration_seconds:
            if nearest_hospital.duration_seconds > thresholds["time_concerning"]:
                score -= 10
                barriers.append(f"Hospital travel time: {nearest_hospital.duration_text} by {mode_label}")
    
    # Food/Grocery access (20% weight) - Critical for chronic disease management
    if not grocery_stores:
        score -= 20
        barriers.append("🍎 FOOD DESERT: No grocery stores within search radius")
    elif nearest_grocery:
        if nearest_grocery.distance_meters > thresholds["grocery_very_far"]:
            score -= 18
            barriers.append(f"🍎 FOOD DESERT: Nearest grocery store is {nearest_grocery.distance_text} away - severe food access barrier")
        elif nearest_grocery.distance_meters > thresholds["grocery_far"]:
            score -= 12
            barriers.append(f"🍎 Limited food access: Nearest grocery is {nearest_grocery.distance_text} away")
        elif len(grocery_stores) < 3:
            score -= 5
            barriers.append(f"Limited grocery options ({len(grocery_stores)} stores within radius)")
    
    # Urgent care access (10% weight)
    if not urgent_care:
        score -= 8
        barriers.append("No urgent care facilities nearby")
    elif len(urgent_care) == 1:
        score -= 4
        barriers.append("Limited urgent care options (only 1 facility)")
    
    # Facility density (10% weight) - adjusted by travel mode
    total_facilities = len(pharmacies) + len(hospitals) + len(urgent_care) + len(grocery_stores)
    
    # Rural area detection - if very few facilities, it's likely rural
    if total_facilities < 5:
        score -= 10
        barriers.append("Very low facility density - rural/underserved area")
    elif total_facilities < 8:
        score -= 5
        barriers.append("Low facility density in area")
    elif total_facilities > 20:
        score += 5  # Bonus for high density
    
    # Walking-specific penalty for any significant distance
    if travel_mode == "walking":
        if nearest_pharmacy and nearest_pharmacy.distance_meters > 2414:  # > 1.5 miles
            score -= 8
            if "walking is impractical" not in ' '.join(barriers).lower():
                barriers.append("Walking to pharmacy may be impractical for regular medication pickup")
        if nearest_grocery and nearest_grocery.distance_meters > 1609:  # > 1 mile
            score -= 5
            barriers.append("Walking to grocery store may limit fresh food access")
    
    # Determine access level based on score
    if score >= 80:
        access_level = "excellent"
    elif score >= 60:
        access_level = "good"
    elif score >= 40:
        access_level = "moderate"
    elif score >= 20:
        access_level = "limited"
    else:
        access_level = "poor"
    
    return max(0, min(100, score)), access_level, barriers


@router.get("/heatmap-data")
async def get_heatmap_data(
    center_lat: float = Query(...),
    center_lng: float = Query(...),
    radius_miles: float = Query(15),
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Generate heatmap data for healthcare access visualization
    Returns grid of points with access scores for rendering
    """
    import random
    
    # Generate a grid of points around the center
    grid_size = 20  # 20x20 grid
    radius_degrees = radius_miles / 69  # Approximate degrees per mile
    
    heatmap_points = []
    
    for i in range(grid_size):
        for j in range(grid_size):
            lat = center_lat - radius_degrees + (2 * radius_degrees * i / grid_size)
            lng = center_lng - radius_degrees + (2 * radius_degrees * j / grid_size)
            
            # Calculate distance from center
            distance = haversine_distance(center_lat, center_lng, lat, lng)
            
            # Simulate access score based on distance (for demo)
            # In production, this would call analyze_healthcare_access for each point
            base_score = max(0, 100 - (distance / 1609.34) * 5)  # Decrease by 5 per mile
            noise = random.uniform(-10, 10)
            score = max(0, min(100, base_score + noise))
            
            heatmap_points.append({
                "lat": lat,
                "lng": lng,
                "weight": score / 100,
                "access_score": score
            })
    
    return {
        "center": {"lat": center_lat, "lng": center_lng},
        "radius_miles": radius_miles,
        "points": heatmap_points,
        "legend": {
            "high": {"color": "#2ed573", "label": "Excellent Access (80-100)"},
            "medium": {"color": "#ffa502", "label": "Moderate Access (40-79)"},
            "low": {"color": "#ff4757", "label": "Limited Access (0-39)"}
        }
    }


# ============================================================
# ZIP BOUNDARY POLYGONS API
# ============================================================

class ZipBoundaryResponse(BaseModel):
    """ZIP code boundary response with GeoJSON polygon"""
    zip_code: str
    center: Dict[str, float]
    area_sq_km: float
    land_area_sq_km: float
    water_area_sq_km: float
    water_percentage: float
    boundary: Optional[Dict[str, Any]] = None  # GeoJSON geometry
    rural_isolation_score: Optional[float] = None
    population: Optional[int] = None
    county_name: Optional[str] = None
    state_name: Optional[str] = None


@router.get("/zip-boundary/{zip_code}")
async def get_zip_boundary(
    zip_code: str,
    current_user: User = Depends(get_current_active_user)
) -> ZipBoundaryResponse:
    """
    Get ZIP code boundary polygon for map visualization
    Returns GeoJSON geometry, center point, area metrics, and rural isolation score
    """
    conn = sqlite3.connect(CENSUS_DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Get geometry and area data
        cursor.execute("""
            SELECT 
                g.postcode,
                g.lat,
                g.lon,
                g.area,
                g.aland20,
                g.awater20,
                g.geometry,
                a.total_population,
                m.county_name,
                m.state_name
            FROM zip_code_geometry g
            LEFT JOIN census_acs_data a ON g.postcode = a.zip_code
            LEFT JOIN zip_county_mapping m ON g.postcode = m.zip_code
            WHERE g.postcode = ?
        """, (zip_code,))
        
        row = cursor.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail=f"ZIP code {zip_code} not found")
        
        postcode, lat, lon, area, aland20, awater20, geometry_json, population, county_name, state_name = row
        
        # Parse geometry if available
        boundary = None
        if geometry_json:
            try:
                boundary = json.loads(geometry_json)
            except:
                pass
        
        # Calculate area metrics (convert from sq meters to sq km)
        area_sq_km = (area or 0) / 1_000_000
        land_area_sq_km = (aland20 or 0) / 1_000_000
        water_area_sq_km = (awater20 or 0) / 1_000_000
        total_area = (aland20 or 0) + (awater20 or 0)
        water_percentage = ((awater20 or 0) / total_area * 100) if total_area > 0 else 0
        
        # Calculate rural isolation score (0-100, higher = more isolated/rural)
        rural_isolation_score = None
        if population and population > 0 and area_sq_km > 0:
            # Population density (people per sq km)
            density = population / area_sq_km
            
            # Rural score calculation:
            # - Dense urban (>1000/km²) = 0-20
            # - Suburban (100-1000/km²) = 20-40
            # - Rural (10-100/km²) = 40-70
            # - Very rural (<10/km²) = 70-100
            if density > 1000:
                rural_isolation_score = max(0, 20 - (density - 1000) / 500 * 20)
            elif density > 100:
                rural_isolation_score = 20 + (1000 - density) / 900 * 20
            elif density > 10:
                rural_isolation_score = 40 + (100 - density) / 90 * 30
            else:
                rural_isolation_score = 70 + min(30, (10 - density) / 10 * 30)
            
            rural_isolation_score = round(rural_isolation_score, 1)
        
        return ZipBoundaryResponse(
            zip_code=postcode,
            center={"lat": lat, "lng": lon},
            area_sq_km=round(area_sq_km, 2),
            land_area_sq_km=round(land_area_sq_km, 2),
            water_area_sq_km=round(water_area_sq_km, 2),
            water_percentage=round(water_percentage, 1),
            boundary=boundary,
            rural_isolation_score=rural_isolation_score,
            population=population,
            county_name=county_name,
            state_name=state_name
        )
    
    finally:
        conn.close()


@router.get("/zip-boundaries-in-view")
async def get_zip_boundaries_in_view(
    min_lat: float = Query(..., description="Minimum latitude of view bounds"),
    max_lat: float = Query(..., description="Maximum latitude of view bounds"),
    min_lng: float = Query(..., description="Minimum longitude of view bounds"),
    max_lng: float = Query(..., description="Maximum longitude of view bounds"),
    limit: int = Query(50, ge=1, le=200, description="Maximum ZIP codes to return"),
    current_user: User = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Get ZIP code boundaries within the map view bounds
    Returns multiple ZIP boundaries for overlay visualization
    """
    conn = sqlite3.connect(CENSUS_DB_PATH)
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT 
                g.postcode,
                g.lat,
                g.lon,
                g.area,
                g.aland20,
                g.awater20,
                g.geometry,
                a.total_population,
                a.poverty_rate_pct,
                z.healthcare_access,
                z.pharmacy_access,
                m.county_name,
                m.state_name
            FROM zip_code_geometry g
            LEFT JOIN census_acs_data a ON g.postcode = a.zip_code
            LEFT JOIN zbp_data z ON g.postcode = z.zip_code
            LEFT JOIN zip_county_mapping m ON g.postcode = m.zip_code
            WHERE g.lat BETWEEN ? AND ?
              AND g.lon BETWEEN ? AND ?
            ORDER BY a.total_population DESC
            LIMIT ?
        """, (min_lat, max_lat, min_lng, max_lng, limit))
        
        rows = cursor.fetchall()
        
        zip_boundaries = []
        for row in rows:
            postcode, lat, lon, area, aland20, awater20, geometry_json, population, poverty_rate, healthcare_access, pharmacy_access, county_name, state_name = row
            
            # Parse geometry
            boundary = None
            if geometry_json:
                try:
                    boundary = json.loads(geometry_json)
                except:
                    pass
            
            # Calculate rural isolation score
            area_sq_km = (area or 0) / 1_000_000
            rural_score = None
            if population and population > 0 and area_sq_km > 0:
                density = population / area_sq_km
                if density > 1000:
                    rural_score = max(0, 20 - (density - 1000) / 500 * 20)
                elif density > 100:
                    rural_score = 20 + (1000 - density) / 900 * 20
                elif density > 10:
                    rural_score = 40 + (100 - density) / 90 * 30
                else:
                    rural_score = 70 + min(30, (10 - density) / 10 * 30)
            
            zip_boundaries.append({
                "zip_code": postcode,
                "center": {"lat": lat, "lng": lon},
                "boundary": boundary,
                "area_sq_km": round(area_sq_km, 2),
                "population": population,
                "poverty_rate": poverty_rate,
                "healthcare_access": healthcare_access,
                "pharmacy_access": pharmacy_access,
                "rural_isolation_score": round(rural_score, 1) if rural_score else None,
                "county": county_name,
                "state": state_name
            })
        
        return {
            "count": len(zip_boundaries),
            "bounds": {
                "min_lat": min_lat,
                "max_lat": max_lat,
                "min_lng": min_lng,
                "max_lng": max_lng
            },
            "zip_codes": zip_boundaries
        }
    
    finally:
        conn.close()
