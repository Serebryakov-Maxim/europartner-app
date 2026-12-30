from datetime import datetime
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from europartner.bot_MAX import bot_ERP
from main.models import RuntimeSettings
from tpa.models import Cycle


class Command(BaseCommand):
    help = 'Проверяет наличие свежих данных с контроллеров ТПА и уведомляет при отсутствии.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Только проверка и вывод, без рассылки в MAX и перезапуска службы.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        config = RuntimeSettings.objects.filter(pk=1).first()
        tpa_control = config.tpa_control if config else False

        if tpa_control != None and tpa_control == False:
            self.stdout.write('Проверку пропускаем')
            return

        obj = Cycle.objects.last()
        if obj == None:
            return

        tz = timezone.get_current_timezone()
        date_now = datetime.now().astimezone(tz)
        difference = date_now - obj.date
        total_seconds = difference.total_seconds()

        self.stdout.write('Количество секунд = ' + str(total_seconds))

        if total_seconds < 100:
            return

        subject = 'Нет данных с контроллеров ТПА!'
        message = 'Последние показания были ' + str(int(total_seconds)) + ' сек. назад'
        text = '<b>' + subject + '</b>' + '\n' + '<p>' + message + '</p>'

        if dry_run:
            self.stdout.write(self.style.WARNING(
                'Режим dry-run: уведомление и перезапуск службы не выполняются. ' + message
            ))
            return

        bot = bot_ERP()
        bot.send_message(settings.MAX_USER_ID_SEREBRYAKOV, text)
        bot.send_message(settings.MAX_USER_ID_LOGACHEV, text)

        self.stdout.write('Перезапуск скрипта')
        subprocess.run(['. /home/user/code/restart_raspberry_service/restart_service.sh'], shell=True)
