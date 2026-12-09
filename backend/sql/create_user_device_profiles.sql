-- ==========================================================
-- 凤凰平台账号终端设备特征表 (User Device Profiles)
-- 模式: logs
-- 表名: user_device_profiles
-- 说明: 自北京时间 2026-12-09 00:00:00 起，按 (username, device_hash) 统计各账号登录的不同终端设备；
--       device_hash 由 5 项特征计算生成（不含屏幕分辨率）：
--       os_name + browser_info + gpu_renderer + cpu_cores + device_memory
-- ==========================================================

CREATE SCHEMA IF NOT EXISTS logs;

CREATE TABLE IF NOT EXISTS logs.user_device_profiles (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(64) NOT NULL,
    user_group VARCHAR(64),
    unit VARCHAR(128),
    device_hash VARCHAR(64) NOT NULL,
    os_name VARCHAR(128) NOT NULL DEFAULT '',
    browser_info VARCHAR(128) NOT NULL DEFAULT '',
    gpu_renderer TEXT NOT NULL DEFAULT '',
    cpu_cores INTEGER,
    device_memory DOUBLE PRECISION,
    screen_resolution VARCHAR(64),
    observed_resolutions JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_ip VARCHAR(64),
    observed_ips JSONB NOT NULL DEFAULT '[]'::jsonb,
    first_seen_ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    first_seen_east8 VARCHAR(64),
    last_seen_ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_east8 VARCHAR(64),
    event_count BIGINT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_device_profiles_user_hash UNIQUE (username, device_hash)
);

CREATE INDEX IF NOT EXISTS idx_user_dev_username ON logs.user_device_profiles (username);
CREATE INDEX IF NOT EXISTS idx_user_dev_hash ON logs.user_device_profiles (device_hash);
CREATE INDEX IF NOT EXISTS idx_user_dev_first_seen ON logs.user_device_profiles (first_seen_ts);
CREATE INDEX IF NOT EXISTS idx_user_dev_last_seen ON logs.user_device_profiles (last_seen_ts DESC);
CREATE INDEX IF NOT EXISTS idx_user_dev_ips_gin ON logs.user_device_profiles USING gin (observed_ips);

COMMENT ON TABLE logs.user_device_profiles IS '账号终端设备特征表（自 2026-12-09 起按 5 项特征去重统计账号登录设备）';
COMMENT ON COLUMN logs.user_device_profiles.device_hash IS '由操作系统+浏览器+显卡+CPU核数+内存计算的 MD5 设备特征指纹（不含分辨率）';
COMMENT ON COLUMN logs.user_device_profiles.observed_resolutions IS '该设备历史上出现过的物理屏幕分辨率列表';
COMMENT ON COLUMN logs.user_device_profiles.observed_ips IS '该账号在该设备上出现过的客户端 IP 列表（用于同设备多账号核查）';
