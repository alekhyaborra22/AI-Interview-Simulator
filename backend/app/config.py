from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM provider: "gemini" (real) or "mock" (offline, scripted, free) ---
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"        # the interviewer
    gemini_judge_model: str = "gemini-3.5-flash-lite"  # used by the Phase (e) judge
    max_reply_tokens: int = 1024
    llm_timeout_s: int = 45
    turn_timeout_s: int = 90          # whole AI turn: draft + judge (+ one regeneration)

    # --- report ---
    report_max_tokens: int = 4096        # thinking models spend part of this budget before the JSON
    report_show_reference: bool = True   # show the reference approach AFTER the interview ends

    # --- guardrails ---
    judge_mode: str = "always"        # always | suspicious | off  (mock provider forces off)
    judge_fail_closed: bool = False   # if the judge is unreachable: True = block, False = allow clean-looking replies
    guard_regenerate: int = 1         # extra attempts after a blocked draft, before the safe redirect

    db_path: str = "interview.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    interview_minutes: int = 45

    max_chat_chars: int = 2000
    max_code_chars: int = 20000
    max_frame_chars: int = 64000
    ws_idle_timeout_s: int = 45

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
