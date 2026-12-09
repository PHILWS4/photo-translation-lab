import numpy as np
import pytest
from lab.core import PipelineError
from lab.experimental_decoding import beam_search


def test_beam_escapes_greedy_dead_end_and_never_selects_pad():
    # Token 1 looks best initially but loops; token 2 terminates naturally.
    def step(ids):
        if len(ids) == 1:
            return [-100, 2, 1.9, 100]
        return ([0, -100, -100, 100] if ids[1] == 2 else [-100, 2, -100, 100])
    result = beam_search(step, start=3, eos=0, pad=3, width=2, limit=4)
    assert result['token_ids'] == [2, 0]
    assert result['natural_eos']


def test_no_forced_eos_at_cap():
    with pytest.raises(PipelineError, match='自然结束'):
        beam_search(lambda ids: [-np.inf, 5, 0], start=2, eos=0, pad=2, limit=3)


def test_eos_never_expanded_and_ties_repeatably_resolved():
    def step(ids):
        assert 0 not in ids
        return [3, 3, 3, 100]
    a = beam_search(step, 3, 0, 3, width=2, limit=3)
    assert a == beam_search(step, 3, 0, 3, width=2, limit=3)
    assert a['token_ids'][-1] == 0


def test_invalid_logits_are_rejected():
    with pytest.raises(PipelineError, match='logits'):
        beam_search(lambda ids: [np.nan, 0], 1, 0, 1)
