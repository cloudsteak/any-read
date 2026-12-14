# Any-Read – hangoskönyv alkalmazás: vélemény, terv, modellek, költségek

Állapot: 2026-12-14, tervezési fázis (kód nincs). A számok becslések; az "ellenőrizendő" jelölésűeket a POC elején Google-forrásból igazolni kell.

## 1. Vélemény a megoldásról

**Erősségek**
- Valós igény, és a TTS minősége 2025–26-ra elérte a "hallgatható hangoskönyv" szintet.
- A költség tartalmanként (nem hallgatásonként) keletkezik: egyszer legyártott fejezet korlátlanul újrahallgatható → cache-elhető.
- Web → PWA → Android út természetes, a backend újrahasznosítható.

**Kockázatok (fontossági sorrendben)**
1. **Magyar minőség.** Ez dönti el a projektet. A Gemini TTS indulásakor a támogatott nyelvlista nem tartalmazta a magyart; a jelenlegi állapot ellenőrizendő. A Chirp 3 HD-nál a `hu-HU` hivatalosan GA.
2. **"Mint egy valódi ember" ≠ egyetlen modell.** A hangsúlyt, párbeszédet, tempót nagyrészt az előfeldolgozás (szövegtisztítás, tagolás, kontextus) adja, nem csak a modell.
3. **LLM-alapú TTS (Gemini) kockázata:** szót kihagyhat/hozzáadhat, hosszú szövegnél a hang/hangulat elcsúszhat, a bemenet hossza korlátos. Kötelező chunkolás + automatikus ellenőrzés (ASR visszaolvasás, WER).
4. **Jog:** felhasználói feltöltés magánhasználatra kezelhető, de DRM-es epub-ot nem szabad feltörni, nyilvános megosztás/katalógus szerzői jogi kérdés. Weboldalaknál a ToS/robots figyelembe veendő. Javaslat: csak a saját felhasználó saját példányára generálunk, nincs megosztott katalógus (kivéve public domain).
5. **PDF-ek minősége:** oszlopok, lábjegyzetek, fejléc/lábléc, szkennelt oldalak → ez a második legnagyobb "rejtett" munka.
6. **Preview modellek ára/elérhetősége változik** (lásd 3. pont, 2027-es áremelés).

**Javaslat:** hibrid stratégia. Alapértelmezett: Chirp 3 HD (stabil, kiszámítható, karakteralapú ár). "Prémium/expresszív" szint: Gemini TTS, ha a magyar POC-n megfelel.

## 2. Terv

### 2.1 Architektúra (GCP)
- **Frontend:** PWA (SvelteKit vagy Next.js), lejátszó MediaSession API-val, fejezetlista, sebesség, alvásidőzítő, mondatszintű követés.
- **Backend:** Cloud Run (FastAPI/Python – a PDF/EPUB eszközök miatt), Firebase Auth, Firestore (metaadat, haladás), Cloud Storage (forrás + audio), Cloud CDN.
- **Aszinkron gyártósor:** Pub/Sub vagy Cloud Tasks + Cloud Run worker (Workflows, ha összetett lesz). Fejezetenként dolgozunk, hogy az első fejezet percek alatt hallgatható legyen.
- **Android:** 1. lépés PWA/TWA (Capacitor), háttérlejátszás és offline letöltés; 2. lépés szükség esetén natív (Kotlin/Media3) lejátszó.

### 2.2 Szövegfeldolgozó pipeline
1. **Betöltés:** PDF (PyMuPDF/pdfplumber, szkennelthez Document AI OCR), EPUB (ebooklib – a szerkezet már fejezetekre bontott), web (trafilatura/readability).
2. **Tisztítás:** fejléc/lábléc, oldalszám, lábjegyzet, elválasztás, törött sorok eltávolítása.
3. **Nyelvdetektálás** bekezdés/mondat szinten (kevert HU/EN szöveg → nyelvenként a megfelelő hang).
4. **Szövegnormalizálás:** számok, dátumok, rövidítések, magyar ragozott számok/sorszámok, római számok, idegen nevek kiejtésszótára (felhasználói/szerzői felülírás).
5. **Tagolás:** fejezet → bekezdés → mondathatáron chunk (méret a választott modell limitje szerint), előző chunk kontextusával a folytonosságért.
6. **Opcionális LLM-annotáció** (Gemini Flash): beszélő/idézet felismerés, hangulatjelzés, stílusutasítás chunkonként (Gemini TTS-hez), SSML/szünetek (Chirp-höz).
7. **Szintézis → utófeldolgozás:** hangerő-normalizálás, szünetek, összefűzés, Opus/AAC kódolás, mondat-időbélyegek.
8. **Minőségkapu:** ASR visszaolvasás (STT) → WER küszöb; hibás chunk újragenerálás.
9. **Cache:** kulcs = hash(szöveg, nyelv, hang, modell, verzió). Azonos tartalom soha nem szintetizálódik kétszer.

### 2.3 Ütemezés
| Fázis | Tartalom | Idő |
|---|---|---|
| 0 | Modell-bake-off (lásd 4. pont) | 1–2 hét |
| 1 | Pipeline + EPUB/web, egyszerű webes lejátszó | 3–4 hét |
| 2 | PDF (OCR, layout), felhasználói fiók, haladás, kvóták | 3–4 hét |
| 3 | PWA/Android csomagolás, offline, háttérlejátszás | 2–3 hét |
| 4 | Prémium hang, pronunciation szótár, számlázás | 3–4 hét |

## 3. Modellek (GCP)

| Modell | Árazás | Magyar | Megjegyzés |
|---|---|---|---|
| Standard/WaveNet | ~$4 / 1M karakter | igen | olcsó, de robotos – nem hangoskönyv |
| Neural2 | ~$16 / 1M karakter | nyelvfüggő | közepes |
| **Chirp 3: HD** | ~$30 / 1M karakter (havi 1M ingyenes) | **igen, `hu-HU` GA** | stabil, streaming, regionális (global/us/eu) |
| **Gemini 2.5 Flash/Flash-Lite TTS** | $0,50 / 1M szöveg-token be, $10 / 1M audio-token ki | **ellenőrizendő** | stílus-/hangulatvezérelhető; audio = 25 token/mp |
| **Gemini 2.5 Pro TTS** | $1 / 1M be, $20 / 1M ki | **ellenőrizendő** | jobb minőség, 2× ár |
| Gemini 3.x Flash TTS (preview) | $0,50 be + ~$9 ki **2026. 12. 31-ig**, utána a források szerint ~$1 + ~$18 | ellenőrizendő | preview, ár/SLA bizonytalan |

Források: [Cloud TTS árak](https://cloud.google.com/text-to-speech/pricing), [Vertex AI árak](https://cloud.google.com/vertex-ai/generative-ai/pricing), [Chirp 3 HD nyelvek](https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd), [harmadik fél összehasonlítás](https://www.assemblyai.com/blog/tts-api-pricing). A hivatalos oldalt közvetlenül nem tudtam letölteni, ezért a 3.x árak és a Gemini magyar támogatás **nem verifikált**.

Megjegyzés: a "GCP Enterprise agent platform" alatt a Vertex AI + Cloud TTS (Model Garden) kínálatot vettem; hogy a Model Gardenben van-e további harmadik fél TTS, a POC elején átnézendő.

## 4. Fázis 0 – modell-bake-off (a következő lépés)

- **Tesztkorpusz:** ~20 részlet HU és EN: elbeszélés, párbeszéd, számok/dátumok, idegen nevek, versek, szakszöveg, hosszú (10 perces) folyamatos rész.
- **Jelöltek:** Chirp 3 HD (több hang), Gemini 2.5 Flash TTS, 2.5 Pro TTS, Gemini 3.x Flash TTS preview. Opcionális külső viszonyítás (Azure hu-HU, ElevenLabs) csak mércének.
- **Mérőszámok:** vak hallgatási pontozás (MOS 1–5, 5+ hallgató, ebből anyanyelvi magyar), kiejtési hibák száma, WER (ASR visszaolvasás), hangkonzisztencia 10 perc alatt, késleltetés/valós idejű faktor, költség/óra.
- **Döntési kapu:** magyar minőség ≥ elfogadási küszöb → melyik modell melyik szintre kerül.

## 5. Költségszámítás

A költség három rétegből áll, ebben a sorrendben érdemes olvasni: **(A) egységár** → **(B) felhasználói profil** → **(C) fix infra** → **(D) összeg**.

### 5.0 Átváltások
- 1 óra hang ≈ 9 000 szó ≈ **55 600 karakter** (HU ~62 000).
- Gemini: 1 óra = 3 600 mp × 25 = **90 000 audio token**; a bemeneti szöveg ≈ 17–22 000 token/óra.
- Egy átlagkönyv ≈ 9 óra.

### 5.A Egységköltség: 1 óra hang előállítása (TTS, token/karakter szint)
| Modell | Számítás | **$ / óra hang** | $ / 9 órás könyv |
|---|---|---|---|
| Standard/WaveNet | 55,6 e kar. × $4/M | 0,22 | 2 |
| Neural2 | 55,6 e kar. × $16/M | 0,89 | 8 |
| **Chirp 3 HD** | 55,6 e kar. × $30/M | **1,67** | 15 |
| **Gemini 2.5 Flash TTS** | 90 e × $10/M + 20 e × $0,5/M | **0,91** | 8,2 |
| Gemini 2.5 Pro TTS | 90 e × $20/M + 20 e × $1/M | 1,82 | 16,4 |
| Gemini 3.x Flash, 2026 végéig | 90 e × $9/M + bemenet | ~0,82 | ~7,4 |
| Gemini 3.x Flash, 2027-től (ha $18) | 90 e × $18/M + bemenet | ~1,63 | ~14,7 |

Ez a termék **változó költsége**: óránként $0,9–1,8 a használt modelltől függően. Az 5.A-n kívül más költség elenyésző (5.C).

### 5.B Felhasználói profil: mennyit költ egy ember havonta (csak TTS, ÚJ legyártott hang)
A cache miatt az számít, mennyi *új* hangot gyártunk, nem a hallgatás.

| Profil | Új hang/hó | Chirp 3 HD | Gemini 2.5 Flash |
|---|---|---|---|
| Személyes, könnyű (1 könyv) | 9 óra | $15 (a havi 1M ingyenes karakterrel ~$0) | $8 |
| Személyes, rendszeres (3 könyv) | 27 óra | $45 (ingyenes keret után ~$15) | $25 |
| Aktív előfizető | 10 óra | $17 | $9 |
| Nagyfelhasználó | 30 óra | $50 | $27 |

Az ingyenes keret (1M karakter/hó ≈ 18 óra Chirp) a **számlázási fiókra** vonatkozik, nem felhasználónként: termékként összesen ~$30/hó értékű.

### 5.C Nem-TTS költség
**Változó, óránként (becslés):** LLM előfeldolgozás, OCR, tárolás, CDN: **~$0,05–0,10 / óra hang**, azaz a TTS-nek 3–10%-a. (Tárolás ~15 MB/óra Opusban; teljes végighallgatás kiszolgálása ~$0,01–0,02.)

**Fix infra havonta (Cloud Run, Firestore, Storage, Pub/Sub, Auth, domain, monitoring):**
- MVP/béta: **$30–80**
- Kis termék (~100–1000 felhasználó): $100–300
- Nagyobb (~5000+): $600–1 500

### 5.D Összeg: havi költség felhasználószám szerint
Feltevés: mindenki aktív előfizető (10 óra új hang/hó), nincs megosztott cache.

| Felhasználó | Új hang/hó | TTS (Chirp) | TTS (Gemini Flash) | Infra (fix+változó) | **Összesen (Chirp)** | **Összesen (Flash)** | **/ felhasználó (Chirp / Flash)** |
|---|---|---|---|---|---|---|---|
| 1 (személyes) | 10 óra | $17 | $9 | ~$40 | ~$57 | ~$49 | (a fix infra dominál; személyesen elég olcsóbb tárhely, ~$5–10) |
| 10 | 100 óra | $167 | $91 | ~$50 | ~$220 | ~$140 | $22 / $14 |
| 100 | 1 000 óra | $1 670 | $910 | ~$200 | ~$1 900 | ~$1 100 | $19 / $11 |
| 1 000 | 10 000 óra | $16 700 | $9 100 | ~$900 | ~$17 600 | ~$10 000 | $18 / $10 |

**Olvasat:**
- **Egységköltség: $1–2 / óra hang.** Személyes használatra ez havonta néhány tíz dollár; fix infra nélkül (egyszerű, kis hostolás) $5–10 az infra.
- **Termékként** a felhasználónkénti önköltség ~$10–20/hó (10 óra), tehát az előfizetési díj ennél magasabb legyen, vagy a kvóta kisebb.
- **A skálázás szinte lineáris**: a TTS >90%, mert az infra fix része felhígul. Az egyetlen igazi kar a $/óra: modellválasztás, cache-találat, lazy generálás, közkincs tartalom megosztott cache-e.
- A korábbi "50/500/5000 könyv/hó" táblázat ugyanez, csak könyvben kifejezve (1 könyv = 9 óra); itt már felhasználóra bontva.

### 5.E Intenzív hallgató: napi 2–3 óra (≈ 75 óra/hó, tartomány 60–90)
Feltevés: amit meghallgat, azt új tartalomként kell legyártani (nincs megosztott cache), 1x sebességű hang. Ha 1,5x sebességgel hallgat, ugyanennyi hallgatási idő 1,5× annyi legyártott hang.

**Egy felhasználó havi költsége**
| Modell | $/óra | TTS / hó (75 óra) | Tartomány (60–90 óra) | + nem-TTS (~$0,075/óra) | **Összesen / hó** |
|---|---|---|---|---|---|
| Standard/WaveNet | 0,22 | $17 | 13–20 | $6 | **~$22** |
| Neural2 | 0,89 | $67 | 53–80 | $6 | **~$72** |
| Gemini 2.5 Flash TTS | 0,91 | $68 | 55–82 | $6 | **~$74** |
| Gemini 3.x Flash (2027-es ár) | 1,63 | $122 | 98–147 | $6 | **~$128** |
| Chirp 3 HD | 1,67 | $125 | 100–150 | $6 | **~$131** |
| Gemini 2.5 Pro TTS | 1,82 | $137 | 109–164 | $6 | **~$143** |

(Az ingyenes 1M karakter/hó csak ~$30 értékű számlázási fiókonként, itt elhanyagolható.)

**Összes havi költség felhasználószám szerint** (75 óra/fő, fix infra: 1 fő ~$10, 10 fő $50, 100 fő $200, 1000 fő $900)
| Felhasználó | Hang / hó | Chirp 3 HD | Gemini 2.5 Flash | Standard |
|---|---|---|---|---|
| 1 | 75 óra | ~$135 | ~$80 | ~$30 |
| 10 | 750 óra | ~$1 360 | ~$790 | ~$270 |
| 100 | 7 500 óra | ~$13 300 | ~$7 600 | ~$2 400 |
| 1 000 | 75 000 óra | ~$131 500 | ~$74 800 | ~$23 000 |

**Következtetések**
- Ezen a használati szinten a költség **~$75–130 / felhasználó / hó** (Flash vagy Chirp). Egy fogyasztói előfizetés (tipikusan $10–20/hó) ennek töredékét hozná: **a minden-új-hang-generálás modell nem fenntartható.**
- Személyes használatra ez havi ~$75–130 magadnak. Kb. 8 könyv/hó, tehát nagyságrendileg az Audible árával egyező, de bármilyen PDF/web tartalomra.
- A TTS a költség ~95%-a, az infra mellékes.
- **Mi változtat érdemben:**
  1. Megosztott cache közkincs és népszerű tartalomra (egyszer legyártva, sok hallgató): az egyetlen módszer, ami nagyságrendet számít, de a privát feltöltésekre nem hat.
  2. Olcsóbb szint alapértelmezettnek (Standard $22 vs Chirp $131 – ha a minőség magyarul elfogadható, hogy mi az "elég jó", a Fázis 0 mondja meg).
  3. Használati korlát (óra/hó a csomagban) és/vagy kredites árazás.
  4. Saját GPU-n futtatott nyílt modell: nagy volumennél lehet nagyságrenddel olcsóbb óránként, de a magyar minőség és az üzemeltetés bizonytalan; külön vizsgálat kell (nincs adatom, nem becsültem).
  5. Volumenkedvezmény / committed use a Google-nél 1000+ felhasználónál.

## 6. Nyitott kérdések a döntéshez
1. Üzleti modell: ingyenes + előfizetés, vagy csak saját használatra (személyes eszköz)? Ez a költségkeretet alapvetően megváltoztatja.
2. Elfogadható-e hangonként előre kiválasztott, de nem klónozott hang (igen, ez a terv), vagy kell saját hang?
3. Hány felhasználóra/mekkora könyvtárra tervezünk az első évben?
4. Szükséges-e offline (letöltés) már az első Android-verzióban?
