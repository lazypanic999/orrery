# Orrery

Claude, Codex ve Gemini ile geliştirdiğin projeleri canlı bir güneş sistemi olarak gösterir.

[![Orrery demo](docs/screenshot.jpg)](docs/demo.mp4)

▶ [Demo videosunu izle (66 sn)](docs/demo.mp4) · [English](README.md)

## Çalıştırma
`start.bat` dosyasına çift tıkla. Tarayıcıda http://localhost:4747 açılır. Siyah pencere açık kaldığı sürece harita canlıdır.
Sunucu dosyası (`server.py`) değişirse pencereyi kapatıp yeniden aç. Sadece sayfa değiştiyse yenilemek yeter.

## Ne görüyorsun
- **Güneş (Sen) ve gezegenler:** her proje bir gezegen. Son çalıştığın içte, eskiler dışta.
- **Akış:** sadece şu an ajanın çalıştığı projelere güneşten parçacık ve ışık akar. Turuncu Claude, mavi Codex, mor Gemini.
- **Token diski:** gezegenin etrafında dönen parçacıklar o projede harcanan tokenler.
- **Uydular:** oturumlar. **Gemi:** şu an çalışan ajan.
- **Alt şerit:** son 24 saatin hareketi, bugünkü token ve son olaylar.
- **Bildirim:** ajan başlayınca ya da bitirince üstte bildirim çıkar. "Masaüstü bildirimi" ile Windows bildirimi de alırsın.
- **Gezegen paneli:** git durumu (dal, commitlenmemiş değişiklik, gönderilmemiş commit), oturumlar (tıklayınca kimliği kopyalanır), en çok düzenlenen klasörler, zaman çizelgesi, "Klasörü aç" ve "VS Code'da aç".

## Dil
Arayüz Türkçe, İngilizce, Almanca, İspanyolca ve Fransızca. Sol paneldeki seçiciden değiştirilir, seçim tarayıcıda hatırlanır. İlk açılışta tarayıcının dili kullanılır.

## Kısayollar
`/` arama · `1`-`9` listedeki projeyi aç · `Esc` kapat · gezegeni sürükleyip istediğin yere koy.

## Veri nereden geliyor
- **Codex:** `%USERPROFILE%\.codex\sessions` altındaki oturum logları. Birkaç saniyede bir, sadece yeni satırlar okunur.
- **Claude Code:** `%USERPROFILE%\.claude\projects` varsa oradaki loglar.
- **claude.ai'daki çalışma:** claude.ai sohbetleri bilgisayarda kayıt bırakmadığı için iki yol var:
  - **Tarayıcı betiği (otomatik):** [Tampermonkey](https://www.tampermonkey.net/) kur, sonra http://localhost:4747/orrery.user.js adresini aç (ya da sol paneldeki "claude.ai için tarayıcı betiği" bağlantısına tıkla). Claude bir claude.ai sohbetinde yanıt yazarken betik bunu Orrery'ye bildirir. Sadece sohbet başlığını, adresini ve Claude'un yazıp yazmadığını, sadece kendi bilgisayarına gönderir. Sohbetler sol panelde "claude.ai'da açık" altında görünür; bir kez projeye bağladığında o gezegen her seferinde yanar. Başlığı `claude_chats.json`'daki bir sohbetle aynı olanlar kendiliğinden bağlanır.
  - **Elle:** Proje panelinde "Claude ile çalışıyorum" düğmesine bas. Gezegen sen tekrar basana kadar (en fazla 3 saat) Claude ile canlı görünür.
- **Derin uzay:** James Webb Uzay Teleskobu'nun gerçek görüntüleri (Carina Bulutsusu'nun Kozmik Uçurumları, Güney Halka Bulutsusu, Stephan Beşlisi, SMACS 0723 derin alanı) sistemin arkasında derinlik etkisiyle duruyor; üzerine gelince adı çıkıyor. Kara delik arkasındaki her şeyi kütleçekim merceğiyle büküyor, haritadan gizlediğin projeler onun etrafında dönüyor (tıklayınca gizli liste açılıyor). Kuyruklu yıldızlar kuyrukları güneşten uzağa bakarak sistemin içinden geçiyor, asteroitler güneşten aydınlanan dönen kayalar, arka planda ara sıra kayan yıldız geçiyor. Çeşitlilik için temsili cisimler de var: sarmal ve eliptik galaksiler, küresel yıldız kümeleri, süpernova kalıntıları, bir pulsar ve çift yıldızlar (ipuçlarında temsili oldukları yazıyor, gerçek görüntülerle karışmasın diye).
- **Gezegen türleri:** gaz devi, kayalık, dünya benzeri, buz, lav ve çöl dünyaları; bazı devlerin üzerine gezegenin gölgesi düşen Satürn benzeri halkaları var. Her proje hep aynı türde kalıyor.
- **His:** Yeni olay gelen gezegen sarsılıyor, kıvılcım saçıyor ve atmosferi parlıyor; büyük anlarda ekran hafifçe titriyor; sürüklenen gezegen hızına göre esniyor; akış parçacıkları gezegene ulaşınca kıvılcım atıyor; aktif gezegenlerin gece tarafında şehir ışıkları yanıyor. Sistem "hareketi azalt" diyorsa titreme ve esneme kapanıyor.
- **Gemini:** Antigravity konuşmaları (IDE ve CLI) `%USERPROFILE%\.gemini\antigravity\conversation_summaries.db` ve `antigravity-cli` altındaki aynı dosyadan, Gemini CLI oturumları `%USERPROFILE%\.gemini\tmp\*\chats` altından salt okunur. Antigravity token sayısını okunabilir biçimde tutmadığı için Gemini tokenleri sadece Gemini CLI'da görünür.
- **claude.ai sohbetleri:** bu loglara erişilemediği için `claude_chats.json` içinde elle eşlendi.

Loglar sadece okunur, hiçbir şey değiştirilmez ve hiçbir yere gönderilmez. Sunucu sadece bu bilgisayardan (127.0.0.1) erişilebilir.

## Ayarlar
- `projects.json`: klasör adlarını proje adlarına eşler. Yanlış gruplanan bir proje varsa buraya ekle.
- `claude_chats.json`: claude.ai sohbetlerinin hangi projeye ait olduğu. `paths` ile sohbet projelerine klasör verebilirsin.
- `zst_cache.json`: Codex'in sıkıştırdığı eski oturumların özeti (otomatik).
- Görseller WebGL ile çizilir (`fx.js`, `vendor/` içinde Three.js). Kasarsa alttan "Kalite: hafif" seç.

## Yeni özellikler
- **Cevap bekliyor:** Codex sana soru sorup durduğunda gezegen sarı halkalarla yanıp söner, listede "cevap bekliyor" yazar ve bildirim gelir ("Bildirim" açıksa Windows bildirimi de).
- **Takıldı mı:** görev sürüyor ama 8 dakikadır kayıt yoksa, 25 dakikadır dosya değişmediyse ya da 8+ komut hata verdiyse gezegen kırmızı kesikli halkayla işaretlenir.
- **Alt ajanlar:** Codex'in açtığı alt ajanlar gezegenin etrafında adlarıyla döner.
- **Tekrar:** alttaki "Tekrar" son 24 saati baştan oynatır; kaydırıcıyla istediğin saate gidebilirsin.
- **Rapor:** son 7 günün proje bazında aktif süresi, istek, biten görev, düzenleme, commit ve tokeni. Markdown olarak kopyalanabilir.
- **GitHub:** `gh` kuruluysa açık PR'lar ve CI sonucu panelde görünür.
- **Codex'e görev ver:** paneldeki kutuya yazdığın görev o klasörde `codex exec --full-auto` ile başlar (Codex CLI gerekir: `npm i -g @openai/codex`, sonra `codex login`). Çıktılar `%USERPROFILE%\.orrery\tasks` içine yazılır.
- **Gezegenleri seç:** sol paneldeki düğmeyle haritada hangi projelerin görüneceğini seçersin.

## Arka planda otomatik başlatma
- `otomatik_baslat_ac.bat`: Orrery'yi şimdi ve her açılışta pencere açmadan başlatır. Haritaya tarayıcıdan http://localhost:4747 ile girersin.
- `otomatik_baslat_kapat.bat`: otomatik başlatmayı kapatır.
- `durdur.bat`: arka planda çalışan Orrery'yi durdurur.
- `start.bat`: Orrery zaten çalışıyorsa sadece tarayıcıyı açar.

## Açık kaynak
İngilizce açıklama `README.md` içinde, lisans MIT. Kişisel dosyalar (`projects.json`, `claude_chats.json`, `zst_cache.json`) `.gitignore` ile dışarıda tutulur; istersen bunları `%USERPROFILE%\.orrery\` klasörüne taşıyabilirsin, Orrery önce oraya bakar.

## Demo videosundaki sesler
Hepsi CC0: efektler [wyzowl/sfx-kit](https://github.com/wyzowl/sfx-kit), müzik John Bartmann, "Galaxies on Fire".


## Görsel kaynakları
Uzay görüntüleri: NASA, ESA, CSA, STScI (`assets/space/CREDITS.md`).
