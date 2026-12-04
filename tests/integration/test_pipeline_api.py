import json
import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from filelock import FileLock
from fastapi.testclient import TestClient
import pytest
import database
from api.main import create_app
from config import Settings
from pipeline.runner import run
from pipeline.contracts import Prediction
from nlp.sentiment_engine import DemoClassifier


def settings(tmp_path):return Settings(db_path=tmp_path/'demo.db',output_dir=tmp_path/'reports')


def test_end_to_end_repeat_and_api(tmp_path):
    cfg=settings(tmp_path);first=run(cfg);second=run(cfg)
    assert first.current==second.current
    assert first.current.eligible==12 and first.current.scored==12
    assert first.current.counts=={'NEGATIVE':4,'NEUTRAL':4,'POSITIVE':4}
    assert first.current.health_index==50
    with database.connect(cfg.db_path,readonly=True) as db:
        assert db.execute('select count(*) from mentions_v2').fetchone()[0]==12
        assert db.execute('select count(*) from predictions_v2').fetchone()[0]==12
        m=json.loads(db.execute('select metadata from runs where id=?',(second.run_id,)).fetchone()[0])
        assert m['counts']['duplicate']==12 and m['counts']['inference_eligible']==0
    with TestClient(create_app(cfg)) as client:
        assert client.get('/health/live').status_code==200
        assert client.get('/health/ready').status_code==200
        assert client.get('/v1/summary').json()==second.model_dump(mode='json')
        assert client.post('/run').status_code==404
        assert client.get('/v1/summary?brand=../etc').status_code==422
        assert client.get('/v1/summary?brand=Other').status_code==404
        assert client.get('/alerts?limit=1000').status_code==422
        response=client.get('/report');assert '12' in response.text
        assert 'default-src' in response.headers['content-security-policy']
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert all(s==200 for s in pool.map(lambda _:client.get('/v1/summary').status_code,range(12)))


@pytest.mark.parametrize('stage',['store','model','report'])
def test_failure_preserves_snapshot(tmp_path,stage):
    cfg=settings(tmp_path);first=run(cfg)
    with pytest.raises(RuntimeError):run(cfg,fail_stage=stage)
    with database.connect(cfg.db_path,readonly=True) as db:
        assert json.loads(db.execute('select summary from snapshots').fetchone()[0])['run_id']==first.run_id
        assert db.execute("select count(*) from runs where status='failed'").fetchone()[0]==1
    with TestClient(create_app(cfg)) as client:
        assert client.get('/status').json()['last_run_status']=='failed'


def test_lock_and_absent_stale(tmp_path):
    cfg=settings(tmp_path)
    with TestClient(create_app(cfg)) as client:
        assert client.get('/health/live').status_code==200
        assert client.get('/health/ready').status_code==503
        assert not cfg.db_path.exists()
    with FileLock(str(cfg.db_path)+'.writer.lock'):
        with pytest.raises(RuntimeError,match='writer_busy'):run(cfg)
    run(cfg)
    stale=cfg.model_copy(update={'freshness_hours':1})
    with TestClient(create_app(stale)) as client:
        assert client.get('/health/ready').status_code==503
        assert client.get('/status').json()['state']=='stale'


def test_model_version_and_changed_text(tmp_path,mention):
    cfg=settings(tmp_path);run(cfg)
    class New(DemoClassifier):version='new-demo-v2'
    run(cfg,classifier=New())
    with database.connect(cfg.db_path,readonly=True) as db:
        assert db.execute('select count(*) from predictions_v2').fetchone()[0]==24
    with database.transaction(cfg.db_path) as db:
        database.store_mention(db,mention)
        database.store_mention(db,mention.model_copy(update={'text':'The service is bad!'}))
        assert db.execute('select count(*) from predictions_v2 where mention_id=?',(mention.id,)).fetchone()[0]==0


def test_migration_disposable(tmp_path):
    src=Path(__file__).resolve().parents[2]/'data/brand_mentions.db'
    disposable=tmp_path/'legacy.db';shutil.copyfile(src,disposable)
    result=database.migrate(disposable)
    assert result['accepted']>0 and result['orphaned_legacy_predictions']>=0
    assert Path(str(disposable)+'.pre-v2.bak').exists()
    with database.connect(disposable,readonly=True) as db:
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert db.execute('pragma foreign_key_check').fetchall()==[]
        assert db.execute('select count(*) from raw_mentions').fetchone()[0]==12231
        assert db.execute('select count(*) from snapshots').fetchone()[0]==0
        assert db.execute('select count(*) from predictions_v2').fetchone()[0]==0
