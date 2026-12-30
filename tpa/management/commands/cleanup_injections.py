from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from tpa.models import Injection


class Command(BaseCommand):
    help = 'Удаляет данные впрысков (Injection и InjectionParam) старше заданного срока.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=getattr(settings, 'INJECTION_RETENTION_DAYS', 183),
            help='Срок хранения в днях (по умолчанию из INJECTION_RETENTION_DAYS или 183).',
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

        qs = Injection.objects.filter(server_ts__lt=cutoff)
        injection_count = qs.count()

        self.stdout.write('Граница хранения: {cutoff} (дней: {days}, dry_run={dry_run})'.format(
            cutoff=cutoff.isoformat(),
            days=days,
            dry_run=dry_run,
        ))
        self.stdout.write('Впрысков к удалению: {count}'.format(count=injection_count))

        if dry_run:
            self.stdout.write(self.style.WARNING('Режим dry-run: данные не удалены.'))
            return

        deleted_total = 0
        deleted_details = {}
        while True:
            ids = list(qs.order_by('pk').values_list('pk', flat=True)[:1000])
            if not ids:
                break
            deleted, details = Injection.objects.filter(pk__in=ids).delete()
            deleted_total += deleted
            for key, value in details.items():
                deleted_details[key] = deleted_details.get(key, 0) + value

        self.stdout.write(self.style.SUCCESS(
            'Удалено объектов: {total}. Детали: {details}'.format(
                total=deleted_total,
                details=deleted_details,
            )
        ))
