# Gemini 2.5 Flash - Fast Single-Call Web Search Service

from google import genai
from google.genai import types
from typing import Dict, List, Optional
from datetime import datetime
import asyncio
import json
import os
import logging
import hashlib
import time

# Setup logging
logger = logging.getLogger(__name__)

# Simple in-memory cache
_cache: Dict[str, tuple] = {}  # key -> (timestamp, data)
CACHE_TTL_SECONDS = 300  # 5 minutes

class GeminiWebSearchServiceFast:
    """
    Fast single-call web search using Gemini 2.5 Flash.
    Makes ONE API call instead of 8, with shorter prompts for speed.
    """
    
    def __init__(self, api_key: str):
        if not api_key:
            logger.warning("GEMINI_API_KEY is not set. Web search features will be disabled.")
            self.client = None
            return
            
        self.client = genai.Client(api_key=api_key)
        self.model_name = "gemini-2.5-flash"
    
    def _get_cache_key(self, patient_data: Dict) -> str:
        """Generate cache key from patient data"""
        key_parts = [
            patient_data.get("zip_code", ""),
            ",".join(sorted(patient_data.get("current_medications", []))),
            ",".join(sorted(patient_data.get("chronic_conditions", [])))
        ]
        return hashlib.md5("|".join(key_parts).encode()).hexdigest()
    
    def _get_from_cache(self, key: str) -> Optional[Dict]:
        """Get cached response if still valid"""
        if key in _cache:
            timestamp, data = _cache[key]
            if time.time() - timestamp < CACHE_TTL_SECONDS:
                logger.info(f"[CACHE HIT] Using cached response for key {key[:8]}...")
                return data
            else:
                del _cache[key]
        return None
    
    def _save_to_cache(self, key: str, data: Dict):
        """Save response to cache"""
        _cache[key] = (time.time(), data)
        logger.info(f"[CACHE SAVE] Saved response for key {key[:8]}...")
    
    def _get_state_from_zip(self, zip_code: str) -> str:
        """Get state name from ZIP code prefix"""
        # ZIP code prefix to state mapping
        zip_to_state = {
            # Northeast
            "010": "Massachusetts", "011": "Massachusetts", "012": "Massachusetts", "013": "Massachusetts",
            "014": "Massachusetts", "015": "Massachusetts", "016": "Massachusetts", "017": "Massachusetts",
            "018": "Massachusetts", "019": "Massachusetts", "020": "Massachusetts", "021": "Massachusetts",
            "022": "Massachusetts", "023": "Massachusetts", "024": "Massachusetts", "025": "Massachusetts",
            "026": "Massachusetts", "027": "Massachusetts",
            "028": "Rhode Island", "029": "Rhode Island",
            "030": "New Hampshire", "031": "New Hampshire", "032": "New Hampshire", "033": "New Hampshire",
            "034": "New Hampshire", "035": "New Hampshire", "036": "New Hampshire", "037": "New Hampshire",
            "038": "New Hampshire",
            "039": "Maine", "040": "Maine", "041": "Maine", "042": "Maine", "043": "Maine", "044": "Maine",
            "045": "Maine", "046": "Maine", "047": "Maine", "048": "Maine", "049": "Maine",
            "050": "Vermont", "051": "Vermont", "052": "Vermont", "053": "Vermont", "054": "Vermont",
            "055": "Vermont", "056": "Vermont", "057": "Vermont", "058": "Vermont", "059": "Vermont",
            "060": "Connecticut", "061": "Connecticut", "062": "Connecticut", "063": "Connecticut",
            "064": "Connecticut", "065": "Connecticut", "066": "Connecticut", "067": "Connecticut",
            "068": "Connecticut", "069": "Connecticut",
            "070": "New Jersey", "071": "New Jersey", "072": "New Jersey", "073": "New Jersey",
            "074": "New Jersey", "075": "New Jersey", "076": "New Jersey", "077": "New Jersey",
            "078": "New Jersey", "079": "New Jersey", "080": "New Jersey", "081": "New Jersey",
            "082": "New Jersey", "083": "New Jersey", "084": "New Jersey", "085": "New Jersey",
            "086": "New Jersey", "087": "New Jersey", "088": "New Jersey", "089": "New Jersey",
            # New York
            "100": "New York", "101": "New York", "102": "New York", "103": "New York", "104": "New York",
            "105": "New York", "106": "New York", "107": "New York", "108": "New York", "109": "New York",
            "110": "New York", "111": "New York", "112": "New York", "113": "New York", "114": "New York",
            "115": "New York", "116": "New York", "117": "New York", "118": "New York", "119": "New York",
            "120": "New York", "121": "New York", "122": "New York", "123": "New York", "124": "New York",
            "125": "New York", "126": "New York", "127": "New York", "128": "New York", "129": "New York",
            "130": "New York", "131": "New York", "132": "New York", "133": "New York", "134": "New York",
            "135": "New York", "136": "New York", "137": "New York", "138": "New York", "139": "New York",
            "140": "New York", "141": "New York", "142": "New York", "143": "New York", "144": "New York",
            "145": "New York", "146": "New York", "147": "New York", "148": "New York", "149": "New York",
            # Pennsylvania
            "150": "Pennsylvania", "151": "Pennsylvania", "152": "Pennsylvania", "153": "Pennsylvania",
            "154": "Pennsylvania", "155": "Pennsylvania", "156": "Pennsylvania", "157": "Pennsylvania",
            "158": "Pennsylvania", "159": "Pennsylvania", "160": "Pennsylvania", "161": "Pennsylvania",
            "162": "Pennsylvania", "163": "Pennsylvania", "164": "Pennsylvania", "165": "Pennsylvania",
            "166": "Pennsylvania", "167": "Pennsylvania", "168": "Pennsylvania", "169": "Pennsylvania",
            "170": "Pennsylvania", "171": "Pennsylvania", "172": "Pennsylvania", "173": "Pennsylvania",
            "174": "Pennsylvania", "175": "Pennsylvania", "176": "Pennsylvania", "177": "Pennsylvania",
            "178": "Pennsylvania", "179": "Pennsylvania", "180": "Pennsylvania", "181": "Pennsylvania",
            "182": "Pennsylvania", "183": "Pennsylvania", "184": "Pennsylvania", "185": "Pennsylvania",
            "186": "Pennsylvania", "187": "Pennsylvania", "188": "Pennsylvania", "189": "Pennsylvania",
            "190": "Pennsylvania", "191": "Pennsylvania", "192": "Pennsylvania", "193": "Pennsylvania",
            "194": "Pennsylvania", "195": "Pennsylvania", "196": "Pennsylvania",
            # Delaware, DC, Maryland
            "197": "Delaware", "198": "Delaware", "199": "Delaware",
            "200": "District of Columbia", "201": "Virginia", "202": "District of Columbia",
            "203": "District of Columbia", "204": "District of Columbia", "205": "District of Columbia",
            "206": "Maryland", "207": "Maryland", "208": "Maryland", "209": "Maryland",
            "210": "Maryland", "211": "Maryland", "212": "Maryland", "214": "Maryland", "215": "Maryland",
            "216": "Maryland", "217": "Maryland", "218": "Maryland", "219": "Maryland",
            # Virginia
            "220": "Virginia", "221": "Virginia", "222": "Virginia", "223": "Virginia", "224": "Virginia",
            "225": "Virginia", "226": "Virginia", "227": "Virginia", "228": "Virginia", "229": "Virginia",
            "230": "Virginia", "231": "Virginia", "232": "Virginia", "233": "Virginia", "234": "Virginia",
            "235": "Virginia", "236": "Virginia", "237": "Virginia", "238": "Virginia", "239": "Virginia",
            "240": "Virginia", "241": "Virginia", "242": "Virginia", "243": "Virginia", "244": "Virginia",
            "245": "Virginia", "246": "Virginia",
            # West Virginia
            "247": "West Virginia", "248": "West Virginia", "249": "West Virginia", "250": "West Virginia",
            "251": "West Virginia", "252": "West Virginia", "253": "West Virginia", "254": "West Virginia",
            "255": "West Virginia", "256": "West Virginia", "257": "West Virginia", "258": "West Virginia",
            "259": "West Virginia", "260": "West Virginia", "261": "West Virginia", "262": "West Virginia",
            "263": "West Virginia", "264": "West Virginia", "265": "West Virginia", "266": "West Virginia",
            "267": "West Virginia", "268": "West Virginia",
            # North Carolina, South Carolina
            "270": "North Carolina", "271": "North Carolina", "272": "North Carolina", "273": "North Carolina",
            "274": "North Carolina", "275": "North Carolina", "276": "North Carolina", "277": "North Carolina",
            "278": "North Carolina", "279": "North Carolina", "280": "North Carolina", "281": "North Carolina",
            "282": "North Carolina", "283": "North Carolina", "284": "North Carolina", "285": "North Carolina",
            "286": "North Carolina", "287": "North Carolina", "288": "North Carolina", "289": "North Carolina",
            "290": "South Carolina", "291": "South Carolina", "292": "South Carolina", "293": "South Carolina",
            "294": "South Carolina", "295": "South Carolina", "296": "South Carolina", "297": "South Carolina",
            "298": "South Carolina", "299": "South Carolina",
            # Georgia
            "300": "Georgia", "301": "Georgia", "302": "Georgia", "303": "Georgia", "304": "Georgia",
            "305": "Georgia", "306": "Georgia", "307": "Georgia", "308": "Georgia", "309": "Georgia",
            "310": "Georgia", "311": "Georgia", "312": "Georgia", "313": "Georgia", "314": "Georgia",
            "315": "Georgia", "316": "Georgia", "317": "Georgia", "318": "Georgia", "319": "Georgia",
            # Florida
            "320": "Florida", "321": "Florida", "322": "Florida", "323": "Florida", "324": "Florida",
            "325": "Florida", "326": "Florida", "327": "Florida", "328": "Florida", "329": "Florida",
            "330": "Florida", "331": "Florida", "332": "Florida", "333": "Florida", "334": "Florida",
            "335": "Florida", "336": "Florida", "337": "Florida", "338": "Florida", "339": "Florida",
            "340": "Florida", "341": "Florida", "342": "Florida", "344": "Florida", "346": "Florida",
            "347": "Florida", "349": "Florida",
            # Alabama
            "350": "Alabama", "351": "Alabama", "352": "Alabama", "354": "Alabama", "355": "Alabama",
            "356": "Alabama", "357": "Alabama", "358": "Alabama", "359": "Alabama", "360": "Alabama",
            "361": "Alabama", "362": "Alabama", "363": "Alabama", "364": "Alabama", "365": "Alabama",
            "366": "Alabama", "367": "Alabama", "368": "Alabama", "369": "Alabama",
            # Tennessee
            "370": "Tennessee", "371": "Tennessee", "372": "Tennessee", "373": "Tennessee", "374": "Tennessee",
            "375": "Tennessee", "376": "Tennessee", "377": "Tennessee", "378": "Tennessee", "379": "Tennessee",
            "380": "Tennessee", "381": "Tennessee", "382": "Tennessee", "383": "Tennessee", "384": "Tennessee",
            "385": "Tennessee",
            # Mississippi
            "386": "Mississippi", "387": "Mississippi", "388": "Mississippi", "389": "Mississippi",
            "390": "Mississippi", "391": "Mississippi", "392": "Mississippi", "393": "Mississippi",
            "394": "Mississippi", "395": "Mississippi", "396": "Mississippi", "397": "Mississippi",
            # Kentucky
            "400": "Kentucky", "401": "Kentucky", "402": "Kentucky", "403": "Kentucky", "404": "Kentucky",
            "405": "Kentucky", "406": "Kentucky", "407": "Kentucky", "408": "Kentucky", "409": "Kentucky",
            "410": "Kentucky", "411": "Kentucky", "412": "Kentucky", "413": "Kentucky", "414": "Kentucky",
            "415": "Kentucky", "416": "Kentucky", "417": "Kentucky", "418": "Kentucky",
            # Ohio
            "430": "Ohio", "431": "Ohio", "432": "Ohio", "433": "Ohio", "434": "Ohio", "435": "Ohio",
            "436": "Ohio", "437": "Ohio", "438": "Ohio", "439": "Ohio", "440": "Ohio", "441": "Ohio",
            "442": "Ohio", "443": "Ohio", "444": "Ohio", "445": "Ohio", "446": "Ohio", "447": "Ohio",
            "448": "Ohio", "449": "Ohio", "450": "Ohio", "451": "Ohio", "452": "Ohio", "453": "Ohio",
            "454": "Ohio", "455": "Ohio", "456": "Ohio", "457": "Ohio", "458": "Ohio",
            # Indiana
            "460": "Indiana", "461": "Indiana", "462": "Indiana", "463": "Indiana", "464": "Indiana",
            "465": "Indiana", "466": "Indiana", "467": "Indiana", "468": "Indiana", "469": "Indiana",
            "470": "Indiana", "471": "Indiana", "472": "Indiana", "473": "Indiana", "474": "Indiana",
            "475": "Indiana", "476": "Indiana", "477": "Indiana", "478": "Indiana", "479": "Indiana",
            # Michigan
            "480": "Michigan", "481": "Michigan", "482": "Michigan", "483": "Michigan", "484": "Michigan",
            "485": "Michigan", "486": "Michigan", "487": "Michigan", "488": "Michigan", "489": "Michigan",
            "490": "Michigan", "491": "Michigan", "492": "Michigan", "493": "Michigan", "494": "Michigan",
            "495": "Michigan", "496": "Michigan", "497": "Michigan", "498": "Michigan", "499": "Michigan",
            # Iowa
            "500": "Iowa", "501": "Iowa", "502": "Iowa", "503": "Iowa", "504": "Iowa", "505": "Iowa",
            "506": "Iowa", "507": "Iowa", "508": "Iowa", "509": "Iowa", "510": "Iowa", "511": "Iowa",
            "512": "Iowa", "513": "Iowa", "514": "Iowa", "515": "Iowa", "516": "Iowa",
            # Wisconsin, Minnesota
            "530": "Wisconsin", "531": "Wisconsin", "532": "Wisconsin", "534": "Wisconsin", "535": "Wisconsin",
            "537": "Wisconsin", "538": "Wisconsin", "539": "Wisconsin", "540": "Wisconsin", "541": "Wisconsin",
            "542": "Wisconsin", "543": "Wisconsin", "544": "Wisconsin", "545": "Wisconsin", "546": "Wisconsin",
            "547": "Wisconsin", "548": "Wisconsin", "549": "Wisconsin",
            "550": "Minnesota", "551": "Minnesota", "553": "Minnesota", "554": "Minnesota", "555": "Minnesota",
            "556": "Minnesota", "557": "Minnesota", "558": "Minnesota", "559": "Minnesota", "560": "Minnesota",
            "561": "Minnesota", "562": "Minnesota", "563": "Minnesota", "564": "Minnesota", "565": "Minnesota",
            "566": "Minnesota", "567": "Minnesota",
            # South Dakota, North Dakota
            "570": "South Dakota", "571": "South Dakota", "572": "South Dakota", "573": "South Dakota",
            "574": "South Dakota", "575": "South Dakota", "576": "South Dakota", "577": "South Dakota",
            "580": "North Dakota", "581": "North Dakota", "582": "North Dakota", "583": "North Dakota",
            "584": "North Dakota", "585": "North Dakota", "586": "North Dakota", "587": "North Dakota",
            "588": "North Dakota",
            # Montana
            "590": "Montana", "591": "Montana", "592": "Montana", "593": "Montana", "594": "Montana",
            "595": "Montana", "596": "Montana", "597": "Montana", "598": "Montana", "599": "Montana",
            # Illinois
            "600": "Illinois", "601": "Illinois", "602": "Illinois", "603": "Illinois", "604": "Illinois",
            "605": "Illinois", "606": "Illinois", "607": "Illinois", "608": "Illinois", "609": "Illinois",
            "610": "Illinois", "611": "Illinois", "612": "Illinois", "613": "Illinois", "614": "Illinois",
            "615": "Illinois", "616": "Illinois", "617": "Illinois", "618": "Illinois", "619": "Illinois",
            "620": "Illinois", "622": "Illinois", "623": "Illinois", "624": "Illinois", "625": "Illinois",
            "626": "Illinois", "627": "Illinois", "628": "Illinois", "629": "Illinois",
            # Missouri
            "630": "Missouri", "631": "Missouri", "633": "Missouri", "634": "Missouri", "635": "Missouri",
            "636": "Missouri", "637": "Missouri", "638": "Missouri", "639": "Missouri", "640": "Missouri",
            "641": "Missouri", "644": "Missouri", "645": "Missouri", "646": "Missouri", "647": "Missouri",
            "648": "Missouri", "649": "Missouri", "650": "Missouri", "651": "Missouri", "652": "Missouri",
            "653": "Missouri", "654": "Missouri", "655": "Missouri", "656": "Missouri", "657": "Missouri",
            "658": "Missouri",
            # Kansas
            "660": "Kansas", "661": "Kansas", "662": "Kansas", "664": "Kansas", "665": "Kansas",
            "666": "Kansas", "667": "Kansas", "668": "Kansas", "669": "Kansas", "670": "Kansas",
            "671": "Kansas", "672": "Kansas", "673": "Kansas", "674": "Kansas", "675": "Kansas",
            "676": "Kansas", "677": "Kansas", "678": "Kansas", "679": "Kansas",
            # Nebraska
            "680": "Nebraska", "681": "Nebraska", "683": "Nebraska", "684": "Nebraska", "685": "Nebraska",
            "686": "Nebraska", "687": "Nebraska", "688": "Nebraska", "689": "Nebraska", "690": "Nebraska",
            "691": "Nebraska", "692": "Nebraska", "693": "Nebraska",
            # Louisiana
            "700": "Louisiana", "701": "Louisiana", "703": "Louisiana", "704": "Louisiana", "705": "Louisiana",
            "706": "Louisiana", "707": "Louisiana", "708": "Louisiana", "710": "Louisiana", "711": "Louisiana",
            "712": "Louisiana", "713": "Louisiana", "714": "Louisiana",
            # Arkansas
            "716": "Arkansas", "717": "Arkansas", "718": "Arkansas", "719": "Arkansas", "720": "Arkansas",
            "721": "Arkansas", "722": "Arkansas", "723": "Arkansas", "724": "Arkansas", "725": "Arkansas",
            "726": "Arkansas", "727": "Arkansas", "728": "Arkansas", "729": "Arkansas",
            # Oklahoma
            "730": "Oklahoma", "731": "Oklahoma", "733": "Oklahoma", "734": "Oklahoma", "735": "Oklahoma",
            "736": "Oklahoma", "737": "Oklahoma", "738": "Oklahoma", "739": "Oklahoma", "740": "Oklahoma",
            "741": "Oklahoma", "743": "Oklahoma", "744": "Oklahoma", "745": "Oklahoma", "746": "Oklahoma",
            "747": "Oklahoma", "748": "Oklahoma", "749": "Oklahoma",
            # Texas
            "750": "Texas", "751": "Texas", "752": "Texas", "753": "Texas", "754": "Texas", "755": "Texas",
            "756": "Texas", "757": "Texas", "758": "Texas", "759": "Texas", "760": "Texas", "761": "Texas",
            "762": "Texas", "763": "Texas", "764": "Texas", "765": "Texas", "766": "Texas", "767": "Texas",
            "768": "Texas", "769": "Texas", "770": "Texas", "772": "Texas", "773": "Texas", "774": "Texas",
            "775": "Texas", "776": "Texas", "777": "Texas", "778": "Texas", "779": "Texas", "780": "Texas",
            "781": "Texas", "782": "Texas", "783": "Texas", "784": "Texas", "785": "Texas", "786": "Texas",
            "787": "Texas", "788": "Texas", "789": "Texas", "790": "Texas", "791": "Texas", "792": "Texas",
            "793": "Texas", "794": "Texas", "795": "Texas", "796": "Texas", "797": "Texas", "798": "Texas",
            "799": "Texas",
            # Colorado
            "800": "Colorado", "801": "Colorado", "802": "Colorado", "803": "Colorado", "804": "Colorado",
            "805": "Colorado", "806": "Colorado", "807": "Colorado", "808": "Colorado", "809": "Colorado",
            "810": "Colorado", "811": "Colorado", "812": "Colorado", "813": "Colorado", "814": "Colorado",
            "815": "Colorado", "816": "Colorado",
            # Wyoming
            "820": "Wyoming", "821": "Wyoming", "822": "Wyoming", "823": "Wyoming", "824": "Wyoming",
            "825": "Wyoming", "826": "Wyoming", "827": "Wyoming", "828": "Wyoming", "829": "Wyoming",
            "830": "Wyoming", "831": "Wyoming",
            # Idaho
            "832": "Idaho", "833": "Idaho", "834": "Idaho", "835": "Idaho", "836": "Idaho", "837": "Idaho",
            "838": "Idaho",
            # Utah
            "840": "Utah", "841": "Utah", "842": "Utah", "843": "Utah", "844": "Utah", "845": "Utah",
            "846": "Utah", "847": "Utah",
            # Arizona
            "850": "Arizona", "851": "Arizona", "852": "Arizona", "853": "Arizona", "855": "Arizona",
            "856": "Arizona", "857": "Arizona", "858": "Arizona", "859": "Arizona", "860": "Arizona",
            "863": "Arizona", "864": "Arizona", "865": "Arizona",
            # New Mexico
            "870": "New Mexico", "871": "New Mexico", "872": "New Mexico", "873": "New Mexico",
            "874": "New Mexico", "875": "New Mexico", "877": "New Mexico", "878": "New Mexico",
            "879": "New Mexico", "880": "New Mexico", "881": "New Mexico", "882": "New Mexico",
            "883": "New Mexico", "884": "New Mexico",
            # Nevada
            "889": "Nevada", "890": "Nevada", "891": "Nevada", "893": "Nevada", "894": "Nevada",
            "895": "Nevada", "897": "Nevada", "898": "Nevada",
            # California
            "900": "California", "901": "California", "902": "California", "903": "California",
            "904": "California", "905": "California", "906": "California", "907": "California",
            "908": "California", "910": "California", "911": "California", "912": "California",
            "913": "California", "914": "California", "915": "California", "916": "California",
            "917": "California", "918": "California", "919": "California", "920": "California",
            "921": "California", "922": "California", "923": "California", "924": "California",
            "925": "California", "926": "California", "927": "California", "928": "California",
            "930": "California", "931": "California", "932": "California", "933": "California",
            "934": "California", "935": "California", "936": "California", "937": "California",
            "938": "California", "939": "California", "940": "California", "941": "California",
            "942": "California", "943": "California", "944": "California", "945": "California",
            "946": "California", "947": "California", "948": "California", "949": "California",
            "950": "California", "951": "California", "952": "California", "953": "California",
            "954": "California", "955": "California", "956": "California", "957": "California",
            "958": "California", "959": "California", "960": "California", "961": "California",
            # Oregon, Washington
            "970": "Oregon", "971": "Oregon", "972": "Oregon", "973": "Oregon", "974": "Oregon",
            "975": "Oregon", "976": "Oregon", "977": "Oregon", "978": "Oregon", "979": "Oregon",
            "980": "Washington", "981": "Washington", "982": "Washington", "983": "Washington",
            "984": "Washington", "985": "Washington", "986": "Washington", "988": "Washington",
            "989": "Washington", "990": "Washington", "991": "Washington", "992": "Washington",
            "993": "Washington", "994": "Washington",
            # Alaska, Hawaii
            "995": "Alaska", "996": "Alaska", "997": "Alaska", "998": "Alaska", "999": "Alaska",
            "967": "Hawaii", "968": "Hawaii",
        }
        
        if len(zip_code) >= 3:
            prefix = zip_code[:3]
            return zip_to_state.get(prefix, "the United States")
        return "the United States"
    
    async def get_live_intelligence(self, patient_data: Dict) -> Dict:
        """
        Get real-time intelligence with a single optimized API call.
        """
        if not self.client:
            return self._get_empty_response()
        
        # Check cache
        cache_key = self._get_cache_key(patient_data)
        cached = self._get_from_cache(cache_key)
        if cached:
            return cached
        
        try:
            logger.info("=" * 60)
            logger.info("[GEMINI FAST] Starting single optimized web search")
            logger.info("=" * 60)
            
            # Build context
            zip_code = patient_data.get("zip_code", "unknown")
            medications = ", ".join(patient_data.get("current_medications", [])) or "common medications"
            conditions = ", ".join(patient_data.get("chronic_conditions", [])) or "diabetes, hypertension"
            insurance = patient_data.get("insurance_type", "Unknown")
            current_date = datetime.now().strftime("%B %d, %Y")
            
            # Determine state from ZIP code prefix (first 3 digits indicate region)
            state_name = self._get_state_from_zip(zip_code)
            
            # Single focused prompt - let Gemini do natural web search without specifying websites
            prompt = f"""Today is {current_date}. For ZIP code {zip_code} in {state_name}, patient taking {medications} with {conditions}.

Search the web for current information and respond with ONLY valid JSON, no markdown code blocks:

{{"drug_alerts":[{{"name":"drug name","issue":"shortage or recall","severity":"high/medium/low"}}],"outbreak_alerts":[{{"disease":"name","location":"region","severity":"high/medium/low"}}],"air_quality":{{"aqi":number between 0-500,"category":"Good/Moderate/Unhealthy for Sensitive Groups/Unhealthy/Very Unhealthy/Hazardous"}},"assistance":[{{"program":"name","benefit":"description"}}],"summary":"brief summary"}}

Search for the following information for today:
1. Current drug shortages and recalls affecting {medications}
2. Disease outbreaks and health alerts currently affecting {state_name}
3. Current air quality index (AQI) for {state_name} or nearby area to ZIP code {zip_code}. IMPORTANT: Always provide an AQI number (0-500) and category. If exact ZIP data unavailable, use the nearest city or state average.
4. Patient assistance programs that help with {medications} costs

Return ONLY the JSON object with real data found from your web search. Keep it brief."""

            # Execute single web search
            loop = asyncio.get_event_loop()
            
            def call_gemini():
                try:
                    # Gemini 2.5 Flash max output tokens: 65536
                    result = self.client.models.generate_content(
                        model=self.model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            max_output_tokens=65536
                        )
                    )
                    logger.info(f"[GEMINI FAST] Raw response type: {type(result)}")
                    if result:
                        logger.info(f"[GEMINI FAST] Has candidates: {hasattr(result, 'candidates')}")
                        if hasattr(result, 'candidates') and result.candidates:
                            logger.info(f"[GEMINI FAST] Num candidates: {len(result.candidates)}")
                    return result
                except Exception as e:
                    logger.error(f"[GEMINI FAST] Error in call_gemini: {e}", exc_info=True)
                    return None
            
            logger.info("[GEMINI FAST] Calling Gemini API...")
            start_time = time.time()
            response = await loop.run_in_executor(None, call_gemini)
            elapsed = time.time() - start_time
            logger.info(f"[GEMINI FAST] Response received in {elapsed:.2f}s")
            
            # Check if response has text
            if not response:
                logger.error("[GEMINI FAST] Response is None!")
                return self._get_empty_response()
                
            raw_text = None
            try:
                raw_text = response.text
            except Exception as e:
                logger.error(f"[GEMINI FAST] Error getting response.text: {e}")
                # Try to get text from candidates
                if hasattr(response, 'candidates') and response.candidates:
                    for candidate in response.candidates:
                        if hasattr(candidate, 'content') and candidate.content:
                            if hasattr(candidate.content, 'parts') and candidate.content.parts:
                                for part in candidate.content.parts:
                                    if hasattr(part, 'text') and part.text:
                                        raw_text = part.text
                                        logger.info(f"[GEMINI FAST] Got text from candidate parts: {len(raw_text)} chars")
                                        break
                                        
            if not raw_text:
                logger.warning("[GEMINI FAST] No text in response, returning empty")
                return self._get_empty_response()
            
            logger.info(f"[GEMINI FAST] Response length: {len(raw_text)} chars")
            
            # Extract sources
            sources = self._extract_sources(response)
            
            # Parse JSON response
            result = self._parse_response(raw_text, sources)
            
            # Cache the result
            self._save_to_cache(cache_key, result)
            
            return result
            
        except Exception as e:
            logger.error(f"Error in get_live_intelligence: {e}", exc_info=True)
            return self._get_empty_response()
    
    def _parse_response(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Parse Gemini response into structured format"""
        try:
            # Clean markdown if present
            text = raw_text.strip()
            # Remove all markdown code block markers
            while "```json" in text:
                text = text.replace("```json", "")
            while "```" in text:
                text = text.replace("```", "")
            text = text.strip()
            
            # Try to find valid JSON in the response
            start_idx = text.find('{')
            end_idx = text.rfind('}')
            
            if start_idx != -1:
                if end_idx != -1 and end_idx > start_idx:
                    text = text[start_idx:end_idx + 1]
                else:
                    # JSON is truncated - try to repair it
                    text = text[start_idx:]
                    text = self._repair_truncated_json(text)
            
            logger.info(f"[GEMINI FAST] Parsing JSON: {text[:300]}...")
            data = json.loads(text)
            
            # Map from simplified format to expected format
            drug_alerts = data.get("drug_alerts", [])
            outbreak_alerts = data.get("outbreak_alerts", [])
            air_quality = data.get("air_quality", {})
            assistance = data.get("assistance", [])
            
            # Calculate risk modifiers based on alerts
            drug_risk = min(0.15, len(drug_alerts) * 0.05) if drug_alerts else 0.0
            outbreak_risk = min(0.15, len(outbreak_alerts) * 0.05) if outbreak_alerts else 0.0
            
            # Safely convert AQI to int (Gemini may return string)
            raw_aqi = air_quality.get("aqi", 0) if isinstance(air_quality, dict) else 0
            try:
                aqi = int(raw_aqi) if raw_aqi else 0
            except (ValueError, TypeError):
                aqi = 0
            aqi_category = air_quality.get("category", "Unknown") if isinstance(air_quality, dict) else "Unknown"
            env_risk = 0.0
            if aqi > 150:
                env_risk = 0.15
            elif aqi > 100:
                env_risk = 0.10
            elif aqi > 50:
                env_risk = 0.05
            
            # Build response in expected format
            return {
                "drug_supply": {
                    "alerts": [{"drug": a.get("name", ""), "type": a.get("issue", "alert"), "severity": a.get("severity", "medium")} for a in drug_alerts],
                    "risk_modifier": drug_risk,
                    "sources": [s for s in sources if "fda" in s.get("url", "").lower()]
                },
                "outbreaks": {
                    "alerts": [{"disease": a.get("disease", ""), "severity": a.get("severity", "medium"), "region": a.get("location", "")} for a in outbreak_alerts],
                    "risk_modifier": outbreak_risk,
                    "sources": [s for s in sources if "cdc" in s.get("url", "").lower()]
                },
                "environmental": {
                    "aqi": aqi,
                    "aqi_category": aqi_category,
                    "risk_modifier": env_risk,
                    "sources": [s for s in sources if "airnow" in s.get("url", "").lower()]
                },
                "assistance_programs": {
                    "programs": [{"name": p.get("program", ""), "benefit": p.get("benefit", ""), "url": ""} for p in assistance],
                    "sources": sources
                },
                "summary": data.get("summary", "Live intelligence retrieved successfully"),
                "timestamp": datetime.now().isoformat(),
                "all_sources": sources
            }
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse JSON response: {e}")
            # Try to extract partial data from malformed response
            return self._extract_partial_data(raw_text, sources)
    
    def _repair_truncated_json(self, text: str) -> str:
        """Attempt to repair truncated JSON by closing open brackets"""
        # Count open brackets
        open_braces = text.count('{') - text.count('}')
        open_brackets = text.count('[') - text.count(']')
        
        # Remove any trailing incomplete key-value
        # Find last complete value (ends with ", or ], or }, or number, or "string")
        import re
        # Try to find a good truncation point
        last_good = max(
            text.rfind('",'),
            text.rfind('"],'),
            text.rfind('"},'),
            text.rfind('],'),
            text.rfind('},'),
        )
        
        if last_good > len(text) // 2:  # Only truncate if we found a reasonable point
            text = text[:last_good + 1]
            # Recount
            open_braces = text.count('{') - text.count('}')
            open_brackets = text.count('[') - text.count(']')
        
        # Close any open structures
        text += ']' * open_brackets
        text += '}' * open_braces
        
        logger.info(f"[GEMINI FAST] Repaired JSON (added {open_brackets} ] and {open_braces} }})")
        return text
    
    def _extract_partial_data(self, raw_text: str, sources: List[Dict]) -> Dict:
        """Extract whatever data we can from malformed response"""
        import re
        
        result = {
            "drug_supply": {"alerts": [], "risk_modifier": 0.0, "sources": []},
            "outbreaks": {"alerts": [], "risk_modifier": 0.0, "sources": []},
            "environmental": {"aqi": 0, "aqi_category": "Unknown", "risk_modifier": 0.0, "sources": []},
            "assistance_programs": {"programs": [], "sources": sources},
            "summary": "Partial data extracted from response",
            "timestamp": datetime.now().isoformat(),
            "all_sources": sources
        }
        
        # Try to extract drug alerts using regex
        drug_pattern = r'"name"\s*:\s*"([^"]+)"[^}]*"issue"\s*:\s*"([^"]+)"[^}]*"severity"\s*:\s*"([^"]+)"'
        drug_matches = re.findall(drug_pattern, raw_text)
        for name, issue, severity in drug_matches:
            result["drug_supply"]["alerts"].append({
                "drug": name,
                "type": issue,
                "severity": severity
            })
        
        # Try to extract AQI
        aqi_match = re.search(r'"aqi"\s*:\s*(\d+)', raw_text)
        if aqi_match:
            result["environmental"]["aqi"] = int(aqi_match.group(1))
        
        cat_match = re.search(r'"category"\s*:\s*"([^"]+)"', raw_text)
        if cat_match:
            result["environmental"]["aqi_category"] = cat_match.group(1)
        
        # Calculate risk based on extracted data
        if result["drug_supply"]["alerts"]:
            result["drug_supply"]["risk_modifier"] = min(0.15, len(result["drug_supply"]["alerts"]) * 0.05)
            result["summary"] = f"Found {len(result['drug_supply']['alerts'])} drug alerts"
        
        logger.info(f"[GEMINI FAST] Extracted partial data: {len(result['drug_supply']['alerts'])} drug alerts")
        return result
    
    def _extract_sources(self, response) -> List[Dict]:
        """Extract sources from Gemini response"""
        sources = []
        try:
            logger.info(f"[GEMINI FAST] Extracting sources from response")
            if hasattr(response, 'candidates') and response.candidates:
                logger.info(f"[GEMINI FAST] Found {len(response.candidates)} candidates")
                for candidate in response.candidates:
                    # Try grounding_metadata first
                    if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                        metadata = candidate.grounding_metadata
                        logger.info(f"[GEMINI FAST] Found grounding_metadata: {type(metadata)}")
                        
                        # Try grounding_chunks
                        if hasattr(metadata, 'grounding_chunks') and metadata.grounding_chunks:
                            logger.info(f"[GEMINI FAST] Found {len(metadata.grounding_chunks)} grounding_chunks")
                            for chunk in metadata.grounding_chunks:
                                if hasattr(chunk, 'web') and chunk.web:
                                    sources.append({
                                        "title": getattr(chunk.web, 'title', 'Web Source'),
                                        "url": getattr(chunk.web, 'uri', '')
                                    })
                        
                        # Try web_search_queries
                        if hasattr(metadata, 'web_search_queries') and metadata.web_search_queries:
                            logger.info(f"[GEMINI FAST] Found web_search_queries: {metadata.web_search_queries}")
                        
                        # Try grounding_supports 
                        if hasattr(metadata, 'grounding_supports') and metadata.grounding_supports:
                            logger.info(f"[GEMINI FAST] Found {len(metadata.grounding_supports)} grounding_supports")
                            for support in metadata.grounding_supports:
                                if hasattr(support, 'grounding_chunk_indices'):
                                    logger.info(f"[GEMINI FAST] Support indices: {support.grounding_chunk_indices}")
                        
                        # Try search_entry_point
                        if hasattr(metadata, 'search_entry_point') and metadata.search_entry_point:
                            logger.info(f"[GEMINI FAST] Found search_entry_point")
                            sep = metadata.search_entry_point
                            if hasattr(sep, 'rendered_content'):
                                logger.info(f"[GEMINI FAST] Search entry point content length: {len(sep.rendered_content) if sep.rendered_content else 0}")
                    else:
                        logger.info(f"[GEMINI FAST] No grounding_metadata in candidate")
                        # Log available attributes
                        logger.info(f"[GEMINI FAST] Candidate attributes: {[a for a in dir(candidate) if not a.startswith('_')]}")
            
            logger.info(f"[GEMINI FAST] Extracted {len(sources)} sources")
        except Exception as e:
            logger.warning(f"Error extracting sources: {e}", exc_info=True)
        return sources
    
    def _get_empty_response(self) -> Dict:
        """Return empty response structure"""
        return {
            "drug_supply": {"alerts": [], "risk_modifier": 0.0, "sources": []},
            "outbreaks": {"alerts": [], "risk_modifier": 0.0, "sources": []},
            "environmental": {"aqi": 0, "aqi_category": "Unknown", "risk_modifier": 0.0, "sources": []},
            "assistance_programs": {"programs": [], "sources": []},
            "summary": "Live intelligence unavailable",
            "timestamp": datetime.now().isoformat(),
            "all_sources": []
        }
