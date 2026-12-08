"""先入先出袋：FIFO 档取笔规划。

次序唯一依据是入列队次 queue_pos（再以 id 兜底保稳），
与页数、机头没有任何关系——短页不得在此档插队。
"""
from __future__ import annotations


def plan(candidates: list[dict], head_id: str | None = None) -> dict | None:
    if not candidates:
        return None
    return min(candidates, key=lambda j: (j["queue_pos"], j["id"]))
