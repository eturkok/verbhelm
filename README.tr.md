# Verbhelm

<img src="verbhelm/verbhelm.png" width="96" height="96" alt="Verbhelm">

[English](README.md) · [Teknik kılavuz](FACTORY.md) · [Örnek tasarım](examples/factory.json) · [Apache 2.0](LICENSE)

**İşi kodlama aracında tarif et. Verbhelm, tekrar kullanabileceğin bir ajanı projenin içine kursun.** Ajanın talimatlarını, becerilerini, araç izinlerini, bellek kurallarını ve kabul kontrollerini aynı pakette toplar. Çalışma akışını Mermaid diyagramıyla gösterir. Ayrı bir arayüz, veritabanı veya model anahtarı gerekmez.

## Kurulum

Python 3.11 veya üstünü kullan. Komutun kodlama aracının çalıştığı ortamda erişilebilir olduğundan emin ol. Güvendiğin projenin ana dizininde çalıştır.

```sh
python3 -m pip install https://github.com/eturkok/verbhelm/releases/download/v0.4.0/verbhelm-0.4.0-py3-none-any.whl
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

## Ajanın çalışma biçimi

- Bağlı kodlama aracı isteği yorumlar, kaynakları araştırır ve o anda çağırabildiği araçları bildirir. Verbhelm yerel becerileri ve MCP yapılandırmasındaki sunucu adlarını tarar. Dış arama açıkken anahtar kelimeyi yalnızca MCP dizinine gönderir. Beceri adlarını açık GitHub dizinlerinden alıp yerelde eşleştirir.
- Tasarım, her adım için beklenen kanıtı ve kontrol başarısız olursa ne yapılacağını içerir. Eksik araç, tanımsız bağımlılık veya döngü varsa kurulum durur.
- Üretilen beceri klasörüne `SKILL.md`, yöntemler, araştırma kayıtları, araç izinleri, bellek politikası, kontroller ve `FLOW.md` yazılır. Taşınabilir ZIP paketi `.verbhelm/packages` altında oluşur.
- Çalışma kesilirse `factory_status` ile devam edilir. Yazma ve dış işlem adımları onay bekler. Araç çağrılarını kodlama aracı yürütür. Verbhelm, kendisine sunulan kanıtı ve adım sırasını kontrol eder. Anlamsal doğruluk ve ortam izinleri kodlama aracının sorumluluğundadır.

## Model olmadan deneme

Kaynak kodun ana klasöründe aşağıdaki komut, örnek sürüm kaydını okur, dört adımı çalıştırır ve doğrulanan ajanı paketler.

```sh
python3 examples/factory_client.py --export release-brief.zip
```

[Hazır örnek ajan](https://github.com/eturkok/verbhelm/releases/download/v0.4.0/verbhelm-release-brief-0.4.0.zip) · [Sürüm dosyaları](https://github.com/eturkok/verbhelm/releases/latest) · [Teknik ayrıntılar](FACTORY.md)
