from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import Machine, Injection, InjectionParam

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
