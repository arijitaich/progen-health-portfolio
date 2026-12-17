"""
ProGen Healthcare AI - Gemini Intelligence Service

Enterprise-grade implementation of Gemini web search for live intelligence.
Implements:
- 4 parallel category searches
- Circuit breaker pattern
- Structured logging
- Metrics collection
- Response caching
"""

from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime
import asyncio
import json
import time

from google import genai
from google.genai import types

from .base import RetryableService, AsyncContextManager
from core.config import get_settings
from core.logging import get_logger
from core.exceptions import ExternalServiceError, ValidationError
from infrastructure.cache import get_cache_manager, cached
from infrastructure.circuit_breaker import circuit_breaker_registry
from domain.models import (
    PatientContext,
    LiveIntelligenceResult,
    DrugSupplyRisk,
    OutbreakRisk,
    EnvironmentalRisk,
    AssistanceProgramsResult,
    AssistanceProgram,
    Citation,
)
from domain.enums import RiskLevel, IntelligenceCategory, DataSource

logger = get_logger(__name__)


class GeminiIntelligenceService(RetryableService):
    """
    Enterprise Gemini Web Search Service.
    
    Provides real-time intelligence through 4 parallel web searches:
    1. Drug Supply Risk
    2. Outbreak Risk
    3. Environmental Risk
    4. Assistance Programs
    
    Features:
    - Circuit breaker for fault tolerance
    - Response caching for performance
    - Structured logging with correlation IDs
    - Metrics collection
    - Graceful degradation
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = "gemini-2.5-flash",
        max_retries: int = 2,
    ):
        super().__init__(
            service_name="gemini_intelligence",
            max_retries=max_retries,
            base_delay=1.0,
            max_delay=10.0
        )
        
        settings = get_settings()
        self._api_key = api_key or settings.gemini.api_key
        self._model_name = model_name or settings.gemini.model_name
        self._client: Optional[genai.Client] = None
        self._cache = get_cache_manager()
        
        # Initialize client
        self._initialize_client()
    
    def _initialize_client(self) -> None:
        """Initialize the Gemini client"""
        if not self._api_key:
            self.logger.warning(
                "GEMINI_API_KEY not set. Live intelligence features disabled."
            )
            return
        
        try:
            self._client = genai.Client(api_key=self._api_key)
            self.logger.info(
                "Gemini client initialized",
                extra={"model": self._model_name}
            )
        except Exception as e:
            self.logger.error(f"Failed to initialize Gemini client: {e}")
            self._client = None
    
    @property
    def is_available(self) -> bool:
        """Check if service is available"""
        return self._client is not None
    
    async def get_live_intelligence(
        self,
        patient_context: PatientContext
    ) -> LiveIntelligenceResult:
        """
        Get real-time intelligence for patient risk assessment.
        
        Makes 4 parallel async calls for comprehensive coverage.
        
        Args:
            patient_context: Patient information for context
        
        Returns:
            LiveIntelligenceResult with all intelligence categories
        """
        start_time = time.time()
        
        if not self.is_available:
            return self._get_empty_result()
        
        async with AsyncContextManager(self, "get_live_intelligence"):
            try:
                # Convert to dict for prompts
                patient_data = self._prepare_patient_data(patient_context)
                
                self.logger.info(
                    "Starting parallel intelligence searches",
                    extra={
                        "zip_code": patient_context.zip_code,
                        "medication_count": len(patient_context.medications),
                        "condition_count": len(patient_context.conditions)
                    }
                )
                
                # Execute all 4 searches in parallel
                results = await asyncio.gather(
                    self._search_drug_supply_risk(patient_data),
                    self._search_outbreak_risk(patient_data),
                    self._search_environmental_risk(patient_data),
                    self._search_assistance_programs(patient_data),
                    return_exceptions=True
                )
                
                # Process results with error handling
                drug_result = self._process_result(results[0], "drug_supply")
                outbreak_result = self._process_result(results[1], "outbreak")
                environmental_result = self._process_result(results[2], "environmental")
                assistance_result = self._process_result(results[3], "assistance")
                
                # Calculate processing time
                processing_time_ms = int((time.time() - start_time) * 1000)
                
                # Combine into final result
                return self._combine_results(
                    drug_result,
                    outbreak_result,
                    environmental_result,
                    assistance_result,
                    processing_time_ms
                )
                
            except Exception as e:
                self.logger.error(
                    f"Error in get_live_intelligence: {e}",
                    exc_info=True
                )
                return self._get_empty_result()
    
    def _prepare_patient_data(self, context: PatientContext) -> Dict:
        """Convert PatientContext to dict for prompts"""
        return {
            "zip_code": context.zip_code,
            "city": context.city or "",
            "state": context.state or "",
            "current_medications": context.medications,
            "chronic_conditions": context.conditions,
            "icd10_codes": context.icd10_codes,
            "age": context.age,
            "insurance_type": (
                context.insurance_type.value 
                if context.insurance_type else "Unknown"
            )
        }
    
    def _process_result(self, result: Any, category: str) -> Dict:
        """Process a single search result, handling exceptions"""
        if isinstance(result, Exception):
            self.logger.error(f"Error in {category} search: {result}")
            return self._get_empty_category(category)
        return result
    
    # =========================================================================
    # DRUG SUPPLY RISK SEARCH
    # =========================================================================
    
    async def _search_drug_supply_risk(self, patient_data: Dict) -> Dict:
        """Search for drug supply risks, shortages, recalls"""
        medications = ", ".join(patient_data.get("current_medications", [])) or "common medications"
        zip_code = patient_data.get("zip_code", "")
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are a pharmaceutical supply chain analyst. Search the web for CURRENT drug supply information.
Today's date is {current_date}.

PATIENT MEDICATIONS: {medications}
PATIENT LOCATION: ZIP {zip_code}

SEARCH FOR:
1. FDA Drug Shortages - Check FDA.gov/drugs/drug-shortages for current shortages
2. Drug Recalls - Search FDA.gov for recent recalls
3. Safety Alerts - Search for FDA safety communications
4. Price Changes - Search GoodRx, pharmacy news for price changes
5. Supply Chain Issues - Search for distribution problems
6. New Generics/Biosimilars - Search for newly approved alternatives

For EACH finding, provide:
- The specific drug/medication affected
- Type of alert (shortage/recall/price/safety)
- Severity (high/medium/low)
- Detailed description with dates
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        self.logger.debug("[DRUG SUPPLY] Starting web search")
        raw_result, sources = await self._execute_web_search(search_prompt, "DRUG_SUPPLY")
        
        structured = await self._structure_drug_results(raw_result, sources)
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _structure_drug_results(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Structure drug supply results into JSON"""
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
- risk_modifier: 0.0 to 0.15 based on severity
- Include ALL drug alerts found
- Include ALL source URLs
"""
        return await self._structure_json_response(structure_prompt, "drug_supply")
    
    # =========================================================================
    # OUTBREAK RISK SEARCH
    # =========================================================================
    
    async def _search_outbreak_risk(self, patient_data: Dict) -> Dict:
        """Search for disease outbreaks and public health alerts"""
        zip_code = patient_data.get("zip_code", "")
        conditions = ", ".join(patient_data.get("chronic_conditions", [])) or "chronic conditions"
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are a public health analyst. Search the web for CURRENT disease outbreak information.
Today's date is {current_date}.

PATIENT LOCATION: ZIP {zip_code}
PATIENT CONDITIONS: {conditions}

SEARCH FOR:
1. CDC Disease Activity - Check CDC.gov for flu, COVID-19, RSV activity levels
2. State Health Department - Search for health advisories for the state
3. Local Outbreaks - Search news for measles, whooping cough, norovirus outbreaks
4. Vaccination Campaigns - Search for immunization recommendations
5. Hospital Capacity - Search for healthcare system strain
6. Travel Health Notices - CDC travel health notices

For EACH finding, provide:
- Disease/condition name
- Severity level (high/medium/low)
- Affected location/region
- Detailed description with statistics
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        self.logger.debug("[OUTBREAK] Starting web search")
        raw_result, sources = await self._execute_web_search(search_prompt, "OUTBREAK")
        
        structured = await self._structure_outbreak_results(raw_result, sources)
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _structure_outbreak_results(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Structure outbreak results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following disease outbreak search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "disease_outbreaks": [
        {{"disease": "disease name", "severity": "high|medium|low", "location": "affected area", "details": "detailed description", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of outbreak situation",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "outbreak"}}
    ]
}}

RULES:
- risk_modifier: 0.0 to 0.15 based on outbreak severity
- Include ALL outbreaks found
- Include ALL source URLs
"""
        return await self._structure_json_response(structure_prompt, "outbreak")
    
    # =========================================================================
    # ENVIRONMENTAL RISK SEARCH
    # =========================================================================
    
    async def _search_environmental_risk(self, patient_data: Dict) -> Dict:
        """Search for environmental health risks"""
        zip_code = patient_data.get("zip_code", "")
        conditions = ", ".join(patient_data.get("chronic_conditions", [])) or "respiratory conditions"
        current_date = datetime.now().strftime("%B %d, %Y")
        
        search_prompt = f"""
You are an environmental health analyst. Search the web for CURRENT environmental health information.
Today's date is {current_date}.

LOCATION: ZIP {zip_code}
CONDITIONS: {conditions}

SEARCH FOR:
1. Air Quality - Check AirNow.gov for current AQI, PM2.5, ozone levels
2. Weather Advisories - Search weather.gov for health-related advisories
3. Pollen/Allergens - Search for current pollen counts
4. Water Quality - Any water quality advisories
5. Environmental Hazards - Industrial emissions, chemical releases
6. Natural Disasters - Ongoing disaster impacts
7. Local Healthcare News - Hospital closures, clinic changes

For EACH finding, provide:
- Environmental factor name
- Current status/level
- Health impact description
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        self.logger.debug("[ENVIRONMENTAL] Starting web search")
        raw_result, sources = await self._execute_web_search(search_prompt, "ENVIRONMENTAL")
        
        structured = await self._structure_environmental_results(raw_result, sources)
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _structure_environmental_results(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Structure environmental results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following environmental health search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "environmental_factors": [
        {{"factor": "factor name", "current_status": "status", "health_impact": "impact", "source_url": "full URL"}}
    ],
    "local_healthcare_news": [
        {{"headline": "headline", "impact": "positive|negative|neutral", "details": "description", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of environmental conditions",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "environmental"}}
    ]
}}

RULES:
- risk_modifier: 0.0 to 0.10 based on environmental risks
- Include ALL factors and news found
- Include ALL source URLs
"""
        return await self._structure_json_response(structure_prompt, "environmental")
    
    # =========================================================================
    # ASSISTANCE PROGRAMS SEARCH
    # =========================================================================
    
    async def _search_assistance_programs(self, patient_data: Dict) -> Dict:
        """Search for patient assistance programs"""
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
1. Manufacturer PAPs - Search NeedyMeds.org, RxAssist.org for patient assistance
2. Copay Cards - Search for manufacturer copay assistance
3. State Programs - Search for state pharmaceutical assistance (SPAPs)
4. Medicare Extra Help - Information on Part D Extra Help
5. Discount Programs - GoodRx prices, RxSaver, pharmacy discounts
6. Foundation Assistance - Disease-specific foundations
7. 340B Programs - Federally qualified health centers

For EACH program, provide:
- Program name
- Medications covered
- Benefit description
- Eligibility requirements
- How to apply
- Source URL

Be thorough and cite all sources with full URLs.
"""
        
        self.logger.debug("[ASSISTANCE] Starting web search")
        raw_result, sources = await self._execute_web_search(search_prompt, "ASSISTANCE")
        
        structured = await self._structure_assistance_results(raw_result, sources)
        structured["raw_analysis"] = raw_result
        return structured
    
    async def _structure_assistance_results(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Structure assistance results into JSON"""
        sources_text = self._format_sources_for_prompt(sources)
        
        structure_prompt = f"""
Structure the following patient assistance program search results into JSON format.

RAW SEARCH RESULTS:
{raw_text}

{sources_text}

OUTPUT THIS EXACT JSON STRUCTURE:
{{
    "assistance_programs": [
        {{"program_name": "name", "medication": "covered meds", "benefit": "benefit", "eligibility": "eligibility", "how_to_apply": "instructions", "source_url": "full URL"}}
    ],
    "risk_modifier": 0.0,
    "summary": "Brief summary of available assistance",
    "sources": [
        {{"title": "Source Name", "url": "full URL", "category": "assistance"}}
    ]
}}

RULES:
- risk_modifier: -0.10 to 0.0 (negative = reduces risk)
- Include ALL programs found
- Include ALL source URLs
"""
        return await self._structure_json_response(structure_prompt, "assistance")
    
    # =========================================================================
    # HELPER METHODS
    # =========================================================================
    
    async def _execute_web_search(
        self,
        prompt: str,
        category: str
    ) -> Tuple[str, List[Dict]]:
        """Execute web search using Gemini"""
        loop = asyncio.get_event_loop()
        
        def call_gemini():
            return self._client.models.generate_content(
                model=self._model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    max_output_tokens=65536
                )
            )
        
        response = await self.retry_with_backoff(
            lambda: loop.run_in_executor(None, call_gemini)
        )
        
        raw_text = response.text
        sources = self._extract_sources(response)
        
        self.logger.debug(
            f"[{category}] Search completed",
            extra={
                "response_length": len(raw_text),
                "source_count": len(sources)
            }
        )
        
        return raw_text, sources
    
    async def _structure_json_response(
        self,
        prompt: str,
        category: str
    ) -> Dict:
        """Structure response into JSON using Gemini"""
        loop = asyncio.get_event_loop()
        
        def call_gemini_json():
            return self._client.models.generate_content(
                model=self._model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    max_output_tokens=65536
                )
            )
        
        try:
            response = await loop.run_in_executor(None, call_gemini_json)
            parsed = self._parse_json_response(response.text)
            self.logger.debug(f"[{category.upper()}] JSON structured successfully")
            return parsed
        except Exception as e:
            self.logger.error(f"[{category.upper()}] Error structuring: {e}")
            return self._get_empty_category(category)
    
    def _format_sources_for_prompt(self, sources: List[Dict]) -> str:
        """Format sources for structuring prompt"""
        if not sources:
            return ""
        lines = ["EXTRACTED SOURCES:"]
        for s in sources:
            lines.append(f"- {s.get('title', 'Unknown')}: {s.get('uri', '')}")
        return "\n".join(lines)
    
    def _extract_sources(self, response) -> List[Dict[str, str]]:
        """Extract grounding sources from Gemini response"""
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
        except Exception as e:
            self.logger.warning(f"Could not extract sources: {e}")
        
        return sources
    
    def _parse_json_response(self, text: str) -> Dict:
        """Parse JSON from response text"""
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
    
    def _combine_results(
        self,
        drug: Dict,
        outbreak: Dict,
        environmental: Dict,
        assistance: Dict,
        processing_time_ms: int
    ) -> LiveIntelligenceResult:
        """Combine all category results into final response"""
        
        # Build citations for each category
        drug_citations = [
            Citation(title=s.get("title", ""), url=s.get("url"), source="FDA/Pharmacy")
            for s in drug.get("sources", [])
        ]
        
        outbreak_citations = [
            Citation(title=s.get("title", ""), url=s.get("url"), source="CDC/Health Dept")
            for s in outbreak.get("sources", [])
        ]
        
        environmental_citations = [
            Citation(title=s.get("title", ""), url=s.get("url"), source="EPA/Weather")
            for s in environmental.get("sources", [])
        ]
        
        assistance_citations = [
            Citation(title=s.get("title", ""), url=s.get("url"), source="Assistance Programs")
            for s in assistance.get("sources", [])
        ]
        
        # Determine risk levels
        drug_risk = RiskLevel.from_score(drug.get("risk_modifier", 0) / 0.15)
        outbreak_risk = RiskLevel.from_score(outbreak.get("risk_modifier", 0) / 0.15)
        environmental_risk = RiskLevel.from_score(environmental.get("risk_modifier", 0) / 0.10)
        
        return LiveIntelligenceResult(
            drug_supply_risk=DrugSupplyRisk(
                summary=drug.get("summary", ""),
                risk_level=drug_risk,
                citations=drug_citations,
                raw_analysis=drug.get("raw_analysis", ""),
                affected_medications=[
                    alert.get("medication", "")
                    for alert in drug.get("drug_alerts", [])
                ]
            ),
            outbreak_risk=OutbreakRisk(
                summary=outbreak.get("summary", ""),
                risk_level=outbreak_risk,
                citations=outbreak_citations,
                raw_analysis=outbreak.get("raw_analysis", ""),
                active_outbreaks=[
                    item.get("disease", "")
                    for item in outbreak.get("disease_outbreaks", [])
                ]
            ),
            environmental_risk=EnvironmentalRisk(
                summary=environmental.get("summary", ""),
                risk_level=environmental_risk,
                citations=environmental_citations,
                raw_analysis=environmental.get("raw_analysis", "")
            ),
            assistance_programs=AssistanceProgramsResult(
                summary=assistance.get("summary", ""),
                programs=[
                    AssistanceProgram(
                        name=p.get("program_name", ""),
                        description=p.get("benefit", ""),
                        eligibility_criteria=p.get("eligibility"),
                        application_url=p.get("source_url")
                    )
                    for p in assistance.get("assistance_programs", [])
                ],
                citations=assistance_citations,
                raw_analysis=assistance.get("raw_analysis", ""),
                total_programs_found=len(assistance.get("assistance_programs", []))
            ),
            processing_time_ms=processing_time_ms,
            data_sources_used=[DataSource.GEMINI_WEB_SEARCH]
        )
    
    def _get_empty_category(self, category: str) -> Dict:
        """Return empty result for a category"""
        base = {"risk_modifier": 0.0, "summary": "", "sources": [], "raw_analysis": ""}
        
        if category == "drug_supply":
            return {**base, "drug_alerts": []}
        elif category == "outbreak":
            return {**base, "disease_outbreaks": []}
        elif category == "environmental":
            return {**base, "environmental_factors": [], "local_healthcare_news": []}
        elif category == "assistance":
            return {**base, "assistance_programs": []}
        return base
    
    def _get_empty_result(self) -> LiveIntelligenceResult:
        """Return empty result when service unavailable"""
        return LiveIntelligenceResult(
            drug_supply_risk=DrugSupplyRisk(summary="Service unavailable"),
            outbreak_risk=OutbreakRisk(summary="Service unavailable"),
            environmental_risk=EnvironmentalRisk(summary="Service unavailable"),
            assistance_programs=AssistanceProgramsResult(
                summary="Service unavailable",
                programs=[],
                total_programs_found=0
            )
        )
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Gemini service health"""
        base_health = await super().health_check()
        
        return {
            **base_health,
            "client_initialized": self._client is not None,
            "model": self._model_name
        }
