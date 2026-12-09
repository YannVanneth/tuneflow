"""User notifications ("Tell me when done") for finished and failed training runs."""

from tuneflow_api.notify.channels import NotifyError, send_notification
from tuneflow_api.notify.messages import NotificationMessage, build_run_message, build_test_message
from tuneflow_api.notify.queue import enqueue_notify

__all__ = [
    "NotificationMessage",
    "NotifyError",
    "build_run_message",
    "build_test_message",
    "enqueue_notify",
    "send_notification",
]
