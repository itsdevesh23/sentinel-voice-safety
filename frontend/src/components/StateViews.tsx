import { AlertCircle, Loader2 } from "lucide-react";

export function LoadingState({ label = "Loading data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center py-12 text-sm text-neutral-500 gap-2">
      <Loader2 className="w-4 h-4 animate-spin text-neutral-400" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex items-center justify-between gap-4 px-4 py-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-800">
      <div className="flex items-center gap-2">
        <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="px-2.5 py-1 text-xs font-medium bg-white border border-red-200 rounded hover:bg-red-100/50 transition-colors"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="py-12 text-center border border-dashed border-neutral-200 rounded-md bg-white">
      <p className="text-sm font-medium text-neutral-800">{title}</p>
      <p className="text-xs text-neutral-500 mt-1">{description}</p>
    </div>
  );
}
