"""Conservative adjacent-line grouping, opt-in diagnosis only; no text correction."""
import math
import re
import numpy as np
from lab.core import PipelineError

CONFIG = {'id': 'adjacent-lines-v2-experimental', 'max_angle_degrees': 20,
          'max_angle_difference': 8, 'max_height_ratio': 1.6,
          'min_center_distance_heights': .65, 'max_center_distance_heights': 2.1,
          'max_center_offset_heights': .8, 'max_left_offset_heights': 1.25,
          'min_horizontal_overlap': .5, 'min_confidence': .85,
          'max_lines': 4, 'max_characters': 500, 'max_tokens': 256,
          'single_word_heading_height_ratio': 1.2,
          'continuation_words': ['a', 'an', 'the', 'of', 'from', 'for', 'to', 'and', 'or', 'with', 'on', 'in', 'at', 'by', 'that']}


def geometry(block):
    try:
        p = np.asarray(block['polygon'], dtype=float)
        if p.shape != (4, 2) or not np.isfinite(p).all():
            return None
        edge = p[1] - p[0]
        width = np.linalg.norm(edge)
        height = (np.linalg.norm(p[3] - p[0]) + np.linalg.norm(p[2] - p[1])) / 2
        if width <= 0 or height <= 0:
            return None
        return p, p.mean(axis=0), float(height), math.degrees(math.atan2(edge[1], edge[0]))
    except (KeyError, TypeError, ValueError):
        return None


def boundary_reason(a, b, ga, gb):
    if ga is None or gb is None:
        return 'invalid_geometry'
    if any(not math.isfinite(float(x.get('confidence', 0))) or float(x.get('confidence', 0)) < CONFIG['min_confidence'] for x in (a, b)):
        return 'low_confidence'
    pa, ca, ha, aa = ga
    pb, cb, hb, ab = gb
    if max(abs(aa), abs(ab)) > CONFIG['max_angle_degrees'] or abs(aa-ab) > CONFIG['max_angle_difference']:
        return 'orientation'
    if max(ha, hb) / min(ha, hb) > CONFIG['max_height_ratio']:
        return 'font_size'
    angle = math.radians((aa + ab) / 2)
    u = np.array([math.cos(angle), math.sin(angle)])
    n = np.array([-u[1], u[0]])
    h = (ha+hb)/2
    distance = float((cb-ca) @ n) / h
    if not CONFIG['min_center_distance_heights'] <= distance <= CONFIG['max_center_distance_heights']:
        return 'line_distance_or_order'
    xa, xb = pa @ u, pb @ u
    overlap = max(0, min(xa.max(), xb.max()) - max(xa.min(), xb.min()))
    if overlap / min(xa.max()-xa.min(), xb.max()-xb.min()) < CONFIG['min_horizontal_overlap']:
        return 'different_column'
    if abs(float((cb-ca) @ u))/h > CONFIG['max_center_offset_heights'] and abs(xa.min()-xb.min())/h > CONFIG['max_left_offset_heights']:
        return 'alignment'
    ta, tb = a['text'].strip(), b['text'].strip()
    if ta.endswith(('.', '!', '?', ':', ';', '-')):
        return 'terminal_or_hyphen'
    if re.match(r'^(?:\d+[.)]\s*|[•*–-]\s+)', tb):
        return 'new_list_item'
    if ta.isupper() != tb.isupper():
        return 'case_style_boundary'
    if ta.isupper() and len(ta.split()) == 1 and ha / hb > CONFIG['single_word_heading_height_ratio']:
        return 'possible_heading'
    # A capitalized next line after a mixed-case fragment may start a new sentence.
    # Accept only explicit continuation cues; otherwise keep the boundary.
    if not ta.isupper() and tb[:1].isupper() and not ta.endswith(',') and ta.split()[-1].lower() not in CONFIG['continuation_words']:
        return 'possible_new_sentence'
    if not any(c.isalpha() for c in ta) or not any(c.isalpha() for c in tb):
        return 'nonlinguistic'
    return None


def organize_candidate(blocks, token_count):
    """Preserve OCR order, exact case/punctuation and source IDs; join only with spaces."""
    usable = [b for b in blocks if b['text'].strip()]
    ids = [b['block_id'] for b in usable]
    if len(set(ids)) != len(ids):
        raise PipelineError('Duplicate source block IDs')
    geometry_by_id = {b['block_id']: geometry(b) for b in usable}
    # Nearby boxes on the same row are ambiguous fragments/columns, not vertical lines.
    ambiguous = set()
    for i, a in enumerate(usable):
        ga = geometry_by_id[a['block_id']]
        if ga is None:
            continue
        for b in usable[i+1:]:
            gb = geometry_by_id[b['block_id']]
            if gb is None:
                continue
            angle = math.radians(ga[3])
            n = np.array([-math.sin(angle), math.cos(angle)])
            if abs(float((gb[1]-ga[1]) @ n)) < .55 * min(ga[2], gb[2]):
                ambiguous.update([a['block_id'], b['block_id']])
    segments, decisions = [], []
    for index, block in enumerate(usable):
        text = block['text'].strip()
        reason = 'first_line'
        if index:
            previous = usable[index-1]
            reason = ('ambiguous_row' if {previous['block_id'], block['block_id']} & ambiguous else
                      boundary_reason(previous, block, geometry_by_id[previous['block_id']], geometry_by_id[block['block_id']]))
            joined = segments[-1]['text'] + ' ' + text
            if reason is None:
                if len(segments[-1]['source_block_ids']) >= CONFIG['max_lines']:
                    reason = 'line_limit'
                elif len(joined) > CONFIG['max_characters'] or token_count(joined) > CONFIG['max_tokens']:
                    reason = 'input_budget'
            decisions.append({'previous_block_id': previous['block_id'], 'block_id': block['block_id'],
                              'merged': reason is None, 'reason': reason or 'adjacent_aligned_lines'})
        if reason is None:
            segments[-1]['text'] += ' ' + text
            segments[-1]['source_block_ids'].append(block['block_id'])
        else:
            segments.append({'segment_id': str(len(segments)), 'source_block_ids': [block['block_id']], 'text': text})
    return {'segments': segments, 'decisions': decisions}
