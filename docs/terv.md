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

### 5.1 Feltevések
- Egy "átlagkönyv": 80 000 szó ≈ **500 000 karakter** (magyarnál ~560 000) ≈ **9 óra** hang (150 szó/perc).
- Gemini: 9 óra = 32 400 mp × 25 = **810 000 audio token**; bemenet ≈ 150–200 000 szövegtoken.

### 5.2 TTS-költség / könyv (egyszeri, cache-elve)
| Modell | Számítás | Költség/könyv | Költség/óra hang |
|---|---|---|---|
| Chirp 3 HD | 0,5 M kar. × $30 | **~$15** (HU ~$17) | ~$1,7 |
| Gemini 2.5 Flash TTS | 0,81 M × $10 + 0,2 M × $0,5 | **~$8,2** | ~$0,9 |
| Gemini 2.5 Pro TTS | 0,81 M × $20 + 0,2 M × $1 | **~$16,4** | ~$1,8 |
| Gemini 3.x Flash (2026-ig) | 0,81 M × $9 + bemenet | ~$7,4 | ~$0,8 |
| Gemini 3.x Flash (2027-től, ha $18) | 0,81 M × $18 + bemenet | ~$14,7 | ~$1,6 |

Ma 2026. 12. 14. van, a preview-kedvezmény hetek múlva lejár: **a tervezést a 2027-es árakkal kell végezni.**

### 5.3 Egyéb változó költség / könyv (becslés)
- LLM előfeldolgozás (Gemini Flash, ~0,2–0,4 M token): ~$0,2–0,6 (ár nem verifikált).
- Szkennelt PDF OCR (Document AI): oldalanként ~$1,5/1000 oldal nagyságrend → 300 oldal ≈ $0,5 (ellenőrizendő).
- Tárolás: Opus ~32 kbps → ~130 MB/könyv, ~$0,003/hó. Elhanyagolható.
- Kiszolgálás (CDN/egress): ~$0,01–0,02 egy teljes végighallgatás. Kicsi, de ez skálázódik a hallgatással, nem a gyártással.

### 5.4 Infra / hó (Cloud Run, Firestore, Storage, CDN, Pub/Sub, Auth)
| Szint | Új könyv/hó | Infra (becslés) | TTS (Chirp, ~$15) | TTS (Gemini Flash, ~$8–15) |
|---|---|---|---|---|
| MVP/béta | 50 | $30–80 | ~$750 | ~$400–750 |
| Kis indulás | 500 | $100–250 | ~$7 500 | ~$4 000–7 500 |
| Növekedés | 5 000 | $600–1 500 | ~$75 000 | ~$40 000–75 000 |

**Fő következtetés:** az infra másodlagos, a TTS dominál (>90%). A termék gazdaságosságát a cache-hit arány, az ingyenes kvóta és az árazási modell dönti el:
- Ár/óra hang önköltség ≈ $1–2 → az előfizetésnek (pl. havi 10 óra/fő = $10–20 költség) ezt fedeznie kell; ingyenes szint csak kis kvótával (pl. 1 fejezet/hó vagy a Chirp havi ingyenes 1M karaktere).
- Optimalizálás: fejezet-szintű igény szerinti (lazy) generálás – csak azt gyártjuk le, amit hallgatnak; nyilvános (public domain) tartalmak megosztott cache-e; a Chirp és a Gemini keverése (alapértelmezett olcsóbb, prémium opcionális); GCP committed use / enterprise kedvezmény egyeztetése nagyobb volumennél.

## 6. Nyitott kérdések a döntéshez
1. Üzleti modell: ingyenes + előfizetés, vagy csak saját használatra (személyes eszköz)? Ez a költségkeretet alapvetően megváltoztatja.
2. Elfogadható-e hangonként előre kiválasztott, de nem klónozott hang (igen, ez a terv), vagy kell saját hang?
3. Hány felhasználóra/mekkora könyvtárra tervezünk az első évben?
4. Szükséges-e offline (letöltés) már az első Android-verzióban?
