(() => {
  const key = "rolelens.appearance";
  const root = document.documentElement;
  let storage;
  try {
    storage = window.localStorage;
  } catch {
    // Some privacy settings block access to storage itself.
  }

  function isAppearance(value) {
    return value === "light" || value === "dark" || value === "system";
  }

  function readAppearance() {
    try {
      const value = storage?.getItem(key);
      if (isAppearance(value)) return value;
    } catch {
      // The CSS color scheme follows the system when no preference can be read.
    }
    return "system";
  }

  function applyAppearance(value) {
    if (root.dataset.appearance === value) return;
    root.dataset.appearance = value;
    window.dispatchEvent(new Event("rolelens:appearance-changed"));
  }

  applyAppearance(readAppearance());

  window.addEventListener("rolelens:set-appearance", (event) => {
    const value = event.detail;
    if (!isAppearance(value)) return;
    try {
      storage?.setItem(key, value);
    } catch {
      // Keep the choice for this document even when it cannot be persisted.
    }
    applyAppearance(value);
  });

  window.addEventListener("storage", (event) => {
    if (event.storageArea === storage && (event.key === key || event.key === null)) {
      applyAppearance(readAppearance());
    }
  });
})();
