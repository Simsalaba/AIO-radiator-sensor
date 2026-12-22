# Kylning och ljudnivå · 21–22 december 2026

## Referensprofil

[Profilen med två externa givare](Fan-control-configs/AIO%20-%20two%20external%20sensors.json) är en kopia av den ursprungliga konfigurationen enligt FanControl V254:s Configurations/CACHE.  Ryzen 7 5800XT och RTX 5070 Ti.

Delta-T = radiatorgivare − min(luftintag, Awair). Radiatorgivaren är en uppskattning av kylvätskans temperatur. Kontrollera placeringen av båda externa givarna innan resultat jämförs med andra installationer.

## Baslinje 11–21 december

15 875 kompletta Heartbeat-rader ur C:\Tools\sensor_service.log och rotationerna .1 och .2 fram till 23:04:32 lokal tid. Cirka 133,6 timmar summerade över intervall kortare än 45 s. Percentilerna är beräknade per prov. Loggarna roteras, så senare körningar får ett annat urval.

| °C | Median | P95 | Max |
|---|---:|---:|---:|
| Radiator | 33,12 | 38,50 | 39,81 |
| Luftintag | 23,25 | 23,88 | 24,56 |
| Awair | 24,04 | 24,72 | 25,44 |
| Delta-T | 9,81 | 14,81 | 15,69 |

Luftintaget låg lägre än Awair i samtliga prov, med 0,74 °C i medianskillnad. Awair påverkade därför aldrig minvärdet i urvalet. Båda givarna krävs fortfarande av mixen. Inga samtidiga CPU-, GPU-, ljud- eller varvtalsvärden i dessa Heartbeat-rader.

## Observationer och hypoteser

- Radiatorfläktarna går enligt kurvan från 37,7 till 51,5 % mellan 14,6 och 15,1 °C. Kalibreringen motsvarar cirka 1 420–1 770 RPM. 1 339 prov nådde 14,6 °C och 355 nådde 15,1 °C. Hysteres 2 °C och responstid 10 s upp / 45 s ned gör att verkliga varvtalsändringar behöver mätas.
- Pump + VRM använder max av Pump Base och Pump Spike. Basen går från 30 till 40, 50 respektive 70 % runt 9,6, 12,1 och 14,1 °C. CPU-kurvan begär 40 % vid 79,1 °C och 70 % vid 84,1 °C. Kalibreringen visar 2 778 / 2 781 / 2 784 RPM vid 70 / 80 / 100 %. Kontrollera vad den delade kanalens varvtal avser innan ändring.
- Noctua front följer enbart Delta-T. Intake Mix används inte. Testa på sikt max av nuvarande kurva och utjämnad GPU-kurva. Kontrollera om lägre GPU-varvtal väger upp högre frontvarvtal.
- Fem läsfel för sensorfiler i FanControls logg den 21 december fram till granskningen. Watchdog varnar efter 120 s. Verifiera reservstyrning vid frusna eller saknade värden i separat test.
- README:s äldre CPU-test gav 88 °C vid 140–142 W, radiator 50 % och pump 100 %. Då användes rumstemperatur som referens. [AMD anger 90 °C Tjmax](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-7-5800xt.html). Behåll kylningen vid hög last tills nya CPU-data finns.

## Spelpass och upprepning

Första passet startade 2026-12-21 kl. 23:12:01 svensk tid, med tre timmars tidsgräns. War Thunder är användarens sessionsetikett. Menyer, pauser och annan aktivitet ingår. Ingen automatisk identifiering av matcher. Rådata sparas separat från Git.

Från repots rot på Windows med Python 3.12, Nvidia-drivrutin och Radiator Sensor Service i C:\Tools, välj ett nytt filnamn per körning.

```powershell
python .\python-scripts\capture_cooling.py "$env:TEMP\wt-01.csv" --hours 3
```

Skapa wt-01.stop bredvid CSV-filen för att stoppa i förtid. Befintliga CSV-filer skrivs aldrig över. Skriptet startar inte automatiskt vid omstart.

- CSV varannan sekund med UTC-tid, tre temperaturer, Delta-T, total CPU-belastning via GetSystemTimes samt GPU 0 via NVML (°C, W, belastning, fläktprocent och två RPM). Första CPU-värdet saknas eftersom det kräver två prov.
- Statusålder i sekunder baseras på tjänstens senaste rapport, som normalt uppdateras var 30:e sekund. Temperaturerna läses direkt ur sensorfilerna med delad åtkomst. Tomma fält betyder saknat mätvärde. Vid rapporterad ålder över 120 s utelämnas temperaturen.
- CPU-temperatur, package power, effektiv klockfrekvens, moderkortets RPM/PWM, VRM-temperatur och dBA saknas. Komplettera med synkroniserad sensorlogg innan kylmarginal eller ljudvinst bedöms.

## Profiler och resultat den 22 december

Profilerna gäller den här datorns anslutningar och givarfiler under `C:\Tools`. Kontrollera kanalernas koppling innan du använder en profil på annan hårdvara. HWiNFO visar radiatorn som Chassis1, pumpen som CPU och fronten som Chassis2. CPU_OPT följer pumpstyrningen och motsvarar troligen VRM-fläkten.

- [V2 Pump 60](Fan-control-configs/AIO%20-%20V2%20Pump%2060.json) sänkte pumpens basnivå till 60 % vid 14,1–15,6 °C. När Delta-T nådde 15,44 °C ökade radiatorfläktarna från 1 286 till 1 880 RPM på fyra sekunder.
- [V3 Smooth](Fan-control-configs/AIO%20-%20V3%20Smooth.json) är den testade profilen. Den jämnar ut radiator- och pumpkurvorna, minskar hysteresen för båda till 1 °C och begränsar radiatorns steg upp och ned till 2. GPU:n styr fortfarande sina egna fläktar.
- [V3.1 Pump Steps](Fan-control-configs/AIO%20-%20V3.1%20Pump%20Steps.json) är oprövad. Endast Pump Base ändras jämfört med V3. Syftet är färre varvtalsändringar på pump och VRM. Jämför mot V3 under samma belastning innan ett permanent byte.

| Test med V3 Smooth | Resultat |
|---|---|
| [Tomgång](docs/cooling/V3-tomgang.md) | Knappt hörbar vid 728 RPM på radiatorn i median |
| [War Thunder](docs/cooling/V3-speltest.md) | Behaglig ljudbild under aktivt spel, radiatorn höll cirka 1 404 RPM |
| Cinebench 2024 Multi Core | 126 W och 81,0 °C i median, 83,5 °C som högst på Tctl/Tdie |
| [OCCT CPU Normal Steady](docs/cooling/V3-OCCT.md) | 140,2 W och 86,4 °C i median under de sista tre minuterna |

Resultaten bygger på insamlarens logg och HWiNFO med två sekunders intervall. HWiNFO använde svensk lokaltid (UTC+1). Råfilerna finns lokalt. Speltestet gjordes med justerad GPU-kurva i Afterburner och nådde aldrig V2-passets högsta Delta-T. Ljudintrycken är subjektiva.
