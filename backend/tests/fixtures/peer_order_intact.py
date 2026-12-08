"""邻列队形：甲列取笔不得打乱乙列，机头各自只看本列。"""
from __future__ import annotations

from app.planners import SHORT_FIRST


def test_head_a_pick_never_touches_head_b_queue(fresh_db):
    spool = fresh_db
    b1 = spool.enqueue("乙列先入", "head-b", 30)
    b2 = spool.enqueue("乙列后入", "head-b", 2)
    a1 = spool.enqueue("甲列活", "head-a", 12)

    spool.save_policy({"pick_policy": SHORT_FIRST})
    picked = spool.pick_next("head-a")
    assert picked["作业"]["id"] == a1["id"]
    spool.confirm_pick(picked["token"])

    b_rows = [j for j in spool.list_jobs() if j["head_id"] == "head-b"]
    assert {j["id"] for j in b_rows} == {b1["id"], b2["id"]}
    assert {j["status"] for j in b_rows} == {"排队"}
    positions = {j["id"]: j["queue_pos"] for j in b_rows}
    assert positions[b1["id"]] == 1
    assert positions[b2["id"]] == 2

    # 乙列自己的短页优先才会挑短的那笔
    b_pick = spool.pick_next("head-b")
    assert b_pick["作业"]["id"] == b2["id"]


def test_two_heads_pick_independently_and_confirm_on_each(fresh_db):
    spool = fresh_db
    a_job = spool.enqueue("甲活", "head-a", 40)
    b_job = spool.enqueue("乙活", "head-b", 5)

    pa = spool.pick_next("head-a")
    pb = spool.pick_next("head-b")
    assert pa["作业"]["id"] == a_job["id"]
    assert pb["作业"]["id"] == b_job["id"]

    spool.confirm_pick(pa["token"])
    spool.confirm_pick(pb["token"])
    states = {h["id"]: h["state"] for h in spool.list_heads()}
    assert states == {"head-a": "开打中", "head-b": "开打中"}
    assert spool.verify_seam()["一致"] is True


def test_preview_scoped_to_head_matches_pick_scope(fresh_db):
    spool = fresh_db
    b_short = spool.enqueue("乙列短页", "head-b", 1)
    spool.enqueue("甲列长页", "head-a", 40)

    # 全局旁读会被乙列短页拿走；甲列旁读只看甲列
    assert spool.pick_preview(SHORT_FIRST)["选中"]["id"] == b_short["id"]
    head_a_view = spool.pick_preview(SHORT_FIRST, "head-a")
    assert head_a_view["机头"] == "head-a"
    assert all(j["head_id"] == "head-a" for j in head_a_view["候选次序"])
    assert head_a_view["选中"]["head_id"] == "head-a"

    # 与取笔试验同口径
    assert spool.pick_next("head-a")["作业"]["id"] == head_a_view["选中"]["id"]


def test_seam_stays_clean_after_confirmed_pick_finishes(fresh_db):
    spool = fresh_db
    j1 = spool.enqueue("活", "head-a", 5)
    p = spool.pick_next("head-a")
    spool.confirm_pick(p["token"])
    spool.finish_print(j1["id"])
    seam = spool.verify_seam()
    assert seam["一致"] is True, seam["问题"]
