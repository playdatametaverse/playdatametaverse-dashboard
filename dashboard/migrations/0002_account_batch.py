from django.db import migrations,models
import django.db.models.deletion
from django.conf import settings

class Migration(migrations.Migration):
    dependencies=[('dashboard','0001_reward_receipts')]
    operations=[migrations.CreateModel(name='AccountBatch',fields=[
        ('request_id',models.UUIDField(primary_key=True,serialize=False)),
        ('count',models.PositiveIntegerField()),('created_at',models.DateTimeField(auto_now_add=True)),
        ('actor',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ('cohort',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to='dashboard.classgroup'))],options={'db_table':'ops_account_batch'})]
