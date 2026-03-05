from fastapi import FastAPI

from app.api import router as api_router

app = FastAPI(
    title="Pet Match Service",
    description=(
        "REST API для оценки совместимости профиля пользователя с разными типами питомцев "
        "на базе конфигурируемых YAML-правил."
    ),
    version="0.1.0",
    openapi_tags=[
        {"name": "Decision", "description": "Оценка совместимости и подбор альтернатив."},
        {"name": "Rules", "description": "Управление и проверка активных правил."},
        {"name": "Health", "description": "Сервисные endpoint'ы доступности."},
    ],
)
app.include_router(api_router)


@app.get(
    "/health",
    tags=["Health"],
    summary="Проверка доступности сервиса",
    description="Простой health-check для мониторинга и smoke-проверок.",
    responses={200: {"description": "Сервис доступен.", "content": {"application/json": {"example": {"status": "ok"}}}}},
)
def health() -> dict[str, str]:
    return {"status": "ok"}
