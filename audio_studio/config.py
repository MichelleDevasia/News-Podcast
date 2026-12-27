"""Environment-driven, no-card defaults. Never loads or displays .env files."""
from dataclasses import dataclass, field
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROMPT_VERSION = "v2"
USER_AGENT = "audio-studio/1.0"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b")
# Strict, reviewed hosted-only allowlist; unknown/proxied/Paid-only models are denied.
# Pricing source: developers.cloudflare.com/workers-ai/platform/pricing/ (2026-12-26).
CF_MODELS = {
 "@cf/meta/llama-3.3-70b-instruct-fp8-fast": {
  "source":"hosted", "free_tier":True, "input_neurons_per_million":26668,
  "output_neurons_per_million":204805,
 },
}
BANNED_PHRASES = (
 "let's dive in", "lets dive in", "dive in", "unpack", "delve", "crucial",
 "game-changer", "game changer", "it's worth noting", "that's a great question",
 "great question", "fascinating", "tapestry", "landscape", "indeed", "trajectory",
 "gauge saturation", "practical stake", "core facts", "tension point", "word-of-mouth", "word of mouth",
)
PAUSE_RANGES = {"reaction":(200,350), "handoff":(250,400), "answer":(450,650), "story":(900,1400)}

@dataclass
class Settings:
 groq_model: str = "openai/gpt-oss-120b"
 groq_fallback_models: tuple[str,...] = ("openai/gpt-oss-20b",)
 cf_model: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
 openrouter_models: tuple[str,...] = ("openrouter/free",)
 provider_order: tuple[str,...] = ("groq","cloudflare","openrouter")
 groq_gap: float = 11.5
 cf_gap: float = 2.0
 openrouter_gap: float = 3.5
 groq_rpm: int = 10
 groq_rpd: int = 100
 groq_tpm: int = 8000
 groq_tpd: int = 200000
 cf_neurons: int = 10000
 openrouter_rpd: int = 50
 max_completion_tokens: int = 3500
 timeout: float = 60.0
 max_backoff: float = 90.0
 calibrated_wpm: float = 135.0
 target_story_seconds: float = 90.0
 voice_a: str = "en-IN-NeerjaNeural"
 voice_b: str = "en-IN-PrabhatNeural"
 rate_a: str = "+0%"
 rate_b: str = "+0%"
 pitch_a: str = "+0Hz"
 pitch_b: str = "+0Hz"
 amb_volume: float = 0.045
 ffmpeg_threads: int = 2
 cache_dir: Path = field(default_factory=lambda:ROOT/".cache")
 audio_cache_dir: Path = field(default_factory=lambda:ROOT/".cache_audio")
 story_cache_dir: Path | None = None
 gemini_model: str = ""
 gemini_daily_cap: int = 0
 gemini_free_grounding_confirmed: bool = False

 @classmethod
 def from_env(cls):
  result=cls()
  string_fields={"GROQ_MODEL":"groq_model","CF_MODEL":"cf_model","GEMINI_MODEL":"gemini_model",
   "AUDIO_VOICE_A":"voice_a","AUDIO_VOICE_B":"voice_b"}
  for env,name in string_fields.items():
   if os.environ.get(env):setattr(result,name,os.environ[env].strip())
  for env,name in [("OPENROUTER_FREE_MODELS","openrouter_models"),("GROQ_FALLBACK_MODELS","groq_fallback_models")]:
   if env in os.environ and (os.environ[env].strip() or name=='groq_fallback_models'):setattr(result,name,tuple(x.strip() for x in os.environ[env].split(',') if x.strip()))
  for env,name,minimum,maximum in [
   ("AUDIO_CALIBRATED_WPM","calibrated_wpm",80,220),
   ("GROQ_MIN_INTERVAL","groq_gap",11.5,120),
   ("AUDIO_CF_MIN_INTERVAL","cf_gap",1.1,120),
   ("AUDIO_OPENROUTER_MIN_INTERVAL","openrouter_gap",3.5,120),
  ]:
   if os.environ.get(env):setattr(result,name,max(minimum,min(maximum,float(os.environ[env]))))
  result.gemini_daily_cap=max(0,min(100,int((os.environ.get("GEMINI_DAILY_CAP") or "0"))))
  result.gemini_free_grounding_confirmed=os.environ.get("GEMINI_FREE_GROUNDING_CONFIRMED")=="1"
  return result

 def validate(self):
  if self.groq_model not in GROQ_MODELS or any(m not in GROQ_MODELS for m in self.groq_fallback_models):
   raise ValueError("Groq model is outside the reviewed free-tier text-model allowlist.")
  if not self.provider_order or len(set(self.provider_order))!=len(self.provider_order) or any(p not in ('groq','cloudflare','openrouter') for p in self.provider_order):
   raise ValueError("provider-order must contain distinct known provider names.")
  if not self.openrouter_models or any(not(m.endswith(':free') or m=='openrouter/free') for m in self.openrouter_models):
   raise ValueError("OpenRouter accepts only :free models or openrouter/free; paid models are forbidden.")
  if self.max_completion_tokens>3500 or self.max_completion_tokens<1:raise ValueError("Invalid completion cap.")
  if not .025<=self.amb_volume<=.06:raise ValueError("amb-volume must be between 0.025 and 0.06.")
  if self.voice_a==self.voice_b:raise ValueError("Hosts require two distinct voices.")
  if self.groq_gap<11.5 or self.openrouter_gap<3.5:raise ValueError("Provider pacing cannot be lowered below safety defaults.")
  if not 80<=self.calibrated_wpm<=220:raise ValueError('calibrated WPM must be between 80 and 220.')
  if self.groq_rpd>100 or self.groq_rpm>10 or self.groq_tpm>8000 or self.groq_tpd>200000 or self.cf_neurons>10000 or self.openrouter_rpd>50:raise ValueError('Safety caps cannot exceed reviewed no-card free-tier defaults.')
  if not 30<=self.target_story_seconds<=180:raise ValueError("target-story-seconds must be between 30 and 180.")
  return self

# Audio attribution heuristics are editorial-role anchored, not a capitalized-word list.
ATTRIBUTION_ROLES=('director','actor','actress','tracker','agency','minister','president','governor','researcher','scientist','officer','inspector','general','spokesperson','chairperson','chairman','advisor','adviser','secretary','commissioner','leader')
ATTRIBUTION_VERBS=('said','told','added','announced','stated','explained','noted','confirmed','argued','warned','assured','acknowledged','directorial')
ATTRIBUTION_NOISE=frozenset(('the its it this that she he they according released speaking follow download budget chief principal prime minister advisor adviser state home affairs senior deputy former additional district magistrate inspector general national union government cabinet court act bill president director governor opposition leader parliamentary agriculture education school central range police').split())

ATTRIBUTION_TIME_WORDS=frozenset('monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december'.split())
