"""取笔飞行中又入更短页：不得与口档对打。

飞行会话锁定的是“挑时那一刻”的口档与作业；新入列的更短页
只影响下一次取笔，不能改写已在飞行的选择，也不动列序。
"""
from __future__ import annotations

from app.planners import FIFO, SHORT_FIRST


def test_shorter_arrives_during_fifo_flight_keeps_long_pick(fresh_db):
    spool = fresh_db
    long_first = spool.enqueue("长页先入", "head-a", 40)
    short_later = spool.enqueue("短页后入", "head-a", 5)
    flying = spool.pick_next("head-a")
    assert flying["口档"] == FIFO

    even_shorter = spool.enqueue("飞行中入短页", "head-a", 3)
    # 飞行会话仍指向长页，新短页不抢笔
    sessions = {s["token"]: s for s in spool.list_pick_sessions()}
    assert sessions[flying["token"]]["job_id"] == long_first["id"]

    spool.confirm_pick(flying["token"])
    active = [j for j in spool.list_jobs() if j["status"] == "开打中"]
    assert [j["id"] for j in active] == [long_first["id"]]

    spool.finish_print(long_first["id"])
    nxt = spool.pick_next("head-a")
    # FIFO 只认队次：后入的 3 页不得越过先入的 5 页
    assert nxt["作业"]["id"] == short_later["id"]
    assert nxt["作业"]["id"] != even_shorter["id"]


def test_shorter_arrives_during_short_policy_flight_waits_its_turn(fresh_db):
    spool = fresh_db
    spool.save_policy({"pick_policy": SHORT_FIRST})
    first = spool.enqueue("先入短页", "head-a", 10)
    flying = spool.pick_next("head-a")
    assert flying["作业"]["id"] == first["id"]

    newer_shorter = spool.enqueue("更短后入", "head-a", 2)
    # 飞行中的选择不被新入短页顶掉
    assert spool.list_pick_sessions()[0]["job_id"] == first["id"]

    spool.confirm_pick(flying["token"])
    spool.finish_print(first["id"])

    nxt = spool.pick_next("head-a")
    assert nxt["作业"]["id"] == newer_shorter["id"]


def test_new_insert_while_flight_does_not_change_queued_positions(fresh_db):
    spool = fresh_db
    j1 = spool.enqueue("甲", "head-a", 40)
    j2 = spool.enqueue("乙", "head-a", 20)
    spool.pick_next("head-a")
    before = {j["id"]: j["queue_pos"] for j in spool.list_jobs()}

    spool.enqueue("丙插队候选", "head-a", 1)
    after = {j["id"]: j["queue_pos"] for j in spool.list_jobs()}
    assert after[j1["id"]] == before[j1["id"]]
    assert after[j2["id"]] == before[j2["id"]]
