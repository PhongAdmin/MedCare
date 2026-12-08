/**
 * MedCare VN v0.0.1.2-fix-web - User Web & Login Logic
 */

const BODY_PART_SYMPTOMS = {
  head: {
    label: "Đầu, Mắt & Tai Mũi Họng",
    chips: ["Đau đầu", "Chóng mặt, hoa mắt", "Ù tai, nghe kém", "Mờ mắt, nhức mắt", "Mất ngủ kéo dài"]
  },
  neck: {
    label: "Cổ, Họng & Hô hấp trên",
    chips: ["Đau rát họng", "Ho khan kéo dài", "Khàn tiếng", "Đau mỏi cổ gáy"]
  },
  chest: {
    label: "Ngực, Tim mạch & Phổi",
    chips: ["Đau tức ngực", "Khó thở khi gắng sức", "Tim đập nhanh, hồi hộp", "Ho có đờm"]
  },
  abdomen: {
    label: "Bụng, Dạ dày & Gan mật",
    chips: ["Đau thượng vị", "Ợ hơi, ợ chua", "Đầy bụng chậm tiêu", "Rối loạn tiêu hóa"]
  },
  "limbs-upper": {
    label: "Vai, Cột sống & Cánh tay",
    chips: ["Đau khớp vai", "Tê bì cánh tay", "Cứng khớp buổi sáng", "Đau thắt lưng"]
  },
  "limbs-lower": {
    label: "Khớp gối, Chân & Bàn chân",
    chips: ["Đau khớp gối", "Lạo xạo khớp gối", "Nặng chân, nổi gân xanh", "Tê buốt bàn chân"]
  }
};

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getGuestClientId() {
  let gid = localStorage.getItem("medcare_guest_id");
  if (!gid) {
    gid = "Khach_" + Math.random().toString(36).slice(2, 8);
    localStorage.setItem("medcare_guest_id", gid);
  }
  return gid;
}

function getActiveUserIdentifier() {
  try {
    const u = JSON.parse(localStorage.getItem("medcare_user") || "null");
    if (u && u.cccd) return u.cccd;
  } catch (e) {}
  return getGuestClientId();
}

function initA11y() {
  const htmlEl = document.documentElement;
  const rootPx = parseFloat(window.getComputedStyle(htmlEl).fontSize) || 16;
  const infoEl = document.getElementById("device-font-info");
  if (infoEl) {
    infoEl.textContent = `${Math.round(rootPx)}px (tự thích ứng theo máy)`;
  }

  const slider = document.getElementById("font-scale-slider");
  const valBadge = document.getElementById("font-scale-val");
  let logTimer = null;

  function applyScale(val, shouldLog) {
    const safeVal = Math.min(Math.max(Math.round((Number(val) || 100) / 5) * 5, 100), 150);
    if (valBadge) valBadge.textContent = safeVal + "%";
    htmlEl.style.setProperty("--user-font-scale", (safeVal / 100).toFixed(2));
    localStorage.setItem("medcare_scale", String(safeVal));
    if (shouldLog) {
      clearTimeout(logTimer);
      logTimer = setTimeout(() => {
        fetch(`/api/log?type=scale&val=${safeVal}&user=${encodeURIComponent(getActiveUserIdentifier())}`).catch(() => {});
      }, 650);
    }
  }

  if (slider) {
    const saved = localStorage.getItem("medcare_scale") || "100";
    slider.value = saved;
    applyScale(saved, false);
    slider.addEventListener("input", (e) => applyScale(e.target.value, true));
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
  initA11y();

  document.querySelectorAll(".auto-expand").forEach((el) => {
    const resize = () => {
      el.style.height = "auto";
      el.style.height = Math.max(48, el.scrollHeight) + "px";
    };
    el.addEventListener("input", resize);
  });

  const loginFormPage = document.getElementById("user-login-form");
  const regFormPage = document.getElementById("user-register-form");
  if (loginFormPage && regFormPage) {
    const loginBox = document.getElementById("page-login-box");
    const regBox = document.getElementById("page-register-box");
    const alertBox = document.getElementById("user-auth-alert");

    function showAuthAlert(msg, type) {
      alertBox.textContent = msg;
      alertBox.className = `auth-alert ${type || "error"}`;
      alertBox.classList.remove("hidden");
    }

    const existingTok = localStorage.getItem("medcare_user_token");
    if (existingTok) {
      fetch("/api/user/me", { headers: { Authorization: `Bearer ${existingTok}` } })
        .then((r) => { if (r.ok) window.location.href = "index.html"; })
        .catch(() => {});
    }

    const params = new URLSearchParams(window.location.search);
    if (params.get("mode") === "register") {
      loginBox.classList.add("hidden");
      regBox.classList.remove("hidden");
    }

    document.getElementById("btn-switch-register").addEventListener("click", () => {
      alertBox.classList.add("hidden");
      loginBox.classList.add("hidden");
      regBox.classList.remove("hidden");
    });

    document.getElementById("btn-switch-login").addEventListener("click", () => {
      alertBox.classList.add("hidden");
      regBox.classList.add("hidden");
      loginBox.classList.remove("hidden");
    });

    loginFormPage.addEventListener("submit", async (e) => {
      e.preventDefault();
      const cccd = document.getElementById("login-cccd").value.trim();
      const password = document.getElementById("login-password").value;
      try {
        const res = await fetch("/api/user/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cccd, password })
        });
        const data = await res.json();
        if (!res.ok || !data.success) {
          showAuthAlert(data.error || "Đăng nhập thất bại.", "error");
          return;
        }
        localStorage.setItem("medcare_user_token", data.token);
        localStorage.setItem("medcare_user", JSON.stringify(data.user));
        showAuthAlert("Đăng nhập thành công! Đang chuyển về Trang chủ...", "success");
        setTimeout(() => { window.location.href = "index.html"; }, 500);
      } catch (err) {
        showAuthAlert("Không thể kết nối máy chủ.", "error");
      }
    });

    regFormPage.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pass = document.getElementById("reg-pass").value;
      const pass2 = document.getElementById("reg-pass2").value;
      if (pass !== pass2) {
        showAuthAlert("Mật khẩu xác nhận không khớp!", "error");
        return;
      }
      const payload = {
        full_name: document.getElementById("reg-name").value.trim(),
        dob: document.getElementById("reg-dob").value,
        address: document.getElementById("reg-address").value.trim(),
        cccd: document.getElementById("reg-cccd").value.trim(),
        phone: document.getElementById("reg-phone").value.trim(),
        email: document.getElementById("reg-email").value.trim(),
        password: pass
      };
      try {
        const res = await fetch("/api/user/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok || !data.success) {
          showAuthAlert(data.error || "Đăng ký thất bại.", "error");
          return;
        }
        localStorage.setItem("medcare_user_token", data.token);
        localStorage.setItem("medcare_user", JSON.stringify(data.user));
        showAuthAlert("Đăng ký thành công! Đang chuyển về Trang chủ...", "success");
        setTimeout(() => { window.location.href = "index.html"; }, 600);
      } catch (err) {
        showAuthAlert("Không thể kết nối máy chủ.", "error");
      }
    });
    return;
  }

  const VIEW_HASH_MAP = {
    "view-home": "#home",
    "view-symptoms": "#symptoms",
    "view-bodymap": "#bodymap",
    "view-news": "#news",
    "view-feedback": "#feedback"
  };
  const HASH_VIEW_MAP = {
    "#home": "view-home",
    "#symptoms": "view-symptoms",
    "#bodymap": "view-bodymap",
    "#news": "view-news",
    "#feedback": "view-feedback"
  };

  const navBtns = document.querySelectorAll(".bottom-nav .nav-btn");
  const views = document.querySelectorAll("#main-content .view-section");

  function switchView(viewId, updateHash = true, openArticleId = null) {
    if (!VIEW_HASH_MAP[viewId]) viewId = "view-home";
    views.forEach((v) => v.classList.toggle("active", v.id === viewId));
    navBtns.forEach((b) => b.classList.toggle("active", b.getAttribute("data-view") === viewId));
    if (updateHash && window.location.hash !== VIEW_HASH_MAP[viewId]) {
      window.location.hash = VIEW_HASH_MAP[viewId];
    }
    window.scrollTo({ top: 0, behavior: "auto" });
    if (viewId === "view-news") loadApprovedNews(document.getElementById("news-search").value.trim(), openArticleId);
    if (viewId === "view-symptoms") loadPopularSymptoms();
  }

  navBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.getAttribute("data-view"), true));
  });

  const brandHomeLink = document.getElementById("brand-home-link");
  if (brandHomeLink) {
    brandHomeLink.addEventListener("click", (e) => {
      e.preventDefault();
      switchView("view-home", true);
    });
  }

  document.querySelectorAll(".feature-box[data-goto]").forEach((box) => {
    box.addEventListener("click", () => switchView(box.getAttribute("data-goto"), true));
  });

  window.addEventListener("hashchange", () => {
    const target = HASH_VIEW_MAP[window.location.hash] || "view-home";
    switchView(target, false);
  });

  const trigger = document.getElementById("user-info-trigger");
  const dropdown = document.getElementById("user-info-dropdown");
  if (trigger && dropdown) {
    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      dropdown.classList.toggle("hidden");
    });
    document.addEventListener("click", (e) => {
      if (!dropdown.contains(e.target) && !trigger.contains(e.target)) {
        dropdown.classList.add("hidden");
      }
    });
  }

  let currentUser = null;
  function renderUserState(user) {
    currentUser = user;
    const loggedOutView = document.getElementById("logged-out-view");
    const loggedInView = document.getElementById("logged-in-view");
    const triggerName = document.getElementById("trigger-username");
    if (!user) {
      if (triggerName) triggerName.textContent = "Khách";
      if (loggedOutView) loggedOutView.classList.remove("hidden");
      if (loggedInView) loggedInView.classList.add("hidden");
      return;
    }
    if (triggerName) triggerName.textContent = user.full_name;
    if (loggedOutView) loggedOutView.classList.add("hidden");
    if (loggedInView) loggedInView.classList.remove("hidden");
    document.getElementById("profile-name").textContent = user.full_name || "-";
    document.getElementById("profile-cccd").textContent = user.cccd || "-";
    document.getElementById("profile-dob").textContent = user.dob || "-";
    document.getElementById("profile-phone").textContent = user.phone || "-";
    document.getElementById("profile-address").textContent = user.address || "-";
    document.getElementById("profile-email").textContent = user.email || "Chưa có";
  }

  async function verifyUserSession() {
    const token = localStorage.getItem("medcare_user_token");
    if (!token) {
      renderUserState(null);
      return;
    }
    try {
      const res = await fetch("/api/user/me", { headers: { Authorization: `Bearer ${token}` } });
      if (!res.ok) {
        localStorage.removeItem("medcare_user_token");
        localStorage.removeItem("medcare_user");
        renderUserState(null);
        return;
      }
      const data = await res.json();
      localStorage.setItem("medcare_user", JSON.stringify(data.user));
      renderUserState(data.user);
    } catch {
      renderUserState(JSON.parse(localStorage.getItem("medcare_user") || "null"));
    }
  }
  verifyUserSession();

  const btnLogout = document.getElementById("btn-logout");
  if (btnLogout) {
    btnLogout.addEventListener("click", async () => {
      const token = localStorage.getItem("medcare_user_token");
      if (token) {
        await fetch("/api/logout", { method: "POST", headers: { Authorization: `Bearer ${token}` } }).catch(() => {});
      }
      localStorage.removeItem("medcare_user_token");
      localStorage.removeItem("medcare_user");
      renderUserState(null);
      dropdown.classList.add("hidden");
    });
  }

  const editModal = document.getElementById("edit-profile-modal");
  const btnEditProfile = document.getElementById("btn-edit-profile");
  const btnCloseEdit = document.getElementById("btn-close-edit");
  const btnSaveProfile = document.getElementById("btn-save-profile");

  if (btnEditProfile && editModal) {
    btnEditProfile.addEventListener("click", () => {
      if (!currentUser) return;
      document.getElementById("edit-name").value = currentUser.full_name || "";
      document.getElementById("edit-dob").value = currentUser.dob || "";
      document.getElementById("edit-address").value = currentUser.address || "";
      document.getElementById("edit-cccd").value = currentUser.cccd || "";
      document.getElementById("edit-phone").value = currentUser.phone || "";
      document.getElementById("edit-email").value = currentUser.email || "";
      document.getElementById("edit-new-pass").value = "";
      document.querySelectorAll("#edit-profile-modal input:not(#edit-cccd)").forEach((inp) => (inp.readOnly = true));
      document.querySelectorAll(".btn-edit-field").forEach((b) => (b.textContent = "Thay đổi"));
      dropdown.classList.add("hidden");
      editModal.classList.remove("hidden");
    });
  }

  if (btnCloseEdit) btnCloseEdit.addEventListener("click", () => editModal.classList.add("hidden"));

  document.querySelectorAll(".btn-edit-field").forEach((btn) => {
    btn.addEventListener("click", () => {
      const inp = document.getElementById(btn.getAttribute("data-target"));
      inp.readOnly = false;
      inp.focus();
      btn.textContent = "Đang sửa";
    });
  });

  if (btnSaveProfile) {
    btnSaveProfile.addEventListener("click", async () => {
      const token = localStorage.getItem("medcare_user_token");
      const payload = {
        full_name: document.getElementById("edit-name").value.trim(),
        dob: document.getElementById("edit-dob").value,
        address: document.getElementById("edit-address").value.trim(),
        phone: document.getElementById("edit-phone").value.trim(),
        email: document.getElementById("edit-email").value.trim(),
        new_password: document.getElementById("edit-new-pass").value.trim()
      };
      try {
        const res = await fetch("/api/user/profile", {
          method: "POST",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
          localStorage.setItem("medcare_user", JSON.stringify(data.user));
          renderUserState(data.user);
          editModal.classList.add("hidden");
          alert("Cập nhật thông tin cá nhân thành công!");
        } else {
          alert(data.error || "Không thể cập nhật thông tin.");
        }
      } catch {
        alert("Lỗi kết nối máy chủ.");
      }
    });
  }

  let selectedPart = "head";
  let lastLoggedPart = null;
  const selectedChips = new Set();
  const partBtns = document.querySelectorAll(".part-btn");
  const svgZones = document.querySelectorAll(".body-zone");
  const chipBox = document.getElementById("symptom-chips");
  const partLabel = document.getElementById("current-part-label");
  const selectedListEl = document.getElementById("selected-chips-list");

  function renderSelectedTray() {
    if (!selectedListEl) return;
    if (selectedChips.size === 0) {
      selectedListEl.innerHTML = "Chưa chọn triệu chứng nào (sẽ tra cứu theo vùng cơ thể).";
      return;
    }
    selectedListEl.innerHTML = Array.from(selectedChips).map((s) => `
      <span class="symptom-chip selected" style="padding:3px 10px; min-height:28px; font-size:0.85em; margin:2px;">
        ${escapeHtml(s)} <button type="button" class="remove-chip-x" data-sym="${escapeHtml(s)}" style="background:none;border:none;color:#fff;font-weight:800;cursor:pointer;margin-left:4px;">×</button>
      </span>
    `).join("");
    selectedListEl.querySelectorAll(".remove-chip-x").forEach((x) => {
      x.addEventListener("click", () => {
        selectedChips.delete(x.getAttribute("data-sym"));
        renderPartChips(selectedPart);
        renderSelectedTray();
      });
    });
  }

  function renderPartChips(partKey) {
    if (!chipBox || !BODY_PART_SYMPTOMS[partKey]) return;
    chipBox.innerHTML = "";
    BODY_PART_SYMPTOMS[partKey].chips.forEach((sym) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "symptom-chip" + (selectedChips.has(sym) ? " selected" : "");
      btn.textContent = (selectedChips.has(sym) ? "✓ " : "+ ") + sym;
      btn.addEventListener("click", () => {
        if (selectedChips.has(sym)) selectedChips.delete(sym);
        else selectedChips.add(sym);
        renderPartChips(selectedPart);
        renderSelectedTray();
      });
      chipBox.appendChild(btn);
    });
  }

  let _lastPartLogTs = 0;
  function selectBodyPart(partKey, userClicked) {
    if (!BODY_PART_SYMPTOMS[partKey]) return;
    const now = Date.now();
    if (userClicked && lastLoggedPart && lastLoggedPart !== partKey && (now - _lastPartLogTs) > 3000) {
      _lastPartLogTs = now;
      const firstSym = Array.from(selectedChips)[0] || BODY_PART_SYMPTOMS[lastLoggedPart].chips[0];
      fetch("/api/analytics/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_type: "body_part",
          event_value: lastLoggedPart,
          extra: { next_part: partKey, symptom: firstSym },
          user: getActiveUserIdentifier()
        })
      }).catch(() => {});
    }
    selectedPart = partKey;
    if (userClicked) lastLoggedPart = partKey;

    partBtns.forEach((b) => b.classList.toggle("active", b.getAttribute("data-part") === partKey));
    svgZones.forEach((z) => z.classList.toggle("active", z.getAttribute("data-part") === partKey));
    if (partLabel) partLabel.textContent = BODY_PART_SYMPTOMS[partKey].label;
    renderPartChips(partKey);
  }

  partBtns.forEach((b) => b.addEventListener("click", () => selectBodyPart(b.getAttribute("data-part"), true)));
  svgZones.forEach((z) => z.addEventListener("click", () => selectBodyPart(z.getAttribute("data-part"), true)));
  if (chipBox) {
    selectBodyPart("head", false);
    renderSelectedTray();
  }

  const btnClearChips = document.getElementById("btn-clear-chips");
  if (btnClearChips) {
    btnClearChips.addEventListener("click", () => {
      selectedChips.clear();
      renderPartChips(selectedPart);
      renderSelectedTray();
    });
  }

  async function loadPopularSymptoms() {
    const row = document.getElementById("popular-symptoms-row");
    if (!row) return;
    try {
      const res = await fetch("/api/symptoms/popular");
      const data = await res.json();
      const chips = (data.popular || []).map((s) =>
        `<button type="button" class="symptom-chip pop-sym-btn" data-q="${escapeHtml(s)}" style="min-height:32px; padding:4px 10px; font-size:0.82em;">${escapeHtml(s)}</button>`
      ).join("");
      row.innerHTML = `<span style="font-size:0.84em; font-weight:700; color:var(--text-muted);">Tra cứu phổ biến:</span> ${chips}`;
      row.querySelectorAll(".pop-sym-btn").forEach((b) => {
        b.addEventListener("click", () => {
          const val = b.getAttribute("data-q");
          document.getElementById("symptom-input").value = val;
          performSymptomLookup(val);
        });
      });
    } catch {}
  }

  let _lookupInFlight = false;
  async function performSymptomLookup(queryText) {
    if (_lookupInFlight) return;
    _lookupInFlight = true;
    const box = document.getElementById("result-container");
    if (!box) { _lookupInFlight = false; return; }
    const q = (queryText || "").trim();
    box.innerHTML = "<p>Đang đối chiếu nguồn dữ liệu y khoa chính thống...</p>";
    try {
      const uid = getActiveUserIdentifier();
      const res = await fetch(`/api/medical-lookup?q=${encodeURIComponent(q)}&part=${encodeURIComponent(selectedPart)}&user=${encodeURIComponent(uid)}`);
      const data = await res.json();

      let html = "";
      if (data.is_emergency && data.emergency_message) {
        html += `<div class="emergency-alert-banner">${escapeHtml(data.emergency_message)}</div>`;
      }
      html += `<div class="medical-disclaimer-banner">${escapeHtml(data.disclaimer)} ${data.from_cache ? '<span style="float:right; font-weight:800; color:#0F766E;">⚡ Kết quả nhanh từ Cache</span>' : ''}</div>`;

      html += `<h3 class="mb-1" style="color:var(--med-primary-dark); font-size:1.02em;">🏛️ Cổng thông tin y tế chính thống liên kết:</h3>`;
      (data.official_portals || []).forEach((p) => {
        html += `
          <a href="${escapeHtml(p.url)}" target="_blank" rel="noopener noreferrer" class="form-control mb-1 portal-track-link" data-agency="${escapeHtml(p.agency)}" style="display:block; text-decoration:none; color:inherit;">
            <strong style="color:var(--med-primary-dark);">${escapeHtml(p.agency)} ↗</strong><br/>
            <small style="color:var(--text-secondary);">${escapeHtml(p.description)}</small>
          </a>`;
      });

      if (data.related_articles && data.related_articles.length > 0) {
        html += `<h3 class="mt-2 mb-1" style="color:var(--med-primary-dark); font-size:1.02em;">📰 Bài báo MedCare liên quan (Bấm để đọc toàn văn):</h3>`;
        data.related_articles.forEach((a) => {
          html += `
            <button type="button" class="feature-box w-100 mb-1 btn-open-rel-article" data-art-id="${a.id}" style="padding:0.85rem;">
              <strong style="color:var(--med-primary-dark);">${escapeHtml(a.title)}</strong>
              <span style="font-size:0.86em; color:var(--text-secondary);">${escapeHtml(a.summary)}</span>
            </button>`;
        });
      }

      box.innerHTML = html;
      box.querySelectorAll(".portal-track-link").forEach((lnk) => {
        lnk.addEventListener("click", () => {
          fetch("/api/analytics/event", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ event_type: "portal_click", event_value: lnk.getAttribute("data-agency"), user: uid })
          }).catch(() => {});
        });
      });

      box.querySelectorAll(".btn-open-rel-article").forEach((btn) => {
        btn.addEventListener("click", () => {
          const aid = Number(btn.getAttribute("data-art-id"));
          likedOnlyMode = false;
          syncNewsFilterButtons();
          document.getElementById("news-search").value = "";
          switchView("view-news", true, aid);
        });
      });
    } catch {
      box.innerHTML = `<div class="auth-alert error">Không thể kết nối máy chủ tra cứu.</div>`;
    } finally {
      _lookupInFlight = false;
    }
  }

  const symptomForm = document.getElementById("symptom-form");
  if (symptomForm) {
    symptomForm.addEventListener("submit", (e) => {
      e.preventDefault();
      performSymptomLookup(document.getElementById("symptom-input").value);
    });
  }

  const btnBodySearch = document.getElementById("btn-bodymap-search");
  if (btnBodySearch) {
    btnBodySearch.addEventListener("click", () => {
      const queryText = selectedChips.size > 0
        ? Array.from(selectedChips).join(", ")
        : BODY_PART_SYMPTOMS[selectedPart].label;
      fetch("/api/analytics/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_type: "body_part",
          event_value: selectedPart,
          extra: { symptom: Array.from(selectedChips)[0] || BODY_PART_SYMPTOMS[selectedPart].chips[0] },
          user: getActiveUserIdentifier()
        })
      }).catch(() => {});
      document.getElementById("symptom-input").value = queryText;
      switchView("view-symptoms", true);
      performSymptomLookup(queryText);
    });
  }

  const newsList = document.getElementById("news-list");
  const newsSearch = document.getElementById("news-search");
  const tabAll = document.getElementById("news-tab-all");
  const tabLiked = document.getElementById("news-tab-liked");
  let likedOnlyMode = false;
  let newsTimer = null;

  function syncNewsFilterButtons() {
    if (tabAll) tabAll.classList.toggle("active", !likedOnlyMode);
    if (tabLiked) tabLiked.classList.toggle("active", likedOnlyMode);
  }

  if (tabAll && tabLiked) {
    tabAll.addEventListener("click", () => {
      likedOnlyMode = false;
      syncNewsFilterButtons();
      loadApprovedNews(newsSearch ? newsSearch.value.trim() : "");
    });
    tabLiked.addEventListener("click", () => {
      likedOnlyMode = true;
      syncNewsFilterButtons();
      loadApprovedNews(newsSearch ? newsSearch.value.trim() : "");
    });
  }

  async function loadApprovedNews(q = "", openArticleId = null) {
    if (!newsList) return;
    try {
      const uid = getActiveUserIdentifier();
      const url = `/api/articles?status=approved&q=${encodeURIComponent(q)}&user=${encodeURIComponent(uid)}&liked_only=${likedOnlyMode ? "1" : "0"}`;
      const res = await fetch(url);
      const data = await res.json();
      if (!data.articles || data.articles.length === 0) {
        newsList.innerHTML = `<p style="color:var(--text-muted);">${likedOnlyMode ? "Bạn chưa thả tim bài báo nào." : "Không tìm thấy bài báo phù hợp."}</p>`;
        return;
      }
      newsList.innerHTML = data.articles.map((art) => {
        const isOpen = openArticleId && Number(openArticleId) === Number(art.id) ? "open" : "";
        const srcHtml = art.source_url
          ? `<a href="${escapeHtml(art.source_url)}" target="_blank" rel="noopener noreferrer" style="color:var(--med-primary-dark); font-weight:700;">${escapeHtml(art.source_text)} ↗</a>`
          : `<span>${escapeHtml(art.source_text || "Được viết bởi MedCare.")}</span>`;
        return `
          <details class="news-item liquid-glass" data-article-id="${art.id}" ${isOpen}>
            <summary class="news-summary">
              <img src="${escapeHtml(art.image_url || 'assets/banner-medcare.png')}" alt="Ảnh bài báo" class="news-thumb" onerror="this.onerror=null;this.src='assets/banner-medcare.png'" />
              <div class="news-meta">
                <div class="news-title">${escapeHtml(art.title)}</div>
                <div class="news-excerpt">${escapeHtml(art.summary)}</div>
              </div>
            </summary>
            <div class="news-content">
              <div>${art.content_html}</div>
              <div class="news-footer-bar">
                <small>${srcHtml}</small>
                <button type="button" class="btn-secondary btn-sm btn-like-art ${art.is_liked ? 'liked' : ''}" data-id="${art.id}">
                  ${art.is_liked ? "❤️ Đã thích" : "🤍 Thích"} (<span class="like-num">${art.likes_count}</span>)
                </button>
              </div>
            </div>
          </details>`;
      }).join("");

      if (openArticleId) {
        const el = newsList.querySelector(`details[data-article-id="${openArticleId}"]`);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
      }

      newsList.querySelectorAll(".btn-like-art").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const aid = Number(btn.getAttribute("data-id"));
        const token = localStorage.getItem("medcare_user_token");
        const headers = { "Content-Type": "application/json" };
        if (token) headers.Authorization = `Bearer ${token}`;
          const res = await fetch("/api/articles/like", {
            method: "POST",
          headers,
            body: JSON.stringify({ id: aid, user: uid })
          });
          const d = await res.json();
          if (d.success) {
            btn.classList.toggle("liked", d.is_liked);
            btn.innerHTML = `${d.is_liked ? "❤️ Đã thích" : "🤍 Thích"} (<span class="like-num">${d.likes_count}</span>)`;
            if (likedOnlyMode && !d.is_liked) {
              loadApprovedNews(newsSearch ? newsSearch.value.trim() : "");
            }
          }
        });
      });
    } catch {
      newsList.innerHTML = `<div class="auth-alert error">Không thể tải danh sách bài báo.</div>`;
    }
  }

  if (newsSearch) {
    newsSearch.addEventListener("input", (e) => {
      clearTimeout(newsTimer);
      newsTimer = setTimeout(() => loadApprovedNews(e.target.value.trim()), 280);
    });
  }

  const btnFeedback = document.getElementById("btn-send-feedback");
  if (btnFeedback) {
    btnFeedback.addEventListener("click", async () => {
      const inp = document.getElementById("feedback-input");
      const msg = document.getElementById("feedback-msg");
      const content = inp.value.trim();
      if (!content) {
        alert("Vui lòng nhập nội dung góp ý trước khi gửi.");
        return;
      }
      const token = localStorage.getItem("medcare_user_token");
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;
      const res = await fetch("/api/feedback", { method: "POST", headers, body: JSON.stringify({ content }) });
      const data = await res.json();
      if (data.success) {
        inp.value = "";
        inp.style.height = "48px";
        msg.textContent = data.message || "Cảm ơn bạn đã đóng góp ý kiến!";
        msg.classList.remove("hidden");
        setTimeout(() => msg.classList.add("hidden"), 4000);
      }
    });
  }

  // Mở đúng màn hình theo #hash (vd. lối tắt PWA /index.html#news).
  // PHẢI đặt ở cuối: switchView -> loadApprovedNews dùng newsList / likedOnlyMode (khai báo bằng const/let ở trên),
  // nếu gọi sớm sẽ lỗi "Cannot access 'newsList' before initialization".
  if (HASH_VIEW_MAP[window.location.hash]) {
    switchView(HASH_VIEW_MAP[window.location.hash], false);
  }
});
