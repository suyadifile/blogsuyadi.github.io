/* Public frontend configuration. Never place credentials or private keys here. */
window.PIONPERKASA_CONFIG = Object.freeze({
  // Set this to the finalized HTTPS backend origin, e.g. "https://api.example.com".
  // Leave empty while no backend exists: the adapter will not send network requests.
  API_BASE_URL: "",
  REQUEST_TIMEOUT_MS: 15000
});
