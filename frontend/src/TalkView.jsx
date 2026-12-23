import { useEffect, useRef, useState } from "react";
import { Talk } from "./talk.js";
import { parseLive } from "./text.js";
import Turn, { Correction } from "./Turn.jsx";

const PHASE = {
  connecting: "Đang kết nối",
  listening: "Mời bạn nói",
  hearing: "Đang nghe bạn",
  thinking: "Alex đang nghĩ",
  speaking: "Alex đang nói",
};
const saved = () => {
  // "engimprove": khóa cũ, từ khi app còn tên EngImprove
  try { return JSON.parse(localStorage.getItem("speak-me") || localStorage.getItem("engimprove") || "{}"); } catch { return {}; }
};

function Choice({ legend, options, value, onChange }) {
  return (
    <fieldset>
      <legend>{legend}</legend>
      <div className="chips">
        {options.map((o) => (
          <label key={o.id} className={o.id === value ? "on" : ""}>
            <input type="radio" name={legend} checked={o.id === value} onChange={() => onChange(o.id)} />
            {o.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function TalkView({ config, status, onLive, onDone }) {
  const [setup, setSetup] = useState(() => ({ topic: "free", level: "normal", mode: "all", voice: "", ...saved() }));
  const [talk, setTalk] = useState(null);
  const [phase, setPhase] = useState("connecting");
  const [turns, setTurns] = useState([]);
  const [live, setLive] = useState("");
  const [note, setNote] = useState("");
  const [fatal, setFatal] = useState("");
  const [muted, setMuted] = useState(false);
  const [hasMic, setHasMic] = useState(true);
  const [text, setText] = useState("");
  const session = useRef(null);
  const meter = useRef(null);
  const end = useRef(null);

  const voice = config.voices.some((v) => v.id === setup.voice) ? setup.voice : config.voices[0].id;
  const pick = (key) => (value) => {
    const next = { ...setup, [key]: value };
    setSetup(next);
    try { localStorage.setItem("speak-me", JSON.stringify(next)); } catch { /* không lưu được cũng không sao */ }
  };

  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [turns, live, note]);
  useEffect(() => () => talk?.stop(), [talk]);

  const start = async () => {
    setTurns([]); setLive(""); setNote(""); setFatal(""); setMuted(false); setHasMic(true); setPhase("connecting");
    session.current = null;
    const next = new Talk({ ...setup, voice }, (event, data) => {
      if (event === "phase") setPhase(data);
      else if (event === "session") session.current = data;
      else if (event === "turn") {
        setTurns((old) => (old.some((t) => t.id === data.id) ? old.map((t) => (t.id === data.id ? data : t)) : [...old, data]));
        if (data.assistant_text) setLive("");
        setNote("");
      } else if (event === "live") setLive(data);
      else if (event === "delta") setLive((old) => old + data);
      else if (event === "level") meter.current?.style.setProperty("--level", Math.min(1, data * 9).toFixed(3));
      else if (event === "mic") { setHasMic(false); setNote(data); }
      else if (event === "notice") setNote(data);
      else if (event === "fatal") { setFatal(data); next.stop(); }
    });
    setTalk(next);
    onLive(true);
    try {
      await next.start();
    } catch (error) {
      setFatal(`Không khởi động được âm thanh: ${error.message}`);
      next.stop();
    }
  };

  const finish = () => {
    talk?.stop();
    setTalk(null);
    onLive(false);
    if (turns.some((t) => t.user_text)) onDone(session.current);
  };
  const submit = (e) => {
    e.preventDefault();
    if (!text.trim()) return;
    talk.say(text.trim());
    setText("");
  };

  if (!talk) {
    return (
      <section className="setup">
        <h1>Nói đi, sai đâu Alex sửa đó.</h1>
        <p className="lead">Alex nghe bạn nói tiếng Anh, đọc lại câu đúng hoặc câu hay hơn, rồi trò chuyện tiếp. Phần giải thích tiếng Việt hiện trên màn hình.</p>
        <Choice legend="Chủ đề" options={config.topics} value={setup.topic} onChange={pick("topic")} />
        <div className="row">
          <Choice legend="Độ khó" options={config.levels} value={setup.level} onChange={pick("level")} />
          <Choice legend="Mức sửa" options={config.modes} value={setup.mode} onChange={pick("mode")} />
        </div>
        <label className="field">Giọng của Alex
          <select value={voice} onChange={(e) => pick("voice")(e.target.value)}>
            {config.voices.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
          </select>
        </label>
        <button className="primary big" onClick={start} disabled={!status?.ready || status.reviewing}>Bắt đầu nói</button>
        {status && !status.ready && <Loading status={status} />}
        {status?.reviewing && <p className="soft">Đang soát lại một buổi. Xong là nói tiếp được.</p>}
        <p className="soft">Nên đeo tai nghe để micro không bắt lại tiếng của Alex.</p>
      </section>
    );
  }

  const parsed = parseLive(live);
  const pending = turns.at(-1);
  return (
    <section className="talk">
      <div className="notebook" aria-live="polite">
        {!turns.length && !live && !fatal && <p className="soft center">Alex đang chuẩn bị lời chào. Lần đầu có thể mất vài giây.</p>}
        {turns.map((turn) => {
          const isLive = live && turn === pending && !turn.assistant_text;
          return isLive ? (
            <article className="turn" key={turn.id}>
              <Correction user={turn.user_text} better={parsed.better} kind={parsed.kind} audio={turn.audio} />
              {parsed.reply && <p className="alex" lang="en">{parsed.reply}</p>}
            </article>
          ) : <Turn key={turn.id} turn={turn} types={config.errorTypes} />;
        })}
        {live && (!pending || pending.assistant_text) && <article className="turn"><p className="alex" lang="en">{live}</p></article>}
        {note && <p className="note" role="status">{note}</p>}
        {fatal && <p className="note bad" role="alert">{fatal}</p>}
        <div ref={end} />
      </div>
      <div className="dock">
        {fatal ? (
          <div className="controls"><button className="primary" onClick={start}>Kết nối lại</button><button onClick={finish}>Đóng</button></div>
        ) : (
          <>
            <div className={`state ${phase}`} ref={meter}>
              <span className="mouth" aria-hidden="true"><i /><i /><i /><i /><i /></span>
              <strong>{muted && phase === "listening" ? "Micro đang tắt" : PHASE[phase]}</strong>
            </div>
            <form onSubmit={submit}>
              <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Hoặc gõ tiếng Anh" aria-label="Gõ câu tiếng Anh" lang="en" maxLength={500} />
              <button disabled={!text.trim() || phase === "connecting"}>Gửi</button>
            </form>
            <div className="controls">
              {hasMic && <button aria-pressed={muted} onClick={() => { talk.setMuted(!muted); setMuted(!muted); }}>{muted ? "Bật micro" : "Tắt micro"}</button>}
              <button className="primary" onClick={finish}>Kết thúc</button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function Loading({ status }) {
  const parts = [["stt", "Tai nghe (Parakeet)"], ["llm", "Bộ não (LLM)"], ["voice", "Giọng nói (Kokoro)"]];
  return (
    <div className="loading" role="status">
      <p>Đang nạp model vào bộ nhớ.</p>
      <ul>{parts.map(([key, label]) => <li key={key} className={status.parts[key] ? "ok" : ""}>{label}: {status.parts[key] ? "sẵn sàng" : "đang nạp"}</li>)}</ul>
      {status.error && <p className="bad">Không nạp được Parakeet: {status.error}</p>}
    </div>
  );
}
