from django.contrib import admin

from .models import Batch, Category, Medicine


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]

class BatchInline(admin.TabularInline):
    model = Batch
    extra = 0

@admin.register(Medicine)
class MedicineAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "manufacturer", "is_active"]
    list_filter = ["category", "is_active"]
    search_fields = ["name", "generic_name"]
    inlines = [BatchInline]

@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ["medicine", "batch_number", "expiry_date", "selling_price"]
    search_fields = ["batch_number", "medicine__name"]
