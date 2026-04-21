const SIDEBAR_STORAGE_KEY = "openhive_v22_sidebar_collapsed";

function applySidebarState(collapsed) {
  document.documentElement.classList.toggle("sidebar-collapsed", collapsed);
  document.body.classList.toggle("sidebar-collapsed", collapsed);

  const toggle = document.getElementById("sidebar-toggle");
  if (!toggle) return;
  toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
  toggle.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
}

function initSidebarToggle() {
  const toggle = document.getElementById("sidebar-toggle");
  if (!toggle) return;

  let collapsed = false;
  try {
    collapsed = window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch (error) {
    void error;
  }
  applySidebarState(collapsed);

  toggle.addEventListener("click", () => {
    const nextCollapsed = !document.body.classList.contains("sidebar-collapsed");
    applySidebarState(nextCollapsed);
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(nextCollapsed));
    } catch (error) {
      void error;
    }
  });
}

function initProjectTabs() {
  const buttons = Array.from(document.querySelectorAll("[data-project-view]"));
  const views = Array.from(document.querySelectorAll("[data-project-panel]"));
  if (buttons.length === 0 || views.length === 0) return;

  const showView = (viewName) => {
    buttons.forEach((button) => {
      button.classList.toggle("is-active", button.dataset.projectView === viewName);
    });

    views.forEach((panel) => {
      panel.hidden = panel.dataset.projectPanel !== viewName;
    });
  };

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      showView(button.dataset.projectView || "overview");
    });
  });

  showView(document.querySelector("[data-project-view].is-active")?.dataset.projectView || "overview");
}

function initProjectModal() {
  const modal = document.getElementById("project-create-modal");
  if (!modal) return;

  const openModal = () => {
    modal.hidden = false;
    modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
    const firstInput = modal.querySelector("input, select, textarea, button");
    if (firstInput instanceof HTMLElement) firstInput.focus();
  };

  const closeModal = () => {
    modal.hidden = true;
    modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("modal-open");
  };

  document.body.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    if (event.target.closest("[data-open-project-modal]")) {
      openModal();
    }
    if (event.target.closest("[data-close-project-modal]")) {
      closeModal();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !modal.hidden) closeModal();
  });

  const form = document.getElementById("project-create-form");
  const notice = document.getElementById("projects-page-notice");
  if (!form || !notice) return;

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const projectName = document.getElementById("project-name-input");
    const template = document.getElementById("project-template");
    const name = projectName instanceof HTMLInputElement && projectName.value.trim().length > 0
      ? projectName.value.trim()
      : "New mock project";
    const templateValue = template instanceof HTMLSelectElement ? template.value : "custom";
    notice.textContent = `Mock project \"${name}\" created from template \"${templateValue}\". In production this would open the new project workspace.`;
    notice.hidden = false;
    closeModal();
    if (form instanceof HTMLFormElement) form.reset();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initSidebarToggle();
  initProjectTabs();
  initProjectModal();
});
