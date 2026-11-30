<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Cebindeki gizli yapay zekâ stüdyosu.**
Sohbet · Yazı · Resim · Ses · Çeviri — bir USB bellekten, her Windows bilgisayarda, hiçbir şey kurmadan.

[**İndir**](https://github.com/kanga-ai/kanga/releases/latest) · [English](README.md)

<img src="docs/screenshots/chat.png" alt="Kanga sohbet" width="900" />

</div>

---

Kanga'yı bir USB belleğe çıkar, herhangi bir Windows 10/11 bilgisayara tak ve **Kanga.exe**'ye çift tıkla. Kanga o bilgisayarın ekran kartını inceler, sığan en zeki modeli seçer ve donanımın izin verdiği en uzun bağlama göre ayarlar. Ürettiğin her şey sürücüde kalır; istersen şifrelenir.

## İçinde neler var

| | |
|---|---|
| 💬 **Sohbet** | Hugging Face'teki herhangi bir GGUF modeli, akışlı cevaplar, kod vurgulama, belgeye soru sorma (PDF, DOCX, PPTX, XLSX, kod…), görüntü anlayan modellerle resim yorumlama, kişilikler, sesle yazma ve sesli okuma, eller serbest sesli mod, sohbetin içinde `/resim` ile çizim. |
| 🌍 **Çeviri köprüsü** | Küçük yerel modeller en iyi İngilizce düşünür. Tek bir anahtarla mesajın model için çevrilir, cevap senin dilinde akarak gelir. Kod blokları, bağlantılar ve biçim bozulmaz. Resim istemlerinde de çalışır. |
| ✍️ **Yazı** | Yapay zekâ yardımcı yazarlı editör: iyileştir, kısalt, genişlet, resmi/samimi yap, sadeleştir, maddele, devam ettir, başlık öner, e-postaya veya sosyal medya gönderisine çevir, tercüme et ya da özel talimat ver. Seçili kısma veya tüm metne uygulanır. |
| 🎨 **Resim** | Ekran kartında stable-diffusion.cpp: Z-Image Turbo, FLUX.2 Klein, SDXL Turbo ve 100'den fazla tarif. Kendi dilinde istem, tek tıkla istem zenginleştirme, stiller, oranlar, tohum, resimden resme, canlı önizleme. |
| 🗣️ **Ses** | Çevrimdışı Türkçe ve İngilizce nöral sesler, Kokoro'nun 100'den fazla sesi ve 99 dilde Whisper Turbo konuşma tanıma: sesle yaz, dosyaları yazıya dök, kayıtları çevir. |
| 🖼️ **Galeri** | Her resim, kayıt, döküm ve belge sürücüde, aranabilir tek bir yerde. Favoriler ve zip olarak dışa aktarma. |
| 🔐 **Şifreli kasa** | AES-256-GCM ve scrypt ile türetilen anahtar. Belleği kaybetsen bile sırların güvende. Otomatik kilit, parola değiştirme; arka kapı yok. |
| 🤖 **Ajan + tarayıcı** | Araçlarını kendisi seçen yerel bir yapay zekâ ajanı — web araması, bellekte duran gerçek bir Chromium (aç, oku, tıkla, yaz), görsel üretme, not, hesap makinesi — her adımı canlı gösterir. Tarayıcıyı sen ve yapay zekâ birlikte kullanırsınız; oturumların ve yer imlerin bellekte kalır. Asla şifre ya da ödeme bilgisi yazmaz; satın alma, üyelik, paylaşım ve gönderim yapmaz. |
| 🧠 **Model merkezi** | Tüm Hugging Face'te arama. Kanga her dosyanın gerçek mimarisini *indirmeden önce* okur ve *bu bilgisayarda* nasıl çalışacağını, tam bağlam uzunluğuyla gösterir. LM Studio ve Ollama modellerini içe aktarabilir ya da doğrudan kullanabilirsin. |
| 💾 **Sürücü araçları** | Hız testi, alan dağılımı, FAT32 uyarısı, güvenle çıkarma ve **"Yeni bir Kanga sürücüsü hazırla"**: stüdyoyu bir arkadaşının USB'sine kopyala. |

## Optimizer: en yüksek zekâ × en uzun bağlam

- Katmanları, KV başlarını, sözlük boyutunu, kayan pencere düzenini, karma (SSM) mimarileri ve MoE uzman sayısını GGUF başlığından okur.
- Ağırlıklar, KV önbelleği, hesaplama tamponları ve çıktı tamponu için VRAM bütçesi hesaplar.
- Mümkünse her katmanı GPU'da tutar. Uzun bağlama ulaşmak için KV önbelleğini F16 → Q8 → Q4 sırasıyla, yalnızca gerektiği kadar sıkıştırır.
- VRAM'den büyük MoE modellerinde uzmanları sistem RAM'ine koyar; böylece 20B+ modeller 8 GB kartta çalışır.
- Ölçülen hızı her bilgisayar için ayrı hatırlar; aynı bellek taktığın her bilgisayara uyum sağlar.

## Hızlı başlangıç

1. [Sürümler](https://github.com/kanga-ai/kanga/releases/latest) sayfasından `Kanga-x.y.z-portable-win64.zip` dosyasını indir.
2. **exFAT veya NTFS** biçimli bir USB 3 belleğe çıkar.
3. `Kanga.exe`'yi çalıştır. Gerisini kurulum sihirbazı yapar.

MIT lisanslıdır. Teşekkürler: llama.cpp, stable-diffusion.cpp, sherpa-onnx, Piper, Whisper ve Hugging Face'teki model yazarları.
