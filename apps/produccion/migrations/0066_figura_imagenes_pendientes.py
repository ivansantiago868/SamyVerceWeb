from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("produccion", "0065_figura_marketplace"),
    ]

    operations = [
        migrations.AddField(
            model_name="figura",
            name="imagenes_pendientes",
            field=models.JSONField(
                blank=True, default=list, verbose_name="Imágenes pendientes de descargar",
                help_text="URLs de imágenes importadas que no se pudieron descargar; se reintentan desde la ficha.",
            ),
        ),
    ]
