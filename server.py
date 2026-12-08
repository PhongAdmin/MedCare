import os
import re
import sys
import json
import time
import base64
import sqlite3
import hashlib
import secrets
import zipfile
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
BACKUPS_DIR = os.path.join(BASE_DIR, "backups")
UPLOADS_DIR = os.path.join(BASE_DIR, "assets", "uploads")
DB_PATH = os.path.join(DATA_DIR, "medcare.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEVOPS_CRED_PATH = os.path.join(DATA_DIR, "devops_credentials.json")

for d in (DATA_DIR, LOGS_DIR, BACKUPS_DIR, UPLOADS_DIR):
    os.makedirs(d, exist_ok=True)


def load_port():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return int(json.load(f).get("port", 8000))
    except Exception:
        return int(os.environ.get("PORT", 8000))


PORT = load_port()


def hash_password(password: str, salt: str = "medcare_vn_v0012") -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def normalize_vi(text: str) -> str:
    if not text:
        return ""
    s = text.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-20000")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def write_log(filename, line):
    path = os.path.join(LOGS_DIR, filename)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"[{now_str()}] {line}\n")


def log_user_action(cccd, action, detail=""):
    write_log("user_activity.log", f"[CCCD={cccd or 'Khach'}] {action} {detail}".strip())


def log_admin_action(contact, username, action, detail=""):
    write_log("admin_activity.log", f"[SDT={contact or 'N/A'} | USER={username}] {action} {detail}".strip())


def sync_external_accounts():
    conn = get_db()
    try:
        users = [dict(r) for r in conn.execute(
            "SELECT id, full_name, dob, address, cccd, phone, email, status, last_access, created_at FROM users ORDER BY id ASC"
        ).fetchall()]
        with open(os.path.join(LOGS_DIR, "user_accounts.json"), "w", encoding="utf-8") as f:
            json.dump(users, f, indent=2, ensure_ascii=False)

        admins = [dict(r) for r in conn.execute(
            "SELECT id, username, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at FROM admins ORDER BY id ASC"
        ).fetchall()]
        with open(os.path.join(LOGS_DIR, "admin_accounts.json"), "w", encoding="utf-8") as f:
            json.dump(admins, f, indent=2, ensure_ascii=False)
    finally:
        conn.close()


PART_LABELS = {
    "head": "Đầu, Mắt & Tai Mũi Họng",
    "neck": "Cổ, Họng & Hô hấp trên",
    "chest": "Ngực, Tim mạch & Phổi",
    "abdomen": "Bụng, Dạ dày & Gan mật",
    "limbs-upper": "Vai, Cột sống & Cánh tay",
    "limbs-lower": "Khớp gối, Chân & Bàn chân"
}

RED_FLAG_KEYWORDS = [
    "dau tuc nguc", "kho tho du doi", "meo mieng", "liet nua nguoi",
    "noi ngong", "dot quy", "co giat", "ngat xiu", "ho ra mau", "non ra mau"
]


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        dob TEXT NOT NULL,
        address TEXT NOT NULL,
        cccd TEXT UNIQUE NOT NULL,
        phone TEXT NOT NULL,
        email TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        password_display TEXT DEFAULT '***',
        status TEXT DEFAULT 'Hoạt động',
        last_access TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        dob TEXT DEFAULT '',
        cccd TEXT DEFAULT '',
        unit TEXT DEFAULT '',
        position TEXT DEFAULT '',
        contact TEXT DEFAULT '',
        role TEXT NOT NULL DEFAULT 'admin',
        perms_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        account_type TEXT NOT NULL,
        account_id INTEGER NOT NULL,
        identifier TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS articles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        content_html TEXT NOT NULL,
        image_url TEXT DEFAULT 'assets/banner-medcare.png',
        source_text TEXT DEFAULT 'Được viết bởi MedCare.',
        source_url TEXT DEFAULT '',
        disease_tags TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'approved',
        likes_count INTEGER DEFAULT 0,
        views_count INTEGER DEFAULT 0,
        author_name TEXT DEFAULT 'MedCare',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS article_likes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        article_id INTEGER NOT NULL,
        user_identifier TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(article_id, user_identifier)
    );

    CREATE TABLE IF NOT EXISTS feedbacks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_identifier TEXT DEFAULT 'Khách',
        user_name TEXT DEFAULT 'Khách',
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS analytics_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        event_value TEXT NOT NULL,
        extra_json TEXT DEFAULT '{}',
        user_identifier TEXT DEFAULT 'Khách',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS lookup_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        norm_query TEXT UNIQUE NOT NULL,
        display_query TEXT NOT NULL,
        part_key TEXT DEFAULT '',
        is_emergency INTEGER DEFAULT 0,
        portals_json TEXT NOT NULL,
        hit_count INTEGER DEFAULT 1,
        last_used TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_analytics_type_val ON analytics_events(event_type, event_value);
    CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status);
    CREATE INDEX IF NOT EXISTS idx_article_likes_user ON article_likes(user_identifier);
    """)

    # 1. Seed Case Test User (Đặng Thanh Phong)
    cur.execute("SELECT id FROM users WHERE cccd = ?", ("001207123456",))
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO users (full_name, dob, address, cccd, phone, email, password_hash, password_display, status, last_access, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "Đặng Thanh Phong", "2007-03-22", "Hải Phòng", "001207123456",
            "0564067036", "phongdt07@gmail.com", hash_password("123123"), "123123",
            "Đang hoạt động", now_str(), now_str()
        ))

    sample_users = [
        ("Nguyễn Thị Lan", "1958-05-14", "Hà Nội", "001158000111", "0912345678", "lan.nt@gmail.com", "123123"),
        ("Trần Văn Hùng", "1962-09-20", "Hải Phòng", "031062000222", "0987654321", "hung.tv@gmail.com", "123123"),
        ("Lê Minh Tuấn", "1975-11-03", "Đà Nẵng", "048075000333", "0905112233", "tuan.lm@gmail.com", "123123"),
        ("Phạm Thị Mai", "1960-02-18", "TP. Hồ Chí Minh", "079160000444", "0933445566", "mai.pt@gmail.com", "123123"),
        ("Hoàng Văn Đức", "1952-07-09", "Nam Định", "036052000555", "0919223344", "duc.hv@gmail.com", "123123"),
        ("Vũ Thị Hoa", "1988-12-01", "Hải Phòng", "031188000666", "0977889900", "hoa.vt@gmail.com", "123123")
    ]
    for u in sample_users:
        cur.execute("SELECT id FROM users WHERE cccd = ?", (u[3],))
        if not cur.fetchone():
            cur.execute("""
                INSERT INTO users (full_name, dob, address, cccd, phone, email, password_hash, password_display, status, last_access, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (u[0], u[1], u[2], u[3], u[4], u[5], hash_password(u[6]), u[6], "Ngoại tuyến", now_str(), now_str()))

    # 2. Seed Super Admin / DevOps
    full_perms = json.dumps({
        "edit_users": True, "edit_news": True, "approve_news": True,
        "backup": True, "authority": True, "manage_admins": True
    })
    super_user, super_pass = "thanhphong", "123"
    if os.path.exists(DEVOPS_CRED_PATH):
        try:
            with open(DEVOPS_CRED_PATH, "r", encoding="utf-8") as f:
                c = json.load(f)
                if c.get("user") and c.get("pass"):
                    super_user, super_pass = c["user"], c["pass"]
        except Exception:
            pass

    cur.execute("SELECT id FROM admins WHERE username = ?", (super_user,))
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO admins (username, password_hash, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            super_user, hash_password(super_pass), "Đặng Thanh Phong (Quản trị tổng)",
            "2007-03-22", "001207123456", "TP TechLab", "Quản trị viên tổng / DevOps",
            "0564067036", "super_admin", full_perms, now_str()
        ))

    cur.execute("SELECT id FROM admins WHERE username = ?", ("devops",))
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO admins (username, password_hash, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "devops", hash_password("123123"), "DevOps System Root",
            "1995-01-01", "001095000001", "TP TechLab Operations", "DevOps Engineer",
            "0564067036", "super_admin", full_perms, now_str()
        ))

    cur.execute("SELECT id FROM admins WHERE username = ?", ("admin",))
    if not cur.fetchone():
        normal_perms = json.dumps({
            "edit_users": False, "edit_news": True, "approve_news": False,
            "backup": False, "authority": False, "manage_admins": False
        })
        cur.execute("""
            INSERT INTO admins (username, password_hash, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "admin", hash_password("123123"), "BS. Trần Minh Quang",
            "1985-08-12", "001085009988", "Phòng khám MedCare", "Biên tập viên Y tế",
            "0909888777", "admin", normal_perms, now_str()
        ))

    # 3. Seed Medical Articles (Approved + Pending for Duyệt báo)
    cur.execute("SELECT COUNT(*) FROM articles")
    if cur.fetchone()[0] == 0:
        seed_articles = [
            (
                "Nhận biết sớm 5 dấu hiệu đột quỵ ở người cao tuổi theo quy tắc F.A.S.T",
                "Đột quỵ não là nguyên nhân hàng đầu gây di chứng ở người lớn tuổi. Phát hiện sớm trong giờ vàng giúp bảo toàn tính mạng.",
                "<p>Theo khuyến cáo từ <strong>Bộ Y tế và Tổ chức Y tế Thế giới (WHO)</strong>, người nhà cần ghi nhớ quy tắc <b>F.A.S.T</b> để nhận diện sớm đột quỵ:</p><ul><li><b>F (Face - Khuôn mặt):</b> Miệng méo, nhân trung lệch sang một bên khi cười.</li><li><b>A (Arm - Cánh tay):</b> Tê yếu một bên tay hoặc chân, không thể giơ đều hai tay.</li><li><b>S (Speech - Giọng nói):</b> Nói ngọng, nói lắp, khó phát âm hoặc không hiểu lời nói.</li><li><b>T (Time - Thời gian):</b> Gọi ngay cấp cứu <b>115</b>, tuyệt đối không tự ý cạo gió hay cho uống thuốc hạ áp không theo chỉ định.</li></ul>",
                "assets/banner-medcare.png", "Nguồn: https://moh.gov.vn", "https://moh.gov.vn",
                "đột quỵ, đau đầu, chóng mặt, tăng huyết áp, méo miệng", "approved", 42, 185, "MedCare"
            ),
            (
                "Kiểm soát huyết áp an toàn cho người trên 60 tuổi tại nhà",
                "Hướng dẫn đo huyết áp đúng tư thế, chế độ ăn giảm muối dưới 5g/ngày và theo dõi chỉ số định kỳ.",
                "<p>Tăng huyết áp được mệnh danh là <i>\"kẻ giết người thầm lặng\"</i>. Để đo huyết áp chính xác tại nhà:</p><ol><li>Nghỉ ngơi yên tĩnh ít nhất 5-10 phút trước khi đo.</li><li>Ngồi tựa lưng, hai chân đặt phẳng trên sàn, không bắt chéo chân.</li><li>Đặt băng quấn ngang mức tim, đo 2 lần cách nhau 2 phút và ghi chép lại vào sổ theo dõi.</li></ol>",
                "assets/poster-huongdan.png", "Nguồn: https://kcb.vn", "https://kcb.vn",
                "huyết áp, tăng huyết áp, tim mạch, chóng mặt, đau đầu, hoa mắt", "approved", 35, 140, "MedCare"
            ),
            (
                "Phòng ngừa thoái hóa khớp gối và giảm đau khi thay đổi thời tiết",
                "Các bài tập vận động nhẹ nhàng, kiểm soát cân nặng và lưu ý sinh hoạt giúp bảo vệ sụn khớp ở người lớn tuổi.",
                "<p>Đau khớp gối khi lên xuống cầu thang hoặc nghe tiếng lạo xạo là biểu hiện điển hình của thoái hóa khớp.</p><p><strong>Lời khuyên:</strong> Hạn chế ngồi xổm, duy trì đi bộ nhẹ nhàng 20-30 phút mỗi ngày trên mặt phẳng, chườm ấm khi cơ quanh khớp bị co cứng và thăm khám chuyên khoa Cơ Xương Khớp định kỳ.</p>",
                "assets/banner-medcare.png", "Nguồn: https://suckhoedoisong.vn", "https://suckhoedoisong.vn",
                "khớp gối, đau chân, cơ xương khớp, thoái hóa, lạo xạo khớp gối", "approved", 28, 120, "MedCare"
            ),
            (
                "Chế độ dinh dưỡng bảo vệ dạ dày cho người đang dùng thuốc mạn tính",
                "Chia nhỏ bữa ăn, tránh nằm ngay sau khi ăn và tuân thủ giờ uống thuốc giúp hạn chế viêm loét dạ dày - tá tràng.",
                "<p>Người cao tuổi thường phải sử dụng đồng thời nhiều loại thuốc điều trị bệnh nền. Việc ăn uống đúng giờ, ưu tiên thực phẩm mềm dễ tiêu và không tự ý mua thuốc giảm đau là biện pháp bảo vệ niêm mạc dạ dày hiệu quả nhất.</p>",
                "assets/poster-huongdan.png", "Được viết bởi MedCare.", "",
                "dạ dày, đau bụng, trào ngược, thượng vị, ợ hơi, ợ chua", "approved", 19, 94, "MedCare"
            ),
            (
                "Phòng bệnh đường hô hấp trên khi thời tiết giao mùa",
                "Giữ ấm vùng cổ ngực, súc họng nước muối sinh lý và tiêm phòng cúm mùa hằng năm theo khuyến cáo WHO.",
                "<p>Khi nhiệt độ thay đổi đột ngột, niêm mạc mũi họng rất dễ bị tổn thương. Hãy uống đủ nước ấm, giữ thông thoáng không gian sống và đeo khẩu trang tại nơi đông người.</p>",
                "assets/banner-medcare.png", "Nguồn: https://www.who.int/vietnam/vi", "https://www.who.int/vietnam/vi",
                "ho, đau rát họng, hô hấp, cảm cúm, khàn tiếng", "approved", 15, 76, "MedCare"
            ),
            (
                "[Chờ duyệt] Khuyến cáo tiêm vắc-xin phòng cúm mùa 2026 cho người cao tuổi",
                "Tin tổng hợp từ nguồn y tế chính thống về lịch tiêm phòng nhắc lại cho nhóm đối tượng có bệnh lý nền tim mạch, hô hấp.",
                "<p>Bài viết đang chờ Quản trị tổng kiểm duyệt nội dung trước khi hiển thị công khai trên Báo MedCare.</p><p>Nhóm người trên 60 tuổi và người có bệnh mạn tính được khuyến cáo tiêm phòng cúm hằng năm để giảm nguy cơ biến chứng viêm phổi nặng.</p>",
                "assets/banner-medcare.png", "Nguồn: https://suckhoedoisong.vn", "https://suckhoedoisong.vn",
                "tiêm chủng, cúm mùa, hô hấp", "pending", 0, 0, "BS. Trần Minh Quang"
            )
        ]
        cur.executemany("""
            INSERT INTO articles (title, summary, content_html, image_url, source_text, source_url, disease_tags, status, likes_count, views_count, author_name, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [a + (now_str(),) for a in seed_articles])

    # 4. Seed initial analytics
    cur.execute("SELECT COUNT(*) FROM analytics_events")
    if cur.fetchone()[0] == 0:
        seed_events = []
        for _ in range(45): seed_events.append(("font_scale", "120%", "{}", "001207123456"))
        for _ in range(30): seed_events.append(("font_scale", "100%", "{}", "001158000111"))
        for _ in range(18): seed_events.append(("font_scale", "140%", "{}", "031062000222"))
        for _ in range(7):  seed_events.append(("font_scale", "150%", "{}", "079160000444"))

        for _ in range(38): seed_events.append(("symptom", "Đau đầu", '{"part":"head"}', "001207123456"))
        for _ in range(29): seed_events.append(("symptom", "Chóng mặt", '{"part":"head"}', "001158000111"))
        for _ in range(24): seed_events.append(("symptom", "Đau khớp gối", '{"part":"limbs-lower"}', "031062000222"))
        for _ in range(19): seed_events.append(("symptom", "Đau tức ngực", '{"part":"chest"}', "048075000333"))
        for _ in range(14): seed_events.append(("symptom", "Đau thượng vị", '{"part":"abdomen"}', "079160000444"))

        for _ in range(42): seed_events.append(("body_part", "head", '{"symptom":"Đau đầu","next_part":"neck"}', "001207123456"))
        for _ in range(31): seed_events.append(("body_part", "limbs-lower", '{"symptom":"Đau khớp gối","next_part":"limbs-upper"}', "031062000222"))
        for _ in range(25): seed_events.append(("body_part", "chest", '{"symptom":"Đau tức ngực","next_part":"head"}', "048075000333"))
        for _ in range(18): seed_events.append(("body_part", "abdomen", '{"symptom":"Đau thượng vị","next_part":""}', "079160000444"))
        for _ in range(12): seed_events.append(("body_part", "neck", '{"symptom":"Đau rát họng","next_part":"chest"}', "001158000111"))
        for _ in range(9):  seed_events.append(("body_part", "limbs-upper", '{"symptom":"Đau khớp vai","next_part":"neck"}', "031062000222"))

        for _ in range(26): seed_events.append(("portal_click", "Cục Quản lý Khám, Chữa bệnh (kcb.vn)", "{}", "001207123456"))
        for _ in range(21): seed_events.append(("portal_click", "Báo Sức khỏe & Đời sống", "{}", "001158000111"))
        for _ in range(15): seed_events.append(("portal_click", "WHO Việt Nam (who.int)", "{}", "031062000222"))

        cur.executemany("""
            INSERT INTO analytics_events (event_type, event_value, extra_json, user_identifier, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, [e + (now_str(),) for e in seed_events])

    # 5. Seed sample feedback
    cur.execute("SELECT COUNT(*) FROM feedbacks")
    if cur.fetchone()[0] == 0:
        cur.execute("""
            INSERT INTO feedbacks (user_identifier, user_name, content, created_at)
            VALUES (?, ?, ?, ?)
        """, ("001207123456", "Đặng Thanh Phong", "Giao diện dễ nhìn, chữ rõ nét trên điện thoại. Mong hệ thống cập nhật thêm nhiều bài báo về tim mạch và huyết áp.", now_str()))

    conn.commit()
    conn.close()
    sync_external_accounts()
    compute_dashboard_stats()


def add_percentages(items):
    total = sum(i["count"] for i in items) or 1
    out = []
    for i in items:
        d = dict(i)
        d["percent"] = round((i["count"] / total) * 100, 1)
        out.append(d)
    return out


_DASHBOARD_CACHE = {"data": None, "ts": 0.0}
_DASHBOARD_TTL = 20


def _invalidate_dashboard_cache():
    _DASHBOARD_CACHE["data"] = None


def compute_dashboard_stats(force=False):
    now = time.time()
    if not force and _DASHBOARD_CACHE["data"] is not None and (now - _DASHBOARD_CACHE["ts"]) < _DASHBOARD_TTL:
        return _DASHBOARD_CACHE["data"]
    conn = get_db()
    try:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_admins = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        total_approved_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE status='approved'").fetchone()[0]
        total_pending_articles = conn.execute("SELECT COUNT(*) FROM articles WHERE status='pending'").fetchone()[0]
        total_feedbacks = conn.execute("SELECT COUNT(*) FROM feedbacks").fetchone()[0]
        total_lookups = conn.execute("SELECT COUNT(*) FROM analytics_events WHERE event_type='symptom'").fetchone()[0]
        total_cache_hits = conn.execute("SELECT COALESCE(SUM(hit_count), 0) FROM lookup_cache").fetchone()[0]

        font_rows = [dict(r) for r in conn.execute("""
            SELECT event_value AS label, COUNT(*) AS count
            FROM analytics_events WHERE event_type='font_scale'
            GROUP BY event_value ORDER BY count DESC LIMIT 3
        """).fetchall()]
        font_scales = add_percentages(font_rows)

        sym_rows = [dict(r) for r in conn.execute("""
            SELECT event_value AS label, COUNT(*) AS count
            FROM analytics_events WHERE event_type='symptom'
            GROUP BY event_value ORDER BY count DESC LIMIT 5
        """).fetchall()]
        top_symptoms = add_percentages(sym_rows)

        cur_year = datetime.now().year
        age_buckets = {}
        for row in conn.execute("SELECT dob FROM users").fetchall():
            dob = row["dob"] or ""
            try:
                yr = int(dob.split("-")[0])
                age = max(1, cur_year - yr)
                if age < 18: grp = "<18 tuổi"
                elif age < 30: grp = "18-29 tuổi"
                elif age < 45: grp = "30-44 tuổi"
                elif age < 60: grp = "45-59 tuổi"
                elif age < 75: grp = "60-74 tuổi"
                else: grp = "75+ tuổi"
            except Exception:
                grp = "Chưa rõ"
            age_buckets[grp] = age_buckets.get(grp, 0) + 1
        top_ages = add_percentages(
            sorted([{"label": k, "count": v} for k, v in age_buckets.items()], key=lambda x: x["count"], reverse=True)[:5]
        )

        bp_events = conn.execute("SELECT event_value, extra_json FROM analytics_events WHERE event_type='body_part'").fetchall()
        bp_map = {}
        for pk, pname in PART_LABELS.items():
            bp_map[pk] = {"part_key": pk, "part_name": pname, "count": 0, "symptoms": {}, "next_parts": {}}

        for ev in bp_events:
            pk = ev["event_value"]
            if pk not in bp_map:
                bp_map[pk] = {"part_key": pk, "part_name": PART_LABELS.get(pk, pk), "count": 0, "symptoms": {}, "next_parts": {}}
            bp_map[pk]["count"] += 1
            try:
                ex = json.loads(ev["extra_json"] or "{}")
                s = (ex.get("symptom") or "").strip()
                np = (ex.get("next_part") or "").strip()
                if s:
                    bp_map[pk]["symptoms"][s] = bp_map[pk]["symptoms"].get(s, 0) + 1
                if np and np != pk:
                    bp_map[pk]["next_parts"][np] = bp_map[pk]["next_parts"].get(np, 0) + 1
            except Exception:
                pass

        bp_total = sum(v["count"] for v in bp_map.values()) or 1
        body_parts_list = []
        for pk, info in bp_map.items():
            top_sym = max(info["symptoms"].items(), key=lambda x: x[1])[0] if info["symptoms"] else "Chưa ghi nhận"
            top_next_key = max(info["next_parts"].items(), key=lambda x: x[1])[0] if info["next_parts"] else ""
            top_next_name = PART_LABELS.get(top_next_key, top_next_key) if top_next_key else "Không có"
            body_parts_list.append({
                "part_key": pk,
                "part_name": info["part_name"],
                "count": info["count"],
                "percent": round((info["count"] / bp_total) * 100, 1),
                "top_symptom": top_sym,
                "next_part": top_next_name
            })
        body_parts_list.sort(key=lambda x: x["count"], reverse=True)

        liked_rows = [dict(r) for r in conn.execute("""
            SELECT id, title, likes_count, views_count, source_text
            FROM articles WHERE status='approved'
            ORDER BY likes_count DESC, views_count DESC LIMIT 5
        """).fetchall()]

        portal_rows = add_percentages([dict(r) for r in conn.execute("""
            SELECT event_value AS label, COUNT(*) AS count
            FROM analytics_events WHERE event_type='portal_click'
            GROUP BY event_value ORDER BY count DESC LIMIT 5
        """).fetchall()])

        snapshot = {
            "kpis": {
                "total_users": total_users,
                "total_admins": total_admins,
                "total_approved_articles": total_approved_articles,
                "total_pending_articles": total_pending_articles,
                "total_feedbacks": total_feedbacks,
                "total_lookups": total_lookups,
                "total_cache_hits": total_cache_hits
            },
            "font_scales": font_scales,
            "top_symptoms": top_symptoms,
            "top_ages": top_ages,
            "body_parts": body_parts_list,
            "top_articles": liked_rows,
            "top_portals": portal_rows,
            "updated_at": now_str()
        }

        per_metric_files = {
            "metric_font_scale.json": font_scales,
            "metric_symptoms.json": top_symptoms,
            "metric_ages.json": top_ages,
            "metric_body_parts.json": body_parts_list,
            "metric_top_articles.json": liked_rows,
            "metric_top_portals.json": portal_rows,
            "dashboard_snapshot.json": snapshot
        }
        for fname, payload in per_metric_files.items():
            with open(os.path.join(LOGS_DIR, fname), "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)

        _DASHBOARD_CACHE["data"] = snapshot
        _DASHBOARD_CACHE["ts"] = time.time()
        return snapshot
    finally:
        conn.close()


_ARTICLES_CACHE = {"data": None, "ts": 0.0}
_ARTICLES_TTL = 30


def _invalidate_articles_cache():
    _ARTICLES_CACHE["data"] = None
    _invalidate_dashboard_cache()


def match_articles_smart(conn, query: str, part_key: str = ""):
    now = time.time()
    if _ARTICLES_CACHE["data"] is None or (now - _ARTICLES_CACHE["ts"]) > _ARTICLES_TTL:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, title, summary, source_text, source_url, disease_tags, likes_count FROM articles WHERE status='approved'"
        ).fetchall()]
        for art in rows:
            art["_n_title"] = normalize_vi(art.get("title", ""))
            art["_n_sum"] = normalize_vi(art.get("summary", ""))
            art["_n_tags"] = normalize_vi(art.get("disease_tags", ""))
        _ARTICLES_CACHE["data"] = rows
        _ARTICLES_CACHE["ts"] = now

    rows = _ARTICLES_CACHE["data"]

    norm_q = normalize_vi(query)
    if not norm_q and part_key:
        norm_q = normalize_vi(PART_LABELS.get(part_key, ""))

    phrases = [p.strip() for p in re.split(r"[,;.\n]+", norm_q) if len(p.strip()) >= 2]
    words = [w for w in re.split(r"[\s,;.\n]+", norm_q) if len(w) >= 2 and w not in {"bi", "va", "co", "hay", "khi", "vung", "dau", "cam", "thay"}]

    scored = []
    for art in rows:
        score = 0
        for ph in phrases:
            if ph in art["_n_tags"]: score += 10
            if ph in art["_n_title"]: score += 8
            if ph in art["_n_sum"]: score += 4
        for w in words:
            if w in art["_n_tags"]: score += 3
            if w in art["_n_title"]: score += 2
            if w in art["_n_sum"]: score += 1
        if score > 0:
            scored.append((score, art["likes_count"], art))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [
        {key: value for key, value in art.items() if not key.startswith("_n_")}
        for _, _, art in scored[:4]
    ]


class MedCareHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        parsed_p = urllib.parse.urlparse(self.path).path
        if parsed_p == "/sw.js":
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Cache-Control", "no-cache")
        elif parsed_p in ("/manifest.json", "/admin-manifest.json"):
            self.send_header("Cache-Control", "no-cache")
        elif parsed_p.startswith("/api/"):
            pass
        else:
            ext = os.path.splitext(parsed_p)[1].lower()
            if ext in (".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico",
                       ".woff", ".woff2", ".ttf", ".otf"):
                self.send_header("Cache-Control", "public, max-age=3600")
            else:
                self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def guess_type(self, path):
        if path.endswith("manifest.json") or path.endswith(".webmanifest"):
            return "application/manifest+json; charset=utf-8"
        return super().guess_type(path)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > 10 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def get_session(self, expected_type=None):
        auth = self.headers.get("Authorization", "")
        token = ""
        if auth.startswith("Bearer "):
            token = auth[7:].strip()
        if not token:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            token = qs.get("token", [""])[0]
        if not token:
            return None
        conn = get_db()
        try:
            row = conn.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
            if not row:
                return None
            if expected_type and row["account_type"] != expected_type:
                return None
            sess = dict(row)
            if sess["account_type"] == "admin":
                adm = conn.execute("SELECT * FROM admins WHERE id = ?", (sess["account_id"],)).fetchone()
                if not adm:
                    return None
                sess["admin"] = dict(adm)
                sess["perms"] = json.loads(adm["perms_json"] or "{}")
            elif sess["account_type"] == "user":
                usr = conn.execute("SELECT * FROM users WHERE id = ?", (sess["account_id"],)).fetchone()
                if not usr:
                    return None
                sess["user"] = dict(usr)
            return sess
        finally:
            conn.close()

    def has_perm(self, sess, perm_key):
        if not sess or sess["account_type"] != "admin":
            return False
        if sess["role"] == "super_admin":
            return True
        return bool(sess.get("perms", {}).get(perm_key, False))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        params = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/api/"):
            self.route_get_api(path, params)
            return

        if path == "/":
            self.path = "/index.html"
        elif path == "/admin":
            self.path = "/admin.html"
        elif path == "/admin-login":
            self.path = "/admin-login.html"
        elif path == "/login":
            self.path = "/login.html"

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self.read_json_body()
        self.route_post_api(path, body)

    def route_get_api(self, path, params):
        if path == "/api/health":
            self.send_json({"status": "ok", "version": "demo-mobileapp", "time": now_str()})
            return

        if path == "/api/symptoms/popular":
            conn = get_db()
            try:
                rows = [r["event_value"] for r in conn.execute("""
                    SELECT event_value, COUNT(*) AS c FROM analytics_events
                    WHERE event_type='symptom' AND LENGTH(TRIM(event_value)) > 1
                    GROUP BY event_value ORDER BY c DESC LIMIT 6
                """).fetchall()]
                self.send_json({"popular": rows})
            finally:
                conn.close()
            return

        if path == "/api/medical-lookup":
            q = params.get("q", [""])[0].strip()
            part = params.get("part", [""])[0].strip()
            user_id = params.get("user", ["Khách"])[0]
            norm_q = normalize_vi(q)

            conn = get_db()
            try:
                from_cache = False
                is_emergency = any(kw in norm_q for kw in RED_FLAG_KEYWORDS)
                portals = None

                if norm_q:
                    cached = conn.execute("SELECT * FROM lookup_cache WHERE norm_query = ?", (norm_q,)).fetchone()
                    if cached:
                        from_cache = True
                        portals = json.loads(cached["portals_json"])
                        is_emergency = bool(cached["is_emergency"]) or is_emergency
                        conn.execute("UPDATE lookup_cache SET hit_count = hit_count + 1, last_used = ? WHERE id = ?", (now_str(), cached["id"]))
                    else:
                        enc = urllib.parse.quote(q)
                        portals = [
                            {
                                "agency": "Cục Quản lý Khám, Chữa bệnh - Bộ Y tế (kcb.vn)",
                                "url": f"https://kcb.vn/?s={enc}",
                                "description": "Tra cứu Phác đồ & Hướng dẫn chẩn đoán điều trị chính thức của Bộ Y tế."
                            },
                            {
                                "agency": "Báo Sức khỏe & Đời sống (Cơ quan ngôn luận Bộ Y tế)",
                                "url": f"https://suckhoedoisong.vn/tim-kiem.htm?keywords={enc}",
                                "description": "Cẩm nang y học thường thức và khuyến cáo từ chuyên gia y tế công lập."
                            },
                            {
                                "agency": "Cổng thông tin Bộ Y tế (moh.gov.vn)",
                                "url": f"https://moh.gov.vn/tim-kiem?q={enc}",
                                "description": "Văn bản, khuyến cáo phòng chống dịch bệnh và sức khỏe cộng đồng."
                            },
                            {
                                "agency": "Tổ chức Y tế Thế giới (WHO Việt Nam)",
                                "url": "https://www.who.int/vietnam/vi",
                                "description": "Thông tin bệnh học chuẩn quốc tế và hướng dẫn chăm sóc sức khỏe."
                            }
                        ]
                        conn.execute("""
                            INSERT INTO lookup_cache (norm_query, display_query, part_key, is_emergency, portals_json, hit_count, last_used)
                            VALUES (?, ?, ?, ?, ?, 1, ?)
                        """, (norm_q, q[:80], part, int(is_emergency), json.dumps(portals, ensure_ascii=False), now_str()))

                    sym_tokens = [t.strip() for t in re.split(r"[,;]+", q) if len(t.strip()) >= 2] or [q[:60]]
                    for tk in sym_tokens[:3]:
                        conn.execute(
                            "INSERT INTO analytics_events (event_type, event_value, extra_json, user_identifier, created_at) VALUES (?, ?, ?, ?, ?)",
                            ("symptom", tk[:60], json.dumps({"part": part}, ensure_ascii=False), user_id, now_str())
                        )
                    write_log("search_history.log", f"[CCCD={user_id}] QUERY={q} | part={part} | cache={from_cache}")
                    log_user_action(user_id, "MEDICAL_LOOKUP", f"q={q}")
                else:
                    enc = urllib.parse.quote(PART_LABELS.get(part, "sức khỏe"))
                    portals = [
                        {
                            "agency": "Cục Quản lý Khám, Chữa bệnh - Bộ Y tế (kcb.vn)",
                            "url": f"https://kcb.vn/?s={enc}",
                            "description": "Tra cứu Phác đồ & Hướng dẫn chẩn đoán điều trị chính thức của Bộ Y tế."
                        },
                        {
                            "agency": "Báo Sức khỏe & Đời sống",
                            "url": f"https://suckhoedoisong.vn/tim-kiem.htm?keywords={enc}",
                            "description": "Cẩm nang y học thường thức và khuyến cáo từ chuyên gia y tế."
                        },
                        {
                            "agency": "WHO Việt Nam",
                            "url": "https://www.who.int/vietnam/vi",
                            "description": "Thông tin sức khỏe cộng đồng chuẩn quốc tế."
                        }
                    ]

                related = match_articles_smart(conn, q, part)
                conn.commit()
            finally:
                conn.close()

            self.send_json({
                "version": "demo-mobileapp",
                "query": q,
                "from_cache": from_cache,
                "is_emergency": is_emergency,
                "emergency_message": "⚠️ CẢNH BÁO DẤU HIỆU NGUY HIỂM: Triệu chứng bạn mô tả có thể liên quan tình trạng cấp cứu. Hãy gọi ngay 115 hoặc đến cơ sở y tế gần nhất!" if is_emergency else "",
                "disclaimer": "ⓘ Kết quả chỉ mang tính tham khảo và không thay thế chẩn đoán y khoa chính thức.",
                "official_portals": portals,
                "related_articles": related
            })
            return

        if path == "/api/log":
            ev_type = params.get("type", ["general"])[0]
            val = params.get("val", [""])[0]
            user_id = params.get("user", ["Khách"])[0]
            if ev_type == "scale" and val:
                try:
                    snapped = int(round(int(val) / 5.0) * 5)
                    snapped = max(100, min(150, snapped))
                    conn = get_db()
                    conn.execute(
                        "INSERT INTO analytics_events (event_type, event_value, extra_json, user_identifier, created_at) VALUES (?, ?, ?, ?, ?)",
                        ("font_scale", f"{snapped}%", "{}", user_id, now_str())
                    )
                    conn.commit()
                    conn.close()
                    log_user_action(user_id, "FONT_SCALE", f"{snapped}%")
                except Exception:
                    pass
            self.send_json({"status": "ok"})
            return

        if path == "/api/user/me":
            sess = self.get_session("user")
            if not sess:
                self.send_json({"authenticated": False}, 401)
                return
            u = sess["user"]
            self.send_json({
                "authenticated": True,
                "user": {
                    "id": u["id"], "full_name": u["full_name"], "dob": u["dob"],
                    "address": u["address"], "cccd": u["cccd"], "phone": u["phone"],
                    "email": u["email"], "last_access": u["last_access"]
                }
            })
            return

        if path == "/api/admin/me":
            sess = self.get_session("admin")
            if not sess:
                self.send_json({"authenticated": False}, 401)
                return
            a = sess["admin"]
            self.send_json({
                "authenticated": True,
                "admin": {
                    "id": a["id"], "username": a["username"], "full_name": a["full_name"],
                    "dob": a["dob"], "cccd": a["cccd"], "unit": a["unit"],
                    "position": a["position"], "contact": a["contact"],
                    "role": a["role"], "perms": sess["perms"]
                }
            })
            return

        if path == "/api/admin/dashboard":
            sess = self.get_session("admin")
            if not sess:
                self.send_json({"error": "Chưa đăng nhập quản trị"}, 401)
                return
            self.send_json(compute_dashboard_stats())
            return

        if path == "/api/admin/users":
            sess = self.get_session("admin")
            if not sess:
                self.send_json({"error": "Chưa đăng nhập quản trị"}, 401)
                return
            q = params.get("q", [""])[0].strip()
            conn = get_db()
            try:
                if q:
                    like_q = f"%{q}%"
                    rows = conn.execute("""
                        SELECT id, full_name, dob, address, cccd, phone, email, password_display, status, last_access, created_at
                        FROM users
                        WHERE full_name LIKE ? OR cccd LIKE ? OR phone LIKE ? OR email LIKE ?
                        ORDER BY id ASC
                    """, (like_q, like_q, like_q, like_q)).fetchall()
                else:
                    rows = conn.execute("""
                        SELECT id, full_name, dob, address, cccd, phone, email, password_display, status, last_access, created_at
                        FROM users ORDER BY id ASC
                    """).fetchall()
                can_edit = self.has_perm(sess, "edit_users")
                data = []
                for r in rows:
                    item = dict(r)
                    if sess["role"] != "super_admin":
                        item["password_display"] = "********"
                    data.append(item)
                self.send_json({"users": data, "can_edit": can_edit, "is_super_admin": sess["role"] == "super_admin"})
            finally:
                conn.close()
            return

        if path == "/api/admin/managers":
            sess = self.get_session("admin")
            if not sess or sess["role"] != "super_admin":
                self.send_json({"error": "Chỉ Quản trị viên tổng mới có quyền truy cập Manager-Account!"}, 403)
                return
            conn = get_db()
            try:
                rows = conn.execute("""
                    SELECT id, username, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at
                    FROM admins ORDER BY id ASC
                """).fetchall()
                managers = []
                for r in rows:
                    d = dict(r)
                    d["perms"] = json.loads(d.pop("perms_json") or "{}")
                    managers.append(d)
                self.send_json({"managers": managers})
            finally:
                conn.close()
            return

        if path == "/api/articles":
            q = params.get("q", [""])[0].strip()
            status_filter = params.get("status", ["approved"])[0]
            user_id = params.get("user", ["Khách"])[0]
            liked_only = params.get("liked_only", ["0"])[0] == "1"
            sess = self.get_session("admin")
            if status_filter != "approved" and not sess:
                status_filter = "approved"
            conn = get_db()
            try:
                liked_ids = {
                    r["article_id"] for r in conn.execute(
                        "SELECT article_id FROM article_likes WHERE user_identifier = ?", (user_id,)
                    ).fetchall()
                }
                sql = "SELECT * FROM articles WHERE 1=1"
                args = []
                if status_filter != "all":
                    sql += " AND status = ?"
                    args.append(status_filter)
                sql += " ORDER BY id DESC"
                rows = [dict(r) for r in conn.execute(sql, args).fetchall()]

                norm_q = normalize_vi(q)
                filtered = []
                for art in rows:
                    art["is_liked"] = art["id"] in liked_ids
                    if liked_only and not art["is_liked"]:
                        continue
                    if norm_q:
                        hay = normalize_vi(f"{art['title']} {art['summary']} {art['disease_tags']} {art['content_html']}")
                        if norm_q not in hay:
                            continue
                    filtered.append(art)
                self.send_json({"articles": filtered})
            finally:
                conn.close()
            return

        if path == "/api/feedback":
            sess = self.get_session("admin")
            if not sess:
                self.send_json({"error": "Yêu cầu quyền quản trị"}, 401)
                return
            conn = get_db()
            try:
                rows = [dict(r) for r in conn.execute("SELECT * FROM feedbacks ORDER BY id DESC").fetchall()]
                self.send_json({"feedbacks": rows})
            finally:
                conn.close()
            return

        if path == "/api/admin/backups":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "backup"):
                self.send_json({"error": "Không có quyền truy cập Back-up"}, 403)
                return
            files = []
            for fn in sorted(os.listdir(BACKUPS_DIR), reverse=True):
                if fn.endswith(".zip"):
                    fp = os.path.join(BACKUPS_DIR, fn)
                    files.append({
                        "filename": fn,
                        "size_kb": round(os.path.getsize(fp) / 1024, 2),
                        "created_at": datetime.fromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%d %H:%M:%S")
                    })
            self.send_json({"backups": files})
            return

        if path == "/api/admin/backup/download":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "backup"):
                self.send_json({"error": "Không có quyền tải bản sao lưu"}, 403)
                return
            fn = os.path.basename(params.get("file", [""])[0])
            fp = os.path.join(BACKUPS_DIR, fn)
            if not fn.endswith(".zip") or not os.path.exists(fp):
                self.send_json({"error": "Không tìm thấy tệp sao lưu"}, 404)
                return
            with open(fp, "rb") as f:
                raw = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        self.send_json({"error": "API endpoint không tồn tại"}, 404)

    def route_post_api(self, path, body):
        if path == "/api/user/register":
            full_name = (body.get("full_name") or "").strip()
            dob = (body.get("dob") or "").strip()
            address = (body.get("address") or "").strip()
            cccd = (body.get("cccd") or "").strip()
            phone = (body.get("phone") or "").strip()
            email = (body.get("email") or "").strip()
            password = (body.get("password") or "").strip()
            if not all([full_name, dob, address, cccd, phone, password]):
                self.send_json({"success": False, "error": "Vui lòng nhập đầy đủ các trường bắt buộc."}, 400)
                return
            if not re.fullmatch(r"\d{9,12}", cccd):
                self.send_json({"success": False, "error": "Số CCCD/CMND phải gồm 9 đến 12 chữ số."}, 400)
                return
            if not re.fullmatch(r"0\d{8,10}", phone):
                self.send_json({"success": False, "error": "Số điện thoại phải bắt đầu bằng số 0 (9-11 số)."}, 400)
                return
            if len(password) < 4:
                self.send_json({"success": False, "error": "Mật khẩu cần tối thiểu 4 ký tự."}, 400)
                return

            conn = get_db()
            try:
                cur = conn.cursor()
                if cur.execute("SELECT id FROM users WHERE cccd = ?", (cccd,)).fetchone():
                    self.send_json({"success": False, "error": "Số CCCD này đã được đăng ký trước đó."}, 409)
                    return
                cur.execute("""
                    INSERT INTO users (full_name, dob, address, cccd, phone, email, password_hash, password_display, status, last_access, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (full_name, dob, address, cccd, phone, email, hash_password(password), password, "Đang hoạt động", now_str(), now_str()))
                uid = cur.lastrowid
                token = secrets.token_hex(24)
                cur.execute("INSERT INTO sessions (token, account_type, account_id, identifier, role, created_at) VALUES (?, 'user', ?, ?, 'user', ?)", (token, uid, cccd, now_str()))
                conn.commit()
                log_user_action(cccd, "REGISTER", f"name={full_name}")
            finally:
                conn.close()
            self.send_json({"success": True, "token": token, "user": {"id": uid, "full_name": full_name, "dob": dob, "address": address, "cccd": cccd, "phone": phone, "email": email}})
            return

        if path == "/api/user/login":
            cccd = (body.get("cccd") or "").strip()
            password = (body.get("password") or "").strip()
            conn = get_db()
            try:
                u = conn.execute("SELECT * FROM users WHERE cccd = ?", (cccd,)).fetchone()
                if not u or u["password_hash"] != hash_password(password):
                    self.send_json({"success": False, "error": "Sai số CCCD hoặc mật khẩu."}, 401)
                    return
                token = secrets.token_hex(24)
                conn.execute("UPDATE users SET status='Đang hoạt động', last_access=? WHERE id=?", (now_str(), u["id"]))
                conn.execute("INSERT INTO sessions (token, account_type, account_id, identifier, role, created_at) VALUES (?, 'user', ?, ?, 'user', ?)", (token, u["id"], u["cccd"], now_str()))
                conn.commit()
                log_user_action(cccd, "LOGIN", "success")
                user_obj = {
                    "id": u["id"], "full_name": u["full_name"], "dob": u["dob"],
                    "address": u["address"], "cccd": u["cccd"], "phone": u["phone"],
                    "email": u["email"]
                }
            finally:
                conn.close()
            self.send_json({"success": True, "token": token, "user": user_obj})
            return

        if path == "/api/user/profile":
            sess = self.get_session("user")
            if not sess:
                self.send_json({"success": False, "error": "Bạn cần đăng nhập để cập nhật thông tin."}, 401)
                return
            u = sess["user"]
            full_name = (body.get("full_name") or u["full_name"]).strip()
            dob = (body.get("dob") or u["dob"]).strip()
            address = (body.get("address") or u["address"]).strip()
            phone = (body.get("phone") or u["phone"]).strip()
            email = (body.get("email") if body.get("email") is not None else u["email"]).strip()
            new_password = (body.get("new_password") or "").strip()
            if not re.fullmatch(r"0\d{8,10}", phone):
                self.send_json({"success": False, "error": "Số điện thoại không hợp lệ."}, 400)
                return
            conn = get_db()
            try:
                conn.execute("""
                    UPDATE users SET full_name=?, dob=?, address=?, phone=?, email=?, last_access=? WHERE id=?
                """, (full_name, dob, address, phone, email, now_str(), u["id"]))
                if new_password:
                    conn.execute("UPDATE users SET password_hash=?, password_display=? WHERE id=?", (hash_password(new_password), new_password, u["id"]))
                conn.commit()
                log_user_action(u["cccd"], "UPDATE_PROFILE", f"phone={phone}")
            finally:
                conn.close()
            self.send_json({"success": True, "user": {"id": u["id"], "full_name": full_name, "dob": dob, "address": address, "cccd": u["cccd"], "phone": phone, "email": email}})
            return

        if path == "/api/admin/login":
            username = (body.get("username") or "").strip()
            password = (body.get("password") or "").strip()
            conn = get_db()
            try:
                a = conn.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()
                if not a or a["password_hash"] != hash_password(password):
                    self.send_json({"success": False, "error": "Sai tên đăng nhập hoặc mật khẩu quản trị."}, 401)
                    return
                token = secrets.token_hex(24)
                conn.execute("INSERT INTO sessions (token, account_type, account_id, identifier, role, created_at) VALUES (?, 'admin', ?, ?, ?, ?)", (token, a["id"], a["contact"] or a["username"], a["role"], now_str()))
                conn.commit()
                log_admin_action(a["contact"], a["username"], "LOGIN", f"role={a['role']}")
                perms = json.loads(a["perms_json"] or "{}")
                admin_obj = {
                    "id": a["id"], "username": a["username"], "full_name": a["full_name"],
                    "dob": a["dob"], "cccd": a["cccd"], "unit": a["unit"],
                    "position": a["position"], "contact": a["contact"],
                    "role": a["role"], "perms": perms
                }
            finally:
                conn.close()
            self.send_json({"success": True, "token": token, "admin": admin_obj})
            return

        if path == "/api/logout":
            sess = self.get_session()
            if sess:
                conn = get_db()
                conn.execute("DELETE FROM sessions WHERE token = ?", (sess["token"],))
                if sess["account_type"] == "user":
                    conn.execute("UPDATE users SET status='Ngoại tuyến' WHERE id=?", (sess["account_id"],))
                    log_user_action(sess["identifier"], "LOGOUT")
                else:
                    log_admin_action(sess["identifier"], sess["admin"]["username"], "LOGOUT")
                conn.commit()
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/admin/users/update":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_users"):
                self.send_json({"success": False, "error": "Bạn không có quyền sửa thông tin người dùng."}, 403)
                return
            uid = body.get("id")
            conn = get_db()
            try:
                conn.execute("""
                    UPDATE users SET full_name=?, dob=?, address=?, phone=?, email=?, status=? WHERE id=?
                """, (body.get("full_name"), body.get("dob"), body.get("address"), body.get("phone"), body.get("email", ""), body.get("status", "Hoạt động"), uid))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "UPDATE_USER", f"id={uid}")
            finally:
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/admin/users/delete":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_users"):
                self.send_json({"success": False, "error": "Bạn không có quyền xóa tài khoản người dùng."}, 403)
                return
            uid = body.get("id")
            conn = get_db()
            try:
                conn.execute("DELETE FROM users WHERE id = ?", (uid,))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "DELETE_USER", f"id={uid}")
            finally:
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/admin/managers/create":
            sess = self.get_session("admin")
            if not sess or sess["role"] != "super_admin":
                self.send_json({"success": False, "error": "Chỉ Quản trị tổng mới được tạo tài khoản quản trị."}, 403)
                return
            username = (body.get("username") or "").strip()
            password = (body.get("password") or "").strip()
            full_name = (body.get("full_name") or "").strip()
            if not all([username, password, full_name]):
                self.send_json({"success": False, "error": "Thiếu tên đăng nhập, mật khẩu hoặc họ tên."}, 400)
                return
            perms = body.get("perms") or {"edit_users": False, "edit_news": True, "approve_news": False, "backup": False, "authority": False}
            conn = get_db()
            try:
                if conn.execute("SELECT id FROM admins WHERE username=?", (username,)).fetchone():
                    self.send_json({"success": False, "error": "Tên đăng nhập quản trị đã tồn tại."}, 409)
                    return
                conn.execute("""
                    INSERT INTO admins (username, password_hash, full_name, dob, cccd, unit, position, contact, role, perms_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    username, hash_password(password), full_name,
                    body.get("dob", ""), body.get("cccd", ""), body.get("unit", ""),
                    body.get("position", ""), body.get("contact", ""),
                    body.get("role", "admin"), json.dumps(perms), now_str()
                ))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "CREATE_MANAGER", f"target={username}")
            finally:
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/admin/managers/update":
            sess = self.get_session("admin")
            if not sess or sess["role"] != "super_admin":
                self.send_json({"success": False, "error": "Chỉ Quản trị tổng mới được sửa tài khoản & quyền hạn."}, 403)
                return
            aid = body.get("id")
            conn = get_db()
            try:
                adm = conn.execute("SELECT * FROM admins WHERE id=?", (aid,)).fetchone()
                if not adm:
                    self.send_json({"success": False, "error": "Không tìm thấy tài khoản quản trị."}, 404)
                    return
                perms = body.get("perms")
                perms_str = json.dumps(perms) if isinstance(perms, dict) else adm["perms_json"]
                conn.execute("""
                    UPDATE admins SET full_name=?, dob=?, cccd=?, unit=?, position=?, contact=?, role=?, perms_json=? WHERE id=?
                """, (
                    body.get("full_name", adm["full_name"]),
                    body.get("dob", adm["dob"]),
                    body.get("cccd", adm["cccd"]),
                    body.get("unit", adm["unit"]),
                    body.get("position", adm["position"]),
                    body.get("contact", adm["contact"]),
                    body.get("role", adm["role"]),
                    perms_str, aid
                ))
                if body.get("password"):
                    conn.execute("UPDATE admins SET password_hash=? WHERE id=?", (hash_password(body["password"]), aid))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "UPDATE_MANAGER", f"id={aid}")
            finally:
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/admin/managers/delete":
            sess = self.get_session("admin")
            if not sess or sess["role"] != "super_admin":
                self.send_json({"success": False, "error": "Chỉ Quản trị tổng mới được xóa tài khoản quản trị."}, 403)
                return
            aid = body.get("id")
            if aid == sess["account_id"]:
                self.send_json({"success": False, "error": "Không thể tự xóa tài khoản đang đăng nhập."}, 400)
                return
            conn = get_db()
            try:
                conn.execute("DELETE FROM admins WHERE id=?", (aid,))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "DELETE_MANAGER", f"id={aid}")
            finally:
                conn.close()
            self.send_json({"success": True})
            return

        if path == "/api/articles/upload-image":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_news"):
                self.send_json({"success": False, "error": "Không có quyền tải ảnh."}, 403)
                return
            data_url = (body.get("data_url") or "").strip()
            m = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", data_url, re.DOTALL)
            if not m:
                self.send_json({"success": False, "error": "Định dạng ảnh không hợp lệ (hỗ trợ PNG/JPG/WEBP)."}, 400)
                return
            ext = "jpg" if m.group(1) == "jpeg" else m.group(1)
            raw = base64.b64decode(m.group(2))
            if len(raw) > 5 * 1024 * 1024:
                self.send_json({"success": False, "error": "Ảnh vượt quá dung lượng tối đa 5MB."}, 400)
                return
            fname = f"news_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}.{ext}"
            fpath = os.path.join(UPLOADS_DIR, fname)
            with open(fpath, "wb") as f:
                f.write(raw)
            self.send_json({"success": True, "url": f"assets/uploads/{fname}"})
            return

        if path == "/api/articles/create":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_news"):
                self.send_json({"success": False, "error": "Bạn không có quyền thêm bài viết."}, 403)
                return
            title = (body.get("title") or "").strip()
            content_html = (body.get("content_html") or "").strip()
            if not title or not content_html:
                self.send_json({"success": False, "error": "Vui lòng nhập tiêu đề và nội dung bài báo."}, 400)
                return
            summary = (body.get("summary") or "").strip()
            if not summary:
                plain = re.sub(r"<[^>]+>", " ", content_html).strip()
                plain = re.sub(r"\s+", " ", plain)
                summary = (plain[:150] + "...") if len(plain) > 150 else plain
            source_url = (body.get("source_url") or "").strip()
            source_text = f"Nguồn: {source_url}" if source_url else "Được viết bởi MedCare."
            image_url = (body.get("image_url") or "assets/banner-medcare.png").strip()
            disease_tags = (body.get("disease_tags") or "").strip()
            status = "approved" if sess["role"] == "super_admin" else "pending"
            conn = get_db()
            try:
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO articles (title, summary, content_html, image_url, source_text, source_url, disease_tags, status, author_name, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (title, summary, content_html, image_url, source_text, source_url, disease_tags, status, sess["admin"]["full_name"], now_str()))
                aid = cur.lastrowid
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "CREATE_ARTICLE", f"id={aid} status={status}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True, "id": aid, "status": status})
            return

        if path == "/api/articles/update":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_news"):
                self.send_json({"success": False, "error": "Không có quyền sửa bài viết."}, 403)
                return
            aid = body.get("id")
            conn = get_db()
            try:
                art = conn.execute("SELECT * FROM articles WHERE id=?", (aid,)).fetchone()
                if not art:
                    self.send_json({"success": False, "error": "Không tìm thấy bài viết."}, 404)
                    return
                source_url = (body.get("source_url") if body.get("source_url") is not None else art["source_url"]).strip()
                source_text = f"Nguồn: {source_url}" if source_url else "Được viết bởi MedCare."
                content_html = body.get("content_html", art["content_html"])
                plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", content_html).strip())
                summary = (plain[:150] + "...") if len(plain) > 150 else plain
                conn.execute("""
                    UPDATE articles SET title=?, summary=?, content_html=?, image_url=?, source_text=?, source_url=?, disease_tags=? WHERE id=?
                """, (
                    body.get("title", art["title"]), summary, content_html,
                    body.get("image_url", art["image_url"]), source_text, source_url,
                    body.get("disease_tags", art["disease_tags"]), aid
                ))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "UPDATE_ARTICLE", f"id={aid}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True})
            return

        if path == "/api/articles/delete":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_news"):
                self.send_json({"success": False, "error": "Không có quyền xóa bài viết."}, 403)
                return
            aid = body.get("id")
            conn = get_db()
            try:
                conn.execute("DELETE FROM articles WHERE id=?", (aid,))
                conn.execute("DELETE FROM article_likes WHERE article_id=?", (aid,))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "DELETE_ARTICLE", f"id={aid}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True})
            return

        if path == "/api/articles/approve":
            sess = self.get_session("admin")
            if not sess or sess["role"] != "super_admin":
                self.send_json({"success": False, "error": "Chỉ Quản trị viên tổng mới có quyền Duyệt báo!"}, 403)
                return
            aid = body.get("id")
            action = body.get("action", "approve")
            new_status = "approved" if action == "approve" else "rejected"
            conn = get_db()
            try:
                conn.execute("UPDATE articles SET status=? WHERE id=?", (new_status, aid))
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], f"{action.upper()}_ARTICLE", f"id={aid}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True, "status": new_status})
            return

        if path == "/api/articles/like":
            aid = body.get("id")
            sess = self.get_session("user")
            user_id = sess["identifier"] if sess else (body.get("user") or "Khách").strip()
            conn = get_db()
            try:
                art = conn.execute("SELECT id, likes_count FROM articles WHERE id=?", (aid,)).fetchone()
                if not art:
                    self.send_json({"success": False, "error": "Bài viết không tồn tại"}, 404)
                    return
                existing = conn.execute(
                    "SELECT id FROM article_likes WHERE article_id=? AND user_identifier=?", (aid, user_id)
                ).fetchone()
                if existing:
                    conn.execute("DELETE FROM article_likes WHERE id=?", (existing["id"],))
                    conn.execute("UPDATE articles SET likes_count = MAX(0, likes_count - 1) WHERE id=?", (aid,))
                    liked = False
                else:
                    conn.execute("INSERT INTO article_likes (article_id, user_identifier, created_at) VALUES (?, ?, ?)", (aid, user_id, now_str()))
                    conn.execute("UPDATE articles SET likes_count = likes_count + 1 WHERE id=?", (aid,))
                    liked = True
                likes = conn.execute("SELECT likes_count FROM articles WHERE id=?", (aid,)).fetchone()["likes_count"]
                conn.commit()
                log_user_action(user_id, "LIKE_ARTICLE" if liked else "UNLIKE_ARTICLE", f"id={aid}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True, "likes_count": likes, "is_liked": liked})
            return

        if path == "/api/rss/fetch":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "edit_news"):
                self.send_json({"success": False, "error": "Không có quyền kéo tin RSS."}, 403)
                return
            rss_url = (body.get("rss_url") or "https://suckhoedoisong.vn/rss/suc-khoe-gia-dinh.rss").strip()
            added = 0
            items_to_add = []
            try:
                req = urllib.request.Request(rss_url, headers={"User-Agent": "MedCareVN/0.0.1.2"})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    xml_bytes = resp.read()
                root = ET.fromstring(xml_bytes)
                for item in root.findall(".//item")[:5]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    desc = re.sub(r"<[^>]+>", " ", (item.findtext("description") or "").strip()).strip()
                    if title:
                        items_to_add.append((title, desc[:200] or title, f"<p>{desc}</p><p><a href='{link}' target='_blank' rel='noopener noreferrer'>Đọc toàn văn tại nguồn gốc ↗</a></p>", link))
            except Exception:
                items_to_add = [
                    (
                        "[RSS Bộ Y tế] Khuyến cáo phòng chống bệnh tim mạch mùa lạnh cho người cao tuổi",
                        "Giữ ấm cơ thể, kiểm tra huyết áp buổi sáng và duy trì uống thuốc đều đặn theo chỉ định bác sĩ.",
                        "<p>Theo khuyến cáo tổng hợp từ Bộ Y tế, thời tiết lạnh làm co mạch máu ngoại vi dễ gây tăng huyết áp đột ngột ở người cao tuổi. Cần giữ ấm cổ, ngực, bàn chân và không ra ngoài tập thể dục quá sớm.</p><p><a href='https://moh.gov.vn' target='_blank' rel='noopener noreferrer'>Xem bài viết gốc trên Bộ Y tế ↗</a></p>",
                        "https://moh.gov.vn"
                    )
                ]

            conn = get_db()
            try:
                for title, summary, html_c, link in items_to_add:
                    if not conn.execute("SELECT id FROM articles WHERE title=?", (title,)).fetchone():
                        conn.execute("""
                            INSERT INTO articles (title, summary, content_html, image_url, source_text, source_url, disease_tags, status, author_name, created_at)
                            VALUES (?, ?, ?, 'assets/banner-medcare.png', ?, ?, 'tin y tế, rss, sức khỏe', 'pending', 'RSS Tự động', ?)
                        """, (title, summary, html_c, f"Nguồn: {link}", link, now_str()))
                        added += 1
                conn.commit()
                log_admin_action(sess["identifier"], sess["admin"]["username"], "RSS_FETCH", f"added={added}")
            finally:
                conn.close()
            _invalidate_articles_cache()
            self.send_json({"success": True, "added": added, "message": f"Đã kéo {added} bài viết mới vào mục Duyệt báo."})
            return

        if path == "/api/feedback":
            content = (body.get("content") or "").strip()
            if not content:
                self.send_json({"success": False, "error": "Nội dung góp ý không được để trống."}, 400)
                return
            sess = self.get_session("user")
            user_id = sess["identifier"] if sess else "Khách"
            user_name = sess["user"]["full_name"] if sess else "Khách"
            conn = get_db()
            try:
                conn.execute("INSERT INTO feedbacks (user_identifier, user_name, content, created_at) VALUES (?, ?, ?, ?)", (user_id, user_name, content, now_str()))
                conn.commit()
                log_user_action(user_id, "FEEDBACK", content[:80])
            finally:
                conn.close()
            self.send_json({"success": True, "message": "Cảm ơn bạn đã đóng góp ý kiến!"})
            return

        if path == "/api/analytics/event":
            ev_type = (body.get("event_type") or "").strip()
            ev_val = (body.get("event_value") or "").strip()
            extra = body.get("extra") or {}
            user_id = body.get("user", "Khách")
            if ev_type and ev_val:
                conn = get_db()
                conn.execute(
                    "INSERT INTO analytics_events (event_type, event_value, extra_json, user_identifier, created_at) VALUES (?, ?, ?, ?, ?)",
                    (ev_type, ev_val, json.dumps(extra, ensure_ascii=False), user_id, now_str())
                )
                conn.commit()
                conn.close()
                log_user_action(user_id, f"EVENT_{ev_type.upper()}", f"{ev_val} {json.dumps(extra, ensure_ascii=False)}")
            self.send_json({"success": True})
            return

        if path == "/api/admin/backup/create":
            sess = self.get_session("admin")
            if not self.has_perm(sess, "backup"):
                self.send_json({"success": False, "error": "Không có quyền tạo bản sao lưu."}, 403)
                return
            sync_external_accounts()
            compute_dashboard_stats(force=True)
            checkpoint_conn = get_db()
            try:
                checkpoint = checkpoint_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if checkpoint and checkpoint[0]:
                    raise sqlite3.OperationalError("WAL checkpoint could not complete")
            except sqlite3.Error:
                self.send_json({"success": False, "error": "Không thể chuẩn bị cơ sở dữ liệu để sao lưu."}, 500)
                return
            finally:
                checkpoint_conn.close()
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            zip_name = f"medcare_backup_{ts}.zip"
            zip_path = os.path.join(BACKUPS_DIR, zip_name)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for folder_name in ["data", "logs", os.path.join("assets", "uploads")]:
                    folder_path = os.path.join(BASE_DIR, folder_name)
                    if not os.path.exists(folder_path):
                        continue
                    for r, _, fs in os.walk(folder_path):
                        for fn in fs:
                            if fn.endswith("-wal") or fn.endswith("-shm"):
                                continue
                            full_p = os.path.join(r, fn)
                            rel_p = os.path.relpath(full_p, BASE_DIR)
                            zf.write(full_p, rel_p)
            log_admin_action(sess["identifier"], sess["admin"]["username"], "CREATE_BACKUP", zip_name)
            self.send_json({"success": True, "filename": zip_name})
            return

        self.send_json({"error": "POST API endpoint không tồn tại"}, 404)


if __name__ == "__main__":
    init_db()
    no_prompt = "--no-prompt" in sys.argv

    print("==============================================================")
    print("      NEN TANG Y TE TRUC TUYEN MEDCARE VN demo-mobileapp    ")
    print("==============================================================")

    if not no_prompt:
        try:
            u_in = input("Nhap ten dang nhap Quan tri tong / DevOps (Enter de giu mac dinh): ").strip()
            if u_in:
                p_in = input("Nhap mat khau Quan tri tong / DevOps: ").strip()
                if p_in:
                    conn = get_db()
                    full_perms = json.dumps({
                        "edit_users": True, "edit_news": True, "approve_news": True,
                        "backup": True, "authority": True, "manage_admins": True
                    })
                    existing = conn.execute("SELECT id FROM admins WHERE username=?", (u_in,)).fetchone()
                    if existing:
                        conn.execute("UPDATE admins SET password_hash=?, role='super_admin', perms_json=? WHERE username=?", (hash_password(p_in), full_perms, u_in))
                    else:
                        conn.execute("""
                            INSERT INTO admins (username, password_hash, full_name, unit, position, contact, role, perms_json, created_at)
                            VALUES (?, ?, ?, 'TP TechLab', 'Quản trị viên tổng', '0564067036', 'super_admin', ?, ?)
                        """, (u_in, hash_password(p_in), f"{u_in} (Quản trị tổng)", full_perms, now_str()))
                    conn.commit()
                    conn.close()
                    with open(DEVOPS_CRED_PATH, "w", encoding="utf-8") as f:
                        json.dump({"user": u_in, "pass": p_in}, f)
                    sync_external_accounts()
                    print(f"[V] Da cap nhat tai khoan Quan tri tong: {u_in}")
        except EOFError:
            pass

    class MedCareServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = MedCareServer(("0.0.0.0", PORT), MedCareHandler)
    print(f"[*] May chu dang chay tai: http://localhost:{PORT}")
    print(f"[*] User Web:     http://localhost:{PORT}/index.html")
    print(f"[*] User Login:   http://localhost:{PORT}/login.html")
    print(f"[*] Admin Login:  http://localhost:{PORT}/admin-login.html")
    print(f"[*] Admin Portal: http://localhost:{PORT}/admin.html")
    print("[*] Case Test User:  CCCD=001207123456 | MK=123123")
    print("[*] Quan tri tong:   thanhphong / 123 (hoac devops / 123123)")
    print("[*] Admin thuong:    admin / 123123")
    print("[*] Nhan Ctrl+C de dung may chu.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[!] Dang dung may chu...")
        server.server_close()
