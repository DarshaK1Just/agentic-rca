import time
from pathlib import Path

import pytest

from rca.ingestion_jobs import IngestionJobs, open_corpus, private_workspace


def wait_job(manager, job):
    for _ in range(500):
        status = manager.status(job)
        if status['state'] in ('ready', 'failed'):
            return status
        time.sleep(.01)
    raise AssertionError('job did not finish')


def source(tmp_path):
    path=tmp_path/'source.log'
    path.write_text('2026-05-26T12:00:00Z [TENANT-A] ERROR [svc] timeout\n')
    return str(path)


def test_background_artifact_reopens_and_deduplicates(tmp_path):
    path=source(tmp_path); workspace=private_workspace(tmp_path/'workspaces')
    manager=IngestionJobs(workers=1)
    job=manager.submit([path], workspace)
    assert manager.submit([path], workspace)==job
    assert wait_job(manager,job)['state']=='ready'
    manager.close()
    # New manager uses persistent result and does not append/reingest the same input.
    restarted=IngestionJobs(workers=1)
    assert restarted.submit([path],workspace)==job
    engine,stats=open_corpus(job)
    assert stats.events==1
    assert engine.tools.store.con.execute('SELECT count(*) FROM events').fetchone()[0]==1
    assert engine.tools.store.con.execute('SELECT source_file FROM events').fetchone()[0]=='source.log'
    with pytest.raises(Exception):
        engine.tools.store.con.execute('DELETE FROM events')
    engine.tools.store.con.close();restarted.close()


def test_failed_build_is_not_published_and_can_retry(tmp_path,monkeypatch):
    import rca.ingestion_jobs as jobs
    path=source(tmp_path);workspace=private_workspace(tmp_path/'workspaces')
    manager=IngestionJobs(workers=1)
    original=jobs.build_engine
    def fail(*args,**kwargs):
        raise RuntimeError('sensitive exception text')
    monkeypatch.setattr(jobs,'build_engine',fail)
    job=manager.submit([path],workspace)
    status=wait_job(manager,job)
    assert status['state']=='failed'
    assert 'sensitive' not in status['error']
    assert not Path(job).exists()
    monkeypatch.setattr(jobs,'build_engine',original)
    assert manager.submit([path],workspace)==job
    assert wait_job(manager,job)['state']=='ready'
    manager.close()


def test_private_workspaces_do_not_share_artifacts(tmp_path):
    path=source(tmp_path);first=private_workspace(tmp_path/'root');second=private_workspace(tmp_path/'root')
    manager=IngestionJobs(workers=1)
    a=manager.submit([path],first);b=manager.submit([path],second)
    assert a!=b
    assert wait_job(manager,a)['state']=='ready'
    assert wait_job(manager,b)['state']=='ready'
    assert first.stat().st_mode & 0o077 == 0
    manager.close()


def test_queue_admission_is_bounded(tmp_path,monkeypatch):
    from threading import Event
    import rca.ingestion_jobs as jobs
    path=source(tmp_path);gate=Event();entered=Event()
    original=jobs.build_engine
    def blocked(*args,**kwargs):
        entered.set()
        assert gate.wait(5)
        return original(*args,**kwargs)
    monkeypatch.setattr(jobs,'build_engine',blocked)
    manager=IngestionJobs(workers=1,max_pending=1)
    a=manager.submit([path],private_workspace(tmp_path/'root'))
    assert entered.wait(5)
    try:
        with pytest.raises(ValueError,match='capacity'):
            manager.submit([path],private_workspace(tmp_path/'root'))
    finally:
        gate.set()
        manager.close()
    assert manager.status(a)['state']=='ready'
