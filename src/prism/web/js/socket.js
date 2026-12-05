const FIRST_RETRY_MS = 1000;
const LAST_RETRY_MS = 10000;

export function connect(path, { onMessage, onStatus = () => {} }) {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const url = `${scheme}://${location.host}${path}`;
  let socket;
  let retryIn = FIRST_RETRY_MS;
  let retryTimer;
  let closedByUs = false;

  function open() {
    onStatus("connecting");
    socket = new WebSocket(url);
    socket.binaryType = "arraybuffer";
    socket.addEventListener("open", () => {
      retryIn = FIRST_RETRY_MS;
      onStatus("open");
    });
    socket.addEventListener("message", (event) => {
      if (typeof event.data !== "string") return;
      let message;
      try {
        message = JSON.parse(event.data);
      } catch {
        return;
      }
      onMessage(message);
    });
    socket.addEventListener("close", () => {
      if (closedByUs) return;
      onStatus("closed");
      retryTimer = setTimeout(open, retryIn);
      retryIn = Math.min(retryIn * 2, LAST_RETRY_MS);
    });
  }

  open();

  return {
    send(data) {
      if (socket.readyState !== WebSocket.OPEN) return false;
      const binary = data instanceof ArrayBuffer || ArrayBuffer.isView(data);
      socket.send(binary || typeof data === "string" ? data : JSON.stringify(data));
      return true;
    },
    close() {
      closedByUs = true;
      clearTimeout(retryTimer);
      socket.close();
    },
  };
}
