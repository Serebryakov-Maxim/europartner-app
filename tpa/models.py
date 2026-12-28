from django.core.validators import MinValueValidator
from django.db import models
import uuid

class MachineStatus(models.Model):
    id = models.IntegerField('Код', primary_key=True)
    name = models.CharField(max_length=200)
    parent = models.ForeignKey(
        'self',
        null=True,
        blank=True,
        related_name='children',
        on_delete=models.CASCADE
    )
    uuid_1C = models.CharField('Идентификатор в 1С', max_length=36, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    group = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ('parent__id', 'sort_order', 'name')
        db_table = 'tpa_machinestatus'
        verbose_name = 'Статусы станков'
        verbose_name_plural = 'Статусы станков'

    def __str__(self):
        return self.name

    def is_root(self):
        return self.parent is None

    def get_ancestors(self):
        ancestors = []
        node = self.parent
        while node:
            ancestors.append(node)
            node = node.parent
        return list(reversed(ancestors))

class Machine(models.Model):
    """Станки - справочник станков"""
    name = models.CharField('Наименование', max_length=255)
    id = models.IntegerField('Номер', primary_key=True)
    full_job_description = models.BooleanField('Полное описание задания', default=True)
    operation_time = models.BigIntegerField('Наработка', default=0, blank=True, validators=[MinValueValidator(0)])
    status = models.ForeignKey(MachineStatus, on_delete=models.SET_NULL, blank=True, null=True)

    class Meta:
            db_table = 'tpa_machines'
            verbose_name = 'Станок'
            verbose_name_plural = 'Станки'
            ordering = ["id"]

    def __str__(self):
        return '№' + str(self.id) + ' ' + self.name
    
class Job(models.Model):
    """Задания - справочник заданий"""
    uuid_1C = models.CharField('Идентификатор задания в 1С', max_length=36, blank=True)
    date = models.DateTimeField('Дата', blank=True, )
    number = models.CharField('Номер', max_length=50, blank=True)
    name = models.CharField('Наименование', max_length=255, blank=True)
    status = models.CharField('Статус', max_length=50, blank=True)
    count_plan = models.IntegerField('Количество', blank=True)
    count_fact = models.IntegerField('Количество выпущено', blank=True, null=True)
    time_plan_ms = models.DecimalField('Плановое время цикла', blank=True, max_digits=5, decimal_places=2)
    socket_plan = models.IntegerField('Количество гнезд (план)', blank=True)
    socket_fact = models.IntegerField('Количество гнезд (факт)', blank=True)
    date_last_weighing = models.DateTimeField('Дата последнего взвешивания', blank=True, null=True)
    data_json = models.TextField('Данные JSON', blank=True)
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, default=0)
    
    class Meta:
            db_table = 'tpa_jobs'
            verbose_name = 'Задание'
            verbose_name_plural = 'Задания'
            ordering = ["date"]

    def __str__(self):
        return 'Задание ' + str(self.name) + ' от ' + str(self.date)
    
class Event(models.Model):
    """Событие - события на станках"""
    date = models.DateTimeField('Дата')
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE)
    type = models.CharField('Тип события', max_length=255, default='')
    data = models.CharField('Данные', max_length=255)

    class Meta:
            db_table = 'tpa_events'
            verbose_name = 'Событие'
            verbose_name_plural = 'События'
            ordering = ["date"]

    def __str__(self):
        return str(self.machine) + ', ' + str(self.date) + ', ' + str(self.data)
    
class Cycle(models.Model):
       
    """Цикл - выполненные циклы"""
    date = models.DateTimeField('Дата', db_index=True)
    time_ms = models.IntegerField('Время цикла')
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, default=0)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, default=uuid.uuid4)
    count = models.IntegerField('Количество', default=0)
    counter = models.IntegerField('Счетчик', default=0)

    class Meta:
            db_table = 'tpa_cycles'
            verbose_name = 'Цикл'
            verbose_name_plural = 'Циклы'

    def __str__(self):
        return str(self.machine) + ', ' + str(self.date) + ', ' + str(self.time_ms) + ' мс'

class Employee(models.Model):
    name = models.CharField('Имя', max_length=255)
    uuid_1C = models.CharField('Идентификатор в 1С', max_length=36, blank=True)
    pincode = models.IntegerField('Пинкод', blank=True)

    class Meta:
        verbose_name = 'Сотрудник'
        verbose_name_plural = 'Сотрудники'
        ordering = ['name']

    def __str__(self):
        return self.name

class Injection(models.Model):
    """Впрыск - запись протокола впрыска ТПА"""
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name='injections')
    machine_serial = models.CharField('Заводской номер', max_length=100, blank=True)
    machine_model = models.CharField('Модель ТПА', max_length=100, blank=True)
    server_ts = models.DateTimeField('Время сервера', db_index=True)
    machine_ts = models.DateTimeField('Время контроллера', blank=True, null=True)
    created_at = models.DateTimeField('Дата приёма', auto_now_add=True)

    class Meta:
        db_table = 'tpa_injections'
        verbose_name = 'Впрыск'
        verbose_name_plural = 'Впрыски'
        ordering = ('-server_ts',)
        constraints = [
            models.UniqueConstraint(fields=['machine', 'server_ts'], name='uniq_tpa_injection_machine_server_ts'),
        ]

    def __str__(self):
        return str(self.machine) + ', ' + str(self.server_ts)

class InjectionParam(models.Model):
    """Параметр впрыска - значение переменной Кеба с единицей измерения"""
    injection = models.ForeignKey(Injection, on_delete=models.CASCADE, related_name='param_rows')
    code = models.CharField('Код параметра', max_length=32, db_index=True)
    value = models.FloatField('Значение')
    unit = models.CharField('Единица измерения', max_length=32, blank=True)

    class Meta:
        db_table = 'tpa_injection_params'
        verbose_name = 'Параметр впрыска'
        verbose_name_plural = 'Параметры впрыска'
        ordering = ('code',)
        constraints = [
            models.UniqueConstraint(fields=['injection', 'code'], name='uniq_tpa_injection_param_code'),
        ]

    def __str__(self):
        return self.code + ' = ' + str(self.value) + (' ' + self.unit if self.unit else '')