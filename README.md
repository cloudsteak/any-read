# Any-Read

PDF-ek felolvasása magyarul és angolul, AI hanggal. Webes alkalmazás, később Android.

- **MVP:** [docs/mvp.md](docs/mvp.md) (felépítés, beüzemelés, korlátok)
- **Infra használata (bejelentkezés, beüzemelés):** [infra/README.md](infra/README.md)
- **Terv, modellek, költségek:** [docs/terv.md](docs/terv.md)
- **Rendszerterv:** [docs/rendszerterv.md](docs/rendszerterv.md)
- **Funkciók és árazás:** [docs/funkciok-es-arazas.md](docs/funkciok-es-arazas.md)

```
frontend/   web kliens (Cloud Run, nginx nélkül)
backend/    API (Cloud Run, FastAPI)
infra/      OpenTofu (remote state, WIF) és bootstrap szkriptek
.github/    infra, backend és frontend workflow
```
