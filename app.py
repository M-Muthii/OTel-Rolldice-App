from random import randint
from flask import Flask, request
import logging
import logging_loki

# --- Metrics ---
from prometheus_flask_exporter import PrometheusMetrics

# --- Traces ---
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor

# ── Tracing setup ──────────────────────────────────────────────
resource = Resource.create({"service.name": "dice-roller"})
provider = TracerProvider(resource=resource)
provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True))
)
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(__name__)

# ── App setup ──────────────────────────────────────────────────
app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)   # auto-traces every route

# ── Metrics setup ──────────────────────────────────────────────
# Exposes /metrics endpoint for Prometheus to scrape
metrics = PrometheusMetrics(app)
metrics.info("app_info", "Dice roller app info", version="1.0.0")

# ── Logging setup ──────────────────────────────────────────────
# Ships logs directly to Loki
logging_loki.emitter.LokiEmitter.level_tag = "level"
loki_handler = logging_loki.LokiHandler(
    url="http://localhost:3100/loki/api/v1/push",
    tags={"app": "dice-roller"},
    version="1",
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logger.addHandler(loki_handler)


@app.route("/rolldice")
def roll_dice():
    player = request.args.get('player', default=None, type=str)
    result = str(roll())

    with tracer.start_as_current_span("roll_dice") as span:
        span.set_attribute("player", player or "anonymous")
        span.set_attribute("result", result)

        if player:
            logger.warning("%s is rolling the dice: %s", player, result)
        else:
            logger.warning("Anonymous player is rolling the dice: %s", result)

    return result


def roll():
    return randint(1, 6)
