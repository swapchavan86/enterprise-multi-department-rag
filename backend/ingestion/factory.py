from backend.ingestion.providers.anthropic import AnthropicVisionParser
from backend.ingestion.providers.azure_document_intelligence import AzureDocumentIntelligenceParser
from backend.ingestion.providers.gemini import GeminiVisionParser


class ParserFactory:
    """Build configured extraction providers without creating clients until needed."""
    def __init__(self, config: dict, settings):
        self.config = config.get("providers", {})
        self.settings = settings

    def available(self):
        providers = []
        if getattr(self.settings, "AI_PROVIDER", "cloud") == "local":
            return providers
        azure = self.config.get("azure_document_intelligence", {})
        if (self.settings.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
                and self.settings.AZURE_DOCUMENT_INTELLIGENCE_KEY
                and azure.get("enabled", True)):
            providers.append(("azure_document_intelligence", lambda: AzureDocumentIntelligenceParser(
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT,
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_KEY,
                self.settings.AZURE_DOCUMENT_INTELLIGENCE_MODEL)))

        gemini = self.config.get("gemini", {})
        if self.settings.GEMINI_API_KEY and gemini.get("enabled", True):
            providers.append(("gemini", lambda: GeminiVisionParser(
                self.settings.GEMINI_API_KEY, self.settings.GEMINI_VISION_MODEL)))

        anthropic = self.config.get("anthropic", {})
        if self.settings.ANTHROPIC_API_KEY and anthropic.get("enabled", True):
            providers.append(("anthropic", lambda: AnthropicVisionParser(
                self.settings.ANTHROPIC_API_KEY, self.settings.ANTHROPIC_VISION_MODEL)))
        return providers
