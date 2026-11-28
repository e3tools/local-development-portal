"""
Partner access: sign-up and organizations, pending page, partner-only access,
partner management by the superuser, cart and positionings, Excel exports.
"""

from django.contrib.auth.models import Group
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from administrativelevels.models import AdministrativeLevel, Category, Sector
from investments.models import Investment, Package, PackageFundedInvestment
from usermanager.models import Organization, User
from usermanager.roles import PARTNER_GROUP

PASSWORD = "Une-phrase-de-passe-solide-42"


def make_user(email, partner=False, approved=True, superuser=False, **extra):
    user = User.objects.create_user(
        email=email, username=email, password=PASSWORD, is_approved=approved,
        is_superuser=superuser, is_staff=superuser, **extra)
    if partner:
        user.groups.add(Group.objects.get_or_create(name=PARTNER_GROUP)[0])
    return user


def make_investment(village, sector, title, status=Investment.NOT_FUNDED, cost=1000):
    return Investment.objects.create(
        title=title, administrative_level=village, sector=sector, estimated_cost=cost,
        duration=30, delays_consumed=0, physical_execution_rate=0, financial_implementation_rate=0,
        investment_status=Investment.PRIORITY, project_status=status, ranking=1, no_sql_id=f"id-{title}")


@override_settings(PARTNER_EMAILS_ENABLED=True)
class PartnerTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        adm = AdministrativeLevel.objects.create
        cls.country = adm(name="Bénin", type="country")
        cls.zou = adm(name="Zou", type="département", parent=cls.country)
        cls.borgou = adm(name="Borgou", type="département", parent=cls.country)
        cls.abomey = adm(name="Abomey", type="commune", parent=cls.zou)
        cls.parakou = adm(name="Parakou", type="commune", parent=cls.borgou)
        cls.djegbe = adm(name="Djègbè", type="arrondissement", parent=cls.abomey)
        cls.titirou = adm(name="Titirou", type="arrondissement", parent=cls.parakou)
        cls.v1 = adm(name="Village 1", type="village", parent=cls.djegbe)
        cls.v2 = adm(name="Village 2", type="village", parent=cls.titirou)
        water = Category.objects.create(name="Eau")
        health = Category.objects.create(name="Santé")
        cls.well = Sector.objects.create(name="Puits", category=water)
        cls.clinic = Sector.objects.create(name="Dispensaire", category=health)
        cls.water = water
        cls.i1 = make_investment(cls.v1, cls.well, "Puits V1", cost=1000)
        cls.i2 = make_investment(cls.v2, cls.clinic, "Dispensaire V2", cost=5000)
        cls.i3 = make_investment(cls.v1, cls.clinic, "Dispensaire V1", cost=2000)
        cls.funded = make_investment(cls.v1, cls.well, "Forage V1", status=Investment.IN_PROGRESS)

        cls.ngo = Organization.objects.create(name="ONG Eau Pour Tous")
        cls.admin = make_user("admin@example.org", superuser=True)
        cls.staff = make_user("staff@example.org")
        cls.partner = make_user("partner@example.org", partner=True, organization=cls.ngo,
                                first_name="Awa", last_name="Partenaire")
        cls.partner2 = make_user("partner2@example.org", partner=True)

    def login(self, user):
        self.client.force_login(user)


class SignupTest(PartnerTestBase):
    url = reverse("usermanager:signup")

    def _data(self, **extra):
        data = {"first_name": "Koffi", "last_name": "Mensah", "email": "Koffi@Example.org",
                "password1": PASSWORD, "password2": PASSWORD}
        data.update(extra)
        return data

    def test_only_approved_organizations_are_offered(self):
        Organization.objects.create(name="Proposée", status=Organization.PENDING)
        response = self.client.get(self.url)
        self.assertEqual(list(response.context["form"].fields["organization"].queryset), [self.ngo])

    def test_sign_up_with_an_existing_organization(self):
        response = self.client.post(self.url, self._data(organization=self.ngo.id))
        self.assertRedirects(response, reverse("usermanager:pending"), fetch_redirect_response=False)
        user = User.objects.get(email="koffi@example.org")
        self.assertIsNone(user.is_approved)
        self.assertEqual(user.organization, self.ngo)
        self.assertTrue(user.is_partner)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["admin@example.org", "koffi@example.org"])

    def test_propose_a_new_organization(self):
        self.client.post(self.url, self._data(new_organization_name="  Nouvelle   ONG ",
                                              new_organization_description="Santé"))
        user = User.objects.get(email="koffi@example.org")
        self.assertEqual(user.organization.name, "Nouvelle ONG")
        self.assertEqual(user.organization.status, Organization.PENDING)
        self.assertEqual(user.organization.submitted_by, user)

    def test_organization_is_required_and_exclusive(self):
        self.assertTrue(self.client.post(self.url, self._data()).context["form"].errors["organization"])
        response = self.client.post(self.url, self._data(organization=self.ngo.id, new_organization_name="X"))
        self.assertTrue(response.context["form"].errors["new_organization_name"])
        response = self.client.post(self.url, self._data(new_organization_name="ong eau pour tous"))
        self.assertTrue(response.context["form"].errors["new_organization_name"])
        self.assertFalse(User.objects.filter(email="koffi@example.org").exists())

    def test_email_already_used(self):
        response = self.client.post(self.url, self._data(email="PARTNER@example.org", organization=self.ngo.id))
        self.assertTrue(response.context["form"].errors["email"])

    @override_settings(PARTNER_EMAILS_ENABLED=False)
    def test_no_mail_when_disabled(self):
        self.client.post(self.url, self._data(organization=self.ngo.id))
        self.assertTrue(User.objects.filter(email="koffi@example.org").exists())
        self.assertEqual(mail.outbox, [])

    def test_no_welcome_mail_for_accounts_created_otherwise(self):
        make_user("other@example.org")
        self.assertEqual(mail.outbox, [])


class PendingPageTest(PartnerTestBase):
    def test_unapproved_account_is_sent_to_the_pending_page(self):
        pending = make_user("pending@example.org", partner=True, approved=None)
        self.login(pending)
        for url in (reverse("investments:home_investments"), reverse("administrativelevels:search")):
            self.assertRedirects(self.client.get(url), reverse("usermanager:pending"),
                                 fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("usermanager:pending")), "pending@example.org")

    def test_approved_account_leaves_the_pending_page(self):
        self.login(self.partner)
        self.assertEqual(self.client.get(reverse("usermanager:pending")).status_code, 302)


class PartnerAccessTest(PartnerTestBase):
    allowed = (
        ("investments:home_investments", ()), ("administrativelevels:search", ()),
        ("dashboard:dashboard_summary", ()), ("administrativelevels:attachments", ()),
        ("investments:partner_cart", ()), ("investments:partner_positionings", ()),
        ("investments:partner_organization", ()), ("investments:profile", ()),
        ("usermanager:account_password_change", ()),
    )
    blocked = (
        ("administrativelevels:projects", ()), ("administrativelevels:project-create", ()),
        ("investments:category_review", ()), ("cdd_funnel:main_funnel", ()),
        ("dashboard:dashboard_subprojects", ()), ("investments:staff_positionings", ()),
        ("usermanager:partners", ()),
        ("administrativelevels:utils:villages_codes", ()),
    )

    def test_partner_reaches_only_the_allowed_pages(self):
        self.login(self.partner)
        for name, args in self.allowed:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("administrativelevels:commune_detail",
                                                 args=[self.abomey.id])).status_code, 200)
        for name, args in self.blocked:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, name)
        zip_url = reverse("administrativelevels:attachment_download_zip", args=[self.v1.id])
        self.assertEqual(self.client.get(zip_url + "?ids=1").status_code, 403)

    def test_staff_pages_are_unchanged_for_staff(self):
        self.login(self.staff)
        for name in ("investments:category_review", "investments:staff_positionings"):
            response = self.client.get(reverse(name))
            self.assertIn(response.status_code, (200, 404), name)  # category review: is_staff only
        self.assertEqual(self.client.get(reverse("investments:partner_cart")).status_code, 403)

    def test_menu_and_cart_icon_follow_the_role(self):
        self.login(self.partner)
        html = self.client.get(reverse("administrativelevels:search")).content.decode()
        self.assertIn(reverse("investments:partner_cart"), html)
        self.assertNotIn(reverse("administrativelevels:project-create"), html)
        self.login(self.staff)
        html = self.client.get(reverse("administrativelevels:search")).content.decode()
        self.assertNotIn(reverse("investments:partner_cart"), html)
        self.assertIn(reverse("investments:staff_positionings"), html)

    def test_browsing_never_creates_a_cart(self):
        for user in (self.staff, self.partner):
            self.login(user)
            self.client.get(reverse("administrativelevels:search"))
        self.assertFalse(Package.objects.exists())


class PartnerManagementTest(PartnerTestBase):
    url = reverse("usermanager:partners")

    def _post(self, **data):
        self.login(self.admin)
        return self.client.post(self.url, data)

    def test_only_the_moderator(self):
        self.login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.login(self.admin)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_approve_a_request_and_its_new_organization(self):
        proposed = Organization.objects.create(name="Nouvelle", status=Organization.PENDING)
        pending = make_user("new@example.org", partner=True, approved=None, organization=proposed)
        with self.captureOnCommitCallbacks(execute=True):
            self._post(action="approve_user", user=pending.id, approve_organization="1")
        pending.refresh_from_db(); proposed.refresh_from_db()
        self.assertTrue(pending.is_approved)
        self.assertEqual(proposed.status, Organization.APPROVED)
        self.assertEqual(mail.outbox[-1].to, ["new@example.org"])
        self.assertIn("approuvé", mail.outbox[-1].subject)

    def test_decline_and_spam(self):
        a = make_user("a@example.org", partner=True, approved=None)
        b = make_user("b@example.org", partner=True, approved=None)
        self._post(action="reject_user", user=a.id)
        self._post(action="reject_user", user=b.id, notify="no")
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.is_approved, a.is_active, b.is_approved), (False, False, False))
        self.assertEqual([m.to for m in mail.outbox], [["a@example.org"]])
        self.assertNotIn("approuvé", mail.outbox[0].subject)

    def test_merge_a_proposed_organization(self):
        proposed = Organization.objects.create(name="Eau pour tous", status=Organization.PENDING)
        member = make_user("m@example.org", partner=True, approved=None, organization=proposed)
        self._post(action="merge_organization", organization=proposed.id, into=self.ngo.id)
        member.refresh_from_db()
        self.assertEqual(member.organization, self.ngo)
        self.assertFalse(Organization.objects.filter(id=proposed.id).exists())

    def test_create_a_demo_partner_account(self):
        self._post(action="create_partner", first_name="Démo", last_name="Partenaire",
                   email="demo@example.org", password=PASSWORD, password2=PASSWORD, organization="")
        demo = User.objects.get(email="demo@example.org")
        self.assertTrue(demo.is_approved and demo.is_partner)
        self.assertIsNone(demo.organization)
        self.assertEqual(mail.outbox, [])
        self.assertTrue(self.client.login(email="demo@example.org", password=PASSWORD))

    def test_password_confirmation_must_match(self):
        response = self._post(action="create_partner", first_name="A", last_name="B", email="x@example.org",
                              password=PASSWORD, password2=PASSWORD + "x", organization="")
        self.assertTrue(response.context["create_form"].errors["password2"])
        self.assertFalse(User.objects.filter(email="x@example.org").exists())

    def test_organizations_list(self):
        self._post(action="save_organization", name="  Croix  Rouge ", description="")
        org = Organization.objects.get(name="Croix Rouge")
        self.assertEqual(org.status, Organization.APPROVED)
        self._post(action="delete_organization", organization=self.ngo.id)  # has a member
        self.assertTrue(Organization.objects.filter(id=self.ngo.id).exists())
        self._post(action="delete_organization", organization=org.id)
        self.assertFalse(Organization.objects.filter(id=org.id).exists())


class CartAndPositioningTest(PartnerTestBase):
    def _add(self, user, investment, level=None):
        self.login(user)
        url = reverse("administrativelevels:locality_priorities", args=[(level or self.country).id])
        return self.client.post(url, {"cart-toggle": investment.id})

    def test_add_from_the_home_page_with_the_current_filters(self):
        self.login(self.partner)
        url = reverse("investments:home_investments") + f"?prefecture-filter={self.zou.id}"
        self.client.post(url, {"cart-submitted": "true", "all_queryset": "true", "investments": ""})
        cart = Package.objects.get(user=self.partner, status=Package.PENDING_SUBMISSION)
        self.assertEqual(set(cart.funded_investments.all()), {self.i1, self.i3})  # unfunded, Zou only
        self.assertEqual(cart.project, None)
        self.i1.refresh_from_db()
        self.assertIsNone(self.i1.funded_by)

    def test_staff_cannot_add_to_a_cart(self):
        self.login(self.staff)
        url = reverse("investments:home_investments")
        self.assertEqual(self.client.post(url, {"cart-submitted": "true", "investments": str(self.i1.id),
                                                "all_queryset": "false"}).status_code, 403)

    def test_cart_page_filters_and_submit(self):
        for investment in (self.i1, self.i2, self.i3):
            self._add(self.partner, investment)
        self.login(self.partner)
        cart_url = reverse("investments:partner_cart")
        response = self.client.get(cart_url + f"?department={self.zou.id}")
        self.assertEqual({i.investment.title for i in response.context["page_obj"]}, {"Puits V1", "Dispensaire V1"})
        self.assertEqual(response.context["cart_totals"]["count"], 3)
        # A need funded in the meantime is left out at submission.
        Investment.objects.filter(id=self.i3.id).update(project_status=Investment.FUNDED_NOT_STARTED)
        response = self.client.post(cart_url, {"action": "submit", "note": "Nous finançons l'eau."})
        positioning = Package.objects.get(user=self.partner, status=Package.PENDING_APPROVAL)
        self.assertRedirects(response, reverse("investments:partner_positioning_detail", args=[positioning.id]),
                             fetch_redirect_response=False)
        self.assertEqual(set(positioning.funded_investments.all()), {self.i1, self.i2})
        self.assertIsNotNone(positioning.submitted_at)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["admin@example.org", "partner@example.org"])
        for investment in (self.i1, self.i2):
            investment.refresh_from_db()
            self.assertEqual(investment.project_status, Investment.NOT_FUNDED)

    def _submit(self, user, investments):
        for investment in investments:
            self._add(user, investment)
        self.login(user)
        self.client.post(reverse("investments:partner_cart"), {"action": "submit"})
        return Package.objects.filter(user=user, status=Package.PENDING_APPROVAL).latest("id")

    def test_staff_cross_analysis_and_summaries(self):
        self._submit(self.partner, [self.i1, self.i2])
        self._submit(self.partner2, [self.i1])
        self.login(self.staff)
        url = reverse("investments:staff_positionings")
        overview = self.client.get(url).context["overview"]
        self.assertEqual((overview["positionings"], overview["partners"], overview["needs"],
                          overview["shared_needs"], overview["cost"]), (2, 2, 2, 1, 6000))
        needs = self.client.get(url + "?tab=needs&shared=1").context["page_obj"]
        self.assertEqual([(i.title, i.partners) for i in needs], [("Puits V1", 2)])
        summary = self.client.get(url + "?tab=summary").context
        by_org = {row["label"]: row for row in summary["by_organization"]}
        self.assertEqual(by_org["ONG Eau Pour Tous"]["cost"], 6000)
        self.assertEqual(by_org["Sans organisation"]["needs"], 1)
        filtered = self.client.get(url + f"?organization={self.ngo.id}").context["overview"]
        self.assertEqual(filtered["positionings"], 1)

    def test_review_by_the_moderator(self):
        positioning = self._submit(self.partner, [self.i1, self.i2])
        mail.outbox.clear()
        detail = reverse("investments:staff_positioning_detail", args=[positioning.id])
        self.login(self.staff)
        self.assertEqual(self.client.post(detail, {"action": "accept_all"}).status_code, 403)
        self.login(self.admin)
        item = PackageFundedInvestment.objects.get(package=positioning, investment=self.i1)
        self.client.post(detail, {"action": "accept_selected", "item": item.id})
        positioning.refresh_from_db()
        self.assertEqual(positioning.status, Package.PENDING_APPROVAL)
        self.assertEqual(mail.outbox, [])
        self.client.post(detail, {"action": "decline_all", "comment": "Déjà prévu ailleurs"})
        positioning.refresh_from_db()
        # decline_all overrides the earlier answer: every need declined
        self.assertEqual(positioning.status, Package.REJECTED)
        self.assertEqual(mail.outbox[0].to, ["partner@example.org"])
        self.assertFalse(positioning.acknowledge_by_investor)

    def test_partial_answer_and_partner_view(self):
        positioning = self._submit(self.partner, [self.i1, self.i2])
        self.login(self.admin)
        detail = reverse("investments:staff_positioning_detail", args=[positioning.id])
        accepted = PackageFundedInvestment.objects.get(package=positioning, investment=self.i1)
        declined = PackageFundedInvestment.objects.get(package=positioning, investment=self.i2)
        self.client.post(detail, {"action": "accept_selected", "item": accepted.id})
        self.client.post(detail, {"action": "decline_selected", "item": declined.id, "comment": "Hors zone"})
        positioning.refresh_from_db()
        self.assertEqual(positioning.status, Package.PARTIALLY_APPROVED)
        self.login(self.partner)
        self.assertEqual(self.client.get(reverse("investments:partner_positionings")).context["unread_ids"],
                         {positioning.id})
        partner_detail = reverse("investments:partner_positioning_detail", args=[positioning.id])
        self.assertContains(self.client.get(partner_detail), "Hors zone")
        positioning.refresh_from_db()
        self.assertTrue(positioning.acknowledge_by_investor)
        self.login(self.partner2)
        self.assertEqual(self.client.get(partner_detail).status_code, 404)


class ExportTest(PartnerTestBase):
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def _rows(self, response):
        from io import BytesIO
        from openpyxl import load_workbook
        sheet = load_workbook(BytesIO(response.content)).active
        return [[c.value for c in row] for row in sheet.iter_rows()]

    def test_export_requires_an_approved_account(self):
        url = reverse("investments:export:export_investments_excel")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.login(make_user("pending@example.org", approved=None))
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_home_export_follows_the_filters(self):
        self.login(self.partner)
        url = reverse("investments:export:export_investments_excel") + f"?prefecture-filter={self.borgou.id}"
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], self.xlsx)
        rows = self._rows(response)
        self.assertEqual([row[5] for row in rows[1:]], ["Dispensaire V2"])
        self.assertNotIn("NoSQL ID", rows[0])  # internal ids only for staff
        self.login(self.staff)
        self.assertIn("NoSQL ID", self._rows(self.client.get(url))[0])

    def test_locality_priorities_export(self):
        self.login(self.partner)
        url = reverse("administrativelevels:locality_priorities_export", args=[self.zou.id])
        rows = self._rows(self.client.get(url + "?status=not_funded"))
        self.assertEqual(sorted(row[5] for row in rows[1:]), ["Dispensaire V1", "Puits V1"])
        self.assertEqual(rows[1][0], "Zou")


class PartnerStructureTest(PartnerTestBase):
    """Organizations, focal point, projects / funding sources, profile."""

    def _post_admin(self, **data):
        self.client.force_login(self.admin)
        return self.client.post(reverse("usermanager:partners"), data)

    def test_one_focal_point_per_organization(self):
        colleague = make_user("colleague@example.org", partner=True, organization=self.ngo)
        self._post_admin(action="toggle_focal_point", user=self.partner.id)
        self._post_admin(action="toggle_focal_point", user=colleague.id)
        self.partner.refresh_from_db(); colleague.refresh_from_db()
        self.assertEqual((self.partner.is_focal_point, colleague.is_focal_point), (False, True))
        self._post_admin(action="toggle_focal_point", user=self.partner2.id)  # no organization
        self.partner2.refresh_from_db()
        self.assertFalse(self.partner2.is_focal_point)

    def test_link_any_account_to_a_new_organization(self):
        self._post_admin(action="set_organization", user=self.staff.id, organization="__new__",
                         new_organization="Ministère du Plan")
        self.staff.refresh_from_db()
        self.assertEqual(self.staff.organization.name, "Ministère du Plan")
        self.assertEqual(self.staff.organization.status, Organization.APPROVED)

    def test_create_organization_with_an_existing_project(self):
        from administrativelevels.models import Project
        coso = Project.objects.create(name="COSO", owner=self.admin)
        self._post_admin(action="save_organization", name="Gouvernement", description="", projects=[coso.id])
        coso.refresh_from_db()
        self.assertEqual(coso.organization.name, "Gouvernement")

    def test_partner_proposes_a_funding_source(self):
        from administrativelevels.models import Project
        self.login(self.partner)
        self.client.post(reverse("investments:partner_organization"), {
            "kind": Project.FUNDING_SOURCE, "name": "Fonds propres 2027", "total_amount": "",
        })
        source = Project.objects.get(name="Fonds propres 2027")
        self.assertEqual((source.kind, source.status, source.organization, source.submitted_by),
                         (Project.FUNDING_SOURCE, Project.PENDING, self.ngo, self.partner))
        self.login(self.admin)
        response = self.client.get(reverse("usermanager:partners"))
        self.assertIn(source, response.context["pending_projects"])
        self.assertEqual(response.context["pending_approvals"], 1)  # bell
        self._post_admin(action="approve_project", project=source.id)
        source.refresh_from_db()
        self.assertEqual(source.status, Project.APPROVED)

    def test_partner_without_organization_cannot_propose(self):
        from administrativelevels.models import Project
        self.login(self.partner2)
        self.client.post(reverse("investments:partner_organization"), {"kind": Project.PROJECT, "name": "X"})
        self.assertFalse(Project.objects.filter(name="X").exists())

    def test_contact_details_on_the_profile(self):
        self.login(self.partner)
        self.client.post(reverse("investments:profile"), {
            "first_name": "Awa", "last_name": "Partenaire", "job_title": "Chargée de programme", "phone": "+229 01 00 00 00"})
        self.partner.refresh_from_db()
        self.assertEqual((self.partner.job_title, self.partner.phone), ("Chargée de programme", "+229 01 00 00 00"))
        self.assertEqual(self.client.get(reverse("usermanager:account_password_change")).status_code, 200)


class CartProjectTest(PartnerTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from administrativelevels.models import Project
        cls.project = Project.objects.create(name="Programme Eau", organization=cls.ngo, owner=cls.admin,
                                             total_amount=1500)
        cls.mine_pending = Project.objects.create(name="Source en attente", organization=cls.ngo,
                                                  owner=cls.partner, submitted_by=cls.partner,
                                                  status=Project.PENDING, kind=Project.FUNDING_SOURCE)
        cls.other_pending = Project.objects.create(name="Pas à moi", organization=cls.ngo, owner=cls.admin,
                                                   status=Project.PENDING)

    def _cart(self, user, investments):
        self.login(user)
        for investment in investments:
            self.client.post(reverse("administrativelevels:locality_priorities", args=[self.country.id]),
                             {"cart-toggle": investment.id})
        return PackageFundedInvestment.objects.filter(package__user=user, package__status=Package.PENDING_SUBMISSION)

    def test_projects_offered_in_the_cart(self):
        self._cart(self.partner, [self.i1])
        projects = set(self.client.get(reverse("investments:partner_cart")).context["projects"])
        self.assertEqual(projects, {self.project, self.mine_pending})

    def test_attach_a_project_per_need_and_budget_warning(self):
        items = self._cart(self.partner, [self.i1, self.i3])
        first = items.get(investment=self.i1)
        url = reverse("investments:partner_cart")
        self.client.post(url, {"action": "set_project", "set_item": first.id, "project": self.mine_pending.id})
        first.refresh_from_db()
        self.assertEqual(first.project, self.mine_pending)
        self.client.post(url, {"action": "assign_selected", "item": [i.id for i in items], "bulk_project": self.project.id})
        self.assertEqual(set(items.values_list("project", flat=True)), {self.project.id})
        warnings = self.client.get(url).context["budget_warnings"]
        self.assertEqual([(w["project__name"], w["cost"]) for w in warnings], [("Programme Eau", 3000)])
        # Someone else's pending project cannot be attached.
        self.client.post(url, {"action": "set_project", "set_item": first.id, "project": self.other_pending.id})
        first.refresh_from_db()
        self.assertIsNone(first.project)

    def test_submission_keeps_projects_and_organization(self):
        items = self._cart(self.partner, [self.i1])
        url = reverse("investments:partner_cart")
        self.client.post(url, {"action": "set_project", "set_item": items.get().id, "project": self.project.id})
        self.client.post(url, {"action": "submit"})
        positioning = Package.objects.get(user=self.partner, status=Package.PENDING_APPROVAL)
        self.assertEqual(positioning.organization, self.ngo)
        self.partner.organization = None
        self.partner.save()
        positioning.refresh_from_db()
        self.assertEqual(positioning.organization, self.ngo)
        self.assertEqual(PackageFundedInvestment.objects.get(package=positioning).project, self.project)
        self.login(self.staff)
        summary = self.client.get(reverse("investments:staff_positionings") + "?tab=summary").context
        self.assertEqual([row["label"] for row in summary["by_project"]], ["Programme Eau"])
        self.assertEqual([row["label"] for row in summary["by_organization"]], ["ONG Eau Pour Tous"])

    def test_colleagues_see_each_other(self):
        colleague = make_user("colleague@example.org", partner=True, organization=self.ngo)
        self._cart(colleague, [self.i1])
        self._cart(self.partner, [self.i1])
        self.assertIn(self.i1.id, self.client.get(reverse("investments:partner_cart")).context["colleague_ids"])
        self.login(colleague)
        self.client.post(reverse("investments:partner_cart"), {"action": "submit"})
        positioning = Package.objects.get(user=colleague, status=Package.PENDING_APPROVAL)
        self.login(self.partner)
        page = self.client.get(reverse("investments:partner_organization")).context
        self.assertEqual(list(page["colleague_positionings"]), [positioning])
        detail = self.client.get(reverse("investments:partner_positioning_detail", args=[positioning.id]))
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.context["is_own"])
        self.login(self.partner2)  # another organization
        self.assertEqual(self.client.get(
            reverse("investments:partner_positioning_detail", args=[positioning.id])).status_code, 404)
