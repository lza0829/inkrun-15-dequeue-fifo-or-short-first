"""短页优先袋：短页优先档下一笔必须是后入列但更短的 short-later。"""
from __future__ import annotations

from app.planners import FIFO, SHORT_FIRST


def _lay_long_then_short(spool):
    long_first = spool.enqueue("长页先入", "head-a", 40)
    short_later = spool.enqueue("短页后入", "head-a", 5)
    return long_first, short_later


def test_short_policy_picks_short_later_over_earlier_long(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    spool.save_policy({"pick_policy": SHORT_FIRST})
    picked = spool.pick_next("head-a")

    assert picked["口档"] == SHORT_FIRST
    assert picked["作业"]["id"] == short_later["id"]
    assert picked["作业"]["id"] != long_first["id"]


def test_short_policy_does_not_rewrite_queue_positions(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    spool.save_policy({"pick_policy": SHORT_FIRST})
    spool.pick_next("head-a")

    positions = {j["id"]: j["queue_pos"] for j in spool.list_jobs()}
    assert positions[long_first["id"]] == 1
    assert positions[short_later["id"]] == 2


def test_confirm_short_later_then_long_first_goes_next(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)
    spool.save_policy({"pick_policy": SHORT_FIRST})

    first = spool.pick_next("head-a")
    spool.confirm_pick(first["token"])
    spool.finish_print(short_later["id"])

    second = spool.pick_next("head-a")
    assert second["作业"]["id"] == long_first["id"]


def test_fifo_and_short_never_mix_within_one_mode(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    # FIFO 档永远不挑短页
    spool.save_policy({"pick_policy": FIFO})
    for _ in range(2):
        p = spool.pick_next("head-a")
        assert p["作业"]["id"] == long_first["id"]
        spool.abort_pick(p["token"])

    # 短页优先档永远不挑长页
    spool.save_policy({"pick_policy": SHORT_FIRST})
    for _ in range(2):
        p = spool.pick_next("head-a")
        assert p["作业"]["id"] == short_later["id"]
        spool.abort_pick(p["token"])


def test_only_fifo_forever_leaves_short_job_unserved_first(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)
    # 永远只 FIFO：短页不能越过先入的长页
    spool.save_policy({"pick_policy": FIFO})
    p = spool.pick_next("head-a")
    spool.confirm_pick(p["token"])
    spool.finish_print(long_first["id"])

    p2 = spool.pick_next("head-a")
    assert p2["作业"]["id"] == short_later["id"]
