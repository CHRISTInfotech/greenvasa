// GreenVasa Admin Dashboard JavaScript
document.addEventListener("DOMContentLoaded", function () {
  // Mobile sidebar toggle
  const sidebar = document.querySelector(".dashboard-sidebar");
  const toggleBtn = document.querySelector(".js-sidebar-toggle");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      sidebar.classList.toggle("show");
    });

    document.addEventListener("click", function (e) {
      if (
        window.innerWidth < 992 &&
        sidebar.classList.contains("show") &&
        !sidebar.contains(e.target) &&
        e.target !== toggleBtn
      ) {
        sidebar.classList.remove("show");
      }
    });
  }

  // Confirmation dialogs on forms and buttons
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (e) {
      const message = el.getAttribute("data-confirm") || "Are you sure you want to perform this action?";
      if (!confirm(message)) {
        e.preventDefault();
        e.stopPropagation();
        return false;
      }
    });
  });

  // Image preview modal handler
  const imageModalEl = document.getElementById("imagePreviewModal");
  if (imageModalEl) {
    const modalImg = imageModalEl.querySelector("#imagePreviewImg");
    const modalTitle = imageModalEl.querySelector("#imagePreviewTitle");
    const modalDownload = imageModalEl.querySelector("#imagePreviewDownload");

    document.querySelectorAll(".thumb-preview, .js-preview-image").forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        const fullSrc = this.getAttribute("data-full-src") || this.getAttribute("src");
        const title = this.getAttribute("alt") || this.getAttribute("data-title") || "Image Preview";

        if (modalImg) modalImg.src = fullSrc;
        if (modalTitle) modalTitle.textContent = title;
        if (modalDownload) modalDownload.href = fullSrc;

        const modal = bootstrap.Modal.getOrCreateInstance(imageModalEl);
        modal.show();
      });
    });
  }

  // Auto-dismiss alerts after 6 seconds
  setTimeout(function () {
    document.querySelectorAll(".alert.alert-dismissible:not(.alert-persistent)").forEach(function (alert) {
      try {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
        bsAlert.close();
      } catch (e) {}
    });
  }, 6000);
});
