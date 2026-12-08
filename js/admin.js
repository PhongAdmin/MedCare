/**
 * MedCare VN v0.0.1.2-fix-web - Admin Login & Admin Portal Logic
 */

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function initAdminA11y() {
  const htmlEl = document.documentElement;
  const slider = document.getElementById("font-scale-slider");
  const valBadge = document.getElementById("font-scale-val");

  function applyScale(val) {
    const safeVal = Math.min(Math.max(Math.round((Number(val) || 100) / 5) * 5, 100), 150);
    if (valBadge) valBadge.textContent = safeVal + "%";
    htmlEl.style.setProperty("--user-font-scale", (safeVal / 100).toFixed(2));
    localStorage.setItem("medcare_admin_scale", String(safeVal));
  }
  if (slider) {
    const saved = localStorage.getItem("medcare_admin_scale") || "100";
    slider.value = saved;
    applyScale(saved);
    slider.addEventListener("input", (e) => applyScale(e.target.value));
  }
  const toggleBtn = document.getElementById("toggle-contrast");
  if (toggleBtn) {
    const savedC = localStorage.getItem("medcare_contrast") || "normal";
    htmlEl.setAttribute("data-contrast", savedC);
    toggleBtn.classList.toggle("active", savedC === "high");
    toggleBtn.addEventListener("click", () => {
      const next = htmlEl.getAttribute("data-contrast") === "high" ? "normal" : "high";
      htmlEl.setAttribute("data-contrast", next);
      toggleBtn.classList.toggle("active", next === "high");
      localStorage.setItem("medcare_contrast", next);
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initAdminA11y();

  const standaloneForm = document.getElementById("standalone-admin-login-form");
  if (standaloneForm) {
    const existingTok = localStorage.getItem("medcare_admin_token");
    if (existingTok) {
      fetch("/api/admin/me", { headers: { Authorization: `Bearer ${existingTok}` } })
        .then((r) => { if (r.ok) window.location.href = "admin.html"; })
        .catch(() => {});
    }

    const alertBox = document.getElementById("admin-login-alert");
    standaloneForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const username = document.getElementById("admin-username").value.trim();
      const password = document.getElementById("admin-password").value;
      try {
        const res = await fetch("/api/admin/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password })
        });
        const data = await res.json();
        if (!res.ok || !data.success) {
          alertBox.textContent = data.error || "Đăng nhập thất bại.";
          alertBox.className = "auth-alert error";
          alertBox.classList.remove("hidden");
          return;
        }
        localStorage.setItem("medcare_admin_token", data.token);
        localStorage.setItem("medcare_admin", JSON.stringify(data.admin));
        alertBox.textContent = "Đăng nhập thành công! Đang mở trang Quản trị...";
        alertBox.className = "auth-alert success";
        alertBox.classList.remove("hidden");
        setTimeout(() => { window.location.href = "admin.html"; }, 450);
      } catch {
        alertBox.textContent = "Lỗi kết nối máy chủ.";
        alertBox.className = "auth-alert error";
        alertBox.classList.remove("hidden");
      }
    });
    return;
  }

  const token = localStorage.getItem("medcare_admin_token");
  if (!token) {
    window.location.href = "admin-login.html";
    return;
  }

  let currentAdmin = null;
  const authHeaders = () => ({ "Content-Type": "application/json", Authorization: `Bearer ${token}` });

  const ADMIN_HASH_TO_VIEW = {
    "#dashboard": "view-dashboard",
    "#users": "view-users",
    "#managers": "view-managers",
    "#information": "view-information",
    "#approve": "view-approve",
    "#authority": "view-authority",
    "#backup": "view-backup"
  };
  const ADMIN_VIEW_TO_HASH = {
    "view-dashboard": "#dashboard",
    "view-users": "#users",
    "view-managers": "#managers",
    "view-information": "#information",
    "view-approve": "#approve",
    "view-authority": "#authority",
    "view-backup": "#backup"
  };

  function hasAdminPerm(key) {
    if (!currentAdmin) return false;
    if (currentAdmin.role === "super_admin") return true;
    return Boolean(currentAdmin.perms && currentAdmin.perms[key]);
  }

  async function initAdminPortal() {
    try {
      const res = await fetch("/api/admin/me", { headers: authHeaders() });
      if (!res.ok) {
        localStorage.removeItem("medcare_admin_token");
        window.location.href = "admin-login.html";
        return;
      }
      const data = await res.json();
      currentAdmin = data.admin;

      document.getElementById("admin-trigger-name").textContent = currentAdmin.full_name;
      document.getElementById("admin-p-name").textContent = currentAdmin.full_name;
      document.getElementById("admin-p-dob").textContent = currentAdmin.dob || "-";
      document.getElementById("admin-p-cccd").textContent = currentAdmin.cccd || "-";
      document.getElementById("admin-p-unit").textContent = currentAdmin.unit || "-";
      document.getElementById("admin-p-pos").textContent = currentAdmin.position || "-";
      document.getElementById("admin-p-contact").textContent = currentAdmin.contact || "-";
      document.getElementById("admin-p-role").textContent =
        currentAdmin.role === "super_admin" ? "Quản trị tổng (Full Quyền)" : "Quản trị viên";

      if (currentAdmin.role === "super_admin") {
        document.querySelectorAll(".super-only").forEach((el) => el.classList.remove("hidden"));
        document.querySelectorAll(".backup-only").forEach((el) => el.classList.remove("hidden"));
      } else if (hasAdminPerm("backup")) {
        document.querySelectorAll(".backup-only").forEach((el) => el.classList.remove("hidden"));
      }

      const canEditNews = hasAdminPerm("edit_news");
      document.getElementById("news-edit-locked-msg").classList.toggle("hidden", canEditNews);
      document.getElementById("news-editor-form-wrap").classList.toggle("hidden", !canEditNews);

      const initialView = ADMIN_HASH_TO_VIEW[window.location.hash] || "view-dashboard";
      openAdminView(initialView, false);
    } catch {
      window.location.href = "admin-login.html";
    }
  }
  initAdminPortal();

  const sidebar = document.getElementById("admin-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  document.getElementById("btn-mobile-menu").addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("open");
  });
  backdrop.addEventListener("click", () => {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  });

  const adminTrigger = document.getElementById("admin-info-trigger");
  const adminDropdown = document.getElementById("admin-info-dropdown");
  adminTrigger.addEventListener("click", (e) => {
    e.stopPropagation();
    adminDropdown.classList.toggle("hidden");
  });
  document.addEventListener("click", (e) => {
    if (!adminDropdown.contains(e.target) && !adminTrigger.contains(e.target)) {
      adminDropdown.classList.add("hidden");
    }
  });

  async function doAdminLogout() {
    await fetch("/api/logout", { method: "POST", headers: authHeaders() }).catch(() => {});
    localStorage.removeItem("medcare_admin_token");
    localStorage.removeItem("medcare_admin");
    window.location.href = "admin-login.html";
  }
  document.getElementById("btn-admin-logout").addEventListener("click", doAdminLogout);
  document.getElementById("btn-sidebar-logout").addEventListener("click", doAdminLogout);

  const sideBtns = document.querySelectorAll(".sidebar-btn");
  const views = document.querySelectorAll(".admin-content-area .view-section");

  function openAdminView(viewId, updateHash = true) {
    if (["view-managers", "view-approve", "view-authority"].includes(viewId) && currentAdmin && currentAdmin.role !== "super_admin") {
      viewId = "view-dashboard";
    }
    if (viewId === "view-backup" && !hasAdminPerm("backup")) {
      viewId = "view-dashboard";
    }

    sideBtns.forEach((b) => b.classList.toggle("active", b.getAttribute("data-view") === viewId));
    views.forEach((v) => v.classList.toggle("active", v.id === viewId));
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");

    if (updateHash && ADMIN_VIEW_TO_HASH[viewId] && window.location.hash !== ADMIN_VIEW_TO_HASH[viewId]) {
      window.location.hash = ADMIN_VIEW_TO_HASH[viewId];
    }

    if (viewId === "view-dashboard") loadDashboard();
    if (viewId === "view-users") loadUsers();
    if (viewId === "view-managers") loadManagers();
    if (viewId === "view-information") loadInfoTabData();
    if (viewId === "view-approve") loadPendingArticles();
    if (viewId === "view-authority") loadAuthority();
    if (viewId === "view-backup") loadBackups();
  }

  sideBtns.forEach((btn) => btn.addEventListener("click", () => openAdminView(btn.getAttribute("data-view"), true)));
  window.addEventListener("hashchange", () => {
    const v = ADMIN_HASH_TO_VIEW[window.location.hash];
    if (v) openAdminView(v, false);
  });

  function renderVerticalChart(containerId, items) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || items.length === 0) {
      el.innerHTML = `<p style="color:var(--text-muted);">Chưa có dữ liệu.</p>`;
      return;
    }
    const maxVal = Math.max(...items.map((i) => i.count), 1);
    let ceiling = 10;
    if (maxVal > 500) ceiling = 1000;
    else if (maxVal > 100) ceiling = 500;
    else if (maxVal > 50) ceiling = 100;
    else if (maxVal > 10) ceiling = 50;

    const ticks = [ceiling, Math.round(ceiling * 2 / 3), Math.round(ceiling / 3), 0];

    const barsHtml = items.map((item) => {
      const pct = Math.min(100, Math.max(3, (item.count / ceiling) * 100));
      const labelBottom = Math.min(86, pct + 3);
      return `
        <div class="vchart-col" title="${escapeHtml(item.label)}: ${item.count} (${item.percent}%)">
          <span class="vchart-val" style="bottom:${labelBottom.toFixed(1)}%;">${item.count} <small style="font-weight:600;">(${item.percent}%)</small></span>
          <div class="vchart-bar" style="height:${pct.toFixed(1)}%;"></div>
        </div>`;
    }).join("");

    const labelsHtml = items.map((item) => `<div class="vchart-label-item">${escapeHtml(item.label)}</div>`).join("");

    el.innerHTML = `
      <div class="vchart-box">
        <div class="vchart-yaxis">${ticks.map((t) => `<span>${t}</span>`).join("")}</div>
        <div class="vchart-plot">${barsHtml}</div>
      </div>
      <div class="vchart-labels-row">
        <div></div>
        <div class="vchart-labels">${labelsHtml}</div>
      </div>`;
  }

  async function loadDashboard() {
    const res = await fetch("/api/admin/dashboard", { headers: authHeaders() });
    if (!res.ok) return;
    const d = await res.json();

    const pb = document.getElementById("pending-badge");
    if (pb) pb.textContent = d.kpis.total_pending_articles;

    document.getElementById("kpi-grid").innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Tổng người dùng</div><div class="kpi-value">${d.kpis.total_users}</div></div>
      <div class="kpi-card"><div class="kpi-label">Lượt tra cứu bệnh</div><div class="kpi-value">${d.kpis.total_lookups}</div></div>
      <div class="kpi-card"><div class="kpi-label">Báo y tế đã duyệt</div><div class="kpi-value">${d.kpis.total_approved_articles}</div></div>
      <div class="kpi-card"><div class="kpi-label">Bài chờ duyệt</div><div class="kpi-value" style="color:#D97706;">${d.kpis.total_pending_articles}</div></div>
      <div class="kpi-card"><div class="kpi-label">Góp ý / Phản ánh</div><div class="kpi-value">${d.kpis.total_feedbacks}</div></div>
    `;

    renderVerticalChart("chart-font-scales", d.font_scales);
    renderVerticalChart("chart-symptoms", d.top_symptoms);
    renderVerticalChart("chart-ages", d.top_ages);

    document.getElementById("list-body-parts").innerHTML = d.body_parts.map((bp, idx) => `
      <div class="bp-stat-tile">
        <h4>#${idx + 1} ${escapeHtml(bp.part_name)}</h4>
        <p><strong>Số người chọn:</strong> ${bp.count} (${bp.percent}%)</p>
        <p><strong>Triệu chứng nhiều nhất:</strong> ${escapeHtml(bp.top_symptom)}</p>
        <p><strong>Vùng chọn kèm tiếp:</strong> ${escapeHtml(bp.next_part)}</p>
      </div>`).join("");

    document.getElementById("list-top-articles").innerHTML = d.top_articles.map((a, idx) => `
      <div style="display:flex; justify-content:space-between; gap:0.6rem; padding:0.55rem 0; border-bottom:1px solid var(--border-color); font-size:0.9em;">
        <span><strong>#${idx + 1}</strong> ${escapeHtml(a.title)}</span>
        <strong style="color:#DC2626; white-space:nowrap;">❤️ ${a.likes_count}</strong>
      </div>`).join("") || "<p>Chưa có dữ liệu.</p>";

    const maxP = Math.max(...(d.top_portals.map((p) => p.count)), 1);
    document.getElementById("list-top-portals").innerHTML = d.top_portals.map((p) => `
      <div style="margin-bottom:0.75rem;">
        <div style="display:flex; justify-content:space-between; font-size:0.86em; font-weight:700; margin-bottom:4px;">
          <span>${escapeHtml(p.label)}</span><span>${p.count} (${p.percent}%)</span>
        </div>
        <div style="height:9px; background:var(--bg-muted); border-radius:999px; overflow:hidden;">
          <div style="height:100%; width:${Math.round((p.count / maxP) * 100)}%; background:var(--admin-blue); border-radius:999px;"></div>
        </div>
      </div>`).join("") || "<p>Chưa có dữ liệu.</p>";
  }

  let cachedUsers = [];
  let canEditUsers = false;
  const userSearchInp = document.getElementById("search-user-input");
  const udModal = document.getElementById("user-detail-modal");

  async function loadUsers(q = "") {
    const res = await fetch(`/api/admin/users?q=${encodeURIComponent(q)}`, { headers: authHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    cachedUsers = data.users || [];
    canEditUsers = Boolean(data.can_edit);

    const tbody = document.getElementById("user-table-body");
    tbody.innerHTML = cachedUsers.map((u, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td class="truncate" title="${escapeHtml(u.full_name)}">${escapeHtml(u.full_name)}</td>
        <td>${escapeHtml(u.phone)}</td>
        <td>${escapeHtml(u.last_access || u.status)}</td>
        <td><button type="button" class="btn-secondary btn-sm btn-open-ud" data-id="${u.id}">...</button></td>
      </tr>`).join("") || `<tr><td colspan="5">Không tìm thấy tài khoản nào.</td></tr>`;

    tbody.querySelectorAll(".btn-open-ud").forEach((btn) => {
      btn.addEventListener("click", () => {
        const u = cachedUsers.find((x) => x.id === Number(btn.getAttribute("data-id")));
        if (!u) return;
        document.getElementById("ud-id").value = u.id;
        document.getElementById("ud-name").value = u.full_name || "";
        document.getElementById("ud-dob").value = u.dob || "";
        document.getElementById("ud-address").value = u.address || "";
        document.getElementById("ud-cccd").value = u.cccd || "";
        document.getElementById("ud-phone").value = u.phone || "";
        document.getElementById("ud-email").value = u.email || "";
        document.getElementById("ud-pass").value = u.password_display || "********";
        document.getElementById("ud-last").value = u.last_access || "-";

        ["ud-name", "ud-dob", "ud-address", "ud-phone", "ud-email"].forEach((id) => {
          document.getElementById(id).readOnly = !canEditUsers;
        });
        document.getElementById("btn-ud-save").classList.toggle("hidden", !canEditUsers);
        document.getElementById("btn-ud-delete").classList.toggle("hidden", !canEditUsers);
        udModal.classList.remove("hidden");
      });
    });
  }

  let uTimer = null;
  userSearchInp.addEventListener("input", (e) => {
    clearTimeout(uTimer);
    uTimer = setTimeout(() => loadUsers(e.target.value.trim()), 250);
  });

  document.getElementById("btn-ud-close").addEventListener("click", () => udModal.classList.add("hidden"));
  document.getElementById("btn-ud-save").addEventListener("click", async () => {
    const payload = {
      id: Number(document.getElementById("ud-id").value),
      full_name: document.getElementById("ud-name").value.trim(),
      dob: document.getElementById("ud-dob").value,
      address: document.getElementById("ud-address").value.trim(),
      phone: document.getElementById("ud-phone").value.trim(),
      email: document.getElementById("ud-email").value.trim()
    };
    const res = await fetch("/api/admin/users/update", { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
    const d = await res.json();
    if (d.success) {
      udModal.classList.add("hidden");
      loadUsers(userSearchInp.value.trim());
      alert("Đã cập nhật tài khoản người dùng!");
    } else alert(d.error || "Lỗi cập nhật.");
  });

  document.getElementById("btn-ud-delete").addEventListener("click", async () => {
    if (!confirm("Bạn chắc chắn muốn xóa tài khoản người dùng này?")) return;
    const id = Number(document.getElementById("ud-id").value);
    const res = await fetch("/api/admin/users/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id }) });
    const d = await res.json();
    if (d.success) {
      udModal.classList.add("hidden");
      loadUsers(userSearchInp.value.trim());
    } else alert(d.error || "Lỗi xóa.");
  });

  let cachedManagers = [];
  const mmModal = document.getElementById("manager-modal");

  async function loadManagers() {
    const res = await fetch("/api/admin/managers", { headers: authHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    cachedManagers = data.managers || [];
    const tbody = document.getElementById("manager-table-body");
    tbody.innerHTML = cachedManagers.map((m, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td><strong>${escapeHtml(m.username)}</strong></td>
        <td class="truncate" title="${escapeHtml(m.full_name)}">${escapeHtml(m.full_name)}</td>
        <td>${escapeHtml(m.unit || "-")} / ${escapeHtml(m.position || "-")}</td>
        <td>${escapeHtml(m.contact || "-")}</td>
        <td>${m.role === "super_admin" ? "Quản trị tổng" : "Quản trị viên"}</td>
        <td style="display:flex; gap:6px;">
          <button type="button" class="btn-secondary btn-sm btn-edit-mgr" data-id="${m.id}">Sửa</button>
          ${m.id !== currentAdmin.id ? `<button type="button" class="btn-danger btn-sm btn-del-mgr" data-id="${m.id}">Xóa</button>` : ""}
        </td>
      </tr>`).join("");

    tbody.querySelectorAll(".btn-edit-mgr").forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = cachedManagers.find((x) => x.id === Number(btn.getAttribute("data-id")));
        if (!m) return;
        document.getElementById("mm-title").textContent = "Chỉnh sửa tài khoản Quản trị";
        document.getElementById("mm-id").value = m.id;
        document.getElementById("mm-username").value = m.username;
        document.getElementById("mm-username").readOnly = true;
        document.getElementById("mm-pass-label").textContent = "Mật khẩu mới (Để trống nếu không đổi)";
        document.getElementById("mm-password").value = "";
        document.getElementById("mm-fullname").value = m.full_name || "";
        document.getElementById("mm-dob").value = m.dob || "";
        document.getElementById("mm-cccd").value = m.cccd || "";
        document.getElementById("mm-unit").value = m.unit || "";
        document.getElementById("mm-pos").value = m.position || "";
        document.getElementById("mm-contact").value = m.contact || "";
        mmModal.classList.remove("hidden");
      });
    });

    tbody.querySelectorAll(".btn-del-mgr").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Xóa tài khoản quản trị này?")) return;
        const r = await fetch("/api/admin/managers/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: Number(btn.getAttribute("data-id")) }) });
        const d = await r.json();
        if (d.success) loadManagers(); else alert(d.error);
      });
    });
  }

  document.getElementById("btn-open-create-manager").addEventListener("click", () => {
    document.getElementById("mm-title").textContent = "Tạo tài khoản Quản trị mới";
    document.getElementById("mm-id").value = "";
    document.getElementById("mm-username").value = "";
    document.getElementById("mm-username").readOnly = false;
    document.getElementById("mm-pass-label").textContent = "Mật khẩu *";
    document.getElementById("mm-password").value = "";
    document.getElementById("mm-fullname").value = "";
    document.getElementById("mm-dob").value = "";
    document.getElementById("mm-cccd").value = "";
    document.getElementById("mm-unit").value = "";
    document.getElementById("mm-pos").value = "";
    document.getElementById("mm-contact").value = "";
    mmModal.classList.remove("hidden");
  });

  document.getElementById("btn-mm-close").addEventListener("click", () => mmModal.classList.add("hidden"));
  document.getElementById("btn-mm-submit").addEventListener("click", async () => {
    const editId = document.getElementById("mm-id").value;
    const payload = {
      username: document.getElementById("mm-username").value.trim(),
      password: document.getElementById("mm-password").value.trim(),
      full_name: document.getElementById("mm-fullname").value.trim(),
      dob: document.getElementById("mm-dob").value,
      cccd: document.getElementById("mm-cccd").value.trim(),
      unit: document.getElementById("mm-unit").value.trim(),
      position: document.getElementById("mm-pos").value.trim(),
      contact: document.getElementById("mm-contact").value.trim()
    };
    const url = editId ? "/api/admin/managers/update" : "/api/admin/managers/create";
    if (editId) payload.id = Number(editId);
    const r = await fetch(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
    const d = await r.json();
    if (d.success) {
      mmModal.classList.add("hidden");
      loadManagers();
      alert(editId ? "Đã cập nhật thông tin quản trị!" : "Đã tạo tài khoản quản trị mới!");
    } else alert(d.error || "Lỗi lưu tài khoản quản trị.");
  });

  const editor = document.getElementById("art-editor");
  document.querySelectorAll(".rte-btn[data-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      editor.focus();
      document.execCommand(btn.getAttribute("data-cmd"), false, null);
    });
  });
  document.getElementById("rte-fontsize").addEventListener("change", (e) => {
    if (!e.target.value) return;
    editor.focus();
    document.execCommand("fontSize", false, e.target.value);
    e.target.value = "";
  });
  document.getElementById("rte-color").addEventListener("input", (e) => {
    editor.focus();
    document.execCommand("foreColor", false, e.target.value);
  });
  document.getElementById("rte-bg").addEventListener("input", (e) => {
    editor.focus();
    document.execCommand("hiliteColor", false, e.target.value);
  });
  let lhState = 0;
  const lhValues = ["1.6", "1.9", "2.2", "1.3"];
  document.getElementById("rte-lineheight").addEventListener("click", () => {
    lhState = (lhState + 1) % lhValues.length;
    editor.style.lineHeight = lhValues[lhState];
  });
  document.getElementById("rte-insert-link").addEventListener("click", () => {
    const url = prompt("Nhập đường dẫn URL (ví dụ https://moh.gov.vn):");
    if (url) {
      editor.focus();
      document.execCommand("createLink", false, url);
    }
  });
  document.getElementById("rte-insert-img").addEventListener("click", () => {
    const url = prompt("Nhập đường dẫn ảnh (ví dụ assets/banner-medcare.png hoặc URL):");
    if (url) {
      editor.focus();
      document.execCommand("insertImage", false, url);
    }
  });

  const fileInp = document.getElementById("art-image-file");
  document.getElementById("btn-upload-art-img").addEventListener("click", () => fileInp.click());
  fileInp.addEventListener("change", () => {
    const file = fileInp.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      const res = await fetch("/api/articles/upload-image", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ data_url: reader.result })
      });
      const d = await res.json();
      if (d.success) {
        document.getElementById("art-image").value = d.url;
        alert("Tải ảnh minh họa lên thành công!");
      } else alert(d.error || "Không thể tải ảnh.");
    };
    reader.readAsDataURL(file);
  });

  function switchInfoSubTab(tabId, reload = true) {
    document.querySelectorAll(".info-tabs .tab-btn").forEach((b) => b.classList.toggle("active", b.getAttribute("data-tab") === tabId));
    document.querySelectorAll(".info-tab-content").forEach((c) => c.classList.toggle("active", c.id === tabId));
    if (!reload) return;
    if (tabId === "tab-feedback") loadFeedbackOnly();
    else if (tabId === "tab-add-news") { /* form thêm bài không cần reload */ }
    else loadArticlesHistory();
  }
  document.querySelectorAll(".info-tabs .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchInfoSubTab(btn.getAttribute("data-tab"), true));
  });

  document.getElementById("btn-save-article").addEventListener("click", async () => {
    const editId = document.getElementById("art-edit-id").value;
    const payload = {
      title: document.getElementById("art-title").value.trim(),
      disease_tags: document.getElementById("art-tags").value.trim(),
      image_url: document.getElementById("art-image").value.trim() || "assets/banner-medcare.png",
      content_html: editor.innerHTML.trim(),
      source_url: document.getElementById("art-source").value.trim()
    };
    const url = editId ? "/api/articles/update" : "/api/articles/create";
    if (editId) payload.id = Number(editId);
    const res = await fetch(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(payload) });
    const d = await res.json();
    if (d.success) {
      alert(d.status === "pending" ? "Đã gửi bài vào hàng chờ Duyệt báo!" : "Đã lưu & xuất bản bài báo thành công!");
      resetArticleForm();
      loadInfoTabData();
      loadDashboard();
    } else alert(d.error || "Không thể lưu bài báo.");
  });

  function resetArticleForm() {
    document.getElementById("art-edit-id").value = "";
    document.getElementById("art-title").value = "";
    document.getElementById("art-tags").value = "";
    document.getElementById("art-image").value = "assets/banner-medcare.png";
    document.getElementById("art-source").value = "";
    editor.innerHTML = "";
    document.getElementById("btn-cancel-edit-art").classList.add("hidden");
  }
  document.getElementById("btn-cancel-edit-art").addEventListener("click", resetArticleForm);

  document.getElementById("btn-fetch-rss").addEventListener("click", async () => {
    const res = await fetch("/api/rss/fetch", { method: "POST", headers: authHeaders(), body: JSON.stringify({}) });
    const d = await res.json();
    alert(d.message || d.error);
    loadDashboard();
  });

  async function loadArticlesHistory() {
    const canEdit = hasAdminPerm("edit_news");
    const r1 = await fetch("/api/articles?status=all", { headers: authHeaders() });
    if (r1.ok) {
      const { articles } = await r1.json();
      const histBox = document.getElementById("admin-articles-history");
      histBox.innerHTML = articles.map((a) => `
        <details class="news-item liquid-glass">
          <summary class="news-summary">
            <img src="${escapeHtml(a.image_url)}" class="news-thumb" onerror="this.onerror=null;this.src='assets/banner-medcare.png'" />
            <div class="news-meta">
              <div class="news-title">[${escapeHtml(a.status.toUpperCase())}] ${escapeHtml(a.title)}</div>
              <div class="news-excerpt">${escapeHtml(a.summary)}</div>
            </div>
          </summary>
          <div class="news-content">
            <div>${a.content_html}</div>
            <div class="news-footer-bar">
              <small>${escapeHtml(a.source_text)} | ❤️ ${a.likes_count}</small>
              ${canEdit ? `<div style="display:flex; gap:6px;">
                <button type="button" class="btn-secondary btn-sm btn-edit-art" data-id="${a.id}">Sửa</button>
                <button type="button" class="btn-danger btn-sm btn-del-art" data-id="${a.id}">Xóa</button>
              </div>` : ""}
            </div>
          </div>
        </details>`).join("");

      histBox.querySelectorAll(".btn-edit-art").forEach((b) => {
        b.addEventListener("click", () => {
          const art = articles.find((x) => x.id === Number(b.getAttribute("data-id")));
          if (!art) return;
          document.getElementById("art-edit-id").value = art.id;
          document.getElementById("art-title").value = art.title;
          document.getElementById("art-tags").value = art.disease_tags || "";
          document.getElementById("art-image").value = art.image_url || "";
          document.getElementById("art-source").value = art.source_url || "";
          editor.innerHTML = art.content_html;
          document.getElementById("btn-cancel-edit-art").classList.remove("hidden");
          switchInfoSubTab("tab-add-news", false);
        });
      });
      histBox.querySelectorAll(".btn-del-art").forEach((b) => {
        b.addEventListener("click", async () => {
          if (!confirm("Xóa bài viết này?")) return;
          const dr = await fetch("/api/articles/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: Number(b.getAttribute("data-id")) }) });
          const dd = await dr.json();
          if (dd.success) loadArticlesHistory(); else alert(dd.error);
        });
      });

      const liked = [...articles].filter((a) => a.likes_count > 0).sort((a, b) => b.likes_count - a.likes_count);
      document.getElementById("admin-liked-list").innerHTML = liked.map((a) => `
        <div class="news-item liquid-glass" style="display:flex; justify-content:space-between; align-items:center; gap:0.75rem;">
          <strong>${escapeHtml(a.title)}</strong>
          <strong style="color:#DC2626; white-space:nowrap;">❤️ ${a.likes_count}</strong>
        </div>`).join("") || "<p>Chưa có bài báo nào được thả tim.</p>";
    }
  }

  async function loadFeedbackOnly() {
    const r2 = await fetch("/api/feedback", { headers: authHeaders() });
    if (r2.ok) {
      const { feedbacks } = await r2.json();
      document.getElementById("admin-feedback-list").innerHTML = feedbacks.map((f) => `
        <details class="news-item liquid-glass">
          <summary class="news-summary"><strong>${escapeHtml(f.user_name)} (${escapeHtml(f.user_identifier)})</strong> — <span style="font-weight:400;">${escapeHtml(f.content.slice(0, 65))}...</span></summary>
          <div class="news-content"><p>${escapeHtml(f.content)}</p><small style="color:var(--text-muted);">Gửi lúc: ${escapeHtml(f.created_at)}</small></div>
        </details>`).join("") || "<p>Chưa có câu hỏi phản ánh nào.</p>";
    }
  }

  function loadInfoTabData() {
    loadArticlesHistory();
    loadFeedbackOnly();
  }

  let _adminDiseaseTimer = null;
  document.getElementById("admin-disease-search").addEventListener("input", (e) => {
    const q = e.target.value.trim();
    clearTimeout(_adminDiseaseTimer);
    _adminDiseaseTimer = setTimeout(async () => {
      const r = await fetch(`/api/articles?status=all&q=${encodeURIComponent(q)}`, { headers: authHeaders() });
      const d = await r.json();
      document.getElementById("admin-disease-results").innerHTML = (d.articles || []).map((a) => `
        <div class="news-item liquid-glass"><strong>${escapeHtml(a.title)}</strong><p style="font-size:0.88em;">${escapeHtml(a.summary)}</p></div>`).join("") || "<p>Không có kết quả.</p>";
    }, 300);
  });

  async function loadPendingArticles() {
    const res = await fetch("/api/articles?status=pending", { headers: authHeaders() });
    if (!res.ok) return;
    const { articles } = await res.json();
    const box = document.getElementById("pending-articles-list");
    if (!articles || articles.length === 0) {
      box.innerHTML = `<p style="color:var(--text-muted);">Hiện không có bài báo nào chờ duyệt.</p>`;
      return;
    }
    box.innerHTML = articles.map((a) => `
      <details class="news-item liquid-glass" open>
        <summary class="news-summary">
          <img src="${escapeHtml(a.image_url)}" class="news-thumb" onerror="this.onerror=null;this.src='assets/banner-medcare.png'" />
          <div class="news-meta">
            <div class="news-title">${escapeHtml(a.title)}</div>
            <div class="news-excerpt">Tác giả: ${escapeHtml(a.author_name)} | ${escapeHtml(a.source_text)}</div>
          </div>
        </summary>
        <div class="news-content">
          <div>${a.content_html}</div>
          <div class="news-footer-bar">
            <button type="button" class="btn-success btn-sm btn-approve-art" data-id="${a.id}" data-act="approve">✅ Duyệt đăng lên User Web</button>
            <button type="button" class="btn-danger btn-sm btn-approve-art" data-id="${a.id}" data-act="reject">❌ Từ chối</button>
          </div>
        </div>
      </details>`).join("");

    box.querySelectorAll(".btn-approve-art").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const r = await fetch("/api/articles/approve", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ id: Number(btn.getAttribute("data-id")), action: btn.getAttribute("data-act") })
        });
        const d = await r.json();
        if (d.success) {
          loadPendingArticles();
          loadDashboard();
        } else alert(d.error);
      });
    });
  }

  async function loadAuthority() {
    const res = await fetch("/api/admin/managers", { headers: authHeaders() });
    if (!res.ok) return;
    const { managers } = await res.json();
    const tbody = document.getElementById("authority-table-body");
    tbody.innerHTML = managers.map((m) => {
      const p = m.perms || {};
      const dis = m.role === "super_admin" ? "disabled checked" : "";
      return `
        <tr>
          <td><strong>${escapeHtml(m.username)}</strong><br/><small>${escapeHtml(m.full_name)}</small></td>
          <td>${m.role === "super_admin" ? "Quản trị tổng" : "Admin"}</td>
          <td><input type="checkbox" class="auth-cb-users" data-id="${m.id}" ${p.edit_users ? "checked" : ""} ${dis} /></td>
          <td><input type="checkbox" class="auth-cb-news" data-id="${m.id}" ${p.edit_news ? "checked" : ""} ${dis} /></td>
          <td><input type="checkbox" class="auth-cb-backup" data-id="${m.id}" ${p.backup ? "checked" : ""} ${dis} /></td>
          <td>${m.role === "super_admin" ? "Full" : `<button type="button" class="btn-primary btn-sm btn-save-auth" data-id="${m.id}">Lưu</button>`}</td>
        </tr>`;
    }).join("");

    tbody.querySelectorAll(".btn-save-auth").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.getAttribute("data-id"));
        const perms = {
          edit_users: tbody.querySelector(`.auth-cb-users[data-id="${id}"]`).checked,
          edit_news: tbody.querySelector(`.auth-cb-news[data-id="${id}"]`).checked,
          backup: tbody.querySelector(`.auth-cb-backup[data-id="${id}"]`).checked,
          approve_news: false,
          authority: false,
          manage_admins: false
        };
        const r = await fetch("/api/admin/managers/update", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id, perms }) });
        const d = await r.json();
        if (d.success) alert("Đã cập nhật quyền hạn!"); else alert(d.error);
      });
    });
  }

  async function loadBackups() {
    const res = await fetch("/api/admin/backups", { headers: authHeaders() });
    if (!res.ok) return;
    const { backups } = await res.json();
    document.getElementById("backup-table-body").innerHTML = backups.map((b) => `
      <tr>
        <td>${escapeHtml(b.filename)}</td>
        <td>${b.size_kb} KB</td>
        <td>${escapeHtml(b.created_at)}</td>
        <td><a href="/api/admin/backup/download?file=${encodeURIComponent(b.filename)}&token=${encodeURIComponent(token)}" class="btn-secondary btn-sm">⬇ Tải xuống</a></td>
      </tr>`).join("") || `<tr><td colspan="4">Chưa có bản sao lưu nào.</td></tr>`;
  }

  document.getElementById("btn-create-backup").addEventListener("click", async () => {
    const r = await fetch("/api/admin/backup/create", { method: "POST", headers: authHeaders(), body: JSON.stringify({}) });
    const d = await r.json();
    if (d.success) {
      alert("Đã tạo bản sao lưu thành công: " + d.filename);
      loadBackups();
    } else alert(d.error || "Không thể tạo sao lưu.");
  });
});
