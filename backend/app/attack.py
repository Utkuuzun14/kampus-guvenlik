"""
MITRE ATT&CK eşlemesi (Enterprise ve ICS). Olay türü (olaylar.sensor) -> teknik kimliği.

Kaynak: https://attack.mitre.org (ATT&CK v20.1, 13.12.2026'da sayfalardan doğrulandı;
gerekçe docs/SOZLESMELER.md §4.1). Fiziksel çevre olaylarının (duman, alev, tek başına
hareket, çevrimdışı, zayıf sinyal) Enterprise ATT&CK'te karşılığı yoktur; bunlar
için kimlik boş kalır, uydurma eşleme yapılmaz.

Mesaj bütünlüğü olayları ATT&CK for ICS'e eşlenir (sensör verisi bir süreç ölçümüdür):
T0830 sayfası 14.12.2026'da okundu (v20.1, taktik Collection); T0856 adı T0830 sayfasındaki
bağlantıdan doğrulandı (gerekçe docs/SOZLESMELER.md §4.2).
"""

# kimlik -> (ad, taktik)
TEKNIKLER = {
    "T1200": ("Hardware Additions", "Initial Access"),
    "T1557.002": ("Adversary-in-the-Middle: ARP Cache Poisoning",
                  "Credential Access, Collection"),
    "T1018": ("Remote System Discovery", "Discovery"),
    # ICS
    "T0856": ("Spoof Reporting Message", "ICS"),
    "T0830": ("Adversary-in-the-Middle", "ICS: Collection"),
}

# olaylar.sensor -> kimlik
OLAY_TEKNIK = {
    "yeni_cihaz": "T1200",        # ağa bilinmeyen donanım eklendi
    "arp_zehirleme": "T1557.002",  # IP-MAC bağının değişmesi, gratuitous ARP seli
    "ag_taramasi": "T1018",       # LAN içinde ARP ile canlı sistem keşfi
    "fiziksel_sizma": "T1200",    # sistem odasında hareket + ağa yeni cihaz
    "imza_yok": "T0856",          # düğüm adına imzasız ölçüm: sahte rapor mesajı
    "imza_gecersiz": "T0856",     # yanlış anahtarla imzalı / değiştirilmiş mesaj
    "tekrar_oynatma": "T0830",    # yakalanmış gerçek mesajın yeniden gönderilmesi
    "supheli_veri": "T0856",      # fiziksel olarak tutarsız ölçüm (olası sahte rapor)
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
