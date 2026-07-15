import { useState, useRef, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";

/** Normalized rectangle fractions in [0, 1] image space (server redaction). */
export interface NormalizedRedactionRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface RedactionConfirmMeta {
  usedRedaction: boolean;
  /** Source file before client burn — required for server-side redaction. */
  sourceFile?: File | null;
  /** Normalized rectangles for server burn; empty when unused. */
  rectangles?: NormalizedRedactionRect[];
}

interface ImageRedactionEditorProps {
  onRedactedFile: (file: File, meta?: RedactionConfirmMeta) => void;
  onCancel: () => void;
  initialImage?: File | null;
  /**
   * When true, open getUserMedia once after mount/update.
   * Only used after an explicit user action (Smart Draft "Take photo").
   * Parent should clear the flag via onAutoStartWebcamHandled.
   */
  autoStartWebcam?: boolean;
  onAutoStartWebcamHandled?: () => void;
  /**
   * Fail-closed student-card / ID path: hide unredacted "Use this image" and
   * require at least one drawn rectangle before confirm.
   */
  requireRedaction?: boolean;
  /** Optional prominent privacy notice above the editor. */
  privacyWarning?: { title: string; body: string } | null;
}

interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

function toNormalizedRects(
  rects: Rect[],
  displayW: number,
  displayH: number,
): NormalizedRedactionRect[] {
  if (displayW <= 0 || displayH <= 0) return [];
  return rects
    .map((r) => ({
      x: Math.max(0, Math.min(1, r.x / displayW)),
      y: Math.max(0, Math.min(1, r.y / displayH)),
      w: Math.max(0, Math.min(1, r.w / displayW)),
      h: Math.max(0, Math.min(1, r.h / displayH)),
    }))
    .filter((r) => r.w > 0 && r.h > 0 && r.x + r.w <= 1.000001 && r.y + r.h <= 1.000001);
}

const MAX_CANVAS_W = 600;
const MAX_CANVAS_H = 500;

export function ImageRedactionEditor({
  onRedactedFile,
  onCancel,
  initialImage,
  autoStartWebcam = false,
  onAutoStartWebcamHandled,
  requireRedaction = false,
  privacyWarning = null,
}: ImageRedactionEditorProps) {
  const { t } = useTranslation();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const imageRef = useRef<HTMLImageElement | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [mode, setMode] = useState<"select" | "webcam" | "redact" | "done">(
    initialImage ? "redact" : "select",
  );
  const [originalFile, setOriginalFile] = useState<File | null>(
    initialImage ?? null,
  );
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [rectangles, setRectangles] = useState<Rect[]>([]);
  const [isDrawing, setIsDrawing] = useState(false);
  const [startPoint, setStartPoint] = useState<{ x: number; y: number } | null>(
    null,
  );
  const [currentRect, setCurrentRect] = useState<Rect | null>(null);
  const [naturalSize, setNaturalSize] = useState({ w: 0, h: 0 });
  const [canvasSize, setCanvasSize] = useState({ width: 0, height: 0 });
  const [redactedFile, setRedactedFile] = useState<File | null>(null);
  /** Normalized rects captured at export time for server-side student-card redaction. */
  const [pendingNormalizedRects, setPendingNormalizedRects] = useState<
    NormalizedRedactionRect[]
  >([]);
  /** True when the parent already received the confirmed file (zero-rect one-click path). */
  const [alreadyConfirmed, setAlreadyConfirmed] = useState(false);
  const [webcamError, setWebcamError] = useState<string | null>(null);
  const [redactionRequiredError, setRedactionRequiredError] = useState(false);

  const hasWebcamSupport =
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function";

  /** Stop all tracks on the active MediaStream, if any. */
  const stopWebcamStream = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  /** Component unmount: make sure the camera light never stays on. */
  useEffect(() => {
    return () => {
      stopWebcamStream();
    };
  }, [stopWebcamStream]);

  /** Open the webcam and start a live preview. Uses generic { video: true } only. */
  const handleOpenWebcam = useCallback(async () => {
    setWebcamError(null);
    if (
      typeof navigator === "undefined" ||
      typeof navigator.mediaDevices?.getUserMedia !== "function"
    ) {
      setWebcamError(t("createPost.step2.webcam.unavailableNote"));
      setMode("select");
      return;
    }
    try {
      // Device-neutral: any browser-approved camera. No facingMode/environment force.
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      streamRef.current = stream;
      setMode("webcam");
      // Video element is rendered once mode flips; attach the stream on next tick.
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      });
    } catch {
      stopWebcamStream();
      setWebcamError(t("createPost.step2.webcam.permissionDenied"));
      setMode("select");
    }
  }, [stopWebcamStream, t]);

  /** Explicit parent request (Smart Draft "Take photo") — never on mere mount without the flag. */
  const autoStartRef = useRef(false);
  useEffect(() => {
    if (!autoStartWebcam) {
      autoStartRef.current = false;
      return;
    }
    if (autoStartRef.current) return;
    autoStartRef.current = true;
    let cancelled = false;
    void handleOpenWebcam().finally(() => {
      if (!cancelled) onAutoStartWebcamHandled?.();
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- edge-trigger on flag only
  }, [autoStartWebcam]);

  /** Cancel the live webcam preview without capturing. */
  const handleCancelWebcam = useCallback(() => {
    stopWebcamStream();
    setMode("select");
  }, [stopWebcamStream]);

  /** Capture the current video frame into a File, then hand off to the redaction editor. */
  const handleCaptureFrame = useCallback(() => {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0) return;

    const captureCanvas = document.createElement("canvas");
    captureCanvas.width = video.videoWidth;
    captureCanvas.height = video.videoHeight;
    const ctx = captureCanvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, captureCanvas.width, captureCanvas.height);

    captureCanvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], "webcam-capture.png", {
          type: "image/png",
        });
        stopWebcamStream();
        setOriginalFile(file);
        setRectangles([]);
        setRedactedFile(null);
        setAlreadyConfirmed(false);
        setMode("redact");
        if (!requireRedaction) {
          onRedactedFile(file, {
            usedRedaction: false,
            sourceFile: file,
            rectangles: [],
          });
        }
      },
      "image/png",
      1.0,
    );
  }, [onRedactedFile, requireRedaction, stopWebcamStream]);

  /** Calculate display size that fits within max bounds while maintaining aspect ratio. */
  const calcDisplaySize = useCallback(
    (natW: number, natH: number): { width: number; height: number } => {
      let w = natW;
      let h = natH;
      if (w > MAX_CANVAS_W) {
        h = h * (MAX_CANVAS_W / w);
        w = MAX_CANVAS_W;
      }
      if (h > MAX_CANVAS_H) {
        w = w * (MAX_CANVAS_H / h);
        h = MAX_CANVAS_H;
      }
      return { width: Math.round(w), height: Math.round(h) };
    },
    [],
  );

  /** Draw image + all black rectangles onto the canvas. */
  const redrawCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    const img = imageRef.current;
    if (!canvas || !img) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Clear and draw the image scaled to canvas dimensions
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

    // Draw all committed rectangles in solid black
    ctx.fillStyle = "#000000";
    for (const rect of rectangles) {
      ctx.fillRect(rect.x, rect.y, rect.w, rect.h);
    }

    // Draw the current rectangle being dragged (if any)
    if (currentRect) {
      ctx.fillStyle = "#000000";
      ctx.fillRect(currentRect.x, currentRect.y, currentRect.w, currentRect.h);
    }
  }, [rectangles, currentRect]);

  /** Load image file into memory and onto canvas. */
  useEffect(() => {
    if (!originalFile) return;

    const url = URL.createObjectURL(originalFile);
    setImageUrl(url);

    const img = new Image();
    img.onload = () => {
      const natW = img.naturalWidth;
      const natH = img.naturalHeight;
      setNaturalSize({ w: natW, h: natH });

      const display = calcDisplaySize(natW, natH);
      setCanvasSize(display);
      imageRef.current = img;

      // Canvas will be drawn on next render via the redraw effect
    };

    img.src = url;

    return () => {
      URL.revokeObjectURL(url);
    };
  }, [originalFile, calcDisplaySize]);

  /** Redraw canvas whenever dimensions or rectangles change. */
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !imageRef.current || canvasSize.width === 0) return;
    redrawCanvas();
  }, [canvasSize, redrawCanvas]);

  /**
   * Get pointer position in canvas bitmap coordinate space.
   *
   * The canvas is styled `w-full` and stretches to its container width
   * (capped only by a max-width), so its CSS-rendered box size frequently
   * differs from its `width`/`height` bitmap attributes. getBoundingClientRect
   * reports the CSS box, but fillRect draws in bitmap space — without this
   * scale correction, drawn rectangles land at the wrong position (and, for
   * any point beyond the bitmap's own width/height, entirely off-canvas,
   * silently skipping the redaction).
   */
  const getCanvasPos = useCallback(
    (e: React.PointerEvent): { x: number; y: number } => {
      const canvas = canvasRef.current;
      if (!canvas) return { x: 0, y: 0 };
      const rect = canvas.getBoundingClientRect();
      const scaleX = canvas.width / rect.width;
      const scaleY = canvas.height / rect.height;
      return {
        x: (e.clientX - rect.left) * scaleX,
        y: (e.clientY - rect.top) * scaleY,
      };
    },
    [],
  );

  const handlePointerDown = useCallback(
    (e: React.PointerEvent) => {
      if (mode !== "redact") return;
      // Prevent default to avoid scrolling on touch
      e.preventDefault();
      const pos = getCanvasPos(e);
      setIsDrawing(true);
      setStartPoint(pos);
      setCurrentRect({ x: pos.x, y: pos.y, w: 0, h: 0 });
      (e.target as HTMLCanvasElement).setPointerCapture(e.pointerId);
    },
    [mode, getCanvasPos],
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent) => {
      if (!isDrawing || !startPoint) return;
      e.preventDefault();
      const pos = getCanvasPos(e);
      const x = Math.min(startPoint.x, pos.x);
      const y = Math.min(startPoint.y, pos.y);
      const w = Math.abs(pos.x - startPoint.x);
      const h = Math.abs(pos.y - startPoint.y);
      setCurrentRect({ x, y, w, h });
    },
    [isDrawing, startPoint, getCanvasPos],
  );

  const handlePointerUp = useCallback(
    (e: React.PointerEvent) => {
      if (!isDrawing || !currentRect) return;
      e.preventDefault();
      // Only commit rectangle if it has meaningful size (> 2px in both dimensions)
      if (currentRect.w > 2 && currentRect.h > 2) {
        setRectangles((prev) => [...prev, currentRect]);
      }
      setIsDrawing(false);
      setStartPoint(null);
      setCurrentRect(null);
    },
    [isDrawing, currentRect],
  );

  /**
   * Rasterize the current canvas image (optionally burning redaction rectangles).
   * Always re-encodes as PNG so EXIF/metadata from the original file is stripped.
   * When `confirmImmediately` is true, hand the file to the parent in one action
   * (zero-rectangle "Use this image" path). Otherwise enter the done/confirm step.
   */
  const exportRasterizedImage = useCallback(
    (opts?: { confirmImmediately?: boolean }) => {
      const img = imageRef.current;
      const canvas = canvasRef.current;
      if (!img || !canvas) return;

      const displayW = canvas.width;
      const displayH = canvas.height;
      const scaleX = naturalSize.w / displayW;
      const scaleY = naturalSize.h / displayH;

      // Create off-screen canvas at full original resolution
      const exportCanvas = document.createElement("canvas");
      exportCanvas.width = naturalSize.w;
      exportCanvas.height = naturalSize.h;
      const ctx = exportCanvas.getContext("2d");
      if (!ctx) return;

      // Draw full-resolution image
      ctx.drawImage(img, 0, 0, naturalSize.w, naturalSize.h);

      // Burn black rectangles at full resolution (no-op when none drawn)
      ctx.fillStyle = "#000000";
      for (const rect of rectangles) {
        ctx.fillRect(
          rect.x * scaleX,
          rect.y * scaleY,
          rect.w * scaleX,
          rect.h * scaleY,
        );
      }

      const normalized =
        rectangles.length > 0
          ? toNormalizedRects(rectangles, displayW, displayH)
          : [];

      // Export as PNG blob (metadata-stripped re-encode) for local preview / ordinary upload.
      exportCanvas.toBlob(
        (blob) => {
          if (!blob) return;
          const name =
            (originalFile?.name || "image").replace(/\.[^.]+$/, "") + ".png";
          const file = new File([blob], name, { type: "image/png" });
          setPendingNormalizedRects(normalized);
          if (opts?.confirmImmediately) {
            // Zero-rectangle path: one explicit primary action confirms the photo.
            setRedactedFile(file);
            setAlreadyConfirmed(true);
            setMode("done");
            onRedactedFile(file, {
              usedRedaction: false,
              sourceFile: originalFile,
              rectangles: [],
            });
            return;
          }
          setAlreadyConfirmed(false);
          setRedactedFile(file);
          setMode("done");
        },
        "image/png",
        1.0,
      );
    },
    [rectangles, naturalSize, originalFile, onRedactedFile],
  );

  /** Apply drawn redaction rectangles, then require an explicit "use" confirm. */
  const handleApplyRedaction = useCallback(() => {
    if (requireRedaction && rectangles.length === 0) {
      setRedactionRequiredError(true);
      return;
    }
    setRedactionRequiredError(false);
    exportRasterizedImage({ confirmImmediately: false });
  }, [exportRasterizedImage, rectangles.length, requireRedaction]);

  /** Zero-rectangle primary action: rasterize + confirm in one explicit click. */
  const handleUseImageWithoutRedaction = useCallback(() => {
    // Fail-closed: never present unredacted confirm as a public-sharing path for IDs.
    if (requireRedaction) {
      setRedactionRequiredError(true);
      return;
    }
    setRedactionRequiredError(false);
    exportRasterizedImage({ confirmImmediately: true });
  }, [exportRasterizedImage, requireRedaction]);

  /** Select a new image file. Replacing a capture stops any lingering tracks first. */
  const handleFileSelect = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      stopWebcamStream();
      setOriginalFile(file);
      setRectangles([]);
      setPendingNormalizedRects([]);
      setRedactedFile(null);
      setAlreadyConfirmed(false);
      setMode("redact");

      // Ordinary photos become form-owned as soon as the user chooses them.
      // The editor remains open for optional redaction, but reviewed publish
      // must not silently lose a selected image because a second confirmation
      // action was skipped. Student cards remain fail-closed below.
      if (!requireRedaction) {
        onRedactedFile(file, {
          usedRedaction: false,
          sourceFile: file,
          rectangles: [],
        });
      }
    },
    [onRedactedFile, requireRedaction, stopWebcamStream],
  );

  /** Remove the current image entirely. */
  const handleRemoveImage = useCallback(() => {
    stopWebcamStream();
    setOriginalFile(null);
    setImageUrl(null);
    setRectangles([]);
    setPendingNormalizedRects([]);
    setRedactedFile(null);
    setAlreadyConfirmed(false);
    setMode("select");
    imageRef.current = null;
    // Notify parent that there is no image
    onCancel();
  }, [onCancel, stopWebcamStream]);

  /** Confirm the redacted file and pass it to parent. */
  const handleConfirmRedacted = useCallback(() => {
    if (redactedFile) {
      const usedRedaction = rectangles.length > 0;
      onRedactedFile(redactedFile, {
        usedRedaction,
        sourceFile: originalFile,
        rectangles: usedRedaction ? pendingNormalizedRects : [],
      });
    }
  }, [
    redactedFile,
    onRedactedFile,
    rectangles.length,
    originalFile,
    pendingNormalizedRects,
  ]);

  /** Handle canvas pointer events for both mouse and touch. */
  const pointerHandlers =
    mode === "redact"
      ? {
          onPointerDown: handlePointerDown,
          onPointerMove: handlePointerMove,
          onPointerUp: handlePointerUp,
        }
      : {};

  // ---- Render ----

  const privacyBanner =
    privacyWarning != null ? (
      <div
        className="rounded-xl border border-amber-400 bg-amber-50 p-3 text-left"
        data-testid="student-card-privacy-warning"
        role="alert"
      >
        <p className="text-xs font-semibold text-amber-950">{privacyWarning.title}</p>
        <p className="mt-1 text-xs leading-relaxed text-amber-900/90">{privacyWarning.body}</p>
      </div>
    ) : null;

  // Mode: SELECT (no image chosen yet)
  // Device-neutral: no capture="environment" (must not force a mobile back camera).
  // getUserMedia uses generic { video: true } only after explicit "Open webcam".
  if (mode === "select") {
    return (
      <div className="space-y-3" data-testid="image-redaction-select">
        {privacyBanner}
        <label className="mb-1.5 block text-sm font-medium">
          {t("createPost.step2.image")}
        </label>
        {hasWebcamSupport && (
          <p className="text-xs text-ink/60">{t("createPost.step2.webcam.chooserHint")}</p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="file"
            accept="image/*"
            onChange={handleFileSelect}
            data-testid="image-upload-input"
            className="block flex-1 rounded-xl border border-line bg-white p-3 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-accentSoft file:px-3 file:py-2 file:text-xs file:font-semibold file:text-ink"
          />
          {hasWebcamSupport && (
            <button
              type="button"
              onClick={handleOpenWebcam}
              data-testid="image-open-webcam"
              className="rounded-full border border-line bg-white px-4 py-2 text-xs font-medium text-ink"
            >
              {t("createPost.step2.webcam.openButton")}
            </button>
          )}
        </div>
        {webcamError && (
          <p className="text-xs text-red-600" data-testid="webcam-error" role="alert">
            {webcamError}
          </p>
        )}
        <p className="mt-1 text-xs text-ink/50">
          {t("createPost.step2.imageHelp")}
        </p>
      </div>
    );
  }

  // Mode: WEBCAM (live preview, capture one frame)
  if (mode === "webcam") {
    return (
      <div className="space-y-3" data-testid="image-webcam-preview">
        {privacyBanner}
        <label className="mb-1.5 block text-sm font-medium">
          {t("createPost.step2.image")}
        </label>
        <div className="overflow-hidden rounded-xl border border-line bg-panel">
          {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="block w-full"
            style={{ maxWidth: `${MAX_CANVAS_W}px` }}
          />
          <div className="border-t border-line bg-slate-50 p-3">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleCaptureFrame}
                data-testid="image-webcam-capture"
                className="rounded-full bg-accent px-4 py-1.5 text-xs font-medium text-white"
              >
                {t("createPost.step2.webcam.capture")}
              </button>
              <button
                type="button"
                onClick={handleCancelWebcam}
                data-testid="image-webcam-cancel"
                className="rounded-full border border-line bg-white px-4 py-1.5 text-xs font-medium text-ink"
              >
                {t("createPost.step2.webcam.cancel")}
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Mode: DONE (redacted / confirmed file ready)
  if (mode === "done" && redactedFile) {
    const usedRedaction = rectangles.length > 0;
    return (
      <div className="space-y-3" data-testid="image-redaction-done">
        {privacyBanner}
        <label className="mb-1.5 block text-sm font-medium">
          {t("createPost.step2.image")}
        </label>
        <div className="rounded-xl border border-green-300 bg-green-50 p-3 text-sm">
          <p className="mb-2 font-medium text-green-800">
            {alreadyConfirmed
              ? t("createPost.step2.redaction.readyNoRedaction")
              : usedRedaction
                ? t("createPost.step2.redaction.applied")
                : t("createPost.step2.redaction.readyNoRedaction")}
          </p>
          <p className="mb-2 text-xs text-green-700">
            {redactedFile.name} ({(redactedFile.size / 1024).toFixed(1)} KB)
          </p>
          <div className="flex gap-2">
            {!alreadyConfirmed && (
              <button
                type="button"
                onClick={handleConfirmRedacted}
                data-testid="image-use-confirmed"
                className="rounded-full bg-accent px-4 py-1.5 text-xs font-medium text-white"
              >
                {usedRedaction
                  ? t("createPost.step2.redaction.useRedactedImage")
                  : t("createPost.step2.redaction.useImage")}
              </button>
            )}
            <button
              type="button"
              onClick={handleRemoveImage}
              className="rounded-full border border-line bg-white px-4 py-1.5 text-xs font-medium text-ink"
            >
              {t("createPost.step2.redaction.removeImage")}
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Mode: REDACT (canvas drawing)
  const rectCount = rectangles.length;

  return (
    <div className="space-y-3" data-testid="image-redaction-edit">
      {privacyBanner}
      <label className="mb-1.5 block text-sm font-medium">
        {t("createPost.step2.image")}
      </label>

      <div className="overflow-hidden rounded-xl border border-line bg-panel">
        <div className="relative">
          <canvas
            ref={canvasRef}
            width={canvasSize.width}
            height={canvasSize.height}
            className="block w-full touch-none"
            style={{
              maxWidth: `${MAX_CANVAS_W}px`,
              aspectRatio: `${canvasSize.width} / ${canvasSize.height}`,
              cursor: "crosshair",
            }}
            {...pointerHandlers}
          />
        </div>

        <div className="border-t border-line bg-slate-50 p-3">
          <p className="mb-1 text-xs text-ink/70">
            {requireRedaction
              ? t("createPost.step2.redaction.drawHelpRequired")
              : t("createPost.step2.redaction.drawHelp")}
          </p>
          <p className="mb-2 text-xs text-ink/50" data-testid="image-redaction-rect-count">
            {t("createPost.step2.redaction.rectCount", { count: rectCount })}
          </p>
          {redactionRequiredError && (
            <p
              className="mb-2 text-xs font-medium text-red-600"
              data-testid="image-redaction-required-error"
              role="alert"
            >
              {t("createPost.step2.redaction.redactionRequired")}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {rectCount === 0 && !requireRedaction ? (
              <button
                type="button"
                onClick={handleUseImageWithoutRedaction}
                data-testid="image-use-without-redaction"
                className="rounded-full bg-accent px-4 py-1.5 text-xs font-medium text-white"
              >
                {t("createPost.step2.redaction.useImage")}
              </button>
            ) : (
              <button
                type="button"
                onClick={handleApplyRedaction}
                data-testid="image-apply-redaction"
                className="rounded-full bg-accent px-4 py-1.5 text-xs font-medium text-white"
              >
                {t("createPost.step2.redaction.apply")}
              </button>
            )}
            <button
              type="button"
              onClick={handleRemoveImage}
              className="rounded-full border border-line bg-white px-4 py-1.5 text-xs font-medium text-ink"
            >
              {t("createPost.step2.redaction.removeImage")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
