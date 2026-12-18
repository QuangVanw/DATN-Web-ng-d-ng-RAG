const documentManager = document.querySelector("[data-document-manager]");
const actionModal = document.querySelector("[data-action-modal]");
if (actionModal) {
  const controls = actionModal.querySelector("[data-action-controls]");
  const confirm = controls.querySelector("[data-submit-action]");
  const label = controls.querySelector("[data-action-label]");
  const status = controls.querySelector("[data-action-status]");
  const spinner = controls.querySelector("[data-action-spinner]");
  const cancelButtons = controls.querySelectorAll("[data-cancel-action]");
  const fileIcon = controls.querySelector("[data-action-file-icon]");
  const filename = controls.querySelector("[data-action-filename]");
  const metadata = controls.querySelector("[data-action-metadata]");
  const confirmLabel = label.textContent;
  let selectedForm;
  let pending = false;
  let closing = false;
  let pressedBackdrop = false;

  function setPending(value) {
    pending = value;
    confirm.disabled = value;
    for (const button of cancelButtons) button.disabled = value;
    spinner.hidden = !value;
    label.textContent = value ? status.dataset.pendingLabel : confirmLabel;
    status.textContent = value ? status.dataset.pendingLabel : "";
  }

  async function closeModal() {
    if (!actionModal.open || pending || closing) return;
    closing = true;
    actionModal.classList.add("is-closing");
    await Promise.allSettled(actionModal.getAnimations().map((animation) => animation.finished));
    actionModal.close();
    actionModal.classList.remove("is-closing");
    closing = false;
    selectedForm = null;
  }

  for (const button of document.querySelectorAll("[data-open-action]")) {
    button.addEventListener("click", () => {
      if (actionModal.open) return;
      selectedForm = button.form;
      const { filename: name, format, size, icon } = selectedForm.dataset;
      if (fileIcon) {
        fileIcon.hidden = !icon;
        if (icon) fileIcon.src = icon;
      }
      const menu = selectedForm.closest(".sd-library__actions")?.querySelector("[data-document-menu]");
      if (menu && menu.getAttribute("aria-expanded") === "true") menu.focus();
      menu?.setAttribute("aria-expanded", "false");
      if (filename) filename.textContent = name;
      if (metadata) {
        metadata.textContent = [format, size].filter(Boolean).join(" · ");
        metadata.hidden = !metadata.textContent;
      }
      pressedBackdrop = false;
      setPending(false);
      actionModal.showModal();
    });
  }

  for (const button of cancelButtons) button.addEventListener("click", closeModal);
  actionModal.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeModal();
  });
  actionModal.addEventListener("pointerdown", (event) => {
    pressedBackdrop = event.target === actionModal;
  });
  actionModal.addEventListener("click", (event) => {
    if (pressedBackdrop && event.target === actionModal) closeModal();
    pressedBackdrop = false;
  });

  controls.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (pending || closing || !selectedForm || event.submitter !== confirm) return;
    setPending(true);
    if (!documentManager?.contains(selectedForm)) {
      selectedForm.requestSubmit();
      return;
    }
    const result = await requestDocumentDeletion(selectedForm);
    setPending(false);
    await closeModal();
    if (result) {
      showDocumentToast(result.toast);
      if (result.removed) await removeDocument(result.item);
    }
  });

  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    setPending(false);
    closeModal();
  });
}

const menuToggle = document.querySelector(".menu-toggle");
if (menuToggle) {
  const menu = document.getElementById(menuToggle.getAttribute("aria-controls"));
  const mobile = window.matchMedia("(max-width: 767px)");
  function updateMenu() {
    menuToggle.hidden = !mobile.matches;
    menuToggle.setAttribute("aria-expanded", String(!mobile.matches));
    menu.hidden = mobile.matches;
  }

  menuToggle.addEventListener("click", () => {
    menu.hidden = !menu.hidden;
    menuToggle.setAttribute("aria-expanded", String(!menu.hidden));
  });
  mobile.addEventListener("change", updateMenu);
  updateMenu();
}

const uploadForm = document.querySelector("[data-upload]");
if (uploadForm) {
  const input = uploadForm.querySelector('input[type="file"]');
  const fileList = uploadForm.querySelector("[data-file-list]");
  const status = uploadForm.querySelector("[data-upload-status]");
  const pending = uploadForm.querySelector("[data-upload-pending]");
  const submit = uploadForm.querySelector('button[type="submit"]');
  input.addEventListener("change", () => {
    fileList.replaceChildren();
    for (const file of input.files) {
      const item = document.createElement("li");
      const extension = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
      const icon = document.createElement("img");
      icon.src = fileList.getAttribute("data-icon-" + (["pdf", "docx", "txt"].includes(extension) ? extension : "default"));
      icon.width = 24;
      icon.height = 24;
      icon.alt = "";
      const name = document.createElement("span");
      name.textContent = file.name;
      item.append(icon, name);
      fileList.append(item);
    }
  });
  uploadForm.addEventListener("submit", (event) => {
    if (submit.disabled) {
      event.preventDefault();
      return;
    }
    pending.hidden = false;
    status.textContent = "Đang tải lên và đọc nội dung…";
    submit.disabled = true;
  });
  window.addEventListener("pageshow", () => {
    status.textContent = "";
    pending.hidden = true;
    submit.disabled = false;
  });
}

const activity = document.querySelector("[data-upload-activity]");
if (activity) {
  const controls = activity.querySelector("[data-upload-controls]");
  const details = activity.querySelector("[data-upload-details]");
  const toggle = controls.querySelector("[data-upload-toggle]");
  const close = controls.querySelector("[data-upload-close]");
  controls.hidden = false;

  toggle.addEventListener("click", () => {
    const collapse = toggle.getAttribute("aria-expanded") === "true";
    toggle.setAttribute("aria-expanded", String(!collapse));
    toggle.querySelector("span").textContent = collapse ? "Mở rộng" : "Thu gọn";
    details.inert = collapse;
    activity.classList.toggle("is-collapsed", collapse);
  });

  close.addEventListener("click", async () => {
    activity.style.setProperty("--upload-exit-height", activity.offsetHeight + "px");
    activity.classList.add("is-closing");
    uploadForm.querySelector('button[type="submit"]').focus({ preventScroll: true });
    activity.inert = true;
    await Promise.allSettled(activity.getAnimations().map((animation) => animation.finished));
    activity.remove();
  }, { once: true });
}

document.querySelectorAll("[data-password-toggle]").forEach((button) => {
  const field = document.getElementById(button.getAttribute("aria-controls"));
  button.hidden = false;
  button.addEventListener("click", () => {
    const show = field.type === "password";
    field.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", String(show));
    button.setAttribute("aria-label", show ? button.dataset.hideLabel : button.dataset.showLabel);
  });
});

const registrationForm = document.querySelector("[data-register]");
if (registrationForm) {
  const password = registrationForm.elements.password;
  const confirmation = registrationForm.elements.confirm_password;
  function validateConfirmation() {
    confirmation.setCustomValidity(
      confirmation.value && confirmation.value !== password.value ? "Mật khẩu xác nhận không khớp." : ""
    );
  }
  password.addEventListener("input", validateConfirmation);
  confirmation.addEventListener("input", validateConfirmation);
}

document.querySelectorAll("[data-auth-form]").forEach((form) => {
  const button = form.querySelector('button[type="submit"]');
  const label = button.textContent;
  form.addEventListener("submit", (event) => {
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    button.disabled = true;
    button.textContent = form.dataset.pending;
    form.setAttribute("aria-busy", "true");
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = label;
    form.removeAttribute("aria-busy");
  });
});

const accountLink = document.querySelector("[data-open-account]");
if (accountLink) {
  accountLink.addEventListener("click", (event) => {
    event.preventDefault();
    const accountMenu = document.getElementById("account-menu");
    accountMenu.open = true;
    const summary = accountMenu.querySelector("summary");
    summary.scrollIntoView({ block: "nearest" });
    summary.focus();
  });
}

function activateToast(toast) {
  const close = toast.querySelector("[data-toast-close]");
  const dismiss = async () => {
    clearTimeout(timer);
    toast.classList.add("is-leaving");
    await Promise.allSettled(toast.getAnimations().map((animation) => animation.finished));
    const stack = toast.parentElement;
    if (!stack) return;
    toast.remove();
    if (!stack.children.length) stack.remove();
  };

  toast.classList.add("is-visible");
  const timer = setTimeout(dismiss, 5000);
  close.hidden = false;
  close.addEventListener("click", dismiss, { once: true });
}

for (const toast of document.querySelectorAll("[data-toast]")) activateToast(toast);

async function requestDocumentDeletion(form) {
  try {
    const response = await fetch(form.action, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: new FormData(form),
    });
    if (response.redirected) {
      window.location.assign(response.url);
      return null;
    }
    const { removed, toast } = await response.json();
    return { removed, toast, item: form.closest("[data-document-item]") };
  } catch {
    return { removed: false, toast: documentManager.querySelector("[data-document-error]").innerHTML };
  }
}

function showDocumentToast(markup) {
  const template = document.createElement("template");
  template.innerHTML = markup;
  const toast = template.content.querySelector("[data-toast]");
  if (!toast) return;
  let stack = document.querySelector(".sd-toast-stack");
  if (!stack) {
    stack = document.createElement("div");
    stack.className = "sd-toast-stack";
    document.querySelector("main").append(stack);
  }
  stack.append(toast);
  activateToast(toast);
}

async function removeDocument(item) {
  item.style.setProperty("--document-height", item.offsetHeight + "px");
  item.inert = true;
  item.classList.add("is-removing");
  documentManager.querySelector("[data-document-search]").focus({ preventScroll: true });
  await Promise.allSettled(item.getAnimations().map(animation => animation.finished));
  item.remove();
  documentManager.dispatchEvent(new Event("document-removed"));
}

if (documentManager) {
  const list = documentManager.querySelector("[data-document-items]");
  const search = documentManager.querySelector("[data-document-search]");
  const filter = documentManager.querySelector("[data-document-filter]");
  const sort = documentManager.querySelector("[data-document-sort]");
  const count = documentManager.querySelector("[data-document-count]");
  const views = documentManager.querySelectorAll("[data-document-view]");
  const pages = documentManager.querySelector("[data-document-pages]");
  const prev = pages.querySelector("[data-document-prev]");
  const next = pages.querySelector("[data-document-next]");
  const empty = documentManager.querySelector("[data-document-empty]");
  const noResults = documentManager.querySelector("[data-document-no-results]");
  const pageSize = 12;
  const names = new Intl.Collator("vi", { numeric: true, sensitivity: "base" });
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const storageKey = "smartdoc.documents.view";
  let page = 1;
  let openMenu;

  function normalize(value) {
    return value.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replaceAll("đ", "d");
  }

  const itemNames = new WeakMap();
  for (const item of list.children) {
    const name = item.querySelector(".sd-library__name").textContent;
    itemNames.set(item, { name, normalized: normalize(name) });
  }
  const stats = documentManager.querySelectorAll("[data-document-stat]");
  const pageLabel = pages.querySelector("[data-document-page]");
  let previousTotal = -1;

  function closeMenu(focus = false) {
    if (!openMenu) return;
    openMenu.setAttribute("aria-expanded", "false");
    if (focus) openMenu.focus();
    openMenu = null;
  }

  function render() {
    closeMenu();
    const items = Array.from(list.children);
    const query = normalize(search.value.trim());
    const ranked = items.filter(item => {
      const { kind } = item.dataset;
      return (!filter.value || kind === filter.value) &&
        itemNames.get(item).normalized.includes(query);
    });
    ranked.sort((a, b) => {
      if (sort.value === "name") {
        return names.compare(itemNames.get(a).name, itemNames.get(b).name);
      }
      if (sort.value === "size") return Number(b.dataset.bytes) - Number(a.dataset.bytes);
      const { date: leftDate, id: leftId } = a.dataset;
      const { date: rightDate, id: rightId } = b.dataset;
      const chronological = leftDate.localeCompare(rightDate) || Number(leftId) - Number(rightId);
      return sort.value === "oldest" ? chronological : -chronological;
    });

    const lastPage = Math.max(1, Math.ceil(ranked.length / pageSize));
    page = Math.min(page, lastPage);
    const visible = ranked.slice((page - 1) * pageSize, page * pageSize);
    const visibleItems = new Set(visible);
    for (const item of items) item.hidden = !visibleItems.has(item);
    visible.forEach((item, index) => {
      item.style.setProperty("--document-delay", Math.min(index, 7) * 24 + "ms");
      list.append(item);
    });
    if (items.length !== previousTotal) {
      const totals = { all: items.length };
      for (const item of items) {
        const kind = item.dataset.kind;
        totals[kind] = (totals[kind] || 0) + 1;
      }
      for (const stat of stats) stat.textContent = totals[stat.dataset.documentStat] || 0;
      previousTotal = items.length;
    }
    count.textContent = ranked.length + " kết quả";
    empty.hidden = items.length > 0;
    noResults.hidden = items.length === 0 || ranked.length > 0;
    pages.hidden = lastPage === 1;
    pageLabel.textContent = "Trang " + page + " / " + lastPage;
    prev.disabled = page === 1;
    next.disabled = page === lastPage;
  }

  function setView(view) {
    list.dataset.view = view;
    closeMenu();
    for (const button of views) button.setAttribute("aria-pressed", String(button.dataset.documentView === view));
  }

  try {
    if (localStorage.getItem(storageKey) === "grid") setView("grid");
  } catch {}
  for (const button of views) {
    button.addEventListener("click", () => {
      const view = button.dataset.documentView;
      if (view === list.dataset.view) return;
      setView(view);
      if (!reduced.matches) list.animate([{ opacity: .45, transform: "translateY(3px)" }, { opacity: 1 }], 220);
      try { localStorage.setItem(storageKey, view); } catch {}
    });
  }
  document.addEventListener("click", event => {
    const button = event.target.closest("[data-document-menu]");
    if (button) {
      const wasOpen = button === openMenu;
      closeMenu();
      if (!wasOpen) {
        openMenu = button;
        button.setAttribute("aria-expanded", "true");
      }
    } else if (event.target.closest("[data-open-action]") || !openMenu?.parentElement.contains(event.target)) {
      closeMenu();
    }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && openMenu) closeMenu(true);
  });
  for (const control of [search, filter, sort]) {
    control.addEventListener(control === search ? "input" : "change", () => {
      page = 1;
      render();
    });
  }
  prev.addEventListener("click", () => { page -= 1; render(); });
  next.addEventListener("click", () => { page += 1; render(); });
  documentManager.addEventListener("document-removed", render);
  documentManager.querySelector("[data-document-tools]").hidden = false;
  count.hidden = false;
  render();
}
