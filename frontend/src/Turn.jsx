import { diffWords } from "./text.js";

const Words = ({ words, mark: Mark }) =>
  words.map((w, i) => (
    <span key={i}>
      {w.changed ? <Mark>{w.text}</Mark> : w.text}{" "}
    </span>
  ));

export const KIND = { error: "Chưa đúng", natural: "Chưa hay" };

/** Câu của người học với nét bút sửa: từ sai gạch đi, câu đúng viết ngay bên dưới. */
export function Correction({ user, better, kind, audio }) {
  const [left, right] = better ? diffWords(user, better) : [[{ text: user, changed: false }], []];
  return (
    <div className={`fix ${better ? kind : "clean"}`}>
      <p className="said" lang="en">
        <Words words={left} mark="del" />
        {audio && <PlayButton name={audio} />}
      </p>
      {better && (
        <p className="better" lang="en">
          <span className="tag" lang="vi">{KIND[kind]}</span>
          <Words words={right} mark="ins" />
        </p>
      )}
    </div>
  );
}

function PlayButton({ name }) {
  return (
    <button className="play" title="Nghe lại giọng bạn" aria-label="Nghe lại giọng bạn" onClick={() => new Audio(`/api/audio/${name}`).play()}>
      <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor" /></svg>
    </button>
  );
}

export function Explain({ items, types }) {
  if (!items?.length) return null;
  return (
    <ul className="explain">
      {items.map((it, i) => (
        <li key={i}>
          <span lang="en" className="pair">
            {it.original && <del>{it.original}</del>} <ins>{it.corrected}</ins>
          </span>
          <span className="type">{types?.[it.type] || it.type}</span>
          <p>{it.explanation_vi}</p>
        </li>
      ))}
    </ul>
  );
}

export default function Turn({ turn, types, showReview }) {
  const review = showReview && turn.review;
  return (
    <article className="turn">
      {turn.user_text && <Correction user={turn.user_text} better={turn.better} kind={turn.kind} audio={turn.audio} />}
      {turn.kind && turn.explain_status === "pending" && <p className="soft">Đang viết giải thích…</p>}
      {turn.kind && turn.explain_status === "error" && <p className="soft">Chưa giải thích được câu này.</p>}
      <Explain items={turn.explain} types={types} />
      {review && (
        <div className="review">
          <strong>Soát lại: {review.verdict === "ok" ? "câu này ổn" : KIND[review.verdict].toLowerCase()}</strong>
          {review.verdict !== "ok" && <p lang="en" className="en">{review.better}</p>}
          {review.verdict !== "ok" && <Explain items={review.items} types={types} />}
        </div>
      )}
      {turn.reply && <p className="alex" lang="en">{turn.reply}</p>}
    </article>
  );
}
