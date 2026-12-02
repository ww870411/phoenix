-- 扩展辽宁电力现货15分钟表：增加 source_type 字段区分盘中准实时数据与发改委历史权威数据。
-- 适用数据库：PostgreSQL；目标表 public.spot_electricity_15min_data 须已存在。
-- 可重复执行；已有记录默认全部初始化为 'history'。

BEGIN;

ALTER TABLE public.spot_electricity_15min_data
    ADD COLUMN IF NOT EXISTS source_type VARCHAR(20) NOT NULL DEFAULT 'history';

COMMENT ON COLUMN public.spot_electricity_15min_data.source_type IS
    '电价数据来源类型: real(第三方准实时接口ElecIQ当日盘中数据), history(发改委官方权威复盘数据)';

CREATE INDEX IF NOT EXISTS idx_spot_elec_source_type
    ON public.spot_electricity_15min_data (trade_date, source_type);

COMMIT;
