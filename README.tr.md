# Verbhelm

<img src="verbhelm/verbhelm.png" width="96" height="96" alt="Verbhelm">

[English](README.md) · [Teknik kılavuz](FACTORY.md) · [Örnek tasarım](examples/factory.json) · [Apache 2.0](LICENSE)

**İşi kodlama aracında tarif et. Verbhelm, tekrar kullanabileceğin bir ajanı projenin içine kursun.** Ajanın talimatlarını, becerilerini, araç izinlerini, bellek kurallarını ve kabul kontrollerini aynı pakette toplar. Çalışma akışını Mermaid diyagramıyla gösterir. Ayrı bir arayüz, veritabanı veya model anahtarı gerekmez.

## Kurulum

Python 3.11 veya üstünü kullan. Komutun kodlama aracının çalıştığı ortamda erişilebilir olduğundan emin ol. Güvendiğin projenin ana dizininde çalıştır.

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v1.1.0/verbhelm-1.1.0-py3-none-any.whl
verbhelm --lang tr connect --host codex
```

`codex` yerine Claude Code için `claude`, GitHub Copilot CLI için `copilot`, VS Code içindeki Copilot için `vscode`, Antigravity için `antigravity`, diğer araçlar için `generic` kullan. Kurulumu önceden incelemek için `--preview` ekle. Açık MCP ve beceri dizinlerinde arama yapmak istiyorsan ilk kuruluma `--registry` ekle. Varsayılan dil İngilizce. Kullanıcı talebi ve üretilen içerik başka dillerde olabilir.

Projeyi yeniden açıp güven izinlerini incele. Sohbette `verbhelm` becerisini seç veya aşağıdaki gibi bir istek yaz.

> Verbhelm ile sürüm değişikliklerini inceleyen bir ajan oluştur. Geçiş risklerini tespit et. Her maddeye dosya ve satır numarası ekle. Yalnızca bu çalışmada not tut. Taslağı yayımlama. Akışı çiz.

```mermaid
flowchart TD
    A["İstenen sürümü bul"] --> B["Değişiklikleri kaynaklarıyla çıkar"]
    A --> C["Geçiş risklerini incele"]
    B --> D["Kontrol edilmiş taslağı sun"]
    C --> D
```

Antigravity proje becerisini komut satırı üzerinden kullanabilir. MCP için `.verbhelm/antigravity/mcp_config.json` içindeki sunucu kaydını istemciye aktar. Diğer istemciler için `.verbhelm/generic/mcp.json` örneğini kullan. Verbhelm genel ayarları değiştirmez.

## 1.0 sürümünde tek komutla ajan üretimi

Aşağıdaki örneği boş bir proje dizininde çalıştır. CSV okuma, kanıt toplama ve kontroller için model veya ağ bağlantısı gerekmez.

```sh
mkdir -p inputs
printf 'item,cost,stock\nA,11,2\nB,,5\nC,14,\n' > inputs/verbhelm-example.csv
echo '{"agent":"inventory-quality","goal":"Sütunlara göre eksik değerleri say","source":"inputs/verbhelm-example.csv","available":[]}' | verbhelm factory build
echo '{"agent":"inventory-quality","engine":"profile"}' | verbhelm factory execute
```

Çıktıda maliyet ve stok sütunlarında birer eksik değer görünür. Yalnızca asistanın beyanına dayanan işler `needs_review` sonucunu verir. Yeni sürüm altı çalışma düzeni, beş bellek altyapısı, anlamsal arama, model değerlendirmesi, hata düzeltme, performans ölçümü ve sürüm geri alma sunar. [İşletim kılavuzu](RUNBOOK.md) · [Veri kalitesi ajanı](https://github.com/eturkok/verbhelm/releases/download/v1.1.0/verbhelm-inventory-quality-1.1.0.zip)

## Yanıt doğrulama

Verbhelm, CSV raporundaki her sütunun eksik değer sayısını kaynakla karşılaştırır. Sıfır olan sütunlar da zorunludur. Modelin yüksek puanı yanlış bir sayıyı geçerli kılamaz.

Maddeli özetlerde model cümle seçer. Verbhelm özgün cümleleri kaynak sırasıyla döndürür. Değiştirilmiş sayıları, tekrarlanan maddeleri ve girdinin tümünün kopyalanmasını reddeder. Yanıtın istenen konuyu yeterince kapsadığını ayrıca değerlendirmek gerekir. Herhangi bir dilde aynı kontrolleri etkinleştirmek için [açık çıktı kurallarını](RUNBOOK.md#source-grounded-outputs) kullanabilirsin.

## Ajanın çalışma biçimi

- Bağlı kodlama aracı isteği yorumlar, kaynakları araştırır ve o anda çağırabildiği araçları bildirir. Verbhelm yerel becerileri ve MCP yapılandırmasındaki sunucu adlarını tarar. Dış arama açıkken anahtar kelimeyi yalnızca MCP dizinine gönderir. Beceri adlarını açık GitHub dizinlerinden alıp yerelde eşleştirir.
- Tasarım, her adım için beklenen kanıtı ve kontrol başarısız olursa ne yapılacağını içerir. Eksik araç, tanımsız bağımlılık veya döngü varsa kurulum durur.
- Üretilen beceri klasörüne `SKILL.md`, yöntemler, araştırma kayıtları, araç izinleri, bellek politikası, kontroller ve `FLOW.md` yazılır. Taşınabilir ZIP paketi `.verbhelm/packages` altında oluşur.
- Çalışma kesilirse `factory_status` ile devam edilir. Yazma ve dış işlem adımları onay bekler. Araç çağrılarını kodlama aracı yürütür. Verbhelm, kendisine sunulan kanıtı ve adım sırasını kontrol eder. Kuralın kapsamadığı iddiaları ve ortam izinlerini kodlama aracında ayrıca denetle.

## Model olmadan deneme

Kaynak kodun ana klasöründe aşağıdaki komut, örnek sürüm kaydını okur, dört adımı çalıştırır ve doğrulanan ajanı paketler.

```sh
python3 examples/factory_client.py --export release-brief.zip
```

[Hazır örnek ajan](https://github.com/eturkok/verbhelm/releases/download/v1.1.0/verbhelm-release-brief-1.1.0.zip) · [Sürüm dosyaları](https://github.com/eturkok/verbhelm/releases/latest) · [Teknik ayrıntılar](FACTORY.md)
