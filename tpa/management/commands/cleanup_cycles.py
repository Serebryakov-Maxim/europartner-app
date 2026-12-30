from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from tpa.models import Cycle


class Command(BaseCommand):
    help = 'Удаляет данные циклов (Cycle) старше заданного срока.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=getattr(settings, 'CYCLE_RETENTION_DAYS', 1825),
            help='Срок хранения в днях (по умолчанию из CYCLE_RETENTION_DAYS или 1825).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Показать объём к удалению без фактического удаления.',
        )

    def handle(self, *args, **options):
        days = options['days']
        dry_run = options['dry_run']
        cutoff = timezone.now() - timedelta(days=days)

        qs = Cycle.objects.filter(date__lt=cutoff)
        cycle_count = qs.count()

        self.stdout.write('Граница хранения: {cutoff} (дней: {days}, dry_run={dry_run})'.format(
            cutoff=cutoff.isoformat(),
            days=days,
            dry_run=dry_run,
        ))
        self.stdout.write('Циклов к удалению: {count}'.format(count=cycle_count))

        if dry_run:
            self.stdout.write(self.style.WARNING('Режим dry-run: данные не удалены.'))
            return

        deleted_total = 0
        deleted_details = {}
        while True:
            ids = list(qs.order_by('pk').values_list('pk', flat=True)[:1000])
            if not ids:
                break
            deleted, details = Cycle.objects.filter(pk__in=ids).delete()
            deleted_total += deleted
            for key, value in details.items():
                deleted_details[key] = deleted_details.get(key, 0) + value

        self.stdout.write(self.style.SUCCESS(
            'Удалено объектов: {total}. Детали: {details}'.format(
                total=deleted_total,
                details=deleted_details,
            )
        ))
