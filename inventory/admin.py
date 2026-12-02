from django.contrib import admin

from .models import Stock, StockMovement


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ["branch", "batch", "quantity", "reorder_level"]
    list_filter = ["branch"]
                                                                                         
    readonly_fields = ["quantity"]

@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["created_at", "branch", "batch", "movement_type", "quantity_change", "balance_after", "created_by"]
    list_filter = ["movement_type", "branch"]
                         
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False
