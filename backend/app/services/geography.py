import re

PLACES = ("India|Delhi|New Delhi|Mumbai|Bengaluru|Bangalore|Chennai|Kolkata|Hyderabad|Pune|Kochi|"
          "Andhra Pradesh|Arunachal Pradesh|Assam|Bihar|Chhattisgarh|Goa|Gujarat|Haryana|Himachal Pradesh|"
          "Jharkhand|Karnataka|Kerala|Madhya Pradesh|Maharashtra|Manipur|Meghalaya|Mizoram|Nagaland|"
          "Odisha|Rajasthan|Sikkim|Tamil Nadu|Telangana|Tripura|Uttar Pradesh|Uttarakhand|West Bengal|"
          "Chandigarh|Ladakh|Lakshadweep|Puducherry|Andaman and Nicobar Islands|Dadra and Nagar Haveli|"
          "Daman and Diu|Indian Punjab|Indian-administered Kashmir")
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
