"""先入先出袋：FIFO 档下一笔必须是最早入列的 long-first。"""
from __future__ import annotations

from app.planners import FIFO, SHORT_FIRST


def _lay_long_then_short(spool):
    long_first = spool.enqueue("长页先入", "head-a", 40)
    short_later = spool.enqueue("短页后入", "head-a", 5)
    return long_first, short_later


def test_fifo_picks_long_first_even_though_short_waiting(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    picked = spool.pick_next("head-a")

    assert picked["口档"] == FIFO
    assert picked["作业"]["id"] == long_first["id"]
    assert picked["作业"]["id"] != short_later["id"]


def test_fifo_confirm_activates_long_first_and_releases_nothing_early(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    picked = spool.pick_next("head-a")
    # 飞行中：机头未占、列序未动
    head = next(h for h in spool.list_heads() if h["id"] == "head-a")
    assert head["state"] == "空闲"
    waiting = {j["id"]: j for j in spool.list_jobs() if j["status"] == "排队"}
    assert waiting[long_first["id"]]["queue_pos"] == 1
    assert waiting[short_later["id"]]["queue_pos"] == 2

    confirmed = spool.confirm_pick(picked["token"])
    assert confirmed["作业"]["status"] == "开打中"
    assert confirmed["作业"]["id"] == long_first["id"]

    locks = {l["head_id"]: l for l in spool.list_locks()}
    assert locks["head-a"]["held"] == 1
    assert locks["head-a"]["job_id"] == long_first["id"]
    # 短页仍老老实实排在列里
    still_waiting = [j for j in spool.list_jobs() if j["status"] == "排队"]
    assert [j["id"] for j in still_waiting] == [short_later["id"]]


def test_two_planners_disagree_on_same_queue(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    fifo_view = spool.pick_preview(FIFO)
    short_view = spool.pick_preview(SHORT_FIRST)

    assert fifo_view["选中"]["id"] == long_first["id"]
    assert short_view["选中"]["id"] == short_later["id"]
    assert fifo_view["选中"]["id"] != short_view["选中"]["id"]


def test_switching_to_short_then_back_swaps_pick_back(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay_long_then_short(spool)

    spool.save_policy({"pick_policy": SHORT_FIRST})
    assert spool.pick_next("head-a")["作业"]["id"] == short_later["id"]
    spool.abort_pick(spool.list_pick_sessions()[0]["token"])

    # 改口后同样的长短页必须对调回来
    spool.save_policy({"pick_policy": FIFO})
    assert spool.pick_next("head-a")["作业"]["id"] == long_first["id"]
