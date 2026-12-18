"""
Backend paketi.

Konsol çıktısı kodlama hatasıyla çökmesin: çıktı dosyaya ya da boruya yönlendirildiğinde
Windows'ta Python yerel kod sayfasını (ör. cp1254) kullanır ve "≤" gibi karakterleri yazamaz.
Bu durumda print() UnicodeEncodeError atar; MQTT işleyicisinde bu, ret olayının
kaydedilmesini yarıda keserdi (18.12.2026, T24). Yazılamayan karakter artık \\u2264 gibi
kaçışla yazılır; kodlama değişmez.
"""
import sys

for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass  # yeniden yapılandırılamayan akış (ör. değiştirilmiş sys.stdout)
