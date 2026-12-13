# Kasa RGB

Bilgisayar kasasındaki RGB ışıkları (fanlar, LED şerit, anakart ışıkları) tarayıcıdan kontrol etmek için küçük bir uygulama. Arka planda [OpenRGB](https://openrgb.org) kullanır.

- Cam yan panelden görülen bir kasa çizimi, yaptığınız her değişikliği canlı gösterir.
- Bölgeler: ön fanlar, arka fan, işlemci soğutucu, RAM, ekran kartı, LED şerit. Her biri ayrı ayarlanabilir ya da hepsi birlikte.
- Efektler: sabit, nefes, gökkuşağı dalgası, renk döngüsü, kuyruklu yıldız, kapalı.
- Renk, doygunluk, hex kodu, parlaklık ve hız ayarı; geri alma.
- Hazır profiller (Oyun, Gece, Odak, Buz, Hepsi kapalı) ve kendi profillerinizi kaydetme.
- Efektler köprü tarafından çalıştırılır; tarayıcı sekmesini kapatsanız da ışıklar devam eder.

## Nasıl çalışır

```
Tarayıcı (index.html)  ──HTTP──▶  bridge.py (127.0.0.1:8765)  ──OpenRGB SDK──▶  OpenRGB sunucusu (127.0.0.1:6742)  ──▶  donanım
```

`bridge.py` arayüzü sunar, ayarlarınızı alır ve efektleri saniyede 30 kare hesaplayıp OpenRGB'ye gönderir. Yalnızca Python standart kütüphanesini kullanır; ek paket kurmanız gerekmez.

## Gereksinimler

- Linux, systemd'li bir masaüstü (Ubuntu 26.04 üzerinde denendi)
- Python 3.8 veya üstü
- OpenRGB 0.9 veya üstü
- OpenRGB'nin desteklediği RGB donanımı ([desteklenen cihazlar](https://openrgb.org/devices.html))

## Kurulum

Komutları sırayla çalıştırın. `sudo` gereken adımlar yalnızca 1–3; uygulamanın kendisi yönetici izni olmadan kurulur.

### 1. OpenRGB'yi kurun

```bash
sudo apt install openrgb
```

Paket, OpenRGB'nin USB ve I²C cihazlarına erişmesi için gereken udev kurallarını da kurar.

Donanımınız çok yeniyse (örneğin yeni çıkmış bir anakart ya da ekran kartı) dağıtımın paketi onu tanımayabilir. O durumda [openrgb.org](https://openrgb.org/releases.html) adresindeki güncel `.deb` paketini kurun.

### 2. I²C modülünü açılışta yükleyin

RAM ve bazı anakart ışıkları I²C/SMBus üzerinden kontrol edilir.

```bash
echo i2c-dev | sudo tee /etc/modules-load.d/i2c-dev.conf
```

```bash
sudo modprobe i2c-dev
```

### 3. Yalnızca AMD işlemcili sistemler: SMBus erişimini açın

AMD anakartlarda RAM ışıklarına giden SMBus hattı genellikle bu ayar olmadan açılmaz. Intel sistemlerde bu adımı atlayın.

```bash
sudo sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT="\(.*\)"/GRUB_CMDLINE_LINUX_DEFAULT="\1 acpi_enforce_resources=lax"/' /etc/default/grub && sudo update-grub
```

Bu ayar, sürücülerin ACPI'nin ayırdığı donanıma erişmesine izin verir; OpenRGB AMD sistemler için bunu önerir. Geri almak için `/etc/default/grub` dosyasındaki satırdan `acpi_enforce_resources=lax` kısmını silip `sudo update-grub` çalıştırın.

### 4. Bilgisayarı yeniden başlatın

udev kurallarının, I²C modülünün ve açılış ayarının devreye girmesi için gereklidir.

### 5. OpenRGB'nin cihazlarınızı bulduğunu kontrol edin

```bash
openrgb --list-devices
```

Anakartınız, ışıklı RAM'iniz ve desteklenen ekran kartınız listede görünmelidir. Hiçbir cihaz görünmüyorsa [Sorun giderme](#sorun-giderme) bölümüne bakın.

### 6. Depoyu indirin

```bash
git clone https://github.com/AbdussamedColdur/kasa-rgb.git
```

```bash
cd kasa-rgb
```

### 7. Kurun

```bash
./install.sh
```

Betik şunları yapar:

- `bridge.py` ve `index.html` dosyalarını `~/.local/share/kasa-rgb/` klasörüne kopyalar.
- İki kullanıcı servisi kurar ve başlatır: `openrgb-server` (OpenRGB'yi yalnızca bu bilgisayardan erişilecek şekilde sunucu olarak açar) ve `kasa-rgb` (köprü).
- Servisleri oturum açtığınızda kendiliğinden başlayacak şekilde etkinleştirir.
- Uygulamalar menüsüne simgesiyle birlikte **Kasa RGB** kısayolunu ekler.

OpenRGB'yi elle açtıysanız betik sizi uyarır; önce onu kapatın, çünkü servis aynı portu kullanır.

### 8. Arayüzü açın

Uygulamalar menüsünde **Kasa RGB**'yi arayıp açın. Kısayol, servisler kapalıysa önce onları başlatır, sonra arayüzü varsayılan tarayıcınızda açar.

Ya da tarayıcıda doğrudan: **http://127.0.0.1:8765/**

Kısayol menüde hemen görünmezse oturumu kapatıp yeniden açın.

Sayfanın üstündeki etiket bağlantıyı gösterir: "OpenRGB'ye bağlı, N cihaz".

### 9. Donanım eşlemesini yapın

Arayüzdeki bölgelerin (ön fanlar, LED şerit…) kasanızda hangi çıkışa karşılık geldiğini OpenRGB bilemez; bunu bir kez siz söylersiniz. Sayfanın en altındaki **Donanım eşleme** bölümünde:

1. **LED sayısını girin.** Anakarttaki adreslenebilir (ARGB) çıkışlar başlangıçta 0 LED görünür ve o hâliyle yanmaz. Her çıkışa bağlı LED sayısını girin. Sayı fanın ya da şeridin kutusunda veya üreticinin sayfasında yazar. Bir çıkışa birden fazla fan zincirlediyseniz LED sayılarını toplayın.
2. **Yak'a basın.** Seçtiğiniz çıkış birkaç saniye beyaz yanıp söner; kasada hangi parçanın o çıkışa bağlı olduğunu böylece görürsünüz.
3. **Yerini seçin.** Açılır listeden o çıkışın arayüzdeki karşılığını seçin (örneğin "Ön fanlar").

Eşleme ve LED sayıları `~/.local/share/kasa-rgb/rgb-map.json` dosyasına kaydedilir ve her açılışta yeniden uygulanır. Bir cihazın eşlenmemiş bölgeleri kapanır; hiç eşlenmemiş cihazlara dokunulmaz.

## Güncelleme

```bash
cd kasa-rgb && git pull && ./install.sh
```

Donanım eşlemeniz korunur.

## Kaldırma

Servisleri, uygulamayı ve Uygulamalar menüsündeki kısayolu kaldırır, donanım eşlemenizi saklar:

```bash
./uninstall.sh
```

Eşlemeyi de silmek için:

```bash
./uninstall.sh --purge
```

OpenRGB paketi yerinde kalır; onu da kaldırmak isterseniz `sudo apt remove openrgb`.

## Servisi yönetme

Durum:

```bash
systemctl --user status kasa-rgb openrgb-server
```

Günlükler:

```bash
journalctl --user -u kasa-rgb -u openrgb-server -n 50
```

Yeniden başlatma:

```bash
systemctl --user restart openrgb-server kasa-rgb
```

## Servis olmadan çalıştırma

Servis kurmadan denemek için iki terminal açın. Birincisinde:

```bash
openrgb --server --server-host 127.0.0.1
```

İkincisinde, depo klasöründe:

```bash
python3 bridge.py
```

Bu durumda eşleme, depo klasöründeki `rgb-map.json` dosyasına kaydedilir.

### Donanım olmadan deneme

```bash
python3 bridge.py --mock
```

Sahte bir anakartla çalışır; arayüzü ve eşleme ekranını denemek için kullanılır.

### Seçenekler

| Seçenek | Varsayılan | Açıklama |
| --- | --- | --- |
| `--port` | `8765` | Arayüzün açılacağı port |
| `--openrgb-host` | `127.0.0.1` | OpenRGB sunucusunun adresi |
| `--openrgb-port` | `6742` | OpenRGB sunucusunun portu |
| `--mock` | kapalı | Sahte cihazlarla deneme modu |

## Sorun giderme

**"Some internal devices may not be detected" / "Failed to read i2c device PCI device ID" uyarısı.** "PCI device ID" satırları genellikle ekran kartı ve ekran bağlantısı gibi PCI olmayan I²C hatlarından gelir ve zararsızdır. Önemli olan, ışıklı RAM'inizin listede görünmesidir. Görünmüyorsa:

- 2. adımı yaptığınızı ve yeniden başlattığınızı kontrol edin: `ls /dev/i2c-*` çıktı vermelidir.
- AMD'de 3. adımı yaptığınızı kontrol edin: `grep -o acpi_enforce_resources=lax /proc/cmdline` çıktı vermelidir.
- SMBus hattının açıldığını kontrol edin: `grep -i smbus /sys/bus/i2c/devices/*/name` en az bir satır vermelidir.

**RAM görünmüyor.** Önce RAM'inizin gerçekten ışıklı olduğundan emin olun; aynı serinin ışıksız modelleri de vardır. DDR5 RAM'de `spd5118` çekirdek sürücüsü OpenRGB'nin erişimiyle çakışabilir. Geçici olarak kaldırıp OpenRGB'yi yeniden başlatarak deneyin (yeniden başlatınca sürücü geri gelir):

```bash
sudo modprobe -r spd5118 && systemctl --user restart openrgb-server
```

**Ekran kartı görünmüyor.** OpenRGB ekran kartlarını üreticiye ve modele göre tanır; yeni kartlar dağıtım paketindeki sürümde henüz bulunmayabilir. [openrgb.org](https://openrgb.org/releases.html) adresindeki güncel sürümü deneyin.

**Fanlar ya da şerit yanmıyor.** Donanım eşlemesinde ilgili ARGB çıkışına LED sayısı girdiğinizden ve bir bölgeye atadığınızdan emin olun. 0 LED'li çıkışlar yanmaz.

**Sayfada "OpenRGB'ye bağlanılamadı".** OpenRGB sunucusu çalışmıyordur. `systemctl --user status openrgb-server` ile durumuna bakın. Elle açılmış başka bir OpenRGB aynı portu tutuyor olabilir; onu kapatın.

**"Address already in use" (8765).** Köprü zaten çalışıyordur (servis olarak). İkinci bir kopyayı başlatmanız gerekmez; ya da `--port` ile başka port seçin.

## Güvenlik

- Köprü yalnızca `127.0.0.1` adresini dinler; ağdaki başka cihazlar erişemez.
- Başka web sitelerinin köprüye istek göndermesi engellenir (Origin denetimi ve yalnızca JSON istekleri).
- OpenRGB sunucusu da yalnızca bu bilgisayardan erişilecek şekilde (`--server-host 127.0.0.1`) açılır. `--server-host` olmadan başlatılan OpenRGB, ev ağınızdaki herkesin ışıklarınızı değiştirmesine izin verir.

## Dosyalar

| Dosya | Açıklama |
| --- | --- |
| `index.html` | Arayüz; tek dosya, tarayıcıda çalışır |
| `bridge.py` | Arayüzü sunan ve OpenRGB'ye bağlanan köprü |
| `install.sh` / `uninstall.sh` | Kullanıcı servisi olarak kurma ve kaldırma |
| `systemd/` | `openrgb-server` ve `kasa-rgb` kullanıcı servisleri |
| `kasa-rgb.desktop` / `icon.svg` | Uygulamalar menüsü kısayolu ve simgesi |
| `LICENSE` | MIT lisansı |
| `rgb-map.json` | Donanım eşlemeniz; kurulumda oluşur, depoya eklenmez |

## Bilinen sınırlar

- Profilleriniz tarayıcınızda saklanır (localStorage). Başka bir tarayıcıda ya da farklı bir adreste açtığınızda görünmez.
- "RAM" ve "Ekran kartı" gibi bir bölgeyi donanımınız desteklemiyorsa o bölge yalnızca önizlemede değişir.
- Yalnızca Linux'ta denendi. Köprü Windows ve macOS'ta da çalışabilir, ancak kurulum betikleri ve servisler Linux içindir.

## Lisans

[MIT](LICENSE)
