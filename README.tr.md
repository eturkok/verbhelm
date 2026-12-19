<p align="center">
  <img src="verbhelm/verbhelm.png" width="128" height="128" alt="Verbhelm">
</p>
<h1 align="center">Verbhelm</h1>
<p align="center"><strong>İşi tarif et. Hangi kararların değiştiğini gör. Aynı kuralı farklı dillerde çalıştır.</strong></p>
<p align="center"><a href="README.md">English</a> · <a href="OPERATIONS.md">İşletim kılavuzu (EN)</a> · <a href="BRAND.md">Logo</a></p>

[![Verbhelm CI](https://github.com/eturkok/verbhelm/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/eturkok/verbhelm/actions/workflows/test.yml) [![License](https://img.shields.io/badge/license-Apache_2.0-1745be)](LICENSE) [![Release](https://img.shields.io/github/v/release/eturkok/verbhelm?color=08795d)](https://github.com/eturkok/verbhelm/releases/latest) &nbsp; **0.3.0** · JSON · Python · Node.js · Pilot sürüm

Verbhelm, bir ajanın hangi aracı çağırabileceğini, hangi kanıtları toplaması gerektiğini ve ne zaman duracağını tanımlayan taşınabilir bir JSON sözleşmesi üretir. Kurallar onaylı bir sürümle bire bir eşleşirse paket yeniden kullanılır. Yeni bir katalog kuralı, başka bir kullanıcı onaylayana kadar taslak olarak kalır.

## Dilden bağımsız kullanım

HTTP veya MCP üzerinden aşağıdaki JSON ile kural seçebilirsin. Herhangi bir dilde görev cümlesi yazmak zorunlu değildir.

```json
{"intent":"catalog.search","constraints":{"read_only":true,"max_age_h":12,"max_items":3}}
```

[Çalıştırılabilir kod içermeyen paketi indir](https://github.com/eturkok/verbhelm/releases/download/v0.3.0/verbhelm-contracts-0.3.0.zip). 13 yapılandırmanın sözleşmeleri, örnek verileri ve toplam 241 uyumluluk testi bulunur. [Uygulama kılavuzu](PORTABILITY.md)

Stüdyo’da **JSON → Sözleşmeyi indir** ile tek bir kuralı alabilirsin. Çalıştırılabilir ZIP’lerde Python 3.9+ veya Node.js 20+ kullanabilirsin. Node.js ile `node runner.mjs --verify` testleri çalıştırır. Her iki çalıştırıcı da `--input -` seçeneğiyle standart girdiden JSON okur.

Görev açıklaması her dilde yazılabilir. Kural ve izinler yapılandırılmış alanlardan gelir. Yerel metin kalıpları İngilizce ve Türkçedir. Serbest metin yorumlama bağlı modelin dil desteğine göre çalışır. `tr-TR` Türkçe görünümü açar. Çevrilmemiş dillerde İngilizce kullanılır.

## Kurulumsuz dene

**[Stüdyo’yu indir](https://github.com/eturkok/verbhelm/releases/download/v0.3.0/Verbhelm-Studio-0.3.0.html)** · [Python paketi, kaynak ve ZIP dosyaları](https://github.com/eturkok/verbhelm/releases/tag/v0.3.0) · [Konteyner imajı](https://github.com/eturkok/verbhelm/pkgs/container/verbhelm)

Stüdyo’yu kaynaktan oluşturmak için aşağıdaki komutları çalıştır.

```sh
git clone https://github.com/eturkok/verbhelm.git
cd verbhelm
python3 -m verbhelm demo
python3 -m verbhelm studio -o studio.html
```

**studio.html** dosyasını tarayıcıda aç ve **TR** seçeneğine bas. İngilizce varsayılan dildir. Doğrudan Türkçe açılan bir sürüm için `python3 -m verbhelm --lang tr studio -o studio-tr.html` komutunu kullan.

**İşi tarif et** ekranında “Son 12 saatte doğrulanmış en fazla 3 tabloyu katalogdan kaynaklarıyla öner.” cümlesini dene. Süreyi 24 saate çıkardığında `channel_sales` yeniden listeye girer. Satıra tıklayarak gerekçeyi inceleyebilirsin.

| Kanal bazında satış | Son doğrulama | 24 saat | 12 saat |
| --- | ---: | --- | --- |
| `sales_summary` | 3 saat | Dahil | Dahil |
| `channel_sales` | 18 saat | Dahil | Eski |
| `credit_daily` | 30 saat | Eski | Eski |
| `no_source` | 6 saat | Kaynaksız | Kaynaksız |

Çevrimdışı dosya, sentetik verilerle önceden hesaplanmış 12 katalog ayarı ve bir iade paketi içerir. **Kontroller** bölümünde katalog için 19, iade için 13 kabul testi ve her paket için dört kasıtlı hatanın sonuçları bulunur. **Paketi indir** düğmesi Python kodunu, izinleri, şemaları, testleri ve kanıtları içeren ZIP dosyasını verir.

**İadeler** ekranında işlem tarihine uygun, doğrulanmış tek prosedür varsa yanıt taslağı oluşur. Çelişki ve hassas talepler uzman incelemesine yönlendirilir. Eksik bilgiler sorulur. Mesaj gönderimi, para transferi ve SQL çalıştırma kapalıdır.

## PostgreSQL ile Stüdyo

Python 3.12 ve Docker Compose ile yerel pilotu başlat. İlk komut 24 saat geçerli iki gizli erişim belirtecini yalnızca bir kez gösterir. Bu değerleri paylaşma veya kaynak koduna ekleme.

```sh
python3 -m verbhelm.bootstrap
docker compose --env-file .verbhelm/compose.env up -d --build --wait
```

1. [Stüdyo’yu aç](http://127.0.0.1:8000), **TR** seç ve yazar belirteciyle bağlan. 36 saat ve 2 tablo seçerek taslağı kaydet.
2. Oturumu kapat. İnceleyici belirteciyle bağlanarak **Paketler** altında kuralı ve dosya özetini incele. **Doğrula ve etkinleştir** paketi yeniden test eder.
3. Kuralı açıp çalıştır. **Geçmiş** ekranından işlemleri izle. İkinci özel sürümü etkinleştirdikten sonra ilkine dönebilirsin.

`docker compose --env-file .verbhelm/compose.env down` servisleri durdurur ve veritabanı diskini korur. Sonraki başlatmalar için üretilen ayar dosyasını sakla. Her kiracı için bir özel katalog kuralı etkin olabilir. Hazır kurallar kullanılabilir kalır.

## CLI ve MCP

```sh
python3 -m verbhelm --lang tr demo
python3 -m verbhelm --lang tr --demo resolve examples/resolve.tr.json
python3 -m verbhelm --lang tr --demo run examples/run.tr.json
python3 -m verbhelm --lang tr --demo run examples/refund-run.json
python3 examples/mcp_client.py --lang tr
python3 -m verbhelm --lang tr build examples/resolve.tr.json -o katalog.zip
python3 -m zipfile -e katalog.zip katalog
cd katalog
python3 runner.py --lang tr
python3 -m unittest discover -s tests -v
```

`python3 -m verbhelm --lang tr --demo mcp` komutu yerel stdio sunucusunu başlatır. `harness_resolve` kuralı eşler, eksik bilgide beş dakikalık soru açar. `harness_resume` ile yanıtlayabilir veya `harness_cancel` ile kapatabilirsin. `harness_run` onaylı paketi çalıştırır. `harness_status` iş sonucunu veya kuralın test kanıtlarını getirir. Yeni bir gözlem için yeni `request_key` kullan.

## Doğrula

Proje kök dizininde çalıştır.

```sh
python3 -m unittest discover -v
python3 -m evaluation.check
python3 examples/mcp_client.py
```

Geliştirme kümesinde 10 katalog ve 10 iade görevi bulunur. Haricî gizli küme yalnızca veri ayrımı için kontrol edilir. Üretim başarısı ölçülmedi. Varsayılan katalog ve iade prosedürleri sentetiktir. Sunucuda gerçek katalog için salt okunur bir veri dosyası tanımlanabilir. İsteğe bağlı model yalnızca incelemeye sunulacak kural önerir.

## Lisans

Verbhelm [Apache 2.0](LICENSE) lisansıyla dağıtılır. [Bildirimler](NOTICE) · [Sürüm notları](CHANGELOG.md)
