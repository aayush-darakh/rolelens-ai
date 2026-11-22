type JsonBody = { kind: "ok"; value: unknown } | { kind: "too-large" | "invalid" };

export async function readJsonBody(request: Request, maxBytes: number): Promise<JsonBody> {
  if (!request.body) return { kind: "invalid" };

  const reader = request.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let bytes = 0;
  let text = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > maxBytes) {
        void reader.cancel().catch(() => {});
        return { kind: "too-large" };
      }
      text += decoder.decode(value, { stream: true });
    }
    return { kind: "ok", value: JSON.parse(text + decoder.decode()) };
  } catch {
    void reader.cancel().catch(() => {});
    return { kind: "invalid" };
  } finally {
    reader.releaseLock();
  }
}
