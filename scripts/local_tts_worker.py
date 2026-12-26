"""Isolated, offline-only neural speech worker. Called with local file paths, never secrets."""
import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    args = parser.parse_args()
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    import torch
    import soundfile as sf
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    model = ParlerTTSForConditionalGeneration.from_pretrained(args.model, local_files_only=True).to(args.device)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    caption_name=model.config.text_encoder._name_or_path
    report_path=Path(__file__).resolve().parents[1]/'data/tts-benchmark/report.json'
    metadata={}
    if report_path.exists():
        report=json.loads(report_path.read_text(encoding='utf-8'))
        if report.get('description_tokenizer',{}).get('model')==caption_name:
            metadata=report['description_tokenizer']
    caches=[report_path.parent/'model-cache',None]
    caption_tokenizer=None
    for cache in caches:
        try:
            caption_tokenizer=AutoTokenizer.from_pretrained(caption_name,revision=metadata.get('revision','main'),
                cache_dir=str(cache) if cache else None,local_files_only=True)
            break
        except OSError:
            continue
    if caption_tokenizer is None:
        raise RuntimeError('Offline caption tokenizer is missing; complete the approved benchmark download.')
    model.eval()
    for chunk in json.loads(args.manifest.read_text(encoding='utf-8')):
        path = args.output / (chunk['id'] + '.wav')
        if not path.exists():
            caption = (chunk['voice'] + " speaks clearly and conversationally at a moderate pace. "
                       "Very clear audio, with no background noise.")
            description = caption_tokenizer(caption, return_tensors='pt').to(args.device)
            prompt = tokenizer(chunk['text'], return_tensors='pt').to(args.device)
            torch.manual_seed(int(chunk['id'][:8], 16))
            with torch.inference_mode():
                result = model.generate(input_ids=description.input_ids,
                    attention_mask=description.attention_mask,
                    prompt_input_ids=prompt.input_ids, prompt_attention_mask=prompt.attention_mask)
            audio = result.detach().cpu().numpy().squeeze()
            temporary = path.with_suffix('.partial.wav')
            sf.write(temporary, audio, model.config.sampling_rate, subtype='PCM_16')
            temporary.replace(path)
        print(json.dumps({'chunk': chunk['id']}), flush=True)


if __name__ == '__main__':
    main()
