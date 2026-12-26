import re

from backend.app.core.india import INDIA_STATES_AND_UTS

# The compatibility crime helper uses the same registry as active selection.
PLACES = "|".join(re.escape(term) for term in sorted({
    "India", "Indian", "Bharat", *(alias for entry in INDIA_STATES_AND_UTS
    for alias in entry["aliases"])
}, key=len, reverse=True))
CASE = re.compile(r"\b(?:arrest(?:s|ed)?|shot|shooting|killed|homicide|abuse|criminal charges|death under investigation|cause of death remains under investigation|Taser|fraud|scam|murder|theft|robbery|assault|charged|convicted|sentenced|kidnapping|evacuation|missing person|investigat(?:es?|ing|ion)\s+(?:a |the |an )?(?:case|death|crime|killing)|crimes?)\b",re.I)
LOCATION = re.compile(r"\b(?:in|across|near|throughout|outside)\s+(?:the state of\s+)?("+PLACES+r")\b|\b("+PLACES+r")\s+(?:police|court|authorities|crime branch|residents|woman|man)\b",re.I)

def crime_evidence(title,body):
    for sentence in re.split(r"(?<=[.!?])\s+|\n",title+"\n"+body):
        if CASE.search(sentence):
            location=LOCATION.search(sentence)
            if location:
                return location.group()
    return ""

def strip_attribution(text,publisher):
    if publisher:
        text=re.sub(r"(?:\s*[-|–—]\s*|\s+)"+re.escape(publisher)+r"\s*$","",text,flags=re.I)
        text=re.sub(r"^by\s+"+re.escape(publisher)+r"\s*[:|–—-]\s*","",text,flags=re.I)
    return text.strip()
