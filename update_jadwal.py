import json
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

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))

def update_jadwal_dan_json(json_path="jadwal_shalat_dan_hadits.json"):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Update tanggal Masehi
    data["poster_config"]["tanggal_masehi"] = tanggal_masehi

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

    # Mapping nama waktu di JSON ke key respons API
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

    # Opsional: Ambil hadits harian jika url_sumber_hadits diisi endpoint JSON yang kompatibel
    url_hadits = data.get("hadits_harian", {}).get("url_sumber_hadits", "").strip()
    if url_hadits:
        try:
            res_hadits = fetch_json(url_hadits)
            # Contoh penyesuaian jika endpoint mengembalikan format standar (data.arab & data.id)
            if "data" in res_hadits and isinstance(res_hadits["data"], dict):
                h = res_hadits["data"]
                if "arab" in h:
                    data["hadits_harian"]["teks_arab"] = h["arab"]
                if "id" in h:
                    data["hadits_harian"]["terjemahan"] = h["id"]
        except Exception as e:
            print(f"Melewati pembaruan hadits otomatis: {e}")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Berhasil memperbarui {json_path} untuk {tanggal_masehi}")

if __name__ == "__main__":
    update_jadwal_dan_json()
