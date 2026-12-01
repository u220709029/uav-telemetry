# IHA Telemetri Takip Servisi

Sahte bir IHA filosunun telemetrisini gercek zamanli toplayan, saklayan ve
yayinlayan bir backend servisi. Simulator -> RabbitMQ -> API -> PostgreSQL/Redis
-> WebSocket -> harita akisini uctan uca kuruyor.

## Mimari

```
simulator  --(telemetri mesaji)-->  RabbitMQ  -->  consumer
                                                      |
                                              +-------+-------+
                                              |               |
                                        PostgreSQL          Redis
                                        (gecmis rota)    (son konum)
                                              |
                                             API  --(WebSocket)-->  harita ekrani
```

## Calistirma

```bash
docker compose up --build
```

- API dokumantasyonu: http://localhost:8000/docs
- RabbitMQ yonetim arayuzu: http://localhost:15672 (guest / guest)

## Uc noktalar

| Metot | Yol | Aciklama |
|-------|-----|----------|
| POST | `/telemetry` | Tek bir telemetri kaydi olusturur |
| GET | `/telemetry/latest` | Her IHA'nin son bilinen konumu |
| GET | `/telemetry/{uav_id}/history` | Bir IHA'nin gecmis rotasi |
| GET | `/health` | Servis durumu |

## Yol haritasi

- [x] 1. gun: proje iskeleti, veri modeli, POST ucu, PostgreSQL
- [ ] 2. gun: simulator (rota, batarya tuketimi, sinyal zayiflamasi)
- [ ] 3. gun: RabbitMQ (simulator yayinlar, consumer tuketir)
- [ ] 4. gun: Redis ile son konum cache'i, okuma uclari
- [ ] 5. gun: Docker Compose derlemesi, README, mimari semasi
- [ ] 2. hafta: WebSocket canli akis + Leaflet harita ekrani
- [ ] 3. hafta: Linux sunucuda calistirma (systemd, log takibi)
- [ ] 4. hafta: testler + GitHub Actions ile CI
