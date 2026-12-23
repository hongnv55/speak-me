import { useCallback, useEffect, useState } from "react";
import { api, post } from "./api.js";
import { when } from "./text.js";
import Turn from "./Turn.jsx";

export default function HistoryView({ config, selected, onSelect }) {
  const [list, setList] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const label = (id) => config.topics.find((t) => t.id === id)?.label || id;

  const load = useCallback(async () => {
    try {
      if (selected) setDetail(await api(`/sessions/${selected}`));
      else setList(await api("/sessions"));
      setError("");
    } catch (e) { setError(e.message); }
  }, [selected]);
  useEffect(() => { setDetail(null); load(); }, [load]);

  const waiting = detail?.review_status === "running" || detail?.turns.some((t) => t.explain_status === "pending");
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [waiting, load]);

  if (error && !detail) return <section className="page"><p className="note bad">{error}</p><button onClick={load}>Thử lại</button></section>;
  if (selected) {
    if (!detail) return <section className="page"><p className="soft">Đang mở…</p></section>;
    const said = detail.turns.filter((t) => t.user_text);
    const count = (kind) => said.filter((t) => t.kind === kind).length;
    const review = async () => { try { await post(`/sessions/${selected}/review`); await load(); } catch (e) { setError(e.message); } };
    const remove = async () => {
      if (!window.confirm("Xóa buổi này cùng các bản ghi âm?")) return;
      try { await api(`/sessions/${selected}`, { method: "DELETE" }); onSelect(null); } catch (e) { setError(e.message); }
    };
    return (
      <section className="page">
        <button className="link" onClick={() => onSelect(null)}>← Tất cả các buổi</button>
        <h1>{label(detail.topic)}</h1>
        <p className="lead">{when(detail.started)}. {said.length} câu, {count("error")} câu chưa đúng, {count("natural")} câu chưa hay.</p>
        <div className="bar">
          {detail.review_status === "running"
            ? <p role="status" className="soft">{detail.review_note}…</p>
            : <button className="primary" onClick={review}>{detail.review_status === "done" ? "Soát lại lần nữa" : "Soát lại buổi này"}</button>}
          <button onClick={remove} disabled={detail.review_status === "running"}>Xóa buổi</button>
        </div>
        {detail.review_status === "none" && <p className="soft">{config.reviewModel} sẽ suy nghĩ kỹ từng câu để bắt lỗi mà Alex bỏ sót. Mất vài phút, và lần đầu cần tải thêm khoảng 3 GB.</p>}
        {detail.review_status === "error" && <p className="note bad">Chưa soát được: {detail.review_note}</p>}
        {error && <p className="note bad">{error}</p>}
        <div className="notebook flat">{detail.turns.map((t) => <Turn key={t.id} turn={t} types={config.errorTypes} showReview />)}</div>
      </section>
    );
  }
  return (
    <section className="page">
      <h1>Lịch sử</h1>
      {list?.length === 0 && <p className="lead">Chưa có buổi nào. Các buổi nói sẽ tự lưu ở đây.</p>}
      <ul className="sessions">
        {list?.map((s) => (
          <li key={s.id}>
            <button onClick={() => onSelect(s.id)}>
              <strong>{label(s.topic)}</strong>
              <span>{when(s.started)}</span>
              <span>{s.said} câu</span>
              <span className="n error">{s.errors} chưa đúng</span>
              <span className="n natural">{s.naturals} chưa hay</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
