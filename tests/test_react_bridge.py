import pytest
from rca.react_app import selected_paths, display_name, serialize_result


def test_browser_cannot_select_server_paths():
    with pytest.raises(ValueError):
        selected_paths(['/etc/passwd'], {'file-0': '/data/sample.log'})
    assert selected_paths(['file-0', 'file-0'], {'file-0': '/data/sample.log'}) == ['/data/sample.log']


def test_upload_display_name_omits_private_path_and_digest():
    assert display_name('/private/' + 'a' * 64 + '_incident.log') == 'incident.log'


def test_result_bridge_preserves_evidence_and_scope(prod_engine):
    engine, stats = prod_engine
    result = engine.investigate('TENANT-X at 12:03', use_llm=False)
    payload = serialize_result(result, stats, ['/private/production.log'])
    assert payload['trigger_id'] == result.chain.trigger.event_id
    assert payload['window'] == list(result.chain.window)
    assert len(payload['evidence']) == len(result.evidence)
    assert payload['sources'] == ['production.log']


def test_sample_selection_only_resolves_bundled_logs():
    from rca.react_app import sample_selection, scenario_query
    catalog={'file-0':'/data/auth_rate_limit_noise.log','file-1':'/data/production_incident_01.log','file-2':'/private/upload.log'}
    assert sample_selection(catalog)==['file-0','file-1']
    for index in (True,-1,4,'0',None):
        with pytest.raises(ValueError):
            scenario_query(index)
    assert 'TENANT-X' in scenario_query(0)
    with pytest.raises(ValueError):
        sample_selection({'file-0':'/private/upload.log'})
