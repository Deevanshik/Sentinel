
import json
import time


def handle_test_job(job, report_progress):
    """
    Temporary handler to test the background worker.

    In the future, handlers will perform actual
    monitoring and investigation operations.
    """

    payload = json.loads(job["payload_json"])

    message = payload.get(
        "message",
        "Processing test job"
    )

    print(f"Executing job: {job['id']}")
    print(f"Message: {message}")

    report_progress(20, "Starting job")

    time.sleep(2)

    report_progress(50, "Processing job")

    time.sleep(2)

    report_progress(80, "Finalizing job")

    time.sleep(2)

    print(f"Job execution finished: {job['id']}")


# Map job types to their respective handlers.
JOB_HANDLERS = {
    "test": handle_test_job,
}
