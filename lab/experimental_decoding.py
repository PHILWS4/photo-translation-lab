"""Opt-in Mac diagnosis only. Never imported by the production pipeline.

Beam search keeps four live hypotheses, accumulates normalized log probabilities,
and ranks naturally ended hypotheses by score / generated length (including EOS).
It stops when four ended hypotheses are found. It never forces EOS at the limit.
This is a specified experimental algorithm, not a claim of HF generate parity.
"""
import numpy as np
from lab.core import PipelineError

CONFIG = {'id': 'experimental-beam4-no-cache-128-v1', 'beam_width': 4,
          'max_new_tokens': 128, 'length_penalty': 1, 'early_stopping': 'four-ended',
          'forced_eos': False, 'input_limit': 256}


def beam_search(step, start, eos, pad, width=4, limit=128):
    if width < 1 or limit < 1:
        raise ValueError('width and limit must be positive')
    active, ended = [([start], 0.0)], []
    for _ in range(limit):
        candidates = []
        for ids, score in active:
            logits = np.asarray(step(ids), dtype=np.float64).copy()
            logits[pad] = -np.inf
            if np.isnan(logits).any() or np.isposinf(logits).any() or not np.isfinite(logits).any():
                raise PipelineError('Invalid decoder logits')
            maximum = logits.max()
            logp = logits - maximum - np.log(np.exp(logits - maximum).sum())
            # Stable token-id order breaks equal-score ties deterministically.
            for token in np.argsort(-logp, kind='stable')[:2 * width]:
                if np.isfinite(logp[token]):
                    candidates.append((ids + [int(token)], score + float(logp[token])))
        candidates.sort(key=lambda c: (-c[1], c[0]))
        active = []
        for rank, (ids, score) in enumerate(candidates):
            if ids[-1] == eos:
                if rank < width:
                    ended.append((ids, score))
            elif len(active) < width:
                active.append((ids, score))
            if len(active) == width and rank >= width - 1:
                break
        ended.sort(key=lambda c: (-c[1] / (len(c[0]) - 1), c[0]))
        ended = ended[:width]
        if len(ended) >= width or not active:
            break
    if not ended:
        raise PipelineError('候选束搜索达到生成上限，没有自然结束的译文')
    ids, score = ended[0]
    return {'token_ids': ids[1:], 'log_probability': score,
            'length_normalized_score': score / (len(ids) - 1), 'natural_eos': True}


def translate_candidate(engine, text):
    engine.load_translation()
    tokens = engine.tokenizer(text, return_tensors='np', truncation=False)
    if tokens['input_ids'].shape[1] > CONFIG['input_limit']:
        raise PipelineError('单句超过 256 token；候选实验不会截断输入')
    enc = engine.encoder.run(None, {x.name: tokens[x.name].astype(np.int64)
                                   for x in engine.encoder.get_inputs()})[0]

    def step(ids):
        feed = {'input_ids': np.array([ids], dtype=np.int64), 'encoder_hidden_states': enc,
                'encoder_attention_mask': tokens['attention_mask'].astype(np.int64)}
        return engine.decoder.run(['logits'], {x.name: feed[x.name] for x in engine.decoder.get_inputs()})[0][0, -1]

    result = beam_search(step, engine.config['decoder_start_token_id'],
                         engine.config['eos_token_id'], engine.config['pad_token_id'])
    result['text'] = engine.tokenizer.decode(result['token_ids'], skip_special_tokens=True)
    return result
