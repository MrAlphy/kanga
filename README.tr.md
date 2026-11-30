<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Cebindeki özel yapay zekâ stüdyosu.**<br/>
Sohbet · Ajan · Video · Görsel · Ses · Çeviri · Tarayıcı — bir USB bellekten, her Windows bilgisayarda, hiçbir şey kurmadan.

[**İndir**](https://github.com/kanga-ai/kanga/releases/latest) · [Özellikler](#neler-var) · [English](README.md)

<img src="docs/screenshots/chat.png" alt="Kanga" width="900" />

</div>

---

Kanga'yı bir USB belleğe çıkar, Windows 10/11 bir bilgisayara tak ve **Kanga.exe**'ye çift tıkla. Kurulum yok, yönetici izni yok, Python ya da sürücü eklemek yok — yapay zekâ motorları, arayüz, bir tarayıcı ve ffmpeg belleğin içinde. Kanga bilgisayarın ekran kartını okur, her modeli o donanımda **en yüksek zekâ ile en uzun bağlam** için ayarlar ve ürettiğin her şeyi bellekte tutar — istersen şifreli.

Her şey varsayılan olarak bu bilgisayarda çalışır. Her motor tek tek istediğin bir bulut API'sine de çevrilebilir.

## Neler var

| | |
|---|---|
| 💬 **Sohbet** | Hugging Face'teki her GGUF modeli. Akışlı cevaplar, kod, belgeye soru sorma (PDF, DOCX, PPTX, XLSX…), görüntü anlayan modeller, kişilikler, sesle yazma, sesli okuma, eller serbest sesli mod, sohbet içinde `/resim`. Uzun sohbetler otomatik özetlenir, uzun belgelerde kesmek yerine en ilgili bölümler bulunur (BM25). |
| 🤖 **Ajan** | Küçük modellerle bile iyi çalışacak şekilde tasarlandı: tek adımda araştırma (ara + en iyi sayfaları oku + ilgili bölümleri ayıkla), pencere açmadan sayfa okuma, tıklama ve yazma için gerçek tarayıcı. Araçlarını kendisi seçen yerel ajan: web araması, gerçek bir tarayıcı (aç, oku, tıkla, yaz), hava durumu, görsel, **video**, seslendirme, not, galerin, bilgisayarın donanımı, hesap makinesi. Her adım canlı görünür. Eksik bilgi varsa kısa bir formla sorar; "sen karar ver" her zaman tek tık. Asla şifre ya da ödeme bilgisi yazmaz; satın alma, üyelik, paylaşım ve gönderim yapmaz. |
| 🎬 **Video stüdyosu** | Konu → senaryo → seslendirme → görüntü → müzik → stilli altyazı → MP4. MoneyPrinterTurbo'daki tüm akış ve seçenekler (senaryo ve anahtar kelime üretme, Pexels / Pixabay / kendi medyan, klip sırası, geçişler, klip süresi, birden çok varyasyon, ses, ses düzeyi, hız, arka plan müziği, yazı tipi, renk, kontur, konum) — **artı** yapay zekâ görselleri ve kamera hareketiyle tamamen çevrimdışı mod, sesin kendisinden zamanlanan altyazılar ve sahne düzenleyici: galeriden bir videoyu aç, bir cümleyi değiştir, bir sahneyi değiştir, yeniden oluştur. |
| 🎨 **Görsel** | Ekran kartında stable-diffusion.cpp: Z-Image Turbo, FLUX.2 Klein, SDXL Turbo ve 100+ tarif. Kendi dilinde istem, istem iyileştirme, stiller, oranlar, img2img, canlı önizleme. |
| 🗣️ **Ses** | Çevrimdışı sinirsel sesler (Piper, Kokoro) ve 99 dilde Whisper Turbo konuşma tanıma. |
| 🌍 **Çeviri köprüsü** | Küçük yerel modeller en iyi İngilizce düşünür. Tek anahtarla mesajın modele çevrilir, cevap senin dilinde akar — kod, bağlantı ve biçim bozulmaz. Görsel ve video istemlerinde de çalışır. |
| 🌐 **Tarayıcı** | Seninle ajanın birlikte kullandığı, bellekte duran gerçek bir Chromium. Yer imleri ve oturumlar bellekte kalır; ajanın ekranını canlı izlersin. |
| 🧠 **Model merkezi** | İlk açılışta bu bilgisayara göre sıralanan 61 seçkin model (Qwen, Gemma, gpt-oss, Llama, Mistral, Phi, DeepSeek, GLM, Granite…) ya da tüm Hugging Face'te arama ve tek tıkla kurulum - çok parçalı modeller dahil. Kanga her dosyanın mimarisini *indirmeden önce* okur. |
| ☁️ **Her motor için yerel ya da bulut** | Her yetenekte önce yerel motor, hemen altında bulut seçeneği: sohbet, görsel, ses, konuşma tanıma ve video stüdyosunun senaryo, ses ve görüntü kısmı ayrı ayrı. 24 hazır sağlayıcı (OpenAI, Claude, Gemini, yüzlerce modelle OpenRouter, Groq, Mistral, DeepSeek, xAI, Hugging Face, Together, Perplexity, Qwen, Kimi, GLM, Cohere, ElevenLabs, Deepgram… ya da OpenAI uyumlu her adres; sesler OpenAI, Gemini, ElevenLabs, Deepgram, Groq…), model listeleri canlı çekilir. Anahtarlar arayüze geri gönderilmez ve kasa ile şifrelenir. |
| 🔐 **Şifreli kasa** | AES-256-GCM, scrypt ile türetilen anahtar. Sohbetler, galeri, belgeler ve API anahtarları. Otomatik kilit, arka kapı yok. |
| 🌐 **34 dil** | Arayüz 34 dilde, sağdan sola yazılan diller dahil. İlk açılışta İngilizce; Ayarlar'dan değiştirilir. |

## En yüksek zekâ × en uzun bağlam

- GGUF başlığından katman, KV başlıkları, kayan pencere düzeni, hibrit (SSM) yapı ve MoE uzman sayısı okunur;
- VRAM ağırlık + KV önbelleği + hesap tamponları + logit tamponu için hesaplanır, sığan en uzun bağlam ikili aramayla bulunur;
- **Akıllı**: modelin eğitildiği tam bağlam, kayıpsız ya da kayıpsıza yakın KV önbelleğiyle (F16 → Q8);
- **En uzun bağlam**: en çok token veren önbellek tipi, istersen **YaRN ile eğitim uzunluğunun ötesine** (4 kata kadar);
- kayan pencereli katmanlar sadece pencerelerini tutar — Gemma 4 E4B 8 GB ekran kartında **110K+** alır (YaRN ile ≈200K);
- VRAM'den büyük MoE modellerde uzmanlar sistem belleğine gider; 20B+ modeller 8 GB kartta çalışır;
- istem önbelleği yeniden kullanımı, otomatik sohbet özetleri ve belgelerde ilgili bölüm seçimi uzun oturumları hızlı tutar.

## Hızlı başlangıç

1. [Sürümler](https://github.com/kanga-ai/kanga/releases/latest) sayfasından `Kanga-x.y.z-portable-win64.zip` dosyasını indir.
2. **exFAT ya da NTFS** biçimli bir USB 3 belleğe çıkar (FAT32 4 GB'tan büyük dosya tutamaz).
3. `Kanga.exe`'yi çalıştır, dilini seç, sonra **Modeller**'den Hugging Face'teki istediğin modelleri kur.

> Kanga bilerek modelsiz gelir — belleğine tam olarak ne gireceğini sen seçersin.

## Gizlilik ve güvenlik

Kanga hiçbir yere veri göndermez. API yalnızca `127.0.0.1`'i dinler, yabancı `Host` başlıklarını ve siteler arası yazmaları reddeder, indirmeler SHA-256 ile doğrulanır, API anahtarları sunucudan çıkmaz, sohbetteki uzak görseller kendiliğinden yüklenmez, ajan şifre alanlarına yazmaz. Ayrıntılar: [SECURITY.md](SECURITY.md).

## Teşekkür

Kanga MIT lisanslıdır; [llama.cpp](https://github.com/ggml-org/llama.cpp), [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [FFmpeg](https://ffmpeg.org), [Playwright](https://playwright.dev) / Chromium, [Piper](https://github.com/rhasspy/piper), [Whisper](https://github.com/openai/whisper) ve Hugging Face'teki model yazarları üzerine kuruludur. Video stüdyosunun özellik seti [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)'dan (MIT) esinlenmiş ve çevrimdışı çalışacak şekilde sıfırdan yazılmıştır. Bkz. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
