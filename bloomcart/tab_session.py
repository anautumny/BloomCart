"""Give each loaded document a fresh framework routing ID, including cloned tabs."""

TAB_BOOTSTRAP = r"""
if (typeof window !== "undefined" && !window.__bloomcartTabStarted) {
  window.__bloomcartTabStarted = true;
  try { window.sessionStorage.removeItem("token"); } catch (_) {}
}
"""
