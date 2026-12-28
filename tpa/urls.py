from django.contrib import admin
from django.urls import path
from . import views


app_name = 'tpa'

urlpatterns = [
    # --- HTML-страницы ---
    path('', views.list, name='list'),
    path('<int:machine_id>', views.machine_card, name='machine_card'),
    path('<int:machine_id>/last_data/', views.machine_last_data, name='machine_last_data'),
    path('<int:machine_id>/job/', views.machine_job, name='machine_job'),
    path('status', views.machine_status, name='status'),
    path('setStatusMachine/', views.setStatusMachine, name='setStatusMachine'),

    # --- API: станки ---
    path('api/machine/', views.MachineListApiView.as_view(), name='api-machine-list'),
    path('api/machine/<int:machine_id>/', views.MachineDetailApiView.as_view(), name='api-machine-detail'),
    path('api/machine/<int:machine_id>/operation_time/', views.MachineOperationTimeApiView.as_view(), name='api-machine-operation-time'),
    path('api/machine_statuses/', views.MachineStatusListApiView.as_view(), name='api-machine-statuses'),

    # --- API: работы / циклы ---
    path('api/job/', views.JobListApiView.as_view(), name='api-job-list'),
    path('api/job/<str:job_uuid>/socket_fact/', views.JobSocketFactApiView.as_view(), name='api-job-socket-fact'),
    path('api/cycle/', views.CycleApiView.as_view(), name='api-cycle'),
    path('api/cycle/list/', views.CycleApiView.as_view(), name='api-cycle-list'),
    path('api/quantity_by_job/', views.QuantProdApiView.as_view(), name='api-quantity-by-job'),
    path('api/effect_cycle/', views.EffectCycleApiView.as_view(), name='api-effect-cycle'),
    path('api/time_cycle_by_job/', views.TimeProdApiView.as_view(), name='api-time-cycle-by-job'),
    path('api/first_cycle_by_job/', views.FirstCycleOnDateApiView.as_view(), name='api-first-cycle-by-job'),
    path('api/last_cycle_by_job/', views.LastCycleOnDateApiView.as_view(), name='api-last-cycle-by-job'),
    path('api/avg_cycle_by_job/', views.AvgCycleOnDateApiView.as_view(), name='api-avg-cycle-by-job'),

    # --- API: события ---
    path('api/event/', views.EventApiView.as_view(), name='api-event'),

    # --- API: сотрудники ---
    path('api/employee/', views.EmployeeListApiView.as_view(), name='api-employee-list'),

    # --- API: впрыски ---
    path('api/injection/params/', views.InjectionParamApiView.as_view(), name='api-injection-params'),
    path('api/injection/', views.InjectionApiView.as_view(), name='api-injection'),
]