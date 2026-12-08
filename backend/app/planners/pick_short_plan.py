"""短页优先袋：短页优先档取笔规划。

先比页数（pages 升序），页数相同的并列作业按入列队次保稳，
绝不重排同页并列的相对次序。
"""
from __future__ import annotations


def plan(candidates: list[dict], head_id: str | None = None) -> dict | None:
    if not candidates:
        return None
    return min(candidates, key=lambda j: (j["pages"], j["queue_pos"], j["id"]))
