import time

from django.core.management.base import BaseCommand

from words import ai
from words.models import Job


class Command(BaseCommand):
    help = "Run AI jobs one by one, forever (the dutchworkbook-jobs service)."

    def handle(self, *args, **options):
        # Only this process runs jobs, so a job still marked running was cut off by a restart.
        Job.objects.filter(status=Job.Status.RUNNING).update(status=Job.Status.QUEUED)
        while True:
            job = ai.next_job()
            if job:
                ai.process(job)
            else:
                time.sleep(2)
