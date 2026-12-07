from django.db import models

# Create your models here.
class RuntimeSettings(models.Model):
    tpa_control = models.BooleanField(
        "Контроль ТПА",
        default=False,
    )

    class Meta:
        verbose_name = "Настройки приложения"
        verbose_name_plural = "Настройки приложения"

    def save(self, *args, **kwargs):
        self.pk = 1  # всегда используем одну запись
        super().save(*args, **kwargs)

    def __str__(self):
        return "Настройки приложения"
