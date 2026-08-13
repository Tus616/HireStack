__all__ = ["DatabaseService", "LLMService"]


def __getattr__(name):
    if name == "DatabaseService":
        from backend.services.database import DatabaseService

        return DatabaseService
    if name == "LLMService":
        from backend.services.llm import LLMService

        return LLMService
    raise AttributeError(name)
