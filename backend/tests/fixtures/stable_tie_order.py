"""同页并列：页数相同时按入列队次保稳，两档都不得颠倒。"""
from __future__ import annotations

from app.planners import FIFO, SHORT_FIRST


def test_equal_pages_keep_enqueue_order_under_both_policies(fresh_db):
    spool = fresh_db
    first = spool.enqueue("同页甲", "head-a", 7)
    second = spool.enqueue("同页乙", "head-a", 7)
    third = spool.enqueue("同页丙", "head-a", 7)

    spool.save_policy({"pick_policy": FIFO})
    assert spool.pick_next("head-a")["作业"]["id"] == first["id"]
    spool.abort_pick(spool.list_pick_sessions()[0]["token"])

    spool.save_policy({"pick_policy": SHORT_FIRST})
    short_pick = spool.pick_next("head-a")
    assert short_pick["作业"]["id"] == first["id"]

    # 确认第一个后，剩余并列仍按入列序
    spool.confirm_pick(short_pick["token"])
    spool.finish_print(first["id"])
    nxt = spool.pick_next("head-a")
    assert nxt["作业"]["id"] == second["id"]
    spool.confirm_pick(nxt["token"])
    spool.finish_print(second["id"])
    last = spool.pick_next("head-a")
    assert last["作业"]["id"] == third["id"]


def test_tie_breaking_is_stable_among_mixed_pages(fresh_db):
    spool = fresh_db
    a = spool.enqueue("短甲", "head-a", 5)
    b = spool.enqueue("短乙", "head-a", 5)
    c = spool.enqueue("长丙", "head-a", 9)

    spool.save_policy({"pick_policy": SHORT_FIRST})
    ranking = [j["id"] for j in spool.pick_preview()["候选次序"]]
    assert ranking == [a["id"], b["id"], c["id"]]
