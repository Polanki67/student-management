from django.contrib import admin

from .models import Course, Student


admin.site.site_header = 'Student Management System'
admin.site.site_title = 'Student Management'
admin.site.index_title = 'Admin workspace'


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'created_at')
    search_fields = ('name', 'code')


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'status')
    list_filter = ('status', 'courses')
    search_fields = ('first_name', 'last_name', 'email')
    filter_horizontal = ('courses',)

    @admin.display(description='Student')
    def full_name(self, obj):
        return obj.full_name
