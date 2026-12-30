// The words of a refused request, shown beside the button that was pressed.
export function ActionError({ error, onClose }) {
  if (!error) return null;
  const words = error.words ?? error.message ?? "The request failed.";
  return (
    <div className="flex items-start gap-3 rounded-lg border border-danger/60 bg-panel px-3 py-2 text-[14px]" role="alert">
      <div className="min-w-0 flex-1">
        <p className="break-words text-ink">{words}</p>
        {error.code && <p className="mt-0.5 font-mono text-[13px] text-faint">{error.code}</p>}
      </div>
      {onClose && (
        <button className="text-[13px] font-medium text-muted hover:text-ink" onClick={onClose} type="button">
          Dismiss
        </button>
      )}
    </div>
  );
}
