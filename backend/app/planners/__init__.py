"""取笔规划器登记处。

两档严格分开，互不串联：
- FIFO（先入先出）：只按入列队次取最早入列的作业；
- 短页优先：只按页数取最短的作业，同页数回到入列队次保稳。

规划器是纯函数，只认传进来的候选作业与当前机头，不读写库。
"""
from __future__ import annotations

from app.planners import pick_fifo_plan, pick_short_plan

FIFO = "FIFO"
SHORT_FIRST = "短页优先"
POLICIES = (FIFO, SHORT_FIRST)

_PLANNERS = {
    FIFO: pick_fifo_plan.plan,
    SHORT_FIRST: pick_short_plan.plan,
}


def planner_of(policy: str):
    try:
        return _PLANNERS[policy]
    except KeyError:
        raise ValueError(f"未知挑活口档：{policy}") from None
