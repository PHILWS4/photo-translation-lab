from lab.sentences import sentences, translation_input


def box(i, text, x, y, width, height=20):
    return dict(block_id=str(i), text=text,
                polygon=[[x,y],[x+width,y],[x+width,y+height],[x,y+height]])


def test_reverse_fragments_and_heading():
    blocks = [box(0,'PROHIBITED AREA',0,0,300,35),
              box(1,'AND',225,50,55),box(2,'PHOTOGRAPHY',20,53,175),
              box(3,'FORBIDDEN',170,83,120),box(4,'SKETCHING',10,85,135)]
    title, body = sentences(blocks)
    assert title['text'] == 'PROHIBITED AREA'
    assert body['text'] == 'PHOTOGRAPHY AND SKETCHING FORBIDDEN'
    assert body['source_block_ids'] == ['2','1','4','3']
    assert translation_input(body)['text'] == 'Photography and sketching forbidden.'


def test_wrap_and_separate_sentences():
    blocks = [box(0,'Please keep the',0,0,220),box(1,'door closed.',0,28,175),
              box(2,'Thank you.',0,56,140)]
    assert [s['text'] for s in sentences(blocks)] == ['Please keep the door closed.', 'Thank you.']


def test_columns_items_and_missing_geometry():
    blocks = [box(0,'LEFT',0,0,60),box(1,'RIGHT',300,0,65),
              box(2,'1. OPEN',300,25,70),dict(block_id='3',text='late')]
    assert [s['text'] for s in sentences(blocks)] == ['LEFT','RIGHT','1. OPEN','late']


def test_schedule_and_hyphen():
    blocks = [box(0,'Tue',0,0,40),box(1,'2 pm',60,0,70),
              box(2,'Wed',0,28,40),box(3,'Closed',60,28,80)]
    assert [s['text'] for s in sentences(blocks)] == ['Tue 2 pm','Wed Closed']
    assert sentences([box(0,'infor-',0,0,60),box(1,'mation',0,30,70)])[0]['text']=='information'
