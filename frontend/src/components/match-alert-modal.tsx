interface MatchAlertModalProps {
  title: string;
  message: string;
  primaryLabel: string;
  onPrimary: () => void;
  secondaryLabel?: string;
  onSecondary?: () => void;
}

/** Generic dismissible overlay used for match-found and publish-reassurance alerts. */
export function MatchAlertModal({
  title,
  message,
  primaryLabel,
  onPrimary,
  secondaryLabel,
  onSecondary,
}: MatchAlertModalProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
      <div className="w-full max-w-sm space-y-4 rounded-2xl border border-line bg-panel p-5 shadow-lg">
        <h3 className="text-lg font-semibold text-accent">{title}</h3>
        <p className="text-sm text-ink/80">{message}</p>
        <div className="flex gap-3">
          {secondaryLabel && onSecondary && (
            <button
              type="button"
              onClick={onSecondary}
              className="flex-1 rounded-full border border-line bg-white py-2 text-sm font-medium text-ink"
            >
              {secondaryLabel}
            </button>
          )}
          <button
            type="button"
            onClick={onPrimary}
            className="flex-1 rounded-full bg-accent py-2 text-sm font-medium text-white"
          >
            {primaryLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
