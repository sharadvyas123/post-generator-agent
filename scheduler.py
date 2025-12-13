# scheduler.py
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timezone, timedelta
import sqlite3
import logging
import json
import time

POLL_INTERVAL_SECONDS = 20
MAX_ATTEMPT = 3
# If you have an app-level db helper, adapt open_db_conn() accordingly.
DB_PATH = "scheduled.db"

def open_db_conn():
    # create a fresh connection for the calling thread
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def parse_iso_with_z(s):
    if s is None:
        return None
    if s.endswith("Z"):
        s = s.replace("Z", "+00:00")
    return datetime.fromisoformat(s)

def process_job(job_id):
    """
    Runs inside an APScheduler worker thread — open a fresh DB connection here.
    """
    conn = open_db_conn()
    try:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            logging.warning("Job %s not found in DB; skipping.", job_id)
            return

        conn.execute("UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                     ("running", now_iso(), job_id))
        conn.commit()

        try:
            # call your X-posting client (make sure it is thread-safe)
            from x_client import post_to_x
            res = post_to_x(row["text"])

            attempts = (row["attempts"] or 0) + 1
            ok = isinstance(res, dict) and bool(res.get("ok"))

            if ok:
                conn.execute(
                    "UPDATE jobs SET status=?, result=?, attempts=?, last_error=?, updated_at=? WHERE id=?",
                    ("done", json.dumps(res), attempts, None, now_iso(), job_id)
                )
                conn.commit()
                logging.info("Job %s completed successfully.", job_id)
            else:
                # failed attempt
                last_err = res.get("error") if isinstance(res, dict) else str(res)
                conn.execute(
                    "UPDATE jobs SET status=?, result=?, attempts=?, last_error=?, updated_at=? WHERE id=?",
                    ("failed", json.dumps(res), attempts, json.dumps(last_err), now_iso(), job_id)
                )
                conn.commit()
                logging.warning("Job %s failed (attempt %d).", job_id, attempts)

                if attempts < MAX_ATTEMPT:
                    # reschedule with simple backoff: now + attempts * 60s
                    backoff_seconds = attempts * 60
                    next_run = datetime.now(timezone.utc) + timedelta(seconds=backoff_seconds)
                    logging.info("Rescheduling job %s after %s seconds (attempt %d).", job_id, backoff_seconds, attempts)
                    sched = get_scheduler()
                    sched.add_job(process_job, 'date', run_date=next_run, id=str(job_id) + f"-retry-{attempts}",
                                  args=[job_id], replace_existing=False)
                else:
                    logging.error("Job %s reached max attempts.", job_id)

        except Exception as e:
            attempts = (row["attempts"] or 0) + 1
            conn.execute(
                "UPDATE jobs SET status=?, attempts=?, last_error=?, updated_at=? WHERE id=?",
                ("failed", attempts, str(e), now_iso(), job_id)
            )
            conn.commit()
            logging.exception("Exception while processing job %s: %s", job_id, e)

    finally:
        conn.close()


# Use a singleton scheduler for your app; for Streamlit use st.cache_resource wrapper instead.
_scheduler = None
def get_scheduler():
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone=timezone.utc)
        _scheduler.start()
    return _scheduler

def schedule_db_job_into_aps(sched, row):
    job_id = str(row["id"])
    try:
        # skip if already scheduled
        if sched.get_job(job_id):
            return

        run_dt = parse_iso_with_z(row["scheduled_for"])
        if run_dt is None:
            logging.warning("Job %s has no scheduled_for; skipping.", job_id)
            return

        # if run date is in the past, choose behavior: run immediately or skip
        if run_dt <= datetime.now(timezone.utc):
            logging.info("Job %s scheduled_for is in the past; marking as 'scheduled_past' and scheduling immediate run.", job_id)
            # you can either call process_job(job_id) directly or schedule a near-immediate run:
            immediate_run = datetime.now(timezone.utc) + timedelta(seconds=2)
            sched.add_job(process_job, 'date', run_date=immediate_run, id=job_id, args=[row["id"]], replace_existing=True)
            return

        # schedule normally
        sched.add_job(process_job, 'date', run_date=run_dt, id=job_id, args=[row["id"]], replace_existing=True)
        logging.info("Scheduled job %s for %s", job_id, run_dt.isoformat())

    except Exception:
        logging.exception("Failed to schedule job %s", job_id)


def load_and_schedule_all(sched):
    conn = open_db_conn()
    try:
        rows = conn.execute("SELECT * FROM jobs WHERE status = 'scheduled'").fetchall()
        for r in rows:
            schedule_db_job_into_aps(sched, r)
    finally:
        conn.close()


def run_poll_loop():
    logging.basicConfig(level=logging.INFO)
    sched = get_scheduler()
    logging.info("Scheduler started (poll loop)")

    load_and_schedule_all(sched)

    while True:
        try:
            load_and_schedule_all(sched)
        except Exception:
            logging.exception("Error during DB scan")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    run_poll_loop()
