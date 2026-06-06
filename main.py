import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import settings
from api import router
from mqtt_handler import mqtt_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting MQTT client...")
    mqtt_client.connect()
    mqtt_client.start()
    logger.info("MQTT client started")
    yield
    logger.info("Stopping MQTT client...")
    mqtt_client.stop()
    logger.info("MQTT client stopped")


app = FastAPI(
    title="Smart Home Device Controller",
    description="MQTT-based smart home device state monitoring with conflict detection",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
async def root():
    return {
        "name": "Smart Home Device Controller",
        "version": "1.0.0",
        "docs": "/docs",
        "mqtt_topic": settings.mqtt_topic
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True
    )
