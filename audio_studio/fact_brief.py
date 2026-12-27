"""Python-owned source excerpts: the model selects references, never rewrites citations."""
import copy
import re
from .utils import clean_text

def source_catalog(story):
    source = clean_text(story['body_text'])
    pieces = re.split(r'(?<=[.!?])\s+(?=[A-Z])', source)
    chunks = []
    for piece in pieces:
        while len(piece) > 900:
            cut = piece.rfind(' ', 0, 900)
            if cut < 1:
                cut = 900
            chunks.append(piece[:cut])
            piece = piece[cut:].strip()
        if piece:
            chunks.append(piece)
    return [{'id': f'S{i+1}', 'text': text} for i, text in enumerate(chunks)]

def resolve_brief(raw, story):
    if not isinstance(raw, dict) or 'facts' not in raw:
        return raw  # Existing validated checkpoints and legacy fixture responses.
    facts = raw['facts']
    if not isinstance(facts, list) or not facts:
        raise ValueError('Fact records must be nonempty.')
    catalog = {row['id']: row['text'] for row in source_catalog(story)}
    claims, evidence, references = [], [], []
    for item in facts:
        if not isinstance(item, dict) or not isinstance(item.get('claim'), str):
            raise ValueError('Invalid fact record.')
        refs = item.get('source_refs')
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or ref not in catalog for ref in refs):
            raise ValueError('Missing or unknown source reference.')
        refs = list(dict.fromkeys(refs))
        claims.append(item['claim'])
        evidence.append([catalog[ref] for ref in refs])
        references.append(refs)
    result = copy.deepcopy(raw)
    result.pop('facts')
    result.update(core_facts=claims, fact_evidence=evidence, fact_source_refs=references)
    return result
