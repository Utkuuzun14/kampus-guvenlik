"""
MITRE ATT&CK eşlemesi (Enterprise). Olay türü (olaylar.sensor) -> teknik kimliği.

Kaynak: https://attack.mitre.org (ATT&CK v20.1, 13.12.2026'da sayfalardan doğrulandı;
gerekçe docs/SOZLESMELER.md §4.1). Fiziksel çevre olaylarının (duman, alev, tek başına
hareket, çevrimdışı, zayıf sinyal) Enterprise ATT&CK'te karşılığı yoktur; bunlar
için kimlik boş kalır, uydurma eşleme yapılmaz.
"""

# kimlik -> (ad, taktik)
TEKNIKLER = {
    "T1200": ("Hardware Additions", "Initial Access"),
    "T1557.002": ("Adversary-in-the-Middle: ARP Cache Poisoning",
                  "Credential Access, Collection"),
    "T1018": ("Remote System Discovery", "Discovery"),
}

# olaylar.sensor -> kimlik
OLAY_TEKNIK = {
    "yeni_cihaz": "T1200",        # ağa bilinmeyen donanım eklendi
    "arp_zehirleme": "T1557.002",  # IP-MAC bağının değişmesi, gratuitous ARP seli
    "ag_taramasi": "T1018",       # LAN içinde ARP ile canlı sistem keşfi
    "fiziksel_sizma": "T1200",    # sistem odasında hareket + ağa yeni cihaz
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
