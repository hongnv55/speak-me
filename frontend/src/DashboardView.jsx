import { useEffect, useState } from "react";
import { api } from "./api.js";

const STAGES = [
  ["silence_ms", "Chờ im lặng", "s0"],
  ["stt_ms", "Nghe (Parakeet)", "s1"],
  ["think_ms", "Nghĩ câu đầu (LLM)", "s2"],
  ["voice_ms", "Cất giọng (Kokoro)", "s3"],
];
const nf = (v, d = 1) => v.toLocaleString("vi-VN", { maximumFractionDigits: d });
const sec = (ms) => (ms == null ? "–" : `${nf(ms / 1000, ms < 1000 ? 2 : 1)} giây`);
const num = (v, unit = "", d = 1) => (v == null ? "–" : `${nf(v, d)}${unit}`);
const gb = (mb) => (mb == null ? "–" : `${nf(mb / 1024)} GB`);
const clock = (s) => new Date(s * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });

export default function DashboardView() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let timer;
    let stopped = false;
    const poll = async () => {
      try { setData(await api("/dashboard")); setError(""); } catch (e) { setError(e.message); }
      if (!stopped) timer = setTimeout(poll, 2500);
    };
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, []);

  if (!data) return <section className="page wide"><p className={error ? "note bad" : "soft"}>{error || "Đang đọc số liệu…"}</p></section>;
  const { recent, system, processes: proc, llm, setup, parts, explain, compact } = data;
  const clear = async () => {
    if (!window.confirm("Xóa số liệu đo? Lịch sử nói và lỗi vẫn được giữ.")) return;
    try { await api("/dashboard", { method: "DELETE" }); setData(await api("/dashboard")); } catch (e) { setError(e.message); }
  };

  return (
    <section className="page wide">
      <h1>Dashboard</h1>
      <p className="lead">{recent.turns ? `Số giữa (trung vị) của ${recent.turns} lượt gần nhất với ${data.model}.` : `Chưa có lượt nói nào với ${data.model} được đo. Nói vài câu với Alex, số liệu sẽ hiện ở đây.`}</p>
      {error && <p className="note bad">{error}</p>}

      <dl className="tiles">
        <Tile label="Chờ Alex cất tiếng" value={sec(recent.wait_ms)} hint={recent.wait_slow_ms ? `Lượt chậm: ${sec(recent.wait_slow_ms)}` : "Tính từ lúc bạn ngừng nói"} />
        <Tile label="Tốc độ viết của LLM" value={num(recent.tps)} unit={recent.tps ? "token/giây" : ""} hint={recent.tps ? (recent.tps >= 8 ? "Đủ nhanh để trò chuyện" : "Hơi chậm để trò chuyện") : "Chưa đo"} />
        <Tile label="RAM còn trống" value={gb(system.ram_free_mb)} hint={`Trên tổng ${gb(system.ram_total_mb)}${system.swap_mb > 200 ? `, đang dùng ${gb(system.swap_mb)} swap` : ""}`} />
        <Tile label="Tải CPU" value={num(system.load)} hint={`Trên ${system.threads} luồng, trung bình 1 phút`} />
      </dl>

      {data.turns.length > 0 && <Waits turns={data.turns} />}

      <h2>Các thành phần</h2>
      <div className="parts">
        <Part name="Bắt tiếng nói" by="Silero VAD, Smart Turn" ok={parts.voice} note="Chạy chung tiến trình với Kokoro" rows={[
          ["Chờ im lặng", sec(setup.silence_ms)],
          ["Độ nhạy micro", setup.vad_threshold],
          ["Câu nói của bạn", recent.speech_s ? `${num(recent.speech_s)} giây` : "–"],
          ["Lượt bị ngắt lời", recent.turns ? `${recent.interrupted}/${recent.turns}` : "–"],
        ]} />
        <Part name="Nghe" by="Parakeet v3 INT8" ok={parts.stt} proc={proc.app} note="Tính cả máy chủ web" rows={[
          ["Chép một câu", sec(recent.stt_ms)],
          ["So với thời gian nói", recent.stt_speed ? `nhanh gấp ${num(recent.stt_speed)} lần` : "–"],
          ["Dung lượng model", setup.stt_mb ? `${setup.stt_mb} MB` : "–"],
          ["Luồng CPU", setup.stt_threads],
        ]} />
        <Part name="Nghĩ và sửa lỗi" by={data.model} ok={parts.llm} busy={llm?.busy} proc={proc.llm} rows={[
          ["Đọc câu hỏi", sec(recent.prompt_ms)],
          ["Độ dài câu trả lời", recent.out_tokens ? `${num(recent.out_tokens, " token", 0)}` : "–"],
          ["Ngữ cảnh đã dùng", llm?.ctx ? `${num(llm.ctx_used, "", 0)} / ${num(llm.ctx, "", 0)} token` : "–"],
          ["Tự tóm tắt", !compact.at ? "Đang tắt" : compact.running ? "Đang tóm tắt" : compact.last ? `${compact.count} lần, gần nhất ${num(compact.last.before, "", 0)} còn ${num(compact.last.after, "", 0)} token` : `Khi đạt ${compact.at}%`],
          ["Prompt dùng lại", recent.cache_pct != null ? `${recent.cache_pct}%` : "–"],
          ["Giải thích tiếng Việt", explain.count ? `${sec(explain.ms)}${explain.waiting ? `, ${explain.waiting} câu đang chờ` : ""}` : "–"],
          ["Luồng CPU", setup.llm_threads],
          ["Kiểu nén", llm?.quant || "–"],
          ["File", llm?.file ? `${llm.file}${llm.size_mb ? ` (${gb(llm.size_mb)})` : ""}` : "–"],
        ]} />
        <Part name="Đọc thành tiếng" by="Kokoro-82M" ok={parts.voice} proc={proc.voice} rows={[
          ["Tạo câu đầu tiên", sec(recent.voice_ms)],
          ["Độ dài lời đáp", recent.reply_s ? `${num(recent.reply_s)} giây` : "–"],
          ["Giọng", setup.accent],
          ["Tốc độ đọc", `${setup.speed}x`],
          ["Luồng CPU", setup.tts_threads],
        ]} />
      </div>
      {compact.notes && <details className="gap"><summary>Alex đang nhớ gì từ phần đầu cuộc trò chuyện</summary><p className="en" lang="en">{compact.notes}</p></details>}
      {proc.review && <p className="soft">Model soát lại đang chạy, dùng {gb(proc.review.ram_mb)} RAM.</p>}

      {data.models.length > 1 && (
        <>
          <h2>So sánh model</h2>
          <div className="scroll"><table>
            <thead><tr><th>Model</th><th>Số lượt</th><th>Chờ cất tiếng</th><th>Lượt chậm</th><th>Nghĩ câu đầu</th><th>Token/giây</th></tr></thead>
            <tbody>{data.models.map((m) => <tr key={m.model}><th>{m.model}</th><td>{m.turns}</td><td>{sec(m.wait_ms)}</td><td>{sec(m.wait_slow_ms)}</td><td>{sec(m.think_ms)}</td><td>{num(m.tps)}</td></tr>)}</tbody>
          </table></div>
        </>
      )}

      <h2>Máy này</h2>
      <p className="soft">{system.cpu || "Không đọc được tên CPU"}{llm?.build ? `. llama.cpp ${llm.build}` : ""}</p>
      {data.turns.length > 0 && <button className="gap" onClick={clear}>Xóa số liệu đo</button>}
    </section>
  );
}

function Tile({ label, value, unit, hint }) {
  return <div><dt>{label}</dt><dd><strong>{value}</strong> {unit}</dd><dd className="soft">{hint}</dd></div>;
}

function Part({ name, by, ok, busy, proc, note, rows }) {
  return (
    <article className="part">
      <header><h3>{name}</h3><span className={ok ? "ok" : "off"}>{ok ? (busy ? "Đang xử lý" : "Sẵn sàng") : "Chưa chạy"}</span></header>
      <p className="soft">{by}</p>
      <dl>
        {proc && <><dt>RAM</dt><dd>{gb(proc.ram_mb)}</dd><dt>CPU đang dùng</dt><dd>{proc.cores == null ? "–" : `${nf(proc.cores)} luồng`}</dd></>}
        {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      {note && <p className="soft small">{note}</p>}
    </article>
  );
}

function Waits({ turns }) {
  const [active, setActive] = useState(null);
  const [table, setTable] = useState(false);
  const top = Math.max(...turns.map((t) => t.wait_ms), 1000) / 1000;
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find((s) => top / s <= 5) || 200;
  const max = Math.ceil(top / step) * step;
  const ticks = Array.from({ length: Math.round(max / step) + 1 }, (_, i) => i * step);
  const shown = turns.find((t) => t.id === active);
  return (
    <section className="viz">
      <header>
        <h2>Bạn chờ Alex bao lâu, và chờ ở khâu nào</h2>
        <button onClick={() => setTable(!table)}>{table ? "Xem biểu đồ" : "Xem bảng"}</button>
      </header>
      {table ? (
        <div className="scroll"><table>
          <thead><tr><th>Lúc</th><th>Model</th>{STAGES.map(([k, l]) => <th key={k}>{l}</th>)}<th>Tổng</th><th>Token/giây</th></tr></thead>
          <tbody>{[...turns].reverse().map((t) => <tr key={t.id}><td>{clock(t.created)}</td><td>{t.model}</td>{STAGES.map(([k]) => <td key={k}>{sec(t[k])}</td>)}<td>{sec(t.wait_ms)}</td><td>{num(t.tps)}</td></tr>)}</tbody>
        </table></div>
      ) : (
        <>
          <ul className="legend">{STAGES.map(([k, l, c]) => <li key={k}><i className={c} />{l}</li>)}</ul>
          <div className="plot" onMouseLeave={() => setActive(null)}>
            <div className="grid" aria-hidden="true">{ticks.map((t) => <span key={t} style={{ bottom: `${(t / max) * 100}%` }}><b>{nf(t)}</b></span>)}</div>
            <div className="bars">
              {turns.map((t) => (
                <button key={t.id} className={`col${t.id === active ? " on" : ""}`} onMouseEnter={() => setActive(t.id)} onFocus={() => setActive(t.id)} onBlur={() => setActive(null)}
                  aria-label={`${clock(t.created)}: chờ ${sec(t.wait_ms)}. ${STAGES.map(([k, l]) => `${l} ${sec(t[k])}`).join(", ")}`}>
                  <span className="stack" style={{ height: `${(t.wait_ms / 1000 / max) * 100}%` }}>
                    {[...STAGES].reverse().map(([k, , c]) => t[k] > 0 && <i key={k} className={c} style={{ flexGrow: t[k] }} />)}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <p className="readout" aria-live="off">
            {shown
              ? <><strong>{clock(shown.created)}: {sec(shown.wait_ms)}</strong>{STAGES.map(([k, l, c]) => <span key={k}><i className={c} />{l} {sec(shown[k])}</span>)}{shown.typed && <span>Câu gõ chữ</span>}</>
              : <span>{turns.length} lượt gần nhất, mới nhất ở bên phải. Đơn vị: giây. Rê chuột vào cột để xem chi tiết.</span>}
          </p>
        </>
      )}
    </section>
  );
}
