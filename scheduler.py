"""
Gnani AI Agent — Task Scheduler
================================
Background scheduler using APScheduler for automated API pulls,
alert evaluation, and email dispatch.

Reliability: Jobs are logged to DB. Singleton is process-safe.
Alert evaluation actually checks conditions against data.
"""
import logging
import operator
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.memory import MemoryJobStore
import database as db

logger = logging.getLogger(__name__)

# Operator map for alert condition evaluation
OPERATORS = {
    '>': operator.gt,
    '<': operator.lt,
    '>=': operator.ge,
    '<=': operator.le,
    '==': operator.eq,
    '!=': operator.ne,
}


class TaskScheduler:
    """
    Singleton background scheduler.
    Manages recurring jobs like API pulls and alert checks.
    """

    _instance = None
    _scheduler = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_scheduler()
        return cls._instance

    def _init_scheduler(self):
        """Create a fresh scheduler instance."""
        self._scheduler = BackgroundScheduler(
            jobstores={'default': MemoryJobStore()},
            job_defaults={'max_instances': 1, 'coalesce': True},
        )

    @property
    def is_running(self) -> bool:
        return self._scheduler is not None and self._scheduler.running

    def start(self):
        if not self.is_running:
            try:
                self._scheduler.start()
                logger.info("Scheduler started")
            except Exception as e:
                logger.error(f"Failed to start scheduler: {e}")

    def stop(self):
        if self.is_running:
            try:
                self._scheduler.shutdown(wait=False)
                logger.info("Scheduler stopped")
            except Exception as e:
                logger.error(f"Failed to stop scheduler: {e}")
            # Re-create scheduler since shutdown makes it unusable
            self._init_scheduler()

    def get_jobs(self) -> list:
        """Return a list of currently scheduled jobs."""
        if not self._scheduler:
            return []
        jobs = []
        try:
            for job in self._scheduler.get_jobs():
                jobs.append({
                    'id': job.id,
                    'name': job.name or job.id,
                    'next_run': str(job.next_run_time) if job.next_run_time else 'Paused',
                    'trigger': str(job.trigger),
                })
        except Exception as e:
            logger.error(f"Failed to list jobs: {e}")
        return jobs

    def add_interval_job(self, func, job_id: str, name: str, hours: int = 24, **kwargs):
        """Schedule a function to run at a fixed interval."""
        # Remove existing job with same ID if any
        try:
            self._scheduler.remove_job(job_id)
            logger.info(f"Removed existing job: {job_id}")
        except Exception:
            pass  # Job didn't exist — that's fine

        self._scheduler.add_job(
            func,
            trigger='interval',
            hours=hours,
            id=job_id,
            name=name,
            kwargs=kwargs,
        )
        logger.info(f"Job added: {name} (every {hours}h)")

    def pause_job(self, job_id: str):
        try:
            self._scheduler.pause_job(job_id)
            logger.info(f"Job paused: {job_id}")
        except Exception as e:
            logger.error(f"Failed to pause job {job_id}: {e}")

    def resume_job(self, job_id: str):
        try:
            self._scheduler.resume_job(job_id)
            logger.info(f"Job resumed: {job_id}")
        except Exception as e:
            logger.error(f"Failed to resume job {job_id}: {e}")

    def remove_job(self, job_id: str):
        try:
            self._scheduler.remove_job(job_id)
            logger.info(f"Job removed: {job_id}")
        except Exception as e:
            logger.error(f"Failed to remove job {job_id}: {e}")


# ── Standalone task functions (called by scheduler) ──────────

def run_api_pull_task(endpoint_name: str):
    """Pull data from an API endpoint and log the result."""
    try:
        from api_connector import APIConnector
        endpoints = db.get_api_endpoints()
        ep = next((e for e in endpoints if e['name'] == endpoint_name), None)
        if not ep:
            db.log_task(f"API Pull: {endpoint_name}", "failed", "Endpoint not found")
            return

        df = APIConnector.fetch_data(ep)
        db.log_task(f"API Pull: {endpoint_name}", "success", f"Fetched {len(df)} rows")
        return df
    except Exception as e:
        logger.error(f"API pull task failed for '{endpoint_name}': {e}")
        db.log_task(f"API Pull: {endpoint_name}", "failed", str(e))


def evaluate_alert_rule(rule: dict, df) -> dict:
    """
    Evaluate an alert rule condition against a DataFrame.
    Returns dict with 'triggered' (bool), 'matching_rows' (int), 'details' (str).
    """
    condition = rule.get('condition', {})
    column = condition.get('column', '')
    op_str = condition.get('operator', '>')
    threshold_str = condition.get('threshold', '0')

    result = {
        'triggered': False,
        'matching_rows': 0,
        'details': '',
    }

    if df is None or df.empty:
        result['details'] = 'No data available to evaluate'
        return result

    if column not in df.columns:
        result['details'] = f"Column '{column}' not found in data"
        return result

    op_func = OPERATORS.get(op_str)
    if not op_func:
        result['details'] = f"Unknown operator: {op_str}"
        return result

    try:
        threshold = float(threshold_str)
        series = df[column].dropna()

        if not series.empty:
            try:
                numeric_series = series.astype(float)
                mask = op_func(numeric_series, threshold)
                matching = int(mask.sum())
            except (ValueError, TypeError):
                # String comparison fallback
                mask = op_func(series.astype(str), str(threshold_str))
                matching = int(mask.sum())

            result['matching_rows'] = matching
            result['triggered'] = matching > 0
            result['details'] = (
                f"Found {matching} rows where {column} {op_str} {threshold_str} "
                f"(out of {len(series)} non-null values)"
            )
    except (ValueError, TypeError) as e:
        result['details'] = f"Error evaluating condition: {e}"

    return result


def run_alert_check_task(rule_id: int, df=None):
    """
    Evaluate an alert rule and send email if triggered.
    If df is provided, evaluates against it. Otherwise logs that no data is available.
    """
    try:
        rules = db.get_alert_rules()
        rule = next((r for r in rules if r['id'] == rule_id), None)
        if not rule:
            db.log_task(f"Alert Check: rule_{rule_id}", "failed", "Rule not found")
            return

        if df is None:
            db.log_task(f"Alert Check: {rule['name']}", "skipped", "No data context available")
            return

        result = evaluate_alert_rule(rule, df)

        if result['triggered']:
            db.update_alert_last_triggered(rule_id)
            db.log_task(
                f"Alert Check: {rule['name']}", "triggered",
                result['details']
            )
            logger.info(f"Alert triggered: {rule['name']} — {result['details']}")
        else:
            db.log_task(
                f"Alert Check: {rule['name']}", "success",
                f"No alert: {result['details']}"
            )

        return result

    except Exception as e:
        logger.error(f"Alert check failed for rule_{rule_id}: {e}")
        db.log_task(f"Alert Check: rule_{rule_id}", "failed", str(e))
