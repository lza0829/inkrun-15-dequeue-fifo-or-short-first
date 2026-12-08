"""机头空闲旁读为真才允许取笔试验。"""
from __future__ import annotations

import pytest


def test_pick_rejected_when_head_busy(fresh_db):
    spool = fresh_db
    spool.enqueue("占机头的活", "head-a", 10)
    spool.enqueue("排队的活", "head-a", 3)
    spool.start_print(spool.list_jobs()[0]["id"])

    with pytest.raises(ValueError, match="非空闲"):
        spool.pick_next("head-a")


def test_pick_allowed_once_head_returns_idle(fresh_db):
    spool = fresh_db
    j1 = spool.enqueue("先打", "head-a", 10)
    j2 = spool.enqueue("后挑", "head-a", 3)
    spool.start_print(j1["id"])
    with pytest.raises(ValueError):
        spool.pick_next("head-a")

    spool.finish_print(j1["id"])
    picked = spool.pick_next("head-a")
    assert picked["作业"]["id"] == j2["id"]


def test_pick_on_unknown_head_rejected(fresh_db):
    spool = fresh_db
    spool.enqueue("活", "head-a", 10)
    with pytest.raises(ValueError, match="机头不存在"):
        spool.pick_next("head-x")


def test_pick_on_empty_column_rejected(fresh_db):
    spool = fresh_db
    spool.enqueue("只在甲列", "head-a", 10)
    with pytest.raises(ValueError, match="无笔可取"):
        spool.pick_next("head-b")


def test_flying_session_keeps_head_idle_and_seam_clean(fresh_db):
    spool = fresh_db
    spool.enqueue("活", "head-a", 10)
    spool.pick_next("head-a")
    head = next(h for h in spool.list_heads() if h["id"] == "head-a")
    assert head["state"] == "空闲"
    seam = spool.verify_seam()
    assert seam["一致"] is True
    assert seam["飞行中取笔"] == 1
