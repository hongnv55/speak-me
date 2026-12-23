import { useEffect, useMemo, useState } from "react";
import { api, post } from "./api.js";
import { Correction, Explain } from "./Turn.jsx";

export default function PracticeView({ config }) {
  const [all, setAll] = useState(null);
  const [type, setType] = useState("");
  const [done, setDone] = useState(false);
  const [open, setOpen] = useState({});
  const [error, setError] = useState("");
  useEffect(() => { api("/mistakes").then(setAll, (e) => setError(e.message)); }, []);

  const typesOf = (t) => [...new Set((t.explain || []).map((i) => i.type))];
  const active = useMemo(() => (all || []).filter((t) => !t.mastered), [all]);
  const counts = useMemo(() => {
    const out = {};
    active.forEach((t) => typesOf(t).forEach((k) => { out[k] = (out[k] || 0) + 1; }));
    return Object.entries(out).sort((a, b) => b[1] - a[1]);
  }, [active]);
  const shown = (all || []).filter((t) => Boolean(t.mastered) === done && (!type || typesOf(t).includes(type)));
  const mark = async (t) => {
    try {
      const next = await post(`/turns/${t.id}/mastered/${t.mastered ? 0 : 1}`);
      setAll((old) => old.map((x) => (x.id === t.id ? next : x)));
    } catch (e) { setError(e.message); }
  };

  return (
    <section className="page">
      <h1>Ôn lỗi</h1>
      <p className="lead">Đọc câu bạn từng nói, tự sửa thành tiếng, rồi mới xem đáp án.</p>
      {error && <p className="note bad">{error}</p>}
      {all?.length === 0 && <p className="soft">Chưa có lỗi nào. Nói vài câu với Alex trước nhé.</p>}
      {all?.length > 0 && (
        <>
          <div className="chips">
            <button className={!type ? "on" : ""} onClick={() => setType("")}>Tất cả</button>
            {counts.map(([k, n]) => <button key={k} className={type === k ? "on" : ""} onClick={() => setType(k)}>{config.errorTypes[k] || k} ({n})</button>)}
          </div>
          <label className="check"><input type="checkbox" checked={done} onChange={(e) => { setDone(e.target.checked); setType(""); }} /> Xem các câu đã nhớ</label>
          {!shown.length && <p className="soft">{done ? "Chưa đánh dấu câu nào là đã nhớ." : "Không còn câu nào ở mục này."}</p>}
          <div className="cards">
            {shown.map((t) => (
              <article key={t.id} className="card">
                {open[t.id] ? (
                  <>
                    <Correction user={t.user_text} better={t.better} kind={t.kind} audio={t.audio} />
                    <Explain items={t.explain} types={config.errorTypes} />
                  </>
                ) : <p className="said" lang="en">{t.user_text}</p>}
                <div className="bar">
                  <button onClick={() => setOpen({ ...open, [t.id]: !open[t.id] })}>{open[t.id] ? "Che đáp án" : "Xem đáp án"}</button>
                  {(open[t.id] || done) && <button onClick={() => mark(t)}>{t.mastered ? "Ôn lại câu này" : "Đã nhớ"}</button>}
                </div>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
