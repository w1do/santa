export function clampProgress(progress: number) {
  const ratio = progress > 1 ? progress / 100 : progress;

  return Math.min(1, Math.max(0, Number.isFinite(ratio) ? ratio : 0));
}
