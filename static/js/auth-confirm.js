document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || !form.dataset.authConfirm) return;
  if (form.dataset.authConfirmed === "true") {
    delete form.dataset.authConfirmed;
    return;
  }

  event.preventDefault();
  const submitter = event.submitter;
  const dialog = document.createElement("dialog");
  dialog.className = "gv-auth-confirm-dialog";
  dialog.setAttribute("aria-label", "Confirm account action");

  const alert = document.createElement("div");
  alert.className = "gv-auth-confirm-alert";
  alert.setAttribute("role", "alert");

  const message = document.createElement("p");
  message.textContent = form.dataset.authConfirm;
  alert.append(message);

  const actions = document.createElement("div");
  actions.className = "gv-auth-confirm-actions";
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.textContent = "Cancel";
  const confirm = document.createElement("button");
  confirm.type = "button";
  confirm.textContent = form.dataset.authConfirmAction || "Log out";
  actions.append(cancel, confirm);
  alert.append(actions);
  dialog.append(alert);

  const close = () => {
    if (dialog.open) dialog.close();
    dialog.remove();
    submitter?.focus();
  };
  cancel.addEventListener("click", close);
  dialog.addEventListener("cancel", () => window.setTimeout(() => dialog.remove(), 0), { once: true });
  confirm.addEventListener("click", () => {
    dialog.close();
    dialog.remove();
    form.dataset.authConfirmed = "true";
    form.addEventListener("invalid", () => delete form.dataset.authConfirmed, { capture: true, once: true });
    if (typeof form.requestSubmit === "function") {
      if (submitter) form.requestSubmit(submitter);
      else form.requestSubmit();
    } else {
      form.submit();
    }
  });

  document.body.append(dialog);
  dialog.showModal();
  cancel.focus();
});

