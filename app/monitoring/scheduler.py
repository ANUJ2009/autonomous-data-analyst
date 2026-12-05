from __future__ import annotations

import asyncio
import logging

from .monitor_service import MonitoringService

log = logging.getLogger(__name__)


class MonitoringScheduler:
    def __init__(self, service: MonitoringService | None = None, poll_seconds: int = 30):
        self.service = service or MonitoringService()
        self.poll_seconds = max(15, int(poll_seconds))
        self._task = None
        self._stopped = False

    async def start(self):
        if self._task and not self._task.done():
            return
        self._stopped = False
        self._task = asyncio.create_task(self._loop(), name='autonomous-monitoring')

    async def stop(self):
        self._stopped = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self):
        while not self._stopped:
            try:
                # Keep incident workflow state fresh even when no source file changed.
                try:
                    # Bootstrap the incident schema before escalation. This is
                    # important on a fresh database and after registry.db reset.
                    from app.incidents.incident_service import IncidentService
                    IncidentService()
                    from app.incidents.escalation import IncidentEscalationService
                    IncidentEscalationService().evaluate()
                except Exception as exc:
                    log.warning('Incident escalation evaluation failed: %s', exc)
                for job in self.service.due_jobs():
                    try:
                        await asyncio.to_thread(self.service.check_job, job['job_id'])
                    except FileNotFoundError as exc:
                        # A deleted/moved local source should not crash or spam the
                        # monitor. Pause the job and leave the audit trail intact.
                        try:
                            self.service.set_enabled(job['job_id'], False)
                        except Exception:
                            pass
                        log.warning('Monitoring job %s paused: source missing: %s', job['job_id'], exc)
                    except Exception as exc:
                        log.warning('Monitoring job %s failed: %s', job['job_id'], exc)
            except Exception as exc:
                log.warning('Monitoring scheduler loop failed: %s', exc)
            await asyncio.sleep(self.poll_seconds)
