from django import template
from django.utils.translation import gettext_lazy
from django.utils.safestring import mark_safe
from django.urls import reverse
from datetime import datetime
import json

from administrativelevels.models import Project, AdministrativeLevel
from itertools import zip_longest
from cosomis.constants import SUB_PROJECT_STATUS_COLOR
from investments.models import Investment, Package
from cosomis.utils import structure_the_words as utils_structure_the_words

register = template.Library()


# Detail routes from root down to leaf. The breadcrumb is name-agnostic:
# whatever the `type` strings happen to be (Village/Canton vs village/arrondissement,
# English vs French, etc.), the route for each ancestor is chosen by its position
# in the chain. Index 0 is the root, index -1 is the leaf.
_BREADCRUMB_ROUTES_ROOT_TO_LEAF = [
    'administrativelevels:region_detail',
    'administrativelevels:prefecture_detail',
    'administrativelevels:commune_detail',
    'administrativelevels:canton_detail',
    'administrativelevels:village_detail',
]


@register.simple_tag
def adm_breadcrumb(adm_level):
    """
    Generate a clickable breadcrumb for an administrative level by walking
    the parent chain. Routes are anchored at the ROOT (index 0 = region,
    1 = prefecture, ...), not at the leaf — the current page may be any
    level (commune, canton/arrondissement, village), so leaf-anchoring would
    misroute ancestors whenever the chain isn't exactly 5 deep. The `type`
    string is never consulted, so datasets that label levels differently
    (Village/Canton vs village/arrondissement) still get correct links.
    """
    # Walk leaf -> root, then reverse so index 0 is the root.
    chain = []
    current = adm_level
    while current is not None:
        chain.append(current)
        current = current.parent
    chain.reverse()

    parts = []
    for i, item in enumerate(chain):
        is_last = (i == len(chain) - 1)
        url_name = (
            _BREADCRUMB_ROUTES_ROOT_TO_LEAF[i]
            if i < len(_BREADCRUMB_ROUTES_ROOT_TO_LEAF)
            else None
        )
        if is_last:
            parts.append(f'<span class="font-weight-bold">{item.name}</span>')
        elif url_name:
            url = reverse(url_name, args=[item.id])
            parts.append(f'<a href="{url}" style="color: #009639;">{item.name}</a>')
        else:
            parts.append(f'<span>{item.name}</span>')

    separator = ' <i class="fas fa-chevron-right" style="font-size: 10px; color: #999; margin: 0 5px;"></i> '
    return mark_safe(separator.join(parts))


@register.simple_tag
def adm_detail_url(level):
    """
    Return the named-route URL for an administrative level based on its
    canonical position in the hierarchy (alias-aware via the is_*() helpers).
    Centralises the mapping so templates don't hard-code type strings.
    """
    if level is None:
        return ''
    if level.is_region():
        return reverse('administrativelevels:region_detail', args=[level.id])
    if level.is_prefecture():
        return reverse('administrativelevels:prefecture_detail', args=[level.id])
    if level.is_commune():
        return reverse('administrativelevels:commune_detail', args=[level.id])
    if level.is_canton():
        return reverse('administrativelevels:canton_detail', args=[level.id])
    if level.is_village():
        return reverse('administrativelevels:village_detail', args=[level.id])
    return reverse('administrativelevels:detail', args=[level.id])


# --- S16: navigation context (active sidebar item + section breadcrumb) -----
# A "section" is a top-level sidebar destination plus the set of fully-qualified
# view names ("app:name") whose pages belong to it. Matching on the namespaced
# view_name (not the bare url_name) avoids cross-app collisions — both the
# investments and administrativelevels apps expose a 'detail'/'profile' name —
# and lets detail / sub-pages keep their section highlighted (the §6.6 bug:
# active detection compared url_name only and broke on partial matches).
_NAV_SECTIONS = [
    {
        'label': gettext_lazy('Fund a project'),
        'url': 'investments:home_investments',
        'match': ('investments:home_investments',),
    },
    {
        'label': gettext_lazy('Locality profile'),
        'url': 'administrativelevels:search',
        'match': (
            'administrativelevels:search', 'administrativelevels:list',
            'administrativelevels:detail', 'administrativelevels:region_detail',
            'administrativelevels:prefecture_detail', 'administrativelevels:commune_detail',
            'administrativelevels:canton_detail', 'administrativelevels:village_detail',
            'administrativelevels:canton_planning_summary', 'administrativelevels:canton_map',
            'administrativelevels:infrastructure',
        ),
    },
    {
        'label': gettext_lazy('Dashboard'),
        'url': 'dashboard:dashboard_summary',
        'match': (
            'dashboard:dashboard_summary', 'dashboard:dashboard_subprojects',
            'dashboard:dashboard_administrativelevels', 'dashboard:dashboard_indicators',
        ),
    },
    {
        'label': gettext_lazy('Project create'),
        'url': 'administrativelevels:project-create',
        'match': ('administrativelevels:project-create',),
    },
    {
        'label': gettext_lazy('Project tracking'),
        'url': 'administrativelevels:projects',
        'match': (
            'administrativelevels:projects', 'administrativelevels:project-detail',
            'administrativelevels:project-upload-investments',
            'administrativelevels:download-manual',
        ),
    },
    {
        'label': gettext_lazy('Gallery'),
        'url': 'administrativelevels:attachments',
        'match': ('administrativelevels:attachments',),
    },
    {
        'label': gettext_lazy('My profile'),
        'url': 'investments:profile',
        'match': ('investments:profile', 'usermanager:account_password_change',
                  'usermanager:account_password_change_done'),
    },
    {
        'label': gettext_lazy('Category review'),
        'url': 'investments:category_review',
        'match': ('investments:category_review',),
    },
    {
        'label': gettext_lazy('CDD Funnel'),
        'url': 'cdd_funnel:main_funnel',
        'match': ('cdd_funnel:main_funnel',),
    },
]


def _current_view_name(context):
    request = context.get('request')
    match = getattr(request, 'resolver_match', None)
    return match.view_name if match else None


@register.simple_tag(takes_context=True)
def nav_active(context, section_url_name):
    """Return 'active' when the current page belongs to the given sidebar
    section. `section_url_name` is the section's landing route ('app:name');
    the whole section's match-set is consulted so detail/sub-pages stay lit.
    Falls back to an exact view-name compare for non-section routes."""
    current = _current_view_name(context)
    if not current:
        return ''
    for section in _NAV_SECTIONS:
        if section['url'] == section_url_name:
            return 'active' if current in section['match'] else ''
    return 'active' if current == section_url_name else ''


@register.simple_tag(takes_context=True)
def current_section(context):
    """Return {'label', 'url'} for the section the current page belongs to (for
    the breadcrumb), or None on pages outside the section map."""
    current = _current_view_name(context)
    if not current:
        return None
    for section in _NAV_SECTIONS:
        if current in section['match']:
            return {'label': section['label'], 'url': reverse(section['url'])}
    return None


@register.filter(name="humanize_snakecase")
def humanize_snakecase(value):
    resp = value.split('_')
    resp = [val.capitalize() for val in resp]
    return ' '.join(resp)


@register.filter(name="imgAWSS3Filter")
def img_aws_s3_filter(uri):
    return uri.split("?")[0]


@register.filter(name="is_pdf")
def is_pdf(uri):
    uri = uri.split("?")[0]
    return uri.split(".")[-1] in ['pdf', 'docx']


@register.filter(name="not_local")
def not_local(uri):
    return uri.split(":")[0] != 'file'


@register.filter(name='has_group')
def has_group(user, group_name):
    return user.groups.filter(name=group_name).exists()


@register.filter(name='get_group_high')
def get_group_high(user):
    """
    All Groups permissions
        - SuperAdmin            :
        - CDD Specialist        : CDDSpecialist
        - Admin                 : Admin
        - Evaluator             : Evaluator
        - Accountant            : Accountant
        - Regional Coordinator  : RegionalCoordinator
        - National Coordinator  : NationalCoordinator
        - General Manager       : GeneralManager
        - Director              : Director
        - Advisor               : Advisor
        - Minister              : Minister
        - Infra                 : Infra
    """
    if user.is_superuser:
        return gettext_lazy("Principal Administrator").__str__()
    if getattr(user, "is_partner", False):
        label = gettext_lazy("Partner").__str__()
        if user.is_focal_point:
            label = "{} · {}".format(label, gettext_lazy("Focal point"))
        return label

    if user.groups.filter(name="Admin").exists():
        return gettext_lazy("Administrator").__str__()
    if user.groups.filter(name="CDDSpecialist").exists():
        return gettext_lazy("CDD Specialist").__str__()
    if user.groups.filter(name="Evaluator").exists():
        return gettext_lazy("Evaluator").__str__()
    if user.groups.filter(name="Accountant").exists():
        return gettext_lazy("Accountant").__str__()
    if user.groups.filter(name="RegionalCoordinator").exists():
        return gettext_lazy("Regional Coordinator").__str__()
    if user.groups.filter(name="NationalCoordinator").exists():
        return gettext_lazy("National Coordinator").__str__()
    if user.groups.filter(name="GeneralManager").exists():
        return gettext_lazy("General Manager").__str__()
    if user.groups.filter(name="Director").exists():
        return gettext_lazy("Director").__str__()
    if user.groups.filter(name="Advisor").exists():
        return gettext_lazy("Advisor").__str__()
    if user.groups.filter(name="Minister").exists():
        return gettext_lazy("Minister").__str__()
    if user.groups.filter(name="Infra").exists():
        return gettext_lazy("Infra").__str__()

    return gettext_lazy("User").__str__()


class MakeListNode(template.Node):
    def __init__(self, items, varname):
        self.items = items
        self.varname = varname

    def render(self, context):
        context[self.varname] = []
        for i in self.items:
            if i.isdigit():
                context[self.varname].append(int(i))
            else:
                context[self.varname].append(str(i).replace('"', ''))
        return ""


@register.tag
def make_list(parser, token):
    bits = list(token.split_contents())
    if len(bits) >= 4 and bits[-2] == "as":
        varname = bits[-1]
        items = bits[1:-2]
        return MakeListNode(items, varname)
    else:
        raise template.TemplateSyntaxError("%r expected format is 'item [item ...] as varname'" % bits[0])


@register.filter(name='get_to_percent_str')
def get_to_percent_str(number):
    """
    converti une valeur de pourcentage en chaine de caractere

    """
    return str(number if number >= 10 else "0" + str(number)) + " %"


@register.filter
def get(dictionary, key):
    return dictionary.get(key, None)


@register.filter
def get_on_list(data, index):
    try:
        return data[index]
    except:
        return None


@register.filter
def isnumber(value):
    return str(value).replace('-', '').replace('.', '', 1).replace(',', '', 1).isdigit()



@register.filter
def join_with_commas(obj_list):
    """Takes a list of objects and returns their string representations,
    separated by commas and with 'and' between the penultimate and final items
    For example, for a list of fruit objects:
    [<Fruit: apples>, <Fruit: oranges>, <Fruit: pears>] -> 'apples, oranges and pears'
    """
    if not obj_list:
        return ""
    l = len(obj_list)
    if l == 1:
        return u"%s" % obj_list[0]
    else:
        return ", ".join(str(obj) for obj in obj_list[:l - 1]) \
            + " " + gettext_lazy("and").__str__() + " " + str(obj_list[l - 1])


@register.filter
def separate_with_space(value, unit=None, show_float=False):
    if unit:
        unit = " " + unit
    else:
        unit = ""

    if not show_float:
        value = round(float(value))

    if not value or not str(value).replace('-', '').replace('.', '', 1).replace(',', '', 1).isdigit():
        return ""

    float_values = str(value).split(',')
    if len(float_values) > 1:
        float_value = float_values[-1]
    else:
        float_value = float_values[0]
    float_values = str(float_value).split('.')
    if len(float_values) > 1:
        float_value = float_values[-1]
    else:
        float_value = None

    value = str(value).split(',')[0].split('.')[0]
    l = len(str(int(value)))
    if l in (0, 1) and int(value) < 1:
        return str(int(value)) + unit

    list_value_str = list(value)
    list_value_str.reverse()
    money_format = ""
    for i in range(1, len(list_value_str) + 1):
        money_format += list_value_str[i - 1]
        if i % 3 == 0:
            money_format += " "

    list_money_format = list(money_format)
    list_money_format.reverse()

    return "".join(list_money_format) + "." + float_value + unit if float_value else "".join(list_money_format) + unit


@register.filter
def remove_zeros_on_zeros(value):
    if not value or not str(value).replace('.', '', 1).replace(',', '', 1).isdigit():
        return ""
    value = str(value).split(',')[0].split('.')[0]
    l = len(str(int(value)))

    if l in (0, 1) and int(value) < 1:
        return int(value)

    return value


@register.filter
def subtract(value, arg):
    return value - arg


@register.filter(name="checkType")
def check_type(elt, _type):
    return type(elt).__name__ == _type


@register.filter
def split(value, key):
    return value.split(key)


@register.simple_tag
def call_method(obj, method_name, *args):
    method = getattr(obj, method_name)
    return method(*args)


@register.filter
def get_step_color(key):
    return SUB_PROJECT_STATUS_COLOR.get(key, '#000000')


@register.filter
def get_item(dictionary, key):
    try:
        value = dictionary.get(key)
        if value is None:
            return None
        return int(value)
    except (ValueError, TypeError):
        return dictionary.get(key)


@register.filter
def getlist(dictionary, key):
    """Like `get_item` but for multi-select filters: returns every non-blank
    value for `key` from a QueryDict as a list of strings."""
    try:
        values = dictionary.getlist(key)
    except AttributeError:
        return []
    return [value for value in values if value != ""]


@register.filter
def getlist_int(dictionary, key):
    """Like `getlist` but returns ints, skipping anything non-numeric."""
    result = []
    for value in getlist(dictionary, key):
        try:
            result.append(int(value))
        except (ValueError, TypeError):
            continue
    return result


@register.filter(name="structureTheFields")
def structure_the_fields(task):
    fields_values = {}
    if task.get("form_response"):
        for fields in task.get("form_response"):
            for field, value in fields.items():
                if type(value) in (dict, list):
                    if type(value) == list:
                        for l_field in value:
                            for field1, value1 in l_field.items():
                                if type(value1) in (dict, list):
                                    if type(value1) == list:
                                        for l_field in value1:
                                            for field2, value2 in l_field.items():
                                                fields_values[field2] = value2
                                    else:
                                        for field3, value3 in value1.items():
                                            if type(value3) == list:
                                                for l_field in value3:
                                                    for field4, value4 in l_field.items():
                                                        fields_values[field4] = value4
                                            else:
                                                fields_values[field3] = value3
                                else:
                                    fields_values[field1] = value1

                    else:
                        for field5, value5 in value.items():
                            if type(value5) in (dict, list):
                                if type(value5) == list:
                                    for l_field in value5:
                                        for field6, value6 in l_field.items():
                                            fields_values[field6] = value6
                                else:
                                    for field7, value7 in value5.items():
                                        fields_values[field7] = value7
                            else:
                                fields_values[field5] = value5
                else:
                    fields_values[field] = value

    return fields_values


@register.filter(name="structureTheFieldsLabels")
def structure_the_fields_labels(task):
    fields_values = []
    if task.get("form_response"):
        i = 0
        form = task.get("form")
        if form is not None:
            for fields in task.get("form_response"):
                fields_options = form[i].get('options').get('fields')
                dict_values = {}
                for field, value in fields.items():
                    label = fields_options.get(field).get('label')
                    if type(value) in (dict, list):
                        if type(value) == list:
                            _list1 = []
                            for l_field in value:
                                item1 = {}
                                for field1, value1 in l_field.items():
                                    if type(value1) in (dict, list):
                                        if type(value1) == list:
                                            _list2 = []
                                            for l_field in value1:
                                                item2 = {}
                                                for field2, value2 in l_field.items():
                                                    item2[field2] = {'name': utils_structure_the_words(field2),
                                                                     'value': value2}
                                                _list2.append(item2)
                                            item1[field1] = {'name': utils_structure_the_words(field1), 'value': _list2}
                                        else:
                                            dict1 = {}
                                            for field3, value3 in value1.items():
                                                if type(value3) == list:
                                                    _list3 = []
                                                    for l_field in value3:
                                                        item4 = {}
                                                        for field4, value4 in l_field.items():
                                                            item4[field4] = {'name': utils_structure_the_words(field4),
                                                                             'value': value4}
                                                        _list3.append(item4)
                                                    dict1[field3] = {'name': utils_structure_the_words(field3),
                                                                     'value': _list3}
                                                else:
                                                    dict1[field3] = {'name': utils_structure_the_words(field3),
                                                                     'value': value3}
                                            item1[field1] = {'name': utils_structure_the_words(field1), 'value': dict1}
                                    else:
                                        item1[field1] = {'name': utils_structure_the_words(field1), 'value': value1}
                                _list1.append(item1)
                            dict_values[field] = {'name': label if label else utils_structure_the_words(field),
                                                  'value': _list1}
                        else:
                            dict2 = {}
                            ii = 0
                            for field5, value5 in value.items():
                                fields1 = fields_options.get(field).get('fields')
                                try:
                                    label1 = fields1[field5].get('label') if fields1[field5].get(
                                        'label') else utils_structure_the_words(field5)
                                except Exception as ex:
                                    label1 = utils_structure_the_words(field5)
                                if type(value5) in (dict, list):
                                    if type(value5) == list:
                                        _list4 = []
                                        for l_field in value5:
                                            item5 = {}
                                            for field6, value6 in l_field.items():
                                                item5[field6] = {'name': utils_structure_the_words(field6), 'value': value6}
                                            _list4.append(item5)
                                        dict2[field5] = {'name': label1, 'value': _list4}
                                    else:
                                        item6 = {}
                                        for field7, value7 in value5.items():
                                            try:
                                                label2 = fields1[field5].get('fields').get(field7).get('label') if fields1[
                                                    field5].get('fields').get(field7).get(
                                                    'label') else utils_structure_the_words(field7)
                                            except Exception as ex:
                                                label2 = utils_structure_the_words(field7)

                                            if type(value7) in (dict, list):
                                                if type(value7) == list:
                                                    _list5 = []
                                                    for l_field in value7:
                                                        item7 = {}
                                                        for field8, value8 in l_field.items():
                                                            item7[field8] = {'name': utils_structure_the_words(field8),
                                                                             'value': value8}
                                                        _list5.append(item7)
                                                    dict2[field5] = {'name': label2, 'value': _list5}
                                                else:
                                                    item8 = {}
                                                    for field9, value9 in value7.items():
                                                        try:
                                                            label3 = fields1[field5].get('fields').get(field7).get(
                                                                'fields').get(field9).get('label') if fields1[field5].get(
                                                                'fields').get(field7).get('fields').get(field9).get(
                                                                'label') else utils_structure_the_words(field9)
                                                        except Exception as ex:
                                                            label3 = utils_structure_the_words(field9)
                                                        item6[field7] = {'name': label3, 'value': value9}
                                                    dict2[field5] = {'name': label2, 'value': item6}
                                            else:
                                                dict2[field7] = {'name': label2, 'value': value7}

                                            # item6[field7] = {'name': label2, 'value': value7}
                                        dict2[field5] = {'name': label1, 'value': item6}
                                else:
                                    dict2[field5] = {'name': label1, 'value': value5}
                                ii += 1
                            dict_values[field] = {'name': label if label else utils_structure_the_words(field),
                                                  'value': dict2}
                    else:
                        dict_values[field] = {'name': label if label else utils_structure_the_words(field), 'value': value}
                fields_values.append(dict_values)
                i += 1
    return fields_values


@register.filter(name="structureTheWords")
def structure_the_words(word):
    return utils_structure_the_words(word)


@register.filter(name="projectStatus")
def project_status(raw_status):
    for status in Investment.PROJECT_STATUS_CHOICES:
        if status[0] == raw_status:
            return status[1]
    return ""


@register.filter(name="projectStatusColor")
def project_status_color(raw_status):
    if raw_status == Investment.NOT_FUNDED:
        return "badge-light"
    if raw_status == Investment.FUNDED:
        return "badge-secondary"
    if raw_status == Investment.IN_PROGRESS:
        return "badge-info"
    if raw_status == Investment.COMPLETED:
        return "badge-success"
    return ""

@register.filter(name="InfrastructurePercentage")
def get_infrastructure_percentage(infrastructure_dict, total_ids):
    return len(infrastructure_dict["ids_true"]) * 100 / len(total_ids)


@register.filter(name="zip")
def zip_lists(a, b):
    return zip_longest(a, b, fillvalue={'name': '', 'id': 0})


@register.filter(name="display_update_investment_button")
def display_update_investment_button(investment):
    obj = investment.packages.all().first()
    if obj is not None:
        return obj.status not in [Package.PENDING_SUBMISSION, Package.PENDING_APPROVAL, Package.REJECTED]
    return True


@register.filter(name="attachments_urls_list")
def attachments_urls_list(investment):
    return ",".join([attachment.url for attachment in investment.attachments.all()])


@register.filter
def divide(value, arg):
    try:
        return float(value) / float(arg)
    except (ValueError, ZeroDivisionError, TypeError):
        return 0


@register.filter(expects_localtime=True)
def string_to_date(date_time, date_format="%Y-%m-%dT%H:%M:%S.%fZ"):
    if date_time:
        return datetime.strptime(date_time, date_format)


# --- CDD planning cycle: completion stats -----------------------------------
# The planning-cycle view builds a nested list of phase dicts, each carrying
# `activities` (with `tasks`), and every node carries a `status` string drawn
# from Task.STATUS ('not started' / 'in progress' / 'completed' / 'error').
# These helpers let the redesigned village-profile template surface "what's
# done" without re-querying the DB or hard-coding counts in the view (which
# exists in three near-identical copies).
_CDD_COMPLETED = 'completed'


def _cdd_iter_tasks(node):
    """Yield every task dict beneath a phase node or an activity node."""
    if not isinstance(node, dict):
        return
    if 'activities' in node:
        for activity in node.get('activities') or []:
            for task in activity.get('tasks') or []:
                yield task
    else:
        for task in node.get('tasks') or []:
            yield task


@register.filter(name="cdd_task_total")
def cdd_task_total(node):
    """Total number of tasks under a phase or activity node."""
    return sum(1 for _ in _cdd_iter_tasks(node))


@register.filter(name="cdd_task_done")
def cdd_task_done(node):
    """Number of completed tasks under a phase or activity node."""
    return sum(1 for task in _cdd_iter_tasks(node)
               if task.get('status') == _CDD_COMPLETED)


@register.filter(name="cdd_percent")
def cdd_percent(node):
    """Completion percentage (0-100, rounded) for a phase or activity node."""
    total = done = 0
    for task in _cdd_iter_tasks(node):
        total += 1
        if task.get('status') == _CDD_COMPLETED:
            done += 1
    return round(done * 100 / total) if total else 0


@register.simple_tag(name="cdd_overview")
def cdd_overview(phases):
    """Roll up phase / activity / task completion across the whole cycle so the
    village profile can show an at-a-glance summary header."""
    phases = phases or []
    p_total = len(phases)
    p_done = a_total = a_done = t_total = t_done = 0
    for phase in phases:
        if phase.get('status') == _CDD_COMPLETED:
            p_done += 1
        for activity in phase.get('activities') or []:
            a_total += 1
            if activity.get('status') == _CDD_COMPLETED:
                a_done += 1
            for task in activity.get('tasks') or []:
                t_total += 1
                if task.get('status') == _CDD_COMPLETED:
                    t_done += 1
    return {
        'phases_total': p_total,
        'phases_done': p_done,
        'activities_total': a_total,
        'activities_done': a_done,
        'tasks_total': t_total,
        'tasks_done': t_done,
        'percent': round(t_done * 100 / t_total) if t_total else 0,
    }