# İHA Telemetri Takip Servisi

[![CI](https://github.com/u220709029/uav-telemetry/actions/workflows/ci.yml/badge.svg)](https://github.com/u220709029/uav-telemetry/actions/workflows/ci.yml)

Sahte bir İHA filosunun telemetrisini gerçek zamanlı toplayan, saklayan ve
yayınlayan bir backend servisi. Simülatör üretir, RabbitMQ taşır, consumer
işler, PostgreSQL saklar, Redis son konumu önbellekler, API dışarı açar.

Eğitim amaçlı bir proje: olay kuyruğuyla çalışan bir backend'in uçtan uca
nasıl kurulduğunu göstermek için yazıldı.

![Harita ekranı](docs/screenshot.png)

![Mimari](docs/architecture.png)

## Mimari

Consumer ile API birbirinden habersiz iki ayrı süreç. Aralarında doğrudan
iletişim yok; consumer Redis'e yazar, API Redis'ten okur.

## Kullanılan teknolojiler

| Teknoloji | Neden |
|-----------|-------|
| FastAPI | Pydantic ile tip doğrulama ve otomatik Swagger dokümantasyonu |
| PostgreSQL | Telemetrinin kalıcı kaydı; zaman bazlı sorgular için uygun |
| Redis | Son konum önbelleği; bellekte çalıştığı için okuma hızlı |
| RabbitMQ | Üreten ile işleyen tarafı ayırır, servis durduğunda veri kuyrukta bekler |
| SQLAlchemy | ORM; model ve sorgular Python tarafında |
| Docker Compose | Altı servisin tek komutla ayağa kalkması |
| Alembic | Şema ve tablo değişikliklerini migrationlarla yönetmek|

## Çalıştırma

```bash
docker compose up -d --build
```

```bash
docker compose exec api alembic upgrade head
```

 Alembic migration dosyaları (alembic upgrade head) üzerinden bu komutla kurulmaktadır. Ayrıca PostgreSQL veritabanına dışarıdan (DBeaver, pgAdmin vb. araçlarla) bağlanmak isteyen geliştiriciler, varsayılan 5432 portu yerine 5433 portunu kullanmalıdır.

Harita ekranı http://localhost:8000/web/ adresinde.

- API dokümantasyonu: http://localhost:8000/docs
- RabbitMQ yönetim arayüzü: http://localhost:15672 (guest / guest)

Ayarlar ortam değişkenlerinden okunur; örnek için `.env.example` dosyasına
bakılabilir.

## Uç noktalar

| Metot | Yol | Açıklama |
|-------|-----|----------|
| POST | `/telemetry` | Tek bir telemetri kaydı oluşturur (manuel test için) |
| GET | `/telemetry/latest` | Her İHA'nın son bilinen konumu |
| GET | `/telemetry/{uav_id}/history` | Bir İHA'nın geçmiş rotası, en yeniden eskiye (`before` ve `limit` query parametrelerini alır) |
| GET | `/health` | Servis durumu |
| WS | `/ws/telemetry` | Canlı telemetri akışı (WebSocket) |
### Örnek cevap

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

## Önbellek stratejisi

Harita artık veriyi WebSocket üzerinden alıyor. /telemetry/latest önbelleği ise bağlantı anında ilk konumları göndermek ve harici istemcilerin sorgulaması için kullanılıyor.
Her istekte PostgreSQL'de her İHA'nın en yeni kaydını bulmak `DISTINCT ON`
ile alt sorgu ve `JOIN` gerektiriyor. Bunun yerine consumer her yazışında
son kaydı Redis'e de koyuyor, API önce oradan okuyor.

Hangi İHA'ların kayıtlı olduğu `uav:ids` adında ayrı bir Redis set'inde
tutuluyor. `KEYS uav:*` komutu tüm anahtar uzayını tarar ve Redis tek iş
parçacıklı olduğu için tarama süresince başka isteğe cevap veremez; bu
yüzden kullanılmadı.

Redis erişilemez olduğunda `/telemetry/latest` hata döndürmez, uyarı
loglayıp PostgreSQL'den okur. Verinin aslı veritabanında durduğu için cevap
yine doğrudur, sadece daha yavaş gelir.


## Canlı akış

İstemcinin sürekli `/telemetry/latest` çağırması yerine, yeni konum geldikçe
sunucu itiyor. Burada bir tasarım sorunu var: WebSocket bağlantılarını API
süreci tutuyor, yeni konumu ise consumer biliyor. İkisi ayrı süreç, birbirinin
belleğine erişemiyor.

Çözüm olarak Redis'in pub/sub özelliği kullanıldı. Consumer her yazışta
`uav:updates` kanalına yayın yapıyor; API açılışta bu kanala abone oluyor ve
gelen mesajı bağlı tüm WebSocket istemcilerine dağıtıyor.

Dinleyici asenkron bir Redis istemcisiyle çalışıyor (`redis.asyncio`). Senkron
istemci kullanılsaydı bekleme sırasında FastAPI'nin olay döngüsü bloke olur ve
API hiçbir isteğe cevap veremezdi. Mevcut senkron istemci diğer uçlar için
olduğu gibi duruyor.

Bağlı istemciler `ConnectionManager` içinde tutuluyor; gönderim hatası alan
bağlantı listeden çıkarılıyor.

## Hata yönetimi

Consumer gelen mesajı şu kurallara göre işler:

| Durum | Davranış | Gerekçe |
|-------|----------|---------|
| Mesaj doğrulamadan geçemedi | DLQ'ya (`telemetry.dlq`) gönderilir, ack'lenir | Tekrar denense de geçersiz kalacak; kaybolmaz, DLQ'da incelenebilir |
| Veritabanı hatası | Sırayla 5, 25 ve 125 sn'lik retry kuyruklarına gönderilir; son denemede de hata alırsa DLQ'ya düşer | Mesajın suçu yok, kesinti geçici olabilir |
| Redis yazılamadı | Loglanır, mesaj yine de ack'lenir | Asıl kayıt veritabanına yazıldı; önbellek bir sonraki mesajda kendini düzeltir |
| Beklenmeyen hata | Loglanır, DLQ'ya gönderilir, ack'lenir | Mesaj "unacked" takılı kalırsa consumer prefetch limitinde durur |
| Mesajın tekrarlanması| Atlanıp acklenir| Eğer acklenmezse tekrar gönderilir. Nack dersen mesaj geri gelir, yine çakışır, yine geri gider |

Retry kuyruklarını (`telemetry.retry.5s`, `telemetry.retry.25s`,
`telemetry.retry.125s`) dinleyen bir consumer yok. Mesaj kuyruğun TTL süresi
dolunca RabbitMQ tarafından ana kuyruğa geri yönlendirilir. Kaçıncı denemede
olunduğu mesajın `deneme` başlığında taşınır. Consumer beklemediği için bu
sırada diğer mesajları işlemeye devam eder.

Kuyruklar `durable`, mesajlar `delivery_mode=2` ile gönderiliyor; RabbitMQ
yeniden başlatıldığında mesajlar kaybolmuyor. `prefetch_count=10` ile
consumer'ın aynı anda tutacağı mesaj sayısı sınırlandı.

## Idempotency

RabbitMQ at-least-once teslim ediyor ama bağlantı hatası vs. sebeplerden ack kaybolursa mesaj tekrar gelebiliyor. (uav_id, recorded_at) unique indeksi aynı kaydın ikinci kez veritabanına yazılmasını veritabanı seviyesinde engelliyor. Consumer da ON CONFLICT DO NOTHING ile çakışmayı hata saymayıp mesajı ackler ve bu mesajı redise yazmaz çünkü eski bir mesajın tekrarı, yeni konumun üstüne yazılabilir.

## Testler

Testler `api/tests/` altında, pytest ile yazıldı. PostgreSQL gerçek, Redis ve
RabbitMQ kanalı ise mock.

- **Consumer** (`test_consumer.py`): geçerli mesajın veritabanına yazılması,
  aynı mesaj iki kez işlendiğinde tek satır oluşması, veritabanı hatasında
  mesajın ilk retry kuyruğuna, son denemeden sonra DLQ'ya gitmesi.
- **API** (`test_api.py`): aynı kaydın ikinci POST'unda 200 dönmesi, `history`
  ucunda `limit` ve `before` ile sayfalama, `latest` ucunun önbellekten okuması
  ve Redis yokken veritabanına düşmesi.

Testler ayrı bir `telemetry_test` veritabanı kullanır ve her testten önce
`telemetry` tablosunu boşaltır. Veritabanı bir kez oluşturulur:

```bash
docker compose up -d postgres
docker compose exec postgres createdb -U telemetry telemetry_test
```

Ardından `api` klasöründe bağımlılıklar kurulur, şema migrationlarla
oluşturulur ve testler çalıştırılır:

```bash
cd api
pip install -r requirements-dev.txt
export ALEMBIC_DATABASE_URL=postgresql://telemetry:telemetry@127.0.0.1:5433/telemetry_test
alembic upgrade head
pytest
```

PowerShell'de `export` satırının karşılığı:

```powershell
$env:ALEMBIC_DATABASE_URL = "postgresql://telemetry:telemetry@127.0.0.1:5433/telemetry_test"
```

Aynı adımlar GitHub Actions'ta `main` dalına her push'ta ve `main`'e açılan
pull request'lerde çalışır; CI ek olarak `alembic check` ile modellerin
migrationlarla uyumunu denetler.

## Bilinen kısıtlar

- **Cache'te sıralama garantisi yok.** Veritabanı hatası yüzünden retry
  kuyruğuna giden bir mesaj ana kuyruğa en az 5, en fazla 155 sn'lik toplam
  beklemeyle döner. Bu arada aynı İHA'nın daha yeni bir mesajı işlenmişse
  Redis'e eski konum yazılır ve canlı akışta da eski konum yayınlanır; bir
  sonraki mesaj bunu düzeltir. Veritabanı etkilenmez. Çözümü yazmadan önce
  cache'teki `recorded_at` değerini karşılaştırmak.
- **API'deki Redis dinleyicisi yeniden bağlanmıyor.** `telemetri_dinle`
  bağlantı koptuğunda hatayı loglayıp sonlanıyor. API ayakta kalıyor ve
  WebSocket bağlantıları açık duruyor, ama API yeniden başlatılana kadar canlı
  akışa yeni konum düşmüyor.
- **Simülatörde yeniden bağlanma yok.** Consumer bağlantı koptuğunda artan
  bekleme süreleriyle tekrar deniyor, altı denemeden sonra süreç sonlanıp
  Docker tarafından yeniden başlatılıyor. Simülatör ise bağlantıyı bir kez
  kuruyor; kopma halinde gönderim hatası loglanıp yutuluyor, süreç ayakta
  kaldığı için Docker da müdahale etmiyor ve veri üretimi sessizce duruyor.
  Aynı yeniden bağlanma döngüsü simülatöre de eklenmeli.
- **Pub/sub mesajları kalıcı değil.** API kapalıyken yayınlanan mesajlar
  kaybolur. İstemci yeniden bağlandığında `/telemetry/latest` ile son durumu
  alabildiği için kabul edilebilir bir kısıt.
- **WebSocket ucunda kimlik doğrulama yok.** Bağlanan herkes akışı okuyabilir.
- **POST /telemetry sadece test için var. Database'e yazıyor ama canlı akışta görünmüyor.** Sistemde tek yazma yolu olması için bu ucun doğrudan yazmak yerine kuyruğa yayın yapması (ve 202 dönmesi) daha temiz olurdu. `pika` senkron olduğu için bu değişiklik asenkron bir AMQP istemcisi gerektiriyor, o yüzden şimdilik yapılmadı.


## Kaynaklar

- İHA ikonu: [Uav icons created by anilofex - Flaticon](https://www.flaticon.com/free-icons/uav)
- Harita katmanı: [OpenStreetMap](https://www.openstreetmap.org/copyright)

## Yol haritası

- [x] 1. gün: proje iskeleti, veri modeli, POST ucu, PostgreSQL
- [x] 2. gün: simülatör (rota, batarya tüketimi, sinyal zayıflaması)
- [x] 3. gün: RabbitMQ (simülatör yayınlar, consumer tüketir)
- [x] 4. gün: Redis ile son konum cache'i, okuma uçları
- [x] 5. gün: Docker Compose derlemesi, README, mimari şeması
- [x] 2. hafta: WebSocket canlı akış (Redis pub/sub)
- [x] 2. hafta: Leaflet harita ekranı
- [x] 2. hafta: Sayfanın FastApiden sunulması
- [x] 2. hafta: WebSocket adresinin göreceli olması
- [x] 2. hafta: Yeniden bağlanma
- [ ] 3. hafta: Linux sunucuda çalıştırma (systemd, log takibi)
- [x] 4. hafta: testler + GitHub Actions ile CI
- [x] 4. hafta: gecikmeli retry kuyrukları ve DLQ
