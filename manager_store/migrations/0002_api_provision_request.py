from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('manager_store', '0001_initial')]
    operations = [migrations.CreateModel(
        name='ApiProvisionRequest',
        fields=[('request_id', models.UUIDField(primary_key=True, serialize=False)),
                ('actor_id', models.UUIDField()), ('digest', models.CharField(max_length=64)),
                ('ciphertext', models.TextField()), ('completed', models.BooleanField(default=False))],
        options={'db_table': 'ops_api_provision_request'},
    )]
