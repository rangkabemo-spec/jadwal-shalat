import json
import re
import html
import urllib.request
from datetime import datetime, timezone, timedelta

# 1. Konfigurasi Zona Waktu WIB (UTC+7)
WIB = timezone(timedelta(hours=7))
now = datetime.now(WIB)

# Daftar nama hari & bulan dalam Bahasa Indonesia
HARI = {
    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu"
}
BULAN = {
    1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei", 6: "Juni",
    7: "Juli", 8: "Agustus", 9: "September", 10: "Oktober", 11: "November", 12: "Desember"
}

tanggal_masehi = f"{HARI[now.strftime('%A')]}, {now.day} {BULAN[now.month]} {now.year}"

# 2. ID Kota dari API publik (referensi Kemenag via MyQuran API v2)
KOTA_MAP = {
    "dki_jakarta": "1301",   # KOTA JAKARTA
    "kota_bekasi": "1221",   # KOTA BEKASI
    "kab_bekasi": "1203",    # KAB. BEKASI
    "kab_karawang": "1212"   # KAB. KARAWANG
}

def fetch_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")

def fetch_json(url):
    return json.loads(fetch_text(url))

def cek_catatan_khusus(tanggal_hijriah_str):
    """
    Mengecek angka tanggal dari string tanggal_hijriah (contoh: '14 Rajab 1448 H').
    Jika tanggal Hijriah adalah 13, 14, atau 15, otomatis menampilkan catatan Puasa Sunnah Ayaamul Biidh.
    """
    if not tanggal_hijriah_str:
        return ""
    match = re.search(r"\b(\d{1,2})\b", tanggal_hijriah_str)
    if match:
        hari_hijriah = int(match.group(1))
        if hari_hijriah in (13, 14, 15):
            return "(Puasa Sunnah Ayaamul Biidh)"
    return ""

def ambil_hadits_dari_web(url_hadits):
    """
    Mengambil hadits harian dari https://hadits.in/harian (HTML) atau endpoint JSON.
    Mendukung format perawi dengan atau tanpa titik (misal: 'HR Tirmidzi 2442' atau 'HR. Muslim').
    """
    raw = fetch_text(url_hadits)
    # 1. Coba parsing sebagai JSON terlebih dahulu
    try:
        res_json = json.loads(raw)
        if "data" in res_json and isinstance(res_json["data"], dict):
            h = res_json["data"]
            return {
                "judul": h.get("judul", ""),
                "pengantar": h.get("pengantar", ""),
                "teks_arab": h.get("arab", ""),
                "terjemahan": h.get("id", ""),
                "sumber_hadits": h.get("sumber", "")
            }
    except json.JSONDecodeError:
        pass

    # 2. Parsing HTML (seperti https://hadits.in/harian)
    clean_html = re.sub(r"<(script|style).*?>.*?</\1>", " ", raw, flags=re.DOTALL | re.IGNORECASE)
    text_only = html.unescape(re.sub(r"<[^>]+>", "\n", clean_html))
    lines = [line.strip() for line in text_only.splitlines() if line.strip()]

    hasil = {
        "judul": "",
        "pengantar": "",
        "teks_arab": "",
        "terjemahan": "",
        "sumber_hadits": ""
    }

    # Cari baris teks Arab
    arab_index = -1
    for i, line in enumerate(lines):
        if re.search(r"[\u0600-\u06FF]{10,}", line):
            hasil["teks_arab"] = line
            arab_index = i
            break

    if arab_index != -1:
        # Ambil baris judul/kategori tepat sebelum teks Arab (jika bukan tanggal/header navigasi)
        if arab_index > 0:
            prev_line = lines[arab_index - 1]
            if (
                len(prev_line) > 5
                and "Hadits Hari Ini" not in prev_line
                and not re.search(r"\d{4}", prev_line)
            ):
                hasil["judul"] = prev_line

        # Cari terjemahan Bahasa Indonesia setelah teks Arab
        for next_line in lines[arab_index + 1 : arab_index + 8]:
            if len(next_line) > 30 and not re.search(r"[\u0600-\u06FF]{5,}", next_line):
                hasil["terjemahan"] = next_line
                break

    # Cari keterangan perawi (mendukung 'HR Tirmidzi 2442' maupun 'HR. Muslim')
    for line in lines:
        m_hr = re.search(r"\b(HR\.?\s+[A-Za-z0-9][A-Za-z0-9\s\-]*)", line)
        if m_hr:
            hasil["sumber_hadits"] = m_hr.group(1).strip()
            break

    return hasil

def update_jadwal_dan_json(json_path="jadwal_shalat_dan_hadits.json"):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Update tanggal Masehi
    data["poster_config"]["tanggal_masehi"] = tanggal_masehi

    # Ambil tanggal Hijriah hari ini (jika tersedia dari API MyQuran)
    try:
        res_hijri = fetch_json("https://api.myquran.com/v2/cal/hijr/?adj=-1")
        if res_hijri.get("status") and "data" in res_hijri:
            date_list = res_hijri["data"].get("date", [])
            if len(date_list) >= 2:
                data["poster_config"]["tanggal_hijriah"] = date_list[1]
    except Exception as e:
        print(f"Menggunakan tanggal_hijriah yang ada di JSON (gagal fetch API Hijriah): {e}")

    # Terapkan logika catatan_khusus berdasarkan tanggal Hijriah (13, 14, 15)
    tanggal_hijriah = data["poster_config"].get("tanggal_hijriah", "")
    data["poster_config"]["catatan_khusus"] = cek_catatan_khusus(tanggal_hijriah)

    # Ambil jadwal shalat per wilayah
    hasil_wilayah = {}
    for key, kota_id in KOTA_MAP.items():
        url = f"https://api.myquran.com/v2/sholat/jadwal/{kota_id}/{now.year}/{now.month:02d}/{now.day:02d}"
        try:
            res = fetch_json(url)
            jadwal = res["data"]["jadwal"]
            hasil_wilayah[key] = jadwal
        except Exception as e:
            print(f"Gagal mengambil jadwal untuk {key}: {e}")
            return

    mapping_waktu = [
        ("Imsak", "imsak"),
        ("Shubuh", "subuh"),
        ("Syuruq", "terbit"),
        ("Dhuha", "dhuha"),
        ("Zhuhur", "dzuhur"),
        ("'Ashar", "ashar"),
        ("Maghrib", "maghrib"),
        ("'Isya", "isya"),
    ]

    waktu_list = []
    for label, api_key in mapping_waktu:
        waktu_list.append({
            "nama": label,
            "dki_jakarta": hasil_wilayah["dki_jakarta"][api_key],
            "kota_bekasi": hasil_wilayah["kota_bekasi"][api_key],
            "kab_bekasi": hasil_wilayah["kab_bekasi"][api_key],
            "kab_karawang": hasil_wilayah["kab_karawang"][api_key],
        })

    data["jadwal_shalat"]["waktu"] = waktu_list

    # Ambil hadits harian dari url_sumber_hadits (default: https://hadits.in/harian)
    url_hadits = data.get("hadits_harian", {}).get("url_sumber_hadits", "").strip()
    if url_hadits:
        try:
            h = ambil_hadits_dari_web(url_hadits)
            if h.get("teks_arab") or h.get("terjemahan"):
                data["hadits_harian"]["judul"] = h.get("judul", "")
                data["hadits_harian"]["pengantar"] = h.get("pengantar", "")
                if h.get("teks_arab"):
                    data["hadits_harian"]["teks_arab"] = h["teks_arab"]
                if h.get("terjemahan"):
                    data["hadits_harian"]["terjemahan"] = h["terjemahan"]
                if h.get("sumber_hadits"):
                    data["hadits_harian"]["sumber_hadits"] = h["sumber_hadits"]
        except Exception as e:
            print(f"Melewati pembaruan hadits otomatis: {e}")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Berhasil memperbarui {json_path} untuk {tanggal_masehi} ({tanggal_hijriah})")
    print(f"Hadits: {data['hadits_harian']['sumber_hadits']} | Judul: {data['hadits_harian']['judul']}")
    print(f"Catatan khusus: '{data['poster_config']['catatan_khusus']}'")

if __name__ == "__main__":
    update_jadwal_dan_json()
