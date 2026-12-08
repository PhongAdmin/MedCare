/**
 * MedCare VN - demo-mobileapp PWA Installer & Mobile App Bridge
 */
(function () {
  const htmlEl = document.documentElement;
  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches ||
    window.navigator.standalone === true;

  if (isStandalone) {
    htmlEl.setAttribute("data-standalone", "true");
  }

  const ua = navigator.userAgent || "";
  const isIOS = /iPad|iPhone|iPod/.test(ua) && !window.MSStream;
  const isMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(ua);

  // 1. Register Service Worker
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
    });
  }

  // 2. Offline indicator pill
  function updateOnlineBadge() {
    let pill = document.getElementById("pwa-offline-pill");
    if (!navigator.onLine) {
      if (!pill) {
        pill = document.createElement("div");
        pill.id = "pwa-offline-pill";
        pill.className = "pwa-offline-pill";
        pill.textContent = "📡 Đang ngoại tuyến — Một số chức năng tra cứu cần mạng";
        document.body.appendChild(pill);
      }
      pill.classList.remove("hidden");
    } else if (pill) {
      pill.classList.add("hidden");
    }
  }
  window.addEventListener("online", updateOnlineBadge);
  window.addEventListener("offline", updateOnlineBadge);
  document.addEventListener("DOMContentLoaded", updateOnlineBadge);

  // 3. Install Banner & Native Prompt
  let deferredPrompt = null;

  function ensureInstallUI() {
    if (isStandalone) return null;
    if (sessionStorage.getItem("medcare_pwa_dismissed") === "1") return null;

    let bar = document.getElementById("pwa-install-banner");
    if (bar) return bar;

    bar = document.createElement("div");
    bar.id = "pwa-install-banner";
    bar.className = "pwa-install-banner liquid-glass hidden";
    bar.innerHTML = `
      <div class="pwa-install-left">
        <img src="assets/icons/icon-192.png" alt="MedCare App" class="pwa-install-icon" />
        <div class="pwa-install-text">
          <strong>Cài đặt ứng dụng MedCare VN</strong>
          <span>Mở toàn màn hình trực tiếp từ màn hình chính điện thoại</span>
        </div>
      </div>
      <div class="pwa-install-actions">
        <button type="button" class="btn-primary btn-sm" id="btn-pwa-install">📲 Cài đặt</button>
        <button type="button" class="btn-secondary btn-sm" id="btn-pwa-dismiss" aria-label="Đóng">✕</button>
      </div>
    `;

    // Mount cleanly right below header
    const main = document.querySelector("main");
    if (main && main.parentNode) {
      main.parentNode.insertBefore(bar, main);
    } else {
      document.body.appendChild(bar);
    }

    bar.querySelector("#btn-pwa-dismiss").addEventListener("click", () => {
      bar.classList.add("hidden");
      sessionStorage.setItem("medcare_pwa_dismissed", "1");
    });

    bar.querySelector("#btn-pwa-install").addEventListener("click", async () => {
      if (deferredPrompt) {
        deferredPrompt.prompt();
        const choice = await deferredPrompt.userChoice;
        deferredPrompt = null;
        if (choice && choice.outcome === "accepted") {
          bar.classList.add("hidden");
        }
      } else {
        openInstallGuideModal();
      }
    });

    return bar;
  }

  function openInstallGuideModal() {
    let modal = document.getElementById("pwa-guide-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "pwa-guide-modal";
      modal.className = "modal";
      modal.setAttribute("role", "dialog");
      modal.setAttribute("aria-modal", "true");
      const iosBlock = `
        <h3 style="color:var(--med-primary-dark); margin-bottom:0.5rem;">📱 Cài đặt trên iPhone / iPad (Safari)</h3>
        <ol style="padding-left:1.25rem; line-height:1.7; font-size:0.92em; margin-bottom:1rem;">
          <li>Mở đường dẫn MedCare bằng trình duyệt <strong>Safari</strong>.</li>
          <li>Chạm vào biểu tượng <strong>Chia sẻ (⎙ / ô vuông mũi tên lên)</strong> ở thanh dưới cùng.</li>
          <li>Kéo xuống chọn <strong>"Thêm vào Màn hình chính" (Add to Home Screen)</strong>.</li>
          <li>Chạm <strong>Thêm (Add)</strong> — Biểu tượng <strong>MedCare VN</strong> sẽ xuất hiện như một App thực thụ.</li>
        </ol>
      `;
      const androidBlock = `
        <h3 style="color:var(--med-primary-dark); margin-bottom:0.5rem;">🤖 Cài đặt trên Android (Chrome / Edge)</h3>
        <ol style="padding-left:1.25rem; line-height:1.7; font-size:0.92em; margin-bottom:1rem;">
          <li>Truy cập qua đường dẫn <strong>HTTPS</strong> (chạy <code>CHAY_ONLINE.bat</code> hoặc <code>CHAY_MOBILE_APP.bat</code>).</li>
          <li>Chạm biểu tượng <strong>3 chấm (⋮)</strong> ở góc trên bên phải Chrome.</li>
          <li>Chọn <strong>"Cài đặt ứng dụng" (Install app)</strong> hoặc <strong>"Thêm vào màn hình chính"</strong>.</li>
          <li>Chạm <strong>Cài đặt</strong> để đưa MedCare VN ra màn hình điện thoại.</li>
        </ol>
      `;
      modal.innerHTML = `
        <div class="modal-content liquid-glass">
          <h2 class="section-title mb-2">📲 Cài đặt MedCare VN lên điện thoại</h2>
          ${isIOS ? iosBlock + androidBlock : androidBlock + iosBlock}
          <button type="button" class="btn-primary w-100" id="btn-close-pwa-guide">Đã hiểu</button>
        </div>
      `;
      document.body.appendChild(modal);
      modal.querySelector("#btn-close-pwa-guide").addEventListener("click", () => modal.classList.add("hidden"));
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.add("hidden"); });
    }
    modal.classList.remove("hidden");
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    const bar = ensureInstallUI();
    if (bar) bar.classList.remove("hidden");
  });

  window.addEventListener("appinstalled", () => {
    const bar = document.getElementById("pwa-install-banner");
    if (bar) bar.classList.add("hidden");
    deferredPrompt = null;
  });

  document.addEventListener("DOMContentLoaded", () => {
    // Hien thanh goi y cai dat tren iOS Safari hoac khi mo tren dien thoai
    if (!isStandalone && (isIOS || isMobile)) {
      const bar = ensureInstallUI();
      if (bar) bar.classList.remove("hidden");
    }
  });
})();
