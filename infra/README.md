# Infrastruktúra: használati útmutató

Ez a könyvtár mondja meg, milyen felhő-erőforrások kellenek az alkalmazáshoz (Google Cloud), és hogyan jönnek létre. A leírás lépésről lépésre vezet végig. Projektnevek, azonosítók és egyéb adatok helyett **`<MEZŐK>`** szerepelnek: ezeket a saját értékeiddel helyettesítsd. Jelszót, kulcsot vagy tokent sehol nem kell begépelni a fájlokba.

## 1. Mi ez, és mire jó?

Az infrastruktúrát **kódként** írtuk le (OpenTofu). Nem kattintgatod össze a Google Cloud felületén, hanem a kód alapján jön létre, és minden változás nyomon követhető.

| Mappa | Mire való | Mikor használod |
|---|---|---|
| `00-remote-state` | Szkript: létrehozza a tárolót, ahol az OpenTofu az „állapotát” (mit hozott már létre) tárolja, és azt a szolgáltatásfiókot, amelyként dolgozik. | **Egyszer**, az elején |
| `12-oidc` | Szkript: megengedi, hogy a GitHub Actions **kulcs nélkül** belépjen a Google Cloudba. Beállítja a GitHub változókat is. | Az előző szkript automatikusan elindítja |
| `10-fundamentals` | Az alkalmazás tényleges infrastruktúrája: a két Cloud Run szolgáltatás, az adatbázis, a tároló, a jogosultságok. | Minden infrastruktúra-változtatásnál (általában automatikusan) |

Amit az `10-fundamentals` létrehoz:

- **Artifact Registry:** ide kerülnek a Docker image-ek (backend, frontend).
- **Két Cloud Run szolgáltatás:** `backend` és `frontend`.
- **Firestore adatbázis:** dokumentumok adatai és a hallgatási haladás.
- **Cloud Storage tároló:** kiolvasott szövegek és a legyártott hang. Nem nyilvános.
- **Szolgáltatásfiókok:** a futó alkalmazások „személyazonossága”, minimális jogokkal, kulcs nélkül.
- **API-k bekapcsolása:** Cloud Run, Firestore, Text-to-Speech, Vertex AI stb.

Ez **nem** hozza létre a Google Cloud projektet és a számlázást, azokat előre el kell készítened.

## 2. Mit kell előre előkészíteni?

1. Egy **Google Cloud projekt**, amelyhez **számlázás van kapcsolva**. A projekt azonosítóját (nem a nevét!) a 3. pontban **egyszer** kell megadnod, onnan a `PROJECT_ID` változó viszi tovább.
2. Egy **GitHub repó**, amelybe a kód felkerült. A nevét (`<OWNER>/<REPO>`) a rendszer a git `origin` címéből olvassa ki, nem kell megadnod.
3. Olyan Google-fiók, amelynek **tulajdonosi (Owner) jogosultsága** van a projekten. Ez a legegyszerűbb, mert a szkript szolgáltatásfiókokat hoz létre és jogosultságokat oszt ki.
4. Olyan GitHub-fiók, amelynek **adminisztrátori joga** van a repón, mert a szkript GitHub-változókat és környezetet állít be.
5. A következő programok a gépeden (vagy használj olyan környezetet, ahol megvannak, például Google Cloud Shell, ahol a `gcloud` alapból telepítve van; a többit ellenőrizd):

| Program | Ellenőrzés | Telepítési útmutató |
|---|---|---|
| Google Cloud CLI (`gcloud`) | `gcloud --version` | https://cloud.google.com/sdk/docs/install |
| GitHub CLI (`gh`) | `gh --version` | https://cli.github.com |
| OpenTofu **1.13.11** | `tofu version` | https://opentofu.org/docs/intro/install |
| Git | `git --version` | https://git-scm.com |

A szkriptek **bash** nyelvűek. Windowson használj WSL-t vagy Git Bash-t, Macen és Linuxon a terminál elég.

## 3. Bejelentkezés a Google Cloudba (gcloud parancsok)

Három különböző „belépés” van, ne keverd össze őket:

| Belépés | Mire kell | Parancs |
|---|---|---|
| `gcloud` (te, kézi parancsokhoz) | a szkriptek és a `gcloud` parancsok futtatásához | `gcloud auth login` |
| Application Default Credentials (ADC) | amikor az OpenTofu a gépedről fut | `gcloud auth application-default login` |
| GitHub CLI | a GitHub változók és környezet beállításához | `gh auth login` |

### 3.1 Lépésről lépésre

```bash
# 1) Belépés a Google-fiókoddal. Megnyílik egy böngészőablak, ott jóváhagyod.
gcloud auth login

# 2) Az aktuális fiók ellenőrzése. A fiókod mellett ACTIVE jelölésnek kell lennie.
gcloud auth list

# 3) A projektek listája. Innen olvasd le a projekt azonosítóját (a PROJECT_ID oszlopból).
gcloud projects list

# 4) A projekt azonosítóját EGYSZER add meg ebben a terminálban. Innentől minden parancs
#    és szkript ebből a változóból dolgozik, nem kell többet másolgatni.
export PROJECT_ID="<PROJEKT_ID>"
gcloud config set project "$PROJECT_ID"

# 5) A többi érték (régió, GitHub repó) és az OpenTofu változói magától kitöltődnek.
#    A repó gyökeréből futtasd. Kiírja, mit állított be: nézd át.
source infra/env.sh

# 6) Ellenőrzés: eléred a projektet, és be van kapcsolva a számlázás?
gcloud projects describe "$PROJECT_ID"
gcloud billing projects describe "$PROJECT_ID"      # a billingEnabled értéke: true legyen

# 7) ADC-belépés (Application Default Credentials). Ezt használja az OpenTofu és a Google
#    kódkönyvtárak, ha a gépedről futnak. Megnyílik egy böngészőablak, ott jóváhagyod.
gcloud auth application-default login

# 8) A számlázási és kvótaprojekt beállítása az ADC-hez. Enélkül egyes API-hívások
#    a "quota project" hiányára panaszkodnak.
gcloud auth application-default set-quota-project "$PROJECT_ID"

# 9) Ellenőrzés: kapsz-e tokent az ADC-ből? (Nem ír ki titkot, csak OK-t.)
gcloud auth application-default print-access-token > /dev/null && echo "ADC rendben"

# 10) Belépés a GitHub CLI-vel. Megnyílik egy böngészőablak.
gh auth login
gh auth status
```

**Új terminálablakban** (vagy bezárás után) a változók elvesznek: nyiss egy terminált a repó gyökerében, és futtasd újra: `source infra/env.sh`. Ha a `gcloud` alapértelmezett projektje már be van állítva (4. lépés), a `PROJECT_ID`-t nem kell újra megadnod, mert az `env.sh` onnan olvassa ki. A `GITHUB_REPO` a git `origin` távoli címéből jön, ezt sem kell beírnod.

A 2. és a 6. lépésben ellenőrizd, hogy a **megfelelő fiókkal** vagy bejelentkezve. A 7. lépésben is **ugyanazzal a Google-fiókkal** lépj be, mint az 1. lépésben. Több fiók esetén a `gcloud config set account <FIÓK_EMAIL>` vált.

### 3.2 Mi az ADC, és miért kell külön?

A `gcloud auth login` csak a `gcloud` parancsot jelentkezteti be. A **programok** (köztük az OpenTofu) nem ezt használják, hanem az **ADC**-t (*Application Default Credentials*): egy külön, a gépeden tárolt belépést. Ezért kell a 7. lépés: nélküle a `tofu plan` vagy `tofu apply` hitelesítési hibával áll meg, még akkor is, ha a `gcloud` parancsok működnek.

Fontos tudnivaló a bootstrap szkript (4. pont) és az ADC kapcsolatáról:

- A szkript **szolgáltatásfiók-megszemélyesítést** (impersonation) állít be: az ADC-d ezután nem közvetlenül a te fiókodként, hanem az `any-read-tofu-apply` szolgáltatásfiókként dolgozik, a te engedélyeddel. Így az OpenTofu pontosan azokat a jogokat használja, amelyeket a szolgáltatásfióknak szántunk, és a GitHub Actions is ugyanazzal a fiókkal dolgozik.
- Ehhez a szkript, ha még nincs megszemélyesítő ADC-d, **egy újabb böngészős belépést** kér: `gcloud auth application-default login --impersonate-service-account=<SZOLGÁLTATÁSFIÓK>`. Ezt nem kell kézzel futtatnod, de ha a szkript megáll ezen, tudd, hogy ez a lépés történik.
- Ha később az ADC lejár (vagy átállítod), a megszemélyesítést bármikor visszaállítja a bootstrap szkript újrafuttatása, vagy kézzel: `gcloud auth application-default login --impersonate-service-account=any-read-tofu-apply@${PROJECT_ID}.iam.gserviceaccount.com`.
- A visszaállítás a sima, saját fiókos ADC-re: `gcloud auth application-default revoke`, majd újra a 7. lépés.

## 4. Első beüzemelés (egyszer)

### 4.1 A bootstrap szkript

A repó gyökeréből:

```bash
./infra/00-remote-state/gcp-any-read-tfstate.sh
```

Paraméter nem kell: a szkript a `PROJECT_ID`, `REGION` és `GITHUB_REPO` változókból dolgozik (3. pont, `source infra/env.sh`). Ha a `PROJECT_ID` nincs beállítva, a `gcloud` alapértelmezett projektjét használja, a repót pedig az `origin`-ból olvassa ki.

Ha mégis felül akarod írni valamelyiket, kapcsolókkal megteheted: `--project-id`, `--github-repo`, `--location` (alapérték: `europe-west1`), `--bucket-name` (alapérték: `<PROJEKT_ID>-any-read-tfstate`, a `<PROJEKT_ID>` a projekt azonosítója). A kapcsoló erősebb a változónál.

Mit csinál a szkript, sorban:

1. Ellenőrzi, hogy be vagy-e jelentkezve (ha nem, elindítja a `gcloud auth login`-t).
2. Bekapcsolja a szükséges Google API-kat.
3. Létrehozza az **állapot-tárolót** (Cloud Storage bucket): verziózott, nem nyilvános.
4. Létrehozza az `any-read-tofu-apply` szolgáltatásfiókot (ezen a néven dolgozik az OpenTofu), és megadja neki a szükséges jogokat.
5. Megengedi **neked**, hogy ezt a fiókot a nevében használd (impersonation). Ezért kérhet még egy böngészős belépést (`gcloud auth application-default login --impersonate-service-account=…`). Itt is a saját Google-fiókoddal lépj be.
6. Elindítja a `12-oidc` szkriptet, amely:
   - létrehozza a GitHub–Google **Workload Identity** kapcsolatot (kulcs nélküli belépés a GitHub Actions számára),
   - létrehozza a `plan` (csak olvas) és az `apply` (módosít) szolgáltatásfiókot,
   - beállítja a **GitHub repó változóit**,
   - létrehozza az `apply` nevű GitHub környezetet, amely **csak a `main` ágról** használható.

A végén a szkript kiírja a létrehozott azonosítókat. Ezeket nem kell elmentened, a GitHub változókba már bekerültek.

### 4.2 Mit állított be a szkript a GitHubon?

A repó *Settings → Secrets and variables → Actions → Variables* oldalán ezeknek a változóknak kell megjelenniük (az értékeket a szkript tölti ki):

| Változó | Jelentése |
|---|---|
| `GCP_PROJECT_ID` | a Google Cloud projekt azonosítója |
| `GCP_REGION` | a régió |
| `GCP_TF_STATE_BUCKET` | az állapot-tároló neve |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | a kulcs nélküli belépés kapcsolata |
| `GCP_PLAN_SERVICE_ACCOUNT` | a csak olvasó (plan) fiók |
| `GCP_APPLY_SERVICE_ACCOUNT` | a módosító (apply) fiók |

Később te adod hozzá kézzel:

| Változó | Jelentése |
|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | a Google bejelentkezés kliensazonosítója (nem titok, lásd `docs/mvp.md`) |
| `TTS_PROVIDER` | nem kötelező: `chirp3hd` (alap) vagy `gemini` |

Titkos kulcsot sehová nem kell felvenned.

## 5. Az infrastruktúra létrehozása és módosítása

### 5.1 Ajánlott út: GitHubon keresztül (automatikus)

1. Módosítás után nyiss **pull requestet** a `main` ágra. A GitHub Actions lefuttat egy **plan**-t: megmutatja, mit változtatna az infrastruktúrán, **de nem módosít semmit**. Nézd át a kimenetét.
2. Ha rendben van, **merge-eld** a `main`-be. Ekkor az **apply** lefut, és ténylegesen létrehozza vagy módosítja az erőforrásokat.
3. Az első alkalommal az Actions fülön (*Deploy Infrastructure → Run workflow*) kézzel is elindíthatod.

A workflow csak akkor indul, ha az `infra/` mappában vagy a `.github/workflows/` mappában változott valami.

### 5.2 Kézzel, a saját gépedről (hibakereséshez)

```bash
cd infra/10-fundamentals

# Egyszeri előkészítés: add meg, melyik tárolót használja az OpenTofu az állapothoz.
cp backend.hcl.example backend.hcl
# Szerkeszd a backend.hcl fájlt: a bucket értéke legyen az állapot-tároló neve
# (a projekt azonosítója + "-any-read-tfstate", ha nem adtál meg mást). Ez a fájl nincs a gitben.

tofu init -backend-config=backend.hcl

# Terv: mit fog csinálni? Nem módosít semmit.
# (A projekt és a régió a TF_VAR_project_id és TF_VAR_region változókból jön,
#  ezeket a "source infra/env.sh" állította be. Nem kell -var.)
tofu plan

# Végrehajtás: csak ha a tervet jónak találtad.
tofu apply
```

Ha az `env.sh`-t nem futtattad ebben a terminálban, a `tofu` rákérdez a `project_id` értékére, vagy hibát ad. Futtasd le (`source ../env.sh` az `infra/10-fundamentals` mappából).

További beállítások kapcsolóval: `-var="google_client_id=<KLIENS_ID>"`, `-var="tts_provider=gemini"`.

A kimeneti értékeket (például a frontend címét) így kérheted le:

```bash
tofu output
tofu output frontend_url
```

Ha az ADC-belépés lejárt vagy nem a megfelelő fiókot használja, a `tofu` hitelesítési hibát ad. Ilyenkor futtasd újra a bootstrap szkriptet (idempotens, többször is lefuttatható), vagy: `gcloud auth application-default login --impersonate-service-account=any-read-tofu-apply@${PROJECT_ID}.iam.gserviceaccount.com`.

## 6. A beüzemelés további lépései (sorrend)

1. **Infrastruktúra létrehozása** (5.1 vagy 5.2). Ekkor a két Cloud Run szolgáltatás még egy üres „hello” image-et futtat.
2. **Google bejelentkezés beállítása** (kézi lépések a Google Cloud Console-ban, lásd `docs/mvp.md` „Google OAuth” rész). A kapott kliensazonosítót add meg a `GOOGLE_OAUTH_CLIENT_ID` GitHub változóban, majd indítsd újra az infra workflow-t.
3. **Az alkalmazás telepítése:** Actions → *Deploy backend* és *Deploy frontend* → *Run workflow*. Ezek építik meg az image-eket, és állítják rá a szolgáltatásokat.
4. A frontend címe: `tofu output frontend_url`, vagy a Cloud Run oldalán a szolgáltatás URL-je.

Ettől kezdve az alkalmazás módosítása (a `backend/` vagy a `frontend/` mappa) a `main`-re kerülve automatikusan telepít.

## 7. Gyakori hibák

| Üzenet / tünet | Ok és megoldás |
|---|---|
| `Missing GitHub variable …` a workflow-ban | A bootstrap szkript nem futott le, vagy nem fejeződött be. Futtasd újra a 4.1 pontot, és ellenőrizd a változókat (4.2). |
| `The active gcloud account cannot read project …` | Rossz fiók van bejelentkezve, vagy nincs jogod a projekthez. `gcloud auth list`, `gcloud config set account <FIÓK_EMAIL>`. |
| `billingEnabled: false` | A projekthez nincs számlázás kapcsolva. Kapcsold be a Google Cloud Console Billing oldalán. |
| `Application default credentials cannot yet act as …` | A szkript most már 2 percig újrapróbálja, és kiírja a gcloud tényleges hibaüzenetét. Három gyakori ok: (1) a jogosultság még nem terjedt szét, várj pár percet, és futtasd újra; (2) az ADC böngészős belépésnél **másik Google-fiókot** választottál, mint amivel a `gcloud auth login`-t csináltad: `gcloud auth application-default revoke`, majd futtasd újra a szkriptet, és ugyanazt a fiókot válaszd; (3) az *IAM Service Account Credentials* API nincs bekapcsolva: `gcloud services enable iamcredentials.googleapis.com --project="$PROJECT_ID"`, majd futtasd újra a szkriptet. A diagnózishoz: `gcloud auth application-default print-access-token > /dev/null` kiírja a hibát. |
| `gh` hibák (`Could not create the apply environment`) | A GitHub-fiókodnak adminisztrátori joga kell a repón. Ellenőrizd: `gh auth status`. |
| `Error acquiring the state lock` | Egy másik futás fogja az állapotot, vagy egy korábbi megszakadt. Várj, majd próbáld újra. Csak akkor oldd fel kézzel (`tofu force-unlock <AZONOSÍTÓ>`), ha biztos vagy benne, hogy semmi nem fut. |
| `Policy … allUsers` / nem lehet nyilvánossá tenni a Cloud Run-t | Szervezeti szabály tiltja a nyilvános elérést. Az alkalmazás böngészőből nyilvánosan éri el a szolgáltatásokat, ehhez a szabályt a szervezet adminjával kell módosítani. |
| A bejelentkezés gombra nem történik semmi | A `GOOGLE_OAUTH_CLIENT_ID` hiányzik, vagy a frontend címe nincs felvéve az OAuth kliens „Authorized JavaScript origins” listájában. |

## 8. Törlés és költségek

- Az adatbázis **törlésvédett**, a tároló nem törölhető, amíg tartalmaz adatot. Ez szándékos. A `tofu destroy` ezért nem fut le magától, és ne is használd, amíg nem tudod pontosan, mit veszítesz.
- A Cloud Run szolgáltatások nulla példányra skálázódnak, ha nem használják őket. Az infrastruktúra állandó költsége kicsi. A hangfelolvasás díja használat szerint keletkezik. Állíts be **költségriasztást** (Google Cloud Console → Billing → Budgets & alerts), mert a regisztráció bárki számára nyitott.
