# V3 Smooth · OCCT den 22 december 2026

CPU Normal, Steady, Auto, 15 minuter. Första och sista prov vid full last kl. 14:25:57 och 14:40:51 svensk tid. HWiNFO registrerade 448 prov med 100 % CPU-belastning. Underlag i cinebench-v3.csv och Cinebench-V3-20261222-141145.csv (UTC).

| Mätning | Median sista 3 min | Högst under full last |
|---|---:|---:|
| CPU Tctl/Tdie | 86,4 °C | 88,2 °C |
| CPU CCD1 Tdie | 86,0 °C | 93,8 °C |
| CPU Package Power | 140,2 W | 142,6 W |
| Genomsnittlig effektiv klockfrekvens | 4 384 MHz | 4 446 MHz |
| Radiatorfläktar | 1 200 RPM | 1 216 RPM |
| Pump | 2 490 RPM | 2 509 RPM |
| CPU_OPT | 1 859 RPM | 1 882 RPM |

CCD1 nådde över 90 °C i ett prov kl. 14:28:53, samtidigt som Tctl/Tdie visade 88,2 °C. Inga av HWiNFO:s tre indikatorer för termisk strypning aktiverades. OCCT:s egen felrapport har inte verifierats.

Efter cirka fem minuter planade temperaturerna ut. De sista tre minuterna låg radiatorn på 36,19 °C, luftintaget på 23,56 °C och rummet på 24,35 °C i median. Det ger cirka 12,63 °C över intaget och 11,84 °C över rummet. Januariresultatet i README var 15,5 °C över rummet vid liknande effekt. Testinställningar och givarnas placering i januari är inte fullständigt dokumenterade. Skillnaden kan inte tillskrivas profilen ensam.

Behåll V3 som referens. Sänk inte kylningen vid hög CPU-last. Om pumpens platåer återinförs, behåll Pump Spike och jämför med samma OCCT-test.

## Ljudintryck och separat testprofil

Användaren upplevde OCCT som lite brötigare än Cinebench men fortfarande okej. Detta gäller V3 Smooth. Pumpens median de sista tre minuterna låg på 2 490 RPM i OCCT, jämfört med cirka 1 925 RPM mot slutet av Cinebench. Flera fläktar ökade samtidigt.

V3.1 Pump Steps är en oprövad testfil. Endast Pump Base ändrades. Vid stigande Delta-T är målen 30, 40, 50, 60 och 70 %, med övergångar vid 9,5–9,6, 12–12,1, 14–14,1 och 15,6–15,7 °C. Sista steget når 70 % tidigare än V3 (16,5 °C). Pump Spike kan höja varvet oberoende av dessa steg. Ingen livslängdsvinst har fastställts.
