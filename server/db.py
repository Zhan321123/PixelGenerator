"""SQLite 索引库:连接与 schema 迁移。开发期允许直改 schema,迁移号递增即可。"""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# v1:图片域 + 前瞻建表(训练集/分词器/模型/断点/指标/生成记录,功能后续实现)
SCHEMA_V1 = """
CREATE TABLE images (
  ref        TEXT PRIMARY KEY,        -- cas:<sha256> | preset:<row>
  source     TEXT NOT NULL CHECK (source IN ('cas', 'preset')),
  path       TEXT,                    -- cas: 相对 IMAGES_DIR 的路径;preset: NULL
  width      INTEGER NOT NULL,
  height     INTEGER NOT NULL,
  mode       TEXT NOT NULL DEFAULT '',-- 原始颜色模式 P/RGBA/...
  created_at TEXT NOT NULL
);

CREATE TABLE image_sets (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  name       TEXT NOT NULL,
  kind       TEXT NOT NULL DEFAULT 'normal' CHECK (kind IN ('all', 'normal', 'preset')),
  created_at TEXT NOT NULL
);

CREATE TABLE image_set_items (
  set_id    INTEGER NOT NULL REFERENCES image_sets(id) ON DELETE CASCADE,
  image_ref TEXT NOT NULL REFERENCES images(ref) ON DELETE CASCADE,
  name      TEXT NOT NULL DEFAULT '',   -- 集内名,可重名/空名,按集独立改名
  added_at  TEXT NOT NULL,
  PRIMARY KEY (set_id, image_ref)
);

CREATE TABLE training_sets (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  name         TEXT NOT NULL,
  locked       INTEGER NOT NULL DEFAULT 0,  -- 训练过 tokenizer/模型后锁定
  tokenizer_id INTEGER REFERENCES tokenizers(id),
  created_at   TEXT NOT NULL
);

CREATE TABLE training_set_items (
  training_set_id INTEGER NOT NULL REFERENCES training_sets(id) ON DELETE CASCADE,
  image_ref       TEXT NOT NULL REFERENCES images(ref),
  name            TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (training_set_id, image_ref)
);

CREATE TABLE tokenizers (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  training_set_id INTEGER NOT NULL REFERENCES training_sets(id),
  path            TEXT NOT NULL,
  vocab_size      INTEGER NOT NULL,
  max_seq_len     INTEGER NOT NULL,
  min_frequency   INTEGER NOT NULL,
  stats_json      TEXT NOT NULL DEFAULT '{}',  -- 截断率/词频分布
  created_at      TEXT NOT NULL
);

CREATE TABLE models (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  training_set_id INTEGER NOT NULL REFERENCES training_sets(id),
  name            TEXT NOT NULL,
  fixed_json      TEXT NOT NULL,               -- 固定参数(开训锁定)
  status          TEXT NOT NULL DEFAULT 'configuring',
  parent_model_id INTEGER REFERENCES models(id),  -- 派生来源
  created_at      TEXT NOT NULL
);

CREATE TABLE checkpoints (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  model_id     INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE,
  step         INTEGER NOT NULL,
  path         TEXT NOT NULL,
  metrics_json TEXT NOT NULL DEFAULT '{}',
  created_at   TEXT NOT NULL
);

CREATE TABLE train_metrics (
  model_id INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE,
  step     INTEGER NOT NULL,
  loss     REAL,
  lr       REAL,
  ts       TEXT NOT NULL,
  PRIMARY KEY (model_id, step)
);

CREATE TABLE generations (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  checkpoint_id INTEGER NOT NULL REFERENCES checkpoints(id),
  prompt        TEXT NOT NULL,
  params_json   TEXT NOT NULL DEFAULT '{}',
  path          TEXT NOT NULL,
  created_at    TEXT NOT NULL
);
"""

# v2:models 记录最近一次训练的临时参数(派生时据此给 lr/10 默认值)
SCHEMA_V2 = """
ALTER TABLE models ADD COLUMN temp_json TEXT;
"""

# v3:generations 记录批次(一次生成任务 = 一批,批目录 outputs/gen_*)
SCHEMA_V3 = """
ALTER TABLE generations ADD COLUMN batch TEXT NOT NULL DEFAULT '';
"""

# v4:images 记录 cleaned 标记(通过全规则自动清洗,之后跳过不再检测)
SCHEMA_V4 = """
ALTER TABLE images ADD COLUMN cleaned INTEGER NOT NULL DEFAULT 0;
"""

# v5:training_sets 记录来源图片集名称(JSON 数组,创建/合并时快照,不索引不联动)
SCHEMA_V5 = """
ALTER TABLE training_sets ADD COLUMN source_sets TEXT NOT NULL DEFAULT '[]';
"""

# v6:分页排序覆盖索引,百万级集 list_items 不再全排序(子查询索引扫描,LIMIT 提前截断)
SCHEMA_V6 = """
CREATE INDEX idx_isi_set_added ON image_set_items(set_id, added_at, image_ref, name);
CREATE INDEX idx_tsi_set_ref ON training_set_items(training_set_id, image_ref, name);
"""

# v7:全局设置 KV(训练探针词/出图默认词等,值为 JSON)
SCHEMA_V7 = """
CREATE TABLE settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""

# v8:按图查引用(留存集单删与 referenced 标记、GC 反查)
SCHEMA_V8 = """
CREATE INDEX idx_isi_ref ON image_set_items(image_ref);
CREATE INDEX idx_tsi_ref ON training_set_items(image_ref);
"""

MIGRATIONS = [SCHEMA_V1, SCHEMA_V2, SCHEMA_V3, SCHEMA_V4, SCHEMA_V5, SCHEMA_V6,
              SCHEMA_V7, SCHEMA_V8]


def like_escape(s: str) -> str:
    """LIKE 通配符转义(配合 ESCAPE '\\'),用于名称模糊搜索。"""
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """每次调用开新连接:线程安全(任务线程与请求线程各自持连接)。"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def migrate(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            conn.executescript(sql)
            conn.execute(f"PRAGMA user_version={i}")
