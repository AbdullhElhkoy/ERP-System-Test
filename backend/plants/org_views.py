"""شاشة الهيكل التنظيمي: قطاع ← إدارة ← قسم ← موظف، بالإضافة في نفس المكان."""

import json

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import get_language, gettext_lazy as _

from .models import (
    Company, Department, OrgPosition, Plant, Role,
    Sector, SectorKind, Section, JobTitle, JobGrade, PositionLevel, OrgPositionPlantScope,
)
from hr.models import HREmployeeProfile
from user_account.models import UserProfile


def _pick(ar, en):
    return ar if get_language() == "ar" else en


def scope_plants_for_position(position):
    """نطاق المنصب: مصانعه المحددة، أو مصانع قسمه ← إدارته ← قطاعه."""
    narrowed = list(position.plant_scopes.values_list("plant_id", flat=True))
    if narrowed:
        return Plant.all_companies.filter(plant_id__in=narrowed)
    if position.section_id and position.section.department_id:
        department = position.section.department
    elif position.department_id:
        department = position.department
    else:
        return Plant.all_companies.none()
    if department.sector_id:
        return department.sector.plants.all()
    from .models import DepartmentPlantScope
    return Plant.all_companies.filter(plant_id__in=DepartmentPlantScope.objects.filter(department=department).values_list("plant_id", flat=True))


def scope_plants_for_user(user):
    profile = getattr(user, "profile", None)
    if not profile or not profile.org_position_id:
        return Plant.all_companies.none()
    return scope_plants_for_position(profile.org_position)


ALLOWED_LOGO_EXT = (".png", ".jpg", ".jpeg", ".svg", ".webp")
MAX_LOGO_BYTES = 2 * 1024 * 1024


@staff_member_required
def company_branding(request, company_id):
    """شعار الشركة: رفع عريض للهيدر والمطبوعات، وعلامة للدخول والأيقونة."""
    company = Company.objects.filter(pk=company_id).first()
    if not company:
        return redirect("org_tree")
    if request.method == "POST":
        changed = []
        for field, label in (("logo_wide", "الشعار العريض"), ("logo_mark", "العلامة")):
            upload = request.FILES.get(field)
            if request.POST.get(f"clear_{field}"):
                getattr(company, field).delete(save=False)
                setattr(company, field, "")
                changed.append(label + " اتشال")
                continue
            if not upload:
                continue
            if upload.size > MAX_LOGO_BYTES:
                messages.error(request, f"{label}: الملف أكبر من 2 ميجا")
                continue
            if not upload.name.lower().endswith(ALLOWED_LOGO_EXT):
                messages.error(request, f"{label}: المسموح PNG أو SVG أو JPG أو WEBP")
                continue
            setattr(company, field, upload)
            changed.append(label + " اتحدّث")
        company.save()
        if changed:
            messages.success(request, "شعار الشركة: " + "، ".join(changed))
        return redirect(f"{reverse('org_tree')}?company={company.pk}")
    return redirect(f"{reverse('org_tree')}?company={company.pk}")


@staff_member_required
def org_tree(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        action = payload.get("action")

        if action == "add_company":
            name = (payload.get("name") or "").strip()
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب اسم الشركة"}, status=400)
            code = (payload.get("code") or "").strip() or f"CO{Company.objects.count() + 1}"
            company = Company.objects.create(code=code[:20], name=name[:150])
            return JsonResponse({"status": "ok", "id": company.pk})

        if action == "assign_unowned":
            company = Company.objects.filter(pk=payload.get("company_id")).first()
            if not company:
                return JsonResponse({"status": "error", "message": "اختر الشركة"}, status=400)
            from warehousing.raw_materials.models import MaterialStorage
            unowned_plants = Plant.all_companies.filter(company__isnull=True).count()
            unowned_sectors = Sector.objects.filter(company__isnull=True).count()
            unowned_storages = MaterialStorage.objects.filter(company__isnull=True).count()
            if Company.objects.count() > 1 and not payload.get("confirm"):
                return JsonResponse({
                    "status": "preview",
                    "message": f"أكثر من شركة موجودة. هيتحول {unowned_plants} مصنع و{unowned_sectors} قطاع و{unowned_storages} مخزن للشركة {company.name}. أرسل confirm=true للتنفيذ.",
                    "plants": unowned_plants, "sectors": unowned_sectors, "storages": unowned_storages,
                })
            Plant.all_companies.filter(company__isnull=True).update(company=company)
            Sector.objects.filter(company__isnull=True).update(company=company)
            MaterialStorage.objects.filter(company__isnull=True).update(company=company)
            return JsonResponse({"status": "ok", "assigned_plants": unowned_plants, "assigned_sectors": unowned_sectors, "assigned_storages": unowned_storages})

        if action == "add_sector":
            name = (payload.get("name") or "").strip()
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب اسم القطاع"}, status=400)
            code = (payload.get("code") or "").strip() or f"SEC{ Sector.objects.count() + 1 }"
            kind = SectorKind.objects.filter(pk=payload.get("kind_id")).first()
            company = Company.objects.filter(pk=payload.get("company_id")).first()
            sector = Sector.objects.create(code=code[:20], name=name[:100], kind=kind, company=company)
            for plant_id in payload.get("plant_ids") or []:
                plant = Plant.all_companies.filter(pk=plant_id).first()
                if plant:
                    sector.plants.add(plant)
            return JsonResponse({"status": "ok", "id": sector.pk})

        if action == "add_department":
            sector = Sector.objects.filter(pk=payload.get("sector_id")).first()
            if not sector:
                return JsonResponse({"status": "error", "message": "اختر القطاع"}, status=400)
            name = (payload.get("name") or "").strip()
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب اسم الإدارة"}, status=400)
            code = (payload.get("code") or "").strip() or f"DEP{Department.objects.count() + 1}"
            if Department.objects.filter(department_code=code[:20]).exists():
                return JsonResponse({"status": "error", "message": "الكود مستخدم بالفعل"}, status=400)
            department = Department.objects.create(
                sector=sector, department_code=code[:20], department_name=name[:50]
            )
            return JsonResponse({"status": "ok", "id": department.department_id})

        if action == "add_section":
            department = Department.objects.filter(pk=payload.get("department_id")).first()
            if not department:
                return JsonResponse({"status": "error", "message": "اختر الإدارة"}, status=400)
            name = (payload.get("name") or "").strip()
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب اسم القسم"}, status=400)
            section = Section.objects.create(department=department, name=name[:100])
            return JsonResponse({"status": "ok", "id": section.pk})

        if action == "add_person":
            section = Section.objects.filter(pk=payload.get("section_id")).first()
            if not section:
                return JsonResponse({"status": "error", "message": "اختر القسم"}, status=400)
            employee_name = (payload.get("employee_name") or "").strip()
            title = JobTitle.objects.filter(pk=payload.get("title_id")).first()
            grade = JobGrade.objects.filter(pk=payload.get("grade_id")).first()
            level = PositionLevel.objects.filter(pk=payload.get("level_id")).first()
            role = Role.objects.filter(pk=payload.get("role_id")).first()
            if not role and title:
                role, _ = Role.objects.get_or_create(role_name=title.name[:50])
            if not role:
                role = Role.objects.first()
            if not employee_name and not payload.get("employee_id"):
                return JsonResponse({"status": "error", "message": "اكتب اسم الموظف أو اختر موظفًا"}, status=400)
            if not role:
                return JsonResponse({"status": "error", "message": "لازم يكون فيه وظيفة (Role) واحدة على الأقل"}, status=400)

            from employees.models import Employee
            employee = None
            if payload.get("employee_id"):
                employee = Employee.objects.filter(pk=payload.get("employee_id")).first()
            if not employee and employee_name:
                employee = Employee.objects.create(full_name=employee_name[:100], is_active=True)

            position = OrgPosition.objects.create(
                entity_type="department",
                department=section.department,
                section=section,
                plant=None,
                role=role,
                position_level=level,
                hierarchy_level=(level.rank if level else 1),
            )
            for plant_id in payload.get("plant_ids") or []:
                plant = Plant.all_companies.filter(pk=plant_id).first()
                if plant:
                    OrgPositionPlantScope.objects.get_or_create(position=position, plant=plant)
            if employee:
                HREmployeeProfile.objects.update_or_create(
                    employee=employee,
                    defaults={
                        "plant": None,
                        "department": section.department,
                        "section": section,
                        "job_title": title,
                        "grade": grade,
                    },
                )
            return JsonResponse({"status": "ok", "id": position.pk})

        return JsonResponse({"status": "error", "message": "إجراء غير معروف"}, status=400)

    from .middleware import SESSION_KEY

    company_id = request.GET.get("company") or request.session.get(SESSION_KEY) or request.session.get("org_company_id")
    current_company = Company.objects.filter(pk=company_id).first() if company_id else None
    if current_company:
        # نفس الشركة الشغالة في كل النظام: الشاشة دي والـ switcher بيمشوا على جلسة واحدة
        request.session[SESSION_KEY] = current_company.pk
        request.session["org_company_id"] = current_company.pk

    sectors_qs = Sector.objects.all()
    if current_company:
        sectors_qs = sectors_qs.filter(company=current_company)

    sectors = (
        sectors_qs.select_related("kind")
        .prefetch_related("plants", "departments__sections__positions", "departments__sections__employees")
        .annotate(dep_count=Count("departments", distinct=True))
        .order_by("name")
    )
    tree = []
    for sector in sectors:
        departments = []
        for department in sector.departments.order_by("department_name"):
            sections = []
            for section in department.sections.order_by("name"):
                people = []
                for position in section.positions.select_related("role", "position_level").order_by("pk"):
                    profile = HREmployeeProfile.objects.filter(section=section, department=department).select_related(
                        "employee", "job_title", "grade"
                    ).first()
                    people.append(
                        {
                            "position": position,
                            "level": position.position_level.name if position.position_level_id else "",
                            "role": position.role.role_name,
                        }
                    )
                employees = HREmployeeProfile.objects.filter(section=section).select_related("employee", "job_title", "grade")
                sections.append({"section": section, "people": people, "employees": employees})
            departments.append({"department": department, "sections": sections})
        tree.append({"sector": sector, "departments": departments})

    context = {
        **admin.site.each_context(request),
        "title": _pick("الهيكل التنظيمي", "Organisation structure"),
        "tree": tree,
        "sector_kinds": list(SectorKind.objects.filter(is_active=True)),
        "plants": list(Plant.all_companies.order_by("plant_name")),
        "titles": list(JobTitle.objects.filter(is_active=True)),
        "grades": list(JobGrade.objects.filter(is_active=True)),
        "levels": list(PositionLevel.objects.filter(is_active=True)),
        "roles": list(Role.objects.all()),
        "companies": list(Company.objects.all()),
        "current_company": current_company,
        "unowned_counts": {
            "plants": Plant.all_companies.filter(company__isnull=True).count(),
            "sectors": Sector.objects.filter(company__isnull=True).count(),
        },
        "sector_count": Sector.objects.count(),
        "department_count": Department.objects.count(),
        "section_count": Section.objects.count(),
        "people_count": HREmployeeProfile.objects.count(),
    }
    return render(request, "plants/org_tree.html", context)
