async function req(path, opts = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || res.statusText;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

export const api = {
  heads: () => req("/机头"),
  jobs: () => req("/作业"),
  locks: () => req("/独占"),
  paper: () => req("/纸道"),
  policy: () => req("/策略"),
  savePolicy: (body) => req("/策略", { method: "PUT", body: JSON.stringify(body) }),
  enqueue: (body) => req("/作业", { method: "POST", body: JSON.stringify(body) }),
  start: (id) => req(`/作业/${id}/开打`, { method: "POST" }),
  finish: (id) => req(`/作业/${id}/收口`, { method: "POST" }),
  cancel: (id) => req(`/作业/${id}/取消`, { method: "POST" }),
  requeue: (id) => req(`/作业/${id}/重排队`, { method: "POST" }),
  jam: (body) => req("/纸道/卡纸", { method: "POST", body: JSON.stringify(body) }),
  verify: () => req("/合缝"),
  events: () => req("/事记"),
  health: () => req("/健康"),
  pickPreview: (policy, headId) => {
    const qs = new URLSearchParams();
    if (policy) qs.set("policy", policy);
    if (headId) qs.set("head_id", headId);
    const q = qs.toString();
    return req(`/取笔/旁读${q ? `?${q}` : ""}`);
  },
  pickNext: (headId) =>
    req("/取笔/试验", { method: "POST", body: JSON.stringify({ head_id: headId }) }),
  pickConfirm: (token) => req(`/取笔/${encodeURIComponent(token)}/确认`, { method: "POST" }),
  pickAbort: (token) => req(`/取笔/${encodeURIComponent(token)}/杀会话`, { method: "POST" }),
  pickSessions: () => req("/取笔/会话"),
};
