-- 回滚 meeting schema 及其全部表与数据（仅在确认不再需要会议助手数据时执行）
DROP TABLE IF EXISTS meeting.seating_profiles;
DROP TABLE IF EXISTS meeting.speech_entries;
DROP TABLE IF EXISTS meeting.speech_sessions;
DROP SCHEMA IF EXISTS meeting;
