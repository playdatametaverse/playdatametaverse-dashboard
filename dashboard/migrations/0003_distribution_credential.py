from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[('dashboard','0002_account_batch')]
    operations=[migrations.CreateModel(name='DistributionCredential',fields=[
        ('participant',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,primary_key=True,serialize=False,related_name='distribution_credential',to='dashboard.eventrewardparticipant')),
        ('ciphertext',models.TextField()),('password_fingerprint',models.CharField(max_length=64)),
        ('updated_at',models.DateTimeField(auto_now=True))],options={'db_table':'ops_distribution_credential'})]
