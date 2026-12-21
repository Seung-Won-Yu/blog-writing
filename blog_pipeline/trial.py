"""Four-week editorial experiment. Scheduling dates are Korean calendar days."""
import datetime as dt

from .collection.search_demand import LIFE_START

PERIOD = dt.timedelta(days=28)
REVIEW = LIFE_START + PERIOD
TARGETS = {"practical": 10, "experiment": 6, "it": 4}
QUESTIONS = (
    "같은 사용량이나 주문에서 어떤 조건을 바꾸면 총비용이 달라질까?",
    "평소 겪는 현상을 1분 안에 어떻게 확인할 수 있을까?",
    "같은 파일과 환경에서 설정 하나를 바꾸면 실제 출력이 어떻게 달라질까?",
    "흔히 하는 선택이 오히려 손해가 되는 경계는 어디일까?",
    "에이전트의 스킬·모델·작업 방식을 어떤 개발 과제에서 무슨 지표로 선택할까?",
)


def slot(day, *, manual_it=False):
    weekday = day.weekday()
    if day < LIFE_START or weekday >= 5:
        return None
    if manual_it:
        weekday = 4
    week = (day - LIFE_START).days // 7
    if weekday == 4:
        lane = "it"
    elif weekday == 2 or (weekday == 3 and week % 2 == 0):
        lane = "experiment"
    else:
        lane = "practical"
    return dict(track=lane, question=QUESTIONS[weekday], in_trial=day < REVIEW,
                review_on=str(REVIEW), target_per_20=TARGETS.copy())
