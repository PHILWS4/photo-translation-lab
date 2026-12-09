import copy
import pytest
from scripts.audit_output_quality import collect, repetition_flags


def trial(task='a', phase='formal', outcome='SUCCESS'):
    return dict(phase=phase, batch_id='test', sample_id='01', mode='S0', sequence=1,
                outcome=outcome, input_sha256='image', segments=['NO SMOKING'],
                translations=['禁止吸烟'], measurement={'task_id': task, 'model': {'version': 'fixed'}})


def test_dedup_preserves_provenance_excludes_warmup_and_keeps_failures():
    rows = [trial(), trial('b'), trial('w', 'warmup'), trial('e', outcome='ERROR')]
    before = copy.deepcopy(rows)
    result = collect(rows)
    assert result['counts'] == {'SUCCESS': 2, 'ERROR': 1}
    assert len(result['variants']) == 1
    assert len(result['variants'][0]['occurrences']) == 2
    assert result['variants'][0]['human_review']['reference_chinese'] is None
    assert len(result['failures']) == 1
    assert rows == before


def test_output_and_model_changes_are_not_merged():
    a, b, c = trial(), trial('b'), trial('c')
    b['translations'] = ['不能吸烟']
    c['measurement']['model']['version'] = 'changed'
    assert len(collect([a, b, c])['variants']) == 3


def test_invalid_alignment_and_duplicate_rejected():
    a = trial()
    with pytest.raises(ValueError, match='Duplicate'):
        collect([a, a])
    a['translations'] = []
    with pytest.raises(ValueError, match='unaligned'):
        collect([a])


def test_repetition_is_only_a_flag():
    assert repetition_flags('摄影摄影摄影摄影像')
    assert not repetition_flags('禁止吸烟')
    # Semantic errors cannot be detected by this rule.
    assert not repetition_flags('坟墓')
