-- 会议助手模块独立 Schema: meeting
-- 用途：承载讲话记录（会议主表 + 语录条目表，含金句速查与标签数组 GIN 索引）
-- 特性：幂等可重复执行

CREATE SCHEMA IF NOT EXISTS meeting;

CREATE TABLE IF NOT EXISTS meeting.speech_sessions (
    id            BIGSERIAL PRIMARY KEY,
    meeting_date  DATE NOT NULL,
    meeting_title TEXT NOT NULL,
    meeting_type  TEXT NOT NULL DEFAULT '',
    target_unit   TEXT NOT NULL DEFAULT '',
    raw_markdown  TEXT NOT NULL DEFAULT '',
    notes         TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_meeting_speech_sessions_date_title UNIQUE (meeting_date, meeting_title)
);

CREATE TABLE IF NOT EXISTS meeting.speech_entries (
    id            BIGSERIAL PRIMARY KEY,
    session_id    BIGINT NOT NULL REFERENCES meeting.speech_sessions(id) ON DELETE CASCADE,
    seq           INTEGER NOT NULL DEFAULT 1,
    speaker       TEXT NOT NULL DEFAULT '王总',
    section_title TEXT NOT NULL DEFAULT '',
    quote         TEXT NOT NULL,
    is_golden     BOOLEAN NOT NULL DEFAULT FALSE,
    golden_line   TEXT NOT NULL DEFAULT '',
    topics        TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    units         TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    note          TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_meeting_speech_entries_session_seq UNIQUE (session_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_meeting_speech_sessions_date
    ON meeting.speech_sessions (meeting_date DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_meeting_speech_entries_session_seq
    ON meeting.speech_entries (session_id, seq ASC);

CREATE INDEX IF NOT EXISTS idx_meeting_speech_entries_speaker
    ON meeting.speech_entries (speaker);

CREATE INDEX IF NOT EXISTS idx_meeting_speech_entries_topics_gin
    ON meeting.speech_entries USING GIN (topics);

CREATE INDEX IF NOT EXISTS idx_meeting_speech_entries_units_gin
    ON meeting.speech_entries USING GIN (units);

-- 金句速览部分索引：加速 only_golden=true 查询
CREATE INDEX IF NOT EXISTS idx_meeting_speech_entries_golden
    ON meeting.speech_entries (session_id, seq ASC)
    WHERE is_golden = TRUE;

-- 会议排座助手布局存档表（替代原 seating_profiles.json，记录最后保存账号名 saved_by）
CREATE TABLE IF NOT EXISTS meeting.seating_profiles (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    layout     JSONB NOT NULL,
    is_active  BOOLEAN NOT NULL DEFAULT FALSE,
    saved_by   TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 全局同一时刻最多允许一个激活存档
CREATE UNIQUE INDEX IF NOT EXISTS uq_meeting_seating_profiles_active
    ON meeting.seating_profiles ((TRUE))
    WHERE is_active = TRUE;
