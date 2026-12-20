// EmailJS configuration is injected from server-side env-backed config.
(function () {
  if (window.__EMAILJS_CONFIG__ && window.__EMAILJS_CONFIG__.publicKey) {
    emailjs.init(window.__EMAILJS_CONFIG__.publicKey);
  }
})();

const sentAlerts = new Set();

function sendFinanceAlert(userId, message) {
  const cfg = window.__EMAILJS_CONFIG__ || {};
  const toast = window.MiniApp && MiniApp.showToast;
  if (!cfg.publicKey || !cfg.serviceId || !cfg.templateId) {
    if (toast) toast('Email alerts are not configured.', 'warning');
    return;
  }

  const key = userId + message;
  if (sentAlerts.has(key)) {
    return;
  }
  sentAlerts.add(key);

  emailjs
    .send(cfg.serviceId, cfg.templateId, { user_id: userId, message: message })
    .then(function () {
      if (toast) toast('Email alert request accepted. Delivery depends on the EmailJS template.', 'success');
    })
    .catch(function () {
      sentAlerts.delete(key);
      if (toast) toast('Email alert was not accepted by EmailJS.', 'error');
    });
}
