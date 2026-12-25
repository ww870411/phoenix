"""调度操作语义分段、限定主语承接及跨日时间归属；原文始终保留。"""

import copy
import re
from datetime import date, timedelta

DEVICE = r'#?\d+\s*(?:蒸汽炉|燃气炉|汽炉|水炉|锅炉|汽机|机组|炉|机)'
ACTION = r'恢复运行|打闸停机|停止点炉|停油枪接带负荷|接带负荷|并热网|点火|点炉|启动|冲转|投运|并汽|并网|并列|停运|停炉|停机|灭火|解列|解汽|熄火|跳闸'
EXPLICIT = re.compile(
    rf'(?P<device>{DEVICE})\s*(?:按计划\s*)?(?:因[^，,。；;]{{1,20}}[，,、]\s*)?(?:与系统|与电网|已|开始)?\s*(?P<action>{ACTION})'
)
SHORT_BOILER_EXPLICIT = re.compile(r'(?P<device>#\d+)\s*(?P<action>点火|点炉|并汽)')
ACTION_RE = re.compile(ACTION)
DATE_PREFIX = r'(?:(?:\d{1,2}月)?\d{1,2}日|次日|翌日|当日)'
TIME_RE = re.compile(rf'(?<!\d)(?P<time>(?:{DATE_PREFIX}\s*)?\d{{1,2}}[:：]\d{{2}})(?!\d)')
# “按计划”表达既定非事故停运（已发生），不同于“计划/预计/拟/待”等未执行事项。
NON_FACT = re.compile(r'(?<!按)计划|拟|预计|待|未|禁止|取消|若|如需|失败|试验|准备|不成功')
CONTINUATION = re.compile(r'^(?:随后|然后|后|已|开始|按计划|因[^，,。；;]{1,20}[，,、]?|与系统|与电网|粉仓烧空|煤仓烧空|因故|故障|保护动作|\s)*$')
TAIL = re.compile(r'^(?:成功|完成|正常|后|消缺|检修|备用|保养|[（(][^）)]{1,40}[）)]|处理[^，,。；;]{1,20}缺陷|\s)*$')
TICKET_DATE = r'(?:\d{1,2}月\d{1,2}日|\d{1,2}/\d{1,2})'
TICKET_RANGE = re.compile(
    rf'工期\s*[:：]?\s*(?P<period>(?P<day>{TICKET_DATE})[.\s]*(?P<start>\d{{1,2}}:\d{{2}})'
    rf'\s*(?:[~～至到]|--?)\s*(?:{TICKET_DATE}[.\s]*)?\d{{1,2}}:\d{{2}})'
)
ROUTINE_NORMAL_SUMMARY = re.compile(
    r'^(?:(?:各)?(?:热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)'
    r'(?:[、，,及和与\s]*(?:热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*)'
    r'\s*(?:运行正常|正常运行|无异常)[。.]?$'
)


def is_routine_normal_summary(text):
    """判定是否为不归属具体单位的全网例行运行正常汇总描述。"""
    return bool(ROUTINE_NORMAL_SUMMARY.fullmatch(str(text or '').strip()))


def ticket_continuation(previous, clock, body):
    """只拼接同一单位、相邻且有明确断行证据的工作票，不跨入另一张票。"""
    if not re.search(r'工作票|工期|签发', previous) or re.match(r'签发|发工作票', body):
        return None
    if TICKET_RANGE.search(previous):
        return None
    if body.startswith('工期'):
        if clock and clock not in body:
            return None
        return previous + ' ' + body
    if '工期' in previous and re.search(r'(?:工期\s*[:：]?|[至到~～-])\s*\d{1,2}/\d{1,2}$', previous):
        tail = clock + body if clock and not body.startswith(clock) else body
        if re.match(r'\d{1,2}:\d{2}\s*[至到~～-]', tail) or TICKET_RANGE.search(previous + ' ' + tail):
            return previous + ' ' + tail
    if clock:
        return None
    if ('工期' in previous and (re.search(r'[~～至到-]$|工期[:：]?$', previous)
                              or re.match(r'^(?:至|到|~|～|-)?\s*\d{1,2}/\d{1,2}|^[至到~～-]\s*\d', body))):
        return previous + body
    if any(previous.count(left) > previous.count(right) and right in body
           for left, right in [('（', '）'), ('(', ')'), ('“', '”'), ('《', '》')]):
        return previous + body
    return None


def ticket_events(event):
    """先保护完整工期，再识别其后有独立时刻的实际操作；计划起点单独标记。"""
    text = event['raw_description']
    period = TICKET_RANGE.search(text)
    if not period or '工作票' not in text:
        return [event]
    ticket = dict(event, is_ticket=True, time_range=period['period'])
    if not ticket.get('time'):
        day = period['day']
        if '/' in day:
            d, m = map(int, day.split('/'))
            day = f'{m}月{d}日'
        ticket.update(time=day + period['start'], time_basis='工期开始')
    tail = text[period.end():].lstrip(' 。；;，,')
    if not TIME_RE.match(tail):
        return [ticket]
    parts = split_timed_clauses('', tail)
    if not all(clock and event_time_fields(clock) and not NON_FACT.search(body)
               and re.search(r'关闭|开启|恢复|上水|结束|完成|投运|停运', body)
               and not re.search(r'工作票|工期', body) for clock, body in parts):
        return [ticket]
    ticket['raw_description'] = text[:period.end()] + '。'
    result = [ticket]
    title = re.search(r'[“《"]([^”》"]+)[”》"]', text[:period.start()])
    for clock, body in parts:
        # 承接的是工作票对象，不把工期再交给普通时刻分段器。
        item = dict(event, time=clock, raw_description=body, time_range='', is_ticket=False,
                    exclude_main_inference=True, operation_split_version=2,
                    action='关闭倒闸' if body.startswith('关闭') else '开启倒闸' if body.startswith('开启')
                    else '恢复' if re.search(r'恢复|结束|完成上水', body) else '运行操作')
        if title and re.match(r'^(?:已)?(?:恢复|抢修工作结束|工作结束|完成上水)', body):
            item.update(raw_description=f'{title[1]}：{body}', operation_fragment=body,
                        subject_inferred=True, subject_inference_basis='同一工作票工期后的明确操作')
        result.append(item)
    return result


def complete_operation_subject(item):
    """仅从同一原始描述的明确主体补全显示，不据此改变主设备状态。"""
    source = item.get('source_description') or ''
    body = (item.get('raw_description') or '').strip('。 ')
    if not body or item.get('subject_inferred') or not TIME_RE.search(source):
        return
    head = TIME_RE.split(source, maxsplit=1)[0].strip(' ，,。；;')
    rules = (
        (rf'({DEVICE}|#\d+)点火', r'(?:停油枪)?(?:接带负荷|并入?热网(?:运行)?|并汽)'),
        (r'(#\d+(?:汽炉|蒸汽炉|炉)[甲乙丙丁]?[吸引]风机)跳闸(?:[（(].*?[）)])?', r'处理好恢复运行|工频启动恢复|切换至变频运行'),
        (r'(#\d+高减)退出运行', r'投运'),
        (r'关闭?([^，,。；;]+?(?:大门|隔离门|支线))(?:消缺|查漏|处理漏点|抢修)?', r'恢复(?:供热|送汽|运行)?'),
    )
    for pattern, fragment in rules:
        match = re.fullmatch(pattern, head)
        if not match or not re.fullmatch(fragment, body):
            continue
        # 中间有其他设备或独立操作时，禁止把开头的主语带到最后。
        parts = split_timed_clauses(item.get('source_time', ''), source)
        for clock, part in parts[1:]:
            if part.strip(' ，,。；;') != body or clock != item.get('time'):
                if not re.fullmatch(fragment, part):
                    return
                continue
            item.update(raw_description=match[1] + body, subject_inferred=True, operation_fragment=body,
                        subject_inference_basis='同一原始描述的设备或支线操作', action=body)
            return


def iter_explicit_matches(text):
    """返回文本中的显式主设备操作匹配（含 #3点火/#3并汽 这类无歧义锅炉简称）。"""
    matches = list(EXPLICIT.finditer(text or ''))
    spans = [(m.start(), m.end()) for m in matches]
    for short in SHORT_BOILER_EXPLICIT.finditer(text or ''):
        if any(s <= short.start() < e or s < short.end() <= e for s, e in spans):
            continue
        matches.append(short)
    matches.sort(key=lambda m: m.start())
    return matches


def format_repair_event_text(text):
    """去除“签发工作票”包装字样，保留核心抢修内容与工期，还原抢修工作过程视角。"""
    cleaned = str(text or '').strip()
    if not cleaned:
        return ''
    cleaned = re.sub(r'^(?:签发|发)\s*工作票\s*(?:一份)?\s*[:：]?\s*', '', cleaned)
    cleaned = re.sub(r'^签发\s*([“《"])', r'\1', cleaned)
    cleaned = re.sub(r'([”》"])\s*工作票\s*[,，]?\s*', r'\1 ', cleaned)
    cleaned = re.sub(r'工作票\s*[,，]?\s*', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    # 剥离最外层成对引号，保留内部括号和工期，避免“名称 ,工期”多余空格逗号
    cleaned = re.sub(r'^[“"《]([^”"》]+)[”"》]\s*[,，]?\s*(?=工期)', r'\1 ', cleaned)
    return re.sub(r'\s+', ' ', cleaned).strip()


def action_status(action):
    """操作动作与状态映射集中维护。"""
    if action in ('点火', '点炉', '启动', '冲转'):
        return '启动中'
    if action in ('投运', '并汽', '并网', '并列', '并热网', '恢复运行', '停油枪接带负荷', '接带负荷'):
        return '运行'
    return '停运'


def event_time_fields(time_text, biz_date=None):
    """将‘1日1:40’归属到业务日之后的对应日期，跨月/跨年同样处理；仅兼容‘24:00’为当日末。"""
    match = re.fullmatch(rf'(?P<prefix>{DATE_PREFIX})?\s*(?P<hour>\d{{1,2}})[:：](?P<minute>\d{{2}})', str(time_text or '').strip())
    if not match:
        return {}
    hour, minute = int(match['hour']), int(match['minute'])
    if minute > 59 or hour > 24 or (hour == 24 and minute > 0):
        return {}
    clock = f"{hour:02d}:{match['minute']}"
    if not biz_date:
        return {'event_clock': clock}
    try:
        base = date.fromisoformat(str(biz_date)[:10])
        prefix = match['prefix'] or ''
        target = base
        if prefix in ('次日', '翌日'):
            target += timedelta(days=1)
        elif prefix and prefix != '当日':
            numbers = [int(n) for n in re.findall(r'\d+', prefix)]
            if len(numbers) == 2:
                month, day = numbers
                target = date(base.year + int(base.month == 12 and month == 1), month, day)
            else:
                day = numbers[0]
                first = base.replace(day=1)
                if day < base.day:
                    first = (first + timedelta(days=32)).replace(day=1)
                target = first.replace(day=day)
        return {'event_date': target.isoformat(), 'event_clock': clock}
    except (ValueError, TypeError):
        return {}


def split_timed_clauses(time_text, description):
    """只按完整时刻切段；原因、标点、工期不会产生独立事件。"""
    if '工作票' in description or '工期' in description:
        return [(time_text, description)]
    # 双时刻与双操作必须能一一配对；日期斜线、工期和数量不符的组合保持原样。
    clocks = re.split(r'\s*[/／]\s*', time_text or '')
    if len(clocks) > 1:
        actions = re.split(r'\s*[/／]\s*', description.strip(' 。'))
        if (len(clocks) == len(actions) and all(event_time_fields(t) for t in clocks)
                and all(ACTION_RE.search(a) and not NON_FACT.search(a) and not TIME_RE.search(a) for a in actions)):
            return list(zip(clocks, actions))
        return [(time_text, description)]
    matches = list(TIME_RE.finditer(description))
    if not matches:
        return [(time_text, description)]
    result, current, cursor, prefix = [], time_text, 0, ''
    for match in matches:
        part = description[cursor:match.start()].strip(' ，,。；;\n')
        if part:
            if re.fullmatch(r'(?:计划|预计|拟|待|于|将于|约|\s)+', part):
                prefix += part
            else:
                result.append((current, prefix + part))
                prefix = ''
        current = re.sub(r'\s+', '', match['time']).replace('：', ':')
        cursor = match.end()
    part = description[cursor:].strip(' ，,。；;\n')
    if part:
        result.append((current, prefix + part))
    elif result:
        # 尾部仅有时刻且无操作，留在原文中供核对，不生成空卡片。
        result[-1] = (result[-1][0], result[-1][1] + '，' + current)
    # 同一行的“7日2:25 点火，4:40 接带负荷”后半句仍属于 7 日，不跨行继承。
    prefix = re.match(DATE_PREFIX, time_text or '')
    if prefix and len(result) == 2 and result[0][0] == time_text:
        later, action = result[1]
        first_clock = event_time_fields(time_text).get('event_clock')
        next_clock = event_time_fields(later).get('event_clock')
        if (first_clock and next_clock and next_clock >= first_clock
                and not re.match(DATE_PREFIX, later)
                and re.fullmatch(r'(?:停油枪)?(?:灭火|并汽|并入?热网(?:运行)?|接带负荷|并列)', action)):
            result[1] = (prefix[0] + later, action)
    return result or [(time_text, description)]


def _attach_time(item, biz_date):
    for key in ('event_date', 'event_clock'):
        item.pop(key, None)
    fields = event_time_fields(item.get('time'), biz_date)
    item.update(fields)
    if biz_date and item.get('time') and not fields and not item.get('is_ticket'):
        warning = f"{item['time']} {item.get('raw_description', '')}：操作日期或时刻无法解析，请核对原文"
        item['parse_warnings'] = list(dict.fromkeys([*item.get('parse_warnings', []), warning]))
    return item


def _source_events(events):
    """重建旧版过度拆分的连续同源片段及上传端拆分的同一原始行。"""
    rebuilt = []
    for original in events:
        event = copy.deepcopy(original)
        if event.get('operation_split_version') == 2 or event.get('is_ticket') or re.search(r'工作票|工期', event.get('raw_description') or ''):
            rebuilt.append(event)
            continue
        source = event.get('source_description')
        can_rebuild = source and (event.get('source_group') or
            ((event.get('operation_split_version') == 1 or source != event.get('raw_description')) and re.search(r'[,，。；;]|\d+:\d+', source)))
        if can_rebuild:
            key = (event.get('responsible_org'), event.get('source_group'), source)
            if rebuilt and rebuilt[-1].get('_rebuild_key') == key:
                continue
            event['raw_description'] = source
            event['time'] = event.get('source_time') or event.get('time', '')
            event['_rebuild_key'] = key
        for key in ('exclude_main_inference', 'operation_split_version', 'main_description', 'subject_inferred', 'operation_fragment'):
            event.pop(key, None)
        rebuilt.append(event)
    return rebuilt


def _facts(text, current_device, planned=False):
    """内部按子句判定主设备事实，但说明性子句不拆成显示记录。"""
    facts, inferred = [], False
    # 保护“#4炉因水冷壁漏泄,停炉”这类主谓间被原因逗号隔开的句式（不修改原文）。
    normalized = re.sub(
        rf'({DEVICE})(\s*因[^，,。；;]{{1,20}})[,，](?=\s*(?:{ACTION}))',
        r'\1\2、',
        text or '',
    )
    for segment in re.split(r'[,，;；。]', normalized):
        segment = segment.strip()
        if not segment:
            continue
        if planned or NON_FACT.search(segment):
            planned = planned or bool(re.search(r'(?<!按)计划|拟|预计|待|若|如需', segment))
            current_device = None
            continue
        matches = iter_explicit_matches(segment)
        actions = list(ACTION_RE.finditer(segment))
        if not actions:
            current_device = None
            continue
        for index, action in enumerate(actions):
            explicit = next((m for m in matches if m.start('action') == action.start()), None)
            prefix = segment[actions[index - 1].end() if index else 0:action.start()]
            if explicit:
                current_device = explicit['device']
            elif not current_device or not CONTINUATION.fullmatch(prefix):
                current_device = None
                continue
            end = actions[index + 1].start() if index + 1 < len(actions) else len(segment)
            next_explicit = next((m for m in matches if m.start('action') == end), None)
            tail = segment[action.end():next_explicit.start() if next_explicit else end]
            if not TAIL.fullmatch(tail) and not (action[0] == '并热网' and tail == '运行'):
                current_device = None
                continue
            facts.append((current_device, action[0]))
            inferred = inferred or not bool(explicit)
    return facts, current_device, inferred, planned


def split_operations(events, biz_date=None):
    """上传与查询共用规范化；仅严格限定同源或相邻主设备操作承接主语。"""
    result, previous = [], None
    for event in _source_events(events):
        if event.get('is_ticket') or '工作票' in (event.get('raw_description') or '') or '工期' in (event.get('raw_description') or ''):
            item = copy.deepcopy(event)
            item['exclude_main_inference'] = True
            _attach_time(item, biz_date)
            result.append(item)
            previous = None
            continue
        if event.get('operation_split_version') == 2:
            item = copy.deepcopy(event)
            _attach_time(item, biz_date)
            result.append(item)
            previous = item if item.get('main_context_device') else None
            continue
        description = event.get('raw_description') or ''
        source = event.get('source_description') or description
        current_device, network_subject, planned = None, None, False
        inheritance_basis = ''
        # 兼容旧库中已按时刻拆成两行的‘#1机并热网 / 与系统并列’。
        if previous and event.get('responsible_org') and previous.get('responsible_org') == event.get('responsible_org'):
            old = event_time_fields(previous.get('time'), biz_date)
            new = event_time_fields(event.get('time'), biz_date)
            same_group = previous.get('source_group') == event.get('source_group')
            pure_action = re.fullmatch(rf'(?:与系统|与电网|已|开始)?\s*(?:{ACTION})[。\s]*', description)
            if same_group and pure_action and old.get('event_date') == new.get('event_date') and old.get('event_clock') and new.get('event_clock'):
                minutes = lambda clock: int(clock[:2]) * 60 + int(clock[3:])
                gap = minutes(new['event_clock']) - minutes(old['event_clock'])
                prior = list(EXPLICIT.finditer(previous.get('main_description', '')))
                if 0 <= gap <= 30 and len(prior) == 1:
                    current_device = prior[0]['device']
                    inheritance_basis = '同主体相邻主设备操作，间隔不超过30分钟，无其他设备主语'
        for time_text, body in split_timed_clauses(event.get('time', ''), description):
            facts, current_device, inferred, planned = _facts(body, current_device, planned)
            item = copy.deepcopy(event)
            item.pop('_rebuild_key', None)
            item.update(time=time_text, raw_description=body, source_description=source,
                        source_time=event.get('source_time', event.get('time', '')), operation_split_version=2)
            _attach_time(item, biz_date)
            if facts:
                canonical = '，'.join(f'{device}{action}' for device, action in facts)
                item['main_description'] = canonical
                item['main_context_device'] = current_device
                item['action'] = facts[-1][1]
                item['subject_inferred'] = inferred
                item['operation_fragment'] = body
                if inferred:
                    item['raw_description'] = canonical
                    item['subject_inference_basis'] = inheritance_basis or '同一原始描述内承接前文主设备'
                network_subject = None
            else:
                item['exclude_main_inference'] = True
                network = re.match(r'^(?P<subject>(?:高温水网|低温水网|蒸汽网)[^，,。；;]*?)(?:停运|停止|中断)', body)
                if network:
                    network_subject = network['subject']
                elif network_subject and re.fullmatch(r'(?:已)?恢复(?:运行|供热|送汽)?[。\s]*', body):
                    item['raw_description'] = network_subject + body
                    item['action'] = '恢复'
                    item['subject_inferred'] = True
                    item['operation_fragment'] = body
                    item['subject_inference_basis'] = '同一原始描述内恢复前述支线'
                elif not re.fullmatch(r'(?:处理|修复).*', body):
                    network_subject = None
                complete_operation_subject(item)
                if not item.get('subject_inferred') and re.fullmatch(rf'(?:与系统|与电网|已|开始)?\s*(?:{ACTION})[。\s]*', body):
                    item['parse_warnings'] = [*item.get('parse_warnings', []), f'{time_text} {body}：主设备操作缺少明确主体，未自动绑定']
            result.append(item)
            previous = item if facts and current_device else None
    return result
