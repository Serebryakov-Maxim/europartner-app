from django.contrib import admin
from .models import Machine, Event, Job, Cycle, MachineStatus, Employee, Injection, InjectionParam

admin.site.register(Machine)
admin.site.register(MachineStatus)
admin.site.register(Cycle)
admin.site.register(Event)
admin.site.register(Job)
admin.site.register(Employee)

class InjectionParamInline(admin.TabularInline):
    model = InjectionParam
    extra = 0
    fields = ('code', 'value', 'unit')

class InjectionAdmin(admin.ModelAdmin):
    list_display = ('machine', 'server_ts', 'machine_ts', 'machine_model', 'machine_serial')
    list_filter = ('machine',)
    search_fields = ('machine_serial', 'machine_model')
    date_hierarchy = 'server_ts'
    readonly_fields = ('created_at',)
    inlines = [InjectionParamInline]

class InjectionParamAdmin(admin.ModelAdmin):
    list_display = ('injection', 'code', 'value', 'unit')
    list_filter = ('code',)
    search_fields = ('code',)

admin.site.register(Injection, InjectionAdmin)
admin.site.register(InjectionParam, InjectionParamAdmin)
