const RATE = 24000;

function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let out = "";
  for (let i = 0; i < bytes.length; i += 8192) out += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(out);
}

function toFloat(base64) {
  const raw = atob(base64);
  const view = new DataView(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) view.setUint8(i, raw.charCodeAt(i));
  const out = new Float32Array(raw.length >> 1);
  for (let i = 0; i < out.length; i++) out[i] = view.getInt16(i * 2, true) / 32768;
  return out;
}

export function micErrorText(error) {
  if (!navigator.mediaDevices) return "Trình duyệt chỉ cho dùng micro ở http://localhost hoặc https. Hãy mở đúng địa chỉ localhost.";
  if (error?.name === "NotAllowedError") return "Trình duyệt đang chặn micro. Bấm biểu tượng ổ khóa cạnh địa chỉ, cho phép Micro rồi thử lại.";
  if (error?.name === "NotFoundError") return "Không tìm thấy micro. Cắm micro hoặc tai nghe rồi thử lại, hoặc gõ chữ thay cho nói.";
  if (error?.name === "NotReadableError") return "Micro đang bị ứng dụng khác giữ. Đóng ứng dụng đó rồi thử lại.";
  return `Không mở được micro: ${error?.message || error}`;
}

/** Một cuộc nói chuyện: micro → máy chủ → loa. Báo ra ngoài qua `on(event, data)`. */
export class Talk {
  constructor(params, on) {
    this.params = params;
    this.on = on;
    this.muted = false;
    this.closed = false;
    this.responding = false;
    this.queued = false;
  }

  async start() {
    this.ctx = new AudioContext();
    await this.ctx.resume();
    await Promise.all(["mic-capture", "audio-playback"].map((n) => this.ctx.audioWorklet.addModule(`/worklets/${n}.js`)));
    this.player = new AudioWorkletNode(this.ctx, "audio-playback", { outputChannelCount: [1] });
    this.player.port.postMessage({ kind: "config", inputRate: RATE });
    this.player.connect(this.ctx.destination);
    this.player.port.onmessage = ({ data }) => {
      if (data.kind === "underrun") {
        this.queued = false;
        if (!this.responding) this.phase("listening");
      }
    };
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
    } catch (error) {
      this.on("mic", micErrorText(error)); // vẫn vào được buổi nói bằng cách gõ chữ
    }
    if (this.closed) return this.stop();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    this.ws = new WebSocket(`${scheme}://${location.host}/ws/talk?${new URLSearchParams(this.params)}`);
    this.ws.onmessage = ({ data }) => this.receive(JSON.parse(data));
    this.ws.onclose = () => {
      if (!this.closed) this.on("fatal", "Kết nối đã đóng. Các câu đã nói vẫn được lưu trong Lịch sử.");
    };
    if (this.stream) {
      this.capture = new AudioWorkletNode(this.ctx, "mic-capture", { numberOfOutputs: 0, processorOptions: { targetRate: RATE, chunkMs: 40 } });
      this.capture.port.onmessage = ({ data }) => {
        if (data instanceof ArrayBuffer) {
          if (this.ready) this.send({ type: "input_audio_buffer.append", audio: toBase64(data) });
        } else if (data.kind === "level") this.on("level", this.muted ? 0 : data.rms);
      };
      this.capture.port.postMessage({ kind: "enable", value: !this.muted });
      this.ctx.createMediaStreamSource(this.stream).connect(this.capture);
    }
  }

  phase(name) {
    this.on("phase", name);
  }

  send(event) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(event));
  }

  hush() {
    this.player.port.postMessage({ kind: "clear" });
    this.queued = false;
  }

  receive(event) {
    switch (event.type) {
      case "tutor.session":
        this.phase("thinking");
        this.on("session", event.id);
        break;
      case "session.updated":
        this.ready = true;
        break;
      case "tutor.turn":
        this.on("turn", event.turn);
        break;
      case "tutor.fatal":
        this.on("fatal", event.message);
        break;
      case "input_audio_buffer.speech_started":
        this.hush();
        this.phase("hearing");
        break;
      case "input_audio_buffer.speech_stopped":
        this.phase("thinking");
        break;
      case "conversation.item.input_audio_transcription.completed":
        if (!event.transcript?.trim() && !this.responding && !this.queued) this.phase("listening");
        break;
      case "response.created":
        this.responding = true;
        this.on("live", "");
        break;
      case "response.output_audio_transcript.delta":
        this.on("delta", event.delta);
        break;
      case "response.output_audio.delta": {
        const samples = toFloat(event.delta);
        this.queued = true;
        this.phase("speaking");
        this.player.port.postMessage({ kind: "audio", samples, key: event.item_id }, [samples.buffer]);
        break;
      }
      case "response.done":
        this.responding = false;
        if (event.response?.status === "failed") this.on("notice", "Model chưa trả lời được câu này. Bạn nói lại giúp nhé.");
        if (event.response?.status !== "cancelled" && !this.queued) this.phase("listening");
        this.on("live", "");
        break;
      case "error":
        this.on("notice", event.error?.message || "Có lỗi khi xử lý câu vừa rồi.");
        break;
      default:
    }
  }

  say(text) {
    this.hush();
    this.phase("thinking");
    this.ws?.readyState === WebSocket.OPEN && this.ws.send(`{"type":"tutor.text","text":${JSON.stringify(text)}}`);
  }

  setMuted(muted) {
    this.muted = muted;
    this.capture?.port.postMessage({ kind: "enable", value: !muted });
    // Gửi một đoạn im lặng để câu đang nói dở được chốt lại thay vì treo.
    if (muted) this.send({ type: "input_audio_buffer.append", audio: toBase64(new ArrayBuffer(RATE * 2 * 1.5)) });
  }

  stop() {
    this.closed = true;
    this.ws?.close();
    this.stream?.getTracks().forEach((t) => t.stop());
    if (this.ctx?.state !== "closed") this.ctx?.close();
  }
}
