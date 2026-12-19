"""
MITRE ATT&CK eşlemesi (Enterprise ve ICS). Olay türü (olaylar.sensor) -> teknik kimliği.

Kaynak: https://attack.mitre.org (ATT&CK v20.1, 13.12.2026'da sayfalardan doğrulandı;
gerekçe docs/SOZLESMELER.md §4.1). Fiziksel çevre olaylarının (duman, alev, tek başına
hareket, çevrimdışı, zayıf sinyal) Enterprise ATT&CK'te karşılığı yoktur; bunlar
için kimlik boş kalır, uydurma eşleme yapılmaz.

Mesaj bütünlüğü olayları ATT&CK for ICS'e eşlenir (sensör verisi bir süreç ölçümüdür).
19.12.2026 doğrulaması (attack.mitre.org, içerik v20.1; gerekçe docs/SOZLESMELER.md §4.2):
v18.1 → v19.0 değişiklik kaydında (changelog.json, ics-attack) T0856 Spoof Reporting Message ve
T0855 Unauthorized Command Message "revocations" altında, T1692 Unauthorized Message ile
T1692.001 / T1692.002 "additions" altında; /techniques/T0856/ T1692/002'ye yönleniyor. Bu yüzden
imza_yok, imza_gecersiz, supheli_veri ve tekrar_oynatma T1692.002'ye eşlenir. T0856 ve T0830
eski kayıtlar için TEKNIKLER'de kalır.

Ağ Tanıklığı olayları (19.12.2026, ICS teknik sayfaları okundu): T0832 Manipulation of View
(v1.0, Impact) ve T0815 Denial of View (v1.1, Impact). İkisi de etki düzeyinde eşleşir; sayfalar
fiziksel sensör aldatmayı/körlemeyi anmaz (gerekçe docs/SOZLESMELER.md §4.4). 19.12.2026: ikisi de
v19.0'da kaldırılmadı/değişmedi (T0832 v1.0, T0815 v1.1, son değişiklik 15.04.2025).
"""

# kimlik -> (ad, taktik)
TEKNIKLER = {
    "T1200": ("Hardware Additions", "Initial Access"),
    "T1557.002": ("Adversary-in-the-Middle: ARP Cache Poisoning",
                  "Credential Access, Collection"),
    "T1018": ("Remote System Discovery", "Discovery"),
    # ICS
    "T1692.002": ("Unauthorized Message: Reporting Message",
                  "ICS: Evasion, Impair Process Control"),
    # Eski kayıtlar (19.12.2026 öncesi olaylarda yazılı kalır)
    "T0856": ("Spoof Reporting Message (v19'da kaldırıldı → T1692.002)", "ICS"),
    "T0830": ("Adversary-in-the-Middle", "ICS: Collection"),
    "T0832": ("Manipulation of View", "ICS: Impact"),
    "T0815": ("Denial of View", "ICS: Impact"),
}

# olaylar.sensor -> kimlik
OLAY_TEKNIK = {
    "yeni_cihaz": "T1200",        # ağa bilinmeyen donanım eklendi
    "arp_zehirleme": "T1557.002",  # IP-MAC bağının değişmesi, gratuitous ARP seli
    "ag_taramasi": "T1018",       # LAN içinde ARP ile canlı sistem keşfi
    "fiziksel_sizma": "T1200",    # sistem odasında hareket + ağa yeni cihaz
    "sizma_supheli": "T1200",     # PIR–RF uyuşmazlığı + ağa yeni cihaz, mesai dışı (şüphe)
    "imza_yok": "T1692.002",       # düğüm adına imzasız ölçüm: yetkisiz rapor mesajı
    "imza_gecersiz": "T1692.002",  # yanlış anahtarla imzalı / değiştirilmiş rapor mesajı
    "tekrar_oynatma": "T1692.002", # eski gerçek mesajın yeniden gönderilmesi: yetkisiz rapor
    "supheli_veri": "T1692.002",   # fiziksel olarak tutarsız ölçüm (olası yetkisiz rapor)
    "hayalet_hareket": "T0832",   # tekrarlayan PIR–RF uyuşmazlığı: olası sahte PIR girdisi
    "sensor_korleme": "T0815",    # tekrarlayan RF–PIR uyuşmazlığı: olası PIR körleme
    # pir_uyusmazligi / rf_uyusmazligi (tek uyuşmazlık, bilgi): gözlemdir, teşhis değil → eşleme yok
}


def teknik(sensor):
    """Olay türünün ATT&CK kimliği; karşılığı yoksa None."""
    return OLAY_TEKNIK.get(sensor)


def ad(kimlik):
    return TEKNIKLER[kimlik][0] if kimlik in TEKNIKLER else None


def adres(kimlik):
    """attack.mitre.org sayfası: T1557.002 -> /techniques/T1557/002/"""
    if not kimlik:
        return None
    return "https://attack.mitre.org/techniques/" + kimlik.replace(".", "/") + "/"
