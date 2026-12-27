"""Transparent, deterministic reading of supplied text when AI scripting fails."""
import copy
import re
from .utils import clean_text,count_words,normalize_tts,digest

def reading_source(story):
    summary=clean_text(story.get('summary'))
    if summary:
        return summary,'supplied_summary'
    sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',clean_text(story['body_text']))
    selected=[]
    for sentence in sentences:
        selected.append(sentence)
        if len(selected)>=3 or count_words(' '.join(selected))>=180:
            break
    return ' '.join(selected),'extractive_source_sentences'

def fallback_key(story):
    text,kind=reading_source(story)
    return digest({'story':story,'text':text,'kind':kind,'fallback_version':1})+'.summary.json'

def summary_reading(story,settings,reason):
    text,kind=reading_source(story)
    if not text:
        raise ValueError('No supplied summary or source sentences are available to read.')
    letters=sum(c.isalpha() for c in text)
    if letters and len(re.findall('[A-Za-z]',text))/letters<.85:
        raise ValueError('Summary reading currently requires English source text.')
    sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',text)
    middle=max(1,(len(sentences)+1)//2)
    first=' '.join(sentences[:middle]);second=' '.join(sentences[middle:])
    turns=[{'speaker':'host_a','text':normalize_tts('Conversation generation was unavailable for this story. Here is a summary reading. '+first),'fact_refs':['F1']}]
    turns.append({'speaker':'host_b','text':normalize_tts(second or 'That is the summary from '+story['source_name']+'.'),'fact_refs':['F2'] if second else []})
    # No model-produced wording is copied into this output.
    result={key:copy.deepcopy(story.get(key)) for key in ('story_id','headline','source_name','url','published_at','sources')}
    result.update(turns=turns,generation_mode='summary_reading',fallback_reason=reason,
        fallback_source_kind=kind,fallback_source_text=text,
        word_budget={'kind':'source_reading','target':[],'repair':[]},
        brief={'core_facts':[first]+([second] if second else []),'fact_evidence':[first]+([second] if second else []),'derived_comparisons':[]},
        provider_used={'provider':'none','model':'none'},brief_provider={'provider':'none','model':'none'},
        generation_calls=[],banned_hits=[],cache_hit=False,
        context_origin=story.get('context_origin','unknown'),original_body_characters=story.get('original_body_characters',len(story['body_text'])),
        context_truncated=story.get('context_truncated',False),input_metadata=copy.deepcopy(story.get('metadata',{})),
        validation_limitations='Deterministic source/summary reading, not an AI conversation or independent fact verification.')
    return result
