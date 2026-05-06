"""
Pipeline principal: orquesta fetch → pre-filter → scoring → output.

Diseñado para ser ejecutado como paso previo al cron job de Hermes.
La salida es un JSON estructurado que el agente (LLM) procesa para
generar el digest final en español.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .fetcher import (
    XurlError,
    compute_engagement_score,
    fetch_timeline,
    format_tweet_for_llm,
    normalize_tweet,
)
from .prefilter import TopicClassifier, load_config, prefilter_tweets


def run_pipeline(
    tweet_count: int = 100,
    max_output: int = 30,
    config_path: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    """
    Ejecuta el pipeline completo: fetch → classify → score → output.

    Args:
        tweet_count: Tweets a obtener del timeline.
        max_output: Máximo de tweets en la salida final.
        config_path: Path al config YAML.
        output_path: Path donde guardar el JSON de salida.
                       Si es None, devuelve el dict sin guardar.

    Returns:
        Dict con el resultado del pipeline.
    """
    # Resolver config path
    if config_path is None:
        # Buscar en ubicaciones estándar
        for candidate in [
            Path("config.yaml"),
            Path(__file__).parent.parent / "config.yaml",
            Path("/opt/data/x-digest/config.yaml"),
        ]:
            if candidate.exists():
                config_path = str(candidate)
                break

    config = load_config(config_path) if config_path else {}

    # ── Step 1: Fetch ──────────────────────────────────────────────
    print(f"[pipeline] Fetching {tweet_count} tweets from timeline...")
    try:
        raw_tweets = fetch_timeline(
            tweet_count=tweet_count,
            xurl_bin=config.get("xurl", {}).get("binary_path", "xurl"),
        )
    except XurlError as e:
        error_result = {
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "help": "Asegúrate de que xurl está instalado y autenticado:\n"
                    "  1. Instala: curl -fsSL https://raw.githubusercontent.com/xdevplatform/xurl/main/install.sh | bash\n"
                    "  2. Crea app en https://developer.x.com/en/portal/dashboard\n"
                    "  3. Autentica: xurl auth oauth2 --app tu-app TU_USERNAME\n"
                    "  4. Copia ~/.xurl al contenedor si ejecutas en Docker",
        }
        if output_path:
            with open(output_path, "w") as f:
                json.dump(error_result, f, indent=2, ensure_ascii=False)
        return error_result

    print(f"[pipeline] Got {len(raw_tweets)} raw tweets.")

    # ── Step 2: Normalize ──────────────────────────────────────────
    tweets = [normalize_tweet(t, i) for i, t in enumerate(raw_tweets)]

    # ── Step 3: Pre-filter ─────────────────────────────────────────
    classifier = TopicClassifier(config)
    filtered_tweets, stats = prefilter_tweets(tweets, classifier)
    print(
        f"[pipeline] Pre-filter: {stats['kept']} kept / {stats['filtered']} filtered "
        f"(topics: {stats['by_topic']})"
    )

    # ── Step 4: Score ──────────────────────────────────────────────
    for t in filtered_tweets:
        t["_score"] = compute_engagement_score(t)

    # Sort by score descending
    filtered_tweets.sort(key=lambda t: t["_score"], reverse=True)

    # ── Step 5: Top N ──────────────────────────────────────────────
    top_tweets = filtered_tweets[:max_output]

    # ── Step 6: Format for LLM ─────────────────────────────────────
    llm_input = []
    for i, t in enumerate(top_tweets):
        llm_input.append(format_tweet_for_llm(t, rank=i))

    llm_prompt_context = "\n\n".join(llm_input)

    # ── Step 7: Build result ───────────────────────────────────────
    result = {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pipeline_stats": {
            "total_raw": len(raw_tweets),
            "prefilter_kept": stats["kept"],
            "prefilter_filtered": stats["filtered"],
            "top_n": len(top_tweets),
            "by_topic": stats["by_topic"],
        },
        "tweets": top_tweets,
        "llm_context": llm_prompt_context,
        "llm_instruction": _get_llm_instruction(),
    }

    # ── Step 8: Save ───────────────────────────────────────────────
    if output_path:
        # Save full result (tweets + context)
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"[pipeline] Output saved to {output_path}")

        # Also save just the LLM context for the cron job to read
        context_path = Path(output_path).with_suffix(".txt")
        with open(context_path, "w") as f:
            f.write(llm_prompt_context)
        print(f"[pipeline] LLM context saved to {context_path}")

    return result


def _get_llm_instruction() -> str:
    """Instrucciones para el LLM en el cron job."""
    return """Eres un asistente que genera el digest diario del timeline de X de Manu.

TAREA: Analiza los tweets proporcionados y genera un resumen diario en español.

INSTRUCCIONES:
1. **Clasifica** cada tweet por tema (tech, health, business, science, crypto, etc.)
2. **Filtra** los que NO sean relevantes: elimina política, famosos, polémicas vacías, y cualquier contenido que no encaje en los intereses de Manu (tecnología, salud, negocios, ciencia, startups, crypto)
3. **Identifica** los 5-10 tweets más impactantes (por engagement y relevancia)
4. **Agrupa** por temática
5. **Genera** el digest en español con este formato:

📰 *Tu resumen de X — {fecha en español}*

🔥 **Lo más destacado**
[Top 3-5 tweets con más impacto, cada uno con:
- Una frase resumiendo el contenido
- @autor y engagement (♥ likes, 🔁 RTs)
- Tu opinión breve si es relevante (una línea)]

📊 **Por categorías**
- 🤖 Tech: [1-2 highlights]
- 💚 Salud: [1-2 highlights]
- 💰 Negocios/Crypto: [1-2 highlights]
- 🔬 Ciencia: [1-2 highlights]

⏱️ *Este resumen te ha ahorrado ~45 min de scroll*

---
Generado por x-digest · {timestamp}
"""


def run_cli():
    """Entry point para ejecución desde CLI."""
    import argparse

    parser = argparse.ArgumentParser(
        description="x-digest: Pipeline de fetching y pre-filtrado del timeline de X"
    )
    parser.add_argument(
        "-n", "--count", type=int, default=100, help="Tweets a obtener (default: 100)"
    )
    parser.add_argument(
        "-m", "--max", type=int, default=30, help="Máximo de tweets en salida (default: 30)"
    )
    parser.add_argument(
        "-c", "--config", type=str, default=None, help="Path al config YAML"
    )
    parser.add_argument(
        "-o", "--output", type=str, default=None, help="Path para guardar JSON de salida"
    )
    parser.add_argument(
        "--context-only",
        action="store_true",
        help="Solo imprime el contexto para LLM (sin JSON)",
    )

    args = parser.parse_args()

    # Default output path
    output_path = args.output
    if output_path is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = f"/tmp/x_digest_{timestamp}.json"

    result = run_pipeline(
        tweet_count=args.count,
        max_output=args.max,
        config_path=args.config,
        output_path=output_path,
    )

    if result["status"] == "error":
        print(f"ERROR: {result['error']}", file=sys.stderr)
        sys.exit(1)

    if args.context_only:
        print(result["llm_context"])
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run_cli()
