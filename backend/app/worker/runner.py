
import logging
import socket
import threading
import time
import uuid

from app.database.jobs import (
    claim_job,
    renew_lease,
    update_job_progress,
    complete_job,
    fail_job,
)

from app.worker.handlers import JOB_HANDLERS


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)


# Worker configuration.
LEASE_SECONDS = 60
HEARTBEAT_INTERVAL = 20
POLL_INTERVAL = 2


WORKER_ID = (
    f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
)


def heartbeat_loop(job_id, lease_token, stop_event, lease_lost):
    """
    Keep renewing the job lease while the handler runs.
    """

    while not stop_event.wait(HEARTBEAT_INTERVAL):

        try:
            renewed = renew_lease(
                job_id,
                lease_token,
                LEASE_SECONDS
            )

            if not renewed:
                logger.warning(
                    "Lease lost for job %s",
                    job_id
                )

                lease_lost.set()
                return

            logger.info(
                "Lease renewed for job %s",
                job_id
            )

        except Exception:
            logger.exception(
                "Heartbeat failed for job %s",
                job_id
            )

            lease_lost.set()
            return


def execute_job(job):
    """
    Execute one claimed job.
    """

    job_id = job["id"]
    lease_token = job["lease_token"]
    job_type = job["job_type"]

    logger.info(
        "Executing job %s of type %s",
        job_id,
        job_type
    )

    handler = JOB_HANDLERS.get(job_type)

    if handler is None:
        fail_job(
            job_id,
            lease_token,
            f"No handler registered for job type: {job_type}"
        )

        logger.error(
            "No handler found for job type %s",
            job_type
        )

        return

    stop_event = threading.Event()
    lease_lost = threading.Event()

    heartbeat_thread = threading.Thread(
        target=heartbeat_loop,
        args=(
            job_id,
            lease_token,
            stop_event,
            lease_lost
        ),
        daemon=True
    )

    heartbeat_thread.start()

    def report_progress(progress, message):
        """
        Update job progress in SQLite.
        """

        if lease_lost.is_set():
            raise RuntimeError("Worker no longer owns this job")

        updated = update_job_progress(
            job_id,
            lease_token,
            progress,
            message
        )

        if not updated:
            lease_lost.set()
            raise RuntimeError("Could not update job progress: lease lost")

    try:
        handler(job, report_progress)

        if lease_lost.is_set():
            logger.warning(
                "Not completing job %s because its lease was lost",
                job_id
            )
            return

        completed = complete_job(
            job_id,
            lease_token
        )

        if completed:
            logger.info("Job completed: %s", job_id)
        else:
            logger.warning(
                "Could not complete job %s; lease may have expired",
                job_id
            )

    except Exception as error:

        logger.exception(
            "Job execution failed: %s",
            job_id
        )

        if not lease_lost.is_set():
            fail_job(
                job_id,
                lease_token,
                str(error)
            )

    finally:
        stop_event.set()
        heartbeat_thread.join(timeout=5)


def run_worker():
    """
    Main worker loop.

    Continuously searches for available jobs
    and executes them one at a time.
    """

    logger.info(
        "Background worker started: %s",
        WORKER_ID
    )

    while True:

        try:
            job = claim_job(
                worker_id=WORKER_ID,
                lease_seconds=LEASE_SECONDS
            )

            if job is None:
                time.sleep(POLL_INTERVAL)
                continue

            execute_job(job)

        except KeyboardInterrupt:
            logger.info("Worker shutting down")
            break

        except Exception:
            logger.exception(
                "Unexpected worker error"
            )

            time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run_worker()
