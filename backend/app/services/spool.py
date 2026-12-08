from __future__ import annotations
import uuid
from app.db import db, rows, one, log
from app.planners import FIFO, POLICIES, planner_of


def list_heads():
    with db() as con:
        return rows(con, "SELECT * FROM heads ORDER BY id")


def list_jobs():
    with db() as con:
        return rows(con, "SELECT * FROM jobs ORDER BY queue_pos, id")


def list_locks():
    with db() as con:
        return rows(
            con,
            """SELECT l.head_id, l.job_id, l.held, l.since, h.name AS head_name, h.state AS head_state
               FROM locks l JOIN heads h ON h.id = l.head_id ORDER BY l.head_id""",
        )


def get_paper():
    with db() as con:
        return one(con, "SELECT * FROM paper_path WHERE id = 1")


def get_policy():
    with db() as con:
        return one(con, "SELECT * FROM policy WHERE id = 1")


def save_policy(body: dict):
    with db() as con:
        current = one(con, "SELECT * FROM policy WHERE id=1") or {}
        pick_policy = body.get("pick_policy") or current.get("pick_policy") or FIFO
        if pick_policy not in POLICIES:
            raise ValueError(f"挑活口档只许 {POLICIES}，收到 {pick_policy!r}")
        con.execute(
            """UPDATE policy SET exclusive_mode=?, jam_fate=?, cancel_releases=?,
               requeue_front=?, pick_policy=?
               WHERE id=1""",
            (
                body.get("exclusive_mode", current.get("exclusive_mode", "独占开打")),
                body.get("jam_fate", current.get("jam_fate", "卡纸挂起")),
                1 if body.get("cancel_releases", current.get("cancel_releases", 1)) else 0,
                1 if body.get("requeue_front", current.get("requeue_front", 0)) else 0,
                pick_policy,
            ),
        )
        log(con, "策略", f"假脱机策略已保存 · 挑活口档={pick_policy}")
        return one(con, "SELECT * FROM policy WHERE id = 1")


def enqueue(title: str, head_id: str, pages: int):
    with db() as con:
        head = one(con, "SELECT * FROM heads WHERE id=?", (head_id,))
        if not head:
            raise ValueError("机头不存在")
        mx = one(con, "SELECT COALESCE(MAX(queue_pos),0) AS m FROM jobs WHERE status IN ('排队','挂起')")
        pos = int(mx["m"]) + 1
        cur = con.execute(
            "INSERT INTO jobs(title, head_id, pages, status, queue_pos) VALUES (?,?,?,?,?)",
            (title, head_id, max(1, pages), "排队", pos),
        )
        jid = cur.lastrowid
        log(con, "入队", f"作业#{jid}《{title}》进假脱机，位次 {pos}")
        return one(con, "SELECT * FROM jobs WHERE id=?", (jid,))


def _waiting_jobs(con):
    return rows(con, "SELECT * FROM jobs WHERE status IN ('排队','挂起')")


def _head_idle(con, head_id: str) -> bool:
    head = one(con, "SELECT * FROM heads WHERE id=?", (head_id,))
    if not head:
        raise ValueError("机头不存在")
    lock = one(con, "SELECT * FROM locks WHERE head_id=?", (head_id,))
    return head["state"] == "空闲" and not (lock and lock["held"])


def start_print(job_id: int):
    with db() as con:
        job = one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))
        if not job:
            raise ValueError("作业不存在")
        if job["status"] not in ("排队", "挂起"):
            raise ValueError(f"作业状态为{job['status']}，不能开打")
        paper = one(con, "SELECT * FROM paper_path WHERE id=1")
        if paper and paper["jammed"]:
            raise ValueError("纸道卡纸，禁止开打")
        # 手点开打允许恢复“闩仍挂在本作业上”的挂起作业；
        # 取笔试验另走 _head_idle 的严格空闲闸门。
        lock = one(con, "SELECT * FROM locks WHERE head_id=?", (job["head_id"],))
        if lock and lock["held"] and lock["job_id"] not in (None, job_id):
            raise ValueError("机头已被其它作业独占")
        return _activate(con, job, "手点开打")


def _activate(con, job: dict, source: str):
    """落闩、置开打、放纸。开打手直取与取笔确认共用这一条激活路径。"""
    paper = one(con, "SELECT * FROM paper_path WHERE id=1")
    if paper and paper["jammed"]:
        raise ValueError("纸道卡纸，禁止开打")
    lock = one(con, "SELECT * FROM locks WHERE head_id=?", (job["head_id"],))
    if lock and lock["held"] and lock["job_id"] not in (None, job["id"]):
        raise ValueError("机头已被其它作业独占")
    con.execute(
        "UPDATE locks SET job_id=?, held=1, since=datetime('now') WHERE head_id=?",
        (job["id"], job["head_id"]),
    )
    con.execute("UPDATE heads SET state=? WHERE id=?", ("开打中", job["head_id"]))
    con.execute(
        "UPDATE jobs SET status=?, queue_pos=0, note=? WHERE id=?",
        ("开打中", f"机头独占已落闩（{source}）", job["id"]),
    )
    con.execute(
        "UPDATE paper_path SET sheet_in_path=1, note=? WHERE id=1",
        ("纸道有张在途",),
    )
    log(con, "开打", f"作业#{job['id']} 独占机头 {job['head_id']}（{source}）")
    return one(con, "SELECT * FROM jobs WHERE id=?", (job["id"],))


# ---- 取笔：挑活口选择，只决定下一笔是谁，不动队列位次 --------------------

def pick_preview(policy: str | None = None, head_id: str | None = None):
    """旁读：两档各自会挑谁，只读不落会话。

    给 head_id 时只看该机头本列（与取笔试验同口径）；
    不给则看全部待取作业的全局次序。
    """
    with db() as con:
        current = one(con, "SELECT * FROM policy WHERE id=1")
        chosen_policy = policy or (current or {}).get("pick_policy") or FIFO
        if chosen_policy not in POLICIES:
            raise ValueError(f"挑活口档只许 {POLICIES}，收到 {chosen_policy!r}")
        waiting = _waiting_jobs(con)
        if head_id is not None:
            if not one(con, "SELECT * FROM heads WHERE id=?", (head_id,)):
                raise ValueError("机头不存在")
            waiting = [j for j in waiting if j["head_id"] == head_id]
        chosen = planner_of(chosen_policy)(waiting, head_id)
        return {
            "口档": chosen_policy,
            "机头": head_id,
            "候选数": len(waiting),
            "选中": chosen,
            "候选次序": _rank(waiting, chosen_policy),
        }


def _rank(waiting: list[dict], policy: str) -> list[dict]:
    if policy == FIFO:
        return sorted(waiting, key=lambda j: (j["queue_pos"], j["id"]))
    return sorted(waiting, key=lambda j: (j["pages"], j["queue_pos"], j["id"]))


def pick_next(head_id: str):
    """机头空闲旁读为真才允许取笔试验。

    只按挑活口档挑出下一笔并挂一个飞行中会话，不占用机头、不改列序。
    """
    with db() as con:
        if not _head_idle(con, head_id):
            raise ValueError("机头非空闲，不许取笔试验")
        policy_row = one(con, "SELECT * FROM policy WHERE id=1")
        policy = (policy_row or {}).get("pick_policy") or FIFO
        waiting = [
            j for j in _waiting_jobs(con) if j["head_id"] == head_id
        ]
        if not waiting:
            raise ValueError(f"机头 {head_id} 列上无笔可取")
        chosen = planner_of(policy)(waiting, head_id)
        token = uuid.uuid4().hex
        con.execute(
            "INSERT INTO pick_sessions(token, policy, job_id, head_id, created_at, status) "
            "VALUES (?,?,?,?,datetime('now'),?)",
            (token, policy, chosen["id"], head_id, "飞行中"),
        )
        log(
            con,
            "取笔",
            f"机头 {head_id} 按{policy}取下一笔 → 作业#{chosen['id']}"
            f"《{chosen['title']}》（{chosen['pages']}页），待确认",
        )
        return {
            "token": token,
            "口档": policy,
            "机头": head_id,
            "作业": chosen,
            "状态": "飞行中",
        }


def confirm_pick(token: str):
    """确认取笔：飞行中会话落闩开打；杀过的会话不得复活。"""
    with db() as con:
        session = one(con, "SELECT * FROM pick_sessions WHERE token=?", (token,))
        if not session:
            raise ValueError("取笔会话不存在")
        if session["status"] != "飞行中":
            raise ValueError(f"取笔会话已{session['status']}，不能确认")
        job = one(con, "SELECT * FROM jobs WHERE id=?", (session["job_id"],))
        if not job or job["status"] not in ("排队", "挂起"):
            raise ValueError("取笔指向的作业已不在队列，确认作废")
        if not _head_idle(con, session["head_id"]):
            raise ValueError("机头已不空闲，确认作废")
        activated = _activate(con, job, f"取笔确认/{session['policy']}")
        con.execute(
            "UPDATE pick_sessions SET status=? WHERE token=?", ("已确认", token)
        )
        log(con, "取笔确认", f"会话 {token[:8]} 落闩作业#{job['id']}")
        return {"token": token, "状态": "已确认", "作业": activated}


def abort_pick(token: str):
    """杀会话：列序与占用一律退回取笔前——会话本就未动列序、未占机头。"""
    with db() as con:
        session = one(con, "SELECT * FROM pick_sessions WHERE token=?", (token,))
        if not session:
            raise ValueError("取笔会话不存在")
        if session["status"] != "飞行中":
            raise ValueError(f"取笔会话已{session['status']}，不能再杀")
        before = one(con, "SELECT * FROM jobs WHERE id=?", (session["job_id"],))
        con.execute(
            "UPDATE pick_sessions SET status=? WHERE token=?", ("已杀", token)
        )
        lock = one(
            con,
            "SELECT * FROM locks WHERE head_id=? AND job_id=?",
            (session["head_id"], session["job_id"]),
        )
        if lock and lock["held"]:
            raise ValueError("合缝异常：飞行中取笔竟占用了机头")
        log(
            con,
            "取笔杀会话",
            f"会话 {token[:8]} 已杀，作业#{session['job_id']} 留列原位次 "
            f"{before['queue_pos'] if before else '?'}，机头未占用",
        )
        return {
            "token": token,
            "状态": "已杀",
            "作业留列": before,
            "机头": session["head_id"],
        }


def list_pick_sessions():
    with db() as con:
        return rows(con, "SELECT * FROM pick_sessions ORDER BY rowid DESC")


def finish_print(job_id: int):
    with db() as con:
        job = one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))
        if not job:
            raise ValueError("作业不存在")
        if job["status"] != "开打中":
            raise ValueError("仅开打中作业可收口")
        paper = one(con, "SELECT * FROM paper_path WHERE id=1")
        if paper and paper["jammed"]:
            raise ValueError("卡纸未清，不能收口成功")
        con.execute(
            "UPDATE jobs SET status=?, note=? WHERE id=?",
            ("已完成", "假脱机收口", job_id),
        )
        con.execute(
            "UPDATE heads SET state=?, pages_done=pages_done+? WHERE id=?",
            ("空闲", job["pages"], job["head_id"]),
        )
        con.execute(
            "UPDATE locks SET job_id=NULL, held=0, since=NULL WHERE head_id=?",
            (job["head_id"],),
        )
        con.execute(
            "UPDATE paper_path SET sheet_in_path=0, note=? WHERE id=1",
            ("纸道清空",),
        )
        log(con, "收口", f"作业#{job_id} 完成，释放独占")
        return one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))


def set_jam(jammed: bool, note: str = ""):
    with db() as con:
        policy = one(con, "SELECT * FROM policy WHERE id=1")
        con.execute(
            "UPDATE paper_path SET jammed=?, note=? WHERE id=1",
            (1 if jammed else 0, note or ("卡纸检出" if jammed else "卡纸已清")),
        )
        if jammed:
            active = rows(con, "SELECT * FROM jobs WHERE status='开打中'")
            fate = (policy or {}).get("jam_fate") or "卡纸挂起"
            for j in active:
                if fate == "卡纸作废":
                    con.execute(
                        "UPDATE jobs SET status=?, note=? WHERE id=?",
                        ("已作废", "卡纸作废", j["id"]),
                    )
                    con.execute(
                        "UPDATE locks SET job_id=NULL, held=0, since=NULL WHERE head_id=?",
                        (j["head_id"],),
                    )
                    con.execute("UPDATE heads SET state=? WHERE id=?", ("空闲", j["head_id"]))
                else:
                    con.execute(
                        "UPDATE jobs SET status=?, note=? WHERE id=?",
                        ("挂起", "卡纸挂起待清", j["id"]),
                    )
                    con.execute("UPDATE heads SET state=? WHERE id=?", ("卡纸", j["head_id"]))
            log(con, "卡纸", f"纸道卡纸 · 命运={fate}")
        else:
            for h in rows(con, "SELECT * FROM heads WHERE state='卡纸'"):
                lock = one(con, "SELECT * FROM locks WHERE head_id=?", (h["id"],))
                if lock and lock["held"]:
                    con.execute("UPDATE heads SET state=? WHERE id=?", ("开打中", h["id"]))
                else:
                    con.execute("UPDATE heads SET state=? WHERE id=?", ("空闲", h["id"]))
            log(con, "清卡", "纸道卡纸已清除")
        return one(con, "SELECT * FROM paper_path WHERE id=1")


def cancel_job(job_id: int):
    with db() as con:
        job = one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))
        if not job:
            raise ValueError("作业不存在")
        if job["status"] in ("已完成", "已取消", "已作废"):
            raise ValueError("终态作业不能取消")
        policy = one(con, "SELECT * FROM policy WHERE id=1")
        release = bool((policy or {}).get("cancel_releases", 1))
        con.execute(
            "UPDATE jobs SET status=?, note=? WHERE id=?",
            ("已取消", "操作员取消", job_id),
        )
        if release or job["status"] == "开打中":
            con.execute(
                "UPDATE locks SET job_id=NULL, held=0, since=NULL WHERE head_id=? AND (job_id=? OR held=1)",
                (job["head_id"], job_id),
            )
            con.execute("UPDATE heads SET state=? WHERE id=?", ("空闲", job["head_id"]))
            con.execute(
                "UPDATE paper_path SET sheet_in_path=0, note=? WHERE id=1",
                ("取消后纸道清空",),
            )
        log(con, "取消", f"作业#{job_id} 已取消 · 释放独占={1 if release else 0}")
        return one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))


def requeue_job(job_id: int):
    with db() as con:
        job = one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))
        if not job:
            raise ValueError("作业不存在")
        if job["status"] not in ("挂起", "已取消", "已作废"):
            raise ValueError("仅挂起/取消/作废可重排队")
        policy = one(con, "SELECT * FROM policy WHERE id=1")
        front = bool((policy or {}).get("requeue_front", 0))
        if front:
            con.execute("UPDATE jobs SET queue_pos = queue_pos + 1 WHERE status='排队'")
            pos = 1
        else:
            mx = one(con, "SELECT COALESCE(MAX(queue_pos),0) AS m FROM jobs WHERE status='排队'")
            pos = int(mx["m"]) + 1
        con.execute(
            "UPDATE jobs SET status=?, queue_pos=?, note=? WHERE id=?",
            ("排队", pos, "重排队入列", job_id),
        )
        lock = one(con, "SELECT * FROM locks WHERE head_id=? AND job_id=?", (job["head_id"], job_id))
        if lock and lock["held"]:
            con.execute(
                "UPDATE locks SET job_id=NULL, held=0, since=NULL WHERE head_id=?",
                (job["head_id"],),
            )
            con.execute("UPDATE heads SET state=? WHERE id=?", ("空闲", job["head_id"]))
        log(con, "重排", f"作业#{job_id} 重回假脱机 · 位次={pos} · 插队={1 if front else 0}")
        return one(con, "SELECT * FROM jobs WHERE id=?", (job_id,))


def verify_seam():
    with db() as con:
        jobs = rows(con, "SELECT * FROM jobs ORDER BY id")
        locks = list_locks() if False else rows(
            con,
            """SELECT l.head_id, l.job_id, l.held, h.state AS head_state
               FROM locks l JOIN heads h ON h.id = l.head_id""",
        )
        paper = one(con, "SELECT * FROM paper_path WHERE id=1")
        issues = []
        for lk in locks:
            if lk["held"] and lk["job_id"]:
                j = one(con, "SELECT * FROM jobs WHERE id=?", (lk["job_id"],))
                if not j:
                    issues.append(f"独占闩挂着不存在的作业#{lk['job_id']}")
                elif j["status"] not in ("开打中", "挂起"):
                    issues.append(f"机头 {lk['head_id']} 仍占作业#{lk['job_id']}，但作业已是{j['status']}")
                if lk["head_state"] == "空闲":
                    issues.append(f"机头 {lk['head_id']} 闩仍占，态却是空闲")
            if not lk["held"] and lk["head_state"] == "开打中":
                issues.append(f"机头 {lk['head_id']} 无闩却显示开打中")
        printing = [j for j in jobs if j["status"] == "开打中"]
        if printing and paper and not paper["sheet_in_path"] and not paper["jammed"]:
            issues.append("有开打中作业，纸道却无在途张")
        sessions = rows(con, "SELECT * FROM pick_sessions")
        flying = [s for s in sessions if s["status"] == "飞行中"]
        seen_heads: dict[str, str] = {}
        for s in flying:
            if s["head_id"] in seen_heads:
                issues.append(
                    f"机头 {s['head_id']} 有两个飞行中取笔会话（{seen_heads[s['head_id']][:8]} 与 {s['token'][:8]}）"
                )
            else:
                seen_heads[s["head_id"]] = s["token"]
            target = one(con, "SELECT * FROM jobs WHERE id=?", (s["job_id"],))
            if not target or target["status"] not in ("排队", "挂起"):
                issues.append(
                    f"飞行中取笔 {s['token'][:8]} 指向的作业#{s['job_id']} 已离列"
                )
            lock = one(con, "SELECT * FROM locks WHERE head_id=?", (s["head_id"],))
            if lock and lock["held"]:
                issues.append(f"飞行中取笔 {s['token'][:8]} 不得占用机头 {s['head_id']}")
        for s in sessions:
            if s["status"] == "已确认":
                target = one(con, "SELECT * FROM jobs WHERE id=?", (s["job_id"],))
                # 确认过的作业应当已离列开打（含其后收口/取消等终态）；
                # 若仍在排队，说明确认并未真激活。
                if not target or target["status"] in ("排队", "挂起"):
                    issues.append(
                        f"已确认取笔 {s['token'][:8]} 的作业#{s['job_id']} 仍在队列未开打"
                    )
        return {
            "一致": len(issues) == 0,
            "问题": issues,
            "作业数": len(jobs),
            "开打中": len(printing),
            "纸道卡纸": bool(paper and paper["jammed"]),
            "飞行中取笔": len(flying),
        }


def list_events(limit: int = 80):
    with db() as con:
        return rows(con, "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
