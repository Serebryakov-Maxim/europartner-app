from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render, redirect
from django.db import transaction
from django.db.models import Avg, Max, Q, Sum
from django.urls import reverse
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from .models import Machine, Cycle, Job, Event, MachineStatus, Employee, Injection, InjectionParam
from .serializers import MachineSerializer, JobSerializer, CycleSerializer, EventSerializer, MaсhineStatusSerializer, EmployeeSerializer, InjectionSerializer, InjectionParamValueSerializer
import builtins
import json
from datetime import datetime, timedelta
from django.http import JsonResponse
import pytz
from django.utils import timezone
from statistics import mean
from string import Template
import europartner.erp_exchange as erp

class StandartResultSetPagination(PageNumberPagination):
    page_size = 1000
    #page_size_query_param = 'page_size'

    def get_paginated_response(self, data):
        return Response({
            'count': self.page.paginator.count,
            'current_page': self.page.number,
            'num_pages': self.page.paginator.num_pages,
            #'per_page': self.page.paginator.per_page,
            'result': data,

        })
    
def list(request):
    machines_list = Machine.objects.order_by('id')

    for el in machines_list:
        el.operation_time = int(el.operation_time / 60)

    context = {'machines': machines_list}
    return render(request, 'tpa/list.html', context)

def machine_card(request, machine_id):
    """ Просмотр карточки станка """
    try:
        instance = Machine.objects.get(id=machine_id)
    except Exception as e:
        raise Http404("Станок не найден!")

    if request.method == 'POST':
        operation_time = request.POST['operation_time']
        instance.operation_time = int(operation_time) * 60 # в минутрах, переводим в секунды
        instance.save()
        return redirect('tpa:list')
    else:
        
        context = {'machine':instance, 'optime_min': int(instance.operation_time / 60)}
        return render(request, 'tpa/machine.html', context)

def delete_set_operation_time(request, machine_id):
    try:
        pass
    except:
        Http404('Ошибка')
    
    return render(request, "tpa/list.html")

def machine_last_data(request, machine_id):
    """ Просмотр последних данных с контроллера """
    tz = timezone.get_current_timezone()
    date_now = datetime.now().astimezone(tz)
    date_start = (date_now - timedelta(days=1))
    try:
        instance = Machine.objects.get(id=machine_id)
    except Exception as e:
        raise Http404("Станок не найдена!")

    cycles = Cycle.objects.filter(machine_id=machine_id, date__gte=date_start).order_by('-id')[:10]
    events = Event.objects.filter(machine_id=machine_id, date__gte=date_start).order_by('-id')[:10]

    context = {'machine':instance, 'cycles': cycles, 'events': events}
    return render(request, 'tpa/last_data.html', context)

def machine_job(request, machine_id):
    """ Просмотр задания """
    try:
        instance = Job.objects.get(machine_id=machine_id, status='Выполняется')
    except Exception as e:
        machine = Machine.objects.get(id=machine_id)
        context = {'machine': machine}
        return render(request, 'tpa/job_empty.html', context)
    
    data_str = instance.data_json
    data_json = json.loads(data_str)

    context = {'machine': instance.machine, 'job':instance, 'data_json':data_json}
    
    return render(request, 'tpa/job.html', context)

def setStatusMachine(request):
    """ Сохраняет введенные данные """
    if request.method == 'POST':
        json_b = request.body
        data_json = json.loads(json_b)
    
        machine_id = data_json['machine_id']
        status_id = data_json['status_id']


        mashine = Machine.objects.get(id=int(machine_id))
        status = MachineStatus.objects.get(id=int(status_id))

        mashine.status = status

        mashine.save()

        # Отправим запрос в ERP
        data = {'machine_id':machine_id, 'status_id':status_id, 'uuid_1C': status.uuid_1C}
        data_json = json.dumps(data)
        srv_tmpl = Template('http://$srv/$datebase/hs/django/TPA_machines/')
        res = erp.send_request(srv_tmpl, data_json)
        print(res)
    
    return redirect('/tpa/' + machine_id + '/job/')

class MachineListApiView(APIView):

    def get_object(self, id):
        '''Метод возвращает станок по id'''
        try:
            return Machine.objects.get(id=id)
        except Machine.DoesNotExist:
            return None

    # 1. List all
    def get(self, request, *args, **kwargs):
        '''Получить список станков'''
        machines = Machine.objects.all()
        serializer = MachineSerializer(machines, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
     # 2. Create / update
    
    def post(self, request, *args, **kwargs):
        '''Создание/обновление станков'''
        data = {
            'id': request.data.get('id'), 
            'name': request.data.get('name'),
            'full_job_description': request.data.get('full_job_description'),
            'status': request.data.get('status')
        }
        
        machine_instance = self.get_object(data['id'])
        if not machine_instance:
            serializer = MachineSerializer(data=data)
        else:
            serializer = MachineSerializer(instance = machine_instance, data=data, partial = True)
      
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class MachineDetailApiView(APIView):

    def get_object(self, machine_id):
        try:
            return Machine.objects.get(id=machine_id)
        except Machine.DoesNotExist:
            return None

    def get(self, request, machine_id, *args, **kwargs):
        machine = self.get_object(machine_id)
        if machine is None:
            return Response(
                {'error': 'Станок не найден'},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = MachineSerializer(machine)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
class JobListApiView(APIView):
    
    def get_object(self, id):
        '''Метод возвращает задание по id'''
        try:
            return Job.objects.get(id=id)
        except Job.DoesNotExist:
            return None
        
    def get_object_by_uuid(self, uuid_1C):
        '''Метод возвращает задание по uuid'''
        try:
            return Job.objects.get(uuid_1C=uuid_1C)
        except Job.DoesNotExist:
            return None
        
    def get_machine(self, id):
        '''Метод возвращает станок по id'''
        try:
            return Machine.objects.get(id=id)
        except Machine.DoesNotExist:
            return None
        
    @staticmethod
    def normalize_datetime(value):
        """1С присылает «пустую» дату как 0001-01-01 (выходит за минимум при приведении к UTC)."""
        if value is None:
            return None
        value = str(value).strip()
        if not value or value.startswith('0001-01-01'):
            return None
        return value
        
    # 1. List all
    def get(self, request, *args, **kwargs):
        '''Получить список заданий'''
        active = request.GET.get("active")
        machine_id = request.GET.get("machine_id")
        id = request.GET.get("id")
        uuid_1C = request.GET.get("uuid_1C")

        filter = {}
        if active != None:
            filter['status'] = 'Выполняется'
        if machine_id != None:
            filter['machine__id'] = machine_id
        if id != None:
            filter['id'] = id
        if uuid_1C != None:
            filter['uuid_1C'] = uuid_1C

        if len(filter):
            jobs = Job.objects.filter(**filter)
        else:
            jobs = Job.objects.all()

        serializer = JobSerializer(jobs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    # 2. Create / update
    def post(self, request, *args, **kwargs):
        '''Создание/обновление заданий'''
        data = {
            'uuid_1C':request.data.get('uuid_1C'), 
            'date': self.normalize_datetime(request.data.get('date')),
            'number': request.data.get('number'),
            'name': request.data.get('name'),
            'status': request.data.get('status'),
            'count_plan': request.data.get('count_plan'),
            'count_fact': request.data.get('count_fact'),
            'time_plan_ms': request.data.get('time_plan_ms'),
            'socket_plan': request.data.get('socket_plan'),
            'socket_fact': request.data.get('socket_fact'),
            'date_last_weighing': self.normalize_datetime(request.data.get('date_last_weighing')),
            'data_json': request.data.get('data_json'),
            'machine': request.data.get('machine')
        }

        # Если статус нового задание "Выполняется", значит в предыдущих нужно изменить статус на "Остановлен"
        if data['status'] == 'Выполняется':
            running_jobs = Job.objects.filter(machine__id=data['machine'], status='Выполняется')
            if len(running_jobs) > 0:
                for job in running_jobs:
                    job.status = 'Завершен'
                    job.save()
        
        job_instance = self.get_object_by_uuid(data['uuid_1C'])
        if not job_instance:
            serializer = JobSerializer(data=data)
        else:
            serializer = JobSerializer(instance = job_instance, data=data, partial = True)
      
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class JobSocketFactApiView(APIView):

    def get_object(self, uuid_1C):
        try:
            return Job.objects.get(uuid_1C=uuid_1C)
        except Job.DoesNotExist:
            return None

    def post(self, request, job_uuid, *args, **kwargs):
        job_instance = self.get_object(job_uuid)
        if not job_instance:
            return Response({'error': 'Job not found'}, status=status.HTTP_404_NOT_FOUND)

        socket_fact = request.data.get('socket_fact')
        if socket_fact is None:
            return Response({'error': 'socket_fact is required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            socket_fact = int(socket_fact)
        except (TypeError, ValueError):
            return Response({'error': 'socket_fact must be integer'}, status=status.HTTP_400_BAD_REQUEST)

        if socket_fact < 0:
            return Response({'error': 'socket_fact must be >= 0'}, status=status.HTTP_400_BAD_REQUEST)

        if socket_fact > job_instance.socket_plan:
            return Response(
                {'error': 'socket_fact must be <= socket_plan', 'socket_plan': job_instance.socket_plan},
                status=status.HTTP_400_BAD_REQUEST
            )

        job_instance.socket_fact = socket_fact
        job_instance.save(update_fields=['socket_fact'])

        # Передать изменение в 1С ERP
        data = {
            'uuid_1C': job_instance.uuid_1C,
            'socket_fact': socket_fact,
        }
        data_json = json.dumps(data)
        srv_tmpl = Template('http://$srv/$datebase/hs/django/TPA_jobs/')
        res = erp.send_request(srv_tmpl, data_json)
        print(res)

        serializer = JobSerializer(job_instance)
        return Response(serializer.data, status=status.HTTP_200_OK)

class CycleApiView(APIView):
    # 1. Get cycles  
    def get(self, request, *args, **kwargs):
        '''Получить список циклов'''
        id = request.GET.get("id")
        date_cycle_start = request.GET.get("date_start")
        date_cycle_end = request.GET.get("date_end")
        job = request.GET.get("job")
        page = request.GET.get("page")
        time_ms = request.GET.get("time_ms")

        # Соберем фильтр    
        filter = {}
        if date_cycle_start != None:
            filter['date__gte'] = date_cycle_start
        if date_cycle_end != None:
            filter['date__lt'] = date_cycle_end
        if id != None:
            filter['machine__id'] = id
        if job != None:
            filter['job__uuid_1C'] = job
        if time_ms != None:
            filter['time_ms__gte'] = time_ms

        # Получаем данные
        if len(filter):
            cycles = Cycle.objects.filter(**filter).order_by('id')
        else:
            cycles = Cycle.objects.all().order_by('-date')[:10]
        
        if page != None:
            paginator = StandartResultSetPagination()
            result_page = paginator.paginate_queryset(cycles, request)
            serializer = CycleSerializer(result_page, many=True)
            return paginator.get_paginated_response(serializer.data)
        else:
            serializer = CycleSerializer(cycles, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
    
    # 2. Create / update
    def post(self, request, *args, **kwargs):
        '''Создание циклов'''
        data = {
            'date': request.data.get('date'),
            'time_ms': request.data.get('time_ms'),
            'job': request.data.get('job'),
            'count': request.data.get('count'),
            'counter': request.data.get('counter'),
            'machine': request.data.get('machine')
        }
        # find job
        try:
            job_instance = Job.objects.get(machine_id=data['machine'], status='Выполняется')
        except:
            job_instance = Job.objects.get(uuid_1C='00000000-0000-0000-0000-000000000000')
        data['job'] = job_instance.id
        # find count
        if job_instance.socket_fact > 0:
            data['count'] = job_instance.socket_fact
        else:
            data['count'] = job_instance.socket_plan
        
        serializer = CycleSerializer(data=data)
      
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class EventApiView(APIView):
    # 1. Get events 
    def get(self, request, *args, **kwargs):
        '''Получить список событий'''
        machines = Event.objects.all().order_by('-date')[:10]
        serializer = EventSerializer(machines, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
     # 2. Create / update
    def post(self, request, *args, **kwargs):
        '''Создание событий'''
        data = {
            'date': request.data.get('date'),
            'machine': request.data.get('machine'),
            'type': request.data.get('type'),
            'data': request.data.get('data')
        }
        
        serializer = EventSerializer(data=data)
      
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class EffectCycleApiView(APIView):


    def find_avg_50_cycle(self, machine, job):
        avg_effect_time_ms = 0
        # соберем последние 50 циклов
        last_50_cycles = Cycle.objects.filter(machine=machine, job=job).order_by('-date')[:50]

        if last_50_cycles.count() > 0:
            # циклы есть, возьмем средний показатель времени
            avg_cycle = last_50_cycles.aggregate(Avg('time_ms'))
            avg_time_ms = avg_cycle['time_ms__avg']

            # найдем еффективное время цикла, всё что меньше среднего + 1 сек.
            list_time_ms = []
            for el in last_50_cycles:
                if el.time_ms < avg_time_ms*2:
                    list_time_ms.append(el.time_ms)

            avg_effect_time_ms = mean(list_time_ms)

        return avg_effect_time_ms
      
    def current_team_data(self, machine, job):
        tz = timezone.get_current_timezone()
        date_now = datetime.now().astimezone(tz)
        countstop_team = 0
        deviation1sec_team = 0

        if date_now.hour >= 8 and date_now.hour < 20:
            # дневная смена
            date_start = date_now.replace(hour=8, minute=0, second=0)
        elif date_now.hour >= 20:
            # ночная смена сегодня
            date_start = date_now.replace(hour=20, minute=0, second=0)
        elif date_now.hour < 8:
            # ночная смена сегодня
            date_start = (date_now - timedelta(days=1)).replace(hour=20, minute=0, second=0)
        else:
            pass

        cycle_objects = Cycle.objects.filter(machine=machine, job=job, date__gte=date_start)
        if cycle_objects.count() > 0:
            avg_cycle = cycle_objects.aggregate(Avg('time_ms'))
            avg_time_ms = avg_cycle['time_ms__avg']

            countstop_team = len(cycle_objects.filter(time_ms__gt=avg_time_ms*2))
            deviation1sec_team = len(cycle_objects.filter(time_ms__gt=avg_time_ms+1000))

        return {'countstop_team': countstop_team, 'deviation1sec_team': deviation1sec_team}

    def last_team_data(self, machine, job):
        tz = timezone.get_current_timezone()
        date_now = datetime.now().astimezone(tz)
        countstop_team = 0

        if date_now.hour >= 8 and date_now.hour < 20:
            # сейчас дневная смена, значит прошлая началась вчера
            date_start = (date_now - timedelta(days=1)).replace(hour=20, minute=0, second=0)
            date_stop = date_now.replace(hour=8, minute=0, second=0)

        elif date_now.hour >= 20:
            # ночная смена сегодня, значит прошлая сегодня с 8-ми
            date_start = date_now.replace(hour=8, minute=0, second=0)
            date_stop = date_now.replace(hour=20, minute=0, second=0)
        elif date_now.hour < 8:
            # ночная смена сегодня, значит прошлая началась вчера с 8-20
            date_start = (date_now - timedelta(days=1)).replace(hour=8, minute=0, second=0)
            date_stop = (date_now - timedelta(days=1)).replace(hour=20, minute=0, second=0)
        else:
            pass
        
        cycle_objects = Cycle.objects.filter(machine=machine, job=job, date__gte=date_start, date__lt=date_stop)
        if cycle_objects.count() > 0:
            avg_cycle = cycle_objects.aggregate(Avg('time_ms'))
            avg_time_ms = avg_cycle['time_ms__avg']
            
            countstop_team = len(cycle_objects.filter(time_ms__gt=avg_time_ms*2))

        return countstop_team

    def get(self, request, *args, **kwargs):
        tz = timezone.get_current_timezone()
        date_now = datetime.now().astimezone(tz)
        machines = []
        machines_list = Machine.objects.order_by('id')
        avg_cycle = 0

        for machine in machines_list:
            job = ''
            date = ''
            avg_effect_cycle = 0
            countstop_team = 0
            deviation1sec_team = 0
            countstop_last_team = 0
            socketplan = 0
            socketfact = 0
            timeplan_ms = 0
            
            try:
                # Поиск активного задания
                job_ob = Job.objects.get(machine=machine, status='Выполняется')
                # Найдем последний цикл
                cycle_ob = Cycle.objects.filter(machine=machine, date__gte=date_now - timedelta(hours=0, minutes=5)).order_by('-date')[:1]
                if cycle_ob.count() > 0:
                    date = cycle_ob[0].date.astimezone(tz)
                
                job = job_ob.uuid_1C
                avg_effect_cycle = self.find_avg_50_cycle(machine, job_ob)
                
                stop_team = self.current_team_data(machine, job_ob)
                countstop_team = stop_team['countstop_team']
                deviation1sec_team = stop_team['deviation1sec_team']
                
                countstop_last_team = self.last_team_data(machine, job_ob)

                socketplan = job_ob.socket_plan
                socketfact = job_ob.socket_fact 
                timeplan_ms = int(job_ob.time_plan_ms * 1000)

            except Job.DoesNotExist:
                pass

            machine_info = {'machine_id': machine.id, 
                                    'job_id': job, 
                                    'last_date_cycle': date, 
                                    'avg_effect_cycle': avg_effect_cycle,
                                    'countstop_team': countstop_team,
                                    'deviation1sec_team': deviation1sec_team,
                                    'countstop_last_team': countstop_last_team,
                                    'job_timeplan_ms': timeplan_ms,
                                    'job_socketplan': socketplan,
                                    'job_socketfact': socketfact}

            machines.append(machine_info)

        return JsonResponse(machines, safe=False)
    
class QuantProdApiView(APIView):
    '''Возвращает количество штук, выпущеных по заданию'''
    def get(self, request, *args, **kwargs):
        id = request.GET.get("id")
        date_cycle = request.GET.get("date")
        job = request.GET.get("job")
        cycles = Cycle.objects.filter(machine__id = id, date__gte = date_cycle, job__uuid_1C = job).aggregate(Sum('count'))

        return JsonResponse(cycles, safe=False)
    
class TimeProdApiView(APIView):
    '''Возвращает сумму времени циклов'''
    def get(self, request, *args, **kwargs):
        id = request.GET.get("id")
        date_cycle = request.GET.get("date")
        job = request.GET.get("job")
        cycles = Cycle.objects.filter(machine__id = id, date__gte = date_cycle, job__uuid_1C = job).aggregate(Sum('time_ms'))

        return JsonResponse(cycles, safe=False)
    
class FirstCycleOnDateApiView(APIView):
    '''Возвращает первый цикл'''
    def get(self, request, *args, **kwargs):
        id = request.GET.get("id")
        date_start_cycle = request.GET.get("date_start")
        date_end_cycle = request.GET.get("date_end")
        job = request.GET.get("job")
        
        if date_end_cycle == "":
            date_end_cycle = datetime.now()

        cycles = Cycle.objects.filter(date__gte = date_start_cycle, date__lte = date_end_cycle, job__uuid_1C = job).order_by('date')[:1]

        serializer = CycleSerializer(cycles, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
class LastCycleOnDateApiView(APIView):
    '''Возвращает последний цикл'''
    def get(self, request, *args, **kwargs):
        id = request.GET.get("id")
        date_start_cycle = request.GET.get("date_start")
        date_end_cycle = request.GET.get("date_end")
        job = request.GET.get("job")
        
        if date_end_cycle == "":
            date_end_cycle = datetime.now()

        cycles = Cycle.objects.filter(date__gte = date_start_cycle, date__lte = date_end_cycle, job__uuid_1C = job).order_by('-date')[:1]

        serializer = CycleSerializer(cycles, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
class AvgCycleOnDateApiView(APIView):
    '''Возвращает средниее время цикла'''
    def get(self, request, *args, **kwargs):
        id = request.GET.get("id")
        date_start_cycle = request.GET.get("date_start")
        date_end_cycle = request.GET.get("date_end")
        job = request.GET.get("job")

        if date_end_cycle == "":
            date_end_cycle = datetime.now()

        job_ob = Job.objects.get(uuid_1C=job)
        plan_cycle = job_ob.time_plan_ms * 1000

        cycles = Cycle.objects.filter(date__gte = date_start_cycle, date__lte = date_end_cycle, job__uuid_1C = job, time_ms__lte = plan_cycle*2).aggregate(Avg('time_ms'))

        return JsonResponse(cycles, safe=False)
              
class MachineOperationTimeApiView(APIView):
    
    def get(self, request, machine_id):
        try:
            instance = Machine.objects.get(id=machine_id)
        except Machine.DoesNotExist:
            return Http404('Ошибка')
        
        data = {'operation_time': instance.operation_time}

        return JsonResponse(data, safe=False)
    
    def post(self, request, machine_id):
        try:
            instance = Machine.objects.get(id=machine_id)
        except Machine.DoesNotExist:
            return Http404('Ошибка')
        
        instance.operation_time = request.data.get('operation_time')
        instance.save()

        return Response("Значение наработки установлено", status=status.HTTP_201_CREATED)
    
    def put(self, request, machine_id):
        try:
            instance = Machine.objects.get(id=machine_id)
        except Machine.DoesNotExist:
            return Http404('Ошибка')
        
        instance.operation_time = instance.operation_time + request.data.get('operation_time')
        instance.save()

        return Response("Значение наработки обновлено", status=status.HTTP_201_CREATED)

def machine_status(request):
    roots = MachineStatus.objects.filter(parent__isnull=True).order_by('name')
    return render(request, 'tpa/status.html', {'roots': roots})        

class MachineStatusListApiView(APIView):
    
    def get_object(self, id):
        '''Метод возвращает станок по id'''
        try:
            return MachineStatus.objects.get(id=id)
        except MachineStatus.DoesNotExist:
            return None

    # 1. List all
    def get(self, request, *args, **kwargs):
        '''Получить список станков'''
        machines = MachineStatus.objects.all()
        serializer = MaсhineStatusSerializer(machines, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
     # 2. Create / update
    def post(self, request, *args, **kwargs):
        '''Создание/обновление статусов станков'''
        data = {
            'id': request.data.get('id'), 
            'name': request.data.get('name'),
            'parent': request.data.get('parent'),
            'uuid_1C': request.data.get('uuid_1C'),
            'group': request.data.get('group'),
        }
        
        status_instance = self.get_object(data['id'])
        if not status_instance:
            serializer = MaсhineStatusSerializer(data=data)
        else:
            serializer = MaсhineStatusSerializer(instance = status_instance, data=data, partial = True)
      
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class EmployeeListApiView(APIView):

    def get_object(self, uuid_1C):
            '''Метод возвращает сотрудника по id'''
            try:
                return Employee.objects.get(uuid_1C=uuid_1C)
            except Employee.DoesNotExist:
                return None
    
    def get(self, request, *args, **kwargs):
        employees = Employee.objects.all()
        serializer = EmployeeSerializer(employees, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        '''Создание/обновление сотрудников'''
        data = {
            'uuid_1C': request.data.get('uuid_1C'), 
            'name': request.data.get('name'),
            'pincode': request.data.get('pincode')
            }
            
        empl_instance = self.get_object(data['uuid_1C'])
        if not empl_instance:
            serializer = EmployeeSerializer(data=data)
        else:
            serializer = EmployeeSerializer(instance = empl_instance, data=data, partial = True)
          
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
    
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class InjectionApiView(APIView):
    '''Приём и просмотр данных впрысков ТПА'''
    def get(self, request, *args, **kwargs):
        '''Получить список впрысков'''
        tpaid = request.GET.get('tpaid')
        date_start = request.GET.get('date_start')
        date_end = request.GET.get('date_end')
        page = request.GET.get('page')

        injections = Injection.objects.select_related('machine').prefetch_related('param_rows').order_by('-server_ts')
        if tpaid is not None:
            try:
                injections = injections.filter(machine_id=int(tpaid))
            except ValueError:
                return Response({'error': 'tpaid must be integer'}, status=status.HTTP_400_BAD_REQUEST)
        if date_start is not None:
            injections = injections.filter(server_ts__gte=date_start)
        if date_end is not None:
            injections = injections.filter(server_ts__lte=date_end)

        if page is not None:
            paginator = StandartResultSetPagination()
            result_page = paginator.paginate_queryset(injections, request)
            serializer = InjectionSerializer(result_page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = InjectionSerializer(injections[:10], many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        '''Создание/обновление впрысков (один объект или массив)'''
        is_batch = isinstance(request.data, builtins.list)
        items = request.data if is_batch else [request.data]

        serializers_list = []
        errors = []
        for index, item in enumerate(items):
            serializer = InjectionSerializer(data=item)
            if serializer.is_valid():
                serializers_list.append(serializer)
            else:
                errors.append({'index': index, 'errors': serializer.errors})

        if errors:
            return Response(errors if is_batch else errors[0]['errors'], status=status.HTTP_400_BAD_REQUEST)

        created_count = 0
        results = []
        with transaction.atomic():
            for serializer in serializers_list:
                instance, created = serializer.upsert()
                if created:
                    created_count += 1
                results.append(InjectionSerializer(instance).data)

        response_data = results if is_batch else results[0]
        return Response(response_data, status=status.HTTP_201_CREATED if created_count else status.HTTP_200_OK)

class InjectionParamApiView(APIView):
    '''Получение значений параметров впрысков'''
    def get(self, request, *args, **kwargs):
        '''Получить ряд точек параметров по фильтрам'''
        tpaid = request.GET.get('tpaid')
        codes = request.GET.getlist('code')
        date_start = request.GET.get('date_start')
        date_end = request.GET.get('date_end')
        last = request.GET.get('last', '').lower() in ('1', 'true', 'yes')
        page = request.GET.get('page')

        params = InjectionParam.objects.select_related('injection__machine').order_by('-injection__server_ts', 'code')
        if tpaid is not None:
            try:
                params = params.filter(injection__machine_id=int(tpaid))
            except ValueError:
                return Response({'error': 'tpaid must be integer'}, status=status.HTTP_400_BAD_REQUEST)

        code_list = []
        for item in codes:
            code_list.extend([el.strip() for el in item.split(',') if el.strip()])
        if code_list:
            params = params.filter(code__in=code_list)
        if date_start is not None:
            params = params.filter(injection__server_ts__gte=date_start)
        if date_end is not None:
            params = params.filter(injection__server_ts__lte=date_end)

        if last:
            # SQLite не поддерживает DISTINCT ON: находим последнюю метку по (станок, код)
            last_pairs = builtins.list(
                params.select_related(None).order_by()
                      .values('injection__machine_id', 'code')
                      .annotate(last_ts=Max('injection__server_ts'))
                      .values_list('injection__machine_id', 'code', 'last_ts')
            )
            query = Q()
            for machine_id, code, last_ts in last_pairs:
                query |= Q(injection__machine_id=machine_id, code=code, injection__server_ts=last_ts)
            params = params.filter(query) if last_pairs else params.none()

        if page is not None:
            paginator = StandartResultSetPagination()
            result_page = paginator.paginate_queryset(params, request)
            serializer = InjectionParamValueSerializer(result_page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = InjectionParamValueSerializer(params[:100], many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)