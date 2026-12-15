# Any-Read MVP

Egy háromrétegű alkalmazás: feltöltesz egy PDF-et, kiválasztod a nyelvet (magyar vagy angol), és az AI felolvassa. Ha újra megnyitod az oldalt, ott folytatja, ahol abbahagytad.

```
Böngésző ──(Google ID token, Authorization: Bearer)──▶ Backend (Cloud Run, FastAPI)
   ▲                                                      │      │        │
   │ statikus oldal + /config.js                          │      │        └─▶ Cloud Text-to-Speech (Chirp 3 HD)
Frontend (Cloud Run, kis Node szerver)                    │      │            vagy Vertex AI Gemini TTS
                                                          │      └─▶ Cloud Storage  (szöveg, hang; tenantonként külön prefix)
                                                          └─▶ Firestore (dokumentumok, haladás, napi használat)
```

| Réteg | Mi | Hol |
|---|---|---|
| Frontend | vanilla JS, build nélkül; `server.js` szolgálja ki és futásidőben adja a `/config.js`-t (API URL, Google kliensazonosító). Nincs nginx. | `frontend/` |
| Backend | FastAPI: token ellenőrzés, PDF > szöveg > részek, hang előállítás gyorsítótárral, haladás | `backend/` |
| Modell | Chirp 3 HD (alap), Gemini TTS Vertex AI-n (`tts_provider = "gemini"` a `config.auto.tfvars` fájlban) | `backend/app/tts/` |
| Infra | OpenTofu, GCS remote state, Workload Identity Federation (kulcs nélkül) | `infra/` |
| CI/CD | három workflow: infra, backend, frontend | `.github/workflows/` |

## Fő döntések

- **Bejelentkezés:** Google Identity Services. A böngésző Google **ID tokent** kap, és minden API-hívásban `Authorization: Bearer <token>` fejlécben küldi. A backend ellenőrzi az aláírást, a lejáratot, a kiadót és azt, hogy a token **a mi kliensazonosítónknak** szól (`aud`), és hogy az e-mail ellenőrzött. Kliens-titok nincs.
- **Multi-tenant:** minden Google-fiók külön tenant, az azonosító a token `sub` mezője. Minden adat a tenant alatt él: Firestore `tenants/<tenant>/…`, tároló `docs/<tenant>/…` és `audio/<tenant>/…`. A tároló rétegnek nincs olyan metódusa, amely tenant nélkül olvasna. Másik tenant azonosítójával lekérve a válasz mindig 404 (teszt: `backend/tests/test_tenants.py`).
- **Folytatás:** a haladás (rész és másodperc) 5 másodpercenként, szüneteltetéskor és az oldal elhagyásakor mentődik. Megnyitáskor a legutóbb hallgatott dokumentum a mentett pozícióra áll be. A böngészők hangot csak kattintás után játszanak le, ezért egy „Nyomd meg a lejátszást” üzenet vár.
- **Költségvédelem:** a regisztráció nyitott, a TTS pénzbe kerül, ezért tenantonként napi karakterkeret van (`DAILY_CHAR_LIMIT`, alap 60 000 ≈ 65 perc hang), dokumentumszám- és méretkorlát, és a legyártott hang gyorsítótárba kerül (ugyanazt a részt nem generáljuk újra).
- **Hang formátum:** MP3 (Chirp), WAV (Gemini). A hang az API-n át jön (a `<audio>` elem nem tud fejlécet küldeni), ezért a kliens `fetch`-csel tölti le blobként, és a következő részt előre betölti.

## API

Minden `/v1` hívás `Authorization: Bearer <Google ID token>` fejlécet kér.

| Hívás | Mit csinál |
|---|---|
| `GET /healthz` | életjel (nyitott) |
| `GET /v1/me` | e-mail, mai felhasználás |
| `GET /v1/documents` | könyvtár, a legutóbb hallgatott elöl |
| `POST /v1/documents` | PDF feltöltés (`file`, `language`=hu\|en, `title`) |
| `GET /v1/documents/{id}` · `DELETE` | lekérés, törlés (szöveg, hang, metaadat) |
| `GET /v1/documents/{id}/chunks/{n}` | a rész szövege |
| `GET /v1/documents/{id}/chunks/{n}/audio` | a rész hangja (első kérésre generálja, utána gyorsítótár) |
| `PUT /v1/documents/{id}/progress` | `{chunk, position_s}` mentése |

## Beüzemelés (egyszer)

A bejelentkezési parancsok, a bootstrap szkript és a hibaelhárítás részletesen: **[infra/README.md](../infra/README.md)**.

Előfeltétel: egy meglévő GCP projekt számlázással; `gcloud`, `gh`, OpenTofu 1.13.11.

1. **State bucket, service account, GitHub-kapcsolat**:
   ```
   source infra/env.sh
   ./infra/00-remote-state/gcp-any-read-tfstate.sh
   ```
   Ez létrehozza a state bucketet és az `any-read-tofu-apply` fiókot, majd futtatja a `12-oidc` szkriptet: Workload Identity pool, plan/apply fiók, a GitHub változók (`GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_PLAN_SERVICE_ACCOUNT`, `GCP_APPLY_SERVICE_ACCOUNT`, `GCP_TF_STATE_BUCKET`, `GCP_REGION`) és az `apply` GitHub environment (csak `main`).
2. **Infra:** merge `main`-re, az infra workflow magától lefut. Ez létrehozza az Artifact Registry-t, a bucketet, a Firestore adatbázist, a két Cloud Run szolgáltatást és a service accountokat. Az első revízió egy üres „hello” kép; a valódi képet a következő lépés tölti fel.
3. **Google OAuth (egyszeri, kézi, mert a Google nem ad rá API-t).** Google Cloud Console > **Google Auth platform** (régebbi nevén *APIs & Services > OAuth consent screen* és *Credentials*). Közvetlenül: `https://console.cloud.google.com/auth/overview?project=<PROJEKT_ID>`.
   1. **Overview** > *Get started*: alkalmazás neve, támogatási e-mail, **Audience: External**, kapcsolattartó e-mail, *Create*.
   2. **Audience**: egyelőre maradjon a **Testing** állapot. Ilyenkor **csak a tesztfelhasználók** tudnak bejelentkezni (legfeljebb 100 fő): add fel őket az *Audience > Test users > Add users* alatt, a saját Google-fiókodat is. Mindenki más a bejelentkezésnél elutasítást kap.
      Későbbi éles indításhoz (bárki regisztrálhat) ugyanitt a *Publish app* gomb kell, **kódot vagy konfigurációt nem kell módosítani**. A `openid`, `email`, `profile` scope-ok nem érzékenyek, ezért Google-ellenőrzés nem szükséges.
   3. **Data Access**: csak `openid`, `email`, `profile` scope. Ezek nem érzékenyek, ezért **nincs szükség Google ellenőrzésre**.
   4. **Clients** (`https://console.cloud.google.com/auth/clients?project=<PROJEKT_ID>`) > *Create client* > **Web application**. *Authorized JavaScript origins*: a frontend címe (`gcloud run services describe any-read-frontend --region "$REGION" --format='value(status.url)'`). Redirect URI nem kell.
   5. A kapott **Client ID**-t (nem titok, a client secret nem kell) írd be az `infra/10-fundamentals/config.auto.tfvars` fájl `google_client_id` sorába, és merge-eld `main`-re: az infra workflow beállítja a két szolgáltatásban.
4. **Alkalmazás telepítése:** automatikus. A „Deploy backend” és a „Deploy frontend” workflow lefut minden sikeres infra-futás után, és minden `backend/**` vagy `frontend/**` módosításra a `main`-en. Kézzel semmit nem kell indítani.
5. **Hangmodell:** a `config.auto.tfvars` fájl `tts_provider` sora (`chirp3hd` vagy `gemini`). Költségriasztás: állíts be GCP Budget alertet a projekten.

Helyi ellenőrzés:
```
cd backend && pip install -r requirements.txt -r requirements-dev.txt && python -m pytest
cd frontend && npm test
```

## Ellenőrzött és nem ellenőrzött

**Lefutott:** a backend 36 egységtesztje (hitelesítés, tenant-elválasztás, feltöltés, gyorsítótár, napi keret, haladás, szövegdarabolás); a frontend szerver tesztjei; az OpenTofu `fmt` és `validate`; a három workflow YAML-je betölthető; egy valódi böngészős végponttól végpontig teszt (feltöltés > lejátszás > újratöltés után ugyanazon a másodpercen folytatja; másik tenant üres könyvtárat lát), a Google bejelentkezés **stubolva**, a hang generált tesztjel.

**Nem futott le, mert nincs hozzá GCP-hozzáférés ebben a környezetben:**
- Valódi Google ID token ellenőrzés, Firestore, Cloud Storage, `tofu plan/apply`, a workflow-k, a Cloud Run telepítés.
- **A Chirp 3 HD hívás.** A hangnevek (`hu-HU-Chirp3-HD-Aoede`, `en-US-Chirp3-HD-Aoede`) feltételezések: ellenőrizd a hivatalos hanglistán, és szükség esetén állítsd `VOICE_HU` / `VOICE_EN` környezeti változóval. Az MP3 kimenet és a 3000 bájtos darabméret szintén ellenőrizendő (`MAX_CHUNK_BYTES`).
- **A Gemini adapter** (`tts_provider = "gemini"` a `config.auto.tfvars` fájlban): a magyar támogatás nem igazolt.
- **Az OAuth jelenleg Testing állapotú:** csak a felvett tesztfelhasználók léphetnek be, nyitott regisztráció (bárki) még nincs. Az éles állapotra (*Publish app*) váltás a Google oldalán egy kattintás. Az alkalmazás megjelenítése `run.app` címen: ha a Google éles állapotban hitelesített domaint kér, kell egy saját domain a frontend elé (`extra_allowed_origins` változó).

## Ismert korlátok

- Csak szöveges PDF. Szkennelt oldalakhoz OCR kell (nincs).
- A Google ID token 1 órás; lejárat után újra be kell jelentkezni (nincs frissítő token). A lejátszás közben letöltött rész tovább szól.
- Ugyanazt a részt egy példányon belül csak egyszer generálja, több példány között ritkán kétszer is.
- A napi keret tenantonként van, globális plafon nincs: a nyitott regisztráció miatt tarts költségriasztást, és szükség esetén csökkentsd a `daily_char_limit` változót.
- Hangsúly és szereplők nincsenek, a szöveg tisztítása egyszerű (fejléc/lábléc, lábjegyzet kezelése nincs).
