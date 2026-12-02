from django.contrib import admin

from .models import Invoice, InvoiceItem

class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    can_delete = False
    readonly_fields = ["batch", "medicine_name", "batch_number", "unit_price", "quantity", "line_total"]

    def has_add_permission(self, request, obj=None):
        return False

@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["invoice_number", "branch", "status", "total", "created_by", "created_at"]
    list_filter = ["status", "branch"]
    search_fields = ["invoice_number", "customer_name"]
    inlines = [InvoiceItemInline]

                                                                        
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
