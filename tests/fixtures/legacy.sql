CREATE TABLE raw_mentions(id TEXT PRIMARY KEY,brand TEXT,source TEXT,source_detail TEXT,timestamp TEXT,text TEXT,normalized_text TEXT,url TEXT,score INTEGER,mention_type TEXT,created_at TEXT);
CREATE TABLE scored_mentions(id TEXT PRIMARY KEY,mention_id TEXT);
INSERT INTO raw_mentions VALUES('mock_review','Netflix','app_review','google_play','2026-12-01T00:00:00Z','Authored good review fixture','Authored good review fixture','',5,'review','2026-12-02T00:00:00Z');
INSERT INTO raw_mentions VALUES('mock_post','Netflix','reddit','example','2026-12-01T00:00:00Z','Authored post fixture text','Authored post fixture text','',900,'post','2026-12-02T00:00:00Z');
INSERT INTO raw_mentions VALUES('mock_invalid','Netflix','news','example','invalid','Authored invalid timestamp fixture','Authored invalid timestamp fixture','',0,'article','2026-12-02T00:00:00Z');
INSERT INTO scored_mentions VALUES('old-valid','mock_review');
INSERT INTO scored_mentions VALUES('old-orphan','absent');
