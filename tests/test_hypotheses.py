"""Adversarial candidate selection; rule scores are not causal proof."""
from rca.pipeline import build_engine


def investigate(tmp_path, lines):
    path = tmp_path / 'case.log'
    path.write_text('\n'.join(lines) + '\n')
    engine, _ = build_engine([str(path)])
    engine.chat_model = None
    return engine.investigate('What failed for TENANT-TEST?', use_llm=False).chain


def event(time, level, component, message):
    return f'2026-05-26T{time}Z [TENANT-TEST] {level} [{component}] {message}'


def test_early_unrelated_warning_does_not_win(tmp_path):
    chain = investigate(tmp_path, [
        event('12:00:00', 'WARN', 'cache.Refresh', 'Background refresh delayed'),
        event('12:04:00', 'ERROR', 'db.DataSource', 'ConnectionTimeoutException: idle connection unavailable'),
        event('12:04:01', 'WARN', 'circuit.Breaker', 'State changed CLOSED -> OPEN'),
        *[event(f'12:04:{i:02}', 'ERROR', 'gateway.API', '503 Service Unavailable') for i in range(2, 20)],
    ])
    assert chain.trigger.component == 'db.DataSource'
    assert len(chain.hypotheses) == 2
    assert chain.hypotheses[0]['event_id'] == chain.trigger.event_id
    assert 'not a probability' in chain.hypotheses[0]['score_basis']


def test_equally_supported_failures_abstain(tmp_path):
    chain = investigate(tmp_path, [
        event('12:00:00', 'ERROR', 'db.A', 'ConnectionTimeoutException'),
        event('12:00:00', 'ERROR', 'db.B', 'DeadlockException'),
    ])
    assert chain.trigger is None
    assert len(chain.hypotheses) == 2
    assert all(h['status'] == 'contested' for h in chain.hypotheses)
    assert any('ambiguous' in n.lower() for n in chain.notes)


def test_later_failure_is_not_assumed_to_explain_earlier_effects(tmp_path):
    chain = investigate(tmp_path, [
        event('12:00:02', 'ERROR', 'db.Late', 'ConnectionTimeoutException'),
        event('12:00:01', 'WARN', 'circuit.Breaker', 'State changed CLOSED -> OPEN'),
        event('12:00:00', 'ERROR', 'db.Early', 'DeadlockException'),
    ])
    assert chain.trigger.component == 'db.Early'
    late = next(h for h in chain.hypotheses if h['component'] == 'db.Late')
    assert any('after' in reason for reason in late['contradictions'])


def test_isolated_unrecognized_warning_does_not_become_root_cause(tmp_path):
    chain = investigate(tmp_path, [event('12:00:00', 'WARN', 'cache.Refresh', 'Refresh delayed')])
    assert chain.trigger is None
    assert chain.hypotheses[0]['status'] == 'insufficient_evidence'
    assert chain.hypotheses[0]['evidence_gaps']


def test_temporal_reasons_reference_actual_selected_events(tmp_path):
    chain = investigate(tmp_path, [
        event('12:00:00', 'ERROR', 'db.A', 'ConnectionTimeoutException'),
        event('12:00:01', 'WARN', 'circuit.Breaker', 'State changed CLOSED -> OPEN'),
    ])
    assert chain.hypotheses[0]['related_event_ids'] == [2]
    assert chain.hypotheses[0]['earlier_event_ids'] == []
