import { useEffect, useState } from "react";
import { api } from "./api.js";
import DashboardView from "./DashboardView.jsx";
import HistoryView from "./HistoryView.jsx";
import PracticeView from "./PracticeView.jsx";
import TalkView from "./TalkView.jsx";

const TABS = [["talk", "Nói"], ["practice", "Ôn lỗi"], ["history", "Lịch sử"], ["dashboard", "Dashboard"]];
// Đang nói vẫn mở được Dashboard để xem số liệu trực tiếp; các mục khác thì khóa.
const WHILE_LIVE = ["talk", "dashboard"];

export default function App() {
  const [config, setConfig] = useState(null);
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState("");
  const [tab, setTab] = useState("talk");
  const [session, setSession] = useState(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    let timer;
    let stopped = false;
    const poll = async () => {
      let next = null;
      try {
        if (!config) setConfig(await api("/config"));
        next = await api("/status");
        setStatus(next);
        setOffline("");
      } catch (e) { setOffline(e.message); setStatus(null); }
      if (!stopped) timer = setTimeout(poll, next?.ready && !next.reviewing ? 8000 : 1500);
    };
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [config]);

  return (
    <>
      <header>
        <span className="brand">EngImprove</span>
        <nav aria-label="Các mục">
          {TABS.map(([id, label]) => (
            <button key={id} aria-current={tab === id ? "page" : undefined} disabled={live && !WHILE_LIVE.includes(id)} onClick={() => { setTab(id); setSession(null); }}>{label}</button>
          ))}
        </nav>
        {config && <span className="model">{config.model}</span>}
      </header>
      <main>
        {offline && <p className="note bad" role="alert">{offline}</p>}
        {config && (tab === "talk" || live) && (
          <div className="pane" hidden={tab !== "talk"}>
            <TalkView config={config} status={status} onLive={setLive} onDone={(id) => { setSession(id); setTab("history"); }} />
          </div>
        )}
        {config && tab === "dashboard" && <DashboardView />}
        {config && tab === "practice" && <PracticeView config={config} />}
        {config && tab === "history" && <HistoryView config={config} selected={session} onSelect={setSession} />}
      </main>
    </>
  );
}
