/**
 * Minimal multipart/form-data parser for E2E network interception (T3).
 * Playwright's route.request().postDataBuffer() returns the raw wire bytes of
 * a fetch(FormData) request; there is no built-in helper to pull a single
 * file part back out, so this extracts it directly from the boundary-delimited
 * buffer without touching a Node image-decoding dependency.
 */
export function extractMultipartFilePart(body: Buffer, contentType: string): Buffer {
  const boundaryMatch = contentType.match(/boundary=(?:"([^"]+)"|([^;]+))/);
  if (!boundaryMatch) {
    throw new Error(`No multipart boundary found in Content-Type header: ${contentType}`);
  }
  const boundary = boundaryMatch[1] ?? boundaryMatch[2];
  const boundaryBuf = Buffer.from(`--${boundary}`);

  const parts: Buffer[] = [];
  let start = body.indexOf(boundaryBuf);
  while (start !== -1) {
    const next = body.indexOf(boundaryBuf, start + boundaryBuf.length);
    if (next === -1) break;
    parts.push(body.subarray(start + boundaryBuf.length, next));
    start = next;
  }

  for (const part of parts) {
    const headerEnd = part.indexOf("\r\n\r\n");
    if (headerEnd === -1) continue;
    const headerText = part.subarray(0, headerEnd).toString("utf-8");
    if (!/filename=/.test(headerText)) continue;

    let content = part.subarray(headerEnd + 4);
    if (content.subarray(-2).toString("utf-8") === "\r\n") {
      content = content.subarray(0, -2);
    }
    return Buffer.from(content);
  }

  throw new Error("No file part with a filename found in multipart body");
}
