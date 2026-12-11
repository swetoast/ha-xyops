"""Constants for the xyOps integration."""

DOMAIN = "xyops"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_API_KEY = "api_key"
CONF_USE_SSL = "use_ssl"
CONF_POLL_INTERVAL = "poll_interval"
CONF_RECENT_JOBS_COUNT = "recent_jobs_count"

DEFAULT_PORT = 5522
DEFAULT_POLL_INTERVAL = 30
DEFAULT_RECENT_JOBS_COUNT = 5
MAX_RECENT_JOBS_COUNT = 25  # rows shown in the "Recent jobs" attribute
HISTORY_SCAN = 50  # finished jobs read each poll to spot new ones
SLOW_REFRESH_MIN = 30  # servers, categories, plugins and older last runs

SIGNAL_JOB_FINISHED = f"{DOMAIN}_job_finished"  # (entry_id, job) for the triggers

# Only these fields are fetched for finished jobs (output and params are left out)
JOB_FIELDS = (
    "id",
    "event",
    "type",
    "source",
    "code",
    "description",
    "started",
    "completed",
    "elapsed",
    "server",
    "workflow",
    "category",
    "plugin",
    "label",
)
