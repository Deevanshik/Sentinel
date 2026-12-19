import logging
import signal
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
    recover_expired_jobs,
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
RECOVERY_INTERVAL = 10


WORKER_ID = (
    f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
)

# Set when the process receives SIGTERM or SIGINT.
shutdown_event = threading.Event()


def handle_shutdown(signum, frame):
    """
    Request a graceful worker shutdown.

    The current job is allowed to finish. The main loop
    will not claim another job after that.
    """

    logger.info("Shutdown signal received (%s)", signum)
    shutdown_event.set()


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

    Periodically recovers expired jobs, claims available
    jobs, and exits after the current job when shutdown
    is requested.
    """

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    logger.info(
        "Background worker started: %s",
        WORKER_ID
    )

    last_recovery_time = 0

    while not shutdown_event.is_set():

        try:
            current_time = time.monotonic()

            # Recover abandoned jobs periodically.
            if current_time - last_recovery_time >= RECOVERY_INTERVAL:
                recovered = recover_expired_jobs()

                if recovered > 0:
                    logger.info(
                        "Recovered %s expired jobs",
                        recovered
                    )

                last_recovery_time = current_time

            # Do not claim another job after shutdown begins.
            if shutdown_event.is_set():
                break

            job = claim_job(
                worker_id=WORKER_ID,
                lease_seconds=LEASE_SECONDS
            )

            if job is None:
                shutdown_event.wait(POLL_INTERVAL)
                continue

            # If shutdown arrives just after the claim, finish
            # this already-claimed job rather than abandoning it.
            execute_job(job)

        except Exception:
            logger.exception(
                "Unexpected worker error"
            )

            shutdown_event.wait(POLL_INTERVAL)

    logger.info("Background worker stopped gracefully")


if __name__ == "__main__":
    run_worker()
