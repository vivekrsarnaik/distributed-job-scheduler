import os
import time

from database.db import SessionLocal
from models.job import Job
from worker.redis_client import redis_client

WORKER_ID = os.getenv("HOSTNAME", os.getpid())
MAX_RETRIES = 3
DELAYED_QUEUE = "delayed_jobs"

print("Worker started...")


def move_ready_delayed_jobs():
    """Move jobs whose wait time is over back into their priority queue."""
    now = time.time()
    ready = redis_client.zrangebyscore(DELAYED_QUEUE, 0, now)

    for item in ready:
        if isinstance(item, bytes):
            item = item.decode()

        # zrem returns 1 only for the worker that removed it,
        # so two workers never re-queue the same job twice
        if redis_client.zrem(DELAYED_QUEUE, item):
            priority, job_id = item.split(":")
            redis_client.lpush(f"{priority}_priority_queue", job_id)
            print(f"Job {job_id} delay finished -> back in {priority} queue")


while True:

    move_ready_delayed_jobs()

    job_data = (
        redis_client.rpop("high_priority_queue")
        or redis_client.rpop("medium_priority_queue")
        or redis_client.rpop("low_priority_queue")
    )

    if job_data:

        db = SessionLocal()

        job = db.query(Job).filter(
            Job.id == int(job_data)
        ).first()

        if job:

            try:

                print(
                    f"Worker {WORKER_ID} "
                    f"Processing Job {job.id} [{job.priority}]"
                )

                job.status = "RUNNING"
                db.commit()

                # Simulate failure for even IDs
                if job.id % 2 == 0:
                    raise Exception("Simulated Failure")

                time.sleep(5)

                job.status = "COMPLETED"
                db.commit()

                print(f"Completed Job {job.id}")

            except Exception as e:

                job.retries += 1

                if job.retries < MAX_RETRIES:

                    # Exponential backoff: 2s, 4s, 8s...
                    delay = 2 ** job.retries
                    run_at = time.time() + delay

                    print(
                        f"Retrying Job {job.id} "
                        f"(Attempt {job.retries}) in {delay}s"
                    )

                    job.status = "PENDING"

                    redis_client.zadd(
                        DELAYED_QUEUE,
                        {f"{job.priority.lower()}:{job.id}": run_at}
                    )

                else:

                    print(f"Job {job.id} Failed Permanently")

                    job.status = "FAILED"

                db.commit()

        db.close()

    time.sleep(1)