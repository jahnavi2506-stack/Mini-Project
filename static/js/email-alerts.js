// EmailJS configuration is injected from server-side env-backed config.
(function () {
  if (window.__EMAILJS_CONFIG__ && window.__EMAILJS_CONFIG__.publicKey) {
    emailjs.init(window.__EMAILJS_CONFIG__.publicKey);
  }
})();

const sentAlerts = new Set();

function sendFinanceAlert(userId, message) {
  const cfg = window.__EMAILJS_CONFIG__ || {};
  if (!cfg.publicKey || !cfg.serviceId || !cfg.templateId) {
    return;
  }

  const key = userId + message;
  if (sentAlerts.has(key)) {
    return;
  }
  sentAlerts.add(key);

  emailjs
    .send(cfg.serviceId, cfg.templateId, { user_id: userId, message: message })
    .catch(function () {});
}
