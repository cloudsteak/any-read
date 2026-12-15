# Any-Read – rendszerterv

Állapot: 2026-12-14, tervezési fázis (kód nincs). Kapcsolódó dokumentum: [terv.md](terv.md) (vélemény, modellek, költségek).
A diagramok Mermaid formátumúak (GitHubon és a legtöbb markdown nézegetőben megjelennek).

## 1. Tervezési alapelvek

A költségelemzés (terv.md, 5. fejezet) alapján a TTS a költség ~95%-a, ezért az architektúra ezt védi:

1. **Egyszer gyártunk, sokszor hallgatunk.** Minden hangszegmens tartalom-hash alapján cache-elt, és idempotensen készül.
2. **Lazy és előretekintő generálás.** Csak azt gyártjuk le, amit hallgatnak, plusz néhány fejezetet előre.
3. **Modellfüggetlen TTS-réteg.** A Chirp, a Gemini és bármi későbbi cserélhető adapter mögött van, ár- és minőségalapú útválasztással.
4. **Minden költségpont mérve.** Minden szintézis bekerül a használati főkönyvbe (usage ledger), kvótával és költségplafonnal.
5. **Minőségkapu.** A legyártott hangot automatikusan ellenőrizzük, mielőtt a felhasználó hallja.
6. **Webes kliens először, Android ugyanarra az API-ra.** A kliens vékony, az üzleti logika a szerveren van.
7. **Adatvédelem alapból.** A feltöltött tartalom privát, EU régióban, a felhasználó törölheti.

## 2. Rendszerkontextus

```mermaid
flowchart LR
    U["Felhasználó<br/>web / Android"] --> APP["Any-Read"]
    APP --> W["Webes tartalom<br/>(URL-ek)"]
    APP --> TTS["Google Cloud TTS<br/>Chirp 3 HD"]
    APP --> GEM["Vertex AI<br/>Gemini TTS és Flash"]
    APP --> STT["Google Cloud STT<br/>(minőségellenőrzés)"]
    APP --> OCR["Document AI<br/>(szkennelt PDF)"]
    APP --> PAY["Fizetési szolgáltató<br/>(később)"]
```

## 3. Komponensek (GCP)

```mermaid
flowchart TB
    subgraph Kliens
        PWA["Webes PWA<br/>lejátszó, könyvtár"]
        AND["Android<br/>PWA/TWA, később natív"]
    end

    CDN["Cloud CDN + Load Balancer"]
    PWA --> CDN
    AND --> CDN

    subgraph Szerver["Cloud Run"]
        API["API szolgáltatás<br/>auth, könyvtár, haladás, kvóta"]
        ING["Ingestion worker<br/>PDF, EPUB, URL feldolgozás"]
        TXT["Text pipeline worker<br/>tisztítás, nyelv, normalizálás, chunkolás"]
        ORCH["TTS orchestrator<br/>útválasztás, cache, újrapróbálás"]
        POST["Audio post-processing<br/>ffmpeg: normalizálás, összefűzés, kódolás"]
        QA["QA worker<br/>STT visszaolvasás, WER"]
    end

    CDN --> API
    API --> Q["Pub/Sub + Cloud Tasks<br/>feladatsorok"]
    Q --> ING
    Q --> TXT
    Q --> ORCH
    Q --> POST
    Q --> QA

    AUTH["Identity Platform / Firebase Auth"] --- API
    API --> FS[("Firestore<br/>metaadat, állapot, főkönyv")]
    ING --> GCS[("Cloud Storage<br/>forrás, szöveg, hang")]
    TXT --> GCS
    ORCH --> GCS
    POST --> GCS
    CDN --> GCS

    ORCH --> P1["Adapter: Cloud TTS Chirp 3 HD"]
    ORCH --> P2["Adapter: Gemini TTS (Vertex AI)"]
    TXT --> LLM["Gemini Flash<br/>annotáció (opcionális)"]
    ING --> OCRS["Document AI OCR"]
    QA --> STTS["Cloud STT"]

    MON["Cloud Logging, Monitoring, Error Reporting"] -.-> Szerver
```

### Komponensek felelőssége

| Komponens | Feladat | Megjegyzés |
|---|---|---|
| **PWA kliens** | feltöltés/URL beküldés, könyvtár, lejátszó (MediaSession), haladás, mondatkövetés | SvelteKit vagy Next.js; offline a Service Workerrel |
| **Android** | 1. lépés: PWA/TWA csomag; 2. lépés: natív Media3 lejátszó, ha a háttérlejátszás/offline igényli | ugyanaz az API |
| **API** | auth, CRUD, jelölések, haladás, kvóta ellenőrzés, aláírt URL-ek kiadása | állapotmentes, Cloud Run; Python (FastAPI) |
| **Ingestion** | formátum felismerés, szöveg és szerkezet kinyerése | PyMuPDF/pdfplumber, ebooklib, trafilatura; szkennelt PDF > Document AI |
| **Text pipeline** | tisztítás, nyelvdetektálás, normalizálás, fejezet/chunk bontás, opcionális LLM-annotáció | a kimenet a TTS bemenete: szegmenslista |
| **TTS orchestrator** | cache keresés, szolgáltató kiválasztás, szintézis, újrapróbálás, költség naplózás | itt van a "modellfüggetlenség" |
| **Post-processing** | szünetek, hangerő-normalizálás, szegmensek összefűzése, Opus/AAC | ffmpeg konténerben |
| **QA** | STT visszaolvasás, WER küszöb, hibás szegmens újragenerálása | hibás szegmens ≠ egész fejezet újra |
| **Firestore** | felhasználó, dokumentum, fejezet, szegmens, feladat, használati főkönyv | |
| **Cloud Storage** | nyers forrás, tisztított szöveg, hangszegmensek, kész fejezethang | életciklus-szabályokkal |

## 4. Fő adatfolyam: feltöltéstől a hallgatásig

```mermaid
sequenceDiagram
    actor F as Felhasználó
    participant K as Kliens
    participant A as API
    participant Q as Feladatsor
    participant I as Ingestion + Text pipeline
    participant O as TTS orchestrator
    participant T as TTS szolgáltató
    participant S as Cloud Storage

    F->>K: PDF / EPUB / URL
    K->>A: feltöltés kérés
    A->>S: aláírt URL, a kliens közvetlenül tölt fel
    A->>Q: Document létrehozva
    Q->>I: feldolgozás
    I->>S: tisztított szöveg, fejezetek, szegmensek
    I->>A: állapot: szöveg kész, fejezetlista, becsült költség
    F->>K: lejátszás indítása (1. fejezet)
    K->>A: fejezet kérés
    A->>A: kvóta és költségplafon ellenőrzés
    A->>Q: szintézis feladat (1. fejezet + előretekintés)
    Q->>O: szegmensek
    O->>S: cache találat?
    O->>T: hiányzó szegmensek szintézise
    T-->>O: hang
    O->>S: szegmenshang mentése
    O->>Q: post-processing, QA
    Q->>A: fejezet kész
    A->>K: HLS/Opus URL (aláírt, CDN)
    K->>F: lejátszás, közben a következő fejezet készül
```

**Előretekintés:** lejátszás közben a rendszer a következő 1–2 fejezetet már gyártja, így nincs várakozás a fejezethatáron. Az első fejezetet szegmensenként, folyamatosan szolgáljuk ki (streaming), hogy az indulási idő másodpercekben mérhető legyen.

## 5. Feldolgozási állapotgép (fejezet szinten)

```mermaid
stateDiagram-v2
    [*] --> Feltoltve
    Feltoltve --> Szoveg_kinyerve
    Szoveg_kinyerve --> Szegmentalt
    Szegmentalt --> Varakozik: igény vagy előretekintés
    Varakozik --> Szintezis
    Szintezis --> Utofeldolgozas
    Utofeldolgozas --> Minosegellenorzes
    Minosegellenorzes --> Kesz
    Minosegellenorzes --> Szintezis: hibás szegmens újragenerálás
    Szintezis --> Hiba: ismételt hiba
    Hiba --> Varakozik: kézi/automatikus újrapróbálás
    Kesz --> [*]
```

## 6. Adatmodell (Firestore, vázlat)

| Entitás | Fő mezők |
|---|---|
| **User** | id, csomag, havi kvóta (óra), felhasznált óra, alapértelmezett hang, nyelvi beállítások |
| **Document** | id, userId, forrás típus (pdf/epub/url), cím, nyelv(ek), állapot, becsült karakter/óra, létrehozva |
| **Chapter** | id, documentId, sorszám, cím, karakterszám, állapot, hossz (mp), audio hivatkozás |
| **Segment** | id, chapterId, sorszám, szöveg-hash, nyelv, szöveg hivatkozás, időbélyeg (mp-ben a fejezeten belül) |
| **AudioAsset** | cacheKey = hash(szöveg + nyelv + hang + modell + pipeline-verzió + stílus), storage útvonal, hossz, QA eredmény (WER) |
| **Job** | id, típus, bemenet hivatkozás, állapot, próbálkozások, hiba |
| **VoiceProfile** | id, szolgáltató, modell, hangnév, nyelv, stílus-prompt, szint (alap/prémium) |
| **PronunciationEntry** | userId vagy globális, kifejezés, kiejtés (IPA/átírás), nyelv |
| **UsageLedger** | userId, időpont, szolgáltató, modell, karakter/token, hang-másodperc, becsült költség, cacheKey |
| **Progress** | userId, documentId, fejezet, offset (mp), frissítve |

A **cacheKey** biztosítja a megosztott cache-t: ha két felhasználó ugyanazt a közkincs szöveget kéri ugyanazzal a hanggal és modellel, a második nulla TTS-költséggel kapja meg. Privát (feltöltött) tartalomnál a cache felhasználónként elkülönül.

## 7. TTS szolgáltató-absztrakció

Közös interfész, szolgáltatónként egy adapter:

- `synthesize(szöveg, nyelv, hang, stílus) > hang + hossz`
- `capabilities()`: támogatott nyelvek, max bemenet (karakter/token), SSML támogatás, stílus-prompt támogatás, streaming, ár (karakter vagy token)
- `estimateCost(szöveg)`: a főkönyvhöz és az előzetes költségbecsléshez

**Útválasztási szabályok (konfigurálható, nem kódolt):**
1. Nyelv + csomag szintje > jelölt modellek listája (a Fázis 0 eredménye tölti fel).
2. Nem támogatott nyelv/hossz > következő jelölt.
3. Szolgáltatói hiba, kvóta vagy túl lassú válasz > tartalék (fallback) modell.
4. A bejövő szegmens mérete mindig a modell limitje alatt marad; a darabolás az orchestratorban történik.

**Konzisztencia hosszú szövegnél:** minden szegmens ugyanazt a hangot és stílus-promptot kapja, a Gemini esetén az előző szegmens utolsó mondatát is kontextusként. Erről a Fázis 0 teszt dönt (10 perces folyamatos minta).

## 8. Lejátszás és kliens

- **Formátum:** fejezetenként Opus (~32 kbps) vagy AAC, szegmentált (HLS vagy tartományos letöltés), CDN-ről, aláírt URL-lel.
- **Mondatkövetés:** minden szegmens hossza ismert (a szintézis eredményéből), ebből számolt időbélyegekkel a szöveg kiemelhető a lejátszással szinkronban.
- **Sebesség:** lejátszási sebesség a kliensben (1x–2x), a hang továbbra is 1x-en készül.
- **Haladás:** mp-pontos pozíció szinkron az API-n át, eszközök között is.
- **Offline:** letöltött fejezetek Service Workerben (web) / helyi tárban (Android). A letöltés csak már legyártott fejezetre lehetséges.
- **Android:** a PWA/TWA a háttérlejátszást korlátozottan tudja; ha ez nem elég, natív Media3 lejátszó ugyanazzal az API-val és formátummal.

## 9. Kvóta, költségvédelem, számlázás

- **Használati főkönyv:** minden szintézis sora költséggel; a felhasználó havi felhasznált óráját ebből számoljuk.
- **Kvóta a feladat indítása előtt:** a becsült költség (karakterszám × modell ára) alapján, hogy a felhasználó lássa, mi fog történni, és ne generáljunk fel nem használható hangot.
- **Költségplafonok:** felhasználónkénti, napi és globális; túllépésnél a feladat várakozik vagy elutasít.
- **Dedup:** cacheKey találat nem számít fogyasztásnak a szolgáltatónál, de megjelenhet a felhasználó oldali elszámolásban (döntés kérdése).
- **Számlázás:** fázis 4-ben, fizetési szolgáltatóval; az adatmodell eleve tartalmazza a csomag/kvóta mezőket.

## 10. Biztonság és adatvédelem

- Feltöltött tartalom privát; tárolás EU régióban (a Cloud TTS Chirp 3 HD EU régióban elérhető; a Gemini TTS régiós elérhetősége **ellenőrizendő**).
- Aláírt, lejáró URL-ek minden fájlhoz; a bucketek nem nyilvánosak.
- Szolgáltatásfiókok minimális jogosultsággal, szolgáltatásonként külön.
- Törlés: a felhasználó dokumentumának törlése törli a forrást, szöveget, a privát hangot és az indexet is.
- Szerzői jog: csak a felhasználó saját tartalmából generálunk; nincs publikus katalógus (kivéve közkincs), DRM-es fájlokat nem dolgozunk fel.
- Kérések korlátozása (rate limit) és méretkorlát a feltöltéseken; URL beolvasásnál SSRF védelem (belső címek tiltása).

## 11. Skálázás, megbízhatóság, üzemeltetés

- **Cloud Run** automatikus skálázással; a workerek párhuzamossága a TTS szolgáltatói kvótához igazítva (a Cloud TTS és a Vertex kvótákat előre kérni kell).
- **Feladatok idempotensek** (cacheKey), újrapróbálás exponenciális visszalépéssel, ismételt hibánál dead-letter és riasztás.
- **Megfigyelhetőség:** metrikák: szintézis késleltetés, hibaarány, WER, cache-találati arány, költség/óra, sorhossz; naplók és Error Reporting.
- **Környezetek:** dev, staging, prod; infrastruktúra kódként (Terraform), CI/CD (Cloud Build vagy GitHub Actions).
- **Költségriasztás:** GCP Budget alert + a saját főkönyvből számolt napi összeg.

## 12. Technológiai javaslat (módosítható)

| Terület | Javaslat | Miért |
|---|---|---|
| Backend | Python (FastAPI) | PDF/EPUB/OCR/ffmpeg ökoszisztéma |
| Frontend | SvelteKit vagy Next.js, PWA | gyors, egy kódbázis web + Android csomag |
| Auth | Identity Platform / Firebase Auth | kész, Google/e-mail belépés |
| DB | Firestore | rugalmas séma, egyszerű üzemeltetés; relációs igény esetén Cloud SQL |
| Sor | Pub/Sub + Cloud Tasks | szétválasztott lépések, újrapróbálás |
| Hang | ffmpeg, Opus | kis méret, beszédre jó |
| IaC | Terraform | reprodukálható környezetek |

## 13. Nyitott architektúra-döntések

1. **Firestore vagy Cloud SQL?** A kvóta- és főkönyvi lekérdezések relációsabbak; kis méretnél Firestore elég.
2. **HLS vagy egyszerű tartományos Opus fájl?** A HLS jobb folyamatos indításra, a fájl egyszerűbb és offline-barátabb. Javaslat: fájl + tartományos kérés, HLS csak ha a mérések indokolják.
3. **Gemini kontextus-átvitel szegmensek közt** (hangkonzisztencia): a Fázis 0-ban dől el.
4. **Megosztott cache jogi kezelése** a közkincs és a privát tartalom elválasztásával.
5. **Egy régió (europe-west) vagy több?** Késleltetés és adatvédelem szempontjából egy EU régió elég az induláshoz.
6. **Natív Android mikor?** A PWA háttérlejátszási tesztje alapján (Fázis 3).

## 14. Megvalósítási sorrend (az architektúra szerint)

1. Fázis 0: modellteszt, TTS adapter interfész (itt még csak szkriptek).
2. Fázis 1: Ingestion (EPUB, URL) > Text pipeline > Orchestrator > Storage > egyszerű lejátszó. Végponttól végpontig működő "vékony szelet".
3. Fázis 2: PDF/OCR, QA kapu, kvóta és főkönyv, auth.
4. Fázis 3: Android, offline, előretekintés finomhangolása.
5. Fázis 4: prémium modell, kiejtés-szótár, számlázás.
