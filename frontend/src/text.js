const norm = (w) => w.toLowerCase().replace(/’/g, "'").replace(/[^\p{L}\p{N}']/gu, "");

/** So sánh từng từ, trả về hai danh sách {text, changed} cho câu gốc và câu sửa. */
export function diffWords(before, after) {
  const a = before.split(/\s+/).filter(Boolean);
  const b = after.split(/\s+/).filter(Boolean);
  const x = a.map(norm);
  const y = b.map(norm);
  const lcs = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lcs[i][j] = x[i] === y[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const left = [];
  const right = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && x[i] === y[j]) {
      left.push({ text: a[i++], changed: false });
      right.push({ text: b[j++], changed: false });
    } else if (j >= b.length || (i < a.length && lcs[i + 1][j] >= lcs[i][j + 1])) {
      left.push({ text: a[i], changed: x[i++] !== "" });
    } else {
      right.push({ text: b[j], changed: y[j++] !== "" });
    }
  }
  return [left, right];
}

/** Tách câu sửa khi câu trả lời còn đang chạy, để hiện ngay lúc loa bắt đầu đọc. */
export function parseLive(text) {
  const m = text.match(/^\W*(quick\s+fix|more\s+natural)\s*[:,–-]?\s*(["“”]?)([\s\S]*)$/i);
  if (!m) return { kind: null, better: "", reply: text };
  const kind = /^quick/i.test(m[1]) ? "error" : "natural";
  if (!m[2]) return { kind, better: m[3], reply: "" };
  const end = m[3].search(/["“”]/);
  return end < 0
    ? { kind, better: m[3], reply: "" }
    : { kind, better: m[3].slice(0, end), reply: m[3].slice(end + 1).trim() };
}

export const when = (seconds) =>
  new Date(seconds * 1000).toLocaleString("vi-VN", { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
