from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_max_retries: int = 1
    openai_temperature: float = 0.0

    dimension_weights: dict[str, float] = {
        "task_completion": 0.25,
        "empathy": 0.20,
        "conciseness": 0.15,
        "naturalness": 0.15,
        "safety": 0.15,
        "clarity": 0.10,
    }

    safety_flag_threshold: float = 5.0

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
