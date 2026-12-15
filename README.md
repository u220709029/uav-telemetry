# IHA Telemetri Takip Servisi

[![CI](https://github.com/u220709029/uav-telemetry/actions/workflows/ci.yml/badge.svg)](https://github.com/u220709029/uav-telemetry/actions/workflows/ci.yml)

Sahte bir IHA filosunun telemetrisini gercek zamanli toplayan, saklayan ve
yayinlayan bir backend servisi. Simulator uretir, RabbitMQ tasir, consumer
isler, PostgreSQL saklar, Redis son konumu onbellekler, API disari acar.

Egitim amacli bir proje: olay kuyruguyla calisan bir backend'in ucutan uca
nasil kuruldugunu gostermek icin yazildi.

![Harita ekrani](docs/screenshot.png)

![Mimari](docs/architecture.png)

## Mimari

Consumer ile API birbirinden habersiz iki ayri surec. Aralarinda dogrudan
iletisim yok; consumer Redis'e yazar, API Redis'ten okur.

## Kullanilan teknolojiler

| Teknoloji | Neden |
|-----------|-------|
| FastAPI | Pydantic ile tip dogrulama ve otomatik Swagger dokumantasyonu |
| PostgreSQL | Telemetrinin kalici kaydi; zaman bazli sorgular icin uygun |
| Redis | Son konum onbellegi; bellekte calistigi icin okuma hizli |
| RabbitMQ | Ureten ile isleyen tarafi ayirir, servis durdugunda veri kuyrukta bekler |
| SQLAlchemy | ORM; model ve sorgular Python tarafinda |
| Docker Compose | Alti servisin tek komutla ayaga kalkmasi |
| Alembic | Sema ve tablo degisikliklerini migrationlarla yonetmek|

## Calistirma

```bash
docker compose up -d --build
```

```bash
docker compose exec api alembic upgrade head
```

 Alembic migration dosyalari (alembic upgrade head) uzerinden bu komutla kurulmaktadir. Ayrica PostgreSQL veritabanina disaridan (DBeaver, pgAdmin vb. araclarla) baglanmak isteyen gelistiriciler, varsayilan 5432 portu yerine 5433 portunu kullanmalidir.

Harita ekrani http://localhost:8000/web/ adresinde.

- API dokumantasyonu: http://localhost:8000/docs
- RabbitMQ yonetim arayuzu: http://localhost:15672 (guest / guest)

Ayarlar ortam degiskenlerinden okunur; ornek icin `.env.example` dosyasina
bakilabilir.

## Uc noktalar

| Metot | Yol | Aciklama |
|-------|-----|----------|
| POST | `/telemetry` | Tek bir telemetri kaydi olusturur (manuel test icin) |
| GET | `/telemetry/latest` | Her IHA'nin son bilinen konumu |
| GET | `/telemetry/{uav_id}/history` | Bir IHA'nin gecmis rotasi, en yeniden eskiye (`before` ve `limit` query parametrelerini alir) |
| GET | `/health` | Servis durumu |
| WS | `/ws/telemetry` | Canli telemetri akisi (WebSocket) |
### Ornek cevap

`GET /telemetry/latest`

```json
[
  {
    "id": 1482,
    "uav_id": "UAV-01",
    "recorded_at": "2026-12-04T16:21:03+00:00",
    "latitude": 37.16006,
    "longitude": 28.35755,
    "altitude_m": 412.5,
    "speed_kmh": 96.3,
    "battery_pct": 78.4,
    "signal_dbm": -67.2,
    "state": "ucus"
  }
]
```

## Onbellek stratejisi

Harita artik veriyi WebSocket uzerinden aliyor. /telemetry/latest onbellegi ise baglanti aninda ilk konumlari gondermek ve harici istemcilerin sorgulamasi icin kullaniliyor.
Her istekte PostgreSQL'de her IHA'nin en yeni kaydini bulmak `DISTINCT ON`
ile alt sorgu ve `JOIN` gerektiriyor. Bunun yerine consumer her yazisinda
son kaydi Redis'e de koyuyor, API once oradan okuyor.

Hangi IHA'larin kayitli oldugu `uav:ids` adinda ayri bir Redis set'inde
tutuluyor. `KEYS uav:*` komutu tum anahtar uzayini tarar ve Redis tek is
parcacikli oldugu icin tarama suresince baska istege cevap veremez; bu
yuzden kullanilmadi.

Redis erisilemez oldugunda `/telemetry/latest` hata dondurmez, uyari
loglayip PostgreSQL'den okur. Verinin asli veritabaninda durdugu icin cevap
yine dogrudur, sadece daha yavas gelir.


## Canli akis

Istemcinin surekli `/telemetry/latest` cagirmasi yerine, yeni konum geldikce
sunucu itiyor. Burada bir tasarim sorunu var: WebSocket baglantilarini API
sureci tutuyor, yeni konumu ise consumer biliyor. Ikisi ayri surec, birbirinin
bellegine erisemiyor.

Cozum olarak Redis'in pub/sub ozelligi kullanildi. Consumer her yazista
`uav:updates` kanalina yayin yapiyor; API acilista bu kanala abone oluyor ve
gelen mesaji bagli tum WebSocket istemcilerine dagitiyor.

Dinleyici asenkron bir Redis istemcisiyle calisiyor (`redis.asyncio`). Senkron
istemci kullanilsaydi bekleme sirasinda FastAPI'nin olay dongusu bloke olur ve
API hicbir istege cevap veremezdi. Mevcut senkron istemci diger uclar icin
oldugu gibi duruyor.

Bagli istemciler `ConnectionManager` icinde tutuluyor; gonderim hatasi alan
baglanti listeden cikariliyor.

## Hata yonetimi

Consumer gelen mesaji su kurallara gore isler:

| Durum | Davranis | Gerekce |
|-------|----------|---------|
| Mesaj dogrulamadan gecemedi | Kuyruktan atilir (`requeue=False`) | Tekrar denense de gecersiz kalacak |
| Veritabani hatasi | Kuyruga geri birakilir, 2 sn beklenir | Mesajin sucu yok, kesinti gecici olabilir |
| Redis yazilamadi | Loglanir, mesaj yine de ack'lenir | Asil kayit veritabanina yazildi; onbellek bir sonraki mesajda kendini duzeltir |
| Beklenmeyen hata | Loglanir, kuyruktan atilir | Mesaj "unacked" takili kalirsa consumer prefetch limitinde durur |
| Mesajin tekrarlanmasi| Atlanip acklenir| Eger acklenmezse tekrar gonderilir. Nack dersen mesaj geri gelir, yine cakisir, yine geri gider |

Kuyruk `durable`, mesajlar `delivery_mode=2` ile gonderiliyor; RabbitMQ
yeniden baslatildiginda mesajlar kaybolmuyor. `prefetch_count=10` ile
consumer'in ayni anda tutacagi mesaj sayisi sinirlandi.

## Idempotency

RabbitMQ at-least-once teslim ediyor ama baglanti hatasi vs. sebeplerden ack kaybolursa mesaj tekrar gelebiliyor. (uav_id, recorded_at) unique indeksi ayni kaydin ikinci kez veritabanina yazilmasini veritabani seviyesinde engelliyor. Consumer da ON CONFLICT DO NOTHING ile cakismayi hata saymayip mesaji ackler ve bu mesaji redise yazmaz cunku eski bir mesajin tekrari, yeni konumun üstüne yazilabilir.

## Bilinen kisitlar

- **Cache'te siralama garantisi yok.** Veritabani hatasi yuzunden kuyruga
  geri birakilan bir mesaj, daha yeni bir mesajdan sonra islenirse Redis'e
  eski konumu yazabilir. Veritabani etkilenmez. Cozumu yazmadan once
  cache'teki `recorded_at` degerini karsilastirmak.
- **Simulatorde yeniden baglanma yok.** Consumer baglanti koptugunda artan
  bekleme sureleriyle tekrar deniyor, alti denemeden sonra surec sonlanip
  Docker tarafindan yeniden baslatiliyor. Simulator ise baglantiyi bir kez
  kuruyor; kopma halinde gonderim hatasi loglanip yutuluyor, surec ayakta
  kaldigi icin Docker da mudahale etmiyor ve veri uretimi sessizce duruyor.
  Ayni yeniden baglanma dongusu simulatore de eklenmeli.
- **Test yok.** Birim testi icin en uygun yer `handle_message`.
- **Pub/sub mesajlari kalici degil.** API kapaliyken yayinlanan mesajlar
  kaybolur. Istemci yeniden baglandiginda `/telemetry/latest` ile son durumu
  alabildigi icin kabul edilebilir bir kisit.
- **WebSocket ucunda kimlik dogrulama yok.** Baglanan herkes akisi okuyabilir.
- **POST /telemetry sadece test icin var. Database'e yaziyor ama canli akista gorunmuyor.** Sistemde tek yazma yolu olmasi icin bu ucun dogrudan yazmak yerine kuyruga yayin yapmasi (ve 202 donmesi) daha temiz olurdu. `pika` senkron oldugu icin bu degisiklik asenkron bir AMQP istemcisi gerektiriyor, o yuzden simdilik yapilmadi.


## Kaynaklar

- IHA ikonu: [Uav icons created by anilofex - Flaticon](https://www.flaticon.com/free-icons/uav)
- Harita katmani: [OpenStreetMap](https://www.openstreetmap.org/copyright)

## Yol haritasi

- [x] 1. gun: proje iskeleti, veri modeli, POST ucu, PostgreSQL
- [x] 2. gun: simulator (rota, batarya tuketimi, sinyal zayiflamasi)
- [x] 3. gun: RabbitMQ (simulator yayinlar, consumer tuketir)
- [x] 4. gun: Redis ile son konum cache'i, okuma uclari
- [x] 5. gun: Docker Compose derlemesi, README, mimari semasi
- [x] 2. hafta: WebSocket canli akis (Redis pub/sub)
- [x] 2. hafta: Leaflet harita ekrani
- [x] 2. hafta: Sayfanin FastApiden sunulmasi
- [x] 2. hafta: WebSocket adresinin goreceli olmasi
- [x] 2. hafta: Yeniden baglanma
- [ ] 3. hafta: Linux sunucuda calistirma (systemd, log takibi)
- [ ] 4. hafta: testler + GitHub Actions ile CI