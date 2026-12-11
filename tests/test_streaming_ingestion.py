"""Streaming load boundaries and corpus-wide citation identity."""
from rca.pipeline import build_engine
from rca.store.duckdb_store import DuckDBStore


def _write(path, messages):
    path.write_text(''.join(f'2026-05-26T12:00:00.000Z [TENANT-X] ERROR [test.Service] {m}\n' for m in messages))
    return str(path)


def test_ingestion_flushes_bounded_batches_and_keeps_all_records(tmp_path, monkeypatch):
    path = _write(tmp_path / 'batch.log', ['connection failed'] * 7)
    sizes = []
    original = DuckDBStore.load_events
    def record_batch(self, events):
        sizes.append(len(events))
        return original(self, events)
    monkeypatch.setattr(DuckDBStore, 'load_events', record_batch)
    engine, stats = build_engine([path], batch_size=3)
    assert sizes == [3, 3, 1]
    assert stats.events == 7
    assert engine.tools.store.con.execute('SELECT count(*) FROM events').fetchone()[0] == 7


def test_multifile_event_and_template_identity_are_corpus_wide(tmp_path):
    first = _write(tmp_path / 'first.log', ['database connection unavailable'])
    second = _write(tmp_path / 'second.log', ['filesystem out of space'])
    engine, stats = build_engine([first, second], batch_size=1)
    rows = engine.tools.store.con.execute('SELECT event_id, raw_line_no, template_id, source_file FROM events ORDER BY event_id').fetchall()
    assert [row[0] for row in rows] == [1, 2]
    assert [row[1] for row in rows] == [1, 1]
    assert rows[0][2] != rows[1][2]
    assert stats.distinct_templates == 2
    assert engine.tools.store.get_events([2])[0].source_file == 'second.log'


def test_batch_size_is_validated_before_loading(tmp_path):
    import pytest
    path = _write(tmp_path / 'batch.log', ['connection failed'])
    with pytest.raises(ValueError, match='batch_size'):
        build_engine([path], batch_size=0)


def test_existing_database_append_does_not_reuse_citation_ids(tmp_path):
    path = _write(tmp_path / 'batch.log', ['connection failed'])
    db_path = str(tmp_path / 'corpus.duckdb')
    first, _ = build_engine([path], db_path=db_path, batch_size=1)
    second, _ = build_engine([path], db_path=db_path, batch_size=1)
    assert second.tools.store.con.execute('SELECT event_id FROM events ORDER BY event_id').fetchall() == [(1,), (2,)]
    first.tools.store.con.close()
    second.tools.store.con.close()


def test_unknown_lines_are_preserved_as_separate_raw_events(tmp_path):
    from rca.ingest.normalize import ingest_file
    path = tmp_path / 'unknown.log'
    path.write_text('unrecognized first record\nunrecognized second record\n')
    events = ingest_file(str(path))
    assert len(events) == 2
    assert [event.raw_line_no for event in events] == [1, 2]
    assert all(event.level.value == 'RAW' for event in events)


def test_hdfs_record_format_is_parsed_and_not_coalesced(tmp_path):
    from rca.ingest.normalize import ingest_file
    path = tmp_path / 'hdfs.log'
    path.write_text('081109 203615 148 INFO dfs.DataNode$PacketResponder: packet terminating\n'
                    '081109 203807 222 ERROR dfs.DataNode: block failed\n')
    events = ingest_file(str(path))
    assert len(events) == 2
    assert events[0].ts == '2008-11-09T20:36:15'
    assert events[0].tenant_id == 'DEFAULT'
    assert events[1].level.value == 'ERROR'
    assert events[1].component == 'dfs.DataNode'


def test_ingestion_counts_refresh_after_load(tmp_path):
    from rca.ingest.normalize import ingest_file
    store = DuckDBStore()
    assert store.ingestion_counts() == (0, 0)
    path = _write(tmp_path / 'count.log', ['connection failed'])
    store.load_events(ingest_file(path))
    assert store.ingestion_counts() == (1, 0)
    raw_path = tmp_path / 'raw.log'
    raw_path.write_text('unrecognized log\n')
    store.load_events(ingest_file(str(raw_path)))
    assert store.ingestion_counts() == (2, 1)
