"""
Ağ nöbetçisi: sistem odası Wi-Fi ağında ARP ve DHCP trafiğini PASİF dinler, şüpheli
durumları MQTT (TLS 8883, "ag" hesabı) ile backend'e bildirir (docs/SOZLESMELER.md §2, §4.1).

  YALNIZCA KENDİ AĞINIZDA (ya da yazılı izinli olduğunuz ağda) KULLANIN.

Tespitler:
  yeni_cihaz      daha önce görülmemiş ve bilinen listesinde olmayan MAC     (T1200)
  arp_zehirleme   bir IP'nin MAC'i değişti (özellikle ağ geçidi), aynı MAC
                  çok IP iddia ediyor, aşırı gratuitous ARP                   (T1557.002)
  ag_taramasi     bir cihazdan kısa sürede çok sayıda farklı hedefe ARP isteği (T1018)

Sınırlar:
  - Hiç paket GÖNDERMEZ (scapy'nin yalnızca sniff'i kullanılır; send/sr yok).
  - Yalnızca yapılandırmadaki arayüzde ve alt ağda çalışır: bilgisayarın o arayüzdeki
    adresi alt ağda değilse başlamaz; alt ağ dışı adres taşıyan paketler yok sayılır.
  - Karışık mod (promiscuous) kapalı: yalnızca bu bilgisayara gelen ve yayın (broadcast)
    paketleri görülür. Wi-Fi'de başka iki cihaz arasındaki tek-hedefli ARP yanıtı
    görünmez; zehirleme bu bilgisayarı ya da yayını hedeflerse yakalanır.
  - MAC adresleri ekrana ve olay mesajlarına maskeli yazılır (aa:bb:cc:xx:xx:xx).
    Tam liste yalnızca guvenlik/ag_bilinen.json'da (gitignore) durur.

Gereksinim: Windows'ta Npcap (https://npcap.com), pip install -r scripts/requirements-ag.txt
Çalıştırma (proje kökünden, backend venv'iyle):
    copy scripts\\ag_nobetcisi.example.json scripts\\ag_nobetcisi.json   (sonra düzenleyin)
    python scripts/ag_nobetcisi.py --ogren 300     # 5 dk öğrenme: görülenler "bilinen" olur
    python scripts/ag_nobetcisi.py                 # nöbet
    python scripts/ag_nobetcisi.py --listele       # görülen cihazlar (maskeli)
    python scripts/ag_nobetcisi.py --onayla aa:bb:cc:dd:ee:ff   # bir cihazı bilinenlere ekle
    python scripts/ag_nobetcisi.py --uyarilanlari-sifirla       # deneme tekrarı: uyarılanları unut
"""
import argparse
import ipaddress
import json
import os
import sys
import threading
import time
from collections import deque

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YAPILANDIRMA = os.path.join(KOK, "scripts", "ag_nobetcisi.json")
BILINEN_DOSYA = os.path.join(KOK, "guvenlik", "ag_bilinen.json")
NPCAP_DLL = r"C:\Windows\System32\Npcap\wpcap.dll"
HESAP = "ag"
KONU = "kampus/guvenlik/ag"
ENVANTER_SN = 30
ENVANTER_EN_COK = 30  # broker max_packet_size 4096: 30 cihaz ~2,7 KB

VARSAYILAN = {
    "arayuz": "Wi-Fi",
    "alt_ag": "",
    "ag_gecidi": "",
    "mqtt_host": "127.0.0.1",
    "mqtt_port": 8883,
    "tarama_esik": 15,           # farklı hedef IP sayısı ...
    "tarama_pencere_sn": 10,     # ... bu süre içinde
    "gratuitous_esik": 10,
    "gratuitous_pencere_sn": 60,
    "coklu_ip_esik": 3,          # aynı MAC'in iddia ettiği farklı IP sayısı ...
    "coklu_ip_pencere_sn": 300,  # ... bu süre içinde
    "bag_omru_sn": 1800,         # bu kadar görülmeyen IP-MAC bağı değişirse DHCP yeniden ataması sayılır
    "olay_bekleme_sn": 300,      # aynı tespit için iki olay arası
}

YAYIN = {"ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"}


def mac_maskele(mac):
    """aa:bb:cc:dd:ee:ff -> aa:bb:cc:xx:xx:xx (backend kurallar.mac_maskele ile aynı)."""
    parca = (mac or "").lower().split(":")
    if len(parca) != 6:
        return "??:??:??:xx:xx:xx"
    return ":".join(parca[:3] + ["xx"] * 3)


def gecerli_mac(mac):
    """Tek-hedefli (unicast) gerçek MAC mi? Yayın ve çoklu yayın (multicast) değil."""
    if not mac or mac in YAYIN:
        return False
    try:
        return int(mac.split(":")[0], 16) & 1 == 0
    except ValueError:
        return False


# ---------------- Saf tespit mantığı (scapy'siz, testlerde doğrudan kullanılır) ----------------

class AgDedektoru:
    """
    Paket özetlerini işleyip olay sözlükleri döndürür. Saat parametreyle verilir.
    Paket özeti:
      {"tur": "arp", "op": 1|2, "mac": gönderen MAC, "ip": gönderen IP, "hedef_ip": ...}
      {"tur": "dhcp", "mac": istemci MAC, "ip": istemcinin IP'si ya da None}
    Olay: {"olay": "yeni_cihaz"|"arp_zehirleme"|"ag_taramasi", "mac", "ip",
           "neden"?, "sayi"?, "eski_mac"?}
    """

    def __init__(self, alt_ag, gecit_ip=None, kendi_mac=None, bilinen=(), bilinmeyen=(),
                 esikler=None, ogrenme_bitis=0.0):
        self.alt_ag = ipaddress.IPv4Network(alt_ag)
        self.gecit_ip = gecit_ip
        self.kendi_mac = (kendi_mac or "").lower()
        self.bilinen = {m.lower() for m in bilinen}
        # daha önce uyarılmış (mac -> ilk görülme): yeniden başlatınca tekrar uyarı yok
        bilinmeyen = bilinmeyen if isinstance(bilinmeyen, dict) else dict.fromkeys(bilinmeyen, 0)
        self.bilinmeyen = {m.lower(): int(t or 0) for m, t in bilinmeyen.items()}
        self.e = {**VARSAYILAN, **(esikler or {})}
        self.ogrenme_bitis = ogrenme_bitis
        self.cihazlar = {}      # mac -> {"ip", "ilk", "son"}
        self.ip_mac = {}        # ip -> (mac, son görülme)
        self.mac_ipler = {}     # mac -> {ip: son görülme}
        self.istekler = {}      # mac -> deque[(zaman, hedef_ip)]
        self.gratuitous = {}    # mac -> deque[zaman]
        self.son_uyari = {}     # (olay, anahtar, neden) -> zaman
        self.yok_sayilan = 0    # alt ağ dışı paket sayısı

    def ogreniyor(self, simdi):
        return simdi < self.ogrenme_bitis

    def _ag_ici(self, ip):
        try:
            return ipaddress.IPv4Address(ip) in self.alt_ag
        except (ValueError, TypeError):
            return False

    def _uyar(self, olay, anahtar, simdi, neden=None, **alanlar):
        """Aynı tespit için olay_bekleme_sn dolmadan ikinci olay üretilmez."""
        k = (olay, anahtar, neden)
        son = self.son_uyari.get(k)
        if son is not None and simdi - son < self.e["olay_bekleme_sn"]:
            return []
        self.son_uyari[k] = simdi
        o = {"olay": olay, **alanlar}
        if neden:
            o["neden"] = neden
        return [o]

    def isle(self, paket, simdi):
        mac = (paket.get("mac") or "").lower()
        ip = paket.get("ip")
        if ip in (None, "", "0.0.0.0"):
            ip = None
        if not gecerli_mac(mac):
            return []
        if ip is not None and not self._ag_ici(ip):
            self.yok_sayilan += 1  # yapılandırılan alt ağın dışı: dokunulmaz
            return []
        if paket.get("tur") == "arp" and paket.get("hedef_ip") and \
                not self._ag_ici(paket["hedef_ip"]):
            self.yok_sayilan += 1
            return []
        if mac == self.kendi_mac:
            return []

        olaylar = self._cihaz(mac, ip, simdi)
        if ip is not None:
            olaylar += self._bag(mac, ip, simdi)
        if paket.get("tur") == "arp":
            olaylar += self._arp(mac, ip, paket, simdi)
        return olaylar

    def _cihaz(self, mac, ip, simdi):
        c = self.cihazlar.get(mac)
        if c is None:
            self.cihazlar[mac] = {"ip": ip, "ilk": simdi, "son": simdi}
            if self.ogreniyor(simdi):
                self.bilinen.add(mac)
                self.bilinmeyen.pop(mac, None)
                return []
            if mac in self.bilinen or mac in self.bilinmeyen:
                return []
            self.bilinmeyen[mac] = int(simdi)
            return self._uyar("yeni_cihaz", mac, simdi, mac=mac, ip=ip)
        c["son"] = simdi
        if ip:
            c["ip"] = ip
        return []

    def _bag(self, mac, ip, simdi):
        olaylar = []
        onceki = self.ip_mac.get(ip)
        if onceki and onceki[0] != mac and simdi - onceki[1] <= self.e["bag_omru_sn"]:
            neden = "gecit_mac_degisti" if ip == self.gecit_ip else "mac_degisti"
            olaylar += self._uyar("arp_zehirleme", ip, simdi, neden, mac=mac, ip=ip,
                                  eski_mac=onceki[0])
        self.ip_mac[ip] = (mac, simdi)

        ipler = self.mac_ipler.setdefault(mac, {})
        ipler[ip] = simdi
        pencere = self.e["coklu_ip_pencere_sn"]
        for eski in [i for i, t in ipler.items() if simdi - t > pencere]:
            del ipler[eski]
        if len(ipler) >= self.e["coklu_ip_esik"]:
            olaylar += self._uyar("arp_zehirleme", mac, simdi, "coklu_ip", mac=mac, ip=ip,
                                  sayi=len(ipler))
        return olaylar

    def _arp(self, mac, ip, paket, simdi):
        olaylar = []
        hedef = paket.get("hedef_ip")
        # Gratuitous: gönderen kendi adresini soruyor/duyuruyor (psrc == pdst)
        if ip and hedef == ip:
            kuyruk = self.gratuitous.setdefault(mac, deque())
            kuyruk.append(simdi)
            while kuyruk and simdi - kuyruk[0] > self.e["gratuitous_pencere_sn"]:
                kuyruk.popleft()
            if len(kuyruk) >= self.e["gratuitous_esik"]:
                olaylar += self._uyar("arp_zehirleme", mac, simdi, "gratuitous_sel", mac=mac,
                                      ip=ip, sayi=len(kuyruk))
            return olaylar
        # Tarama: ARP isteği (op 1), farklı hedefler
        if paket.get("op") == 1 and hedef:
            kuyruk = self.istekler.setdefault(mac, deque())
            kuyruk.append((simdi, hedef))
            while kuyruk and simdi - kuyruk[0][0] > self.e["tarama_pencere_sn"]:
                kuyruk.popleft()
            farkli = len({h for _, h in kuyruk})
            if farkli >= self.e["tarama_esik"]:
                olaylar += self._uyar("ag_taramasi", mac, simdi, mac=mac, ip=ip, sayi=farkli)
        return olaylar

    def envanter(self, simdi, en_cok=ENVANTER_EN_COK):
        """Son 24 saatte görülen cihazlar, son görülen önce."""
        liste = sorted(((m, c) for m, c in self.cihazlar.items() if simdi - c["son"] <= 86400),
                       key=lambda x: -x[1]["son"])
        return [{"mac": m, "ip": c["ip"], "bilinen": m in self.bilinen,
                 "ilk": int(c["ilk"]), "son": int(c["son"])} for m, c in liste[:en_cok]]


# ---------------- Paket çözme (scapy) ----------------

def paketi_coz(pkt):
    """scapy paketi -> AgDedektoru paket özeti; ilgisizse None."""
    from scapy.layers.dhcp import BOOTP, DHCP
    from scapy.layers.l2 import ARP

    if ARP in pkt:
        a = pkt[ARP]
        if a.op not in (1, 2):
            return None
        return {"tur": "arp", "op": int(a.op), "mac": a.hwsrc, "ip": a.psrc, "hedef_ip": a.pdst}
    if BOOTP in pkt and DHCP in pkt:
        b = pkt[BOOTP]
        secenek = {o[0]: o[1] for o in pkt[DHCP].options if isinstance(o, tuple) and len(o) >= 2}
        tip = secenek.get("message-type")
        tip = {"discover": 1, "offer": 2, "request": 3, "ack": 5}.get(tip, tip)
        mac = ":".join(f"{x:02x}" for x in bytes(b.chaddr)[:6])
        if tip in (2, 5):    # offer / ack: sunucu istemciye adres verdi
            ip = b.yiaddr
        elif tip == 3:       # request
            ip = secenek.get("requested_addr") or b.ciaddr
        else:                # discover vb.: adres henüz yok
            ip = b.ciaddr
        return {"tur": "dhcp", "mac": mac, "ip": ip}
    return None


# ---------------- Dosyalar ----------------

def yapilandirma_oku(yol=YAPILANDIRMA):
    if not os.path.exists(yol):
        raise SystemExit(f"{os.path.relpath(yol, KOK)} yok. Örnekten kopyalayıp arayüz ve alt "
                         "ağı yazın: copy scripts\\ag_nobetcisi.example.json "
                         "scripts\\ag_nobetcisi.json")
    with open(yol, encoding="utf-8") as f:
        ayar = {**VARSAYILAN, **json.load(f)}
    if not ayar["alt_ag"]:
        raise SystemExit("ag_nobetcisi.json: alt_ag boş (ör. 192.168.43.0/24)")
    ag = ipaddress.IPv4Network(ayar["alt_ag"], strict=False)
    if ag.num_addresses > 4096:
        raise SystemExit(f"alt_ag çok geniş ({ag}); en fazla /20. Yalnızca kendi ağınızı yazın.")
    ayar["alt_ag"] = str(ag)
    return ayar


def bilinen_oku(yol=BILINEN_DOSYA):
    try:
        with open(yol, encoding="utf-8") as f:
            v = json.load(f)
        return v.get("bilinen", {}), v.get("bilinmeyen", {})
    except FileNotFoundError:
        return {}, {}


def bilinen_yaz(bilinen, bilinmeyen, yol=BILINEN_DOSYA):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    gecici = yol + ".yeni"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump({"bilinen": bilinen, "bilinmeyen": bilinmeyen}, f, indent=1, sort_keys=True)
    os.replace(gecici, yol)


# ---------------- Çalışma ----------------

def npcap_kontrol():
    if sys.platform == "win32" and not os.path.exists(NPCAP_DLL):
        raise SystemExit(
            "Npcap kurulu değil. https://npcap.com adresinden indirip kurun: kurulumda "
            "'Restrict Npcap driver's access to Administrators only' İŞARETSİZ kalsın "
            "(yoksa betik yönetici olarak çalıştırılmalı). Kurulumdan sonra yeniden deneyin.")


def arayuz_bilgisi(arayuz, alt_ag):
    """(scapy arayüzü, kendi MAC, kendi IP, ağ geçidi IP)."""
    from scapy.all import conf, get_if_addr, get_if_hwaddr

    try:
        iface = conf.ifaces.dev_from_name(arayuz)
    except Exception:
        adlar = ", ".join(sorted(i.name for i in conf.ifaces.values()))
        raise SystemExit(f"Arayüz bulunamadı: {arayuz!r}. Mevcut: {adlar}") from None
    ip = get_if_addr(iface)
    if ipaddress.IPv4Address(ip) not in ipaddress.IPv4Network(alt_ag):
        raise SystemExit(f"{arayuz} adresi ({ip}) yapılandırılan alt ağda ({alt_ag}) değil: "
                         "başka bir ağa bağlısınız. Dinleme başlatılmadı.")
    gecit = None
    try:
        gecit = conf.route.route("0.0.0.0", dev=iface)[2]
    except Exception:
        pass
    return iface, get_if_hwaddr(iface).lower(), ip, (gecit if gecit != "0.0.0.0" else None)


def isletim_arp_onbellegi(alt_ag):
    """
    İşletim sisteminin komşu (ARP) önbelleği, yalnızca okuma: alt ağdaki IP -> (MAC, durum).
    Windows'ta Get-NetNeighbor (durum: Reachable/Stale/...), değilse `arp -a` (durum None).
    """
    import subprocess
    ag = ipaddress.IPv4Network(alt_ag)
    satirlar = []
    try:
        if sys.platform == "win32":
            cikti = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-NetNeighbor -AddressFamily IPv4 | ForEach-Object "
                 "{ $_.IPAddress + ' ' + $_.LinkLayerAddress + ' ' + $_.State }"],
                capture_output=True, text=True, timeout=15).stdout
            satirlar = [s.split() for s in cikti.splitlines() if len(s.split()) == 3]
        else:
            import re
            cikti = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=5).stdout
            satirlar = [[ip, mac, None] for ip, mac in re.findall(
                r"(\d+\.\d+\.\d+\.\d+)\D+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", cikti)]
    except (OSError, subprocess.SubprocessError):
        return {}
    sonuc = {}
    for ip, mac, durum in satirlar:
        mac = mac.lower().replace("-", ":")
        try:
            ag_ici = ipaddress.IPv4Address(ip) in ag
        except ValueError:
            continue
        if ag_ici and gecerli_mac(mac):
            sonuc[ip] = (mac, durum)
    return sonuc


class Yayinci:
    """MQTT (TLS) bağlantısı, LWT ve olay/envanter yayını."""

    def __init__(self, host, port):
        import paho.mqtt.client as mqtt
        sys.path.insert(0, os.path.join(KOK, "scripts"))
        import ortak

        kullanici, parola = ortak.dugum_hesabi(HESAP)
        self.c = mqtt.Client(client_id=HESAP, protocol=mqtt.MQTTv5,
                             callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        self.c.username_pw_set(kullanici, parola)
        self.tls = port != 1883
        if self.tls:
            self.c.tls_set(ca_certs=ortak.CA)
        self.c.will_set(f"{KONU}/durum", self._durum("offline", 0), qos=1)
        self.c.on_connect = self._baglandi
        self.c.connect(host, port, keepalive=30)
        self.c.loop_start()

    @staticmethod
    def _durum(durum, zaman=None):
        return json.dumps({"dugum": HESAP, "durum": durum,
                           "zaman": int(time.time()) if zaman is None else zaman})

    def _baglandi(self, client, userdata, flags, kod, properties):
        if kod == 0:
            print("[MQTT] Broker'a bağlanıldı" + (" (TLS)." if self.tls else "."))
            client.publish(f"{KONU}/durum", self._durum("online"), qos=1)
        else:
            print(f"[MQTT] Bağlantı reddedildi: {kod}")

    def yayinla(self, alt_konu, veri):
        veri = {"dugum": HESAP, **veri, "zaman": int(time.time())}
        self.c.publish(f"{KONU}/{alt_konu}", json.dumps(veri, separators=(",", ":")), qos=1)

    def kapat(self):
        self.c.publish(f"{KONU}/durum", self._durum("offline"), qos=1).wait_for_publish(3)
        self.c.loop_stop()
        self.c.disconnect()


def olay_yazdir(o):
    ek = f" neden={o['neden']}" if o.get("neden") else ""
    ek += f" sayi={o['sayi']}" if o.get("sayi") else ""
    simdi = time.time()
    saat = time.strftime('%H:%M:%S', time.localtime(simdi)) + f".{int(simdi % 1 * 1000):03d}"
    print(f"[OLAY] {saat} {o['olay']} MAC {mac_maskele(o['mac'])} "
          f"IP {o.get('ip') or '-'}{ek}")


def calistir(ayar, ogren_sn):
    npcap_kontrol()
    from scapy.all import sniff

    iface, kendi_mac, kendi_ip, gecit = arayuz_bilgisi(ayar["arayuz"], ayar["alt_ag"])
    gecit = ayar["ag_gecidi"] or gecit
    bilinen, bilinmeyen = bilinen_oku()
    simdi = time.time()
    d = AgDedektoru(ayar["alt_ag"], gecit, kendi_mac, bilinen, bilinmeyen, ayar,
                    ogrenme_bitis=simdi + ogren_sn if ogren_sn else 0)
    if ogren_sn:
        # İşletim sisteminin komşu önbelleği (pasif: okunur, ağa sorgu gitmez). Zaten bağlı
        # olup öğrenme süresinde ARP yayınlamayan cihazlar (ağ geçidi, kart) sonradan "yeni"
        # sayılmasın. Yalnızca şu an erişilebilir (Reachable) kayıtlar ve ağ geçidi alınır;
        # eski (Stale) kayıtlar alınmaz: o an ağda olmayan bir cihaz bilinen sayılmasın.
        onbellek = isletim_arp_onbellegi(ayar["alt_ag"])
        eklenen = {mac for ip, (mac, durum) in onbellek.items()
                   if (durum == "Reachable" or ip == gecit) and mac != kendi_mac}
        d.bilinen |= eklenen
        print(f"Komşu önbelleğinden {len(eklenen)} erişilebilir cihaz bilinen sayıldı.")
    print(f"Ağ nöbetçisi: {ayar['arayuz']} · alt ağ {ayar['alt_ag']} · bu bilgisayar {kendi_ip} · "
          f"ağ geçidi {gecit or '?'} · bilinen {len(d.bilinen)} cihaz")
    print("Yalnızca dinler, paket göndermez. Yalnızca kendi ağınızda kullanın.")
    if ogren_sn:
        print(f"ÖĞRENME MODU: {ogren_sn} sn boyunca görülen cihazlar bilinen sayılır, olay yok.")

    yayinci = Yayinci(ayar["mqtt_host"], int(ayar["mqtt_port"]))
    kilit = threading.Lock()
    durdur = threading.Event()

    def kaydet():
        bilinen_simdi = {m: bilinen.get(m, {"eklenme": int(time.time())}) for m in d.bilinen}
        bilinen_yaz(bilinen_simdi, {m: t for m, t in d.bilinmeyen.items() if m not in d.bilinen})

    def paket_geldi(pkt):
        ozet = paketi_coz(pkt)
        if ozet is None:
            return
        with kilit:
            olaylar = d.isle(ozet, time.time())
        for o in olaylar:
            olay_yazdir(o)
            yayinci.yayinla("olay", o)
        if any(o["olay"] == "yeni_cihaz" for o in olaylar):
            with kilit:
                kaydet()

    def envanter_dongusu():
        ogrenme_bitti_yazildi = not ogren_sn
        while not durdur.wait(ENVANTER_SN):
            with kilit:
                simdi = time.time()
                liste = d.envanter(simdi)
                ogrenme = d.ogreniyor(simdi)
                if not ogrenme and not ogrenme_bitti_yazildi:
                    kaydet()
                    ogrenme_bitti_yazildi = True
                    print(f"Öğrenme bitti: {len(d.bilinen)} bilinen cihaz kaydedildi.")
            yayinci.yayinla("envanter", {"arayuz": ayar["arayuz"], "alt_ag": ayar["alt_ag"],
                                         "ogrenme": ogrenme, "toplam": len(d.cihazlar),
                                         "cihazlar": liste})

    threading.Thread(target=envanter_dongusu, daemon=True).start()
    try:
        # Yalnızca ARP ve DHCP; promisc=False: arayüz karışık moda alınmaz
        sniff(iface=iface, filter="arp or (udp and (port 67 or port 68))", prn=paket_geldi,
              store=False, promisc=False)
    except KeyboardInterrupt:
        pass
    finally:
        durdur.set()
        with kilit:
            kaydet()
        yayinci.kapat()
        print(f"Durduruldu. Alt ağ dışı yok sayılan paket: {d.yok_sayilan}")


def listele():
    bilinen, bilinmeyen = bilinen_oku()
    print(f"Bilinen ({len(bilinen)}):")
    for m in sorted(bilinen):
        print(f"  {mac_maskele(m)}")
    print(f"Bilinmeyen / uyarılmış ({len(bilinmeyen)}):")
    for m, t in sorted(bilinmeyen.items(), key=lambda x: x[1]):
        print(f"  {mac_maskele(m)}  ilk görülme {time.strftime('%d.%m %H:%M', time.localtime(t))}")


def onayla(mac):
    mac = mac.lower()
    bilinen, bilinmeyen = bilinen_oku()
    bilinen[mac] = {"eklenme": int(time.time())}
    bilinmeyen.pop(mac, None)
    bilinen_yaz(bilinen, bilinmeyen)
    print(f"{mac_maskele(mac)} bilinen cihazlara eklendi.")


def uyarilanlari_sifirla():
    """Uyarılmış (bilinmeyen) listeyi boşaltır, bilinenlere dokunmaz: aynı yabancı cihaz
    yeniden bağlanınca tekrar "yeni cihaz" olayı üretir (sunum/deneme tekrarı)."""
    bilinen, bilinmeyen = bilinen_oku()
    bilinen_yaz(bilinen, {})
    print(f"Uyarılmış {len(bilinmeyen)} cihaz silindi; bilinen {len(bilinen)} cihaz korundu. "
          "Çalışan nöbetçi varsa yeniden başlatın.")


def main():
    ap = argparse.ArgumentParser(description="Pasif ARP/DHCP ağ nöbetçisi (yalnızca kendi ağınız)")
    ap.add_argument("--ogren", type=int, default=0, metavar="SN",
                    help="öğrenme modu: SN saniye boyunca görülen cihazlar bilinen sayılır")
    ap.add_argument("--listele", action="store_true", help="bilinen/bilinmeyen cihazlar (maskeli)")
    ap.add_argument("--onayla", metavar="MAC", help="bir cihazı bilinenlere ekle")
    ap.add_argument("--uyarilanlari-sifirla", action="store_true",
                    help="uyarılmış cihaz listesini boşalt (bilinenler kalır); deneme tekrarı için")
    ap.add_argument("--yapilandirma", default=YAPILANDIRMA)
    arg = ap.parse_args()
    if arg.listele:
        return listele()
    if arg.uyarilanlari_sifirla:
        return uyarilanlari_sifirla()
    if arg.onayla:
        if not gecerli_mac(arg.onayla.lower()):
            ap.error("geçersiz MAC")
        return onayla(arg.onayla)
    calistir(yapilandirma_oku(arg.yapilandirma), arg.ogren)


if __name__ == "__main__":
    main()
