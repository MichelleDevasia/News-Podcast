"""
Shared domain constants, category mappings, and language configurations.
Category evidence, native-script query seeds and optional geography are declarative.
"""

# Historical publisher-name scoring hints, not verified credibility ratings
TRUSTED_SOURCE_SUBSTRINGS = [
    "bbc", "dw", "deutsche welle", "financial times", "nytimes", "new york times",
    "guardian", "al jazeera", "aljazeera", "economist", "mit technology review",
    "nature", "the hindu", "thehindu", "indian express", "indianexpress",
    "ndtv", "hindustan times", "hindustantimes", "times of india", "timesofindia",
    "economic times", "economictimes", "livemint", "mint", "business standard",
    "businessstandard", "the print", "theprint", "newslaundry", "the wire", "thewire",
    "scroll.in", "scroll", "factchecker", "alt news", "altnews", "manorama",
    "mathrubhumi", "prajavani", "vijayavani", "dailythanthi", "dina thanthi", "dinamalar"
]

# Mapping of custom user-friendly categories to NewsData.io API categories and keywords
CUSTOM_CATEGORIES = {
    "General": {
        "api_category": None,
        "keywords": ["news", "update", "latest", "today", "report"]
    },
    "Politics & Governance": {
        "api_category": "politics",
        "keywords": ["politics", "election", "political party", "assembly", "policy", "government scheme", "minister", "parliament", "governance"]
    },
    "Crime & Public Safety": {
        "api_category": None,
        "keywords": ["crime", "police", "investigation", "scam", "arrest", "law enforcement", "safety", "threat", "robbery", "theft", "murder"]
    },
    "Legal & Judiciary": {
        "api_category": "politics",
        "keywords": ["court", "verdict", "trial", "judge", "supreme court", "high court", "lawsuit", "judicial", "amendment", "constitution"]
    },
    "Defense & National Security": {
        "api_category": "world",
        "keywords": ["military", "army", "defense", "border", "geopolitical", "national security", "weapons", "warfare", "navy", "airforce", "procurement"]
    },
    "International & World News": {
        "api_category": "world",
        "keywords": ["global", "foreign policy", "diplomacy", "international", "conflict", "summit", "treaty", "world news"]
    },
    "Business & Corporate": {
        "api_category": "business",
        "keywords": ["corporate", "company", "merger", "startup", "acquisition", "board", "ceo", "revenue", "earnings"]
    },
    "Finance & Markets": {
        "api_category": "business",
        "keywords": ["stock", "market", "finance", "mutual fund", "commodity", "inflation", "central bank", "interest rate", "stock exchange", "bond yields"]
    },
    "Economy & Trade": {
        "api_category": "business",
        "keywords": ["economy", "GDP", "trade", "budget", "tariff", "fiscal", "exports", "imports"]
    },
    "Technology & Software": {
        "api_category": "technology",
        "keywords": ["software", "technology", "computing", "AI", "semiconductor", "cybersecurity", "mobile app", "software app", "gadget", "internet", "electronics", "operating system"]
    },
    "Science & Space Exploration": {
        "api_category": "science",
        "keywords": ["science", "scientist", "scientists", "research", "study", "laboratory", "space", "spacecraft", "astronomy", "physics", "chemistry", "biology", "discovery", "scientific", "spacex", "starship", "space x"]
    },
    "Health & Medicine": {
        "api_category": "health",
        "keywords": ["health", "medicine", "healthcare", "epidemic", "pharma", "clinical", "disease", "vaccine", "doctor"]
    },
    "Education & Careers": {
        "api_category": None,
        "keywords": ["education", "exam", "university", "curriculum", "career", "admission", "school", "board exam", "student"]
    },
    "Environment & Climate Change": {
        "api_category": "environment",
        "keywords": ["climate", "green energy", "warming", "wildlife", "conservation", "pollution", "carbon", "environment"]
    },
    "Weather & Natural Disasters": {
        "api_category": "environment",
        "keywords": ["weather", "storm", "earthquake", "forecast", "rain", "flood", "cyclone", "disaster"]
    },
    "Infrastructure & Real Estate": {
        "api_category": "business",
        "keywords": ["infrastructure", "real estate", "highway", "transit", "metro", "property", "building", "construction"]
    },
    "Sports & Athletics": {
        "api_category": "sports",
        "keywords": ["football", "team", "coach", "match", "tournament", "league", "athlete", "championship", "sports", "player", "basketball", "cricket"]
    },
    "Entertainment & Cinema": {
        "api_category": "entertainment",
        "keywords": ["cinema", "movie", "film", "OTT", "actor", "release", "music", "song", "theater"]
    },
    "Pop Culture & Celebrity": {
        "api_category": "entertainment",
        "keywords": ["celebrity", "pop culture", "viral", "fashion", "showbiz", "influencer", "trend"]
    },
    "Lifestyle & Wellness": {
        "api_category": "health",
        "keywords": ["lifestyle", "wellness", "fitness", "diet", "nutrition", "mental health", "relationship", "yoga"]
    },
    "Travel & Tourism": {
        "api_category": "tourism",
        "keywords": ["travel", "tourism", "destination", "hotel", "resort", "flight", "aviation", "vacation"]
    },
    "Food & Culinary Arts": {
        "api_category": "food",
        "keywords": ["food", "culinary", "restaurant", "recipe", "chef", "cooking", "cuisine", "agriculture", "dining"]
    },
    "Human Interest & Profiles": {
        "api_category": None,
        "keywords": ["story", "profile", "community", "hero", "obituary", "inspiring", "feature story", "tribute"]
    },
    "Artificial Intelligence & Automation": {
        "api_category": "technology",
        "keywords": ["AI", "artificial intelligence", "LLM", "automation", "robot", "chip", "GPU", "machine learning", "agentic"]
    }
}

# Supported Country choices
COUNTRIES = {"India": "IN"}

# Supported Translation & Narration Languages
AUDIO_LANGUAGES = {
    "English": "en",
    "Malayalam": "ml",
    "Tamil": "ta",
    "Hindi": "hi",
    "Kannada": "kn"
}

# Narrator Accents (Only for English)
ACCENTS = {
    "India (English)": "co.in",
    "United States (English)": "com",
    "United Kingdom (English)": "co.uk",
    "Canada (English)": "ca",
    "Australia (English)": "com.au"
}


# Optional region vocabulary. Every alias resolves to the entire canonical group.
REGION_ALIASES = {}  # Derived from INDIA_STATES_AND_UTS below.
# Optional translated seeds can be added per category without changing provider code.
# No English keyword fallback is used for a non-English discovery request.
for _name in ("Entertainment & Cinema", "Pop Culture & Celebrity"):
    CUSTOM_CATEGORIES[_name].update({
        "targeted_keywords": ["BO","box office","starrer","shoot","teaser","trailer"],
        "noise_phrases": ["sunblock film","tint film","window film","plastic film","thin film","protective film","solar film"],
        "excluded_headline_terms": ["rape","murder","assault","motor vehicle rules","high court","supreme court","arrest","arrested","court case"],
        "excluded_domains": ["livelaw.in"],
        "required_entity_terms": ["actor","actress","filmmaker","director","singer","musician","box office","movie","cinema","OTT","trailer","teaser"],
        "ambiguous_keywords": ["release","film","films","series","shoot"],
    })
CUSTOM_CATEGORIES["Entertainment & Cinema"]["keywords"] += [
    "movies","films","box office","trailer","teaser","actress","director",
    "theatre","series","BO","starrer","shoot"
]

# ISO alpha-2 discovery codes. UI presets remain the existing COUNTRIES list.
ISO_COUNTRY_CODES = set("""
ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl bm bn bo bq br bs bt bv bw by bz
ca cc cd cf cg ch ci ck cl cm cn co cr cu cv cw cx cy cz de dj dk dm do dz ec ee eg eh er es et fi fj fk fm fo fr
ga gb gd ge gf gg gh gi gl gm gn gp gq gr gs gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it je jm jo jp
ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mf mg mh mk ml mm mn mo mp mq mr ms mt
mu mv mw mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg ph pk pl pm pn pr ps pt pw py qa re ro rs ru rw
sa sb sc sd se sg sh si sj sk sl sm sn so sr ss st sv sx sy sz tc td tf tg th tj tk tl tm tn to tr tt tv tw tz ua ug
um us uy uz va vc ve vg vi vn vu wf ws ye yt za zm zw
""".split())

# Sports-only headlines should not qualify for another genre on query provenance alone.
ATHLETICS_TERMS = ("transfer portal","football","basketball","safety","coach","roster",
                   "season","game","score","draft","quarterback","varsity")
for _name,_config in CUSTOM_CATEGORIES.items():
    if _name not in {"General","Sports & Athletics"}:
        _config["athletics_noise_terms"] = ATHLETICS_TERMS

WORLD_NEWS_CATEGORY_MAP = {
    "General":None, "Politics & Governance":"politics","Crime & Public Safety":"other",
    "Legal & Judiciary":"politics","Defense & National Security":"other",
    "International & World News":"other","Business & Corporate":"business",
    "Finance & Markets":"business","Economy & Trade":"business","Technology & Software":"technology",
    "Science & Space Exploration":"science","Health & Medicine":"health","Education & Careers":"education",
    "Environment & Climate Change":"environment","Weather & Natural Disasters":"environment",
    "Infrastructure & Real Estate":"business","Sports & Athletics":"sports",
    "Entertainment & Cinema":"entertainment","Pop Culture & Celebrity":"culture",
    "Lifestyle & Wellness":"lifestyle","Travel & Tourism":"travel","Food & Culinary Arts":"lifestyle",
    "Human Interest & Profiles":"culture","Artificial Intelligence & Automation":"technology",
}

# Put the broadest cinema discovery terms inside the shared eight-term query budget.
CUSTOM_CATEGORIES["Entertainment & Cinema"]["keywords"] = list(dict.fromkeys([
    "cinema","movie","film","box office","trailer","actor","OTT","music",
    *CUSTOM_CATEGORIES["Entertainment & Cinema"]["keywords"]
]))

CUSTOM_CATEGORIES["Crime & Public Safety"]["keywords"] += ["arrested","assault","charged","charges"]

# Subject-country evidence, independent of source location and API country filters.
# Optional data vocabulary; this is not a complete geographical entity resolver.
COUNTRY_SUBJECT_ALIASES = {
    "jp":("Japan","Japanese","Tokyo","Osaka","Kyoto"),
    "cn":("China","Chinese","Beijing","Shanghai"),
    "it":("Italy","Italian","Rome","Milan"),
    "kz":("Kazakhstan","Kazakh","Astana","Almaty"),
    "ru":("Russia","Russian","Moscow","Saint Petersburg"),
    "ua":("Ukraine","Ukrainian","Kyiv"),
    "kr":("South Korea","Seoul"),
    "kp":("North Korea","Pyongyang"),
    "de":("Germany","German","Deutschland","Berlin"),
    "fr":("France","French","Paris"),
    "gb":("United Kingdom","British","Britain","London"),
    "ca":("Canada","Canadian","Ottawa","Toronto"),
    "au":("Australia","Australian","Canberra","Sydney"),
    "es":("Spain","Spanish","Madrid","Barcelona"),
    "pt":("Portugal","Portuguese","Lisbon"),
    "nl":("Netherlands","Dutch","Amsterdam"),
    "be":("Belgium","Belgian","Brussels"),
    "ch":("Switzerland","Swiss","Bern"),
    "at":("Austria","Austrian","Vienna"),
    "pl":("Poland","Polish","Warsaw"),
    "se":("Sweden","Swedish","Stockholm"),
    "no":("Norway","Norwegian","Oslo"),
    "fi":("Finland","Finnish","Helsinki"),
    "dk":("Denmark","Danish","Copenhagen"),
    "gr":("Greece","Greek","Athens"),
    "tr":("Turkey","Turkiye","Turkish","Ankara"),
    "in":("India","Indian","New Delhi"),
    "pk":("Pakistan","Pakistani","Islamabad"),
    "bd":("Bangladesh","Bangladeshi","Dhaka"),
    "lk":("Sri Lanka","Sri Lankan","Colombo"),
    "np":("Nepal","Nepali","Kathmandu"),
    "id":("Indonesia","Indonesian","Jakarta"),
    "my":("Malaysia","Malaysian","Kuala Lumpur"),
    "th":("Thailand","Thai","Bangkok"),
    "vn":("Vietnam","Vietnamese","Hanoi"),
    "ph":("Philippines","Filipino","Manila"),
    "sg":("Singapore","Singaporean"),
    "ae":("United Arab Emirates","UAE","Emirati","Abu Dhabi","Dubai"),
    "sa":("Saudi Arabia","Saudi","Riyadh"),
    "qa":("Qatar","Qatari","Doha"),
    "ir":("Iran","Iranian","Tehran"),
    "iq":("Iraq","Iraqi","Baghdad"),
    "il":("Israel","Israeli","Tel Aviv"),
    "ps":("Palestine","Palestinian"),
    "eg":("Egypt","Egyptian","Cairo"),
    "za":("South Africa","South African","Pretoria"),
    "ng":("Nigeria","Nigerian","Abuja"),
    "ke":("Kenya","Kenyan","Nairobi"),
    "br":("Brazil","Brazilian","Brasilia"),
    "ar":("Argentina","Argentine","Buenos Aires"),
    "mx":("Mexico","Mexican","Mexico City"),
    "cl":("Chile","Chilean","Santiago"),
    "co":("Colombia","Colombian","Bogota"),
    "pe":("Peru","Peruvian","Lima"),
    "nz":("New Zealand","New Zealander","Wellington"),
    "us":("United States","U.S.","USA","Washington DC"),
}
SYNDICATION_PATH_SEGMENTS = {"partners","syndicated","syndication","wire","wire-service"}
HUMAN_INTEREST_TERMS = ("pet","puppy","kitten","police dog","police cat","cute animal")
CUSTOM_CATEGORIES["Politics & Governance"]["keywords"] += ["government","legislation","law"]
CUSTOM_CATEGORIES["Human Interest & Profiles"]["allow_human_interest"] = True


# Subject evidence vocabulary, distinct from provider location.
COUNTRY_GEOGRAPHY = {
    "in": 'India|Delhi|New Delhi|Mumbai|Bengaluru|Bangalore|Chennai|Kolkata|Hyderabad|Pune|Kochi|Andhra Pradesh|Arunachal Pradesh|Assam|Bihar|Chhattisgarh|Goa|Gujarat|Haryana|Himachal Pradesh|Jharkhand|Karnataka|Kerala|Madhya Pradesh|Maharashtra|Manipur|Meghalaya|Mizoram|Nagaland|Odisha|Rajasthan|Sikkim|Tamil Nadu|Telangana|Tripura|Uttar Pradesh|Uttarakhand|West Bengal|Chandigarh|Ladakh|Lakshadweep|Puducherry|Andaman and Nicobar Islands|Dadra and Nagar Haveli|Daman and Diu|Indian Punjab|Indian-administered Kashmir'+"|Keralam|Indian Parliament|Lok Sabha|Rajya Sabha|Thiruvananthapuram|Trivandrum|Kozhikode|Thrissur|Mollywood|Malayalam cinema", "us": "United States|U.S.|USA|U.S. Citizens|New York City|NYC|Los Angeles|Chicago|Boston|Philadelphia|San Francisco|Seattle|Las Vegas|Orlando|Arlington Heights|Michigan City|Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|West Virginia|Wisconsin|Wyoming",
    "gb": "United Kingdom|Britain|London", "ca": "Canada|Ottawa|Toronto",
    "au": "Australia|Canberra|Sydney", "de": "Germany|Deutschland|Berlin",
    "fr": "France|Paris", "jp": "Japan|Tokyo", "sg": "Singapore",
    "ae": "United Arab Emirates|UAE|Dubai|Abu Dhabi"
}
for _code,_aliases in COUNTRY_SUBJECT_ALIASES.items():
    COUNTRY_GEOGRAPHY[_code]="|".join(dict.fromkeys(term for term in [*COUNTRY_GEOGRAPHY.get(_code,"").split("|"),*_aliases] if term))


CATEGORY_EVIDENCE_CHARS = 300
GOOGLE_WORLDWIDE_EDITION = "gb"
CUSTOM_CATEGORIES["General"]["match_all"] = True
CUSTOM_CATEGORIES["General"]["newsdata_default_category"] = "top"
CUSTOM_CATEGORIES["Science & Space Exploration"]["allowed_ambiguous_keywords"] = ["space", "mission"]
CUSTOM_CATEGORIES["Sports & Athletics"]["allowed_ambiguous_keywords"] = ["match"]
CUSTOM_CATEGORIES["Weather & Natural Disasters"]["keywords"] += ["flooding", "storms", "floods"]
CLUSTER_IGNORED_REGION_TERMS = ("kerala", "malayalam")
GNEWS_CATEGORY_MAP = {"Business & Corporate":"business", "Technology & Software":"technology", "Sports & Athletics":"sports", "Health & Medicine":"health", "Science & Space Exploration":"science"}
COUNTRY_SCOPED_PROVIDERS = {"google_rss", "currents", "world_news", "exa", "newscatcher"}


# Small native-script discovery vocabularies. These are query/matching seeds,
# not translation models or proof of end-to-end multilingual output quality.
CATEGORY_NATIVE_SEEDS = {
    "Politics & Governance": ("രാഷ്ട്രീയം തിരഞ്ഞെടുപ്പ്", "அரசியல் தேர்தல்", "राजनीति चुनाव", "ರಾಜಕೀಯ ಚುನಾವಣೆ"),
    "Crime & Public Safety": ("കുറ്റകൃത്യം കൊലപാതകം", "குற்றம் கொலை", "अपराध हत्या", "ಅಪರಾಧ ಕೊಲೆ"),
    "Legal & Judiciary": ("കോടതി വിധി", "நீதிமன்றம் தீர்ப்பு", "अदालत न्यायालय", "ನ್ಯಾಯಾಲಯ ತೀರ್ಪು"),
    "Defense & National Security": ("സൈന്യം പ്രതിരോധം", "ராணுவம் பாதுகாப்பு", "सेना रक्षा", "ಸೇನೆ ರಕ್ಷಣೆ"),
    "International & World News": ("നയതന്ത്രം അന്താരാഷ്ട്ര", "சர்வதேசம் இராஜதந்திரம்", "अंतरराष्ट्रीय कूटनीति", "ಅಂತರರಾಷ್ಟ್ರೀಯ ರಾಜತಾಂತ್ರಿಕತೆ"),
    "Business & Corporate": ("വാണിജ്യം കമ്പനി", "வணிகம் நிறுவனம்", "व्यापार कंपनी", "ವ್ಯಾಪಾರ ಕಂಪನಿ"),
    "Finance & Markets": ("ധനകാര്യം ഓഹരി", "நிதி பங்குச்சந்தை", "वित्त शेयर", "ಹಣಕಾಸು ಷೇರು"),
    "Economy & Trade": ("സമ്പദ്‌വ്യവസ്ഥ വ്യാപാരം", "பொருளாதாரம் வர்த்தகம்", "अर्थव्यवस्था वाणिज्य", "ಆರ್ಥಿಕತೆ ವಾಣಿಜ್ಯ"),
    "Technology & Software": ("സാങ്കേതികവിദ്യ സോഫ്റ്റ്‌വെയർ", "தொழில்நுட்பம் மென்பொருள்", "प्रौद्योगिकी सॉफ्टवेयर", "ತಂತ್ರಜ್ಞಾನ ತಂತ್ರಾಂಶ"),
    "Science & Space Exploration": ("ശാസ്ത്രം ഗവേഷണം", "அறிவியல் ஆராய்ச்சி", "विज्ञान अनुसंधान", "ವಿಜ್ಞಾನ ಸಂಶೋಧನೆ"),
    "Health & Medicine": ("ആരോഗ്യം ചികിത്സ", "சுகாதாரம் மருத்துவம்", "स्वास्थ्य चिकित्सा", "ಆರೋಗ್ಯ ಚಿಕಿತ್ಸೆ"),
    "Education & Careers": ("വിദ്യാഭ്യാസം പരീക്ഷ", "கல்வி தேர்வு", "शिक्षा परीक्षा", "ಶಿಕ್ಷಣ ಪರೀಕ್ಷೆ"),
    "Environment & Climate Change": ("പരിസ്ഥിതി മലിനീകരണം", "சுற்றுச்சூழல் மாசுபாடு", "पर्यावरण प्रदूषण", "ಪರಿಸರ ಮಾಲಿನ್ಯ"),
    "Weather & Natural Disasters": ("കാലാവസ്ഥ വെള്ളപ്പൊക്കം", "வானிலை வெள்ளம்", "मौसम बाढ़", "ಹವಾಮಾನ ಪ್ರವಾಹ"),
    "Infrastructure & Real Estate": ("നിർമ്മാണം അടിസ്ഥാനസൗകര്യം", "கட்டுமானம் உள்கட்டமைப்பு", "निर्माण अवसंरचना", "ನಿರ್ಮಾಣ ಮೂಲಸೌಕರ್ಯ"),
    "Sports & Athletics": ("കായികം ഫുട്ബോൾ", "விளையாட்டு கால்பந்து", "खेल फुटबॉल", "ಕ್ರೀಡೆ ಫುಟ್ಬಾಲ್"),
    "Entertainment & Cinema": ("സിനിമ ചലച്ചിത്രം", "சினிமா திரைப்படம்", "सिनेमा फिल्म", "ಸಿನಿಮಾ ಚಲನಚಿತ್ರ"),
    "Pop Culture & Celebrity": ("താരം സെലിബ്രിറ്റി", "பிரபலம் நட்சத்திரம்", "सेलिब्रिटी मशहूर", "ಸೆಲೆಬ್ರಿಟಿ ಪ್ರಸಿದ್ಧ"),
    "Lifestyle & Wellness": ("ജീവിതശൈലി പോഷകാഹാരം", "வாழ்க்கைமுறை ஊட்டச்சத்து", "जीवनशैली पोषण", "ಜೀವನಶೈಲಿ ಪೋಷಣೆ"),
    "Travel & Tourism": ("വിനോദസഞ്ചാരം യാത്ര", "சுற்றுலா பயணம்", "पर्यटन यात्रा", "ಪ್ರವಾಸೋದ್ಯಮ ಪ್ರವಾಸ"),
    "Food & Culinary Arts": ("ഭക്ഷണം പാചകം", "உணவு சமையல்", "भोजन पाककला", "ಆಹಾರ ಅಡುಗೆ"),
    "Human Interest & Profiles": ("സമൂഹം അനുസ്മരണം", "சமூகம் அஞ்சலி", "समुदाय श्रद्धांजलि", "ಸಮುದಾಯ ಶ್ರದ್ಧಾಂಜಲಿ"),
    "Artificial Intelligence & Automation": ("യന്ത്രപഠനം ഓട്ടോമേഷൻ", "இயந்திரக்கற்றல் தானியக்கம்", "स्वचालन रोबोट", "ಯಂತ್ರಕಲಿಕೆ ಸ್ವಯಂಚಾಲನೆ"),
}
for _name, _translations in CATEGORY_NATIVE_SEEDS.items():
    CUSTOM_CATEGORIES[_name]["translated_keywords"] = {
        language: terms.split() for language, terms in zip(("ml", "ta", "hi", "kn"), _translations)
    }


# Discovery is deliberately compact. Matching has a separate, broader vocabulary.
CATEGORY_MATCH_EXPANSIONS = {
    "General": [],
    "Politics & Governance": ["opposition", "lawmaker", "lawmakers", "senator", "senators", "cabinet", "budget", "referendum", "legislation", "coalition", "party", "parties", "ballot", "voter", "voters", "legislature", "governments"],
    "Crime & Public Safety": ["criminal", "suspect", "suspects", "fraud", "homicide", "kidnapping", "burglary", "shooting", "sentenced", "convicted", "prosecution", "prosecutor", "victim", "victims", "investigators", "trafficking"],
    "Legal & Judiciary": ["courts", "ruling", "appeal", "appeals", "litigation", "justice", "judges", "judgment", "judgement", "tribunal", "attorney", "lawyer", "prosecutor", "prosecution", "statute", "injunction"],
    "Defense & National Security": ["armed forces", "soldier", "soldiers", "troops", "missile", "missiles", "air force", "naval", "defence", "ceasefire", "combat", "battalion", "submarine", "military personnel", "drone strike"],
    "International & World News": ["diplomatic", "ambassador", "embassy", "bilateral", "sanctions", "peace talks", "international relations", "cross-border", "multilateral", "humanitarian", "treaties"],
    "Business & Corporate": ["companies", "business", "businesses", "executive", "executives", "investment", "investor", "investors", "profits", "bankruptcy", "layoffs", "funding", "retailer", "manufacturer", "shareholder"],
    "Finance & Markets": ["stocks", "equity", "equities", "shares", "bonds", "bond", "securities", "trading", "dividend", "currency", "banking", "yields", "portfolio", "commodities", "exchange rate", "stock exchange"],
    "Economy & Trade": ["economic", "economist", "economists", "recession", "employment", "unemployment", "wages", "inflation", "tariffs", "supply chain", "trade deficit", "trade surplus", "productivity", "manufacturing"],
    "Technology & Software": ["chip", "chips", "chipmaker", "chipmakers", "data breach", "cyberattack", "cyberattacks", "autonomous", "robotics", "robotaxi", "robotaxis", "cybercab", "fab", "cloud", "server", "servers", "hardware", "startup", "device", "devices", "semiconductors", "encryption", "computers", "data center", "data centre", "self-driving", "driverless"],
    "Science & Space Exploration": ["astronomer", "astronomers", "galaxy", "galaxies", "planet", "planets", "telescope", "telescopes", "quantum", "genome", "species", "fossil", "fossils", "climate model", "scientists", "studies", "researchers", "experiment", "experiments", "laboratories", "spaceflight", "satellite", "satellites"],
    "Health & Medicine": ["medical", "hospital", "hospitals", "patient", "patients", "cancer", "therapy", "treatment", "clinical trial", "clinical trials", "diagnosis", "surgeon", "public health", "outbreak", "vaccination", "pharmaceutical"],
    "Education & Careers": ["schools", "universities", "students", "teacher", "teachers", "scholarship", "scholarships", "examination", "classroom", "graduate", "graduates", "recruitment", "vocational", "apprenticeship", "tuition"],
    "Environment & Climate Change": ["emissions", "biodiversity", "ecosystem", "ecosystems", "deforestation", "renewable", "renewables", "sustainability", "habitat", "habitats", "endangered", "greenhouse gas", "decarbonization", "decarbonisation"],
    "Weather & Natural Disasters": ["flooding", "floods", "storms", "rainfall", "snowstorm", "hurricane", "typhoon", "tornado", "tsunami", "wildfire", "wildfires", "drought", "heatwave", "landslide", "blizzard", "meteorological", "severe weather"],
    "Infrastructure & Real Estate": ["housing", "homes", "mortgage", "rent", "rents", "railway", "railroad", "bridge", "bridges", "roads", "urban planning", "zoning", "commercial property", "public transport", "redevelopment"],
    "Sports & Athletics": ["athletes", "players", "coaches", "teams", "basketball", "tennis", "rugby", "hockey", "baseball", "golf", "swimming", "medal", "medals", "fixtures", "playoffs", "final", "finals", "trophy", "race", "racing"],
    "Entertainment & Cinema": ["actresses", "actors", "filmmaker", "filmmakers", "screenplay", "premiere", "streaming", "album", "albums", "concert", "concerts", "singer", "singers", "comedy", "musical", "cinematic", "documentary", "film festival"],
    "Pop Culture & Celebrity": ["celebrities", "red carpet", "fandom", "pop star", "pop stars", "influencers", "fashion show", "entertainment", "singer", "singers", "actor", "actress", "showbusiness"],
    "Lifestyle & Wellness": ["exercise", "meditation", "sleep", "wellbeing", "well-being", "self-care", "mindfulness", "work-life balance", "healthy eating", "stress management", "personal care"],
    "Travel & Tourism": ["tourist", "tourists", "traveller", "travelers", "travellers", "airport", "airline", "airlines", "cruise", "holiday", "holidays", "sightseeing", "hospitality", "visa", "visas", "backpacking"],
    "Food & Culinary Arts": ["recipes", "chefs", "restaurants", "baking", "bakery", "ingredient", "ingredients", "menu", "menus", "gastronomy", "farm", "farming", "harvest", "catering", "food safety"],
    "Human Interest & Profiles": ["volunteer", "volunteers", "charity", "charities", "humanitarian", "biography", "memoir", "survivor", "survivors", "neighbourhood", "neighborhood", "community service", "inspiration"],
    "Artificial Intelligence & Automation": ["generative AI", "neural network", "neural networks", "chatbot", "chatbots", "robotics", "robots", "autonomous", "deep learning", "language model", "language models", "computer vision", "robotaxi", "automated"],
}
for _name, _config in CUSTOM_CATEGORIES.items():
    _config["query_seeds"] = [] if _config.get("match_all") else list(dict.fromkeys(_config["keywords"]))[:8]
    _config["match_keywords"] = list(dict.fromkeys([*_config["keywords"], *CATEGORY_MATCH_EXPANSIONS[_name]]))
    _config["translated_query_seeds"] = {
        lang: list(terms[:8]) for lang, terms in _config.get("translated_keywords", {}).items()
    }
    _config["translated_match_keywords"] = {
        lang: list(terms) for lang, terms in _config.get("translated_keywords", {}).items()
    }
# Mask only the ambiguous phrase. Independent, genuine topic evidence can still pass.
CUSTOM_CATEGORIES["Politics & Governance"]["noise_phrases"] = [
    "birthday party", "birthday parties", "dinner party", "dinner parties",
    "watch party", "watch parties", "garden party", "garden parties", "house party", "house parties",
]
CUSTOM_CATEGORIES["Science & Space Exploration"]["noise_phrases"] = [
    "science fiction", "science-fiction", "sci-fi", "sci fi", "film festival", "film festivals",
]
for _name in ("Entertainment & Cinema", "Pop Culture & Celebrity"):
    CUSTOM_CATEGORIES[_name]["entertainment_guard"] = True

# Event concepts are shared across genres/countries. They are matching data,
# never provider query seeds or country/topic branches in the clusterer.
EVENT_CONCEPTS = {
    "legislation": ("bill", "bills", "law", "laws", "legislation", "legislative", "statute", "measure"),
    "marriage": ("marriage", "marriages", "marry", "married", "marrying", "wedding", "spouse"),
    "legal_identity": ("personhood", "legal person", "legal personality", "legal identity"),
    "artificial_intelligence": ("AI", "artificial intelligence", "chatbot", "chatbots"),
    "military_personnel": ("soldier", "soldiers", "troop", "troops", "serviceman", "servicewoman", "military personnel"),
    "death": ("death", "deaths", "died", "dead", "fatal", "fatalities", "killed"),
    "reporting": ("report", "reports", "reporting", "reported", "disclosure", "disclose", "disclosed", "concealment", "cover-up", "coverup"),
    "failure": ("failure", "failures", "failed", "failing", "mishandled", "mishandling"),
    "election": ("election", "elections", "ballot", "vote", "voting", "poll"),
    "acquisition": ("acquisition", "acquires", "acquire", "buys", "takeover", "merger"),
    "earnings": ("earnings", "profit", "profits", "revenue", "quarterly results"),
    "funding": ("funding", "investment", "invests", "grant", "grants", "financing"),
    "launch": ("launch", "launches", "launched", "unveils", "debut", "introduces", "release", "releases"),
    "manufacturing": ("factory", "manufacturing", "fab", "plant", "production"),
    "semiconductor": ("semiconductor", "semiconductors", "chip", "chips", "chipmaker"),
    "breach": ("data breach", "cyberattack", "cyberattacks", "hacked", "ransomware"),
    "trial": ("trial", "lawsuit", "litigation", "court case", "verdict", "ruling"),
    "arrest": ("arrest", "arrested", "arrests", "detained", "charged"),
    "research": ("research", "researchers", "study", "studies", "experiment", "scientists"),
    "discovery": ("discovery", "discovers", "discovered", "breakthrough", "findings"),
    "spaceflight": ("spaceflight", "spacecraft", "rocket", "orbital", "orbit", "satellite"),
    "disease": ("disease", "infection", "outbreak", "epidemic", "pandemic"),
    "treatment": ("treatment", "therapy", "vaccine", "clinical trial", "medicine"),
    "weather": ("storm", "storms", "hurricane", "cyclone", "typhoon", "severe weather"),
    "flood": ("flood", "floods", "flooding", "inundation"),
    "evacuation": ("evacuate", "evacuated", "evacuation", "displaced"),
    "competition": ("match", "tournament", "championship", "final", "finals", "playoff"),
    "victory": ("win", "wins", "won", "victory", "defeats", "beats"),
    "cinema": ("movie", "film", "cinema", "box office"),
    "award": ("award", "awards", "prize", "medal", "honour", "honor"),
    "education": ("school", "schools", "university", "student", "students", "education"),
    "travel": ("airport", "airline", "flight", "tourism", "travel"),
    "construction": ("construction", "building", "bridge", "housing", "infrastructure"),
}

EVENT_GENERIC_SUBJECTS = set("bill bills law laws science research study government minister police court company companies party space report reporting failure soldier soldiers death weather storm film movie technology sports parliament state city officials legislation lawmakers".split())


# Active scope and geography are derived from the single India registry.
from backend.app.core.india import (INDIA_STATES_AND_UTS, INDIA_FILM_ALIASES, INDIA_AMBIGUOUS_ALIASES, DATE_WINDOWS, DATE_WINDOW_DAYS)
REGION_ALIASES = {entry["label"].casefold():tuple(entry["aliases"]) for entry in INDIA_STATES_AND_UTS if entry["code"]}
COUNTRY_GEOGRAPHY["in"] = "|".join(dict.fromkeys(["India", "Indian", "Bharat", "Indian Parliament", "Lok Sabha", "Rajya Sabha", *[alias for entry in INDIA_STATES_AND_UTS if entry["code"] for alias in entry["aliases"]]]))

# Foreign-only subject hints are rejection data, never active editions.
FOREIGN_EXTRA_PLACES = {"il":("Jerusalem",),"ps":("Gaza",),"de":("Munich","Muenchen","Hamburg"),"gb":("Manchester","Liverpool","Edinburgh","Scotland","Wales"),"ca":("Montreal","Vancouver"),"au":("Melbourne","Brisbane","Perth"),"pk":("Karachi","Lahore","Rawalpindi","Peshawar")}
for _code,_places in FOREIGN_EXTRA_PLACES.items():
    COUNTRY_GEOGRAPHY[_code] = "|".join(dict.fromkeys([*COUNTRY_GEOGRAPHY.get(_code,"").split("|"),*_places]))

for _config in CUSTOM_CATEGORIES.values():
    if _config.get("entertainment_guard"):
        _config["match_keywords"] = list(dict.fromkeys([*_config["match_keywords"],*[alias for group in INDIA_FILM_ALIASES.values() for alias in group]]))

# Native-script country evidence for configured Indian-language filtering.
COUNTRY_NATIVE_ALIASES = {"in":["\u092d\u093e\u0930\u0924","\u092d\u093e\u0930\u0924\u0940\u092f","\u0907\u0902\u0921\u093f\u092f\u093e","\u0d07\u0d28\u0d4d\u0d24\u0d4d\u0d2f","\u0d07\u0d28\u0d4d\u0d24\u0d4d\u0d2f\u0d7b","\u0d2d\u0d3e\u0d30\u0d24\u0d02","\u0b87\u0ba8\u0bcd\u0ba4\u0bbf\u0baf\u0bbe","\u0b87\u0ba8\u0bcd\u0ba4\u0bbf\u0baf","\u0cad\u0cbe\u0cb0\u0ca4","\u0cad\u0cbe\u0cb0\u0ca4\u0cc0\u0caf","\u0c87\u0c82\u0ca1\u0cbf\u0caf\u0cbe"],"us":["\u0905\u092e\u0947\u0930\u093f\u0915\u093e","\u0905\u092e\u0930\u0940\u0915\u093e","\u0938\u0902\u092f\u0941\u0915\u094d\u0924 \u0930\u093e\u091c\u094d\u092f \u0905\u092e\u0947\u0930\u093f\u0915\u093e","\u0935\u093e\u0936\u093f\u0902\u0917\u091f\u0928","\u0d05\u0d2e\u0d47\u0d30\u0d3f\u0d15\u0d4d\u0d15","\u0d05\u0d2e\u0d47\u0d30\u0d3f\u0d15\u0d4d\u0d15\u0d7b","\u0d35\u0d3e\u0d37\u0d3f\u0d19\u0d4d\u0d1f\u0d7a","\u0b85\u0bae\u0bc6\u0bb0\u0bbf\u0b95\u0bcd\u0b95\u0bbe","\u0b85\u0bae\u0bc6\u0bb0\u0bbf\u0b95\u0bcd\u0b95","\u0bb5\u0bbe\u0bb7\u0bbf\u0b99\u0bcd\u0b9f\u0ba9\u0bcd","\u0c85\u0cae\u0cc6\u0cb0\u0cbf\u0c95","\u0c85\u0cae\u0cc6\u0cb0\u0cbf\u0c95\u0cbe","\u0c85\u0cae\u0cc6\u0cb0\u0cbf\u0c95\u0ca8\u0ccd","\u0cb5\u0cbe\u0cb7\u0cbf\u0c82\u0c97\u0ccd\u0c9f\u0ca8\u0ccd"],"ca":["\u0915\u0928\u093e\u0921\u093e","\u0915\u0928\u093e\u0921\u093e\u0908","\u091f\u094b\u0930\u0902\u091f\u094b","\u0d15\u0d3e\u0d28\u0d21","\u0d15\u0d28\u0d47\u0d21\u0d3f\u0d2f\u0d7b","\u0d1f\u0d4a\u0d31\u0d28\u0d4d\u0d31\u0d4b","\u0b95\u0ba9\u0b9f\u0bbe","\u0b95\u0ba9\u0b9f\u0bbf\u0baf","\u0b9f\u0bca\u0bb0\u0bbe\u0ba3\u0bcd\u0b9f\u0bcb","\u0c95\u0cc6\u0ca8\u0ca1\u0cbe","\u0c95\u0cc6\u0ca8\u0ca1\u0cbf\u0caf\u0ca8\u0ccd","\u0c9f\u0cca\u0cb0\u0cca\u0c82\u0c9f\u0cca"],"gb":["\u092c\u094d\u0930\u093f\u091f\u0947\u0928","\u092c\u094d\u0930\u093f\u091f\u093f\u0936","\u0932\u0902\u0926\u0928","\u0907\u0902\u0917\u094d\u0932\u0948\u0902\u0921","\u0d2c\u0d4d\u0d30\u0d3f\u0d1f\u0d4d\u0d1f\u0d7b","\u0d2c\u0d4d\u0d30\u0d3f\u0d1f\u0d4d\u0d1f\u0d40\u0d37\u0d4d","\u0d32\u0d23\u0d4d\u0d1f\u0d7b","\u0d07\u0d02\u0d17\u0d4d\u0d32\u0d23\u0d4d\u0d1f\u0d4d","\u0baa\u0bbf\u0bb0\u0bbf\u0b9f\u0bcd\u0b9f\u0ba9\u0bcd","\u0baa\u0bbf\u0bb0\u0bbf\u0b9f\u0bcd\u0b9f\u0bbf\u0bb7\u0bcd","\u0bb2\u0ba3\u0bcd\u0b9f\u0ba9\u0bcd","\u0b87\u0b99\u0bcd\u0b95\u0bbf\u0bb2\u0bbe\u0ba8\u0bcd\u0ba4\u0bc1","\u0cac\u0ccd\u0cb0\u0cbf\u0c9f\u0ca8\u0ccd","\u0cac\u0ccd\u0cb0\u0cbf\u0c9f\u0cbf\u0cb7\u0ccd","\u0cb2\u0c82\u0ca1\u0ca8\u0ccd","\u0c87\u0c82\u0c97\u0ccd\u0cb2\u0cc6\u0c82\u0ca1\u0ccd"],"cn":["\u091a\u0940\u0928","\u091a\u0940\u0928\u0940","\u092c\u0940\u091c\u093f\u0902\u0917","\u0d1a\u0d48\u0d28","\u0d1a\u0d48\u0d28\u0d40\u0d38\u0d4d","\u0d2c\u0d40\u0d1c\u0d3f\u0d02\u0d17\u0d4d","\u0b9a\u0bc0\u0ba9\u0bbe","\u0b9a\u0bc0\u0ba9","\u0baa\u0bc6\u0baf\u0bcd\u0b9c\u0bbf\u0b99\u0bcd","\u0c9a\u0cc0\u0ca8\u0cbe","\u0c9a\u0cc0\u0ca8\u0cc0","\u0cac\u0cc0\u0c9c\u0cbf\u0c82\u0c97\u0ccd"],"pk":["\u092a\u093e\u0915\u093f\u0938\u094d\u0924\u093e\u0928","\u092a\u093e\u0915\u093f\u0938\u094d\u0924\u093e\u0928\u0940","\u0915\u0930\u093e\u091a\u0940","\u0932\u093e\u0939\u094c\u0930","\u0d2a\u0d3e\u0d15\u0d3f\u0d38\u0d4d\u0d25\u0d3e\u0d7b","\u0d2a\u0d3e\u0d15\u0d3f\u0d38\u0d4d\u0d24\u0d3e\u0d7b","\u0d2a\u0d3e\u0d15\u0d3f\u0d38\u0d4d\u0d24\u0d3e\u0d28\u0d3f","\u0d15\u0d31\u0d3e\u0d1a\u0d4d\u0d1a\u0d3f","\u0d32\u0d3e\u0d39\u0d4b\u0d7c","\u0baa\u0bbe\u0b95\u0bbf\u0bb8\u0bcd\u0ba4\u0bbe\u0ba9\u0bcd","\u0baa\u0bbe\u0b95\u0bbf\u0bb8\u0bcd\u0ba4\u0bbe\u0ba9\u0bbf\u0baf","\u0b95\u0bb0\u0bbe\u0b9a\u0bcd\u0b9a\u0bbf","\u0bb2\u0bbe\u0b95\u0bc2\u0bb0\u0bcd","\u0caa\u0cbe\u0c95\u0cbf\u0cb8\u0ccd\u0ca4\u0cbe\u0ca8","\u0caa\u0cbe\u0c95\u0cbf\u0cb8\u0ccd\u0ca4\u0cbe\u0ca8\u0cbf","\u0c95\u0cb0\u0cbe\u0c9a\u0cbf","\u0cb2\u0cbe\u0cb9\u0ccb\u0cb0\u0ccd"],"il":["\u0907\u091c\u0930\u093e\u092f\u0932","\u0907\u091c\u093c\u0930\u093e\u0907\u0932","\u092f\u0930\u0942\u0936\u0932\u092e","\u092f\u0930\u0941\u0936\u0932\u092e","\u0d07\u0d38\u0d4d\u0d30\u0d3e\u0d2f\u0d47\u0d7d","\u0d1c\u0d31\u0d41\u0d38\u0d32\u0d47\u0d02","\u0b87\u0bb8\u0bcd\u0bb0\u0bc7\u0bb2\u0bcd","\u0b9c\u0bc6\u0bb0\u0bc1\u0b9a\u0bb2\u0bc7\u0bae\u0bcd","\u0c87\u0cb8\u0ccd\u0cb0\u0cc7\u0cb2\u0ccd","\u0c9c\u0cc6\u0cb0\u0cc1\u0cb8\u0cb2\u0cc7\u0cae\u0ccd"],"fr":["\u092b\u094d\u0930\u093e\u0902\u0938","\u092b\u094d\u0930\u093e\u0902\u0938\u0940\u0938\u0940","\u092a\u0947\u0930\u093f\u0938","\u0d2b\u0d4d\u0d30\u0d3e\u0d7b\u0d38\u0d4d","\u0d2b\u0d4d\u0d30\u0d1e\u0d4d\u0d1a\u0d4d","\u0d2a\u0d3e\u0d30\u0d3f\u0d38\u0d4d","\u0baa\u0bbf\u0bb0\u0bbe\u0ba9\u0bcd\u0bb8\u0bcd","\u0baa\u0bbf\u0bb0\u0bc6\u0b9e\u0bcd\u0b9a\u0bc1","\u0baa\u0bbe\u0bb0\u0bbf\u0bb8\u0bcd","\u0cab\u0ccd\u0cb0\u0cbe\u0ca8\u0ccd\u0cb8\u0ccd","\u0cab\u0ccd\u0cb0\u0cc6\u0c82\u0c9a\u0ccd","\u0caa\u0ccd\u0caf\u0cbe\u0cb0\u0cbf\u0cb8\u0ccd"],"de":["\u091c\u0930\u094d\u092e\u0928\u0940","\u091c\u0930\u094d\u092e\u0928","\u092c\u0930\u094d\u0932\u093f\u0928","\u092e\u094d\u092f\u0942\u0928\u093f\u0916","\u0d1c\u0d7c\u0d2e\u0d4d\u0d2e\u0d28\u0d3f","\u0d1c\u0d7c\u0d2e\u0d28\u0d3f","\u0d1c\u0d7c\u0d2e\u0d4d\u0d2e\u0d7b","\u0d2c\u0d46\u0d7c\u0d32\u0d3f\u0d7b","\u0d2e\u0d4d\u0d2f\u0d42\u0d23\u0d3f\u0d15\u0d4d","\u0b9c\u0bc6\u0bb0\u0bcd\u0bae\u0ba9\u0bbf","\u0b9c\u0bc6\u0bb0\u0bcd\u0bae\u0ba9\u0bcd","\u0baa\u0bc6\u0bb0\u0bcd\u0bb2\u0bbf\u0ba9\u0bcd","\u0bae\u0bbf\u0baf\u0bc2\u0ba9\u0bbf\u0b95\u0bcd","\u0c9c\u0cb0\u0ccd\u0cae\u0ca8\u0cbf","\u0c9c\u0cb0\u0ccd\u0cae\u0ca8\u0ccd","\u0cac\u0cb0\u0ccd\u0cb2\u0cbf\u0ca8\u0ccd","\u0cae\u0ccd\u0caf\u0cc2\u0ca8\u0cbf\u0c95\u0ccd"],"au":["\u0911\u0938\u094d\u091f\u094d\u0930\u0947\u0932\u093f\u092f\u093e","\u0911\u0938\u094d\u091f\u094d\u0930\u0947\u0932\u093f\u092f\u093e\u0908","\u0938\u093f\u0921\u0928\u0940","\u0d13\u0d38\u0d4d\u0d1f\u0d4d\u0d30\u0d47\u0d32\u0d3f\u0d2f","\u0d13\u0d38\u0d4d\u0d1f\u0d4d\u0d30\u0d47\u0d32\u0d3f\u0d2f\u0d7b","\u0d38\u0d3f\u0d21\u0d4d\u0d28\u0d3f","\u0b86\u0bb8\u0bcd\u0ba4\u0bbf\u0bb0\u0bc7\u0bb2\u0bbf\u0baf\u0bbe","\u0b86\u0bb8\u0bcd\u0ba4\u0bbf\u0bb0\u0bc7\u0bb2\u0bbf\u0baf","\u0b9a\u0bbf\u0b9f\u0bcd\u0ba9\u0bbf","\u0c86\u0cb8\u0ccd\u0c9f\u0ccd\u0cb0\u0cc7\u0cb2\u0cbf\u0caf\u0cbe","\u0c86\u0cb8\u0ccd\u0c9f\u0ccd\u0cb0\u0cc7\u0cb2\u0cbf\u0caf\u0ca8\u0ccd","\u0cb8\u0cbf\u0ca1\u0ccd\u0ca8\u0cbf"],"jp":["\u091c\u093e\u092a\u093e\u0928","\u091c\u093e\u092a\u093e\u0928\u0940","\u091f\u094b\u0915\u094d\u092f\u094b","\u0d1c\u0d2a\u0d4d\u0d2a\u0d3e\u0d7b","\u0d1c\u0d3e\u0d2a\u0d4d\u0d2a\u0d28\u0d40\u0d38\u0d4d","\u0d1f\u0d4b\u0d15\u0d4d\u0d15\u0d3f\u0d2f\u0d4b","\u0b9c\u0baa\u0bcd\u0baa\u0bbe\u0ba9\u0bcd","\u0b9c\u0baa\u0bcd\u0baa\u0bbe\u0ba9\u0bbf\u0baf","\u0b9f\u0bcb\u0b95\u0bcd\u0b95\u0bbf\u0baf\u0bcb","\u0c9c\u0caa\u0cbe\u0ca8\u0ccd","\u0c9c\u0caa\u0cbe\u0ca8\u0cbf","\u0c9f\u0ccb\u0c95\u0cbf\u0caf\u0ccb"],"bd":["\u092c\u093e\u0902\u0917\u094d\u0932\u093e\u0926\u0947\u0936","\u092c\u093e\u0902\u0917\u094d\u0932\u093e\u0926\u0947\u0936\u0940","\u0922\u093e\u0915\u093e","\u0d2c\u0d02\u0d17\u0d4d\u0d32\u0d3e\u0d26\u0d47\u0d36\u0d4d","\u0d2c\u0d02\u0d17\u0d4d\u0d32\u0d3e\u0d26\u0d47\u0d36\u0d3f","\u0d27\u0d3e\u0d15\u0d4d\u0d15","\u0bb5\u0b99\u0bcd\u0b95\u0ba4\u0bc7\u0b9a\u0bae\u0bcd","\u0baa\u0b99\u0bcd\u0b95\u0bb3\u0bbe\u0ba4\u0bc7\u0bb7\u0bcd","\u0b9f\u0bbe\u0b95\u0bcd\u0b95\u0bbe","\u0cac\u0cbe\u0c82\u0c97\u0ccd\u0cb2\u0cbe\u0ca6\u0cc7\u0cb6","\u0cac\u0cbe\u0c82\u0c97\u0ccd\u0cb2\u0cbe\u0ca6\u0cc7\u0cb6\u0cbf","\u0ca2\u0cbe\u0c95\u0cbe"],"lk":["\u0936\u094d\u0930\u0940\u0932\u0902\u0915\u093e","\u0936\u094d\u0930\u0940\u0932\u0902\u0915\u093e\u0908","\u0915\u094b\u0932\u0902\u092c\u094b","\u0d36\u0d4d\u0d30\u0d40\u0d32\u0d19\u0d4d\u0d15","\u0d36\u0d4d\u0d30\u0d40\u0d32\u0d19\u0d4d\u0d15\u0d7b","\u0d15\u0d4a\u0d33\u0d02\u0d2c\u0d4b","\u0b87\u0bb2\u0b99\u0bcd\u0b95\u0bc8","\u0b95\u0bca\u0bb4\u0bc1\u0bae\u0bcd\u0baa\u0bc1","\u0cb6\u0ccd\u0cb0\u0cc0\u0cb2\u0c82\u0c95\u0cbe","\u0cb6\u0ccd\u0cb0\u0cc0\u0cb2\u0c82\u0c95\u0ca8\u0ccd","\u0c95\u0cca\u0cb2\u0c82\u0cac\u0cca"]}
for _code,_aliases in COUNTRY_NATIVE_ALIASES.items():
    COUNTRY_GEOGRAPHY[_code] = "|".join(dict.fromkeys([*COUNTRY_GEOGRAPHY.get(_code,"").split("|"),*_aliases]))

# Active scope is India. Indian science, markets and sports terms are local
# configuration, not special cases in provider/filter code or foreign selectors.
INDIA_CATEGORY_QUERY_SEEDS = {
    "Science & Space Exploration":["science","research","scientist","space","spacecraft","ISRO","astronomy","discovery"],
    "Finance & Markets":["stock","finance","Nifty","Sensex","shares","inflation","central bank","interest rate"],
    "Sports & Athletics":["cricket","football","sports","tournament","league","athlete","team","championship"],
}
INDIA_CATEGORY_MATCH_TERMS = {
    "Science & Space Exploration":["ISRO","Chandrayaan","Gaganyaan","NISAR","Aditya-L1"],
    "Finance & Markets":["Nifty","Sensex","NSE","BSE","SEBI","RBI","Dalal Street"],
    "Sports & Athletics":["cricket","kabaddi","badminton","chess","wrestling","IPL","WPL","ISL","Ranji"],
}
for _name,_seeds in INDIA_CATEGORY_QUERY_SEEDS.items():
    CUSTOM_CATEGORIES[_name]["query_seeds"]=_seeds
    CUSTOM_CATEGORIES[_name]["match_keywords"]=list(dict.fromkeys([
        *CUSTOM_CATEGORIES[_name]["match_keywords"],*INDIA_CATEGORY_MATCH_TERMS[_name]]))
CUSTOM_CATEGORIES["Science & Space Exploration"]["india_entity_terms"]=["ISRO","Chandrayaan","Gaganyaan","NISAR"]
CUSTOM_CATEGORIES["Finance & Markets"]["india_entity_terms"]=["Nifty","Sensex","SEBI"]
CUSTOM_CATEGORIES["Science & Space Exploration"]["foreign_entity_terms"]={"us":["NASA"],"cn":["CNSA"]}

# Unambiguous national space/defence organizations remain subject-country
# evidence even when General/top-news backfill is validating the same report.
COUNTRY_GEOGRAPHY["in"] += "|ISRO|DRDO|Chandrayaan|Gaganyaan"
COUNTRY_GEOGRAPHY["us"] += "|NASA"
COUNTRY_GEOGRAPHY["cn"] += "|CNSA"

# Sandalwood is also a material. The word alone is not proof of cinema.
for _config in CUSTOM_CATEGORIES.values():
    if _config.get("entertainment_guard"):
        _config["ambiguous_keywords"]=list(dict.fromkeys([*_config.get("ambiguous_keywords",[]),"sandalwood"]))
