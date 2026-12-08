"""改口：同一组长短页在两档之间切换，挑中的笔必须对调。"""
from __future__ import annotations

import pytest

from app.planners import FIFO, SHORT_FIRST


def _lay(spool):
    long_first = spool.enqueue("长页先入", "head-a", 40)
    short_later = spool.enqueue("短页后入", "head-a", 5)
    return long_first, short_later


def test_policy_switch_swap_repeatedly(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay(spool)

    for _ in range(3):
        spool.save_policy({"pick_policy": FIFO})
        p = spool.pick_next("head-a")
        assert p["作业"]["id"] == long_first["id"]
        spool.abort_pick(p["token"])

        spool.save_policy({"pick_policy": SHORT_FIRST})
        p = spool.pick_next("head-a")
        assert p["作业"]["id"] == short_later["id"]
        spool.abort_pick(p["token"])


def test_invalid_policy_rejected(fresh_db):
    spool = fresh_db
    with pytest.raises(ValueError, match="挑活口档"):
        spool.save_policy({"pick_policy": "随便挑"})
    # 拒后口档不动
    assert spool.get_policy()["pick_policy"] == FIFO


def test_flying_session_keeps_policy_snapshot_after_switch(fresh_db):
    spool = fresh_db
    long_first, short_later = _lay(spool)
    spool.save_policy({"pick_policy": FIFO})
    flying = spool.pick_next("head-a")
    assert flying["口档"] == FIFO

    # 飞行中改口不得改写已挂会话
    spool.save_policy({"pick_policy": SHORT_FIRST})
    session = spool.list_pick_sessions()[0]
    assert session["policy"] == FIFO
    assert session["job_id"] == long_first["id"]

    confirmed = spool.confirm_pick(flying["token"])
    assert confirmed["作业"]["id"] == long_first["id"]

    # 下一笔才按新口档走短页
    spool.finish_print(long_first["id"])
    nxt = spool.pick_next("head-a")
    assert nxt["作业"]["id"] == short_later["id"]
