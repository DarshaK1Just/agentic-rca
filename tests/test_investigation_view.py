from types import SimpleNamespace

from rca.investigation_view import evidence_roles, source_names


def test_evidence_roles_only_label_selected_ids():
    chain = SimpleNamespace(trigger=SimpleNamespace(event_id=2),
        transitions=[SimpleNamespace(event_id=3)], contributing=[],
        precursors=[{'example_event_id': 1}], symptoms=[{'example_event_id': 4}])
    assert evidence_roles(chain) == {1: 'Earlier pattern', 2: 'Candidate event',
                                      3: 'State change', 4: 'Later pattern'}


def test_source_names_hide_private_temporary_paths():
    assert source_names(['/private/secret/abc.log', '/other/abc.log']) == ['abc.log', 'abc.log']


def test_next_checks_match_observed_class_without_prescribing_changes():
    from rca.investigation_view import suggested_checks
    checks = suggested_checks('DB_CONN')
    assert any('connection' in check.lower() for check in checks)
    assert all('increase' not in check.lower() for check in checks)
    assert suggested_checks('UNKNOWN')
