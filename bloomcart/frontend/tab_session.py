"""Keep the tab's framework routing ID on reload; fresh/duplicated tabs reset it."""

TAB_BOOTSTRAP = r"""
if (typeof window !== "undefined" && !window.__bloomcartTabStarted) {
  window.__bloomcartTabStarted = true;
  try {
    const navigation = window.performance?.getEntriesByType?.("navigation")?.[0];
    const reloading = navigation ? navigation.type === "reload" : window.performance?.navigation?.type === 1;
    if (!reloading) window.sessionStorage.removeItem("token");
  } catch (_) {}
}
"""
