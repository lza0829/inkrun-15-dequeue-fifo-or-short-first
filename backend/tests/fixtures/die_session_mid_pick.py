"""取笔确认未落就杀会话：列序与占用必须退回取笔前。"""
from __future__ import annotations


def test_abort_returns_queue_order_and_keeps_head_free(fresh_db):
    spool = fresh_db
    long_first = spool.enqueue("长页先入", "head-a", 40)
    short_later = spool.enqueue("短页后入", "head-a", 5)

    before = {j["id"]: dict(j) for j in spool.list_jobs()}
    picked = spool.pick_next("head-a")
    spool.abort_pick(picked["token"])

    after = {j["id"]: dict(j) for j in spool.list_jobs()}
    for jid in (long_first["id"], short_later["id"]):
        assert after[jid]["status"] == before[jid]["status"] == "排队"
        assert after[jid]["queue_pos"] == before[jid]["queue_pos"]

    head = next(h for h in spool.list_heads() if h["id"] == "head-a")
    assert head["state"] == "空闲"
    lock = next(l for l in spool.list_locks() if l["head_id"] == "head-a")
    assert lock["held"] == 0
    assert lock["job_id"] is None

    # 杀过的会话不许再确认
    try:
        spool.confirm_pick(picked["token"])
    except ValueError:
        pass
    else:
        raise AssertionError("已杀会话不应允许确认")


def test_aborted_session_can_be_replaced_by_fresh_pick(fresh_db):
    spool = fresh_db
    j1 = spool.enqueue("唯一活", "head-a", 10)
    p1 = spool.pick_next("head-a")
    spool.abort_pick(p1["token"])

    p2 = spool.pick_next("head-a")
    assert p2["token"] != p1["token"]
    assert p2["作业"]["id"] == j1["id"]
    spool.confirm_pick(p2["token"])
    assert spool.verify_seam()["一致"] is True


def test_double_abort_rejected(fresh_db):
    spool = fresh_db
    spool.enqueue("活", "head-a", 10)
    p = spool.pick_next("head-a")
    spool.abort_pick(p["token"])
    try:
        spool.abort_pick(p["token"])
    except ValueError:
        pass
    else:
        raise AssertionError("重复杀会话必须被拒")
