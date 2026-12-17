from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DVC_")

    data_dir: str = "./data"
    max_upload_mb: int = 50
    max_rows: int = 500_000
    # "none" -> deterministic heuristics only; "ollama" -> local LLM via Ollama
    llm_provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    # Never send sample cell values to the LLM unless explicitly enabled.
    llm_send_samples: bool = False
    cors_origins: list[str] = ["http://localhost:4200"]


settings = Settings()
