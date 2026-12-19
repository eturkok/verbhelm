# Verbhelm · Yerel başlangıç

[English](README.md) · Python 3.9 ve üzeri · Harici bağımlılık yok

Verbhelm, belirli kalıplarla yazılmış bir iş tarifini alır ve önce kayıtlı katalog paketlerini kontrol eder. Kurallar eşleşirse mevcut sürümü kullanır. Farklı bir süre veya sonuç sınırı istenirse inceleme için taslak çıkarır.

Varsayılan dil İngilizcedir. Türkçe için komuttan önce `--lang tr` seçeneğini kullan. JSON alan adları, durum kodları ve izinler iki dilde de aynıdır.

## İlk deneme

Proje klasöründe tek komut yeterli.

```sh
python3 -m verbhelm --lang tr demo
```

“Kanal bazında satış” göstergesinde 24 saatlik sınırı 12 saate indirince 18 saatlik `channel_sales` elenir. Üç saatlik `sales_summary` kalır. Kaynağı olmayan kayıt iki sürümde de elenir. Demo aynı zamanda dört kuralı sırayla bozar ve her hatayı yakalayan testleri gösterir.

## Kendi tarifini dene

```sh
python3 -m verbhelm --lang tr --demo resolve --goal 'Bir KPI için en fazla 3 tablo öner. Yalnızca katalog metadatasını kullan. Kaynak göster. Son 24 saatte doğrulanmış kayıt yoksa tahmin yapma.'
python3 -m verbhelm --lang tr --demo resolve --goal 'Son 12 saatte doğrulanmış en fazla 3 tabloyu katalogdan kaynaklarıyla öner.'
python3 -m verbhelm --lang tr --demo run examples/run.tr.json
python3 -m verbhelm --lang tr diff
```

İlk tarif `catalog@1`, ikincisi `catalog@2` ile eşleşir. [JSON isteğinde](examples/resolve.tr.json) süreyi 8 saate indirirsen `draft` alırsın. Süreyi kaldırırsan `needs_input` ile tek soru ve iki yorumun etkilediği örnek kaydı görürsün. SQL istekleri araca ulaşmadan engellenir. Kaynaklı aday kalmadığında sonuç `NO_EVIDENCE` olur.

## Taşınabilir paketi çalıştır

```sh
python3 -m verbhelm --lang tr build examples/resolve.tr.json -o catalog.zip
python3 -m zipfile -e catalog.zip paket
cd paket
python3 runner.py --lang tr
python3 -m unittest discover -s tests -v
```

Pakette çalışma kodu, girdi ve çıktı şemaları, erişim kuralları, örnek veriler, testler, dosya özetleri ve davranış farkı bulunur. Var olan bir arşivin üzerine yazılmaz. Kendi sentetik örneğini [katalog biçiminde](verbhelm/fixtures/catalog.json) oluşturup ayrı bir dosya olarak `python3 runner.py --lang tr --catalog ornek.json --kpi 'sipariş adedi'` ile deneyebilirsin.

## Ajanla dene

Proje kökünde `python3 examples/mcp_client.py --lang tr` çalıştır. İstemci stdio sunucusunu başlatır, araçları keşfeder ve uygun sürümü iki çağrıda bulup çalıştırır. Aynı istek anahtarıyla tekrar denediğinde kayıtlı iş döner. Örnek sonuçlar projedeki yerel SQLite dosyasında kalır.

```sh
python3 -m unittest discover -v
python3 -m evaluation.check
```

Bu sürüm, sıralanmış sentetik kayıtları bilinen Türkçe ve İngilizce kalıplarla süzer. Serbest metin modeli, gerçek katalog bağlantısı, kurumsal kimlik, görsel editör ve canlı yazma kapsam dışındadır. Operasyon görevleri henüz çalıştırılmaz. Bağımsız saklı testler sağlanıncaya kadar pilot başarısı ölçülmüş sayılmaz.
