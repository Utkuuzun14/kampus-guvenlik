"""
Güvenlik kurulumu (docs/GUVENLIK.md): proje CA'sı, sunucu sertifikası, cihaz başına
MQTT hesapları. Üretilen her şey guvenlik/ klasörüne (gitignore) yazılır; parola ve
anahtarlar ekrana yazdırılmaz.

  guvenlik/ca.key, ca.crt           proje CA'sı (10 yıl)
  guvenlik/sunucu.key, sunucu.crt   Mosquitto ve backend (825 gün): <bilgisayar>.local, localhost
  guvenlik/mosquitto_passwd         parolaların özetleri (mosquitto_passwd -U)
  guvenlik/dugumler.env             düğüm ve ağ nöbetçisi ("ag") parolaları (betikler okur)
  backend/.env                      backend'in MQTT hesabı ve mesaj imzası ana anahtarı
                                    (IMZA_ANA_ANAHTAR; diğer satırlara dokunulmaz)
  firmware/include/gizli.h          dugum1'in MQTT hesabı, port 8883 ve yalnızca dugum1'e
                                    özel imza anahtarı (IMZA_ANAHTAR_HEX, ana anahtardan türetilir)
  firmware/include/ca_sertifika.h   firmware'e gömülen CA sertifikası

Çalıştırma (proje kökünden; pip install -r scripts/requirements-guvenlik.txt):
    python scripts/guvenlik_kur.py                  # eksikleri üretir, var olanı korur
    python scripts/guvenlik_kur.py --parola-yenile  # tüm MQTT parolalarını değiştirir
    python scripts/guvenlik_kur.py --sertifika-yenile   # sunucu sertifikasını (CA'yı değil)
    python scripts/guvenlik_kur.py --dugum dugum4   # ek düğüm hesabı
    python scripts/guvenlik_kur.py --imza-yenile    # mesaj imzası ana anahtarını değiştirir
Parola ya da CA değişince broker ve backend yeniden başlatılır, firmware yeniden yüklenir.
"""
import argparse
import getpass
import ipaddress
import os
import re
import secrets
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KOK, "backend"))
from app import imza  # noqa: E402  (yalnızca türetme fonksiyonu; config yüklenmez)

DIZIN = os.path.join(KOK, "guvenlik")
ENV = os.path.join(KOK, "backend", ".env")
GIZLI = os.path.join(KOK, "firmware", "include", "gizli.h")
CA_BASLIK = os.path.join(KOK, "firmware", "include", "ca_sertifika.h")
MOSQUITTO_PASSWD = r"C:\Program Files\mosquitto\mosquitto_passwd.exe"
KART = "dugum1"
DUGUMLER = (KART, "dugum2", "dugum3", "test_dugum")
# Ağ nöbetçisi (scripts/ag_nobetcisi.py): ACL ile yalnızca kampus/guvenlik/ag/# konusuna yazar
AG_HESAP = "ag"
TEST_AG = "test_ag"  # canlı testlerin nöbetçi hesabı


def yol(ad):
    return os.path.join(DIZIN, ad)


def yaz(hedef, metin):
    """Yarım dosya kalmasın diye önce geçici dosyaya yazar."""
    gecici = hedef + ".yeni"
    with open(gecici, "w", encoding="utf-8", newline="\n") as f:
        f.write(metin)
    os.replace(gecici, hedef)


def klasoru_kilitle():
    """guvenlik/ yalnızca bu kullanıcı ve SYSTEM tarafından okunabilsin."""
    os.makedirs(DIZIN, exist_ok=True)
    if sys.platform == "win32":
        subprocess.run(["icacls", DIZIN, "/inheritance:r", "/grant:r",
                        f"{getpass.getuser()}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                       check=True, capture_output=True)
    else:
        os.chmod(DIZIN, 0o700)


# ---------------- Sertifikalar ----------------

def anahtar_yaz(ad, anahtar):
    yaz(yol(ad), anahtar.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()).decode())


def sertifika(konu, veren, acik, imza_anahtari, gun, ekler):
    simdi = datetime.now(timezone.utc)
    s = (x509.CertificateBuilder().subject_name(konu).issuer_name(veren).public_key(acik)
         .serial_number(x509.random_serial_number())
         .not_valid_before(simdi - timedelta(days=1))  # cihaz saati biraz geride olabilir
         .not_valid_after(simdi + timedelta(days=gun)))
    for ek, kritik in ekler:
        s = s.add_extension(ek, critical=kritik)
    return s.sign(imza_anahtari, hashes.SHA256())


def anahtar_kullanimi(ca):
    return x509.KeyUsage(digital_signature=True, key_cert_sign=ca, crl_sign=ca,
                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                         key_agreement=False, encipher_only=False, decipher_only=False)


def ca_uret(adlar):
    anahtar = ec.generate_private_key(ec.SECP256R1())
    ad = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Kampus Guvenlik Proje CA")])
    # Ad kısıtı: CA anahtarı çalınsa bile bu CA'ya güvenen tarayıcı başka siteler için
    # imzalanan sertifikayı reddeder. mbedTLS (ESP32) bu eki tanımadığı için kritik değil.
    kisit = x509.NameConstraints(
        [x509.DNSName(a) for a in adlar]
        + [x509.IPAddress(ipaddress.ip_network("127.0.0.0/8"))], None)
    s = sertifika(ad, ad, anahtar.public_key(), anahtar, 3650, [
        (x509.BasicConstraints(ca=True, path_length=0), True),
        (anahtar_kullanimi(True), True), (kisit, False),
        (x509.SubjectKeyIdentifier.from_public_key(anahtar.public_key()), False)])
    anahtar_yaz("ca.key", anahtar)
    yaz(yol("ca.crt"), s.public_bytes(serialization.Encoding.PEM).decode())


def sunucu_uret(adlar):
    with open(yol("ca.key"), "rb") as f:
        ca_anahtar = serialization.load_pem_private_key(f.read(), None)
    with open(yol("ca.crt"), "rb") as f:
        ca = x509.load_pem_x509_certificate(f.read())
    anahtar = ec.generate_private_key(ec.SECP256R1())
    s = sertifika(
        x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, adlar[0])]), ca.subject,
        anahtar.public_key(), ca_anahtar, 825, [
            (x509.BasicConstraints(ca=False, path_length=None), True),
            (anahtar_kullanimi(False), True),
            (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
            (x509.SubjectAlternativeName(
                [x509.DNSName(a) for a in adlar]
                + [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False),
            (x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_anahtar.public_key()), False)])
    anahtar_yaz("sunucu.key", anahtar)
    yaz(yol("sunucu.crt"), s.public_bytes(serialization.Encoding.PEM).decode())


# ---------------- Hesaplar ----------------

def env_oku(dosya):
    if not os.path.exists(dosya):
        return {}
    with open(dosya, encoding="utf-8") as f:
        return dict(s.strip().split("=", 1) for s in f if "=" in s and not s.startswith("#"))


def satirlari_guncelle(dosya, degerler, desen, bicim):
    """Var olan anahtarların değerini değiştirir, olmayanı sona ekler."""
    with open(dosya, encoding="utf-8") as f:
        satirlar = f.read().splitlines()
    kalan = dict(degerler)
    for i, s in enumerate(satirlar):
        m = re.match(desen, s)
        if m and m[1] in degerler:
            satirlar[i] = bicim.format(m[1], degerler[m[1]])
            kalan.pop(m[1], None)
    satirlar += [bicim.format(a, d) for a, d in kalan.items()]
    yaz(dosya, "\n".join(satirlar) + "\n")


def passwd_yaz(hesaplar):
    gecici = yol("mosquitto_passwd.yeni")
    with open(gecici, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{ad}:{parola}\n" for ad, parola in hesaplar.items())
    # -U düz metin dosyayı yerinde özetler: parola komut satırında görünmez
    subprocess.run([MOSQUITTO_PASSWD, "-U", gecici], check=True, capture_output=True)
    with open(gecici, encoding="utf-8") as f:
        icerik = f.read()
    if any(p in icerik for p in hesaplar.values()):
        os.remove(gecici)
        raise RuntimeError("mosquitto_passwd parolaları özetlemedi")
    os.replace(gecici, yol("mosquitto_passwd"))


def main():
    ap = argparse.ArgumentParser(description="CA, sunucu sertifikası ve MQTT hesapları")
    ap.add_argument("--parola-yenile", action="store_true")
    ap.add_argument("--sertifika-yenile", action="store_true")
    ap.add_argument("--dugum", action="append", default=[], help="ek düğüm hesabı")
    ap.add_argument("--imza-yenile", action="store_true",
                    help="mesaj imzası ana anahtarını yeniler (tüm düğümler yeniden yüklenir)")
    arg = ap.parse_args()
    for d in arg.dugum:
        if not re.fullmatch(r"[a-z0-9_]{3,32}", d):  # ACL'de %u: + # / olamaz
            ap.error(f"geçersiz düğüm adı: {d}")

    klasoru_kilitle()
    adlar = [f"{socket.gethostname()}.local", "localhost"]
    if not os.path.exists(yol("ca.key")):
        ca_uret(adlar)
        arg.sertifika_yenile = True
        print("CA üretildi")
    if arg.sertifika_yenile or not os.path.exists(yol("sunucu.key")):
        sunucu_uret(adlar)
        print(f"Sunucu sertifikası üretildi: {', '.join(adlar)}, 127.0.0.1")
    with open(yol("ca.crt"), encoding="utf-8") as f:
        pem = f.read()
    yaz(CA_BASLIK, "// scripts/guvenlik_kur.py üretti; gitignore'da.\n#pragma once\n"
        f'static const char CA_SERTIFIKA[] = R"PEM({pem})PEM";\n')

    eski = env_oku(yol("dugumler.env"))
    hesaplar = {}
    for d in sorted({*DUGUMLER, AG_HESAP, TEST_AG, *arg.dugum, *eski}):
        hesaplar[d] = (None if arg.parola_yenile else eski.get(d)) or secrets.token_urlsafe(24)
    env = env_oku(ENV)
    backend = env.get("MQTT_PAROLA") if env.get("MQTT_KULLANICI") == "backend" else None
    backend = (None if arg.parola_yenile else backend) or secrets.token_urlsafe(24)

    passwd_yaz({"backend": backend, **hesaplar})
    yaz(yol("dugumler.env"), "".join(f"{a}={p}\n" for a, p in hesaplar.items()))
    # Mesaj imzası (docs/GUVENLIK.md §4.4): ana anahtar yalnızca sunucuda; karta kendi anahtarı
    ana = env.get("IMZA_ANA_ANAHTAR", "")
    yeni_imza = arg.imza_yenile or not re.fullmatch(r"[0-9a-f]{64}", ana)
    if yeni_imza:
        ana = secrets.token_hex(32)
    satirlari_guncelle(ENV, {"MQTT_HOST": "127.0.0.1", "MQTT_PORT": "1883",
                             "MQTT_KULLANICI": "backend", "MQTT_PAROLA": backend,
                             "IMZA_ANA_ANAHTAR": ana},
                       r"\s*([A-Z0-9_]+)\s*=", "{}={}")
    if os.path.exists(GIZLI):
        kart_anahtari = imza.dugum_anahtari(bytes.fromhex(ana), KART).hex()
        satirlari_guncelle(GIZLI, {"MQTT_PORT": "8883", "MQTT_KULLANICI": f'"{KART}"',
                                   "MQTT_PAROLA": f'"{hesaplar[KART]}"',
                                   "IMZA_ANAHTAR_HEX": f'"{kart_anahtari}"'},
                           r"\s*#define\s+([A-Z0-9_]+)\s", "#define {} {}")
    print(f"MQTT hesapları yazıldı: backend, {', '.join(hesaplar)} (parolalar gösterilmez)")
    print("İmza ana anahtarı " + ("üretildi" if yeni_imza else "korundu")
          + f"; {KART} anahtarı gizli.h'ye yazıldı (anahtarlar gösterilmez)")


if __name__ == "__main__":
    main()
