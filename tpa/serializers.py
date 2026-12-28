from collections.abc import Mapping
from datetime import datetime
import re

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from .models import Machine, Job, Cycle, Event, MachineStatus, Employee, Injection, InjectionParam

class MachineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Machine
        fields = ['id','name', 'full_job_description', 'operation_time', 'status']

class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = ['id','uuid_1C','date','number','name','status','count_plan','count_fact','time_plan_ms','socket_plan','socket_fact','date_last_weighing','data_json', 'machine']

class CycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cycle
        fields = ['date','time_ms','machine','job','count','counter']

class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = ['date','machine','type','data']

class MaсhineStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = MachineStatus
        fields = ['id','name','parent','uuid_1C', 'group']

class EmployeeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Employee
        fields = ['name', 'uuid_1C', 'pincode']

class InjectionParamSerializer(serializers.ModelSerializer):
    class Meta:
        model = InjectionParam
        fields = ['code', 'value', 'unit']

class InjectionParamValueSerializer(serializers.ModelSerializer):
    """Строка параметра для выдачи рядом с временными метками впрыска."""
    injection_id = serializers.IntegerField(source='injection.id', read_only=True)
    tpaid = serializers.IntegerField(source='injection.machine_id', read_only=True)
    server_ts = serializers.DateTimeField(source='injection.server_ts', read_only=True)
    machine_ts = serializers.DateTimeField(source='injection.machine_ts', read_only=True)

    class Meta:
        model = InjectionParam
        fields = ['injection_id', 'tpaid', 'server_ts', 'machine_ts', 'code', 'value', 'unit']

class InjectionSerializer(serializers.ModelSerializer):
    """Принимает JSON протокола впрыска и разворачивает params/units в строки InjectionParam."""
    tpaid = serializers.IntegerField(write_only=True, min_value=1)
    machine = serializers.PrimaryKeyRelatedField(read_only=True)
    params = serializers.DictField(write_only=True, required=False)
    units = serializers.DictField(write_only=True, required=False)
    param_rows = InjectionParamSerializer(many=True, required=False)

    class Meta:
        model = Injection
        fields = ['id', 'tpaid', 'machine', 'machine_serial', 'machine_model',
                  'server_ts', 'machine_ts', 'params', 'units', 'param_rows', 'created_at']
        read_only_fields = ['id', 'created_at']

    @staticmethod
    def normalize_machine_ts(value):
        """Время контроллера может быть без пояса или в формате '14:56:16 28.12.2026'."""
        if value is None:
            return None
        value = str(value).strip()
        if not value:
            return None

        parsed = parse_datetime(value)
        if parsed is None:
            for fmt in ('%H:%M:%S %d.%m.%Y', '%H:%M %d.%m.%Y', '%d.%m.%Y %H:%M:%S',
                        '%Y-%m-%d %H:%M:%S', '%d.%m.%Y'):
                try:
                    parsed = datetime.strptime(value, fmt)
                    break
                except ValueError:
                    continue
        if parsed is None:
            # Часы контроллера могут быть сбиты: не блокируем запись, server_ts — основной ключ.
            return None
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
        return parsed

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            raise serializers.ValidationError('Ожидается объект JSON')

        raw_params = data.get('params')
        if not isinstance(raw_params, dict) or not raw_params:
            raise serializers.ValidationError({'params': 'Ожидается непустой объект параметров'})

        param_rows = []
        for code, value in raw_params.items():
            code = str(code).strip()
            if not code:
                raise serializers.ValidationError({'params': 'Код параметра не может быть пустым'})
            try:
                num = float(str(value).strip().replace(',', '.'))
            except (TypeError, ValueError):
                raise serializers.ValidationError({'params': 'Некорректное значение параметра "' + code + '"'})
            param_rows.append({'code': code, 'value': num})

        raw_units = data.get('units') or {}
        if not isinstance(raw_units, dict):
            raise serializers.ValidationError({'units': 'Ожидается объект единиц измерения'})
        units = {str(k).strip(): ('' if v is None else str(v).strip()) for k, v in raw_units.items()}
        for row in param_rows:
            row['unit'] = units.get(row['code'], '')

        server_ts = str(data.get('server_ts') or '').strip()
        if not server_ts:
            raise serializers.ValidationError({'server_ts': 'Обязательное поле'})
        if not re.search(r'(Z|[+-]\d{2}:?\d{2})$', server_ts, re.IGNORECASE):
            raise serializers.ValidationError({'server_ts': 'server_ts должен содержать часовой пояс (ISO 8601)'})

        normalized = {
            'tpaid': data.get('tpaid'),
            'machine_serial': data.get('machine_serial') or '',
            'machine_model': data.get('machine_model') or '',
            'server_ts': server_ts,
            'machine_ts': self.normalize_machine_ts(data.get('machine_ts')),
            'param_rows': param_rows,
        }
        result = super().to_internal_value(normalized)

        tpaid = result.pop('tpaid')
        try:
            result['machine'] = Machine.objects.get(id=tpaid)
        except Machine.DoesNotExist:
            raise serializers.ValidationError({'tpaid': 'Станок с номером {} не найден'.format(tpaid)})
        return result

    def to_representation(self, instance):
        data = super().to_representation(instance)
        params = {}
        units = {}
        for row in instance.param_rows.all():
            params[row.code] = row.value
            if row.unit:
                units[row.code] = row.unit
        data['tpaid'] = instance.machine_id
        data['params'] = params
        data['units'] = units
        return data

    @transaction.atomic
    def create(self, validated_data):
        param_rows = validated_data.pop('param_rows', [])
        injection = Injection.objects.create(**validated_data)
        InjectionParam.objects.bulk_create([
            InjectionParam(injection=injection, **row) for row in param_rows
        ])
        return injection

    @transaction.atomic
    def update(self, instance, validated_data):
        param_rows = validated_data.pop('param_rows', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if param_rows is not None:
            instance.param_rows.all().delete()
            InjectionParam.objects.bulk_create([
                InjectionParam(injection=instance, **row) for row in param_rows
            ])
        return instance

    def upsert(self):
        """Создать или обновить впрыск по ключу (machine, server_ts)."""
        instance = Injection.objects.filter(
            machine=self.validated_data['machine'],
            server_ts=self.validated_data['server_ts'],
        ).first()
        if instance is None:
            return self.create(self.validated_data), True
        return self.update(instance, self.validated_data), False
