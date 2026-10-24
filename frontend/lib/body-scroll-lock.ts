/** Ref-counted body scroll lock so nested overlays do not leave overflow:hidden stuck. */
let lockCount = 0;

export function lockBodyScroll() {
  if (typeof document === "undefined") return;
  if (lockCount === 0) {
    document.body.style.overflow = "hidden";
  }
  lockCount += 1;
}

export function unlockBodyScroll() {
  if (typeof document === "undefined") return;
  lockCount = Math.max(0, lockCount - 1);
  if (lockCount === 0) {
    // Always clear — do not restore a prior "hidden" left by a nested/stale lock.
    document.body.style.overflow = "";
  }
}
