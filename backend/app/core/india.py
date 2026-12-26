"""Declarative India geography and shared input resolvers. No state-specific branches."""
import re

# All India is a country-wide sentinel, not a 29th state or ninth UT.
INDIA_STATES_AND_UTS = [
    {"code":"","label":"All India","type":"all","capital":"New Delhi","aliases":["all india","india","bharat"]},
]
_STATE_ROWS = [
 ("AP","Andhra Pradesh","Amaravati","andhra|andhra pradesh|amaravati|visakhapatnam|vizag|vijayawada|tirupati|guntur|kurnool|nellore|rajahmundry|rajahmahendravaram|telugu|andhrite"),
 ("AR","Arunachal Pradesh","Itanagar","arunachal|itanagar|naharlagun|tawang|pasighat|ziro|arunachali"),
 ("AS","Assam","Dispur","assam|dispur|guwahati|gauhati|silchar|dibrugarh|jorhat|tezpur|assamese"),
 ("BR","Bihar","Patna","bihar|patna|gaya|bhagalpur|muzaffarpur|darbhanga|bihari|maithili|bhojpuri"),
 ("CG","Chhattisgarh","Raipur","chhattisgarh|chattisgarh|raipur|naya raipur|atal nagar|bilaspur|bhilai|durg|korba|chhattisgarhi"),
 ("GA","Goa","Panaji","goa|panaji|panjim|margao|madgaon|mapusa|vasco da gama|goan|konkani"),
 ("GJ","Gujarat","Gandhinagar","gujarat|gandhinagar|ahmedabad|surat|vadodara|baroda|rajkot|bhavnagar|jamnagar|gujarati"),
 ("HR","Haryana","Chandigarh","haryana|chandigarh|gurugram|gurgaon|faridabad|panipat|ambala|hisar|rohtak|haryanvi"),
 ("HP","Himachal Pradesh","Shimla / Dharamshala","himachal pradesh|himachal|shimla|simla|dharamshala|dharamsala|kullu|manali|mandi|solan|himachali"),
 ("JH","Jharkhand","Ranchi","jharkhand|ranchi|jamshedpur|dhanbad|bokaro|deoghar|jharkhandi"),
 ("KA","Karnataka","Bengaluru","karnataka|bengaluru|bangalore|mysuru|mysore|mangaluru|mangalore|hubballi|hubli|dharwad|belagavi|belgaum|kalaburagi|gulbarga|kannada|kannadiga"),
 ("KL","Kerala","Thiruvananthapuram","kerala|keralam|thiruvananthapuram|trivandrum|kochi|cochin|kozhikode|calicut|thrissur|trichur|kollam|quilon|kannur|alleppey|alappuzha|palakkad|kottayam|malayalam|malayali"),
 ("MP","Madhya Pradesh","Bhopal","madhya pradesh|bhopal|indore|gwalior|jabalpur|ujjain|sagar|madhya pradeshi"),
 ("MH","Maharashtra","Mumbai","maharashtra|mumbai|bombay|pune|poona|nagpur|thane|nashik|nasik|chhatrapati sambhajinagar|aurangabad|solapur|kolhapur|marathi|maharashtrian"),
 ("MN","Manipur","Imphal","manipur|imphal|thoubal|bishnupur|churachandpur|manipuri|meitei"),
 ("ML","Meghalaya","Shillong","meghalaya|shillong|tura|jowai|nongpoh|meghalayan|khasi|garo"),
 ("MZ","Mizoram","Aizawl","mizoram|aizawl|lunglei|champhai|serchhip|mizo"),
 ("NL","Nagaland","Kohima","nagaland|kohima|dimapur|mokokchung|wokha|naga"),
 ("OD","Odisha","Bhubaneswar","odisha|orissa|bhubaneswar|cuttack|puri|rourkela|sambalpur|berhampur|balasore|odia|oriya"),
 ("PB","Punjab","Chandigarh","punjab|chandigarh|amritsar|ludhiana|jalandhar|patiala|mohali|bathinda|punjabi|indian punjab"),
 ("RJ","Rajasthan","Jaipur","rajasthan|jaipur|jodhpur|udaipur|kota|ajmer|bikaner|jaisalmer|rajasthani"),
 ("SK","Sikkim","Gangtok","sikkim|gangtok|namchi|gyalshing|geyzing|mangan|sikkimese"),
 ("TN","Tamil Nadu","Chennai","tamil nadu|tamilnadu|chennai|madras|coimbatore|madurai|tiruchirappalli|trichy|tiruchi|salem|tirunelveli|tamil"),
 ("TG","Telangana","Hyderabad","telangana|hyderabad|warangal|secunderabad|nizamabad|karimnagar|telanganaite|telugu"),
 ("TR","Tripura","Agartala","tripura|agartala|udaipur tripura|dharmanagar|kailashahar|tripuri|kokborok"),
 ("UP","Uttar Pradesh","Lucknow","uttar pradesh|lucknow|kanpur|varanasi|banaras|allahabad|prayagraj|agra|meerut|noida|greater noida|ghaziabad|gorakhpur|ayodhya|bareilly|uttar pradeshi"),
 ("UK","Uttarakhand","Dehradun / Gairsain","uttarakhand|uttaranchal|dehradun|gairsain|bhararisain|haridwar|rishikesh|nainital|haldwani|almora|uttarakhandi|garhwali|kumaoni"),
 ("WB","West Bengal","Kolkata","west bengal|kolkata|calcutta|howrah|darjeeling|siliguri|durgapur|asansol|bengali"),
]
_UT_ROWS = [
 ("AN","Andaman and Nicobar Islands","Sri Vijaya Puram","andaman and nicobar islands|andaman & nicobar islands|andaman|nicobar|sri vijaya puram|port blair|car nicobar|mayabunder|andamanese|nicobarese"),
 ("CH","Chandigarh","Chandigarh","chandigarh|chandigarhi"),
 ("DH","Dadra and Nagar Haveli and Daman and Diu","Daman","dadra and nagar haveli and daman and diu|dadra and nagar haveli|daman and diu|dadra|nagar haveli|silvassa|daman|diu"),
 ("DL","Delhi (NCT)","New Delhi","delhi|new delhi|delhi nct|nct of delhi|national capital territory of delhi|ncr|noida|gurugram|gurgaon|faridabad|ghaziabad|delhiite"),
 ("JK","Jammu and Kashmir","Srinagar / Jammu","jammu and kashmir|jammu & kashmir|jammu|srinagar|anantnag|baramulla|udhampur|kashmiri|jammu division|indian-administered kashmir"),
 ("LA","Ladakh","Leh","ladakh|leh|kargil|ladakhi"),
 ("LD","Lakshadweep","Kavaratti","lakshadweep|kavaratti|agatti|minicoy|andrott|kalpeni|lakshadweeper"),
 ("PY","Puducherry","Puducherry","puducherry|pondicherry|karaikal|mahe|yanam|puducherrian"),
]
for _kind,_rows in (("state",_STATE_ROWS),("ut",_UT_ROWS)):
    INDIA_STATES_AND_UTS.extend(
        dict(code=code,label=label,type=_kind,capital=capital,
             aliases=list(dict.fromkeys([label.casefold(),*aliases.split("|")])))
        for code,label,capital,aliases in _rows)

# These are optional industry terms only for the explicitly guarded genres.
INDIA_FILM_ALIASES = {
    "KL":("mollywood",), "TN":("kollywood",), "KA":("sandalwood",),
    "AP":("tollywood",), "TG":("tollywood",), "MH":("bollywood",),
}
# Ambiguous shared place names alone cannot override an explicit foreign country.
INDIA_AMBIGUOUS_ALIASES = {"punjab","punjabi","hyderabad","naga","mahe","bilaspur","bengali","tamil","telugu","konkani","bhojpuri","odia","oriya"}
STATE_CODE_ALIASES = {"IN":"","ALL":"","OR":"OD","TS":"TG","UA":"UK","DD":"DH","DN":"DH"}
DATE_WINDOWS = [
    {"code":"24h","label":"Last 24 hours","days":1},
    {"code":"48h","label":"Last 48 hours","days":2},
    {"code":"72h","label":"Last 72 hours","days":3},
    {"code":"7d","label":"Last 7 days","days":7},
    {"code":"14d","label":"Last 14 days","days":14},
    {"code":"30d","label":"Last 30 days","days":30},
    {"code":"today","label":"Today (UTC)","days":1},
]
DATE_WINDOW_DAYS={window["code"]:window["days"] for window in DATE_WINDOWS}

def resolve_state(value):
    text=(value or "").strip()
    if not text:
        return INDIA_STATES_AND_UTS[0]
    canonical=STATE_CODE_ALIASES.get(text.upper(),text.upper())
    # Codes and official labels take precedence over shared capital/city aliases.
    for state in INDIA_STATES_AND_UTS:
        if state["code"]==canonical or state["label"].casefold()==text.casefold():
            return state
    for state in INDIA_STATES_AND_UTS:
        if text.casefold() in state["aliases"]:
            return state
    raise ValueError("Unknown Indian state or union territory")

def optional_state(value):
    try:
        return resolve_state(value)
    except ValueError:
        return None

def scope_regions(request):
    state=resolve_state(getattr(request,"state",""))
    regions=([state["label"]] if state["code"] else [])+list(request.region_keywords)
    return list(dict.fromkeys(regions))

def focus_query(request):
    return " ".join(part for part in [request.query.strip(),getattr(request,"city_keyword","").strip()] if part)

def state_aliases(state,topics=(),language="en",categories=None):
    result=list(state["aliases"])
    if language=="en" and categories and any(categories[t].get("entertainment_guard") for t in topics):
        result=result[:1]+list(INDIA_FILM_ALIASES.get(state["code"],()))+result[1:]
    return tuple(dict.fromkeys(result))

# Primary regional-script spellings used by configured narration languages.
NATIVE_STATE_ALIASES = {"KL":("\u0d15\u0d47\u0d30\u0d33\u0d02","\u0d15\u0d4a\u0d1a\u0d4d\u0d1a\u0d3f"),"KA":("\u0c95\u0cb0\u0ccd\u0ca8\u0cbe\u0c9f\u0c95","\u0cac\u0cc6\u0c82\u0c97\u0cb3\u0cc2\u0cb0\u0cc1"),"TN":("\u0ba4\u0bae\u0bbf\u0bb4\u0bcd\u0ba8\u0bbe\u0b9f\u0bc1","\u0b9a\u0bc6\u0ba9\u0bcd\u0ba9\u0bc8"),"DL":("\u0926\u093f\u0932\u094d\u0932\u0940",),"MH":("\u092e\u0939\u093e\u0930\u093e\u0937\u094d\u091f\u094d\u0930",),"UP":("\u0909\u0924\u094d\u0924\u0930 \u092a\u094d\u0930\u0926\u0947\u0936",)}
for _entry in INDIA_STATES_AND_UTS:
    _entry["aliases"].extend(NATIVE_STATE_ALIASES.get(_entry["code"],()))
