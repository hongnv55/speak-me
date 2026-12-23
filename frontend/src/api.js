export async function api(path, options) {
  let res;
  try {
    res = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("Mất kết nối tới máy chủ. Kiểm tra cửa sổ đang chạy start.sh.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Máy chủ báo lỗi ${res.status}`);
  }
  return res.json();
}
export const post = (path) => api(path, { method: "POST" });
