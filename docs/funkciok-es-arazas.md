# Any-Read – funkciók és árazás (piackutatás + költségmodell alapján)

Állapot: 2026-12-15. Bemenet: a felhasználó piackutatása (másodlagos forrás, a benne lévő közlések nem ellenőrzöttek) és a [terv.md](terv.md) költségmodellje.
Számítási feltevések (módosítandók):
- **Árfolyam: 1 USD ≈ 350 Ft** (becslés, nem ellenőrzött).
- **Magyar áfa: 27%** a fogyasztói árban (a kutatás az e-könyvekre említi; digitális szolgáltatásra is feltételezem).
- **Fizetési jutalék:** web ~3%, Google Play ~15% (feltételezés).
- **Önköltség/óra hang (TTS + nem-TTS ~$0,075):** Standard ~$0,30; Neural2 ~$0,97; **Gemini 2.5 Flash ~$0,99**; **Chirp 3 HD ~$1,74**; Gemini 2.5 Pro ~$1,90.

## 1. A legfontosabb következtetések

1. **Az ötlet ütközik a meglévő megoldásokkal.** A kutatás szerint az ElevenReader már most felolvas bármilyen PDF/EPUB/DOCX tartalmat, **magyarul is**, bőséges ingyenes alapverzióval. Ez az "any content" ötlet közvetlen versenytársa. A megkülönböztetésnek máshol kell lennie (lásd 3. pont).
2. **A hazai katalógus-előfizetések (Voiz 5 990 Ft, Voxa 4 990 Ft) korlátlan hallgatást adnak, mert előre elkészített tartalmat szolgálnak ki.** Mi igény szerint generálunk, ahol minden óra hang pénzbe kerül. Ezért **"korlátlan" csomagot nem tudunk kínálni.**
3. **Az előre gyártott, sokaknak kiszolgált tartalom (cache) a fenntartható modell.** Ahol egy könyvet egyszer gyártunk le, és sokan hallgatják, ott a hallgatás költsége csak CDN (~$0,01–0,02). Ez teszi lehetővé a Voxa-szintű havidíjat.
4. **Magyar piaci rés:** a kutatás szerint a kis kiadók és a szakirodalom a stúdióköltség miatt kimarad a hangoskönyvekből, a Google/Apple ingyenes AI-narrációja pedig nem tud magyarul. Ez B2B bevételi lehetőség pozitív árréssel.

## 2. Árazás: mit lehet eladni a költségeinkből?

### 2.1 Mennyi az az ár, ami fedezi a költséget?
Az eladási ár bruttó óránként, ha a nettó bevétel (áfa és jutalék után) kétszerese az önköltségnek (50% árrés), illetve ha csak a költségünket fedezi (0%).

| Modell | Önköltség/óra | Web, 50% árrés | Google Play, 50% árrés | Web, 0% árrés (nullszaldó) |
|---|---|---|---|---|
| Standard/WaveNet | $0,30 | ~$0,79 ≈ **275 Ft/óra** | ~$0,90 ≈ 315 Ft | ~140 Ft |
| Gemini 2.5 Flash TTS | $0,99 | ~$2,59 ≈ **910 Ft/óra** | ~$2,96 ≈ 1 035 Ft | ~455 Ft |
| Chirp 3 HD | $1,74 | ~$4,56 ≈ **1 600 Ft/óra** | ~$5,20 ≈ 1 820 Ft | ~800 Ft |

Egy 9 órás könyv ennek alapján: Flash ~8 200 Ft, Chirp ~14 400 Ft (50% árrés, web). Ez a magyar piacon a darabonként vásárolt hangoskönyv (1 390–9 999 Ft) felső sávja, vagy afölött.

### 2.2 Mennyi hang fér bele egy havidíjba? (50% árrés, web, ingyenes keret nélkül)
| Havidíj | Flash óra/hó | Chirp óra/hó | Standard óra/hó |
|---|---|---|---|
| 1 990 Ft | ~2,2 | ~1,3 | ~7 |
| 2 990 Ft | ~3,3 | ~1,9 | ~11 |
| 4 990 Ft (Voxa) | ~5,5 | ~3,1 | ~18 |
| 5 990 Ft (Voiz) | ~6,6 | ~3,8 | ~22 |
| 9 990 Ft | ~11 | ~6,3 | ~36 |

**Összehasonlítás a versenytársakkal:** a Voiz/Voxa ugyanezért a pénzért korlátlan hallgatást ad. A napi 2–3 órás hallgatónk (~75 óra/hó) nálunk ~$75–130, vagyis ~26 000–45 000 Ft önköltség. A Spotify Hangoskönyvek+ (2 190 Ft, 15 óra) a mi önköltségünkkel 15 óránál ~5 200 Ft (Flash) vagy ~9 100 Ft (Chirp) lenne, tehát ezen az áron nem versenyezhetünk igény szerinti generálással.

### 2.3 Három járható modell

| | A) Óra-kredit (használat alapú) | B) Előre gyártott tartalom, lapos előfizetés | C) Hibrid (javasolt) |
|---|---|---|---|
| Lényeg | Órát/csomagot veszel, a saját fájljaidból generálunk | Katalógus közkincsből és kiadói partnerektől, egyszer legyártva, korlátlan hallgatás | B alapcsomag + A bővítmény saját tartalomra |
| Miért működik | Az ár fedezi az óránkénti költséget | Hallgatásonkénti költség ≈ CDN, ezért lehet Voxa-szintű havidíj | A katalógus kiszámítható bevételt ad, a saját tartalom pénzt hoz |
| Kockázat | Drágának tűnik a lapos ajánlatokhoz képest | Tartalom és jogok kellenek; versenyzik a Voiz/Voxa/Spotify katalógusával | Két termék egyszerre |
| Mikor jó | Niche: saját PDF, cikk, nem létező hangoskönyv | Ha vannak kiadói partnerek | Induláskor B ne legyen, csak A + B közkincs |

**Javaslat induláshoz:** A (óra-kredit) a saját tartalomra, közkincs katalógussal kiegészítve, mert ehhez nem kellenek kiadói szerződések. Kiadói partnerekkel a B irány később jön.

### 2.4 Árlépcső-javaslat (kiinduló hipotézis, a Fázis 0 eredménye felülírhatja)

| Csomag | Ár (bruttó) | Tartalom | Megjegyzés |
|---|---|---|---|
| **Ingyenes** | 0 Ft | ~3 óra/hó "Alap" hangon + minden közkincs katalógus-cím hallgatása | az Alap hang Standard/WaveNet-szintű, ha magyarul elfogadható; költség ~$0,9/felhasználó/hó. A Chirp 1M ingyenes karaktere (~18 óra) fiókonként a teljes ingyenes használatot összesen csak ~6 felhasználónak fedezné |
| **Plusz** | ~2 990 Ft/hó | 3 óra prémium hang + 10 óra Alap hang + a teljes közkincs katalógus | az óra-keret lényegesen kisebb, mint amit a versenytársaknál "korlátlanként" kapni |
| **Pro** | ~6 990 Ft/hó | ~7 óra prémium hang + 25 óra Alap hang | |
| **Extra órák** | ~900–1 600 Ft/óra | a prémium hangtól függően | a hosszú (9 órás) könyv így 8–14 000 Ft |
| **Kiadói gyártás (B2B)** | könyvenként ~30–60 000 Ft | AI-hang + anyanyelvi utómunka + QA, kiadói jogokkal | önköltség ~$10–15 + emberi munka; a stúdióköltség (a kutatás szerint 1 200–2 800 USD/könyv ≈ 420 e–980 e Ft) töredéke |

Az ingyenes csomag értelmes, de a költsége felhasználónként a kvótával kézben tartható, csak szigorú határral.

**Fontos kapcsolat az architektúrával:** a kvóta és a használati főkönyv (rendszerterv.md, 9. fejezet) ennek a modellnek az alapja. Ezt az első verziótól kell építeni, nem utólag.

### 2.5 Fizetés
- **Web-first:** a webes előfizetés jutaléka alacsony (~3%), a Google Play ~15–30% lehet. A Voiz a kutatás szerint ezért kerüli az app-on belüli fizetést.
- **Android:** induláskor webes fizetés és belépés; a Play számlázás későbbi döntés (jutalék vs. kényelem).
- **Átláthatóság:** a kutatás a számlázási és fizetési zavarokat a versenytársak gyenge pontjaként említi; az árakat és a kvótát mindig mutassuk előre (becsült óra és költség a feldolgozás előtt).

## 3. Pozicionálás (az ütközés feloldása)

A kutatás alapján nem a "hangoskönyv-katalógussal" érdemes versenyezni, hanem azzal, amit **a meglévő megoldások nem fednek le jól**:

1. **Magyar nyelvű minőség** bármilyen tartalomra (saját PDF, EPUB, cikk). Ezt az ElevenReader magyarul "tudja", de a minőségét és a kiejtést **a Fázis 0 tesztben közvetlenül össze kell mérni**; ha a Chirp/Gemini magyarban nem jobb, ez a megkülönböztetés nem tartható.
2. **Kétnyelvű (HU + EN) olvasás**: ugyanabban a dokumentumban nyelvváltás, tanulóknak. (A Voxa kétnyelvű katalógust kínál, de nem saját tartalmat.)
3. **Akadálymentesítés és tanulás:** szöveg-hang szinkron, diszlexia/ADHD barát kiemelés, tanulási jegyzetek. Az MVGYOSZ/MEK kínálata ingyenes, de nem a "bármilyen dokumentum" esetet fedi.
4. **Stabilitás és fizetési átláthatóság** (a kutatás szerint ezek a Bookline Reader és a Voiz gyenge pontjai).
5. **B2B:** kis kiadók és szakirodalom AI-hibrid gyártása, mert a költség- és nyelvi hiány valós.

## 4. Funkciólista

Jelölés: **MVP** = első kiadás, **V2** = a következő, **Később**.

### Lejátszó és könyvtár
| Funkció | Szint | Forrás/indok |
|---|---|---|
| Lejátszás, sebességállítás (0,75–2x), 15/30 mp ugrás | MVP | alap elvárás |
| Fejezetlista, haladás és szinkron eszközök között | MVP | alap |
| Alvásidőzítő | MVP | Voxa/Voiz is kínálja, a kutatás szerint használt |
| Könyvjelző, jegyzet | V2 | a kutatás szerint a visszakeresés a gyenge pont |
| Offline letöltés | V2 (Android: Fázis 3) | Voiz, Voxa, Spotify mind tudja |
| Háttérlejátszás, zárolt képernyő vezérlés | MVP web / V2 Android | multitasking hallgatók (autó, sport, házimunka) |

### Tartalom
| Funkció | Szint | Forrás/indok |
|---|---|---|
| EPUB, URL, majd PDF feltöltés | MVP (EPUB, URL) / V2 (PDF) | a Bookline Reader is importál epub/pdf-et; az ElevenReader is |
| Fejezet-szintű, igény szerinti gyártás és előretekintés | MVP | költségvédelem |
| Közkincs katalógus (megosztott cache) | V2 | ingyenes csomag értéke, alacsony költség |
| Hangprofil (hang kiválasztása), kiejtés-szótár | V2 | magyar nevek, idegen szavak |
| Többszereplős felolvasás (párbeszéd külön hangon) | Később | a Voxa hangjátékai és az ElevenReader Character Voices mutatják az igényt; drágább és bonyolultabb |
| AI összefoglaló / podcast-összefoglaló | Később | az ElevenReader kínálja; külön token- és hangköltség |

### Tanulás és akadálymentesítés
| Funkció | Szint | Forrás/indok |
|---|---|---|
| Mondatkövetés (szöveg és hang szinkron) | V2 | a Spotify Page Map és az ElevenReader igazolta az igényt |
| Diszlexia/ADHD-barát megjelenítés (betűtípus, kiemelés) | V2 | a kutatás szerint erős réspiac |
| Kétnyelvű (HU/EN) mód, szó szintű fordítás | Később | tanulók |
| Billentyűzet- és képernyőolvasó-kompatibilis webes felület | MVP | WCAG alap, MVGYOSZ-célcsoport |

### Üzleti funkciók
| Funkció | Szint | Forrás/indok |
|---|---|---|
| Fiók, kvóta- és költségkijelzés, előzetes becslés | MVP | az árazás alapja |
| Csomagok, webes fizetés | V2 | |
| Családi profilok, gyerekzár, megosztható órakeret | Később | a Spotify nem engedi megosztani a 15 órát, a kutatás szerint ez rés |
| Kiadói/B2B felület (feltöltés, minőségellenőrzés, export) | Később | magyar kiadók |
| Terjesztési export más platformokra (Spotify, "digitális hang" jelölés) | Később | a kutatás szerint AI-narráció jelöléssel fogadható |

## 5. Mit kell a Fázis 0 modellteszthez hozzátenni?

- **Közvetlen mérce:** az ElevenReader (és ha lehet, ElevenLabs) magyar hangja ugyanazokkal a tesztszövegekkel, mert ez az igazi konkurens, nem a Voiz.
- **Alap hang minősége:** a Standard/WaveNet vagy Neural2 hang magyarul elfogadható-e ingyenes szintnek (mert az árazás ezen áll vagy bukik).
- **Teljes költség/óra**, a nem-TTS résszel együtt, hogy a 2.1 táblázat bemenete mért legyen.
- **Hallgatói minta:** megkérdezni a célcsoportot (5–10 fő), mennyit fizetne óránként/könyvenként azért, hogy saját dokumentum megszólaljon magyarul.

## 6. Nyitott kérdések az üzleti irányhoz

1. Fogyasztói termék (A/B/C modell) vagy kiadói B2B szolgáltatás az első fókusz? A B2B pozitív árrést és kisebb kockázatot hoz, de lassabb értékesítés.
2. Elfogadható-e a "nem korlátlan, óra-keretes" csomag a célcsoportnak? (Ezt a hallgatói mintával kell tesztelni.)
3. Mi a célnyelv-arány (magyar vs. angol)? Az angol jobb minőségű és olcsóbb modellekkel is kiszolgálható, és ott az ElevenReader/Speechify versenye is erősebb.
4. Vállalunk-e közkincs katalógust (megosztott cache), és ki szerkeszti/ellenőrzi a minőségét?

## 7. Mit nem tudunk (nem ellenőrzött adatok)

- A piackutatás számai (előfizetőszám, címszám, a Spotify magyarországi indulása és ára, a Voxa-beruházás) szolgáltatói közlésen vagy másodlagos forráson alapulnak.
- Az árfolyam, az áfa-kezelés, a jutalékok és a nem-TTS költségek feltételezések.
- Az ElevenReader magyar hangminősége és ára nincs mérve; a versenytárs-értékelés a kutatás állítására épül.
