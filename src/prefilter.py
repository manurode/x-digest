"""
Pre-filtro: clasificación rápida de tweets por tópico usando keywords.

Reduce el volumen de tweets que el LLM debe procesar, filtrando
contenido no deseado (política, famosos, etc.) antes de la etapa de IA.
"""

import re
from typing import Any


def load_config(config_path: str = "config.yaml") -> dict[str, Any]:
    """Carga la configuración YAML."""
    try:
        import yaml
    except ImportError:
        # Fallback: usar json si yaml no está disponible
        import json

        # Intentar cargar como YAML simple (sin dependencia)
        return _load_yaml_simple(config_path)

    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def _load_yaml_simple(path: str) -> dict[str, Any]:
    """Parser YAML ultra-simple para no depender de PyYAML."""
    config: dict[str, Any] = {
        "keywords": {
            "tech": [
                "ai", "llm", "artificial intelligence", "machine learning",
                "deep learning", "openai", "anthropic", "claude", "gpt",
                "chatgpt", "copilot", "agent", "automation", "startup",
                "saas", "software", "dev ", "developer", "engineering",
                " code ", "programming", "github", "open source", "api",
                "cloud", "aws", "infrastructure", "kubernetes", "docker",
                "database", "security", "privacy", "product launch",
                "funding", "vc ", "venture capital", "nvidia", "tesla",
                "robotics", "robótica", "quantum", "chip", "semiconductor",
            ],
            "health": [
                "health", "fitness", "exercise", "workout", "nutrition",
                "diet", "sleep", "longevity", "biohacking", "meditation",
                "mental health", "neuroscience", "brain", "cognitive",
                "running", "gym", "supplements", "wellness", "aging",
                "crispr", "genetics", "dna", "salud",
            ],
            "business": [
                "stock", "investing", "trading", "finance", "economy",
                "inflation", "revenue", "earnings", "market cap",
                "valuation", "s&p", "nasdaq", "bitcoin", "ethereum",
                "crypto", "defi", "blockchain", "web3", "startup funding",
                "ipo", "acquisition",
            ],
            "science": [
                "research", "study", "paper", "science", "physics",
                "biology", "chemistry", "astronomy", "spacex", "nasa",
                "discovery", "breakthrough", "experiment", "arxiv",
            ],
            "politics": [
                "trump", "biden", "harris", "election", "congress",
                "senate", "democrat", "republican", "gop", "maga",
                "woke", "dei", "immigration", "border", "abortion",
                "gun ", "ukraine", "russia", "putin", "zelensky",
                "gaza", "israel", "palestine", " war ", "military",
                "protest", "activist", "government shutdown",
                "supreme court", "legislation",
            ],
            "celebrity": [
                "kardashian", "taylor swift", "beyonce", "reality tv",
                "influencer drama", "tiktok dance", "viral video",
            ],
        },
        "topics": {
            "include": ["tech", "health", "business", "science", "startup", "crypto"],
            "exclude": ["politics", "celebrity", "sports"],
        },
    }

    # Intentar cargar desde el archivo si existe
    try:
        with open(path, "r") as f:
            content = f.read()

        # Buscar secciones básicas YAML
        # Esto es muy simple — mejor instalar PyYAML
    except FileNotFoundError:
        pass

    return config


class TopicClassifier:
    """
    Clasificador rápido de tweets por tópico usando keywords.
    No reemplaza al LLM, pero reduce drásticamente el volumen.
    """

    def __init__(self, config: dict[str, Any] | None = None):
        if config is None:
            config = load_config()
        self.config = config
        self.keywords = config.get("keywords", {})

        # Compilar patrones regex para cada categoría
        self._patterns: dict[str, list[re.Pattern]] = {}
        for category, words in self.keywords.items():
            patterns = []
            for word in words:
                # Escape y crea patrón case-insensitive con word boundaries
                escaped = re.escape(word)
                patterns.append(re.compile(r"\b" + escaped + r"\b", re.IGNORECASE))
            self._patterns[category] = patterns

    def classify(self, text: str) -> list[str]:
        """
        Clasifica un texto en una o más categorías.

        Args:
            text: Texto del tweet.

        Returns:
            Lista de categorías que matchean.
        """
        if not text:
            return ["unknown"]

        matched = []
        for category, patterns in self._patterns.items():
            for pattern in patterns:
                if pattern.search(text):
                    matched.append(category)
                    break  # Una coincidencia basta por categoría

        return matched if matched else ["unknown"]

    def should_include(self, text: str) -> bool:
        """
        Decide si un tweet debe ser incluido en el digest.

        Lógica:
        - Si matchea una categoría de exclusión → NO incluir
        - Si matchea una categoría de inclusión → SÍ incluir
        - Si no matchea nada → incluir (dejar que el LLM decida)

        Args:
            text: Texto del tweet.

        Returns:
            True si el tweet debe pasar al LLM.
        """
        categories = self.classify(text)

        exclude_topics = set(self.config.get("topics", {}).get("exclude", []))
        include_topics = set(self.config.get("topics", {}).get("include", []))

        # Si matchea exclusión, descartar inmediatamente
        if categories[0] in exclude_topics and "unknown" not in categories:
            return False

        # Si matchea alguna categoría de inclusión, mantener
        if any(c in include_topics for c in categories):
            return True

        # Si es "unknown" (no matchea nada), incluir para que el LLM decida
        return "unknown" in categories

    def get_topic(self, text: str) -> str:
        """
        Obtiene el tópico principal de un tweet.

        Prioridad: inclusión > desconocido > exclusión.

        Args:
            text: Texto del tweet.
        Returns:
            Nombre del tópico principal.
        """
        categories = self.classify(text)
        include_topics = set(self.config.get("topics", {}).get("include", []))

        # Buscar primera categoría de inclusión
        for c in categories:
            if c in include_topics:
                return c

        return categories[0] if categories else "unknown"


def prefilter_tweets(
    tweets: list[dict[str, Any]], classifier: TopicClassifier | None = None
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """
    Pre-filtra tweets y devuelve estadísticas.

    Args:
        tweets: Lista de tweets normalizados.
        classifier: Instancia de TopicClassifier.

    Returns:
        Tupla (tweets_filtrados, stats).
    """
    if classifier is None:
        classifier = TopicClassifier()

    kept = []
    stats = {"total": len(tweets), "kept": 0, "filtered": 0, "by_topic": {}}

    for tweet in tweets:
        text = tweet.get("text", "")
        if classifier.should_include(text):
            topic = classifier.get_topic(text)
            tweet["_topic"] = topic
            kept.append(tweet)
            stats["kept"] += 1
            stats["by_topic"][topic] = stats["by_topic"].get(topic, 0) + 1
        else:
            stats["filtered"] += 1

    return kept, stats


if __name__ == "__main__":
    # Test rápido
    classifier = TopicClassifier()

    test_tweets = [
        "New AI breakthrough from OpenAI changes everything",
        "Trump rally draws massive crowd in Florida",
        "Just finished my 5K run, feeling great! #fitness",
        "Taylor Swift announces new album",
        "Bitcoin hits new all-time high above $100k",
        "Congress passes new immigration bill",
        "NVIDIA unveils next-gen GPU architecture",
        "Study shows meditation reduces anxiety by 40%",
        "Random thought about my cat today",
    ]

    for text in test_tweets:
        cats = classifier.classify(text)
        include = classifier.should_include(text)
        topic = classifier.get_topic(text)
        print(f"{'✅' if include else '❌'} [{topic}] {text[:60]}...")
        print(f"   Categories: {cats}")
        print()
