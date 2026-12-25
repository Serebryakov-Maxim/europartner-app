from rest_framework import serializers
from .models import Machine, Job, Cycle, Event, MachineStatus, Employee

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