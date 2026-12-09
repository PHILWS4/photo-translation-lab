import copy
import pytest
from lab.core import PipelineError
from lab.experimental_organization import organize_candidate


def b(i, text, x=0, y=0, w=100, h=20, confidence=.99):
    return dict(block_id=str(i), text=text, confidence=confidence,
                polygon=[[x,y],[x+w,y],[x+w,y+h],[x,y+h]])


def run(blocks, counter=lambda text: len(text.split())):
    return organize_candidate(blocks, counter)


def test_traceable_join_without_changing_text_or_input():
    blocks=[b(0,' PLEASE '),b(1,'RING',y=27),b(2,'BELL',y=54)]
    original=copy.deepcopy(blocks)
    r=run(blocks)
    assert r['segments']==[dict(segment_id='0',source_block_ids=['0','1','2'],text='PLEASE RING BELL')]
    assert blocks==original


@pytest.mark.parametrize('second', [b(1,'other',x=200,y=27), b(1,'other',y=200),
                                  b(1,'other',y=-27), b(1,'other',y=27,confidence=.2),
                                  b(1,'other',y=27,h=60), b(1,'2. Next item',y=27)])
def test_separates_unsafe_pairs(second):
    assert len(run([b(0,'Some text'),second])['segments'])==2


def test_complete_sentences_headings_and_hyphens_stay_separate():
    for a, c in [('Hello.','World'),('HEADING','Body'),('Split-','word')]:
        assert len(run([b(0,a),b(1,c,y=27)])['segments'])==2


def test_ambiguous_row_not_joined_to_next_line():
    r=run([b(0,'LEFT'),b(1,'RIGHT',x=150),b(2,'NEXT',x=150,y=27)])
    assert len(r['segments'])==3
    assert r['decisions'][1]['reason']=='ambiguous_row'


def test_budget_splits_without_dropping_or_truncating():
    blocks=[b(0,'LONG'),b(1,'TEXT',y=27)]
    r=run(blocks,lambda text: 257 if ' ' in text else 1)
    assert [x['text'] for x in r['segments']]==['LONG','TEXT']
    assert r['decisions'][0]['reason']=='input_budget'


def test_empty_invalid_geometry_and_duplicate_ids():
    assert run([])['segments']==[]
    a=b(0,'ONE');a['polygon']=[[float('nan'),0]]*4
    assert len(run([a,b(1,'TWO',y=27)])['segments'])==2
    with pytest.raises(PipelineError,match='Duplicate'):
        run([b(0,'ONE'),b(0,'TWO',y=27)])


def test_unpunctuated_sentence_and_heading_boundaries():
    assert len(run([b(0,'Check out time 10am'),b(1,'Rooms are serviced daily.',y=27)])['segments'])==2
    assert len(run([b(0,'NOTICE',h=26),b(1,'KEEP GATE',y=33)])['segments'])==2
    # Preserve explicit continuation into a capitalized proper name.
    assert len(run([b(0,'Permission from'),b(1,'The Park Authority.',y=27)])['segments'])==1
