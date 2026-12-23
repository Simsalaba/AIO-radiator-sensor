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

## V5 Adaptive Quiet · förslag 23 december

[V5 Adaptive Quiet](Fan-control-configs/AIO%20-%20V5%20Adaptive%20Quiet.json) är ett förslag och har inte körts. Filen byggs från V4 med `python-scripts/v5_build.py`. Givare, kalibrering, kanaler och skyddskurvor är oförändrade.

- Radiatorn står på 0 % (cirka 600 RPM) upp till 10,5 °C Delta-T och stiger sedan jämnt till 25 % vid 16 °C. V4 har en platå på 28–29 % följd av ett språng till 61 % vid 17 °C.
- Pump + VRM går i steg om 30 / 40 / 50 / 60 / 70 % vid 10,9 / 12,7 / 16,4 / 17,9 °C. Hela spelområdet ligger på 50 %.
- Pump Spike har samma trösklar som V4 men släpper först efter 60 s och 6 °C. Återuppspelning av loggarna gav 16–22 pumpväxlingar per timme under tung CPU-last med V4:s inställning och 8 med V5.
- Radiatorskyddet på absolut givartemperatur är oförändrat. Vid 23,5 °C intagsluft tar det över vid cirka 16,1 °C Delta-T.

[Simuleringen](docs/cooling/V5-simulering.md) bygger på en modell anpassad till loggarna från 22–23 december, med 0,6 °C medelfel. Uppskattning för spel: cirka 1 070 RPM och 15,6 °C Delta-T, mot 1 206 RPM och 15,1 °C för V4. Värdena är beräknade och ska mätas med War Thunder och OCCT.

Radiatorskyddet läser samma givarfil som Delta-T. Fryser filen fryser båda. CPU-kurvorna skyddar då processorn, men spel med fryst givare ger ingen uppvarvning i någon av profilerna.

Kör om analysen från repots rot.

```powershell
python .\python-scripts\v5_merge.py .\idle-logs\merged.csv .\kuvert-v1.csv
python .\python-scripts\v5_model.py .\idle-logs\merged.csv
python .\python-scripts\v5_sim.py .\idle-logs\merged.csv .\idle-logs\merged-model.json ".\Fan-control-configs\AIO - V5 Adaptive Quiet.json" --replay .\kuvert-v1.csv
```

## V5.1–V5.4 · mätningar 23 december

V5 kördes och justerades i fyra steg under kvällen. Varje steg är en egen fil och byggs från V4 med `v5_build.py`. V4 och Tystare är orörda.

| Profil | Ändring mot föregående | Byggargument |
|---|---|---|
| [V5.1](Fan-control-configs/AIO%20-%20V5.1%20Adaptive%20Quiet%20Pump%2020.json) | Pumpgolv 20 % under 10,9 °C Delta-T | `20` |
| [V5.2](Fan-control-configs/AIO%20-%20V5.2%20Adaptive%20Quiet%20Guard%2042.json) | Radiatorskyddet flyttat 3 °C upp, 42–46 °C | `20 3` |
| [V5.3](Fan-control-configs/AIO%20-%20V5.3%20Adaptive%20Quiet%20Flat.json) | Flackare radiatorkurva 15,5–17,5 °C, pumpsteg vid 17,5 och 18,5 °C | `20 3 flat` |
| [V5.4](Fan-control-configs/AIO%20-%20V5.4%20Adaptive%20Quiet%20CPU.json) | CPU steady flackare och trögare, CPU high börjar vid 88 °C | `20 3 flat cpu` |

V5.4 är aktiv profil sedan 19:35.

### War Thunder, intagsluft 23,6 °C, 77 W CPU, 241–249 W GPU

| Profil | Delta-T | Givare | Radiator | Pump | CCD1 | GPU |
|---|---|---|---|---|---|---|
| V5.1 | 16,1 °C | 39,6 °C | 1 189 RPM | 50 % | 63 °C | 66,6 °C |
| V5.2 | 16,4 °C | 40,1 °C | 1 151 RPM | cirka 54 % | 65 °C | 66,7 °C |
| V5.3 | 16,3 °C | 39,9 °C | 1 069 RPM | 50 % | 63 °C | 66,3 °C |

- I V5.1 låste radiatorskyddet (start 39 °C) fläktarna på cirka 28 %. Därför flyttades skyddet i V5.2.
- I V5.2 hamnade jämvikten på pumpens steg vid 16,4–16,5 °C, och pumpen fastnade halvvägs. V5.3 flyttar steget till 17,5 °C.
- Modellen underskattade Delta-T i spel med cirka 1 °C.

### OCCT CPU, 138–140 W

| Profil | Radiator | Front | Tctl | Längd |
|---|---|---|---|---|
| V5.3 | 1 400–2 195 RPM, pendlar | 620–1 530 RPM | 85–87 °C | 4 min |
| V5.4 | 1 261–1 274 RPM | 523–535 RPM | 85,5–86,0 °C | 3 min, sval start |

V4:s CPU high (0 / 32 / 60 / 100 % vid 84 / 86 / 88 / 90 °C, 1 s upp) låg mitt i arbetsområdet och följde bruset i CCD1. V5.4 har samma slutpunkter (100 % vid 90 respektive 92 °C) men begär mindre under dem. En körning på 10–15 minuter från spelvarm radiator återstår.

### OCCT Power, CPU 142 W och GPU 290 W

OCCT bröt efter 88 sekunder när Tctl nådde 90,2 °C, från sval radiator (givare 34,4 °C). Tctl var 86,5 °C åtta sekunder in i lasten, innan fläktarna reagerat. Vid 142 W ligger processorn cirka 52 °C över givaren, så den når 90 °C när givaren passerar 37–38 °C. Spel håller givaren på 39,9 °C. Begränsningen sitter mellan processor och kylvätska, och testet kan inte användas som godkännandekriterium för fläktprofilen. PPT lämnas på 142 W.

### Övrigt från dagen

- Tomgångseffekten på cirka 39 W är normal för plattformen. Power Supply Idle Control gav ingen mätbar skillnad (38,7 W mot 40,1 W) och ska återställas till Typical Current Idle.
- Allkärnefrekvens: 4 560 MHz i 7-Zip, cirka 4 400 MHz i OCCT, begränsad av EDC respektive temperatur.
- `idle-logs/` innehåller systemmätningarna och det sammanslagna underlaget för modellen. Processlistorna och energirapporten sparas inte i repot.
