# Gemini 2.5 Flash Pro Web Search Service - Parallel 4-Category Search

from google import genai
from google.genai import types
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import asyncio
import json
import os
import logging

# Setup logging
logger = logging.getLogger(__name__)

class GeminiWebSearchService:
    """
    Provides real-time web search intelligence using 
    Gemini 2.5 Flash Pro with grounding enabled.
    
    Makes 4 parallel web search calls for:
    1. Drug Supply Risk
    2. Outbreak Risk  
    3. Environmental Risk
    4. Assistance Programs
    """
    
    def __init__(self, api_key: str):
        if not api_key:
            logger.warning("GEMINI_API_KEY is not set. Web search features will be disabled.")
            self.client = None
            return
            
        self.client = genai.Client(api_key=api_key)
        self.model_name = "gemini-2.5-flash"
    
    async def get_live_intelligence(self, patient_data: Dict) -> Dict:
        """
        Get real-time intelligence for patient risk assessment.
        Makes 4 parallel async calls to Gemini with web search for different risk categories.
        """
        if not self.client:
            return self._get_empty_response()

        try:
            logger.info("=" * 60)
            logger.info("[GEMINI] Starting 4 Parallel Web Search Calls")
            logger.info("=" * 60)
            logger.info(f"Patient Data: {json.dumps(patient_data, indent=2)}")
            
            # Run all 4 searches in parallel
            results = await asyncio.gather(
                self._search_drug_supply_risk(patient_data),
                self._search_outbreak_risk(patient_data),
                self._search_environmental_risk(patient_data),
                self._search_assistance_programs(patient_data),
                return_exceptions=True
            )
            
            # Process results
            drug_result = results[0] if not isinstance(results[0], Exception) else self._get_empty_category("drug_supply")
            outbreak_result = results[1] if not isinstance(results[1], Exception) else self._get_empty_category("outbreak")
            environmental_result = results[2] if not isinstance(results[2], Exception) else self._get_empty_category("environmental")
            assistance_result = results[3] if not isinstance(results[3], Exception) else self._get_empty_category("assistance")
            
            # Log any exceptions
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    category = ["drug_supply", "outbreak", "environmental", "assistance"][i]
                    logger.error(f"Error in {category} search: {result}")
            
            # Combine results into final response
            combined = self._combine_results(drug_result, outbreak_result, environmental_result, assistance_result)
            
            logger.info("=" * 60)
            logger.info("[GEMINI] Final Combined Response")
            logger.info("=" * 60)
            logger.info(f"Combined JSON:\n{json.dumps(combined, indent=2)}")
            
            return combined
            
        except Exception as e:
            logger.error(f"Error in get_live_intelligence: {e}", exc_info=True)
            return self._get_empty_response()
    
    async def _search_drug_supply_risk(self, patient_data: Dict) -> Dict:
        """Search for drug supply risks, shortages, recalls, price changes"""
        medications = ", ".join(patient_data.get("current_medications", [])) or "common medications"
        zip_code = patient_data.get("zip_code", "")
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are a pharmaceutical supply chain analyst. Search the web for CURRENT drug supply information.
Today's date is {current_date}.

PATIENT MEDICATIONS: {medications}
PATIENT LOCATION: ZIP {zip_code}

SEARCH FOR:
1. FDA Drug Shortages - Check FDA.gov/drugs/drug-shortages for current shortages affecting these medications
2. Drug Recalls - Search FDA.gov for recent recalls on these or related medications
3. Safety Alerts - Search for FDA safety communications, black box warnings
4. Price Changes - Search GoodRx, pharmacy news for significant price increases/decreases
5. Supply Chain Issues - Search pharmacy trade publications for distribution problems
6. New Generics/Biosimilars - Search for newly approved generics that could reduce costs

For EACH finding, provide:
- The specific drug/medication affected
- Type of alert (shortage/recall/price/safety)
- Severity (high/medium/low)
- Detailed description with dates
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        logger.info("[DRUG SUPPLY] Starting web search...")
        raw_result, sources = await self._execute_web_search(search_prompt, "DRUG SUPPLY")
        
        # Structure the results
        structured = await self._structure_drug_results(raw_result, sources, patient_data)
        # Include the raw analysis text
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _search_outbreak_risk(self, patient_data: Dict) -> Dict:
        """Search for disease outbreaks and public health alerts"""
        zip_code = patient_data.get("zip_code", "")
        conditions = ", ".join(patient_data.get("chronic_conditions", [])) or "chronic conditions"
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are a public health analyst. Search the web for CURRENT disease outbreak and public health information.
Today's date is {current_date}.

PATIENT LOCATION: ZIP {zip_code}
PATIENT CONDITIONS: {conditions}

SEARCH FOR:
1. CDC Disease Activity - Check CDC.gov for current flu, COVID-19, RSV activity levels nationally and regionally
2. State Health Department - Search for health advisories, outbreak reports for the state containing ZIP {zip_code}
3. Local Outbreaks - Search news for measles, whooping cough, norovirus, or other outbreaks in the region
4. Vaccination Campaigns - Search for ongoing immunization drives or recommendations
5. Hospital Capacity - Search for any hospital capacity concerns or healthcare system strain
6. Travel Health Notices - Any CDC travel health notices affecting the region

For EACH finding, provide:
- Disease/condition name
- Severity level (high/medium/low)
- Affected location/region
- Detailed description with current statistics
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        logger.info("[OUTBREAK] Starting web search...")
        raw_result, sources = await self._execute_web_search(search_prompt, "OUTBREAK")
        
        structured = await self._structure_outbreak_results(raw_result, sources, patient_data)
        # Include the raw analysis text
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _search_environmental_risk(self, patient_data: Dict) -> Dict:
        """Search for environmental and weather health risks"""
        zip_code = patient_data.get("zip_code", "")
        conditions = ", ".join(patient_data.get("chronic_conditions", [])) or "respiratory conditions"
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are an environmental health analyst. Search the web for CURRENT environmental health information.
Today's date is {current_date}.

PATIENT LOCATION: ZIP {zip_code}
PATIENT CONDITIONS: {conditions}

SEARCH FOR:
1. Air Quality - Check AirNow.gov for current AQI, PM2.5, ozone levels for ZIP {zip_code}
2. Weather Advisories - Search weather.gov for health-related weather advisories (extreme heat/cold, etc.)
3. Pollen/Allergens - Search for current pollen counts, allergen forecasts for the region
4. Water Quality - Any water quality advisories or boil water notices
5. Environmental Hazards - Search for industrial emissions, chemical releases, superfund sites
6. Natural Disasters - Any ongoing or recent natural disaster impacts (wildfires, hurricanes, floods)
7. Local Healthcare News - Hospital closures, clinic openings, healthcare access changes

For EACH finding, provide:
- Environmental factor name
- Current status/level
- Health impact description
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        logger.info("[ENVIRONMENTAL] Starting web search...")
        raw_result, sources = await self._execute_web_search(search_prompt, "ENVIRONMENTAL")
        
        structured = await self._structure_environmental_results(raw_result, sources, patient_data)
        # Include the raw analysis text
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _search_assistance_programs(self, patient_data: Dict) -> Dict:
        """Search for patient assistance programs and cost savings"""
        medications = ", ".join(patient_data.get("current_medications", [])) or "prescription medications"
        zip_code = patient_data.get("zip_code", "")
        insurance = patient_data.get("insurance_type", "Unknown")
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are a patient financial assistance specialist. Search the web for CURRENT assistance programs.
Today's date is {current_date}.

PATIENT MEDICATIONS: {medications}
PATIENT LOCATION: ZIP {zip_code}
PATIENT INSURANCE: {insurance}

SEARCH FOR:
1. Manufacturer PAPs - Search NeedyMeds.org, RxAssist.org for manufacturer patient assistance programs
2. Copay Cards - Search for manufacturer copay assistance cards for brand medications
3. State Programs - Search for state pharmaceutical assistance programs (SPAPs) in the state for ZIP {zip_code}
4. Medicare Extra Help - Information on Medicare Part D Extra Help/Low Income Subsidy
5. Discount Programs - GoodRx prices, RxSaver, pharmacy discount programs
6. Foundation Assistance - Search for disease-specific foundations offering medication assistance
7. 340B Programs - Federally qualified health centers with 340B drug pricing

For EACH program found, provide:
- Program name
- Medications covered
- Benefit description (% savings, free medication, etc.)
- Eligibility requirements
- How to apply
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        logger.info("[ASSISTANCE] Starting web search...")
        raw_result, sources = await self._execute_web_search(search_prompt, "ASSISTANCE")
        
        structured = await self._structure_assistance_results(raw_result, sources, patient_data)
        # Include the raw analysis text
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _execute_web_search(self, prompt: str, category: str) -> Tuple[str, List[Dict]]:
        """Execute a web search using Gemini with google_search tool"""
        loop = asyncio.get_event_loop()
        
        def call_gemini():
            return self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    max_output_tokens=65536
                )
            )
        
        response = await loop.run_in_executor(None, call_gemini)
        raw_text = response.text
        sources = self._extract_sources(response)
        
        logger.info(f"[{category}] Raw response length: {len(raw_text)} chars")
        logger.info(f"[{category}] Extracted {len(sources)} sources")
        
        return raw_text, sources
    
    async def _structure_drug_results(self, raw_text: str, sources: List[Dict], patient_data: Dict) -> Dict:
        """Structure drug supply search results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following drug supply search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "drug_alerts": [
        {{"medication": "drug name", "alert_type": "shortage|recall|price|safety", "details": "detailed description", "severity": "high|medium|low", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of drug supply situation",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "drug_supply"}}
    ]
}}

RULES:
- risk_modifier: Use 0.0 to 0.15 based on severity (0.15 = critical shortages affecting patient meds)
- Include ALL drug alerts found
- Include ALL source URLs in the sources array
- Set category to "drug_supply" for all sources
"""
        return await self._structure_json_response(structure_prompt, "drug_supply")
    
    async def _structure_outbreak_results(self, raw_text: str, sources: List[Dict], patient_data: Dict) -> Dict:
        """Structure outbreak search results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following disease outbreak search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "disease_outbreaks": [
        {{"disease": "disease name", "severity": "high|medium|low", "location": "affected area", "details": "detailed description with statistics", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of outbreak situation",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "outbreak"}}
    ]
}}

RULES:
- risk_modifier: Use 0.0 to 0.15 based on outbreak severity in patient's region
- Include ALL outbreaks found
- Include ALL source URLs in the sources array
- Set category to "outbreak" for all sources
"""
        return await self._structure_json_response(structure_prompt, "outbreak")
    
    async def _structure_environmental_results(self, raw_text: str, sources: List[Dict], patient_data: Dict) -> Dict:
        """Structure environmental search results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following environmental health search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "environmental_factors": [
        {{"factor": "factor name", "current_status": "current level/status", "health_impact": "impact description", "source_url": "full URL"}}
    ],
    "local_healthcare_news": [
        {{"headline": "news headline", "impact": "positive|negative|neutral", "details": "description", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of environmental conditions",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "environmental"}}
    ]
}}

RULES:
- risk_modifier: Use 0.0 to 0.10 based on environmental health risks
- Include ALL environmental factors and healthcare news found
- Include ALL source URLs in the sources array
- Set category to "environmental" for all sources
"""
        return await self._structure_json_response(structure_prompt, "environmental")
    
    async def _structure_assistance_results(self, raw_text: str, sources: List[Dict], patient_data: Dict) -> Dict:
        """Structure assistance program search results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following patient assistance program search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "assistance_programs": [
        {{"program_name": "program name", "medication": "covered medications", "benefit": "benefit description", "eligibility": "eligibility requirements", "how_to_apply": "application instructions", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of available assistance",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "assistance"}}
    ]
}}

RULES:
- risk_modifier: Use -0.10 to 0.0 (negative = reduces risk due to available assistance)
- Include ALL assistance programs found
- Include ALL source URLs in the sources array
- Set category to "assistance" for all sources
"""
        return await self._structure_json_response(structure_prompt, "assistance")
    
    async def _structure_json_response(self, prompt: str, category: str) -> Dict:
        """Call Gemini with JSON mode to structure results"""
        loop = asyncio.get_event_loop()
        
        def call_gemini_json():
            return self.client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=65536
                )
            )
        
        try:
            response = await loop.run_in_executor(None, call_gemini_json)
            parsed = self._parse_json_response(response.text)
            logger.info(f"[{category.upper()}] Structured response parsed successfully")
            return parsed
        except Exception as e:
            logger.error(f"[{category.upper()}] Error structuring response: {e}")
            return self._get_empty_category(category)
    
    def _format_sources_for_prompt(self, sources: List[Dict]) -> str:
        """Format extracted sources for inclusion in structuring prompt"""
        if not sources:
            return ""
        lines = ["EXTRACTED SOURCES:"]
        for s in sources:
            lines.append(f"- {s.get('title', 'Unknown')}: {s.get('uri', '')}")
        return "\n".join(lines)
    
    def _extract_sources(self, response) -> List[Dict[str, str]]:
        """Extract grounding sources/citations from Gemini response"""
        sources = []
        try:
            if hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                
                if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                    gm = candidate.grounding_metadata
                    
                    if hasattr(gm, 'grounding_chunks') and gm.grounding_chunks:
                        for chunk in gm.grounding_chunks:
                            if hasattr(chunk, 'web') and chunk.web:
                                source = {
                                    "title": getattr(chunk.web, 'title', 'Unknown'),
                                    "uri": getattr(chunk.web, 'uri', '')
                                }
                                if source["uri"] and source not in sources:
                                    sources.append(source)
                    
                    if hasattr(gm, 'web_search_queries') and gm.web_search_queries:
                        logger.info(f"Web search queries used: {gm.web_search_queries}")
        except Exception as e:
            logger.warning(f"Could not extract sources: {e}")
        
        return sources
    
    def _parse_json_response(self, text: str) -> Dict:
        """Parse JSON from Gemini response text"""
        # Clean up markdown code blocks if present
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            parts = text.split("```")
            if len(parts) > 1:
                text = parts[1]
        
        text = text.strip()
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("No JSON object found")
        
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(text[start_idx:])
        return obj
    
    def _combine_results(self, drug: Dict, outbreak: Dict, environmental: Dict, assistance: Dict) -> Dict:
        """Combine all 4 category results into final response"""
        
        # Combine all sources with categories
        all_sources = {
            "drug_supply": drug.get("sources", []),
            "outbreak": outbreak.get("sources", []),
            "environmental": environmental.get("sources", []),
            "assistance": assistance.get("sources", [])
        }
        
        # Build urgent alerts
        urgent_alerts = []
        
        # Check for high severity drug alerts
        for alert in drug.get("drug_alerts", []):
            if alert.get("severity") == "high":
                urgent_alerts.append(f"⚠️ DRUG ALERT: {alert.get('medication', 'Unknown')} - {alert.get('alert_type', 'alert')}")
        
        # Check for high severity outbreaks
        for outbreak_item in outbreak.get("disease_outbreaks", []):
            if outbreak_item.get("severity") == "high":
                urgent_alerts.append(f"🦠 OUTBREAK: {outbreak_item.get('disease', 'Unknown')} in {outbreak_item.get('location', 'region')}")
        
        # Build combined summary
        summaries = []
        if drug.get("summary"):
            summaries.append(f"Drug Supply: {drug.get('summary')}")
        if outbreak.get("summary"):
            summaries.append(f"Outbreaks: {outbreak.get('summary')}")
        if environmental.get("summary"):
            summaries.append(f"Environment: {environmental.get('summary')}")
        if assistance.get("summary"):
            summaries.append(f"Assistance: {assistance.get('summary')}")
        
        combined_summary = " | ".join(summaries) if summaries else "Live intelligence gathered from multiple sources."
        
        # Combine raw analysis texts
        raw_analysis = {
            "drug_supply": drug.get("raw_analysis", ""),
            "outbreak": outbreak.get("raw_analysis", ""),
            "environmental": environmental.get("raw_analysis", ""),
            "assistance": assistance.get("raw_analysis", "")
        }
        
        return {
            "drug_alerts": drug.get("drug_alerts", []),
            "disease_outbreaks": outbreak.get("disease_outbreaks", []),
            "environmental_factors": environmental.get("environmental_factors", []),
            "local_healthcare_news": environmental.get("local_healthcare_news", []),
            "assistance_programs": assistance.get("assistance_programs", []),
            "risk_modifiers": {
                "drug_supply_risk": drug.get("risk_modifier", 0.0),
                "outbreak_risk": outbreak.get("risk_modifier", 0.0),
                "environmental_risk": environmental.get("risk_modifier", 0.0),
                "assistance_available": assistance.get("risk_modifier", 0.0),
                "local_access_change": 0.0
            },
            "summary": combined_summary,
            "urgent_alerts": urgent_alerts,
            "sources_by_category": all_sources,
            "raw_analysis": raw_analysis,
            "timestamp": datetime.now().isoformat()
        }
    
    def _get_empty_category(self, category: str) -> Dict:
        """Return empty result for a specific category"""
        if category == "drug_supply":
            return {"drug_alerts": [], "risk_modifier": 0.0, "summary": "", "sources": [], "raw_analysis": ""}
        elif category == "outbreak":
            return {"disease_outbreaks": [], "risk_modifier": 0.0, "summary": "", "sources": [], "raw_analysis": ""}
        elif category == "environmental":
            return {"environmental_factors": [], "local_healthcare_news": [], "risk_modifier": 0.0, "summary": "", "sources": [], "raw_analysis": ""}
        elif category == "assistance":
            return {"assistance_programs": [], "risk_modifier": 0.0, "summary": "", "sources": [], "raw_analysis": ""}
        return {}
    
    def _get_empty_response(self) -> Dict:
        """Return empty response when service is unavailable"""
        return {
            "drug_alerts": [],
            "disease_outbreaks": [],
            "environmental_factors": [],
            "local_healthcare_news": [],
            "assistance_programs": [],
            "risk_modifiers": {
                "drug_supply_risk": 0.0,
                "outbreak_risk": 0.0,
                "environmental_risk": 0.0,
                "assistance_available": 0.0,
                "local_access_change": 0.0
            },
            "summary": "Live intelligence unavailable.",
            "urgent_alerts": [],
            "sources_by_category": {
                "drug_supply": [],
                "outbreak": [],
                "environmental": [],
                "assistance": []
            },
            "raw_analysis": {
                "drug_supply": "",
                "outbreak": "",
                "environmental": "",
                "assistance": ""
            },
            "timestamp": datetime.now().isoformat()
        }
