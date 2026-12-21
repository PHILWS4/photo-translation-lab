"""Reading order for English signs and single-column prose."""
import math
import re
from dataclasses import dataclass


@dataclass
class Line:
    text: str
    ids: list
    left: float
    right: float
    y: float
    height: float
    angle: float

    @classmethod
    def from_block(cls, block):
        try:
            a, b, c, d = block["polygon"]
            h = (math.dist(a, d) + math.dist(b, c)) / 2
            angle = math.atan2(b[1]-a[1], b[0]-a[0])
            x = [p[0] for p in (a,b,c,d)]
            y = sum(p[1] for p in (a,b,c,d)) / 4
            if not all(map(math.isfinite, [*x,y,h,angle])) or h <= 0 or abs(angle) > .65:
                raise ValueError
            return cls(block["text"].strip(), [block["block_id"]], min(x), max(x), y, h, angle)
        except (KeyError, TypeError, ValueError, IndexError):
            return cls(block["text"].strip(), [block["block_id"]], 0, 0, 0, 0, 0)


def same_row(a, b):
    h = min(a.height, b.height)
    return (h > 0 and abs(a.y-b.y) <= .48*h and abs(a.angle-b.angle) < .2
            and max(a.height,b.height) <= 1.6*h)


def lines(blocks):
    # Keep OCR's row order, but correct right-before-left detections within a row.
    rows = []
    for block in blocks:
        if not block["text"].strip():
            continue
        box = Line.from_block(block)
        if not rows or not same_row(rows[-1][0], box):
            rows.append([])
        rows[-1].append(box)
    for row in rows:
        current = None
        for box in sorted(row, key=lambda b:b.left):
            if (current and box.left-current.right <= 2*min(current.height,box.height)
                    and not current.text.endswith(('.', '!', '?', ':', ';'))
                    and len(current.text)+len(box.text)<200):
                current.text += ' ' + box.text
                current.ids.extend(box.ids)
                current.right = max(current.right, box.right)
            else:
                if current:
                    yield current
                current = box
        yield current


def continues(a, b):
    h = min(a.height, b.height)
    if (not h or abs(a.angle-b.angle) > .21 or max(a.height,b.height)>1.45*h
            or not .55*h <= b.y-a.y <= 2.35*h):
        return False
    overlap = min(a.right,b.right)-max(a.left,b.left)
    if overlap < .5*min(a.right-a.left,b.right-b.left):
        return False
    if min(abs(a.left-b.left),abs(a.left+a.right-b.left-b.right)/2)>1.35*h:
        return False
    if (a.text.endswith(('.', '?', '!', ':', ';')) or
            re.match(r'^(?:\d+[.)]|[•*–-]|(?:mon|tue|wed|thu|fri|sat|sun)\b)', b.text, re.I)
            or re.search(r'\d\s*(?:am|pm)\b', a.text, re.I)):
        return False
    if a.text.upper() in {'NOTICE','WARNING','CAUTION','DANGER','INFORMATION'}:
        return False
    return (b.text[0].islower() or a.text.endswith((',', '-'))
            or a.text.split()[-1].lower() in {'and','or','the','a','of','for','to','in','on','by','with'}
            or (a.text.isupper() and b.text.isupper() and len(a.text.split()) <= 5))


def sentences(blocks):
    groups = []
    for line in lines(blocks):
        if (not groups or not continues(groups[-1][-1], line) or len(groups[-1]) >= 6
                or sum(len(x.text)+1 for x in groups[-1])+len(line.text)>200):
            groups.append([])
        groups[-1].append(line)
    result = []
    for group in groups:
        text = group[0].text
        for line in group[1:]:
            if text.endswith('-') and line.text[0].islower():
                text = text[:-1]+line.text
            else:
                text += ' '+line.text
        result.append(dict(segment_id=str(len(result)), text=text,
                           source_block_ids=[i for line in group for i in line.ids]))
    return result


def translation_input(segment):
    # Preserve displayed OCR. Normalize shouting and punctuation only for the model.
    text = segment['text']
    if text.isupper() and ' ' in text and not any(c.isdigit() for c in text):
        text = text.capitalize()
    if ' ' in text and text[-1].isalpha() and len(text)<200:
        text += '.'
    return {**segment, 'text':text}
