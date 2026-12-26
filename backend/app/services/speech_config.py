"""Declarative local voice candidates; availability is not quality certification."""
LANGUAGE_VOICES = {
    "en": ("Thoma", "Mary"),
    "ml": ("Anjali", "Harish"),
    "ta": ("Kavitha", "Jaya"),
    "hi": ("Rohit", "Divya"),
    "kn": ("Suresh", "Anu"),
}
LANGUAGE_NAMES = {"en": "English", "ml": "Malayalam", "ta": "Tamil", "hi": "Hindi", "kn": "Kannada"}
DURATIONS = (5, 10, 15, 20, 30)
# Starting estimates only. Actual MP3 durations are measured after synthesis.
WORDS_PER_MINUTE = {"en": 140, "ml": 105, "ta": 110, "hi": 130, "kn": 110}
SCRIPT_RANGES = {"ml": (0x0D00, 0x0D7F), "ta": (0x0B80, 0x0BFF), "hi": (0x0900, 0x097F), "kn": (0x0C80, 0x0CFF)}

# Initial calibration from the normal-rate Windows episode (689 words / 335 seconds).
# Natural pauses and technical names affect duration; always report measured MP3 length.
PROVIDER_WORD_RATES = {"windows_desktop": {"en": 125}, "indic_parler": WORDS_PER_MINUTE}

SPEECH_PROFILE_VERSION = "normal-rate-v1"

INTRO_MARKERS = {
    "en": ("welcome", "hello", "good morning", "good evening", "good afternoon", "this is your", "you're listening"),
    "ml": ("\u0d28\u0d2e\u0d38\u0d4d\u0d15\u0d3e\u0d30\u0d02", "\u0d38\u0d4d\u0d35\u0d3e\u0d17\u0d24\u0d02"),
    "ta": ("\u0bb5\u0ba3\u0b95\u0bcd\u0b95\u0bae\u0bcd",),
    "hi": ("\u0928\u092e\u0938\u094d\u0915\u093e\u0930", "\u0938\u094d\u0935\u093e\u0917\u0924"),
    "kn": ("\u0ca8\u0cae\u0cb8\u0ccd\u0c95\u0cbe\u0cb0", "\u0cb8\u0ccd\u0cb5\u0cbe\u0c97\u0ca4"),
}
