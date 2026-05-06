"""
Fetcher: obtiene el timeline de X/Twitter usando el CLI xurl.
"""

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


class XurlError(Exception):
    """Error al ejecutar xurl CLI."""
    pass


def fetch_timeline(tweet_count: int = 100, xurl_bin: str = "xurl") -> list[dict[str, Any]]:
    """
    Obtiene el timeline del usuario autenticado usando xurl CLI.

    Args:
        tweet_count: Número de tweets a obtener.
        xurl_bin: Path al binario de xurl.

    Returns:
        Lista de tweets parseados.

    Raises:
        XurlError: Si xurl falla o no está autenticado.
    """
    cmd = [xurl_bin, "timeline", "-n", str(tweet_count)]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            env={**__import__("os").environ, "PATH": f"{Path.home()}/.local/bin:{__import__('os').environ.get('PATH', '')}"},
        )
    except FileNotFoundError:
        raise XurlError(
            f"xurl no encontrado. Instálalo con: curl -fsSL https://raw.githubusercontent.com/xdevplatform/xurl/main/install.sh | bash"
        )
    except subprocess.TimeoutExpired:
        raise XurlError("Timeout al obtener el timeline (30s).")

    if result.returncode != 0:
        stderr = result.stderr.strip()
        if "auth" in stderr.lower() or "unauthorized" in stderr.lower():
            raise XurlError(
                "xurl no está autenticado. Ejecuta 'xurl auth oauth2 --app tu-app' en tu WSL."
            )
        raise XurlError(f"xurl falló (exit {result.returncode}): {stderr[:500]}")

    stdout = result.stdout.strip()
    if not stdout:
        return []

    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as e:
        raise XurlError(f"No se pudo parsear la respuesta JSON de xurl: {e}")

    # xurl puede devolver la respuesta en diferentes formatos
    tweets = _extract_tweets(data)
    return tweets


def _extract_tweets(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extrae la lista de tweets del JSON de respuesta de xurl."""
    # Formato 1: {"data": [...]}
    if isinstance(data.get("data"), list):
        return data["data"]

    # Formato 2: {"data": {...}} (un solo tweet)
    if isinstance(data.get("data"), dict):
        return [data["data"]]

    # Formato 3: La respuesta ya es una lista
    if isinstance(data, list):
        return data

    # Formato 4: {"meta": ..., "data": [...]} (con metadatos)
    if "meta" in data and isinstance(data.get("data"), list):
        return data["data"]

    return []


def normalize_tweet(raw: dict[str, Any], index: int = 0) -> dict[str, Any]:
    """
    Normaliza un tweet raw a un formato estándar.

    Args:
        raw: Tweet en formato xurl/X API.
        index: Índice del tweet en la lista.

    Returns:
        Tweet normalizado con campos estándar.
    """
    # Campos comunes de la API v2
    public_metrics = raw.get("public_metrics", {})

    return {
        "id": raw.get("id", f"unknown_{index}"),
        "text": raw.get("text", ""),
        "author": _extract_author(raw),
        "created_at": raw.get("created_at", ""),
        "likes": public_metrics.get("like_count", 0),
        "retweets": public_metrics.get("retweet_count", 0),
        "replies": public_metrics.get("reply_count", 0),
        "quotes": public_metrics.get("quote_count", 0),
        "impressions": public_metrics.get("impression_count", 0),
        "bookmarks": public_metrics.get("bookmark_count", 0),
        "url": f"https://x.com/i/status/{raw.get('id', '')}" if raw.get("id") else "",
        "lang": raw.get("lang", "unknown"),
        "possibly_sensitive": raw.get("possibly_sensitive", False),
        "raw": raw,  # Datos originales por si se necesitan
    }


def _extract_author(raw: dict[str, Any]) -> dict[str, str]:
    """Extrae info del autor del tweet."""
    author = raw.get("author", raw.get("user", {}))
    # La API v2 puede incluir el autor en "includes.users"
    if not author and "includes" in raw:
        users = raw.get("includes", {}).get("users", [])
        if users:
            author = users[0]

    return {
        "id": author.get("id", ""),
        "username": author.get("username", ""),
        "name": author.get("name", ""),
        "verified": author.get("verified", False),
        "followers": author.get("public_metrics", {}).get("followers_count", 0),
    }


def compute_engagement_score(tweet: dict[str, Any]) -> float:
    """
    Calcula un score de engagement ponderado.

    Peso: likes (1x) + retweets (2x) + replies (3x) + quotes (2.5x) + bookmarks (1.5x)
    Normalizado por impresiones si están disponibles.
    """
    weights = {
        "likes": 1.0,
        "retweets": 2.0,
        "replies": 3.0,
        "quotes": 2.5,
        "bookmarks": 1.5,
    }

    score = sum(tweet.get(k, 0) * w for k, w in weights.items())

    # Normalizar por impresiones si hay
    impressions = tweet.get("impressions", 0)
    if impressions > 0:
        # Engagement rate: interacciones / impresiones
        engagement_rate = score / impressions
        # Combinamos score absoluto y tasa de engagement
        score = (score * 0.3) + (engagement_rate * 1000 * 0.7)

    return round(score, 2)


def format_tweet_for_llm(tweet: dict[str, Any], rank: int = 0) -> str:
    """
    Formatea un tweet para ser procesado por el LLM en el cron job.

    Args:
        tweet: Tweet normalizado.
        rank: Posición en el ranking (0 = más alto).

    Returns:
        String formateado.
    """
    author = tweet.get("author", {})
    username = author.get("username", "unknown")
    name = author.get("name", username)

    lines = [
        f"--- Tweet #{rank + 1} ---",
        f"ID: {tweet['id']}",
        f"Autor: @{username} ({name}) — {author.get('followers', 0):,} seguidores",
        f"Fecha: {tweet.get('created_at', 'N/A')}",
        f"Texto: {tweet['text']}",
        f"Engagement: ♥{tweet['likes']:,} | 🔁{tweet['retweets']:,} | 💬{tweet['replies']:,}",
        f"Score: {tweet.get('_score', 0)}",
        f"URL: {tweet.get('url', '')}",
    ]
    return "\n".join(lines)


# ─── Testing / Standalone ──────────────────────────────────────────────

if __name__ == "__main__":
    try:
        tweets_raw = fetch_timeline(tweet_count=20)
        tweets = [normalize_tweet(t) for t in tweets_raw]

        # Calcular scores
        for t in tweets:
            t["_score"] = compute_engagement_score(t)

        # Ordenar por score descendente
        tweets.sort(key=lambda t: t["_score"], reverse=True)

        # Mostrar top 10
        for i, t in enumerate(tweets[:10]):
            print(format_tweet_for_llm(t, rank=i))
            print()

        print(f"Total tweets obtenidos: {len(tweets)}")
    except XurlError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
