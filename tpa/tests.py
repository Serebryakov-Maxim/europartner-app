from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from django.utils import timezone
from rest_framework.test import APIClient
from .models import Machine, Injection, InjectionParam, Cycle, Job, Event

class InjectionApiTests(TestCase):
    def setUp(self):
        self.machine = Machine.objects.create(id=7, name='ТПА-7')
        self.client = APIClient()
        self.payload = {
            'tpaid': 7,
            'server_ts': '2026-12-28T15:21:19+03:00',
            'machine_ts': '2026-12-28T14:56:16',
            'params': {
                'ZDx': 1.86,
                'ZUs': 0.49,
                'APVs': 546.0,
                'FZx': 120.5,
                'ZSx': 19.50,
                'ACPx': 7.63,
                'H1x': 37.7,
                'H8x': 45.8,
                'Ms': 87.9,
            },
            'units': {
                'ZDx': 's',
                'ZUs': 's',
                'APVs': 'bar',
                'FZx': 'bar',
                'ZSx': 's',
                'ACPx': 'cmi',
                'H1x': '°C',
                'H8x': '°C',
                'Ms': 'Nm',
            },
        }

    def test_post_creates_injection_and_param_rows(self):
        response = self.client.post('/tpa/api/injection/', self.payload, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Injection.objects.count(), 1)
        self.assertEqual(InjectionParam.objects.count(), 9)

        injection = Injection.objects.get()
        self.assertEqual(injection.machine_id, 7)
        self.assertEqual(timezone.localtime(injection.server_ts).isoformat(), '2026-12-28T15:21:19+03:00')
        self.assertEqual(timezone.localtime(injection.machine_ts).isoformat(), '2026-12-28T14:56:16+03:00')

        zdx = injection.param_rows.get(code='ZDx')
        self.assertAlmostEqual(zdx.value, 1.86)
        self.assertEqual(zdx.unit, 's')
        self.assertEqual(response.data['tpaid'], 7)
        self.assertAlmostEqual(response.data['params']['Ms'], 87.9)
        self.assertEqual(response.data['units']['H1x'], '°C')

    def test_repeat_post_updates_and_replaces_param_rows(self):
        self.client.post('/tpa/api/injection/', self.payload, format='json')
        payload = dict(self.payload, params={'ZDx': 2.5, 'NEWx': 10.0}, units={'NEWx': 'bar'})
        response = self.client.post('/tpa/api/injection/', payload, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Injection.objects.count(), 1)
        self.assertEqual(list(InjectionParam.objects.values_list('code', flat=True)), ['NEWx', 'ZDx'])
        self.assertAlmostEqual(InjectionParam.objects.get(code='NEWx').value, 10.0)
        self.assertEqual(InjectionParam.objects.get(code='NEWx').unit, 'bar')
        self.assertEqual(InjectionParam.objects.get(code='ZDx').unit, '')

    def test_post_batch_and_atomic_on_error(self):
        payload2 = dict(self.payload, server_ts='2026-12-28T15:22:19+03:00')
        response = self.client.post('/tpa/api/injection/', [self.payload, payload2], format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Injection.objects.count(), 2)

        bad = dict(self.payload, server_ts='2026-12-28T15:23:19+03:00', params={})
        response = self.client.post('/tpa/api/injection/', [dict(self.payload, server_ts='2026-12-28T15:24:19+03:00'), bad], format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Injection.objects.count(), 2)

    def test_custom_codes_and_comma_values(self):
        payload = dict(self.payload, params={'X1': '19,50', 'H8x': 45.8}, units={'H8x': '°C'})
        response = self.client.post('/tpa/api/injection/', payload, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertAlmostEqual(InjectionParam.objects.get(code='X1').value, 19.5)
        self.assertEqual(InjectionParam.objects.get(code='X1').unit, '')

    def test_machine_ts_formats_and_bad_clock(self):
        payload = dict(self.payload, machine_ts='14:56:16 28.12.2026', server_ts='2026-12-28T15:21:20+03:00')
        response = self.client.post('/tpa/api/injection/', payload, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(timezone.localtime(Injection.objects.get().machine_ts).isoformat(), '2026-12-28T14:56:16+03:00')

        payload = dict(self.payload, machine_ts='bad clock', server_ts='2026-12-28T15:21:21+03:00')
        response = self.client.post('/tpa/api/injection/', payload, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(Injection.objects.order_by('-server_ts').first().machine_ts)

    def test_unknown_machine_and_invalid_server_ts(self):
        response = self.client.post('/tpa/api/injection/', dict(self.payload, tpaid=99), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('tpaid', response.data)

        response = self.client.post('/tpa/api/injection/', dict(self.payload, server_ts='2026-12-28T15:21:19'), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('server_ts', response.data)

    def test_get_list_and_filters(self):
        self.client.post('/tpa/api/injection/', self.payload, format='json')
        response = self.client.get('/tpa/api/injection/?tpaid=7&page=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['result'][0]['tpaid'], 7)
        self.assertEqual(response.data['result'][0]['units']['Ms'], 'Nm')

class InjectionParamApiTests(TestCase):
    def setUp(self):
        self.machine = Machine.objects.create(id=7, name='ТПА-7')
        self.client = APIClient()
        self.payload1 = {
            'tpaid': 7,
            'server_ts': '2026-12-28T15:21:19+03:00',
            'machine_ts': '2026-12-28T14:56:16',
            'params': {'ZDx': 1.86, 'APVs': 546.0},
            'units': {'ZDx': 's', 'APVs': 'bar'},
        }
        self.payload2 = {
            'tpaid': 7,
            'server_ts': '2026-12-28T15:25:19+03:00',
            'machine_ts': '2026-12-28T15:00:16',
            'params': {'ZDx': 2.10, 'APVs': 550.5},
            'units': {'ZDx': 's', 'APVs': 'bar'},
        }
        self.client.post('/tpa/api/injection/', [self.payload1, self.payload2], format='json')

    def test_params_rows_and_filters(self):
        response = self.client.get('/tpa/api/injection/params/?tpaid=7&code=APVs,FZx')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual([el['code'] for el in response.data], ['APVs', 'APVs'])
        self.assertAlmostEqual(response.data[0]['value'], 550.5)
        self.assertEqual(response.data[0]['unit'], 'bar')
        self.assertEqual(response.data[0]['tpaid'], 7)
        self.assertEqual(response.data[0]['server_ts'], '2026-12-28T15:25:19+03:00')

        response = self.client.get('/tpa/api/injection/params/?code=ZDx&code=APVs&date_start=2026-12-28T15:22:00%2B03:00')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(set(el['code'] for el in response.data), {'ZDx', 'APVs'})

    def test_params_last_mode(self):
        response = self.client.get('/tpa/api/injection/params/?tpaid=7&last=true')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(set(el['code'] for el in response.data), {'ZDx', 'APVs'})
        values = {el['code']: el['value'] for el in response.data}
        self.assertAlmostEqual(values['ZDx'], 2.10)
        self.assertAlmostEqual(values['APVs'], 550.5)

    def test_params_pagination_and_bad_tpaid(self):
        response = self.client.get('/tpa/api/injection/params/?tpaid=7&page=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 4)
        self.assertEqual(len(response.data['result']), 4)
        self.assertEqual(response.data['current_page'], 1)

        response = self.client.get('/tpa/api/injection/params/?tpaid=abc')
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.data)

class CleanupInjectionsCommandTests(TestCase):
    def setUp(self):
        self.machine = Machine.objects.create(id=7, name='ТПА-7')
        self.now = timezone.now()

    def create_injection(self, server_ts, code='ZDx', value=1.0):
        injection = Injection.objects.create(machine=self.machine, server_ts=server_ts)
        InjectionParam.objects.create(injection=injection, code=code, value=value, unit='s')
        return injection

    def test_deletes_old_injections_and_cascades_params(self):
        old = self.create_injection(self.now - timedelta(days=184))
        fresh = self.create_injection(self.now - timedelta(days=10), code='APVs', value=500)

        out = StringIO()
        call_command('cleanup_injections', stdout=out)

        self.assertFalse(Injection.objects.filter(id=old.id).exists())
        self.assertTrue(Injection.objects.filter(id=fresh.id).exists())
        self.assertFalse(InjectionParam.objects.filter(injection_id=old.id).exists())
        self.assertTrue(InjectionParam.objects.filter(injection_id=fresh.id).exists())
        self.assertIn('Удалено объектов', out.getvalue())

    def test_cutoff_boundary_not_deleted(self):
        fixed_now = self.now
        boundary = self.create_injection(fixed_now - timedelta(days=183))
        older = self.create_injection(fixed_now - timedelta(days=183, seconds=1), code='APVs', value=500)
        with patch('django.utils.timezone.now', return_value=fixed_now):
            call_command('cleanup_injections')
        self.assertTrue(Injection.objects.filter(id=boundary.id).exists())
        self.assertFalse(Injection.objects.filter(id=older.id).exists())

    def test_dry_run_does_not_delete(self):
        old = self.create_injection(self.now - timedelta(days=200))
        out = StringIO()
        call_command('cleanup_injections', dry_run=True, stdout=out)

        self.assertTrue(Injection.objects.filter(id=old.id).exists())
        self.assertTrue(InjectionParam.objects.filter(injection_id=old.id).exists())
        self.assertIn('dry-run', out.getvalue())

    def test_other_tpa_models_not_touched(self):
        self.create_injection(self.now - timedelta(days=200))
        job = Job.objects.create(
            uuid_1C='job-1', date=self.now - timedelta(days=400), number='1', name='Job',
            status='Выполняется', count_plan=10, count_fact=1, time_plan_ms=1.0,
            socket_plan=1, socket_fact=0, data_json='{}', machine=self.machine,
        )
        cycle = Cycle.objects.create(
            date=self.now - timedelta(days=400), time_ms=1000, machine=self.machine,
            job=job, count=1, counter=1,
        )

        call_command('cleanup_injections')

        self.assertEqual(Injection.objects.count(), 0)
        self.assertTrue(Job.objects.filter(id=job.id).exists())
        self.assertTrue(Cycle.objects.filter(id=cycle.id).exists())

class CleanupCyclesCommandTests(TestCase):
    def setUp(self):
        self.machine = Machine.objects.create(id=7, name='ТПА-7')
        self.job = Job.objects.create(
            uuid_1C='job-1', date=timezone.now(), number='1', name='Job',
            status='Выполняется', count_plan=10, count_fact=1, time_plan_ms=1.0,
            socket_plan=1, socket_fact=0, data_json='{}', machine=self.machine,
        )
        self.now = timezone.now()

    def create_cycle(self, date, counter=1):
        return Cycle.objects.create(
            date=date, time_ms=1000, machine=self.machine,
            job=self.job, count=1, counter=counter,
        )

    def test_deletes_old_cycles(self):
        old = self.create_cycle(self.now - timedelta(days=1826), counter=1)
        fresh = self.create_cycle(self.now - timedelta(days=10), counter=2)

        out = StringIO()
        call_command('cleanup_cycles', stdout=out)

        self.assertFalse(Cycle.objects.filter(id=old.id).exists())
        self.assertTrue(Cycle.objects.filter(id=fresh.id).exists())
        self.assertIn('Удалено объектов', out.getvalue())

    def test_cutoff_boundary_not_deleted(self):
        fixed_now = self.now
        boundary = self.create_cycle(fixed_now - timedelta(days=1825), counter=1)
        older = self.create_cycle(fixed_now - timedelta(days=1825, seconds=1), counter=2)
        with patch('django.utils.timezone.now', return_value=fixed_now):
            call_command('cleanup_cycles')
        self.assertTrue(Cycle.objects.filter(id=boundary.id).exists())
        self.assertFalse(Cycle.objects.filter(id=older.id).exists())

    def test_dry_run_does_not_delete(self):
        old = self.create_cycle(self.now - timedelta(days=2000))
        out = StringIO()
        call_command('cleanup_cycles', dry_run=True, stdout=out)

        self.assertTrue(Cycle.objects.filter(id=old.id).exists())
        self.assertIn('dry-run', out.getvalue())

    def test_other_tpa_models_not_touched(self):
        self.create_cycle(self.now - timedelta(days=2000))
        event = Event.objects.create(date=self.now - timedelta(days=2000), machine=self.machine, type='test', data='x')
        injection = Injection.objects.create(machine=self.machine, server_ts=self.now - timedelta(days=10))

        call_command('cleanup_cycles')

        self.assertEqual(Cycle.objects.count(), 0)
        self.assertTrue(Job.objects.filter(id=self.job.id).exists())
        self.assertTrue(Machine.objects.filter(id=self.machine.id).exists())
        self.assertTrue(Event.objects.filter(id=event.id).exists())
        self.assertTrue(Injection.objects.filter(id=injection.id).exists())
