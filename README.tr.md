<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Cebindeki özel yapay zekâ stüdyosu - bir USB bellekte.**<br/>
Sohbet · Ajan · Belgesel ve Shorts · Görsel · Ses · Çeviri · Tarayıcı<br/>
Windows, macOS ve Linux. Tak, çift tıkla. Kurulum yok, hiçbir şey bellekten çıkmaz.

[**⬇ İndir**](https://github.com/MrAlphy/kanga/releases/latest) · [Neler yapar](#neler-yapabilirsin) · [Belgesel](#youtube-için-belgesel-yap) · [SSS](#sss) · [English](README.md)

<img src="docs/demo.gif" alt="Kanga: sohbet, video stüdyosu, galeri, 34 dil" width="900" />

<sub>▶ <a href="docs/promo.mp4">70 saniyelik tanıtım filmini izle (1080p, sesli)</a></sub>


</div>

---

Kanga eksiksiz bir yapay zekâ stüdyosunu USB belleğe sığdırır: yapay zekâ modelleri, onları çalıştıran motorlar, arayüz, bir tarayıcı ve video oluşturucu. Belleği bir Windows bilgisayara, Mac'e ya da Linux bilgisayara tak, başlatıcıya çift tıkla ve çalışmaya başla - kurulum, yönetici izni, hesap ya da abonelik yok.

Bilgisayarın ekran kartını okur ve her modeli o makineye göre ayarlar; aynı bellek oyun bilgisayarında da ofis bilgisayarında da iyi çalışır. Ürettiğin her şey bellekte kalır, istersen şifreli. Her özellik ayrı ayrı istediğin bir bulut yapay zekâsına da (OpenAI, Claude, Gemini ve 20'den fazlası) bağlanabilir.

## Neler yapabilirsin

<table>
<tr>
<td width="33%" valign="top">

### 💬 Sor, yaz, anla
Bilgisayarın kendisinde çalışan, ChatGPT benzeri bir asistan. Bir PDF, sözleşme ya da tablo bırak, ona sor. Yazmak yerine konuş, cevapları dinle, 34 dilde metin yaz ve düzelt.

</td>
<td width="33%" valign="top">

### 🎬 YouTube için video yap
Bir konu yaz. Kanga belgeseli bölüm bölüm yazar, seslendirir, serbest lisanslı fotoğrafları bulur, müzik ve altyazı ekler; MP4'ün **yanında** başlık, açıklama, bölümler, kaynakça, `.srt` ve kapak görselini de verir. Shorts ve Reels de var.

</td>
<td width="33%" valign="top">

### 🤖 İşi ajana bırak
"Yarın İstanbul'da hava nasıl?", "Bu sayfayı özetle", "Ay hakkında bir video yap". Ajan araçlarını kendisi seçer - web araştırması, gerçek tarayıcı, hava durumu, görsel, video, not - ve her adımı gösterir.

</td>
</tr>
</table>

## Ekran görüntüleri

<table>
<tr>
<td><img src="docs/screenshots/chat.png" alt="Sohbet" /><br/><sub><b>Sohbet</b></sub></td>
<td><img src="docs/screenshots/video.png" alt="Video stüdyosu" /><br/><sub><b>Video stüdyosu</b> - belgesel ve kısa video</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/gallery.png" alt="Galeri" /><br/><sub><b>Galeri</b></sub></td>
<td><img src="docs/screenshots/models.png" alt="Modeller" /><br/><sub><b>Modeller</b> - bu bilgisayara göre seçilir ve ayarlanır</sub></td>
</tr>
</table>

## YouTube için belgesel yap

1. **Video → Belgesel**, bir konu yaz ("Kapadokya peribacalarının hikâyesi"), süreyi (3-20 dk) ve dili seç.
2. Kimin yazacağını ve kimin seslendireceğini seç - örneğin senaryo için bu bilgisayarda **Gemma 4 E4B**, ses için **Google Gemini** (AI Studio'dan ücretsiz anahtar) ya da tamamen çevrimdışı yerel bir ses.
3. **Oluştur**'a bas. Kanga:
   - önce bölümleri planlar, sonra her bölümü hikâyenin o ana kadarki akışını bilerek yazar - küçük yerel modeller bile uzun metinlerde tutarlı kalır;
   - seslendirmeyi birkaç uzun parça hâlinde alır (bulutun ücretsiz katmanları dakikada birkaç isteğe izin verir; Kanga sınırı kendisi bekler) ve her altyazıyı konuşmadaki duraklamalara göre zamanlar;
   - her cümleyi görselleştirir: Wikimedia Commons fotoğrafları, haritaları ve sanat eserleri (yalnızca para kazanılan kullanıma izin veren lisanslar, kaynakça otomatik), ücretsiz anahtarla Pexels / Pixabay stok videosu ya da yerel modelin çizdiği görseller;
   - yavaş kamera hareketleri, geçişler, sesin altında kısılan bir müzik (seninki ya da o an üretilen, lisans derdi olmayan bir müzik) ve stilli altyazılar ekler.
4. Elinde **MP4** ve bir **YouTube paketi** olur: başlık, bölüm zaman damgaları ve görsel kaynakçası içeren açıklama, etiketler, altyazı (`.srt`) ve üzerinde başlık yazan 1280×720 kapak görseli. Her videoyu sahne düzenleyicide yeniden açıp bir cümleyi ya da görüntüyü değiştirebilir, tekrar oluşturabilirsin.

<img src="docs/screenshots/documentary.jpg" alt="YouTube paketiyle bitmiş bir belgesel" width="900" />

## Hızlı başlangıç

1. [Sürümler](https://github.com/MrAlphy/kanga/releases/latest) sayfasından bilgisayarına uygun dosyayı indir:

   | Sistem | İndir | Başlat |
   |---|---|---|
   | Windows 10 / 11 (64 bit) | `Kanga-x.y.z-portable-win64.zip` | **Kanga.exe**'ye çift tıkla |
   | Apple Silicon'lı macOS 13+ (M1-M5) | `Kanga-x.y.z-portable-macos-arm64.zip` | **Kanga.command**'a sağ tıkla → **Aç** (yalnızca ilk sefer) |
   | Linux x64 (Ubuntu 22.04+, Fedora, Mint…) | `Kanga-x.y.z-portable-linux-x64.tar.gz` | **Kanga.sh**'ye çift tıkla ya da `./Kanga.sh` çalıştır |

2. **exFAT** biçimli bir USB 3 belleğe (üç sistemde de çalışır; FAT32 4 GB'tan büyük dosya tutamaz) ya da bilgisayarın kendi diskine çıkar.
3. Başlat, dilini seç ve önerilen bir modeli kur - ilk açılış o bilgisayar için en iyilerini önerir.

> Uygulamalar imzalı değil. **Windows** ilk seferde SmartScreen uyarısı gösterebilir: **Ek bilgi → Yine de çalıştır**. **macOS** internetten gelen uygulamayı açmak isteyip istemediğini bir kez sorar: **Kanga.command → sağ tık → Aç → Aç**. **Linux**'ta ajanın tarayıcısı masaüstü kütüphanelerine ihtiyaç duyar (masaüstü kurulumlarında zaten var; minimal sistemlerde: `sudo apt install libnss3 libgbm1 libasound2`), ekran kartı hızlandırması Vulkan kullanır (`libvulkan1`, çoğu sürücüyle gelir).

| | Çalışır | Rahat |
|---|---|---|
| Sistem | Windows 10/11 64 bit · macOS 13+ (Apple Silicon) · Linux x64 | Windows 11, macOS 14+, güncel bir Linux |
| Bellek (RAM) | 8 GB | 16 GB+ |
| Ekran kartı | yok (yalnızca işlemci, daha yavaş) | 6-8 GB+ herhangi bir kart (NVIDIA, AMD, Intel - Vulkan) |
| Bellek (USB) | USB 3, 16 GB | hızlı USB 3.2 / SSD bellek, 64 GB+ |

RTX 4060 dizüstünde (8 GB) ölçülen: Gemma 4 E4B saniyede yaklaşık 50, Qwen3.5 9B yaklaşık 40 token.

## SSS

**İnternet gerekir mi?** Hayır. Sohbet, yazı, ses, görsel ve çevrimdışı videolar bağlantısız çalışır. İnternet yalnızca istediğin şeyler için kullanılır: model indirme, web araştırması, stok görüntü ve açtığın bulut yapay zekâları.

**Ücretsiz mi?** Evet, MIT lisanslı. Yerel modellerin maliyeti yok; bulut sağlayıcıları kullanırsan seni doğrudan onlar ücretlendirir.

**Verilerim nerede?** Bellekteki `data` klasöründe, başka hiçbir yerde. Şifrelemek için kasayı aç.

**Videoları ticari kullanabilir miyim?** Senaryon, seslendirmen ve yapay zekâ görsellerin senindir. Wikimedia Commons görselleri ticari kullanıma izin veren lisanslarla süzülür; Kanga'nın açıklamaya koyduğu kaynakçayı silme. Pexels / Pixabay görüntüleri kendi lisanslarıyla ücretsiz kullanılabilir.

**Hangi modeli kurmalıyım?** Modeller sayfasında *Sana en uygun* yazanı. Gemma 4 E4B çok yönlü harika bir seçim (resim de anlar); ekran kartın 8 GB ise Qwen3.5 9B akıl yürütmede daha güçlü.

## Gizlilik ve güvenlik

Kanga hiçbir yere veri göndermez. API yalnızca `127.0.0.1`'i dinler, yabancı `Host` başlıklarını ve siteler arası yazmaları reddeder, indirmeler SHA-256 ile doğrulanır, API anahtarları sunucudan çıkmaz, sohbetteki uzak görseller kendiliğinden yüklenmez, ajan şifre alanlarına yazmaz. Ayrıntılar: [SECURITY.md](SECURITY.md).

## Teşekkür

Kanga MIT lisanslıdır; [llama.cpp](https://github.com/ggml-org/llama.cpp), [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [FFmpeg](https://ffmpeg.org), [Playwright](https://playwright.dev) / Chromium, [Piper](https://github.com/rhasspy/piper), [Whisper](https://github.com/openai/whisper), [Wikimedia Commons](https://commons.wikimedia.org) ve Hugging Face'teki model yazarları üzerine kuruludur. Video stüdyosunun özellik seti [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)'dan (MIT) esinlenmiş ve çevrimdışı çalışacak şekilde sıfırdan yazılmıştır. Bkz. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
