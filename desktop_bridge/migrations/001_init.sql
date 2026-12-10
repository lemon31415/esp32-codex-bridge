
-- 研究数据体系初始结构
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at_ms INTEGER NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS system_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ms INTEGER NOT NULL,
    level TEXT NOT NULL,
    category TEXT NOT NULL,
    component TEXT,
    event_code TEXT,
    message TEXT,
    detail_json TEXT,
    thread_id TEXT,
    task_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_system_events_ts ON system_events(ts_ms);
CREATE INDEX IF NOT EXISTS idx_system_events_cat ON system_events(category, ts_ms);
CREATE INDEX IF NOT EXISTS idx_system_events_task ON system_events(task_id);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    turn_id TEXT,
    role TEXT NOT NULL,
    source TEXT,
    origin_item_id TEXT,
    client_id TEXT,
    content_text TEXT,
    content_json TEXT,
    created_at_ms INTEGER NOT NULL,
    received_at_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(thread_id, created_at_ms);
CREATE INDEX IF NOT EXISTS idx_messages_turn ON messages(turn_id);
CREATE INDEX IF NOT EXISTS idx_messages_source ON messages(source);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    thread_id TEXT,
    turn_id TEXT,
    title TEXT,
    intent TEXT,
    status TEXT NOT NULL,
    trigger_source TEXT,
    approval_required INTEGER DEFAULT 0,
    root_message_id TEXT,
    created_at_ms INTEGER,
    started_at_ms INTEGER,
    finished_at_ms INTEGER,
    duration_ms INTEGER,
    result_summary TEXT,
    error_code TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_thread ON tasks(thread_id, created_at_ms);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_turn ON tasks(turn_id);

CREATE TABLE IF NOT EXISTS task_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    ts_ms INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    item_id TEXT,
    tool_name TEXT,
    ok INTEGER,
    payload_json TEXT,
    FOREIGN KEY(task_id) REFERENCES tasks(id)
);
CREATE INDEX IF NOT EXISTS idx_task_events ON task_events(task_id, ts_ms);

CREATE TABLE IF NOT EXISTS performance_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metric TEXT NOT NULL,
    value_ms REAL,
    task_id TEXT,
    message_id TEXT,
    experiment_run_id TEXT,
    measured_on TEXT,
    clock_method TEXT,
    offset_ms REAL,
    confidence TEXT,
    sample_ok INTEGER DEFAULT 1,
    excluded_reason TEXT,
    ts_ms INTEGER NOT NULL,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_metrics ON performance_metrics(metric, ts_ms);
CREATE INDEX IF NOT EXISTS idx_metrics_task ON performance_metrics(task_id);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hypothesis TEXT,
    design_json TEXT,
    condition_json TEXT,
    code_version TEXT,
    bridge_version TEXT,
    firmware_version TEXT,
    model_config_hash TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    planned_runs INTEGER,
    operator TEXT,
    created_at_ms INTEGER,
    started_at_ms INTEGER,
    finished_at_ms INTEGER,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS experiment_runs (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL,
    run_index INTEGER,
    task_id TEXT,
    thread_id TEXT,
    planned_params_json TEXT,
    actual_params_json TEXT,
    started_at_ms INTEGER,
    finished_at_ms INTEGER,
    outcome TEXT,
    exclude_reason TEXT,
    raw_path TEXT,
    created_at_ms INTEGER,
    FOREIGN KEY(experiment_id) REFERENCES experiments(id)
);
CREATE INDEX IF NOT EXISTS idx_runs_exp ON experiment_runs(experiment_id, run_index);

CREATE TABLE IF NOT EXISTS experiment_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    n INTEGER,
    mean REAL,
    median REAL,
    p95 REAL,
    min REAL,
    max REAL,
    stdev REAL,
    included_failed INTEGER DEFAULT 0,
    computed_at_ms INTEGER,
    method_note TEXT
);
CREATE INDEX IF NOT EXISTS idx_results_exp ON experiment_results(experiment_id, metric);

CREATE TABLE IF NOT EXISTS function_tests (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    requirement TEXT,
    status TEXT NOT NULL DEFAULT 'not_started',
    test_standard TEXT,
    test_count INTEGER DEFAULT 0,
    pass_count INTEGER DEFAULT 0,
    fail_count INTEGER DEFAULT 0,
    last_tested_at_ms INTEGER,
    evidence_path TEXT,
    related_task_id TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS development_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_ms INTEGER NOT NULL,
    record_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    actor TEXT NOT NULL,
    actor_name TEXT,
    related_files TEXT,
    version TEXT,
    evidence_path TEXT,
    outcome TEXT
);
CREATE INDEX IF NOT EXISTS idx_dev_records ON development_records(ts_ms);

CREATE TABLE IF NOT EXISTS device_clocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    measured_at_ms INTEGER NOT NULL,
    offset_ms REAL,
    rtt_ms REAL,
    method TEXT,
    confidence TEXT
);
CREATE INDEX IF NOT EXISTS idx_device_clocks ON device_clocks(device_id, measured_at_ms);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
