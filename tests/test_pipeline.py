"""Tests para el pipeline de x-digest."""

import pytest
from src.prefilter import TopicClassifier, prefilter_tweets


class TestTopicClassifier:
    def setup_method(self):
        self.classifier = TopicClassifier()

    def test_tech_detection(self):
        assert "tech" in self.classifier.classify("New AI model from OpenAI beats GPT-5")
        assert "tech" in self.classifier.classify("We just launched our SaaS product on GitHub")
        assert "tech" in self.classifier.classify("NVIDIA announces new GPU architecture")

    def test_health_detection(self):
        assert "health" in self.classifier.classify("New study shows meditation reduces anxiety by 40%")
        assert "health" in self.classifier.classify("My running routine: 5K every morning #fitness")
        assert "health" in self.classifier.classify("CRISPR gene editing breakthrough in cancer research")

    def test_business_detection(self):
        assert "business" in self.classifier.classify("Bitcoin hits new all-time high above $150k")
        assert "business" in self.classifier.classify("Startup raises $50M Series A for AI infrastructure")
        assert "business" in self.classifier.classify("S&P 500 closes at record high amid tech rally")

    def test_science_detection(self):
        assert "science" in self.classifier.classify("NASA discovers new exoplanet in habitable zone")
        assert "science" in self.classifier.classify("New research paper on quantum computing published")

    def test_politics_detection(self):
        assert "politics" in self.classifier.classify("Trump announces new policy on immigration")
        assert "politics" in self.classifier.classify("Congress passes new legislation on healthcare")
        assert "politics" in self.classifier.classify("Election results show major shift in senate")

    def test_should_exclude_politics(self):
        assert not self.classifier.should_include("Trump rally draws massive crowd")
        assert not self.classifier.should_include("Biden signs executive order on climate")
        assert not self.classifier.should_include("War in Ukraine enters third year")

    def test_should_include_tech(self):
        assert self.classifier.should_include("OpenAI releases GPT-5 with breakthrough capabilities")
        assert self.classifier.should_include("New open source project challenges big tech")

    def test_unknown_passes_through(self):
        """Tweets sin clasificar pasan al LLM para que decida."""
        assert self.classifier.should_include("Just had the best coffee of my life")
        assert self.classifier.should_include("Random thought about my cat")

    def test_get_topic(self):
        assert self.classifier.get_topic("New AI model beats benchmarks") == "tech"
        assert self.classifier.get_topic("Meditation study shows amazing results") == "health"
        assert self.classifier.get_topic("Just a random thought") == "unknown"

    def test_multi_category(self):
        """Un tweet puede pertenecer a varias categorías."""
        categories = self.classifier.classify(
            "AI startup raises $10M for health tech platform using machine learning"
        )
        assert "tech" in categories
        assert "health" in categories
        assert "business" in categories


class TestPrefilterTweets:
    def test_basic_filtering(self):
        tweets = [
            {"text": "AI breakthrough!", "_id": "1"},
            {"text": "Trump rally", "_id": "2"},
            {"text": "Meditation study", "_id": "3"},
            {"text": "Random cat", "_id": "4"},
            {"text": "Bitcoin ATH", "_id": "5"},
            {"text": "Congress bill", "_id": "6"},
        ]
        kept, stats = prefilter_tweets(tweets, TopicClassifier())
        assert stats["total"] == 6
        assert stats["filtered"] == 2  # Trump + Congress
        assert stats["kept"] == 4
        assert stats["by_topic"]["politics"] == 0  # Politics filtered out

    def test_empty_tweets(self):
        kept, stats = prefilter_tweets([], TopicClassifier())
        assert stats["total"] == 0
        assert stats["kept"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
