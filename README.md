# x-digest 📰

**Daily X/Twitter timeline digest** — fetch, filter, and summarize your timeline.

No más scroll infinito. Cada mañana recibes un resumen en Telegram con lo más relevante de tu timeline, filtrado por tus intereses reales: tecnología, salud, negocios, ciencia. Sin política, sin ruido.

## 🧠 Cómo funciona

```
Timeline de X (100 tweets)
    │
    ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Fetcher     │ →  │  Pre-filter  │ →  │  Scorer      │ →  │  LLM Digest  │
│  (xurl CLI)  │    │  (keywords)  │    │  (engagement)│    │  (Hermes)    │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
                                                                    │
                                                    Telegram ◄──────┘
```

1. **Fetcher**: `xurl timeline -n 100` extrae los tweets de tu timeline
2. **Pre-filter**: Descarta política, famosos, y contenido no deseado con keywords
3. **Scorer**: Puntúa cada tweet por engagement (likes, RTs, replies...)
4. **LLM Digest**: Hermes Agent clasifica, filtra, y genera el resumen en español
5. **Delivery**: Recibes el digest en Telegram cada mañana

## 📦 Instalación

### 1. Clonar

```bash
git clone https://github.com/manurode/x-digest.git
cd x-digest
```

### 2. Dependencias

```bash
pip install pyyaml  # Solo si quieres YAML (opcional, tiene fallback)
```

### 2. Instalar y autenticar xurl

```bash
# Instalar
curl -fsSL https://raw.githubusercontent.com/xdevplatform/xurl/main/install.sh | bash

# Configurar app en X Developer Portal:
# https://developer.x.com/en/portal/dashboard
# → Create App → Web App / Automated App
# → Redirect URI: http://localhost:8080/callback

# Autenticar
export PATH="$HOME/.local/bin:$PATH"
xurl auth apps add my-app --client-id TU_CLIENT_ID --client-secret TU_CLIENT_SECRET
xurl auth oauth2 --app my-app TU_USERNAME
xurl auth default my-app

# Verificar
xurl whoami
```

### 3. Configurar intereses

Edita `config.yaml` para ajustar los tópicos que te interesan:

```yaml
topics:
  include:
    - tech
    - health
    - business
    - science
  exclude:
    - politics
    - celebrity
```

### 4. Ejecutar manualmente

```bash
python -m src.pipeline -n 50 -m 15
```

## ⏰ Cron Job (Hermes Agent)

El cron job diario se configura automáticamente en Hermes.

Si necesitas recrearlo manualmente:

```bash
hermes cron create "0 7 * * *" --name "X Daily Digest" --workdir /opt/data/x-digest
```

## 🏗️ Estructura

```
x-digest/
├── config.yaml          # Preferencias de tópicos
├── src/
│   ├── fetcher.py       # Obtiene timeline vía xurl CLI
│   ├── prefilter.py     # Clasificación por keywords
│   └── pipeline.py      # Orquestador (fetch → filter → score → output)
├── scripts/
│   └── daily_digest.sh  # Wrapper para cron
└── tests/
    └── test_pipeline.py
```

## 🔧 Solución de problemas

| Problema | Solución |
|----------|----------|
| `xurl not found` | `export PATH="$HOME/.local/bin:$PATH"` |
| `auth error` | Re-autentica: `xurl auth oauth2 --app my-app TU_USERNAME` |
| `rate limited` | X API tiene límites. Espera 15 min o reduce `tweet_count` |
| Docker: no browser | Ejecuta la autenticación en tu WSL y copia `~/.xurl` al contenedor |

## 📄 Licencia

MIT
