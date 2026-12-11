"""Trust boundaries: time scope, chronology, references and opt-out."""
from types import SimpleNamespace

from rca.agent.graph import _plan_node, _resolve_time_window
from rca.synth.lineage import verify_citations


def test_deterministic_planner_never_invokes_model(monkeypatch):
    import rca.agent.graph as graph
    monkeypatch.setattr(graph, "settings", SimpleNamespace(use_llm_planner=True))

    class ForbiddenModel:
        def invoke(self, messages):
            raise AssertionError("model should never be called")

    # _plan_node catches provider exceptions, so track attempts explicitly too.
    model = ForbiddenModel()
    calls = []
    model.invoke = lambda messages: calls.append(messages)
    state = _plan_node({"query": "Why TENANT-X?", "tenants": ["TENANT-X"],
                        "use_llm": False}, model)
    assert state["plan"]["tenant_id"] == "TENANT-X"
    assert calls == []


def test_citation_check_does_not_accept_uncited_or_unknown_ids():
    evidence = [SimpleNamespace(event_id=7)]
    assert verify_citations("An unsupported statement", evidence) == (False, [])
    assert verify_citations("See event 8", evidence) == (False, [8])
    # This checks only identity, not whether the statement is supported.
    assert verify_citations("See event 7", evidence) == (True, [])


def test_isolated_event_has_no_verified_ordering(auth_engine):
    engine, _ = auth_engine
    res = engine.investigate("What failed for TENANT-Z?", use_llm=False)
    assert res.chain.trigger is not None
    assert not res.chain.symptoms
    assert res.chain.chronology_verified is False


def test_ambiguous_dates_do_not_search_full_history():
    class Connection:
        def execute(self, *args):
            return self
        def fetchall(self):
            from datetime import date
            return [(date(2026, 1, 1),), (date(2026, 1, 2),)]
    tools = SimpleNamespace(store=SimpleNamespace(con=Connection()))
    lo, hi, _, error = _resolve_time_window("TENANT-X at 12:00", "12:00", tools, "TENANT-X")
    assert lo is None and hi is None
    assert "no full-timeline fallback" in error


def test_multiple_times_are_not_silently_reinterpreted():
    tools = SimpleNamespace()
    _, _, _, error = _resolve_time_window("between 12:00 and 13:00", "12:00", tools, None)
    assert "no investigation was run" in error


def test_scope_error_skips_cross_tenant_analysis(monkeypatch, prod_engine):
    import rca.agent.graph as graph
    monkeypatch.setattr(graph, "_annotate_cross_tenant_noise",
                        lambda *args: (_ for _ in ()).throw(AssertionError("unexpected analysis")))
    engine, _ = prod_engine
    res = engine.investigate("TENANT-X between 12:00 and 13:00", use_llm=False)
    assert not res.evidence
    assert "no investigation was run" in res.answer


def test_unknown_severity_abstains_instead_of_claiming_no_failures(tmp_path):
    from rca.pipeline import build_engine
    source=tmp_path/'raw.log'
    source.write_text('{"ts":"2026-05-26T12:00:00Z","tenant":"HOST-A","level":"RAW","message":"unknown format"}\n')
    engine,_=build_engine([str(source)])
    result=engine.investigate('What failures are observed?',use_llm=False)
    assert 'No root-cause conclusion can be drawn' in result.answer
    engine.tools.store.con.close()
