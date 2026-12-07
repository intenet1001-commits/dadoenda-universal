"""영업일(평일이면서 공휴일이 아닌 날) 계산. 아이폰 조종 앱(WDA) 서명을 끊기기 전에 평일에 다시 설치하도록 권하는 데 쓴다.

공휴일은 외부 패키지 없이 아래 표로 둔다(대체공휴일 포함, 증권사가 쉬는 5월 1일 노동절 포함).
표에 없는 해는 주말만 뺀다. 임시공휴일이 생기면 HOLIDAYS에 더한다.
"""
import datetime as _dt

HOLIDAYS = {
    # 2026
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-02", "2026-05-01", "2026-05-05",
    "2026-05-25", "2026-06-03", "2026-08-17", "2026-09-24", "2026-09-25", "2026-09-28", "2026-10-05",
    "2026-10-09", "2026-12-25",
    # 2027
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-01", "2027-05-05", "2027-05-13", "2027-08-16",
    "2027-09-14", "2027-09-15", "2027-09-16", "2027-10-04", "2027-10-11", "2027-12-27",
}
WEEKDAY = "월화수목금토일"
LEAD = 2               # 권장일보다 이만큼(영업일) 먼저 '곧 다시 설치' 알림을 띄운다


def is_workday(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def prev_workday(d):
    while not is_workday(d):
        d -= _dt.timedelta(days=1)
    return d


def back_workdays(d, n):
    for _ in range(n):
        d = prev_workday(d - _dt.timedelta(days=1))
    return d


def label(d):
    return f"{d.month}월 {d.day}일({WEEKDAY[d.weekday()]})"


def renew_plan(expires, now=None):
    """서명이 끝나는 시각(epoch 초) → 언제 다시 설치하면 좋은지.
    권장일: 끝나는 날의 전날부터 거꾸로 센 가장 늦은 영업일(끝나는 날 당일·주말·공휴일엔 사람이 없을 수 있다).
    {day: 'YYYY-MM-DD', text: '11월 24일(화)', notice: 미리 알릴 때인가, due: 지금 다시 설치할 때인가}"""
    now = now if now is not None else _dt.datetime.now().timestamp()
    today = _dt.date.fromtimestamp(now)
    end = _dt.date.fromtimestamp(expires)
    day = prev_workday(end - _dt.timedelta(days=1))
    if day < today:                 # 권장일이 이미 지났으면 지금(끝나기 전에) 한다
        day = today
    return {"day": day.isoformat(), "text": "오늘" if day == today else label(day),
            "notice": today >= back_workdays(day, LEAD), "due": today >= day or expires <= now}
