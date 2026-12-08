import os
import sys
import json
import time
import urllib.request
import subprocess
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "data", "config.json")

PORT = 8000
NGROK_AUTH_TOKEN = ""

if os.path.exists(CONFIG_PATH):
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            PORT = int(cfg.get("port", 8000))
            NGROK_AUTH_TOKEN = cfg.get("ngrok_auth_token", "").strip()
    except Exception:
        pass

if not NGROK_AUTH_TOKEN:
    NGROK_AUTH_TOKEN = os.environ.get("NGROK_AUTH_TOKEN", "").strip()

print("Dang kiem tra pyngrok...")
try:
    from pyngrok import ngrok, conf
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "pyngrok", "-q"], check=False)
    from pyngrok import ngrok, conf

if not NGROK_AUTH_TOKEN or NGROK_AUTH_TOKEN == "THAY_MA_AUTHTOKEN_CUA_BAN_VAO_DAY":
    print("=" * 64)
    print("[LOI] Chua co NGROK_AUTH_TOKEN trong data/config.json!")
    print("Vui long mo file data/config.json va dien ma Authtoken cua ban.")
    print("=" * 64)
    sys.exit(1)

server_proc = subprocess.Popen(
    [sys.executable, os.path.join(BASE_DIR, "server.py"), "--no-prompt"],
    cwd=BASE_DIR
)

ready = False
for _ in range(30):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=1) as r:
            if r.status == 200:
                ready = True
                break
    except Exception:
        time.sleep(0.4)

if not ready:
    print("[LOI] May chu local khong phan hoi o cong", PORT)
    server_proc.terminate()
    sys.exit(1)

conf.get_default().auth_token = NGROK_AUTH_TOKEN

try:
    tunnel = ngrok.connect(PORT)
    public_url = tunnel.public_url
    if public_url.startswith("http://"):
        public_url = public_url.replace("http://", "https://", 1)
    print("=" * 68)
    print("[V] MEDCARE VN (demo-mobileapp) DA SAN SANG CAI DAT TREN DIEN THOAI!")
    print(f"    - App Nguoi dung (User):   {public_url}/index.html")
    print(f"    - App Quan tri (Admin):    {public_url}/admin-login.html")
    print("-" * 68)
    print("HUONG DAN CAI THANH APP TREN DIEN THOAI:")
    print("  1. Android (Chrome): Mo link tren -> Bam nut 'Cai dat' tren man hinh")
    print("     (hoac Menu 3 cham -> Cai dat ung dung).")
    print("  2. iPhone (Safari):  Mo link tren -> Cham nut Chia se ->")
    print("     Them vao Man hinh chinh (Add to Home Screen).")
    print("=" * 68)
    print("Giu nguyen cua so nay de duy tri ket noi. Nhan Ctrl+C de tat.")

    try:
        webbrowser.open(f"{public_url}/index.html")
        webbrowser.open(f"{public_url}/admin-login.html")
    except Exception:
        pass

    while server_proc.poll() is None:
        time.sleep(1)
except KeyboardInterrupt:
    print("\n[!] Dang ngat ket noi ngrok va dung may chu...")
except Exception as e:
    print(f"\n[LOI NGROK] {e}")
finally:
    try:
        ngrok.kill()
    except Exception:
        pass
    try:
        server_proc.terminate()
    except Exception:
        pass
