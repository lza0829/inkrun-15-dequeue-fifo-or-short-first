import { useEffect, useState } from "react";
import { api } from "../api";

const FIFO = "FIFO";
const SHORT = "短页优先";

export default function Pick() {
  const [heads, setHeads] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [policy, setPolicy] = useState(null);
  const [headId, setHeadId] = useState("head-a");
  const [preview, setPreview] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  async function refresh(viewHead = headId) {
    const [h, j, p, pv, ss] = await Promise.all([
      api.heads(),
      api.jobs(),
      api.policy(),
      api.pickPreview(undefined, viewHead),
      api.pickSessions(),
    ]);
    setHeads(h);
    setJobs(j);
    setPolicy(p);
    setPreview(pv);
    setSessions(ss);
  }

  useEffect(() => {
    refresh().catch((e) => setErr(e.message));
    // 机头切换后按新机头本列重新旁读
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [headId]);

  async function switchPolicy(next) {
    setErr("");
    setMsg("");
    try {
      const saved = await api.savePolicy({ ...policy, pick_policy: next });
      setPolicy(saved);
      setMsg(`挑活口档已切到「${next}」`);
      await refresh();
    } catch (ex) {
      setErr(ex.message);
    }
  }

  async function previewMode(next) {
    try {
      setPreview(await api.pickPreview(next, headId));
    } catch (ex) {
      setErr(ex.message);
    }
  }

  async function tryPick() {
    setErr("");
    setMsg("");
    try {
      const r = await api.pickNext(headId);
      setMsg(
        `取笔试验（${r.口档}）：下一笔为作业#${r.作业.id}《${r.作业.title}》，机头未占、列序未动`,
      );
      await refresh();
    } catch (ex) {
      setErr(ex.message);
    }
  }

  async function confirm(token) {
    setErr("");
    setMsg("");
    try {
      const r = await api.pickConfirm(token);
      setMsg(`已确认取笔，作业#${r.作业.id} 落闩开打`);
      await refresh();
    } catch (ex) {
      setErr(ex.message);
    }
  }

  async function abort(token) {
    setErr("");
    setMsg("");
    try {
      await api.pickAbort(token);
      setMsg("取笔会话已杀，列序与占用退回取笔前");
      await refresh();
    } catch (ex) {
      setErr(ex.message);
    }
  }

  const head = heads.find((h) => h.id === headId);
  const idle = head && head.state === "空闲";
  const waiting = jobs.filter(
    (j) => (j.status === "排队" || j.status === "挂起") && j.head_id === headId,
  );
  const flying = sessions.filter((s) => s.status === "飞行中");

  return (
    <>
      <h2>挑活口 · 取笔</h2>
      <p className="lead">
        入口在开打手旁：口档只决定下一笔取谁，绝不重排队列位次。机头空闲旁读为真才允许取笔试验。
      </p>

      <div className="panel">
        <h3 style={{ marginTop: 0, fontFamily: "var(--display)" }}>挑活口档</h3>
        <div className="row">
          <button
            type="button"
            className={policy?.pick_policy === FIFO ? "" : "ghost"}
            onClick={() => switchPolicy(FIFO)}
          >
            先入先出 FIFO
          </button>
          <button
            type="button"
            className={policy?.pick_policy === SHORT ? "" : "ghost"}
            onClick={() => switchPolicy(SHORT)}
          >
            短页优先
          </button>
          <span className="lead" style={{ margin: 0 }}>
            当前口档：{policy?.pick_policy ?? "…"}
          </span>
        </div>
        <div className="row">
          <span className="lead" style={{ margin: 0 }}>旁读（不落会话）：</span>
          <button type="button" className="ghost" onClick={() => previewMode(FIFO)}>
            看 FIFO 取谁
          </button>
          <button type="button" className="ghost" onClick={() => previewMode(SHORT)}>
            看短页优先取谁
          </button>
        </div>
        {preview && (
          <table>
            <thead>
              <tr>
                <th>旁读口档</th>
                <th>候选数</th>
                <th>选中编号</th>
                <th>选中标题</th>
                <th>页</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>{preview.口档}</td>
                <td>{preview.候选数}</td>
                <td>{preview.选中 ? preview.选中.id : "—"}</td>
                <td>{preview.选中 ? preview.选中.title : "列空"}</td>
                <td>{preview.选中 ? preview.选中.pages : "—"}</td>
              </tr>
            </tbody>
          </table>
        )}
      </div>

      <div className="panel">
        <h3 style={{ marginTop: 0, fontFamily: "var(--display)" }}>取笔试验</h3>
        <div className="row">
          <label>
            机头
            <select value={headId} onChange={(e) => setHeadId(e.target.value)}>
              {heads.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name}（{h.state}）
                </option>
              ))}
            </select>
          </label>
          <button type="button" onClick={tryPick} disabled={!idle}>
            {idle ? "取下一笔" : "机头非空闲，禁取"}
          </button>
          <span className="lead" style={{ margin: 0 }}>
            本列待取 {waiting.length} 笔
          </span>
        </div>
        <table>
          <thead>
            <tr>
              <th>编号</th>
              <th>标题</th>
              <th>页</th>
              <th>入列队次</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            {waiting.map((j) => (
              <tr key={j.id}>
                <td>{j.id}</td>
                <td>{j.title}</td>
                <td>{j.pages}</td>
                <td>{j.queue_pos}</td>
                <td>{j.status}</td>
              </tr>
            ))}
            {!waiting.length && (
              <tr>
                <td colSpan={5}>本列没有排队或挂起作业</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <h3 style={{ marginTop: 0, fontFamily: "var(--display)" }}>飞行中会话</h3>
        <table>
          <thead>
            <tr>
              <th>会话</th>
              <th>口档快照</th>
              <th>机头</th>
              <th>作业</th>
              <th>状态</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {sessions.map((s) => (
              <tr key={s.token}>
                <td>{s.token.slice(0, 8)}</td>
                <td>{s.policy}</td>
                <td>{s.head_id}</td>
                <td>#{s.job_id}</td>
                <td>{s.status}</td>
                <td>
                  {s.status === "飞行中" && (
                    <>
                      <button type="button" onClick={() => confirm(s.token)}>
                        确认开打
                      </button>{" "}
                      <button type="button" className="ghost" onClick={() => abort(s.token)}>
                        杀会话
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
            {!sessions.length && (
              <tr>
                <td colSpan={6}>没有取笔会话</td>
              </tr>
            )}
          </tbody>
        </table>
        {msg && <p className="okmsg">{msg}</p>}
        {err && <p className="msg">{err}</p>}
        {flying.length > 1 && (
          <p className="msg">警告：存在 {flying.length} 个飞行中会话，合缝会报问题</p>
        )}
      </div>
    </>
  );
}
